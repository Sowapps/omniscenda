"""Private, transactional storage for knowledge requests and shared acquisition targets."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import stat
from uuid import uuid4


class InvalidInput(ValueError):
    """The supplied value does not fit the store contract."""


class NotFound(LookupError):
    """The resource is absent from the requested scope."""


class Conflict(ValueError):
    """The operation conflicts with stored state."""


_SCHEMA_VERSION = 1
_SCHEMA = (
    """CREATE TABLE requests (
        actor TEXT NOT NULL, id TEXT NOT NULL, revision INTEGER NOT NULL,
        state TEXT NOT NULL, archived INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
        PRIMARY KEY (actor, id)
    )""",
    "CREATE INDEX requests_by_state ON requests (actor, state, id)",
    "CREATE INDEX requests_by_archive ON requests (actor, archived, id)",
    "CREATE INDEX requests_by_archive_and_state ON requests (actor, archived, state, id)",
    """CREATE TABLE revisions (
        actor TEXT NOT NULL, request_id TEXT NOT NULL, number INTEGER NOT NULL,
        payload TEXT NOT NULL,
        PRIMARY KEY (actor, request_id, number),
        FOREIGN KEY (actor, request_id) REFERENCES requests (actor, id)
    )""",
    """CREATE TABLE events (
        seq INTEGER PRIMARY KEY, actor TEXT NOT NULL, request_id TEXT NOT NULL,
        revision INTEGER NOT NULL, performed_by TEXT NOT NULL, kind TEXT NOT NULL,
        state TEXT NOT NULL, reason TEXT NOT NULL, occurred_at TEXT NOT NULL,
        assessment_id TEXT, assessment_input TEXT, receipt TEXT,
        UNIQUE (actor, request_id, assessment_id),
        FOREIGN KEY (actor, request_id, revision)
            REFERENCES revisions (actor, request_id, number)
    )""",
    "CREATE INDEX request_events ON events (actor, request_id, seq)",
    "CREATE TABLE targets (id TEXT PRIMARY KEY NOT NULL, dimensions TEXT NOT NULL UNIQUE)",
    """CREATE TABLE bindings (
        actor TEXT NOT NULL, request_id TEXT NOT NULL, target_id TEXT NOT NULL,
        PRIMARY KEY (actor, request_id, target_id),
        FOREIGN KEY (actor, request_id) REFERENCES requests (actor, id),
        FOREIGN KEY (target_id) REFERENCES targets (id)
    )""",
    "CREATE INDEX bindings_by_target ON bindings (target_id)",
    """CREATE TABLE imports (
        programme TEXT NOT NULL, revision TEXT NOT NULL, next_cursor TEXT NOT NULL,
        done INTEGER NOT NULL, PRIMARY KEY (programme, revision)
    )""",
    """CREATE TABLE import_pages (
        programme TEXT NOT NULL, revision TEXT NOT NULL, cursor TEXT NOT NULL,
        next_cursor TEXT NOT NULL, page_input TEXT NOT NULL, receipt TEXT NOT NULL,
        PRIMARY KEY (programme, revision, cursor),
        FOREIGN KEY (programme, revision) REFERENCES imports (programme, revision)
    )""",
    """CREATE TABLE import_items (
        programme TEXT NOT NULL, revision TEXT NOT NULL, item_key TEXT NOT NULL,
        target_id TEXT NOT NULL,
        PRIMARY KEY (programme, revision, item_key),
        FOREIGN KEY (programme, revision) REFERENCES imports (programme, revision),
        FOREIGN KEY (target_id) REFERENCES targets (id)
    )""",
    "CREATE INDEX import_items_by_target ON import_items (target_id)",
)
_CLOSED = {"satisfied", "rejected", "withdrawn", "abandoned"}
_STATES = _CLOSED | {"proposed", "accepted", "needs-clarification", "partially-satisfied"}
_DIMENSIONS = {"identity", "predicate", "qualifiers", "language", "period", "intendedUse", "accessScope"}
_DISPOSITIONS = {"answered", "gap", "unknown", "clarification", "rejected"}
_TARGET_ACTIVE = """(EXISTS (SELECT 1 FROM bindings WHERE target_id = targets.id)
                  OR EXISTS (SELECT 1 FROM import_items WHERE target_id = targets.id))"""


def _now():
    return datetime.now(timezone.utc).isoformat()


def _text(value, label):
    if not isinstance(value, str) or not value.strip() or "\x00" in value:
        raise InvalidInput(f"{label} must be a nonblank string without NUL")
    try:
        value.encode("utf-8")
    except UnicodeError as exc:
        raise InvalidInput(f"{label} must be Unicode text") from exc
    return value


def _positive_integer(value, label):
    if type(value) is not int or not 1 <= value <= 2**63 - 1:
        raise InvalidInput(f"{label} must be a positive SQLite integer")
    return value


def _limit(value):
    if _positive_integer(value, "limit") > 500:
        raise InvalidInput("limit must be at most 500")
    return value


def _json(value):
    try:
        encoded = json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)
        decoded = json.loads(encoded)
    except (TypeError, ValueError, RecursionError) as exc:
        raise InvalidInput("value must be valid JSON") from exc
    if decoded != value:
        raise InvalidInput("JSON objects require string keys and arrays require lists")
    return encoded


def _payload(payload):
    if not isinstance(payload, dict) or payload.keys() - {"text", "locale", "context", "intendedUse"}:
        raise InvalidInput("invalid request payload fields")
    _text(payload.get("text"), "text")
    for key in ("locale", "intendedUse"):
        if key in payload:
            _text(payload[key], key)
    if "context" in payload and not isinstance(payload["context"], dict):
        raise InvalidInput("context must be an object")
    return _json(payload)


def _target_dimensions(value):
    if not isinstance(value, dict) or value.keys() != _DIMENSIONS:
        raise InvalidInput("target requires all compatibility dimensions")
    for key in ("identity", "predicate", "accessScope"):
        _text(value[key], key)
    for key in ("language", "intendedUse"):
        if value[key] is not None:
            _text(value[key], key)
    if not isinstance(value["qualifiers"], dict):
        raise InvalidInput("target qualifiers must be an object")
    return _json(value)


def _validate_assessment(assessment):
    if not isinstance(assessment, dict) or assessment.keys() != {"reason", "guideRevision", "parts"}:
        raise InvalidInput("assessment requires reason, guideRevision and parts")
    _text(assessment["reason"], "reason")
    _text(assessment["guideRevision"], "guideRevision")
    parts = assessment["parts"]
    if not isinstance(parts, list) or not parts:
        raise InvalidInput("assessment parts must be a nonempty array")
    part_ids = set()
    for part in parts:
        if not isinstance(part, dict) or part.keys() - {"id", "disposition", "target", "answer", "reason", "query"}:
            raise InvalidInput("invalid assessment part")
        part_id = _text(part.get("id"), "part id")
        disposition = _text(part.get("disposition"), "part disposition")
        if part_id in part_ids or disposition not in _DISPOSITIONS:
            raise InvalidInput("duplicate part id or invalid disposition")
        part_ids.add(part_id)
        for key in ("reason", "query"):
            if key in part:
                _text(part[key], f"part {key}")
        if "target" in part:
            if disposition not in {"gap", "unknown"}:
                raise InvalidInput("only unresolved gaps can carry targets")
            _target_dimensions(part["target"])
        if disposition == "answered" or "answer" in part:
            answer = part.get("answer")
            if disposition not in {"answered", "unknown"} or not isinstance(answer, dict):
                raise InvalidInput("invalid answer for this disposition")
            _text(answer.get("revision"), "answer revision")
            _text(answer.get("reference"), "answer reference")
    return _json(assessment)


def _assessment_state(parts):
    dispositions = {part["disposition"] for part in parts}
    if dispositions == {"answered"}:
        return "satisfied"
    if "answered" in dispositions:
        return "partially-satisfied"
    if "clarification" in dispositions:
        return "needs-clarification"
    if dispositions == {"rejected"}:
        return "rejected"
    return "accepted"


def _amend_parts(previous, changes):
    open_parts = {
        part["id"]: part for part in previous
        if part["disposition"] in {"gap", "unknown", "clarification"}
    }
    replacements = {}
    for change in changes:
        key = change["id"]
        # Older office forms used one generic ID for the entire request.
        if key == "need" and key not in open_parts and len(open_parts) == 1:
            key = next(iter(open_parts))
        if key not in open_parts or key in replacements:
            raise Conflict("Select a current unresolved part.")
        original = open_parts[key]
        replacements[key] = {**change, "id": key, "reviewed": True}
        if "query" in original:
            replacements[key]["query"] = original["query"]
    return [replacements.get(part["id"], part) for part in previous]


def _visible_answers(receipt, actor, answer_access):
    for event in receipt["history"]:
        if "assessment" not in event:
            continue
        for part in event["assessment"]["parts"]:
            if "answer" not in part:
                continue
            answer = part.pop("answer")
            verdict = answer_access(actor, json.loads(_json(answer))) if answer_access else None
            if verdict is True or verdict == "superseded":
                part["answer"] = answer
                part["answerStatus"] = "superseded" if verdict == "superseded" else "available"
            else:
                part["answerStatus"] = "withdrawn" if verdict == "withdrawn" else "restricted"
    return receipt


class RequestStore:
    """Store private receipts by trusted actor ID and keep shared work separately."""

    def __init__(self, home: Path):
        directory = Path(home).absolute() / "requests"
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self._check_private(directory, stat.S_ISDIR)
        self.path = directory / "requests.sqlite3"
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(fd)
        self._check_private(self.path, stat.S_ISREG)

        with self._transaction(write=True) as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                if db.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchone() is not None:
                    raise Conflict("unrecognized unversioned request database")
                for statement in _SCHEMA:
                    db.execute(statement)
                db.execute("PRAGMA user_version = 1")
            elif version != _SCHEMA_VERSION:
                raise Conflict("unsupported request database schema version")

    @staticmethod
    def _check_private(path, file_type):
        info = path.lstat()
        if not file_type(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise PermissionError("request storage requires owner-only files and directories")

    @contextmanager
    def _transaction(self, *, write=False) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True, timeout=10,
                             isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def _request(db, actor, request_id):
        row = db.execute(
            "SELECT * FROM requests WHERE actor = ? AND id = ?", (actor, request_id)
        ).fetchone()
        if row is None:
            raise NotFound("request not found")
        return row

    @staticmethod
    def _summary(row, payload):
        return {
            "id": row["id"], "revision": row["revision"], "state": row["state"],
            "archived": bool(row["archived"]), "payload": payload,
            "createdAt": row["created_at"], "updatedAt": row["updated_at"],
        }

    def _receipt(self, db, row, *, include_origins=False):
        key = (row["actor"], row["id"])
        revisions = [
            {"revision": rev["number"], "payload": json.loads(rev["payload"])}
            for rev in db.execute(
                "SELECT number, payload FROM revisions WHERE actor = ? AND request_id = ? ORDER BY number", key
            )
        ]
        history = []
        for event in db.execute(
            "SELECT * FROM events WHERE actor = ? AND request_id = ? ORDER BY seq", key
        ):
            entry = {
                "event": event["kind"], "revision": event["revision"], "state": event["state"],
                "reason": event["reason"], "at": event["occurred_at"],
            }
            if event["receipt"] is not None:
                entry["assessment"] = json.loads(event["receipt"])
                if not include_origins:
                    entry["assessment"].pop("origins", None)
            history.append(entry)
        summary = self._summary(row, revisions[-1]["payload"])
        return {**summary, "revisions": revisions, "history": history}

    @staticmethod
    def _event(db, row, performer, kind, reason, assessment_id=None, assessment_input=None, receipt=None):
        db.execute(
            """INSERT INTO events
               (actor, request_id, revision, performed_by, kind, state, reason, occurred_at,
                assessment_id, assessment_input, receipt)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (row["actor"], row["id"], row["revision"], performer, kind, row["state"],
             reason, row["updated_at"], assessment_id, assessment_input, receipt),
        )

    @staticmethod
    def _expect_revision(row, revision):
        _positive_integer(revision, "revision")
        if row["revision"] != revision:
            raise Conflict("request revision has changed")

    @staticmethod
    def _clear_bindings(db, actor, request_id):
        db.execute("DELETE FROM bindings WHERE actor = ? AND request_id = ?", (actor, request_id))

    def create(self, actor: str, request_id: str, payload: dict) -> dict:
        _text(actor, "actor")
        _text(request_id, "request id")
        body = _payload(payload)
        with self._transaction(write=True) as db:
            now = _now()
            created = db.execute(
                """INSERT INTO requests (actor, id, revision, state, created_at, updated_at)
                   VALUES (?, ?, 1, 'proposed', ?, ?) ON CONFLICT (actor, id) DO NOTHING""",
                (actor, request_id, now, now),
            ).rowcount
            row = self._request(db, actor, request_id)
            if created:
                db.execute("INSERT INTO revisions VALUES (?, ?, 1, ?)", (actor, request_id, body))
                self._event(db, row, actor, "created", "Request submitted")
            else:
                original = db.execute(
                    "SELECT payload FROM revisions WHERE actor = ? AND request_id = ? AND number = 1",
                    (actor, request_id),
                ).fetchone()[0]
                if body != original:
                    raise Conflict("request id already belongs to a different submission")
            return _visible_answers(self._receipt(db, row), actor, None)

    def show(self, actor, request_id, *, answer_access=None):
        _text(actor, "actor")
        _text(request_id, "request id")
        with self._transaction() as db:
            receipt = self._receipt(db, self._request(db, actor, request_id))
        return _visible_answers(receipt, actor, answer_access)

    def list_requests(self, actor, *, state=None, archived=False, cursor=None, limit=50):
        _text(actor, "actor")
        _limit(limit)
        clauses, args = ["r.actor = ?"], [actor]
        if state is not None:
            if _text(state, "state") not in _STATES:
                raise InvalidInput("unrecognized request state")
            clauses.append("r.state = ?")
            args.append(state)
        if archived is not None:
            if type(archived) is not bool:
                raise InvalidInput("archived must be true, false or null")
            clauses.append("r.archived = ?")
            args.append(archived)
        if cursor is not None:
            clauses.append("r.id > ?")
            args.append(_text(cursor, "cursor"))
        with self._transaction() as db:
            rows = db.execute(
                """SELECT r.*, v.payload FROM requests AS r
                   JOIN revisions AS v ON v.actor = r.actor AND v.request_id = r.id AND v.number = r.revision
                   WHERE """ + " AND ".join(clauses) + " ORDER BY r.id LIMIT ?",
                (*args, limit + 1),
            ).fetchall()
        return {
            "requests": [self._summary(row, json.loads(row["payload"])) for row in rows[:limit]],
            "nextCursor": rows[limit - 1]["id"] if len(rows) > limit else None,
        }

    def revise(self, actor, request_id, revision, reason, *, payload=None, action="revise", include_origins=False):
        _text(actor, "actor")
        _text(request_id, "request id")
        _text(reason, "reason")
        if _text(action, "action") not in {"revise", "clarify", "withdraw"}:
            raise InvalidInput("unrecognized revision action")
        if action == "withdraw" and payload is not None:
            raise InvalidInput("withdrawal carries forward the existing payload")
        body = None if action == "withdraw" else _payload(payload)
        with self._transaction(write=True) as db:
            row = self._request(db, actor, request_id)
            self._expect_revision(row, revision)
            if row["archived"] or row["state"] in {"withdrawn", "abandoned"}:
                raise Conflict("request no longer accepts revisions")
            if body is None:
                body = db.execute(
                    "SELECT payload FROM revisions WHERE actor = ? AND request_id = ? AND number = ?",
                    (actor, request_id, revision),
                ).fetchone()[0]
            db.execute(
                "INSERT INTO revisions VALUES (?, ?, ?, ?)", (actor, request_id, revision + 1, body)
            )
            state = "withdrawn" if action == "withdraw" else "proposed"
            db.execute(
                "UPDATE requests SET revision = ?, state = ?, updated_at = ? WHERE actor = ? AND id = ?",
                (revision + 1, state, _now(), actor, request_id),
            )
            self._clear_bindings(db, actor, request_id)
            row = self._request(db, actor, request_id)
            self._event(db, row, actor, action, reason)
            return _visible_answers(self._receipt(db, row, include_origins=include_origins), actor, None)

    @staticmethod
    def _target_id(db, dimensions):
        db.execute(
            "INSERT INTO targets VALUES (?, ?) ON CONFLICT (dimensions) DO NOTHING",
            (uuid4().hex, dimensions),
        )
        return db.execute("SELECT id FROM targets WHERE dimensions = ?", (dimensions,)).fetchone()[0]

    def qualify(self, reviewer, actor, request_id, revision, assessment_id, assessment, *,
                previous_assessment_id=None, answer_access=None, part_update=None, carried=None, origins=None):
        _text(reviewer, "reviewer")
        _text(actor, "actor")
        _text(request_id, "request id")
        _positive_integer(revision, "revision")
        _text(assessment_id, "assessment id")
        if part_update not in (None, "review", "resolve"):
            raise InvalidInput("unrecognized assessment action")
        if previous_assessment_id is not None:
            _text(previous_assessment_id, "previous assessment id")
        body = _validate_assessment(assessment)
        # Work from the validated snapshot while replacing internal dimensions with stable target IDs.
        assessment = json.loads(body)
        with self._transaction(write=True) as db:
            row = self._request(db, actor, request_id)
            prior = db.execute(
                """SELECT revision, performed_by, assessment_input FROM events
                   WHERE actor = ? AND request_id = ? AND assessment_id = ?""",
                (actor, request_id, assessment_id),
            ).fetchone()
            if prior is not None:
                if tuple(prior) != (revision, reviewer, body):
                    raise Conflict("assessment id already belongs to a different decision")
            else:
                self._expect_revision(row, revision)
                if row["archived"] or row["state"] in {"withdrawn", "abandoned"}:
                    raise Conflict("request no longer accepts qualification")
                previous = db.execute(
                    """SELECT assessment_id, receipt, performed_by FROM events WHERE actor = ? AND request_id = ?
                       AND revision = ? AND assessment_id IS NOT NULL ORDER BY seq DESC LIMIT 1""",
                    (actor, request_id, revision),
                ).fetchone()
                if (previous[0] if previous is not None else None) != previous_assessment_id:
                    raise Conflict("request assessment has changed")
                if part_update:
                    earlier = json.loads(previous["receipt"]) if previous else {}
                    prior_parts = earlier.get("parts", [])
                    if part_update == "review":
                        if "origins" in earlier:
                            assessment["origins"] = earlier["origins"]
                        if previous and previous["performed_by"] == "coverage" and previous[0].startswith("coverage-"):
                            for part in prior_parts:
                                if "targetId" in part:
                                    part["automatic"] = True
                        assessment["parts"] = _amend_parts(prior_parts, assessment["parts"])
                    elif part_update == "resolve":
                        if origins is not None:
                            assessment["origins"] = origins
                        if not previous and carried:
                            prior_parts = carried
                        elif origins is not None and "origins" in earlier:
                            # Rechecking can shift part numbers even within the same request revision.
                            keys = {value: key for key, value in origins.items()}
                            prior_parts = [dict(p, id=keys[earlier["origins"][p["id"]]]) for p in prior_parts
                                           if earlier["origins"].get(p["id"]) in keys]
                        reviewed = {(part["id"], part.get("query")): part
                                    for part in prior_parts if part.get("reviewed")}
                        assessment["parts"] = [
                            part if "answer" in part else reviewed.get((part["id"], part.get("query")), part)
                            for part in assessment["parts"]
                        ]
                self._clear_bindings(db, actor, request_id)
                automatic = {part["id"]: part["targetId"] for part in prior_parts
                             if part.get("automatic") and "targetId" in part} if part_update == "review" else {}
                for part in assessment["parts"]:
                    dimensions = part.pop("target", None)
                    if dimensions is not None:
                        part["targetId"] = self._target_id(db, _json(dimensions))
                        if part_update == "resolve" or automatic.get(part["id"]) == part["targetId"]:
                            part["automatic"] = True
                    if "targetId" in part:
                        db.execute("INSERT INTO bindings VALUES (?, ?, ?) ON CONFLICT DO NOTHING",
                                   (actor, request_id, part["targetId"]))
                state = _assessment_state(assessment["parts"])
                db.execute("UPDATE requests SET state = ?, updated_at = ? WHERE actor = ? AND id = ?",
                           (state, _now(), actor, request_id))
                row = self._request(db, actor, request_id)
                assessment["id"] = assessment_id
                self._event(db, row, reviewer, "qualified", assessment["reason"],
                            assessment_id, body, _json(assessment))
            receipt = self._receipt(db, row)
        return _visible_answers(receipt, actor, answer_access)

    @staticmethod
    def _confirmed_coverage(db, row, target_id):
        """Recover an omitted flag only through uninterrupted confirmations of the same part."""
        receipt = json.loads(row["receipt"])
        pending = {p["id"] for p in receipt["parts"] if p.get("targetId") == target_id
                   and p.get("reviewed") and not p.get("automatic")}
        if not pending:
            return row["receipt"]
        automatic = set()
        history = db.execute(
            """SELECT receipt, performed_by, assessment_id FROM events
               WHERE actor=? AND request_id=? AND revision=? AND seq<? AND assessment_id IS NOT NULL
               ORDER BY seq DESC""", (row["actor"], row["request_id"], row["revision"], row["seq"]))
        for earlier in history:
            parts = {p["id"]: p for p in json.loads(earlier["receipt"])["parts"]
                     if p.get("targetId") == target_id}
            pending.intersection_update(parts)
            coverage = earlier["performed_by"] == "coverage" and earlier["assessment_id"].startswith("coverage-")
            automatic.update(key for key in pending if coverage or parts[key].get("automatic"))
            pending = {key for key in pending - automatic if parts[key].get("reviewed")}
            if not pending:
                break
        for part in receipt["parts"]:
            if part["id"] in automatic:
                part["automatic"] = True
        return _json(receipt)

    def target_assessments(self, target_id):
        """Return the private request and latest assessment for each active binding."""
        with self._transaction() as db:
            rows = db.execute(
                """SELECT v.payload, e.receipt, e.performed_by, e.assessment_id,
                          e.actor, e.request_id, e.revision, e.seq
                   FROM bindings AS b
                   JOIN requests AS r ON r.actor = b.actor AND r.id = b.request_id
                   JOIN revisions AS v ON v.actor = r.actor AND v.request_id = r.id AND v.number = r.revision
                   JOIN events AS e ON e.seq = (
                       SELECT seq FROM events WHERE actor = r.actor AND request_id = r.id
                         AND revision = r.revision AND assessment_id IS NOT NULL ORDER BY seq DESC LIMIT 1
                   )
                   WHERE b.target_id = ?""", (target_id,)
            ).fetchall()
            return [(row["payload"], self._confirmed_coverage(db, row, target_id),
                     row["performed_by"], row["assessment_id"]) for row in rows]

    def archive(self, actor, request_id, revision, reason):
        _text(actor, "actor")
        _text(request_id, "request id")
        _text(reason, "reason")
        with self._transaction(write=True) as db:
            row = self._request(db, actor, request_id)
            self._expect_revision(row, revision)
            if row["state"] not in _CLOSED:
                raise Conflict("only closed requests can be archived")
            if not row["archived"]:
                db.execute("UPDATE requests SET archived = 1, updated_at = ? WHERE actor = ? AND id = ?",
                           (_now(), actor, request_id))
                row = self._request(db, actor, request_id)
                self._event(db, row, actor, "archived", reason)
            return _visible_answers(self._receipt(db, row), actor, None)

    def abandon(self, reviewer, actor, request_id, revision, reason):
        _text(reviewer, "reviewer")
        _text(actor, "actor")
        _text(request_id, "request id")
        _text(reason, "reason")
        with self._transaction(write=True) as db:
            row = self._request(db, actor, request_id)
            self._expect_revision(row, revision)
            if row["state"] in _CLOSED:
                raise Conflict("request is already closed")
            self._clear_bindings(db, actor, request_id)
            db.execute("UPDATE requests SET state = 'abandoned', updated_at = ? WHERE actor = ? AND id = ?",
                       (_now(), actor, request_id))
            row = self._request(db, actor, request_id)
            self._event(db, row, reviewer, "abandoned", reason)
            return _visible_answers(self._receipt(db, row), actor, None)

    @staticmethod
    def _work(row):
        return {"id": row["id"], "dimensions": json.loads(row["dimensions"]), "active": bool(row["active"])}

    def show_target(self, target_id):
        _text(target_id, "target id")
        with self._transaction() as db:
            row = db.execute(
                f"SELECT id, dimensions, {_TARGET_ACTIVE} AS active FROM targets WHERE id = ?", (target_id,)
            ).fetchone()
        if row is None:
            raise NotFound("target not found")
        return self._work(row)

    def list_targets(self, *, active=True, cursor=None, limit=50):
        _limit(limit)
        after = "" if cursor is None else _text(cursor, "cursor")
        if active is not None and type(active) is not bool:
            raise InvalidInput("active must be true, false or null")
        with self._transaction() as db:
            rows = db.execute(
                f"""SELECT id, dimensions, {_TARGET_ACTIVE} AS active FROM targets
                    WHERE id > ? AND (? IS NULL OR {_TARGET_ACTIVE} = ?) ORDER BY id LIMIT ?""",
                (after, active, active, limit + 1),
            ).fetchall()
        return {
            "targets": [self._work(row) for row in rows[:limit]],
            "nextCursor": rows[limit - 1]["id"] if len(rows) > limit else None,
        }

    def import_checkpoint(self, programme, revision):
        key = (_text(programme, "programme"), _text(revision, "programme revision"))
        with self._transaction() as db:
            row = db.execute(
                "SELECT next_cursor, done FROM imports WHERE programme = ? AND revision = ?", key
            ).fetchone()
        if row is None:
            return {"nextCursor": None, "done": False}
        return {"nextCursor": json.loads(row["next_cursor"]), "done": bool(row["done"])}

    def import_page(self, programme, revision, cursor, next_cursor, items):
        key = (_text(programme, "programme"), _text(revision, "programme revision"))
        for value in (cursor, next_cursor):
            if value is not None:
                _text(value, "page cursor")
        if next_cursor is not None and next_cursor == cursor:
            raise Conflict("import cursor cannot repeat")
        if not isinstance(items, list):
            raise InvalidInput("page items must be an array")
        page_items = []
        for item in items:
            if not isinstance(item, dict) or item.keys() != {"key", "target"}:
                raise InvalidInput("import item requires key and target")
            page_items.append([_text(item["key"], "item key"), _target_dimensions(item["target"])])
        page_input = _json(page_items)
        current, following = _json(cursor), _json(next_cursor)
        with self._transaction(write=True) as db:
            db.execute("INSERT INTO imports VALUES (?, ?, 'null', 0) ON CONFLICT DO NOTHING", key)
            prior = db.execute(
                """SELECT next_cursor, page_input, receipt FROM import_pages
                   WHERE programme = ? AND revision = ? AND cursor = ?""", (*key, current)
            ).fetchone()
            if prior is not None:
                if (prior["next_cursor"], prior["page_input"]) != (following, page_input):
                    raise Conflict("import replay differs from the original page")
                return json.loads(prior["receipt"])
            checkpoint = db.execute(
                "SELECT next_cursor, done FROM imports WHERE programme = ? AND revision = ?", key
            ).fetchone()
            if checkpoint["done"] or checkpoint["next_cursor"] != current:
                raise Conflict("page cursor does not match the import checkpoint")
            if next_cursor is not None and db.execute(
                "SELECT 1 FROM import_pages WHERE programme = ? AND revision = ? AND cursor = ?",
                (*key, following),
            ).fetchone() is not None:
                raise Conflict("import cursor cycle")
            added = 0
            for item_key, dimensions in page_items:
                target_id = self._target_id(db, dimensions)
                added += db.execute(
                    "INSERT INTO import_items VALUES (?, ?, ?, ?) ON CONFLICT DO NOTHING", (*key, item_key, target_id)
                ).rowcount
                prior_target = db.execute(
                    "SELECT target_id FROM import_items WHERE programme = ? AND revision = ? AND item_key = ?",
                    (*key, item_key),
                ).fetchone()[0]
                if target_id != prior_target:
                    raise Conflict("stable item key already points to different target dimensions")
            done = next_cursor is None
            receipt = {"nextCursor": next_cursor, "done": done, "added": added, "skipped": len(page_items) - added}
            db.execute("INSERT INTO import_pages VALUES (?, ?, ?, ?, ?, ?)",
                       (*key, current, following, page_input, _json(receipt)))
            db.execute("UPDATE imports SET next_cursor = ?, done = ? WHERE programme = ? AND revision = ?",
                       (following, done, *key))
            return receipt

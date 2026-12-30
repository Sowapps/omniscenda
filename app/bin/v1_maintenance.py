"""Console-only maintenance of the private V1 stores."""
from contextlib import closing, contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZIP_STORED, ZipFile

from recovery import RecoveryError, new_path, publish_instance, sync_directory, confirm_publication
from requests_store import RequestStore, _SCHEMA as REQUEST_SCHEMA
from storage_path import instance_path, storage_path
from v1_core import Problem, canonical, connect, digest, field, require


APPLICATION = "application.sqlite"
REQUESTS = "requests.sqlite3"
LEGACY = "legacy.json"
MANIFEST = "manifest.json"
FORMAT = "os-v1-maintenance/1"
STORES = {"main": APPLICATION, "intake": REQUESTS}
SCHEMAS = {APPLICATION: 1, REQUESTS: 1, LEGACY: 1}
# Review additional record kinds against their producer before adding them here.
# The auth and transport modules may store credentials or replay payloads in records.
RECORD_KINDS = {
    "runner_gate", "runner_report", "runner_pulse",
    "targetAllocation", "targetReservation",
    "legacyArticle", "wiki_paths",
    "discovery_need", "composition_target", "composition_template", "composition_media_source", "media_edition",
    "source_profile", "role_settings", "role_report",
    "request", "priority", "actor", "accountKey", "grant", "policy", "article", "articleBinding",
    "evidence", "evidence_access", "proposal", "proposal_check", "measurement_receipt", "review",
    "decision", "decision_head", "decision_preview", "decision_batch", "adjudication_settings",
    "audit_observation", "audit_sample", "notice", "capacity", "capacityReservation", "job",
    "plan", "planPause", "result", "resultProposal", "originReplay", "importItem", "importKey", "importPage", "importPackage",
    "titleAcquisition", "question", "exchangeMode", "transfer", "release", "adminReplay",
}
LEGACY_EPHEMERAL = {"admissionPreviews", "researchConfig", "receipts"}
RECONCILE = (
    "Reconcile current grants and revocations and issue fresh credentials.",
    "Reconcile withdrawals, rights, evidence custody, and subsequent human decisions.",
    "Review private request ownership and recheck current answer visibility.",
    "Reconcile queued work, interrupted requests and outstanding reservations.",
    "Rebuild derived indexes and compare authorized projections before any activation.",
)
INPUTS = {
    "O22": {"kind", "scope", "snapshot"},
    "O23": {"action", "revision", "inventory", "evidence"},
    "O24": {"scope", "destination"},
    "O25": {"backup", "sha256", "inventory"},
    "O26": {"backup", "sha256", "inventory", "target", "restricted", "authority", "mode", "schemas"},
}


def private(path, directory=False):
    storage_path(path)
    info = path.lstat()
    correct_type = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)
    require(correct_type and info.st_uid == os.geteuid() and not info.st_mode & 0o077
            and (directory or info.st_nlink == 1), "Owner-only maintenance path required.", 403)


def endpoint(data, key, home):
    path = storage_path(field(data, key))
    require(path.name, "Use an absolute, canonical maintenance path.")
    require(not path.is_relative_to(home) and not home.is_relative_to(path),
            "Use a separate maintenance directory.")
    private(path.parent, directory=True)
    return path


def write_private(path):
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    return os.fdopen(fd, "wb")


def sqlite_path(path):
    private(path)
    for suffix in ("-wal", "-shm", "-journal"):
        sidecar = storage_path(path.with_name(path.name + suffix))
        if sidecar.exists():
            private(sidecar)


def schema(db, name):
    return {entry: (kind, sql) for kind, entry, sql in db.execute(
        f"SELECT type, name, sql FROM {name}.sqlite_schema WHERE sql IS NOT NULL")}


def normalized(sql):
    return " ".join(sql.split()).lower()


@contextmanager
def reference(root):
    """Build clean schemas with the same initializers as the application."""
    with TemporaryDirectory(prefix=".maintenance-schema-", dir=root) as work:
        home = Path(work)
        with closing(connect(home)) as db:
            application = schema(db, "main")
        request = RequestStore(home)
        with request._transaction() as db:
            intake = schema(db, "main")
        yield {"main": application, "intake": intake}


def check_schema(db, name, expected, *, rebuild=False, migrate=False):
    current = schema(db, name)
    # SQLite's optional ANALYZE statistics are derived and recreated on demand.
    current.pop("sqlite_stat1", None)
    current.pop("sqlite_stat4", None)
    tables = {key for key, (kind, _) in expected.items() if kind == "table"}
    required = tables if rebuild else expected.keys()
    require(current.keys() <= expected.keys() and required <= current.keys(),
            f"{name}: unexpected or incomplete schema.", 409)
    for key in required:
        kind, sql = current[key]
        require(kind == expected[key][0] and normalized(sql) == normalized(expected[key][1]),
                f"{name}: schema object differs ({key}).", 409)
    version = db.execute(f"PRAGMA {name}.user_version").fetchone()[0]
    require(version == 1 or (version == 0 and migrate), f"{name}: unsupported schema version.", 409)


def initialize_requests(db):
    for statement in REQUEST_SCHEMA:
        if statement.startswith("CREATE TABLE "):
            statement = statement.replace("CREATE TABLE ", "CREATE TABLE intake.", 1)
        else:
            statement = statement.replace("CREATE INDEX ", "CREATE INDEX intake.", 1)
        db.execute(statement)
    db.execute("PRAGMA intake.user_version=1")


def legacy_bytes(state):
    payload = canonical(state)
    checksum = hashlib.sha256(("1\n" + payload).encode()).hexdigest()
    return canonical({"version": 1, "payload": payload, "sha256": checksum}).encode()


def legacy_state(raw):
    value = json.loads(raw)
    require(isinstance(value, dict) and value.keys() == {"version", "payload", "sha256"}
            and type(value["version"]) is int and value["version"] == 1
            and isinstance(value["payload"], str), "Unsupported legacy store schema.", 409)
    checksum = hashlib.sha256(("1\n" + value["payload"]).encode()).hexdigest()
    require(value["sha256"] == checksum, "Legacy store integrity check failed.", 409)
    state = json.loads(value["payload"], parse_constant=reject_constant)
    require(isinstance(state, dict) or state == [], "Invalid legacy store payload.", 409)
    return state


def legacy_inventory(legacy):
    # Keep sensitive IDs and evidence details inside the protected snapshot.
    sections = ("catalog", "catalogVersions", "heads", "aliases", "sourceReplacements",
                "restricted", "protected", "history", "missions", "researchRuns", "mediaHolds")
    counts = {}
    if isinstance(legacy, dict):
        for key in sections:
            if key in legacy:
                require(isinstance(legacy[key], (list, dict)), "Invalid legacy inventory section.", 409)
                counts[key] = len(legacy[key])
    return {"schema": 1, "sha256": digest(legacy), "counts": counts}


def reject_constant(_):
    raise ValueError("Invalid JSON number")


@contextmanager
def locked_legacy(directory):
    private(directory, directory=True)
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Problem(409, "Legacy store is busy. Retry when its writer finishes.") from None
        path = directory / "state.json"
        if path.exists() or path.is_symlink():
            private(path)
            yield legacy_state(path.read_bytes())
        else:
            yield []
    finally:
        os.close(fd)


@contextmanager
def open_stores(ctx, *, initialize=False):
    db = ctx.db
    app = ctx.home / APPLICATION
    require(db.execute("PRAGMA database_list").fetchone()[2] == str(app)
            and not db.in_transaction and db.isolation_level is None,
            "Maintenance requires the instance connection in autocommit.", 503)
    sqlite_path(app)
    request_dir = storage_path(ctx.home / "requests")
    legacy_dir = storage_path(ctx.home / "data")
    if initialize:
        for directory in (request_dir, legacy_dir):
            directory.mkdir(mode=0o700, exist_ok=True)
            private(directory, directory=True)
    private(request_dir, directory=True)
    requests = storage_path(request_dir / REQUESTS)
    if initialize and not requests.exists():
        try:
            with write_private(requests):
                pass
        except FileExistsError:
            pass
    sqlite_path(requests)
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA trusted_schema=OFF")
    db.execute("ATTACH DATABASE ? AS intake", (requests.as_uri() + "?mode=rw",))
    try:
        db.execute("BEGIN IMMEDIATE")
        for name in STORES:
            mode = db.execute(f"PRAGMA {name}.journal_mode").fetchone()[0]
            require(mode == "delete", "Both SQLite stores require DELETE journaling.", 409)
        with locked_legacy(legacy_dir) as legacy:
            yield db, legacy
            db.commit()
    finally:
        if db.in_transaction:
            db.rollback()
        db.execute("DETACH DATABASE intake")


def integrity(db, name):
    require([row[0] for row in db.execute(f"PRAGMA {name}.integrity_check")] == ["ok"]
            and db.execute(f"PRAGMA {name}.foreign_key_check").fetchone() is None,
            f"{name}: SQLite integrity or foreign key check failed.", 409)


def table_summary(db, name, table, portable_only=False):
    # All version 1 tables have rowids. Hash the entire row, including its type distinctions.
    checksum = hashlib.sha256()
    count = 0
    where = without_credentials(name, table) if portable_only else ""
    for row in db.execute(f"SELECT * FROM {name}.{table} NOT INDEXED {where} ORDER BY rowid"):
        checksum.update(canonical(list(row)).encode() + b"\n")
        count += 1
    return {"count": count, "sha256": checksum.hexdigest()}


def without_credentials(name, table):
    return "WHERE kind <> 'accountKey'" if name == "main" and table in ("records", "history") else ""


def inventory(db, legacy, schemas, portable_only=False):
    result = {}
    for name, kind in STORES.items():
        tables = {table: table_summary(db, name, table, portable_only)
                  for table, (entry, _) in schemas[name].items()
                  if entry == "table" and table not in {"audit", "receipts", "sessions"}}
        result[kind] = {"schema": 1, "tables": tables}
    result[LEGACY] = legacy_inventory(legacy)
    return result


def parity(db):
    queries = {
        "Application record/history parity failed.": """
            SELECT 1 FROM main.records AS r
            WHERE r.revision IS NULL OR r.revision < 1 OR NOT EXISTS (
                SELECT 1 FROM main.history AS h WHERE (h.kind,h.id,h.revision) =
                    (r.kind,r.id,r.revision) AND h.content = r.content
            ) OR r.revision != (SELECT count(*) FROM main.history AS h
                                WHERE (h.kind,h.id) = (r.kind,r.id))
        """,
        "Application history has no current record.": """
            SELECT 1 FROM main.history AS h WHERE NOT EXISTS (
                SELECT 1 FROM main.records AS r WHERE (r.kind,r.id) = (h.kind,h.id)
                AND h.revision BETWEEN 1 AND r.revision)
        """,
        "Request revision or event parity failed.": """
            SELECT 1 FROM intake.requests AS r WHERE NOT EXISTS (
                SELECT 1 FROM intake.revisions AS v WHERE (v.actor,v.request_id,v.number) =
                    (r.actor,r.id,r.revision)
            ) OR r.revision != (SELECT count(*) FROM intake.revisions AS v
                                WHERE (v.actor,v.request_id) = (r.actor,r.id))
               OR 1 != (SELECT min(v.number) FROM intake.revisions AS v
                        WHERE (v.actor,v.request_id) = (r.actor,r.id))
               OR r.revision != (SELECT max(v.number) FROM intake.revisions AS v
                                 WHERE (v.actor,v.request_id) = (r.actor,r.id))
               OR r.state IS NOT (SELECT e.state FROM intake.events AS e
                                  WHERE (e.actor,e.request_id) = (r.actor,r.id)
                                  ORDER BY e.seq DESC LIMIT 1)
        """,
        "Request lookup differs from its stored request.": """
            SELECT 1 FROM main.records AS r
            WHERE r.kind = 'request' AND NOT EXISTS (
                SELECT 1 FROM intake.requests AS q WHERE q.id = r.id
                AND q.actor = json_extract(r.content, '$.principal') AND q.state = r.status)
        """,
        "Priority references a missing request target.": """
            SELECT 1 FROM main.records AS r WHERE r.kind = 'priority'
            AND NOT EXISTS (SELECT 1 FROM intake.targets AS t WHERE t.id = r.id)
        """,
    }
    for message, query in queries.items():
        require(db.execute(query).fetchone() is None, message, 409)
    for key, domain, owner, status, revision, content in db.execute(
            "SELECT id,domain,owner,status,revision,content FROM main.records"):
        row = json.loads(content)
        require(isinstance(row, dict) and (key, domain, owner, status, revision) ==
                (row.get("id"), row.get("domain"), row.get("owner"),
                 row.get("status", ""), row.get("revision")), "Record metadata mismatch.", 409)


def check_stores(db, schemas):
    for name in STORES:
        check_schema(db, name, schemas[name])
        integrity(db, name)
    parity(db)


def expected_hash(value):
    require(isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value),
            "A lowercase SHA-256 digest is required.")
    return value


def compare(data, key, actual):
    if key in data:
        require(expected_hash(data[key]) == actual, "Stale inventory or snapshot.", 409)


def check_evidence(home, entries):
    require(isinstance(entries, dict), "Evidence must map relative paths to digests.")
    for name, expected in entries.items():
        require(not Path(name).is_absolute(), "Unsafe evidence reference.")
        path = storage_path(home / name)
        require(path != home and path.is_relative_to(home), "Unsafe evidence reference.")
        require(path.exists(), "Referenced evidence is missing.", 409)
        private(path)
        with path.open("rb") as stream:
            require(expected_hash(expected) == file_digest(stream), "Evidence digest differs.", 409)
    return len(entries)


def repository(ctx, data):
    action = data.get("action", "verify")
    require(action in ("verify", "install", "migrate"), "Unknown repository action.")
    require(action == "verify" or not data.keys() & {"inventory", "revision"},
            "Use verify for comparison against a prior inventory.")
    with reference(ctx.home) as schemas, open_stores(ctx, initialize=action != "verify") as (db, legacy):
        if action != "verify":
            if not schema(db, "intake") and db.execute("PRAGMA intake.user_version").fetchone()[0] == 0:
                initialize_requests(db)
            for name in STORES:
                check_schema(db, name, schemas[name], migrate=action == "migrate")
                if action == "migrate":
                    db.execute(f"PRAGMA {name}.user_version=1")
        check_stores(db, schemas)
        result = inventory(db, legacy, schemas)
        revision = digest(result)
        compare(data, "revision", revision)
        require("inventory" not in data or data["inventory"] == result, "Inventory differs.", 409)
        evidence = check_evidence(ctx.home, data.get("evidence", {}))
    return {"action": action, "revision": revision, "inventory": result, "evidenceChecked": evidence}


def rebuild(ctx, data):
    require(data.get("scope", "instance") == "instance", "Indexes have instance scope.")
    selected = data.get("kind", "all")
    require(selected in ("all", "application", "requests"), "Unknown index kind.")
    with reference(ctx.home) as schemas, open_stores(ctx) as (db, legacy):
        for name in STORES:
            check_schema(db, name, schemas[name], rebuild=True)
        before = inventory(db, legacy, schemas)
        compare(data, "snapshot", digest(before))
        rebuilt = []
        for name, kind in (("main", "application"), ("intake", "requests")):
            if selected not in ("all", kind):
                continue
            current = schema(db, name)
            for index, (entry, sql) in schemas[name].items():
                if entry != "index":
                    continue
                require(index not in current or current[index][0] == "index", "Index name collision.", 409)
                db.execute(f"DROP INDEX IF EXISTS {name}.{index}")
                db.execute(sql.replace("CREATE INDEX ", f"CREATE INDEX {name}.", 1))
                rebuilt.append(f"{kind}.{index}")
        check_stores(db, schemas)
        after = inventory(db, legacy, schemas)
        require(before == after, "Rebuild changed the stored data.", 409)
    return {"rebuilt": rebuilt, "snapshot": digest(after), "inventory": after, "parity": True}


def file_digest(stream):
    return hashlib.file_digest(stream, "sha256").hexdigest()


def describe_file(path):
    with path.open("rb") as stream:
        return {"bytes": os.fstat(stream.fileno()).st_size, "sha256": file_digest(stream)}


def copy_database(source, name, path, objects):
    with write_private(path):
        pass
    with closing(sqlite3.connect(path, isolation_level=None)) as target:
        target.execute("PRAGMA trusted_schema=OFF")
        target.execute("BEGIN")
        for kind, sql in objects.values():
            if kind == "table":
                target.execute(sql)
        for table, (kind, _) in objects.items():
            if kind != "table" or table in {"sessions", "receipts"}:
                continue
            where = without_credentials(name, table)
            rows = source.execute(f"SELECT rowid, * FROM {name}.{table} NOT INDEXED {where} ORDER BY rowid")
            # INTEGER PRIMARY KEY columns alias rowid and already carry its original value.
            explicit_rowid = table not in {"audit", "records", "events"}
            if not explicit_rowid:
                rows = source.execute(f"SELECT * FROM {name}.{table} NOT INDEXED {where} ORDER BY rowid")
            columns = ",".join("?" for _ in rows.description)
            rowid = "(rowid," + ",".join(column[0] for column in rows.description[1:]) + ")" if explicit_rowid else ""
            target.executemany(f"INSERT INTO {table}{rowid} VALUES ({columns})", rows)
        for kind, sql in objects.values():
            if kind == "index":
                target.execute(sql)
        target.execute("PRAGMA user_version=1")
        target.commit()


def portable(db, legacy):
    for table in ("records", "history"):
        kinds = {row[0] for row in db.execute(f"SELECT DISTINCT kind FROM main.{table}")}
        require(kinds <= RECORD_KINDS, "Backup policy does not cover every application record kind.", 409)
    if isinstance(legacy, dict):
        return {key: value for key, value in legacy.items() if key not in LEGACY_EPHEMERAL}
    return legacy


@contextmanager
def staged_backup(archive, expected, work, schemas):
    private(archive)
    with archive.open("rb") as stream:
        actual = file_digest(stream)
        require(actual == expected, "Backup digest differs.", 409)
        stream.seek(0)
        with ZipFile(stream) as package:
            members = package.infolist()
            require(sorted(item.filename for item in members) == sorted([MANIFEST, *SCHEMAS])
                    and all(item.compress_type == ZIP_STORED and not item.flag_bits & 1 for item in members),
                    "Unexpected backup members or encoding.", 409)
            require(package.getinfo(MANIFEST).file_size <= 65536, "Backup manifest too large.", 409)
            manifest = json.loads(package.read(MANIFEST))
            require(isinstance(manifest, dict) and manifest.keys() ==
                    {"format", "scope", "schemas", "members", "inventory"}
                    and manifest["format"] == FORMAT and manifest["scope"] == "instance"
                    and manifest["schemas"] == SCHEMAS, "Unsupported backup manifest.", 409)
            observed = {}
            for name in SCHEMAS:
                with write_private(work / name) as output, package.open(name) as member:
                    shutil.copyfileobj(member, output)
                observed[name] = describe_file(work / name)
            require(observed == manifest["members"], "Backup member integrity check failed.", 409)
        stream.seek(0)
        require(file_digest(stream) == actual, "Backup changed during verification.", 409)
    legacy = legacy_state((work / LEGACY).read_bytes())
    with closing(sqlite3.connect((work / APPLICATION).as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("ATTACH DATABASE ? AS intake", ((work / REQUESTS).as_uri() + "?mode=ro",))
        check_stores(db, schemas)
        require(portable(db, legacy) == legacy
                and all(db.execute(f"SELECT 1 FROM main.{table} WHERE kind='accountKey' LIMIT 1").fetchone() is None
                        for table in ("records","history"))
                and all(db.execute(f"SELECT 1 FROM main.{table} LIMIT 1").fetchone() is None
                        for table in ("sessions", "receipts")), "Backup contains ephemeral state.", 409)
        require(inventory(db, legacy, schemas) == manifest["inventory"], "Backup data lacks parity.", 409)
    yield manifest


def backup(ctx, data):
    require(data.get("scope") == "instance", "Explicit instance scope is required.")
    archive = endpoint(data, "destination", ctx.home)
    new_path(archive)
    with reference(ctx.home) as schemas, TemporaryDirectory(prefix=".backup-", dir=archive.parent) as tmp:
        work = Path(tmp)
        with open_stores(ctx) as (db, legacy):
            check_stores(db, schemas)
            legacy = portable(db, legacy)
            manifest = {"format": FORMAT, "scope": "instance", "schemas": SCHEMAS,
                        "inventory": inventory(db, legacy, schemas, portable_only=True)}
            audit = table_summary(db, "main", "audit")
            for name, filename in STORES.items():
                copy_database(db, name, work / filename, schemas[name])
            with closing(sqlite3.connect(work / APPLICATION)) as copy:
                require(table_summary(copy, "main", "audit") == audit, "Audit copy lacks parity.", 409)
            with write_private(work / LEGACY) as output:
                output.write(legacy_bytes(legacy))
        manifest["members"] = {name: describe_file(work / name) for name in SCHEMAS}
        pending = work / "backup.zip"
        with write_private(pending) as stream:
            with ZipFile(stream, "w", compression=ZIP_STORED) as package:
                package.writestr(MANIFEST, canonical(manifest))
                for name in SCHEMAS:
                    package.write(work / name, name)
            stream.flush()
            os.fsync(stream.fileno())
        receipt = describe_file(pending)
        verification = work / "verify"
        verification.mkdir(mode=0o700)
        with staged_backup(pending, receipt["sha256"], verification, schemas):
            pass
        # The staging directory owns the only existing link. Publish atomically.
        os.link(pending, archive)
        pending.unlink()
        confirm_publication(archive.parent)
    return dict(receipt, scope="instance", manifest=manifest)


def verify_or_restore(ctx, data, *, restore):
    archive = endpoint(data, "backup", ctx.home)
    expected = expected_hash(data.get("sha256"))
    target = endpoint(data, "target", ctx.home) if restore else None
    if restore:
        require(data.get("restricted") is True, "Explicit restricted restore is required.")
        field(data, "authority", 512)
        mode = data.get("mode", "restore")
        require(mode in ("restore", "rollback"), "Unknown recovery mode.")
        require(mode != "rollback" or "schemas" in data, "Rollback requires the target software schemas.")
        requested = data.get("schemas", SCHEMAS)
        require(isinstance(requested, dict) and requested.keys() == SCHEMAS.keys()
                and all(type(version) is int for version in requested.values()), "Invalid target schemas.")
        require(not target.is_relative_to(archive) and not archive.is_relative_to(target),
                "Use a separate restore target.")
        new_path(target)
    root = target.parent if restore else archive.parent
    with reference(root) as schemas, TemporaryDirectory(prefix=".recovery-", dir=root) as tmp:
        work = Path(tmp)
        payload = work / "preview"
        payload.mkdir(mode=0o700)
        members = work / "members"
        members.mkdir(mode=0o700)
        with staged_backup(archive, expected, members, schemas) as manifest:
            require("inventory" not in data or data["inventory"] == manifest["inventory"],
                    "Backup inventory differs.", 409)
            if restore:
                require(requested == manifest["schemas"],
                        "Backup does not match the requested software schema.", 409)
                result = {"sha256": expected, "scope": "instance", "status": "restricted",
                          "mode": mode, "authority": data["authority"],
                          "manifest": manifest, "reconciliation": RECONCILE}
                for name in SCHEMAS:
                    # Inert names and no credentials. Serving this directory cannot read the snapshots.
                    member = payload / (name + ".snapshot")
                    (members / name).rename(member)
                    with member.open("rb") as stream:
                        os.fsync(stream.fileno())
                with write_private(payload / "RECONCILIATION.json") as stream:
                    stream.write(canonical(result).encode() + b"\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                sync_directory(payload)
                publish_instance(payload, target)
                confirm_publication(target.parent)
                return result
    return {"sha256": expected, "verified": True, "manifest": manifest, "reconciliation": RECONCILE}


def handle(ctx, data):
    require(ctx.actor.get("kind") == "operator" and ctx.user == "local",
            "Local maintenance operator required.", 403)
    require(ctx.domain == "general", "Maintenance has instance scope.", 403)
    require(not ctx.db.in_transaction and ctx.db.isolation_level is None,
            "Maintenance requires autocommit at entry.", 503)
    require(ctx.op in INPUTS, "Unknown maintenance operation.", 404)
    require(isinstance(data, dict) and data.keys() <= INPUTS[ctx.op], "Unexpected maintenance input.")
    try:
        instance_path(ctx.home)
        private(ctx.home, directory=True)
        if ctx.op == "O22":
            return rebuild(ctx, data)
        if ctx.op == "O23":
            return repository(ctx, data)
        if ctx.op == "O24":
            return backup(ctx, data)
        return verify_or_restore(ctx, data, restore=ctx.op == "O26")
    except FileNotFoundError:
        raise Problem(409, "A required maintenance file or directory is missing.") from None
    except (FileExistsError, RecoveryError) as error:
        raise Problem(409, "Maintenance destination exists or publication could not be confirmed.") from error
    except (BadZipFile, UnicodeError, ValueError, RecursionError, sqlite3.IntegrityError):
        raise Problem(409, "Maintenance data is invalid.") from None
    except (OSError, sqlite3.Error):
        raise Problem(503, "Maintenance storage is unavailable or has inconsistent data.") from None

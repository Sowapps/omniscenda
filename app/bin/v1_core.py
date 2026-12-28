"""Shared, revision-checked repository for the online application. No network I/O."""
import hashlib
import json
import os
import re
import secrets
import sqlite3
import time
from pathlib import Path


class Problem(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def require(condition, message, status=400):
    if not condition:
        raise Problem(status, message)


def catalogue_seconds():
    """How long one reading of the installed catalogue may take: 8 seconds for a visitor. The editorial command sets more."""
    import os
    value = os.environ.get("OS_CATALOGUE_SECONDS", "8")
    return min(120, max(8, int(value))) if value.isdecimal() else 8


def catalogue_env(home):
    """Keep the PHP reader on the same edition as the Python caller."""
    env = {"OS_PRIVATE_HOME": str(home), "PATH": os.environ.get("PATH", os.defpath)}
    return env | {key: os.environ[key] for key in ("OS_KNOWLEDGE_HOME", "OS_KNOWLEDGE_ORIGIN", "OS_PAGE_CACHE") if key in os.environ}


def installed_reading(read):
    """Read the installed catalogue again when a delivery replaced it meanwhile. Only the editorial command does."""
    import subprocess
    import time
    seconds = catalogue_seconds()
    end = time.monotonic() + seconds
    for wait in (1, 2, 4, None):
        try:
            return read(max(1, end - time.monotonic()))
        except (OSError, ValueError, subprocess.SubprocessError):
            if wait is None or seconds == 8 or time.monotonic() + wait >= end:
                raise
        time.sleep(wait)


def identifier(value):
    require(isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,127}", value),
            "Invalid identifier.")
    return value


def field(data, name, maximum=4096):
    value = data.get(name)
    require(isinstance(value, str) and value.strip() and len(value) <= maximum, f"Invalid {name}.")
    return value


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def new_id(prefix):
    return prefix + "-" + secrets.token_hex(12)


def connect(home, *, migrate=False, readonly=False, initialize=True):
    # The standalone decoder ships the pure helpers in this module only.
    from storage_path import instance_path, sqlite_path

    try:
        home = instance_path(home)
        path = sqlite_path(home / "application.sqlite")
    except (OSError, ValueError) as error:
        raise Problem(503, "Private instance required. Check the configured storage path.") from error
    require(home.stat().st_uid == os.geteuid()
            and home.stat().st_mode & 0o077 == 0, "Private instance required.", 503)
    require(not path.exists() or (
        path.is_file() and path.stat().st_nlink == 1 and path.stat().st_uid == os.geteuid()
        and path.stat().st_mode & 0o077 == 0), "Unsafe application store.", 503)
    if not initialize or readonly:
        require(path.is_file(), "Application store unavailable. Prepare the instance explicitly.", 503)
    previous = os.umask(0o077)
    try:
        mode = "ro" if readonly else "rwc" if initialize else "rw"
        db = sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True, timeout=4, isolation_level=None)
    finally:
        os.umask(previous)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    version = db.execute("PRAGMA user_version").fetchone()[0]
    require(version <= 1, "Application upgrade required.", 503)
    if not version:
        if readonly or not initialize:
            db.close()
            raise Problem(409, "A versioned application store is required.")
        if db.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchone():
            if migrate:
                return db
            db.close()
            raise Problem(409, "Unversioned instance. Verify the schema with repository:verify before migration.")
        db.executescript("""
        BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS records(
            seq INTEGER PRIMARY KEY, kind TEXT, id TEXT, domain TEXT, owner TEXT,
            status TEXT, revision INTEGER, content TEXT, UNIQUE(kind,id));
        CREATE INDEX IF NOT EXISTS queue ON records(kind,domain,status,seq);
        CREATE INDEX IF NOT EXISTS owned ON records(kind,owner,seq);
        CREATE TABLE IF NOT EXISTS history(
            kind TEXT, id TEXT, revision INTEGER, actor TEXT, operation TEXT,
            changed INTEGER, content TEXT, PRIMARY KEY(kind,id,revision));
        CREATE TABLE IF NOT EXISTS audit(
            seq INTEGER PRIMARY KEY, at INTEGER, actor TEXT, operation TEXT,
            domain TEXT, target TEXT, result INTEGER, duration_ms INTEGER);
        CREATE INDEX IF NOT EXISTS period ON audit(domain,at);
        CREATE TABLE IF NOT EXISTS receipts(
            actor TEXT, token TEXT, binding TEXT, result TEXT, PRIMARY KEY(actor,token));
        CREATE TABLE IF NOT EXISTS sessions(
            token TEXT PRIMARY KEY, principal TEXT, fingerprint TEXT, expires INTEGER);
        PRAGMA user_version=1;
        COMMIT;
        """)
    return db


class Context:
    """Transport supplies a verified actor and checks the operation against this domain."""

    def __init__(self, db, home, actor, op, domain="general", now=None):
        self.db = db
        self.home = Path(home)
        self.actor = actor
        self.op = op
        self.domain = identifier(domain)
        self.now = int(time.time()) if now is None else now

    @property
    def user(self):
        return self.actor["id"]

    @property
    def admin(self):
        return self.actor.get("founder") is True

    def _current(self, kind, data):
        # Apply preserved human limits to all consumers of pre-mandate evidence.
        # Explicit historical revisions below remain the original audit record.
        if kind == "evidence" and data and "humanRights" not in data and data.get("authenticated"):
            from v1_drafts import protected_evidence
            return protected_evidence(self, data)
        return data

    def get(self, kind, key, revision=None, *, optional=False, global_scope=False):
        args = [kind, identifier(key)]
        query = "SELECT content FROM records WHERE kind=? AND id=?"
        if revision is not None:
            query = "SELECT content FROM history WHERE kind=? AND id=? AND revision=?"
            args.append(revision)
        row = self.db.execute(query, args).fetchone()
        data = json.loads(row[0]) if row else None
        if data and not global_scope and data["domain"] != self.domain:
            data = None
        require(data is not None or optional, "Record unavailable.", 404)
        return self._current(kind, data) if revision is None else data

    def save(self, kind, key, data, expected=0, *, global_scope=False):
        """Create at 0. Updates require the exact current revision. Never trust client metadata."""
        old = self.get(kind, key, optional=True, global_scope=global_scope)
        require(type(expected) is int and (old["revision"] if old else 0) == expected,
                "Revision conflict.", 409)
        domain = old["domain"] if old else self.domain
        owner = old["owner"] if old else self.user
        data = dict(data, id=key, revision=expected+1, domain=domain, owner=owner, updated=self.now)
        raw = canonical(data)
        status = data.get("status", "")
        require(isinstance(status, str), "Invalid status.")
        try:
            if old:
                self.db.execute("UPDATE records SET revision=?,status=?,content=? WHERE kind=? AND id=?",
                                (expected+1, status, raw, kind, key))
            else:
                self.db.execute("INSERT INTO records(kind,id,domain,owner,status,revision,content) VALUES(?,?,?,?,?,?,?)",
                                (kind, key, domain, owner, status, 1, raw))
            self.db.execute("INSERT INTO history VALUES(?,?,?,?,?,?,?)",
                            (kind, key, expected+1, self.user, self.op, self.now, raw))
        except sqlite3.IntegrityError:
            raise Problem(409, "Identity or revision conflict.") from None
        return data

    def scan(self, kind, *, owner=None, status=None, after=0, global_scope=False):
        query = "SELECT seq,content FROM records WHERE kind=? AND seq>?"
        args = [kind, after]
        for col, value in (("domain", None if global_scope else self.domain), ("owner", owner), ("status", status)):
            if value is not None:
                query += f" AND {col}=?"
                args.append(value)
        for seq, raw in self.db.execute(query + " ORDER BY seq", args):
            yield seq, self._current(kind, json.loads(raw))

    def page(self, kind, params, *, visible=lambda item: True, **filters):
        limit, cursor = int(params.get("limit", 30)), int(params.get("cursor", 0))
        require(0 < limit <= 100 and 0 <= cursor < 2**63, "Invalid page.")
        items = []
        last = None
        for seq, item in self.scan(kind, after=cursor, **filters):
            if not visible(item):
                continue
            if len(items) == limit:
                return {"items": items, "next": str(last)}
            items.append(item)
            last = seq
        return {"items": items, "next": None}

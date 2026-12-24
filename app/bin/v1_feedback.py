"""Private, categorized conclusions for V1 attempts."""

from contextlib import closing, contextmanager
import os
from pathlib import Path
import re
import sqlite3
import stat
from time import time
from uuid import uuid4


ROLES = ("author", "reviewer", "validator", "worker", "operator", "founder")
OUTCOMES = ("success", "limited", "insufficient", "failed", "abandoned")
CATEGORIES = (
    "completion", "instruction-limit", "tool-limit", "insufficient-research",
    "coverage-gap", "access-limit", "budget-limit", "error", "abandonment", "recusal",
)
SEVERITIES = ("info", "low", "medium", "high", "critical")
PURGE_LIMIT = 100

_ATTEMPT = re.compile(r"attempt-(?:[0-9a-f]{24}|[0-9a-f]{64})")
_KEY = re.compile(r"feedback-[0-9a-f]{32}")
_APPLICATION_ID = 0x4F534642  # OSFB
_VERSION = 1
_SCHEMA = (
    """CREATE TABLE signals (
           key TEXT PRIMARY KEY NOT NULL,
           role TEXT NOT NULL, outcome TEXT NOT NULL,
           category TEXT NOT NULL, severity TEXT NOT NULL,
           resolved_at INTEGER,
           UNIQUE(role, outcome, category, severity)
       ) WITHOUT ROWID""",
    """CREATE TABLE occurrences (
           key TEXT NOT NULL REFERENCES signals(key),
           attempt TEXT NOT NULL, recorded_at INTEGER NOT NULL,
           PRIMARY KEY(key, attempt)
       ) WITHOUT ROWID""",
    """CREATE INDEX resolved_signals ON signals(resolved_at, key)
       WHERE resolved_at IS NOT NULL""",
    "CREATE INDEX occurrence_history ON occurrences(key, recorded_at, attempt)",
)


def _private(path, *, directory=False):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    correct_type = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)
    if (not correct_type or info.st_uid != os.geteuid() or info.st_mode & 0o077
            or (not directory and info.st_nlink != 1)):
        raise PermissionError("Owner-only feedback path required.")
    return True


def _database(home, create):
    if (not isinstance(home, Path) or not home.is_absolute() or home.resolve() != home
            or not _private(home, directory=True)):
        raise PermissionError("Private instance required for feedback.")

    from storage_path import instance_path
    instance_path(home)
    directory = home / "feedback"
    if not _private(directory, directory=True):
        if not create:
            return None
        directory.mkdir(mode=0o700, exist_ok=True)
        _private(directory, directory=True)

    path = directory / "journal.sqlite3"
    for suffix in ("-journal", "-wal", "-shm"):
        _private(directory / (path.name + suffix))
    if create and not _private(path):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass  # Another recorder created the database file.
        else:
            os.close(fd)
    return path if _private(path) else None


def _ready(db, create):
    identity = db.execute("PRAGMA application_id").fetchone()[0]
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if (identity, version) == (_APPLICATION_ID, _VERSION):
        return True
    if identity or version or db.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchone():
        raise sqlite3.DatabaseError("Unsupported feedback journal format.")
    if not create:
        return False
    for statement in _SCHEMA:
        db.execute(statement)
    db.execute(f"PRAGMA application_id = {_APPLICATION_ID}")
    db.execute(f"PRAGMA user_version = {_VERSION}")
    return True


@contextmanager
def _transaction(home, *, write=False, create=False):
    path = _database(home, create)
    if path is None:
        yield None
        return
    # Allow SQLite to recover a hot rollback journal even on a summary call.
    uri = path.as_uri() + "?mode=rw"
    with closing(sqlite3.connect(uri, uri=True, timeout=5, isolation_level=None)) as db:
        db.execute("PRAGMA trusted_schema = OFF")
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA synchronous = EXTRA")
        db.execute("PRAGMA secure_delete = ON")
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        with db:
            if db.execute("PRAGMA journal_mode").fetchone()[0] != "delete":
                raise sqlite3.DatabaseError("Feedback journal requires SQLite DELETE mode.")
            yield db if _ready(db, create) else None


def record(home, *, attempt, role, outcome, category, severity):
    """Record one conclusion and return its aggregate key."""
    if type(attempt) is not str or not _ATTEMPT.fullmatch(attempt):
        raise ValueError("Invalid feedback attempt identifier.")
    for name, value, choices in (
        ("role", role, ROLES), ("outcome", outcome, OUTCOMES),
        ("category", category, CATEGORIES), ("severity", severity, SEVERITIES),
    ):
        if type(value) is not str or value not in choices:
            raise ValueError(f"Invalid feedback {name}.")

    dimensions = role, outcome, category, severity
    with _transaction(home, write=True, create=True) as db:
        row = db.execute("""
            SELECT key FROM signals
            WHERE role = ? AND outcome = ? AND category = ? AND severity = ?
        """, dimensions).fetchone()
        if row is None:
            key = "feedback-" + uuid4().hex
            db.execute("""
                INSERT INTO signals(key, role, outcome, category, severity) VALUES (?, ?, ?, ?, ?)
            """, (key, *dimensions))
        else:
            key = row[0]
        added = db.execute("""
            INSERT INTO occurrences(key, attempt, recorded_at) VALUES (?, ?, ?)
            ON CONFLICT(key, attempt) DO NOTHING
        """, (key, attempt, int(time()))).rowcount
        if added:
            db.execute("UPDATE signals SET resolved_at = NULL WHERE key = ? AND resolved_at IS NOT NULL", (key,))
        return key


def summary(home):
    """Return a consistent snapshot of all retained groups and attempt references."""
    groups = []
    with _transaction(home) as db:
        if db is None:
            return groups
        for key, role, outcome, category, severity, resolved_at in db.execute("""
            SELECT key, role, outcome, category, severity, resolved_at FROM signals
            ORDER BY role, outcome, category, severity
        """):
            rows = db.execute("""
                SELECT attempt, recorded_at FROM occurrences WHERE key = ? ORDER BY recorded_at, attempt
            """, (key,)).fetchall()
            groups.append(dict(key=key, role=role, outcome=outcome, category=category, severity=severity,
                               resolved_at=resolved_at, count=len(rows), attempts=[row[0] for row in rows],
                               first_seen=rows[0][1], last_seen=rows[-1][1]))
    return groups


def resolve(home, key):
    """Close the current group, returning whether its state changed."""
    if type(key) is not str or not _KEY.fullmatch(key):
        raise ValueError("Invalid feedback group key.")
    with _transaction(home, write=True) as db:
        return db is not None and db.execute("""
            UPDATE signals SET resolved_at = ? WHERE key = ? AND resolved_at IS NULL
        """, (int(time()), key)).rowcount == 1


def purge(home, older_than):
    """Remove up to PURGE_LIMIT occurrences from older resolved groups."""
    if type(older_than) is not int or not 0 <= older_than < 2**63:
        raise ValueError("Invalid feedback cutoff in Unix seconds.")
    removed = 0
    with _transaction(home, write=True) as db:
        if db is None:
            return removed
        keys = db.execute("""
            SELECT key FROM signals WHERE resolved_at < ? ORDER BY resolved_at, key LIMIT ?
        """, (older_than, PURGE_LIMIT)).fetchall()
        for (key,) in keys:
            attempts = db.execute("""
                SELECT attempt FROM occurrences WHERE key = ? ORDER BY attempt LIMIT ?
            """, (key, PURGE_LIMIT - removed)).fetchall()
            db.executemany("DELETE FROM occurrences WHERE key = ? AND attempt = ?",
                           ((key, attempt) for (attempt,) in attempts))
            db.execute("""
                DELETE FROM signals WHERE key = ? AND NOT EXISTS (SELECT 1 FROM occurrences WHERE key = ?)
            """, (key, key))
            removed += len(attempts)
            if removed == PURGE_LIMIT:
                break
    return removed


def conclude(home, *, identity, role, outcome, category=None):
    """Map application identifiers to an opaque, repeatable local attempt reference."""
    from v1_core import digest
    defaults = {"success": ("completion", "info"), "limited": ("tool-limit", "medium"),
                "insufficient": ("coverage-gap", "medium"), "failed": ("error", "high"),
                "abandoned": ("abandonment", "high")}
    default, severity = defaults[outcome]
    return record(Path(home), attempt="attempt-" + digest(identity), role=role, outcome=outcome,
                  category=category or default, severity=severity)

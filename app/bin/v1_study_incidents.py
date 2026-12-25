"""Private operational outbox. Transports run outside the application."""
from contextlib import contextmanager
import fcntl
import os
import time
from uuid import uuid4

from storage_path import storage_path
from v1_core import require
from v1_investigation import folder, private_json, read_private
from v1_study_diagnostics import failure


RECIPIENTS = ("supervisor", "operator")
TECHNICAL = {"incomplete-inspection", "incomplete-findings", "no-progress"}


@contextmanager
def locked(home):
    directory = folder(home)
    directory.mkdir(mode=0o700, exist_ok=True)
    info = directory.stat()
    require(info.st_uid == os.geteuid() and not info.st_mode & 0o077, "Private incident queue required.")
    path = storage_path(directory / "incidents.json")
    fd = os.open(storage_path(directory / "incidents.lock"), os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield path, read_private(path) if path.exists() else {}
    finally:
        os.close(fd)


def report(home, action, reason, *, resolved=False):
    """Coalesce identical faults until the corresponding operation succeeds."""
    with locked(home) as (path, rows):
        if resolved:
            changed = False
            for item in rows.values():
                if item["action"] == action and not item["resolved"]:
                    item["resolved"] = True
                    changed = True
            if changed:
                private_json(path, rows)
            return
        require(reason in TECHNICAL or reason in ("expired", "interrupted", "technical", "resource"),
                "Unrecognized incident.")
        for item in rows.values():
            if not item["resolved"] and item["action"] == action and item["reason"] == reason:
                return item["id"]
        event = str(uuid4())
        rows[event] = dict(id=event, action=action, reason=reason, created=int(time.time()),
                           resolved=False, pending=list(RECIPIENTS))
        private_json(path, rows)
        return event


def pending(home, recipient):
    require(recipient in RECIPIENTS, "Unknown recipient.")
    with locked(home) as (_, rows):
        return [{k:v for k,v in item.items() if k != "pending"}
                for item in rows.values() if recipient in item["pending"]]


def acknowledge(home, recipient, event):
    """Acknowledge one recipient after confirmed delivery, including a lost local reply."""
    with locked(home) as (path, rows):
        require(recipient in RECIPIENTS and event in rows, "Unknown incident or recipient.")
        if recipient in rows[event]["pending"]:
            rows[event]["pending"].remove(recipient)
            private_json(path, rows)


@contextmanager
def monitor(home, action):
    outcome = {}
    try:
        yield outcome
    except (Exception, KeyboardInterrupt) as error:
        reason = "technical"
        if str(error) == "Commission expired.":
            reason = "expired"
        elif isinstance(error, (KeyboardInterrupt, InterruptedError)):
            reason = "interrupted"
        elif failure(error) in ("quota_exhausted", "quota_reserve"):
            reason = "resource"
        try:
            report(home, action, reason)
        except Exception:
            error.add_note("Incident storage unavailable. Notify both recipients from supervision.")
        raise
    else:
        reason = outcome.get("reason")
        report(home, action, reason, resolved=reason not in TECHNICAL)

r"""One-shot scheduler for a disposable Omniscenda fixture on Linux.

Use --home before the subcommand. All commands simulate unless --commit is
given. The instance must have research/disposable containing "fixture\n".
The JSON plan has id, topic, domain (tower or music), start and expires
(UTC YYYY-MM-DDTHH:MM:SSZ), interval_seconds (null for one shot), priority
(higher first), status (active, paused or stopped), and optional skip (UTC
slots). Apply the whole plan with an expected revision (0 creates it).

Only the latest slot can be due after sleep. A skip suppresses that slot.
Expiry is exclusive, and stop is final for a plan ID. Pause, stop, and edits
govern future dispatches. Cases already queued belong to the native service.
Use status for the occurrence ID and revision required by run. A run with
--commit and an active local founder grant enqueues at most one case. There
is no worker or provider call.

The instance-wide budget measures dispatch reservations in fixed UTC periods
anchored to the Unix epoch. An uncertain reservation retains its debit.
Reconcile checks the exact native receipt without replaying researchstart.
Without a receipt an operator can close the reservation as charged, giving
a reason. Keep the fixture store and its scheduler ledger together.
"""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import time
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
from storage_path import instance_path, storage_path

LEDGER = "schedule.json"
PLATFORM = Path(__file__).resolve().parents[1]
UTC = "%Y-%m-%dT%H:%M:%SZ"
CONFIG_REVISION = re.compile(r"[0-9a-f]{64}")
PLAN_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
# Receipt lookup uses the native service lock and authority check.


def utc_seconds(value):
    if not isinstance(value, str):
        raise ValueError("A UTC timestamp is required.")
    parsed = datetime.strptime(value, UTC).replace(tzinfo=timezone.utc)
    if parsed.strftime(UTC) != value or parsed.year < 1970:
        raise ValueError("Use UTC YYYY-MM-DDTHH:MM:SSZ from 1970 onwards.")
    return int(parsed.timestamp())


def utc_text(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).strftime(UTC)


def unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("Duplicate JSON member.")
        value[key] = item
    return value


def private_stat(info, kind):
    if not kind(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise ValueError("An owned, private fixture path is required.")
    if kind is stat.S_ISREG and info.st_nlink != 1:
        raise ValueError("A fixture file must have exactly one link.")
    return info


def read_private(directory, name, size=-1):
    descriptor = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    with os.fdopen(descriptor, "rb") as stream:
        private_stat(os.fstat(stream.fileno()), stat.S_ISREG)
        return stream.read(size)


@contextmanager
def locked_fixture(home, commit):
    home = instance_path(home)
    for path in (home, home / "data", home / "keys"):
        private_stat(path.lstat(), stat.S_ISDIR)
    research = storage_path(home / "research")
    descriptor = os.open(research, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        private_stat(os.fstat(descriptor), stat.S_ISDIR)
        fcntl.flock(descriptor, fcntl.LOCK_EX if commit else fcntl.LOCK_SH)
        if read_private(descriptor, "disposable", 9) != b"fixture\n":
            raise ValueError("The instance marker must contain fixture followed by a newline.")
        yield descriptor
    finally:
        # A child keeps this lock if the scheduler dies before the child exits.
        os.close(descriptor)


def read_ledger(directory):
    try:
        value = json.loads(read_private(directory, LEDGER), object_pairs_hook=unique_object)
    except FileNotFoundError:
        return None
    if not isinstance(value, dict) or value.get("schema") != 1:
        raise ValueError("Unsupported scheduler ledger.")
    return value


def save(directory, state):
    temporary = f".schedule-{uuid.uuid4()}.pending"
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600,
                         dir_fd=directory)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(state, stream, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, LEDGER, src_dir_fd=directory, dst_dir_fd=directory)
        os.fsync(directory)
    finally:
        try:
            os.unlink(temporary, dir_fd=directory)
        except FileNotFoundError:
            pass


def data_identity(home):
    info = private_stat((home / "data").lstat(), stat.S_ISDIR)
    return [info.st_dev, info.st_ino]


def plan_from(path):
    path = storage_path(path, relative=True)
    plan = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    required = {"id", "topic", "domain", "start", "expires", "interval_seconds", "priority", "status"}
    if not isinstance(plan, dict) or not required <= plan.keys() <= required | {"skip"}:
        raise ValueError("Invalid plan fields.")
    if not isinstance(plan["id"], str) or not PLAN_ID.fullmatch(plan["id"]):
        raise ValueError("Invalid plan ID.")
    topic = plan["topic"]
    if not isinstance(topic, str) or not topic.strip() or len(topic.strip()) > 256 or len(topic.encode()) > 512:
        raise ValueError("Expected a non-empty topic within the native research limits.")
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", topic):
        raise ValueError("Invalid topic control character.")
    if plan["domain"] not in ("tower", "music") or plan["status"] not in ("active", "paused", "stopped"):
        raise ValueError("Invalid domain or status.")
    if type(plan["priority"]) is not int:
        raise ValueError("Priority must be an integer.")
    start, expires = utc_seconds(plan["start"]), utc_seconds(plan["expires"])
    if start >= expires:
        raise ValueError("Expiry must be after the first slot.")
    interval = plan["interval_seconds"]
    if interval is not None and (type(interval) is not int or interval <= 0):
        raise ValueError("Interval must be a positive number of seconds or null.")
    skips = plan.get("skip", [])
    if not isinstance(skips, list):
        raise ValueError("Skip must be an array of UTC slots.")
    seconds = [utc_seconds(item) for item in skips]
    if len(set(seconds)) != len(seconds):
        raise ValueError("Duplicate skip slot.")
    for slot in seconds:
        aligned = slot == start if interval is None else (slot - start) % interval == 0
        if not start <= slot < expires or not aligned:
            raise ValueError("A skip must match a slot before expiry.")
    return {**plan, "topic": topic.strip(), "skip": sorted(skips)}


def apply(state, args, now):
    plan = plan_from(args.plan)
    previous = state["plans"].get(plan["id"], {})
    if args.expected_revision != previous.get("revision", 0):
        raise ValueError("Plan revision changed. Review the current plan.")
    if previous.get("status") == "stopped":
        raise ValueError("A stopped plan ID is final.")
    reason = args.reason.strip()
    if not reason:
        raise ValueError("A reason is required.")
    plan.update(revision=args.expected_revision + 1, changed_at=utc_text(now), reason=reason)
    state["plans"][plan["id"]] = plan
    return plan


def window(state, now):
    budget = state["budget"]
    seconds = budget["period_seconds"]
    start = now - now % seconds
    used = sum(row["period"] == start for row in state["occurrences"].values())
    return {"start": utc_text(start), "end": utc_text(start + seconds),
            "limit": budget["limit"], "reserved": used, "available": max(0, budget["limit"] - used)}


def plan_summary(state, plan, now):
    start, expiry = utc_seconds(plan["start"]), utc_seconds(plan["expires"])
    interval = plan["interval_seconds"]
    skipped = set(plan["skip"])
    rows = [row for row in state["occurrences"].values() if row["plan_id"] == plan["id"]]
    latest = max((utc_seconds(row["slot"]) for row in rows), default=-1)
    unsettled = any(row["outcome"] == "uncertain" for row in rows)
    status = plan["status"]
    summary = {"id": plan["id"], "revision": plan["revision"], "status": status, "next": None}
    if status == "stopped" or now >= expiry:
        if status != "stopped":
            summary["status"] = "expired"
        return summary
    if status == "paused":
        return summary
    slot = (start + ((now - start) // interval) * interval if interval else start) if now >= start else None
    if slot is not None and slot > latest and utc_text(slot) not in skipped:
        slot_text = utc_text(slot)
        request_id = str(uuid.uuid5(uuid.UUID(state["namespace"]), f'{plan["id"]}/{slot_text}'))
        summary["due"] = {"occurrence": request_id, "slot": slot_text, "plan_id": plan["id"],
                          "revision": plan["revision"], "priority": plan["priority"]}
    if unsettled:
        summary["status"] = "blocked_uncertain"
    if interval:
        following = max(start, start + ((max(now, latest) - start) // interval + 1) * interval)
        while following < expiry and utc_text(following) in skipped:
            following += interval
        if following < expiry:
            summary["next"] = utc_text(following)
    elif now < start and start > latest and plan["start"] not in skipped:
        summary["next"] = plan["start"]
    return summary


def preview(state, now):
    schedule = [plan_summary(state, plan, now) for plan in state["plans"].values()]
    due = [row["due"] for row in schedule if row["status"] == "active" and "due" in row]
    due.sort(key=lambda row: (-row["priority"], row["slot"], row["plan_id"]))
    return {"at": utc_text(now), "budget": window(state, now), "schedule": schedule, "due": due}


def selected(state, args, now):
    result = preview(state, now)
    if now < state["last_attempt"]:
        raise ValueError("Clock precedes the last reservation.")
    if result["budget"]["available"] <= 0:
        raise ValueError("The current dispatch budget is exhausted.")
    due = result["due"]
    if not due or due[0]["occurrence"] != args.occurrence or due[0]["revision"] != args.expected_revision:
        raise ValueError("Occurrence is stale or is not first in the eligible priority order.")
    return due[0]


def native(args, directory, operation, body):
    if not args.grant or args.grant.parent != args.home / "keys":
        raise ValueError("An active local founder key file under the instance keys directory is required.")
    private_stat(storage_path(args.grant).lstat(), stat.S_ISREG)
    action = "researchreceipt" if operation == "receipt" else operation
    command = ["php", "bin/private.php", "call", action, str(args.grant)]
    completed = subprocess.run(command, input=json.dumps(body).encode(), cwd=PLATFORM,
                               env={"PATH": os.defpath, "OS_PRIVATE_HOME": str(args.home)},
                               capture_output=True, timeout=15, pass_fds=(directory,), check=False)
    if completed.returncode:
        raise RuntimeError(f"Native {operation} failed; review the fixture grant, configuration and service limits.")
    value = json.loads(completed.stdout)
    if not isinstance(value, dict):
        raise ValueError("Invalid native response.")
    return value


def receipt(value):
    if (not isinstance(value, dict) or not isinstance(value.get("id"), str)
            or not re.fullmatch(r"Q[0-9]+", value["id"]) or type(value.get("version")) is not int
            or value.get("status") != "queued"):
        raise ValueError("Invalid native researchstart receipt.")
    return {key: value[key] for key in ("id", "version", "status")}


def dispatch(state, directory, args, now):
    existing = state["occurrences"].get(args.occurrence)
    if existing is not None:
        return {**existing, "replayed": True}
    due = selected(state, args, now)
    if not args.commit:
        return due
    current = native(args, directory, "researchpreview", {})
    config = current.get("config")
    if (not isinstance(config, dict) or config.get("mode") != "fixture"
            or not isinstance(config.get("revision"), str) or not CONFIG_REVISION.fullmatch(config["revision"])
            or type(current.get("version")) is not int):
        raise ValueError("A current native fixture configuration is required.")
    now = int(time.time())
    selected(state, args, now)
    plan = state["plans"][due["plan_id"]]
    intent = {"topic": plan["topic"], "domain": plan["domain"], "configRevision": config["revision"]}
    row = {**due, "reserved_at": utc_text(now), "period": utc_seconds(window(state, now)["start"]),
           "intent": intent, "outcome": "uncertain"}
    state["occurrences"][args.occurrence] = row
    state["last_attempt"] = now
    save(directory, state)
    before_call = int(time.time())
    if before_call < now or before_call >= utc_seconds(plan["expires"]):
        raise ValueError("Dispatch window closed after reservation. Reconcile the reservation.")
    if utc_seconds(window(state, before_call)["start"]) != row["period"]:
        raise ValueError("Budget period changed after reservation. Reconcile the reservation.")
    try:
        result = receipt(native(args, directory, "researchstart",
                                {**intent, "requestId": args.occurrence, "version": current["version"]}))
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        raise RuntimeError(f"{error} Reservation retained. Reconcile {args.occurrence}.") from None
    row.update(outcome="submitted", receipt=result, settled_at=utc_text(int(time.time())))
    save(directory, state)
    return row


def reconcile(state, directory, args):
    row = state["occurrences"].get(args.occurrence)
    if row is None:
        raise ValueError("Unknown occurrence.")
    if row["outcome"] != "uncertain" or not args.commit:
        return row
    reason = args.close_charged.strip() if args.close_charged is not None else None
    if reason == "":
        raise ValueError("A reason is required to close a charged reservation.")
    result = native(args, directory, "receipt",
                    {"requestId": args.occurrence, "intent": row["intent"]})["receipt"]
    if result is not None:
        row.update(outcome="submitted", receipt=receipt(result))
    elif reason is not None:
        row.update(outcome="closed_charged", reason=reason)
    else:
        raise ValueError("No matching native receipt. Reservation remains uncertain.")
    row["settled_at"] = utc_text(int(time.time()))
    save(directory, state)
    return row


def initialize(args):
    if args.limit <= 0 or not 1 <= args.period_seconds <= 366 * 86400:
        raise ValueError("Use a positive limit and a period from one second to 366 days.")
    return {"schema": 1, "namespace": str(uuid.uuid4()), "data_identity": data_identity(args.home),
            "budget": {"limit": args.limit, "period_seconds": args.period_seconds},
            "plans": {}, "occurrences": {}, "last_attempt": 0}


def arguments(argv):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--home", required=True, type=Path)
    commands = parser.add_subparsers(dest="operation", required=True)
    init = commands.add_parser("init")
    init.add_argument("--limit", type=int, required=True)
    init.add_argument("--period-seconds", type=int, required=True)
    edit = commands.add_parser("apply")
    edit.add_argument("plan", type=Path)
    edit.add_argument("--expected-revision", type=int, required=True)
    edit.add_argument("--reason", required=True)
    status = commands.add_parser("status")
    status.add_argument("--at", type=utc_seconds)
    run = commands.add_parser("run")
    run.add_argument("--expected-revision", type=int, required=True)
    check = commands.add_parser("reconcile")
    check.add_argument("--close-charged", metavar="REASON")
    for command in (run, check):
        command.add_argument("occurrence")
        command.add_argument("--grant", type=Path)
    for command in (init, edit, run, check):
        command.add_argument("--commit", action="store_true")
    return parser.parse_args(argv)


def execute(args):
    commit = getattr(args, "commit", False)
    with locked_fixture(args.home, commit) as directory:
        state = read_ledger(directory)
        now = int(time.time())
        if args.operation == "init":
            if state is not None:
                raise ValueError("The fixture already has a scheduler ledger.")
            state = initialize(args)
            if commit:
                save(directory, state)
            return state["budget"]
        if state is None or state["data_identity"] != data_identity(args.home):
            raise ValueError("No scheduler ledger is bound to this fixture store.")
        if args.operation == "status":
            return {**preview(state, now if args.at is None else args.at),
                    "plans": list(state["plans"].values()),
                    "occurrences": list(state["occurrences"].values())}
        if args.operation == "apply":
            plan = apply(state, args, now)
            if commit:
                save(directory, state)
            return plan
        if args.operation == "run":
            return dispatch(state, directory, args, now)
        return reconcile(state, directory, args)


def main(argv=None):
    os.umask(0o077)
    args = arguments(argv)
    try:
        result = execute(args)
        print(json.dumps({"simulation": not getattr(args, "commit", False), "result": result}, indent=2))
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, OverflowError, subprocess.SubprocessError) as error:
        print(f"schedule: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Hand off between two finite OS title campaigns on the same FORGE instance."""

import argparse
import fcntl
from contextlib import closing
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import knowledges as forge
from knowledge_service import ACTOR
from title_campaign import KIND
from v1_core import Context, Problem, connect, identifier
import v1_titles as titles

POLL_SECONDS = 30
INTAKE_STATES = ("active", "supplied", "expired")


class Refused(Exception):
    pass


def json_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise Refused("The specification contains repeated JSON fields.")
    return result


def specification(path, previous):
    identifier(previous)
    if not path.is_file():
        raise Refused("The specification must be a regular JSON file.")
    with path.open(encoding="utf-8") as source:
        spec = json.load(source, object_pairs_hook=json_object)
    if not isinstance(spec, dict) or set(spec) != {"name", "until", "recover", "waves"}:
        raise Refused("Expected exactly name, until, recover and waves.")
    if identifier(spec["name"]) == previous:
        raise Refused("The next campaign needs a distinct name.")
    if spec["recover"] != []:
        raise Refused("The recovery list must be empty.")
    if type(spec["until"]) is not int:
        raise Refused("Expected a Unix intake deadline in whole seconds.")
    waves = spec["waves"]
    if not isinstance(waves, list) or not waves:
        raise Refused("Supply at least one wave of new titles.")
    names = []
    for wave in waves:
        if titles.titles({"titles": wave}) != wave:
            raise Refused("Supply titles in the form accepted by OS.")
        names.extend(wave)
    if len(set(map(titles.plain, names))) != len(names):
        raise Refused("Repeated subject across waves.")
    return spec


def check_deadline(spec):
    now = int(time.time())
    if not now < spec["until"] <= now + titles.HORIZON:
        raise Refused("Give a future intake deadline within a year.")


def records(previous, following):
    """Read both campaign rows in one snapshot, including the exact saved specification."""
    with closing(connect(forge.HOME, readonly=True)) as db:
        db.execute("BEGIN")
        ctx = Context(db, forge.HOME, ACTOR, "service")
        prior = ctx.get(KIND, previous, optional=True)
        next_row = ctx.get(KIND, following, optional=True)
        if prior and prior["status"] == "supplied":
            prior = dict(prior, admitted=[ctx.get(titles.KIND, key)["title"] for key in prior["ids"]])
        return prior, next_row


def check_pause():
    if os.path.lexists(forge.RESTS):
        raise Refused("OS is paused.")


def check_service():
    sign = titles.last_sign(forge.HOME)
    if (not isinstance(sign, dict) or not forge.runs() or sign.get("stopped")
            or type(sign.get("seen")) is not int or type(sign.get("pid")) is not int
            or sign.get("campaignVersion") != 1
            or not (0 <= time.time() - sign.get("seen", 0) < titles.SILENT)
            or not forge.holds_roles(sign["pid"])):
        raise Refused("Cannot confirm an active OS campaign service with both roles.")


def submit(spec, deadline):
    # Give the CLI the validated snapshot even if the source path changes while waiting.
    # The unlinked file is reclaimed when the last descriptor closes.
    with tempfile.TemporaryFile(mode="w+b") as snapshot:
        snapshot.write(json.dumps(spec).encode("utf-8"))
        snapshot.flush()
        snapshot.seek(0)
        fd = snapshot.fileno()
        command = [sys.executable, "-IB", str(forge.ROOT / "scripts/dev/knowledges.py"),
                   "campaign", "submit", f"/proc/self/fd/{fd}"]
        check_pause()
        check_deadline(spec)
        check_service()
        remaining(deadline)
        with subprocess.Popen(command, cwd=forge.ROOT, pass_fds=(fd,),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as child:
            try:
                stdout, stderr = child.communicate(timeout=remaining(deadline))
            except (subprocess.TimeoutExpired, KeyboardInterrupt, Refused):
                child.kill()
                raise Refused("Submission interrupted or timed out. Its outcome is uncertain.") from None
        if child.returncode:
            lines = stderr.strip().splitlines()
            detail = lines[-1] if lines else f"exit {child.returncode}"
            if detail == "Campaign not submitted. Start the intended OS service first.":
                raise Refused("OS refused submission at its final service or pause check.")
            raise Refused(f"OS submission failed ({detail}). Registration is unconfirmed.")
        try:
            receipt = json.loads(stdout)
        except ValueError:
            receipt = None
        if (not isinstance(receipt, dict) or receipt.get("name") != spec["name"]
                or receipt.get("intake") not in INTAKE_STATES):
            raise Refused("OS returned no matching receipt. Registration is unconfirmed.")
    return {"result": "registered", "name": spec["name"], "intake": receipt["intake"]}


def remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise Refused("Handoff time limit reached.")
    return seconds


def valid_exclusion(row):
    reason = row["reason"]
    if reason in ("Already open", titles.OTHER_EDITION):
        return True
    published = titles.existing_title(reason, raw=True)
    return bool(published and titles.plain(published) == titles.plain(row["title"]))


def check_window(row):
    start = row["started"]
    if (row["status"] not in INTAKE_STATES or type(start) is not int
            or not 0 < start <= time.time() or not start < row["spec"]["until"]):
        raise Refused("Inconsistent recorded intake state or start time.")


def inspect(previous, spec):
    prior, following = records(previous, spec["name"])
    if following is not None and following["spec"] != spec:
        raise Refused(f"Campaign name {spec['name']} is already used by a different specification.")
    if prior is None:
        raise Refused(f"Previous campaign {previous} is unknown.")
    check_window(prior)
    if following is not None:
        check_window(following)
    if following is None:
        check_deadline(spec)
    elif prior["status"] != "supplied" or following["started"] < max(
            [prior["started"]] + [batch["at"] for batch in prior["batches"]]):
        raise Refused("Existing successor lacks a completed earlier intake.")
    status = prior["status"]
    batch_count = len(prior["spec"]["waves"])
    if status == "supplied" and prior["cursor"] == batch_count:
        result = "ready"
    elif status == "active" and 0 <= prior["cursor"] < batch_count:
        if time.time() >= prior["spec"]["until"]:
            raise Refused(f"Previous campaign {previous} reached its intake deadline.")
        result = "waiting"
    else:
        raise Refused(f"Previous campaign {previous} has incomplete admission ({status}).")
    earlier = {titles.plain(name) for batch in prior["spec"]["waves"] for name in batch}
    earlier.update(titles.plain(row["title"]) for row in prior["spec"].get("recover", []))
    if any(titles.plain(name) in earlier for batch in spec["waves"] for name in batch):
        raise Refused("The next list repeats a title from the previous campaign.")
    if result == "ready":
        admitted = prior["admitted"]
        skipped = prior["excluded"]
        accounted = admitted + [row["title"] for row in skipped]
        if (len(accounted) != len(earlier) or set(map(titles.plain, accounted)) != earlier
                or len(set(prior["ids"])) != len(admitted) or prior.get("offset", 0)
                or any(not valid_exclusion(row) for row in skipped)):
            raise Refused("Previous admissions and exclusions need reconciliation.")
    if following is not None:
        return {"result": "already-registered", "name": spec["name"], "intake": following["status"],
                "previous": previous, "admitted": len(prior["ids"]), "excluded": prior["excluded"]}
    return {"result": result, "name": spec["name"], "previous": previous,
            "admitted": len(prior["ids"]), "excluded": prior["excluded"],
            "remainingWaves": batch_count - prior["cursor"], "paused": os.path.lexists(forge.RESTS)}


def handoff(previous, spec, max_wait):
    # A separate lock never holds up a service pause, restart or admission.
    with (forge.RESTS.parent / "queue-handoff.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Refused("Another queue handoff is already active.") from None
        return wait_for_intake(previous, spec, time.monotonic() + max_wait)


def wait_for_intake(previous, spec, deadline):
    while True:
        remaining(deadline)
        check_pause()
        state = inspect(previous, spec)
        if state["result"] == "already-registered":
            return state
        if state["result"] == "ready":
            return dict(submit(spec, deadline), previous=previous,
                        admitted=state["admitted"], excluded=state["excluded"])
        check_service()
        time.sleep(min(POLL_SECONDS, remaining(deadline), max(0, spec["until"] - time.time())))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", help="Name of the preceding OS campaign")
    parser.add_argument("spec", type=Path, help="Approved JSON specification for the next campaign")
    parser.add_argument("--max-wait", type=int, required=True, metavar="SECONDS",
                        help="Maximum foreground handoff duration in seconds")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--dry-run", action="store_true", help="Validate the input only (default)")
    modes.add_argument("--inspect", action="store_true", help="Compare the two lists against OS read-only")
    modes.add_argument("--submit", action="store_true", help="Wait for admission and submit once")
    args = parser.parse_args(argv)
    if not 0 < args.max_wait <= titles.HORIZON:
        parser.error("--max-wait must be positive and no longer than 366 days")
    try:
        spec = specification(args.spec, args.previous)
        if args.submit:
            result = handoff(args.previous, spec, args.max_wait)
        elif args.inspect:
            result = inspect(args.previous, spec)
        else:
            check_deadline(spec)
            result = {"result": "valid-specification", "previous": args.previous, "name": spec["name"],
                      "until": spec["until"], "waves": len(spec["waves"]), "maxWait": args.max_wait}
    except (Refused, Problem, OSError, ValueError, TypeError, KeyError, sqlite3.Error) as error:
        print(f"Handoff refused: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Handoff interrupted.", file=sys.stderr)
        return 130
    print(json.dumps(result))
    return 0


def interrupt(signum, frame):
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupt)
    sys.exit(main())

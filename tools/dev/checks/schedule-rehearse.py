"""Rehearse the fixture scheduler and native research queue with no arguments."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import uuid

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "app/bin"))
import install
import schedule


PLATFORM = Path(__file__).resolve().parents[3] / "app"
FORMAT = "os-schedule-rehearsal/1"


class RehearsalError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise RehearsalError(message)


class Fixture:
    def __init__(self, work):
        self.work = work
        self.home = work / "instance"
        self.founder = self.home / "keys/founder.key"
        self.worker = self.home / "keys/worker.key"
        self.config = {
            "mode": "fixture",
            "policies": {},
            "run": {"max_topics": 1, "dispatch_seconds": 120},
            "roles": {role: {"provider": "codex"} for role in ("author", "reviewer", "validator")},
        }
        self.config["revision"] = hashlib.sha256(
            json.dumps(self.config, sort_keys=True).encode()
        ).hexdigest()

    def command(self, argv, *, label, payload=b"", refusal=None):
        with subprocess.Popen(
            argv, cwd=PLATFORM, env={"PATH": os.defpath, "OS_PRIVATE_HOME": str(self.home)},
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            start_new_session=True,
        ) as process:
            try:
                stdout, stderr = process.communicate(payload, timeout=25)
            except BaseException as error:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.communicate()
                if isinstance(error, subprocess.TimeoutExpired):
                    raise RehearsalError(f"{label} timed out.") from None
                raise
        if refusal:
            require(process.returncode == 1 and stderr.decode().strip() == refusal,
                    f"{label} did not return the expected refusal.")
        else:
            require(process.returncode == 0, f"{label} failed (exit {process.returncode}).")
        return stdout

    def php(self, *args, **kwargs):
        return self.command(["php", "bin/private.php", *args], label="Native " + args[0], **kwargs)

    def call(self, operation, *, key=None, refused=None, **body):
        denial = None if refused is None else json.dumps({"error": refused}, separators=(",", ":"))
        raw = self.command(
            ["php", "bin/private.php", "call", operation, key or self.founder],
            label=operation, payload=json.dumps(body).encode(), refusal=denial,
        )
        return json.loads(raw) if refused is None else None

    def change(self, operation, **body):
        return self.call(operation, requestId=str(uuid.uuid4()),
                         version=self.call("list")["version"], **body)

    def scheduler(self, operation, *args, refusal=None, interrupt=False):
        argv = ["--home", str(self.home), operation, *args]
        if interrupt:
            # Drop only the settlement write. The PHP enqueue has already committed.
            from unittest.mock import patch
            save = schedule.save

            def interrupt_settlement(directory, state):
                row = state["occurrences"].get(args[0])
                if row and row["outcome"] == "submitted":
                    raise OSError("Fixture interruption before scheduler receipt settlement.")
                save(directory, state)

            with patch.object(schedule, "save", interrupt_settlement):
                try:
                    schedule.execute(schedule.arguments(list(map(str, argv))))
                except OSError as exc:
                    require(str(exc) == refusal, "Unexpected scheduler interruption.")
                    return None
            raise RehearsalError("Expected the scheduler settlement interruption.")
        raw = self.command(
            [sys.executable, "-IB", "bin/schedule.py", *argv], label="Scheduler " + operation,
            refusal=None if refusal is None else "schedule: " + refusal,
        )
        return json.loads(raw)["result"] if refusal is None else None

    def statuses(self):
        return {run["id"]: run["status"] for run in self.call("list")["research"]["runs"]}

    def initialize(self):
        php = shutil.which("php", path=os.defpath)
        require(php is not None, "PHP CLI is required.")
        require((PLATFORM / "vendor/autoload.php").is_file(),
                "Prepared PHP dependencies are required (vendor/autoload.php).")
        require(install.initialize(Path(php), self.home), "Fixture initialization did not publish.")
        research = self.home / "research"
        research.mkdir()
        (research / "disposable").write_text("fixture\n", encoding="ascii")
        self.php("issue", "worker")
        self.call("researchsetup", key=self.worker, config=self.config)
        self.scheduler("init", "--limit", "3", "--period-seconds", "86400", "--commit")

    def apply(self, plan_id, topic, start, *, interval=None, priority=0, status="active", revision=0):
        path = self.work / "plan.json"
        path.write_text(json.dumps({
            "id": plan_id, "topic": topic, "domain": "tower",
            "start": schedule.utc_text(start), "expires": schedule.utc_text(start + 1800),
            "interval_seconds": interval, "priority": priority, "status": status,
        }), encoding="utf-8")
        return self.scheduler("apply", path, "--expected-revision", str(revision),
                              "--reason", "Synthetic cycle rehearsal.", "--commit")

    def run(self, due, *, grant=None, **kwargs):
        return self.scheduler("run", due["occurrence"], "--expected-revision", str(due["revision"]),
                              "--grant", grant or self.founder, "--commit", **kwargs)

    def claim(self, case):
        job = self.call("researchclaim", key=self.worker)
        require(job["status"] == "running" and job["mode"] == "fixture"
                and job["id"] == f"{case}-discover", "The native queue assigned an unexpected job.")
        return {"job": job["id"], "lease": job["lease"]}

    def finish(self, assignment, case):
        require(self.call("researchauthorize", key=self.worker, **assignment) == {"authorized": True},
                "The native discovery lease was not authorized.")
        reply = self.call("researchreply", key=self.worker, report={"passages": []}, **assignment)
        require(reply["id"] == case and reply["status"] == "deferred",
                "The empty offline discovery did not reach its expected terminal result.")
        return reply


def one_shot(fixture):
    fixture.apply("once", "Synthetic one-shot case", int(time.time()) - 1)
    due, = fixture.scheduler("status")["due"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.map(fixture.run, (due, due))
    require(sorted(row.get("replayed", False) for row in (first, second)) == [False, True],
            "Overlapping dispatches did not produce one submission and one replay.")
    require(first["receipt"] == second["receipt"] and first["outcome"] == second["outcome"] == "submitted",
            "Overlapping dispatches returned different receipts.")
    case = first["receipt"]["id"]
    state = fixture.scheduler("status")
    budget = fixture.scheduler("status", "--at", first["reserved_at"])["budget"]
    require(not state["due"] and len(state["occurrences"]) == 1 and budget["reserved"] == 1
            and fixture.statuses() == {case: "queued"}, "The one-shot did not queue exactly one case.")
    stopped = fixture.change("researchstop", id=case, reason="Stop the queued synthetic case.")
    require(stopped["status"] == "cancelled" and fixture.statuses() == {case: "cancelled"}
            and fixture.call("researchclaim", key=fixture.worker) == {"status": "idle"},
            "The native stop did not cancel the queued job.")
    return {"case": case, "occurrence": due["occurrence"], "submissions": 1, "replays": 1}, case


def after_sleep(fixture):
    interval = 300
    latest = int(time.time()) - 10
    start = latest - 3 * interval
    fixture.apply("sleep", "Synthetic recurring case", start, interval=interval, priority=10)
    fixture.apply("overlap", "Synthetic overlapping case", start)
    earlier = fixture.scheduler("status", "--at", schedule.utc_text(start))["due"]
    current = fixture.scheduler("status")["due"]
    require([row["plan_id"] for row in current] == ["sleep", "overlap"]
            and current[0]["slot"] == schedule.utc_text(latest)
            and current[0]["occurrence"] != earlier[0]["occurrence"],
            "Missed slots did not coalesce to the latest slot in priority order.")
    refusal = "Occurrence is stale or is not first in the eligible priority order."
    fixture.run(earlier[0], refusal=refusal)
    fixture.run(current[1], refusal=refusal)
    return current[0], start


def revoke_dispatch(fixture, due, previous):
    before = fixture.scheduler("status")["occurrences"]
    old_key = fixture.home / "keys/revoked-fixture.key"
    shutil.copyfile(fixture.founder, old_key)
    fixture.php("revoke", "founder")
    fixture.php("issue", "founder")
    fixture.run(due, grant=old_key, refusal=(
        "Native researchpreview failed; review the fixture grant, configuration and service limits."
    ))
    require(fixture.scheduler("status")["occurrences"] == before
            and fixture.statuses() == {previous: "cancelled"},
            "The revoked credential changed the queue or reserved a slot.")


def check_restored_dispatch(fixture, due, uncertain, snapshot, previous):
    """Compare a restored native receipt to the private ledger without rebinding it."""
    target = Fixture(fixture.work / snapshot.stem)
    target.work.mkdir()
    # A full installation seeds the project article. Restore requires an empty store.
    target.php("init")
    target.php("restore", snapshot)
    research = target.home / "research"
    research.mkdir()
    (research / "disposable").write_text("fixture\n", encoding="ascii")
    refusal = "No scheduler ledger is bound to this fixture store."
    target.run(due, refusal=refusal)
    ledger = research / schedule.LEDGER
    pending = (fixture.home / "research" / schedule.LEDGER).read_bytes()
    ledger.write_bytes(pending)
    target.php("issue", "worker")
    target.call("researchsetup", key=target.worker, config=target.config)
    target.run(due, refusal=refusal)
    require(ledger.read_bytes() == pending, "Restoration changed the pending debit.")
    receipt = target.call("researchreceipt", requestId=due["occurrence"], intent=uncertain["intent"])["receipt"]
    require(target.call("researchclaim", key=target.worker) == {"status": "idle"},
            "Restored work became runnable.")
    if snapshot.stem == "earlier":
        require(receipt is None and target.statuses() == {previous: "cancelled"},
                "The earlier snapshot acquired a dispatch after restoration.")
        return None
    require(receipt and receipt["status"] == "queued"
            and target.statuses() == {previous: "cancelled", receipt["id"]: "cancelled"},
            "The restored receipt was lost or the restored cases changed.")
    return schedule.receipt(receipt)


def recover_dispatch(fixture, due, previous):
    earlier = fixture.work / "earlier.zip"
    fixture.php("backup", earlier)
    fixture.run(due, interrupt=True, refusal="Fixture interruption before scheduler receipt settlement.")
    occurrence = due["occurrence"]
    view = fixture.scheduler("status")
    uncertain = next(row for row in view["occurrences"] if row["occurrence"] == occurrence)
    states = fixture.statuses()
    require(uncertain["outcome"] == "uncertain" and [row["plan_id"] for row in view["due"]] == ["overlap"]
            and states.pop(previous) == "cancelled" and list(states.values()) == ["queued"],
            "The interruption did not leave one receipt to reconcile and one native queued case.")
    case = next(iter(states))
    snapshot = fixture.work / "pending.zip"
    fixture.php("backup", snapshot)
    check_restored_dispatch(fixture, due, uncertain, earlier, previous)
    restored = check_restored_dispatch(fixture, due, uncertain, snapshot, previous)
    reconciled = fixture.scheduler("reconcile", occurrence, "--grant", fixture.founder, "--commit")
    replay = fixture.run(due)
    require(reconciled["outcome"] == "submitted" and reconciled["receipt"]["id"] == case
            and restored == reconciled["receipt"] and replay == {**reconciled, "replayed": True}
            and len(fixture.scheduler("status")["occurrences"]) == 2,
            "Reconciliation or replay lost the original occurrence or receipt.")
    require(fixture.statuses() == {previous: "cancelled", case: "queued"},
            "Scheduler reconciliation created a duplicate native case.")
    return case


def resume_queue(fixture, case):
    original = fixture.claim(case)
    fixture.call("researchsetup", key=fixture.worker, config=fixture.config, restart=True)
    require(fixture.statuses()[case] == "blocked"
            and fixture.call("researchclaim", key=fixture.worker) == {"status": "idle"},
            "An exclusive worker restart did not hold the interrupted job.")
    require(fixture.change("researchretry", id=case, reason="Offline lease had no external effects.")[
        "status"] == "queued", "The reconciled job did not return to the queue.")
    renewed = fixture.claim(case)
    require(renewed["lease"] != original["lease"], "The queue reused the interrupted lease.")
    fixture.call("researchauthorize", key=fixture.worker, refused="Assignment, role or source permissions unavailable.",
                 **original)
    reply = fixture.finish(renewed, case)
    require(fixture.call("researchreply", key=fixture.worker, report={"passages": []}, **renewed) == reply,
            "Replaying the native queue reply changed the result.")


def stop_plans(fixture, start, states):
    for plan_id, topic, interval, priority in (
        ("sleep", "Synthetic recurring case", 300, 10),
        ("overlap", "Synthetic overlapping case", None, 0),
    ):
        fixture.apply(plan_id, topic, start, interval=interval, priority=priority, status="stopped", revision=1)
    future = fixture.scheduler("status", "--at", schedule.utc_text(start + 4 * 300))
    require(not future["due"] and {row["id"]: row["status"] for row in future["schedule"]
                                   if row["id"] != "once"} == {"sleep": "stopped", "overlap": "stopped"},
            "Stopping the plans left a later or overlapping slot eligible.")
    require(fixture.call("researchclaim", key=fixture.worker) == {"status": "idle"}
            and fixture.statuses() == states, "Stopping the plans changed the settled native queue.")


def expire_access(fixture):
    mission = fixture.change("project", topic="Synthetic grant expiry")["id"]
    expires = int(time.time()) + 4
    grant = fixture.php("grants", "issue", "rehearsal-reader", "author", "test-controller",
                        mission, str(expires), "list", payload=fixture.founder.read_bytes())
    key = fixture.home / json.loads(grant)["keyFile"]
    require([row["id"] for row in fixture.call("list", key=key)["missions"]] == [mission],
            "The current synthetic grant did not see its scoped mission.")
    fixture.call("researchpreview", key=key, refused="Operation outside the delegated scope.")
    # Wait for the native expiry boundary without changing either system clock.
    deadline = time.monotonic() + 5
    while time.time() < expires and time.monotonic() < deadline:
        time.sleep(0.05)
    require(time.time() >= expires, "The clock did not reach the synthetic grant expiry.")
    fixture.call("list", key=key, refused="Access denied.")
    return schedule.utc_text(expires)


def rehearse(fixture, report):
    def record(name, **details):
        report["checks"].append({"name": name, "at": schedule.utc_text(int(time.time())), **details})

    fixture.initialize()
    record("fixture_initialized")
    observation, first = one_shot(fixture)
    record("one_shot_and_concurrent_replay", **observation, queue_status="cancelled")
    due, start = after_sleep(fixture)
    record("sleep_and_priority", slot=due["slot"], coalesced_slots=3, plan="sleep")
    revoke_dispatch(fixture, due, first)
    record("founder_revocation", reservation_created=False)
    case = recover_dispatch(fixture, due, first)
    record("restore_pending_dispatch", case=case, dispatch_enabled=False, debit_retained=True,
           snapshots=["before_enqueue", "after_enqueue"])
    record("receipt_reconciliation", case=case, occurrence=due["occurrence"], native_cases=2)
    resume_queue(fixture, case)
    record("queue_restart_and_retry", case=case, queue_status="deferred")
    states = {first: "cancelled", case: "deferred"}
    stop_plans(fixture, start, states)
    record("stop", due=0, queue="idle")
    expiry = expire_access(fixture)
    require(fixture.statuses() == states, "The expired grant changed the research queue.")
    record("grant_expiry", expires=expiry)


def main():
    report = {"format": FORMAT, "ok": False, "checks": []}
    try:
        require(len(sys.argv) == 1, "Run this rehearsal without arguments.")
        os.umask(0o077)
        local = PLATFORM.parent / "local"
        require(not local.is_symlink(), "Use a real platform local/ directory.")
        local.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="schedule-rehearse-", dir=local) as work:
            rehearse(Fixture(Path(work)), report)
        report["ok"] = True
    except (RehearsalError, RuntimeError) as error:
        report["error"] = str(error)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        report["error"] = "Could not complete the fixture rehearsal (" + type(error).__name__ + ")."
    print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())

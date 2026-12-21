#!/usr/bin/env python3
"""Check private platform migration and offline fallback with synthetic data."""

import argparse
import hashlib
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from zipfile import BadZipFile, ZipFile


ROOT = Path(__file__).resolve().parents[3] / "app"
MIGRATION = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import rehearse
if len(sys.argv) == 3:
    rehearse.rehearse(Path(sys.argv[2]))
else:
    home = Path(sys.argv[3])
    expected = sys.argv[4]
    drafts = rehearse.store_work(home, "migrate")
    rehearse.require(set(drafts) == {expected} and drafts[expected]["published"] is False,
                     "Only the retained synthetic record may migrate as a draft.")
    rehearse.store_work(home, "fixture-admit")
"""


class CheckFailed(Exception):
    pass


def check(condition, message):
    if not condition:
        raise CheckFailed(message)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


class Build:
    def __init__(self, path, label):
        self.root = path.resolve(strict=True)
        self.label = label
        required = ["bin/private.php", "bin/recovery.py", "vendor/autoload.php"]
        if label == "candidate":
            required.append("../tools/dev/checks/rehearse.py")
        for file in required:
            check((self.root / file).is_file(), f"{label}: missing {file}")

    def run(self, home, stage, command, body=None, refusal=None):
        # Every invocation targets a new synthetic home, even for readback.
        env = {
            "PATH": os.environ.get("PATH", os.defpath),
            "LC_ALL": "C.UTF-8",
            "TMPDIR": str(home.parent),
            "OS_PRIVATE_HOME": str(home),
            "OS_READER_MODE": "restricted",
        }
        with subprocess.Popen(
            command, cwd=home.parent, env=env, text=True, encoding="utf-8",
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            start_new_session=True,
        ) as process:
            try:
                output, error = process.communicate(
                    None if body is None else json.dumps(body), timeout=90
                )
            except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.communicate()
                if isinstance(exc, KeyboardInterrupt):
                    raise
                raise CheckFailed(f"{self.label}: {stage} timed out") from exc
        if refusal is not None:
            check(process.returncode == 1 and not output.strip()
                  and json.loads(error) == {"error": refusal},
                  f"{self.label}: unexpected result from {stage}")
        else:
            check(process.returncode == 0, f"{self.label}: {stage} failed (exit {process.returncode})")
        return output

    def php(self, home, command, *args, **kwargs):
        stage = f"call {args[0]}" if command == "call" else command
        return self.run(home, stage, ["php", str(self.root / "bin/private.php"),
                                     command, *map(str, args)], **kwargs)

    def call(self, home, operation, *, role="founder", key=None, refusal=None, **body):
        if key is None:
            key = home / "keys" / f"{role}.key"
        output = self.php(home, "call", operation, key, body=body, refusal=refusal)
        return None if refusal else json.loads(output)

    def change(self, home, operation, *, role="founder", **body):
        body.setdefault("requestId", str(uuid.uuid4()))
        version = self.call(home, "list")["version"]
        return self.call(home, operation, role=role, version=version, **body)

    def archive(self, home, operation, archive):
        self.run(home, operation, [sys.executable, "-B", str(self.root / "bin/recovery.py"),
                                   operation, str(archive)])

    def migrate(self, work, *control):
        self.run(work / "migration", "catalogue migration",
                 [sys.executable, "-B", "-c", MIGRATION, str(self.root.parent / "tools/dev/checks"),
                  str(work), *map(str, control)])


def submit(build, home, mission, label):
    proposal = build.change(home, "submit", role="author", mission=mission, record={
        "id": "", "title": f"Synthetic {label}", "description": "Control record.",
        "claim": "Control claim.", "date": "2000-01-01", "source": f"Synthetic source {label}",
        "edition": "1", "locator": "1", "quote": "Synthetic quotation.", "relation": "",
    })["id"]
    build.change(home, "allow", id=proposal, reason="Control source admitted.")
    build.change(home, "assess", role="reviewer", id=proposal,
                 verdict="supported", reason="Control assessment.")
    build.change(home, "approve", id=proposal, reason="Control approval.")
    return proposal, next(item["record"]["id"] for item in build.call(home, "list")["queue"]
                          if item["id"] == proposal)


def visible(build, home, expected, hidden=()):
    records = {record["id"]: record for record in build.call(home, "list")["records"]}
    check(records.keys() == set(expected), f"{build.label}: unexpected visible records")
    for record_id in expected:
        result = build.call(home, "export", id=record_id)
        check(result["id"] == record_id and result["revision"] == records[record_id]["revision"],
              f"{build.label}: list and export disagree")
    for record_id in hidden:
        build.call(home, "export", id=record_id, refusal="Record unavailable.")
    return records


def payload(archive):
    with ZipFile(archive) as package:
        envelope = json.loads(package.read("snapshot.json"))
        return json.loads(envelope["payload"])


def check_return_state(trusted, returned, kept, started, finished, same_build):
    # The acquisition is already paused. Restore may also hold guide media.
    event = returned["history"][-1]
    expected_holds = dict(trusted.get("mediaHolds", {}))
    check(event["op"] == "restore" and event["status"] == "held"
          and event["actor"] == "local-operator" and event["articles"] == [kept]
          and event["version"] == returned["version"] == trusted["version"] + 1,
          "unexpected rollback restore event")
    catalog = {kept: dict(trusted["catalog"][kept], published=False)}
    expected = dict(trusted, catalog=catalog, version=event["version"],
                    history=[*trusted["history"], event])
    if event.get("media"):
        expected_holds.update(dict.fromkeys(event["media"], True))
        expected["mediaHolds"] = expected_holds
    # Older fallback builds preserve the candidate boundary without advancing it.
    boundary = returned.get("researchRestoreThrough")
    if same_build or boundary != trusted["researchRestoreThrough"]:
        check(type(boundary) is int and max(started, trusted["researchRestoreThrough"]) <= boundary <= finished,
              "invalid scheduling boundary after recovery")
        expected["researchRestoreThrough"] = boundary
    check(json.dumps(returned, sort_keys=True) == json.dumps(expected, sort_keys=True),
          "rollback changed state beyond the restore hold")


def round_trip(candidate, previous, work):
    original = work / "original"
    previous.php(original, "init")
    for role in ("author", "reviewer"):
        previous.php(original, "issue", role)
    mission = previous.change(original, "project", topic="Synthetic release check")["id"]
    _, kept = submit(previous, original, mission, "retained")
    withdrawal, retired = submit(previous, original, mission, "withdrawn")
    exclusion, blocked = submit(previous, original, mission, "excluded")
    original_records = visible(previous, original, (kept, retired, blocked))
    baseline = work / "baseline.zip"
    previous.archive(original, "backup", baseline)

    upgraded = work / "upgraded"
    candidate.archive(upgraded, "restore", baseline)
    check(visible(candidate, upgraded, (kept, retired, blocked)) == original_records,
          "candidate restore changed the control records")
    missions = {item["id"]: item["status"] for item in candidate.call(upgraded, "list")["missions"]}
    check(missions == {mission: "paused"}, "candidate restore failed to pause the acquisition")
    candidate.call(upgraded, "list", key=original / "keys/founder.key", refusal="Access denied.")
    check(not (upgraded / "keys/author.key").exists() and not (upgraded / "keys/reviewer.key").exists(),
          "restore carried over an old role key")

    decisions = [
        ("withdraw", {"id": withdrawal, "requestId": str(uuid.uuid4()),
                      "reason": "Reconcile a later synthetic withdrawal."}),
        ("exclude", {"id": exclusion, "requestId": str(uuid.uuid4()),
                     "reason": "Reconcile a later synthetic source restriction."}),
    ]
    receipts = [candidate.change(upgraded, operation, **body) for operation, body in decisions]
    candidate.migrate(work, upgraded, kept)
    current = visible(candidate, upgraded, (kept,), (retired, blocked))
    check(current == {kept: original_records[kept]}, "retained record changed")
    current_export = candidate.call(upgraded, "export", id=kept)
    reconciled = work / "reconciled.zip"
    candidate.archive(upgraded, "backup", reconciled)
    archive_hash = digest(reconciled)

    # Both archives are valid. A pre-decision backup must fail the current-state gate.
    stale = work / "stale"
    previous.archive(stale, "restore", baseline)
    check(visible(previous, stale, (kept, retired, blocked)) != current,
          "stale backup did not exercise the visibility gate")

    returned = work / "returned"
    started = int(time.time())
    previous.archive(returned, "restore", reconciled)
    finished = int(time.time())
    check(digest(reconciled) == archive_hash, "reconciled archive changed on read")
    visible(previous, returned, (), (kept, retired, blocked))
    final = work / "returned.zip"
    previous.archive(returned, "backup", final)
    check_return_state(payload(reconciled), payload(final), kept, started, finished, previous.root == candidate.root)
    release = previous.change(returned, "reconsider", id=kept, published=True,
                              reason="Re-release the sole reconciled synthetic record.")
    check(release["status"] == "published", "fallback did not release the synthetic record")
    for (operation, body), receipt in zip(decisions, receipts, strict=True):
        check(previous.change(returned, operation, **body) == receipt,
              f"rollback did not retain the {operation} receipt")
    check(previous.call(returned, "list")["version"] == release["version"],
          "receipt replay changed the returned store version")
    check(visible(previous, returned, (kept,), (retired, blocked)) == current
          and previous.call(returned, "export", id=kept) == current_export,
          "rollback changed the reconciled records or export")

    untouched = work / "original-recheck.zip"
    previous.archive(original, "backup", untouched)
    check(payload(baseline) == payload(untouched), "original control store changed")
    return archive_hash


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--current", type=Path, default=ROOT, help="installed candidate platform root")
    parser.add_argument("--previous", type=Path, help="installed fallback root (default: candidate)")
    args = parser.parse_args()
    stage = "preflight"
    try:
        local = ROOT.parent / "local"
        local.mkdir(mode=0o700, exist_ok=True)
        check(local.is_dir() and not local.is_symlink(), "use a real local/ under the tool root")
        candidate = Build(args.current, "candidate")
        previous = Build(args.previous or args.current, "fallback")
        os.umask(0o077)
        with tempfile.TemporaryDirectory(prefix="release-check-", dir=local) as temporary:
            work = Path(temporary)
            stage = "catalogue migration"
            migration = work / "migration"
            migration.mkdir()
            candidate.migrate(migration)
            stage = "backup and return"
            archive_hash = round_trip(candidate, previous, work)
        print(json.dumps({
            "status": "pass",
            "mode": "single-root" if previous.root == candidate.root else "two-roots",
            "checks": ["catalogue-migration-rehearsal", "native-backup-restore",
                       "fresh-cli-readback", "stale-backup-discrepancy", "reconciled-fallback"],
            "reconciled_archive_sha256": archive_hash,
        }))
    except (CheckFailed, OSError, ValueError, KeyError, TypeError, IndexError, StopIteration, BadZipFile) as exc:
        # Keep child output and raw parser errors out of the report.
        detail = str(exc) if isinstance(exc, CheckFailed) else type(exc).__name__
        print(f"Release check failed at {stage}: {detail}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

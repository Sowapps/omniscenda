"""Offline recovery through the PHP console and the standalone reconciliation command."""

import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from uuid import uuid4

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "bin"))
from v1_maintenance import legacy_bytes, legacy_state
from v1_core import Context, connect
from v1_reconcile import FOUNDER, hold_work


class RecoveryTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(dir=self.work_dir)
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve()
        self.source = self.root / "source"
        self.preview = self.root / "preview"
        self.target = self.root / "successor"
        self.approval = self.root / "approval.json"
        self.founder = self.source / "keys" / "founder.key"
        self.command(self.source, "php", "bin/private.php", "init")
        self.console(self.source, "repository:verify", {"action": "install"})

    def command(self, home, *args, data=None, success=True):
        result = subprocess.run(args, cwd=APP, input=json.dumps(data or {}), text=True, capture_output=True,
                                env=dict(os.environ, UK_PRIVATE_HOME=str(home), UK_READER_MODE="restricted"))
        self.assertEqual(result.returncode, 0 if success else 1, result.stderr)
        return result.stdout if success else result.stderr

    def console(self, home, operation, data=None, *, key=None, success=True):
        args = ["php", "bin/console", operation, "--request-id", str(uuid4())]
        if key is not None:
            args += ["--key-file", str(key)]
        result = self.command(home, *args, data=data, success=success)
        return json.loads(result)

    def register(self, identity, raw):
        key = self.root / (identity + ".key")
        key.write_bytes(raw)
        actor = self.console(self.source, "actor:register", {
            "kind": "human", "identityRef": identity, "fingerprint": hashlib.sha256(raw).hexdigest(),
        }, key=self.founder)
        return {name: actor[name] for name in ("id", "identityRef")}, key

    def grant(self, actor, actions):
        return self.console(self.source, "grant:issue", {
            "principal": actor["id"], "actions": actions, "ceiling": 0, "expires": int(time.time()) + 600,
        }, key=self.founder)

    def backup(self, name):
        archive = self.root / name
        receipt = self.console(self.source, "backup:create", {"scope": "instance", "destination": str(archive)})
        verification = {"backup": str(archive), "sha256": receipt["sha256"]}
        self.assertTrue(self.console(self.source, "backup:verify", verification)["verified"])
        return verification

    def run_reconciliation(self, plan, *, success=True, digest=None):
        raw = json.dumps(plan).encode()
        self.approval.write_bytes(raw)
        result = self.command(self.source, sys.executable, "-B", "bin/v1_reconcile.py",
                              "--approval", str(self.approval), "--sha256",
                              digest or hashlib.sha256(raw).hexdigest(), success=success)
        return json.loads(result) if success else result

    def test_preview_to_new_instance_with_current_revocations(self):
        alice, old_alice = self.register("fixture-alice", b"a" * 64)
        bob, old_bob = self.register("fixture-bob", b"b" * 64)
        self.grant(alice, ["A19", "A21"])
        self.grant(bob, ["A21"])
        withdrawn_grant = self.grant(alice, ["A20"])
        request = self.console(self.source, "request:create", {"text": "A private synthetic question"}, key=old_alice)
        state_path = self.source / "data/state.json"
        state_path.write_bytes(legacy_bytes({"version": 1, "restricted": {}}))

        before = self.backup("before.zip")
        self.assertEqual(self.console(self.source, "backup:restore", dict(
            before, target=str(self.preview), restricted=True, authority="preview-review"))["status"], "restricted")
        self.assertIn("Unexpected archive members", self.command(
            self.root / "legacy-attempt", sys.executable, "-B", "bin/recovery.py",
            "restore", before["backup"], success=False))

        self.console(self.source, "grant:revoke", {
            "id": withdrawn_grant["id"], "revision": withdrawn_grant["revision"], "reason": "Later decision",
        }, key=self.founder)
        suspension = self.console(self.source, "actor:suspend", {
            "id": bob["id"], "revision": 1, "scope": "*", "reason": "Later suspension",
        }, key=self.founder)
        state_path.write_bytes(legacy_bytes({"version": 2, "restricted": {"held-edition": True}}))
        current = self.backup("current.zip")
        self.assertEqual(self.console(self.source, "access:whoami", key=old_alice)["id"], alice["id"])
        plan = dict(format="uk-v1-reconciliation/1", authority="successor-review", source=str(self.source),
                    preview=str(self.preview), backup=before["backup"], backupSha256=before["sha256"],
                    currentBackup=current["backup"], currentSha256=current["sha256"], target=str(self.target),
                    actors=[alice])

        self.assertIn("Approval digest", self.run_reconciliation(plan, success=False, digest="0" * 64))
        self.assertIn("separate", self.run_reconciliation(dict(plan, target=str(self.source / "inside")), success=False))
        self.assertIn("Actor unavailable", self.run_reconciliation(dict(plan, actors=[alice, bob]), success=False))
        wrong_identity = dict(alice, identityRef=bob["identityRef"])
        self.assertIn("identity differs", self.run_reconciliation(dict(plan, actors=[wrong_identity]), success=False))
        self.assertFalse(self.target.exists())
        member = self.preview / "legacy.json.snapshot"
        original = member.read_bytes()
        member.write_bytes(original + b"\n")
        self.assertIn("Preview member differs", self.run_reconciliation(plan, success=False))
        member.write_bytes(original)

        # Reverse two valid archives: the older checkpoint cannot prove the newer history.
        later_preview = self.root / "later-preview"
        self.console(self.source, "backup:restore", dict(
            current, target=str(later_preview), restricted=True, authority="later-preview-review"))
        self.assertIn("lacks recovery backup history", self.run_reconciliation(dict(
            plan, preview=str(later_preview), backup=current["backup"], backupSha256=current["sha256"],
            currentBackup=before["backup"], currentSha256=before["sha256"]), success=False))
        self.assertFalse(self.target.exists())

        # Recovery is independent of the source directory's availability.
        source_before = {p.relative_to(self.source): p.read_bytes() for p in self.source.rglob("*") if p.is_file()}
        moved_source = self.root / "offline-source"
        self.source.rename(moved_source)
        result = self.run_reconciliation(plan)
        key = self.target / result["keys"][alice["id"]]
        self.assertEqual(result["status"], "offline")
        self.assertEqual(json.loads((self.target / "RECOVERY.json").read_text()), result)
        self.assertEqual(key.stat().st_mode & 0o777, 0o600)
        self.assertNotEqual(key.read_bytes(), old_alice.read_bytes())
        self.assertFalse((self.target / "keys/recovered" / (bob["id"] + ".key")).exists())
        self.assertEqual(self.console(self.target, "access:whoami", key=key)["id"], alice["id"])
        got = self.console(self.target, "request:show", {"id": request["id"]}, key=key)
        self.assertEqual(got["payload"], request["payload"])
        self.assertEqual(got["history"], request["history"])
        for old_key in (old_alice, old_bob, moved_source / "keys/founder.key"):
            self.assertIn("credential", self.console(self.target, "access:whoami", key=old_key, success=False)["error"])
        self.assertIn("No active grant", self.console(self.target, "request:list", key=key, success=False)["error"])
        self.assertEqual(self.console(self.target, "access:whoami",
                                      key=self.target / "keys/founder.key")["id"], "founder")
        later_state = legacy_state((self.target / "data/state.json").read_bytes())
        self.assertTrue(later_state["restricted"]["held-edition"])
        self.assertTrue(later_state["mediaHolds"])
        self.assertEqual(self.console(self.target, "repository:verify")["revision"], result["repositoryRevision"])
        founder = self.target / "keys/founder.key"
        restored = self.console(self.target, "actor:restore", {
            "id": bob["id"], "revision": 2, "scope": "*", "suspensionId": suspension["suspensionId"],
            "reviewRef": "review-3", "reason": "Identity checked",
        }, key=founder)
        fresh = self.root / "new-bob.key"
        fresh.write_bytes(b"c" * 64)
        body = dict(kind="human", identityRef=bob["identityRef"], revision=restored["revision"],
                    recoverActor=bob["id"], fingerprint=hashlib.sha256(fresh.read_bytes()).hexdigest())
        self.assertEqual(self.console(self.target, "actor:register", body, key=founder)["id"], bob["id"])
        self.assertEqual(self.console(self.target, "access:whoami", key=fresh)["id"], bob["id"])
        self.assertIn("credential", self.console(self.target, "access:whoami", key=old_bob, success=False)["error"])
        issued = key.read_bytes()
        self.assertIn("Destination already exists", self.run_reconciliation(plan, success=False))
        self.assertEqual(key.read_bytes(), issued)
        self.assertEqual(source_before, {p.relative_to(moved_source): p.read_bytes()
                                        for p in moved_source.rglob("*") if p.is_file()})

    def test_recovery_holds_work_in_its_original_scope(self):
        with closing(connect(self.source)) as db:
            ctx = Context(db, self.source, FOUNDER, "fixture", "arts")
            ctx.save("plan", "plan-1", {"programmeId": "programme-1", "status": "approved"})
            ctx.save("job", "job-1", {"kind": "assessment", "status": "queued"})
            ctx.save("job", "job-2", {
                "kind": "acquisition", "status": "running", "worker": "worker-1",
                "attempts": [{"id": "attempt-1", "status": "running", "reservationId": "reservation-1"}],
            })
            ctx.save("capacityReservation", "reservation-1", {
                "status": "reserved", "jobId": "job-2", "attemptId": "attempt-1",
            })
            db.execute("BEGIN IMMEDIATE")
            self.assertEqual(hold_work(Context(db, self.source, FOUNDER, "backup:reconcile")), (2, 1))
            db.commit()
            job = ctx.get("job", "job-1")
            self.assertEqual(job["status"], "stopped")
            self.assertFalse(job["retryAllowed"])
            acquisition = ctx.get("job", "job-2")
            self.assertEqual(acquisition["attempts"][-1]["status"], "stopped")
            self.assertEqual(ctx.get("capacityReservation", "reservation-1")["status"], "uncertain")
            pause = ctx.get("planPause", "programme-1")
            self.assertEqual(pause["status"], "paused")
            self.assertTrue(pause["founder"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work-dir", required=True, type=Path)
    options = parser.parse_args()
    RecoveryTest.work_dir = options.work_dir
    os.umask(0o077)
    unittest.main(argv=[sys.argv[0]], verbosity=2)

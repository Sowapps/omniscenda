"""Exercise the inbox with OS exports and a disposable local Git origin."""
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / "publication-inbox.py"
INBOX = runpy.run_path(str(SCRIPT))
BATCH = INBOX["BATCH"]
D = INBOX["D"]
FIXTURES = runpy.run_path(str(HERE / "publication-batch.py"))


class PublicationInbox(unittest.TestCase):
    def setUp(self):
        self.fixture = FIXTURES["Delivery"]()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.enterContext(patch.dict(os.environ, GIT_ALLOW_PROTOCOL="file"))
        self.inbox = self.fixture.fixture.os.root / "inbox"
        self.receipts = self.fixture.root / "local/receipts"
        for directory in (self.inbox, self.receipts):
            directory.mkdir(mode=0o700)
        self.git = self.fixture.git

    def write_receipt(self, key, raw):
        path = self.receipts / (key + ".json")
        path.write_bytes(raw)
        path.chmod(0o600)
        return path

    def export(self, key, *other, source="iw1"):
        path = self.inbox / (key + ".json")
        digest = INBOX["SOURCE"]["H"]["export"](self.fixture.fixture.os.home, [key, *other], source, path)
        receipt = self.write_receipt(key, INBOX["encode"](dict(article=key, source=source, sha256=digest)))
        return path, receipt

    def command(self, *options):
        return ["--inbox", str(self.inbox), "--receipts", str(self.receipts), "--source", "iw1",
                "--base", self.fixture.base, "--root", str(self.fixture.root), *options]

    def cli(self, *options, status=0):
        result = subprocess.run([sys.executable, "-IB", str(SCRIPT), *self.command(*options)],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, status, result.stderr + result.stdout)
        return [json.loads(line) for line in result.stdout.splitlines()]

    def in_process(self, *options, status=0):
        output = StringIO()
        with patch.object(sys, "argv", [str(SCRIPT), *self.command(*options)]), redirect_stdout(output):
            self.assertEqual(INBOX["main"](), status, output.getvalue())
        return [json.loads(line) for line in output.getvalue().splitlines()]

    def private_batch(self, branch):
        return BATCH["delivery_folder"](self.fixture.root, branch)

    def test_application_campaign_through_confirmed_remote(self):
        # Isolate the installed instance from the legacy origin fixture's identity doubles.
        subprocess.run([sys.executable, "-IB", "-c", """
from pathlib import Path
import runpy, sys
fixture = runpy.run_path(sys.argv[1])["Campaign"]()
try:
    fixture.setUp()
    from v1_campaign import deliver
    result = fixture.tick()
    deliver(fixture.home, result["article"], "iw1", Path(sys.argv[2]), Path(sys.argv[3]))
    assert fixture.tick()["status"] == "idle" and len(fixture.turns) == 3
finally:
    fixture.doCleanups()
""", HERE.parents[2] / "app/tests/v1-campaign.py", self.inbox, self.receipts], check=True, timeout=30)
        sent, = self.cli("--run")
        self.assertEqual(sent["status"], "confirmed")
        remote = self.fixture.remote(sent["branch"])
        self.assertEqual(sent["confirmed"], remote)
        repeat, = self.cli("--run")
        self.assertEqual(repeat["confirmed"], remote)
        self.assertEqual(repeat["status"], "already-confirmed")

    def test_simulate_deliver_and_repeat_without_changing_originals(self):
        key = self.fixture.article()["id"]
        payload, receipt = self.export(key)
        originals = payload.read_bytes(), receipt.read_bytes()
        original_stats = [path.stat() for path in (payload, receipt)]
        ready, = self.cli("--root", str(self.inbox))  # Simulation works without a repository.
        branch = ready["branch"]
        self.assertEqual(ready["status"], "ready")
        self.assertFalse(self.private_batch(branch).exists())
        self.assertFalse(self.fixture.remote(branch))
        sent, = self.cli("--run")
        self.assertEqual(sent["status"], "confirmed")
        remote = self.fixture.remote(branch)
        self.assertEqual(sent["confirmed"], remote)
        repeat, = self.cli("--run")
        self.assertEqual(repeat, dict(article=key, status="already-confirmed", branch=branch, confirmed=remote))
        folder = self.private_batch(branch)
        self.assertEqual((folder / "handoff.json").read_bytes(), originals[0])
        self.assertEqual((folder / "receipt.json").read_bytes(), originals[1])
        for path in (folder, folder / "handoff.json", folder / "receipt.json", folder / "delivery.json"):
            self.assertEqual(path.stat().st_mode & 0o077, 0)
        self.assertEqual((payload.read_bytes(), receipt.read_bytes()), originals)
        for path, before in zip((payload, receipt), original_stats):
            self.assertTrue(os.path.samestat(path.stat(), before))
            self.assertEqual(path.stat().st_mtime_ns, before.st_mtime_ns)
        self.assertEqual(self.git("rev-list", "--count", self.fixture.base + ".." + remote), "1")
        self.assertEqual(self.git("rev-parse", "HEAD"), self.fixture.base)
        self.assertEqual(self.fixture.remote("develop"), self.fixture.base)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertFalse(self.git("ls-tree", "-r", remote, "--", "local"))
        _, _, entries = D["load_inventory"](folder / "0/app/catalogue")
        self.assertIn(key, entries)

    def test_bad_inputs_are_blocked_before_delivery(self):
        key = self.fixture.article()["id"]
        packet, receipt = self.export(key)
        proof = receipt.read_bytes()
        data = json.loads(proof)
        cases = (
            (b'{"article":"duplicate",' + proof.lstrip()[1:], "Duplicate JSON"),
            (INBOX["encode"](dict(data, extra=True)), "Invalid receipt"),
            (INBOX["encode"](dict(data, article="article-" + "0" * 24)), "Invalid receipt"),
            (INBOX["encode"](dict(data, source="other")), "Invalid receipt"),
            (INBOX["encode"](dict(data, sha256="0" * 64)), "SHA-256 mismatch"),
        )
        for raw, reason in cases:
            with self.subTest(reason=reason):
                receipt.write_bytes(raw)
                row, = self.cli("--run", status=2)
                self.assertEqual(row["status"], "blocked")
                self.assertIn(reason, row["reason"])
        receipt.unlink()
        row, = self.cli("--run", status=2)
        self.assertIn("Missing independent receipt", row["reason"])
        receipt.write_bytes(proof)
        receipt.chmod(0o644)
        row, = self.cli("--run", status=2)
        self.assertEqual(row["status"], "blocked")
        receipt.chmod(0o600)
        original = packet.with_suffix(".original")
        packet.rename(original)
        for make_link in (lambda: packet.symlink_to(original), lambda: os.link(original, packet)):
            make_link()
            row, = self.cli("--run", status=2)
            self.assertEqual(row["status"], "blocked")
            packet.unlink()
        self.assertFalse(list((self.fixture.root / "local").glob("batch-*")))

    def test_scope_and_expiry(self):
        key, other = (self.fixture.article(title)["id"] for title in ("First", "Second"))
        packet, receipt = self.export(key, other)
        row, = self.cli("--run", status=2)
        self.assertIn("exactly the article", row["reason"])
        packet.unlink()
        self.export(key)
        expires = json.loads(packet.read_bytes())["expiresAt"]
        with patch.object(INBOX["time"], "time", return_value=expires):
            row, = self.in_process("--run", status=2)
        self.assertEqual(row["status"], "expired")
        self.assertTrue(packet.exists() and receipt.exists())

    def test_push_refused_then_replayed_using_same_local_commit(self):
        key = self.fixture.article()["id"]
        packet, _ = self.export(key)
        branch = self.cli()[0]["branch"]
        hook = self.fixture.origin / "hooks/pre-receive"
        hook.write_text(f"#!{sys.executable} -IB\nraise SystemExit(1)\n")
        hook.chmod(0o700)
        row, = self.cli("--run", status=2)
        self.assertIn("push failed", row["reason"])
        journal = self.private_batch(branch) / "delivery.json"
        pending = BATCH["read"](journal)["sending"]
        self.assertTrue(pending)
        self.assertFalse(self.fixture.remote(branch))
        hook.unlink()
        expires = json.loads(packet.read_bytes())["expiresAt"]
        with patch.object(INBOX["time"], "time", return_value=expires):
            expired, = self.in_process("--run", status=2)
        self.assertEqual(expired["status"], "expired")
        self.assertFalse(self.fixture.remote(branch))
        self.assertEqual(BATCH["read"](journal)["sending"], pending)
        sent, = self.cli("--run")
        self.assertEqual(sent["confirmed"], pending)
        self.assertEqual(self.fixture.remote(branch), pending)
        self.assertEqual(self.git("rev-list", "--count", self.fixture.base + ".." + pending), "1")

    def test_lost_ack_recovered_after_expiry_without_original_packet(self):
        key = self.fixture.article()["id"]
        packet, _ = self.export(key)
        branch = self.cli()[0]["branch"]
        expires = json.loads(packet.read_bytes())["expiresAt"]
        send = BATCH["send"]

        def interrupted(*args):
            send(*args)
            raise InterruptedError

        with patch.dict(BATCH["Batch"].flush.__globals__, send=interrupted):
            row, = self.in_process("--run", status=2)
        self.assertEqual(row["status"], "blocked")
        journal = self.private_batch(branch) / "delivery.json"
        remote = self.fixture.remote(branch)
        self.assertTrue(remote)
        self.assertEqual(BATCH["read"](journal)["sending"], remote)
        packet.rename(packet.with_suffix(".held"))
        with patch.object(INBOX["time"], "time", return_value=expires), patch.dict(
                BATCH["Batch"].flush.__globals__, send=lambda *_: self.fail("Replayed remote push")):
            row, = self.in_process("--run")
        self.assertEqual(row, dict(article=key, status="already-confirmed", branch=branch, confirmed=remote))
        state = BATCH["read"](journal)
        self.assertEqual(state["confirmed"], remote)
        self.assertIsNone(state["sending"])

    def test_conflict_blocks_only_affected_packet(self):
        key = self.fixture.article("Conflicting subject")["id"]
        self.export(key)
        branch = self.cli()[0]["branch"]
        self.git("push", "-q", "origin", self.fixture.base + ":refs/heads/" + branch)
        other = self.fixture.article("Independent subject")["id"]
        self.export(other)
        rows = {row["article"]: row for row in self.cli("--run", status=2)}
        self.assertIn("Unexpected remote", rows[key]["reason"])
        self.assertEqual(self.fixture.remote(branch), self.fixture.base)
        self.assertEqual(rows[other]["status"], "confirmed")
        self.assertEqual(rows[other]["confirmed"], self.fixture.remote(rows[other]["branch"]))


if __name__ == "__main__":
    unittest.main()

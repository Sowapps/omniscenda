"""Exercise the local feedback CLI against disposable stores and credentials."""

from contextlib import closing, redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

BIN = Path(__file__).resolve().parents[1] / "bin"
sys.path.insert(0, str(BIN))

import storage_path
from v1_api import fingerprint
from v1_core import Context, connect
import v1_feedback as feedback
import v1_feedback_cli as cli
from v1_runner import LocalAPI


FOUNDER = "1a" * 32
DELEGATE = "2b" * 32
UNRELATED = "3c" * 32
PRIVATE_TEXT = "synthetic-private@example.invalid"
SIGNAL = dict(role="reviewer", outcome="insufficient", category="coverage-gap", severity="high")


def key_file(path, value):
    path.touch(mode=0o600, exist_ok=False)
    path.write_text(value, encoding="ascii")
    return path


class FeedbackCLI(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.umask, os.umask(0o077))
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = self.root / "instance"
        self.home.mkdir(mode=0o700)

    def install_fixture(self):
        keys = self.home / "keys"
        keys.mkdir(mode=0o700)
        founder = key_file(keys / "founder.key", FOUNDER)
        connect(self.home).close()
        return founder

    def call(self, *args, status=0, home=None):
        result = subprocess.run(
            [sys.executable, "-B", "-S", str(BIN / "v1_feedback_cli.py"),
             "--home", str(self.home if home is None else home), *map(str, args)],
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, status, result.stderr)
        for value in (FOUNDER, DELEGATE, UNRELATED, PRIVATE_TEXT, str(self.root)):
            self.assertNotIn(value, result.stdout + result.stderr)
        if status:
            self.assertEqual(result.stdout, "")
            self.assertTrue(result.stderr)
            return result.stderr
        self.assertEqual(result.stderr, "")
        return json.loads(result.stdout)

    def record(self, number=1, at=10, **fields):
        with patch.object(feedback, "time", return_value=at):
            return feedback.record(self.home, attempt=f"attempt-{number:064x}", **(SIGNAL | fields))

    def test_keyless_summary_projects_group_aggregates(self):
        self.assertEqual(self.call("summary"), {"groups": []})
        self.assertEqual(list(self.home.iterdir()), [])
        first = self.record()
        self.assertEqual(self.record(at=20), first)
        self.assertEqual(self.record(2, at=30), first)
        second = self.record(severity="medium")
        with patch.object(feedback, "time", return_value=40):
            self.assertTrue(feedback.resolve(self.home, first))
        self.assertEqual(self.call("summary"), {"groups": [
            dict(SIGNAL, key=first, count=2, first_seen=10, last_seen=30, resolved_at=40),
            dict(SIGNAL, key=second, severity="medium", count=1, first_seen=10, last_seen=10, resolved_at=None),
        ]})
        self.assertFalse((self.home / "application.sqlite").exists())
        self.assertFalse((self.home / "keys").exists())

    def test_founder_closure_replay_and_new_occurrence(self):
        self.install_fixture()
        # A separately stored private copy must match the instance's current key.
        founder = key_file(self.root / "maintenance.key", FOUNDER + "\n")
        group = self.record()
        missing = "feedback-" + "0" * 32
        self.assertEqual(self.call("resolve", missing, "--key-file", founder), {"changed": False})
        self.assertEqual(self.call("resolve", group, "--key-file", founder), {"changed": True})
        closed = self.call("summary")
        self.assertIsInstance(closed["groups"][0]["resolved_at"], int)
        self.assertEqual(self.call("resolve", group, "--key-file", founder), {"changed": False})
        self.record(at=20)
        self.assertEqual(self.call("summary"), closed)
        self.record(2, at=30)
        row, = self.call("summary")["groups"]
        self.assertEqual((row["key"], row["resolved_at"], row["count"]), (group, None, 2))

    def test_purge_batches_preserve_open_recent_and_editorial_records(self):
        founder = self.install_fixture()
        with closing(connect(self.home)) as db:
            ctx = Context(db, self.home, {"id": "founder", "founder": True}, "D11")
            db.execute("BEGIN")
            ctx.save("decision", "synthetic-decision", {"reason": PRIVATE_TEXT})
            db.commit()
            decisions = list(map(tuple, db.execute("SELECT * FROM records WHERE kind='decision'")))
            history = list(map(tuple, db.execute("SELECT * FROM history WHERE kind='decision'")))
        for number in range(feedback.PURGE_LIMIT + 3):
            old = self.record(number)
        recent = self.record(category="instruction-limit")
        open_group = self.record(category="tool-limit")
        with patch.object(feedback, "time", return_value=20):
            self.assertTrue(feedback.resolve(self.home, old))
        with patch.object(feedback, "time", return_value=30):
            self.assertTrue(feedback.resolve(self.home, recent))

        def purge(cutoff):
            return self.call("purge", "--older-than", cutoff, "--key-file", founder)

        self.assertEqual(purge(20), {"removed": 0})
        self.assertEqual(purge(30), {"removed": feedback.PURGE_LIMIT})
        groups = {row["key"]: row for row in self.call("summary")["groups"]}
        self.assertEqual((groups[old]["count"], groups[old]["resolved_at"]), (3, 20))
        self.assertEqual(purge(30), {"removed": 3})
        self.assertEqual(purge(30), {"removed": 0})
        self.assertEqual({row["key"] for row in self.call("summary")["groups"]}, {open_group, recent})
        self.assertEqual(purge(31), {"removed": 1})
        self.assertEqual([row["key"] for row in self.call("summary")["groups"]], [open_group])
        with closing(connect(self.home, readonly=True)) as db:
            self.assertEqual(list(map(tuple, db.execute("SELECT * FROM records WHERE kind='decision'"))), decisions)
            self.assertEqual(list(map(tuple, db.execute("SELECT * FROM history WHERE kind='decision'"))), history)

    def test_missing_wrong_delegated_and_rotated_keys_are_denied(self):
        founder = self.install_fixture()
        delegate = key_file(founder.with_name("delegate.key"), DELEGATE)
        LocalAPI(self.home, founder)("O03", {
            "identityRef": "synthetic-supervisor", "kind": "agent", "supervisor": True,
            "fingerprint": fingerprint(DELEGATE),
        }, "register-synthetic-supervisor")
        self.assertIs(LocalAPI(self.home, delegate)("O01", {})["supervisor"], True)
        wrong = key_file(founder.with_name("wrong.key"), UNRELATED)
        old = key_file(self.root / "stale.key", FOUNDER)
        founder.write_text("4d" * 32, encoding="ascii")
        closed = self.record()
        feedback.resolve(self.home, closed)
        group = self.record(category="tool-limit")
        before = self.call("summary")
        for path in (delegate, wrong, old, founder.with_name("missing.key")):
            with self.subTest(path=path.name):
                self.assertEqual(self.call("resolve", group, "--key-file", path, status=1),
                                 "Founder authentication failed.\n")
                self.call("purge", "--older-than", 2**63 - 1, "--key-file", path, status=1)
        self.call("resolve", group, status=2)
        self.call("purge", "--older-than", 2**63 - 1, status=2)
        self.assertEqual(self.call("summary"), before)

    def test_path_guards(self):
        founder = self.install_fixture()
        group = self.record()
        alias = self.root / "alias"
        alias.symlink_to(self.home)
        self.call("summary", home=alias, status=1)
        self.call("summary", home=self.root / ".." / self.root.name / "instance", status=1)
        self.home.chmod(0o750)
        self.call("summary", status=1)
        self.home.chmod(0o700)
        with (patch.object(os, "geteuid", return_value=self.home.stat().st_uid + 1),
              redirect_stdout(StringIO()) as output, redirect_stderr(StringIO()) as errors):
            self.assertEqual(cli.main(["--home", str(self.home), "summary"]), 1)
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(errors.getvalue(), "An owner-only private instance is required.\n")
        symlink = self.root / "alias.key"
        symlink.symlink_to(founder)
        self.call("resolve", group, "--key-file", symlink, status=1)
        self.call("resolve", group, "--key-file", alias / "keys" / "founder.key", status=1)
        self.call("resolve", group, "--key-file", "keys/founder.key", status=1)
        hardlink = self.root / "hardlink.key"
        os.link(founder, hardlink)
        self.call("resolve", group, "--key-file", hardlink, status=1)
        hardlink.unlink()
        founder.chmod(0o640)
        self.call("resolve", group, "--key-file", founder, status=1)
        founder.chmod(0o600)

        reserved = self.root / "local"
        reserved.mkdir(mode=0o700)
        forbidden = key_file(reserved / "founder.key", FOUNDER)
        with (patch.object(storage_path, "OPERATOR_LOCAL", reserved),
              redirect_stdout(StringIO()) as output, redirect_stderr(StringIO()) as errors):
            self.assertEqual(cli.main(["--home", str(reserved), "summary"]), 1)
            self.assertEqual(cli.main(["--home", str(self.home), "resolve", group, "--key-file", str(forbidden)]), 1)
        self.assertEqual(output.getvalue(), "")
        self.assertNotIn(str(reserved), errors.getvalue())
        self.assertIsNone(self.call("summary")["groups"][0]["resolved_at"])

    def test_diagnostics_and_invalid_metadata_do_not_echo_input(self):
        self.call("resolve", FOUNDER, "--key-file", self.root / PRIVATE_TEXT, status=2)
        self.call("purge", "--older-than", PRIVATE_TEXT, "--key-file", FOUNDER, status=2)
        self.call("purge", "--older-than", 2**63, "--key-file", FOUNDER, status=2)
        self.call("summary", "--key-file", FOUNDER, status=2)
        self.call(PRIVATE_TEXT, status=2)
        self.record()
        journal = self.home / "feedback" / "journal.sqlite3"
        with closing(sqlite3.connect(journal)) as db, db:
            db.execute("UPDATE signals SET category=?", (PRIVATE_TEXT,))
        self.assertEqual(self.call("summary", status=1), "Feedback journal unavailable or invalid.\n")
        journal.write_bytes(PRIVATE_TEXT.encode("ascii"))
        self.assertEqual(self.call("summary", status=1), "Feedback journal unavailable or invalid.\n")


if __name__ == "__main__":
    unittest.main()

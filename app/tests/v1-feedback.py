"""Exercise the local V1 feedback journal on disposable instance directories."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

BIN = Path(__file__).resolve().parents[1] / "bin"
sys.path.insert(0, str(BIN))

import v1_feedback as feedback


def attempt(number):
    return f"attempt-{number:064x}"


DEFAULT = dict(role="reviewer", outcome="insufficient", category="coverage-gap", severity="high")


class Feedback(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.directory = self.home / "feedback"
        self.database = self.directory / "journal.sqlite3"

    def record(self, number=1, **fields):
        return feedback.record(self.home, **(dict(attempt=attempt(number), **DEFAULT) | fields))

    def at(self, timestamp, call, *args, **kwargs):
        with patch.object(feedback, "time", return_value=timestamp):
            return call(*args, **kwargs)

    def process(self, code, *args):
        return subprocess.run(
            [sys.executable, "-B", "-S", "-c", code, str(BIN), str(self.home), *args],
            check=True, capture_output=True, text=True, timeout=15,
        ).stdout.strip()

    def test_empty_reads_and_invalid_inputs_leave_no_store(self):
        self.assertEqual(feedback.summary(self.home), [])
        self.assertFalse(feedback.resolve(self.home, "feedback-" + "0" * 32))
        self.assertEqual(feedback.purge(self.home, 100), 0)
        marker = "PRIVATE evidence / bearer=do-not-retain"
        for field in ("attempt", "role", "outcome", "category", "severity"):
            for value in (marker, "x\x00", "é", "x" * 8192, None, [], {}, True):
                with self.subTest(field=field, value=type(value)):
                    with self.assertRaises(ValueError) as error:
                        self.record(**{field: value})
                    self.assertNotIn(marker, str(error.exception))
        for value in (-1, 2**63, 1.0, True, "1", None):
            with self.assertRaises(ValueError):
                feedback.purge(self.home, value)
        with self.assertRaises(ValueError):
            feedback.resolve(self.home, marker)
        self.assertFalse(self.directory.exists())

    def test_roles_outcomes_and_withheld_omission(self):
        signals = (
            ("author", "success", "completion", "info"),
            ("reviewer", "insufficient", "coverage-gap", "high"),
            ("validator", "insufficient", "insufficient-research", "high"),
            ("worker", "failed", "error", "critical"),
            ("operator", "limited", "tool-limit", "medium"),
            ("founder", "limited", "instruction-limit", "low"),
            ("worker", "abandoned", "abandonment", "medium"),
        )
        for role, outcome, category, severity in signals:
            self.record(role=role, outcome=outcome, category=category, severity=severity)
        rows = feedback.summary(self.home)
        self.assertEqual({(r["role"], r["outcome"], r["category"], r["severity"]) for r in rows}, set(signals))
        self.assertTrue(all(r["count"] == 1 and r["attempts"] == [attempt(1)] for r in rows))
        self.assertEqual(len({r["key"] for r in rows}), len(signals))
        self.assertEqual({r[0] for r in signals}, set(feedback.ROLES))
        self.assertEqual({r[1] for r in signals}, set(feedback.OUTCOMES))
        self.assertEqual({r[3] for r in signals}, set(feedback.SEVERITIES))
        for category in feedback.CATEGORIES:
            self.record(category=category, attempt="attempt-" + "f" * 24)

    def test_replays_recurrence_closure_and_reopening(self):
        key = self.at(20, self.record, 1)
        self.assertEqual(self.at(30, self.record, 1), key)
        self.assertEqual(self.at(40, self.record, 2), key)
        expected = [dict(key=key, **DEFAULT, count=2, attempts=[attempt(1), attempt(2)],
                         first_seen=20, last_seen=40, resolved_at=None)]
        self.assertEqual(feedback.summary(self.home), expected)
        self.assertTrue(self.at(50, feedback.resolve, self.home, key))
        self.assertFalse(self.at(60, feedback.resolve, self.home, key))
        self.assertEqual(self.at(70, self.record, 1), key)
        self.assertEqual(feedback.summary(self.home), [dict(expected[0], resolved_at=50)])
        self.assertEqual(self.at(80, self.record, 3), key)
        self.assertEqual(feedback.summary(self.home), [dict(expected[0], count=3, last_seen=80,
                                                             attempts=[attempt(i) for i in range(1, 4)])])
        key2 = self.record(1, severity="critical")
        self.assertNotEqual(key, key2)

    def test_bounded_purge_preserves_open_groups_and_decisions(self):
        decision_path = self.home / "application.sqlite"
        with closing(sqlite3.connect(decision_path)) as db, db:
            db.execute("CREATE TABLE decisions (key TEXT PRIMARY KEY, decision TEXT)")
            db.execute("INSERT INTO decisions VALUES ('revision-1', 'approve')")
        decision_data = decision_path.read_bytes()
        total = feedback.PURGE_LIMIT + 3
        for i in range(total):
            old = self.at(10, self.record, i)
        self.assertTrue(self.at(20, feedback.resolve, self.home, old))
        open_key = self.at(1, self.record, 1, category="tool-limit")
        newer = self.at(2, self.record, 1, category="instruction-limit")
        self.assertTrue(self.at(30, feedback.resolve, self.home, newer))

        self.assertEqual(feedback.purge(self.home, 20), 0)
        self.assertEqual(feedback.purge(self.home, 30), feedback.PURGE_LIMIT)
        groups = {r["key"]: r for r in feedback.summary(self.home)}
        self.assertEqual(groups[old]["attempts"], [attempt(i) for i in range(total - 3, total)])
        self.assertEqual(groups[old]["resolved_at"], 20)
        self.assertEqual(self.at(40, self.record, total - 1), old)
        self.assertEqual(feedback.purge(self.home, 30), 3)
        self.assertFalse(feedback.resolve(self.home, old))
        self.assertEqual(feedback.purge(self.home, 30), 0)
        self.assertEqual(feedback.purge(self.home, 31), 1)
        self.assertEqual([r["key"] for r in feedback.summary(self.home)], [open_key])
        recreated = self.record(0)
        self.assertNotEqual(recreated, old)
        self.assertFalse(feedback.resolve(self.home, old))
        self.assertEqual(decision_path.read_bytes(), decision_data)

    def test_failed_record_rolls_back_aggregate_and_initialization(self):
        with patch.object(feedback, "time", side_effect=RuntimeError("fixture failure")):
            with self.assertRaises(RuntimeError):
                self.record()
        self.assertEqual(feedback.summary(self.home), [])
        self.record()
        with patch.object(feedback, "time", side_effect=RuntimeError("fixture failure")):
            with self.assertRaises(RuntimeError):
                self.record(category="error")
        self.assertEqual([r["category"] for r in feedback.summary(self.home)], [DEFAULT["category"]])

    def test_private_modes_and_unsafe_paths(self):
        previous_mask = os.umask(0)
        try:
            self.record()
        finally:
            os.umask(previous_mask)
        self.assertEqual(stat.S_IMODE(self.directory.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(self.database.stat().st_mode), 0o600)
        for path, permissions in ((self.home, 0o700), (self.directory, 0o700), (self.database, 0o600)):
            path.chmod(permissions | 0o004)
            try:
                with self.assertRaises(PermissionError):
                    feedback.summary(self.home)
            finally:
                path.chmod(permissions)

        alias = self.home / "alias"
        alias.symlink_to(self.home, target_is_directory=True)
        with self.assertRaises(PermissionError):
            feedback.summary(alias)

        saved = self.home / "saved-feedback"
        self.directory.rename(saved)
        self.directory.symlink_to(saved, target_is_directory=True)
        with self.assertRaises(PermissionError):
            self.record()
        self.directory.unlink()
        saved.rename(self.directory)

        previous = self.database.with_name("saved")
        self.database.rename(previous)
        self.database.symlink_to(previous)
        with self.assertRaises(PermissionError):
            self.record()
        self.database.unlink()
        os.link(previous, self.database)
        with self.assertRaises(PermissionError):
            feedback.summary(self.home)
        self.database.unlink()
        previous.rename(self.database)

        for suffix in ("-journal", "-wal", "-shm"):
            sidecar = self.database.with_name(self.database.name + suffix)
            sidecar.symlink_to(alias / "absent")
            with self.assertRaises(PermissionError):
                self.record()
            sidecar.unlink()
        self.assertEqual(feedback.summary(self.home)[0]["count"], 1)

    def test_refuses_foreign_version_and_corrupt_file(self):
        self.directory.mkdir(mode=0o700)
        self.database.touch(mode=0o600)
        with closing(sqlite3.connect(self.database)) as db:
            db.execute("CREATE TABLE foreign_records (decision TEXT)")
        original = self.database.read_bytes()
        with self.assertRaises(sqlite3.DatabaseError):
            self.record()
        self.assertEqual(self.database.read_bytes(), original)
        self.database.unlink()

        self.record()
        with closing(sqlite3.connect(self.database)) as db:
            db.execute("PRAGMA user_version = 2")
        original = self.database.read_bytes()
        with self.assertRaises(sqlite3.DatabaseError):
            feedback.summary(self.home)
        self.assertEqual(self.database.read_bytes(), original)

        original = b"damaged storage fixture"
        self.database.write_bytes(original)
        with self.assertRaises(sqlite3.DatabaseError):
            self.record()
        self.assertEqual(self.database.read_bytes(), original)

    def test_concurrent_process_creation_and_thread_replays(self):
        script = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import v1_feedback as feedback
for i in [int(sys.argv[3]), 100]:
    key = feedback.record(Path(sys.argv[2]), attempt=f'attempt-{i:064x}', role='reviewer',
                          outcome='insufficient', category='coverage-gap', severity='high')
print(key)
"""
        with ThreadPoolExecutor(max_workers=8) as pool:
            keys = list(pool.map(lambda i: self.process(script, str(i)), range(8)))
            keys.extend(pool.map(self.record, [50] * 16))
        self.assertEqual(len(set(keys)), 1)
        row, = feedback.summary(self.home)
        self.assertEqual(row["count"], 10)
        self.assertEqual(set(row["attempts"]), {attempt(i) for i in (*range(8), 50, 100)})

    def test_purge_racing_with_new_attempt_retains_the_new_occurrence(self):
        key = self.at(10, self.record, 1)
        self.at(20, feedback.resolve, self.home, key)
        with ThreadPoolExecutor(max_workers=2) as pool:
            purged = pool.submit(feedback.purge, self.home, 21)
            saved = pool.submit(self.record, 2)
            removed, current_key = purged.result(), saved.result()
        row, = feedback.summary(self.home)
        self.assertIsNone(row["resolved_at"])
        self.assertEqual(row["key"], current_key)
        self.assertEqual(row["attempts"], [attempt(2)] if removed else [attempt(1), attempt(2)])

    def test_recovers_uncommitted_deletions_after_process_exit(self):
        for i in range(125):
            self.record(i)
        self.process("""
import os
import sqlite3
import sys
from pathlib import Path
db = sqlite3.connect(Path(sys.argv[2]) / 'feedback' / 'journal.sqlite3')
db.execute('PRAGMA cache_size = 1')
db.execute('DELETE FROM occurrences')
db.execute('DELETE FROM signals')
os._exit(0)
""")
        self.assertTrue(self.database.with_name(self.database.name + "-journal").is_file())
        row, = feedback.summary(self.home)
        self.assertEqual(row["count"], 125)
        self.assertEqual(set(row["attempts"]), {attempt(i) for i in range(125)})
        self.assertTrue(feedback.resolve(self.home, row["key"]))


if __name__ == "__main__":
    unittest.main()

"""Offline regression tests for catalogue parity."""

from copy import deepcopy
import json
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "reconcile-catalogues.py"
FIXTURE = runpy.run_path(str(Path(__file__).with_name("catalogue-delivery.py")))
encode = FIXTURE["encode"]
inventory = FIXTURE["inventory"]
entry = FIXTURE["entry"]
fact = FIXTURE["fact"]
FIRST, SECOND, THIRD = (FIXTURE[key] for key in ("FIRST", "SECOND", "THIRD"))


class ReconcileTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.before = self.root / "before"
        self.after = self.root / "after"
        self.withdrawals = self.root / "withdrawals.json"
        self.first = entry(FIRST)
        self.second = entry(SECOND)
        self.second["article"]["slug"] = "other"
        self.base = {"first.json": self.first, "second.json": self.second}
        self.install(self.before, self.base)

    def install(self, root, entries):
        directory = root / "knowledges"
        directory.mkdir(parents=True, exist_ok=True)
        for path in directory.iterdir():
            path.unlink()
        files = {name: row if isinstance(row, bytes) else encode(row) for name, row in entries.items()}
        for name, raw in files.items():
            (directory / name).write_bytes(raw)
        (root / "knowledges.sha256").write_bytes(inventory(files))

    def invoke(self, *, declared=None):
        command = [sys.executable, "-IB", str(SCRIPT), "--before", str(self.before),
                   "--after", str(self.after)]
        if declared is not None:
            self.withdrawals.write_bytes(encode(declared))
            command.extend(("--withdrawals", str(self.withdrawals)))
        return subprocess.run(command, capture_output=True, text=True, check=False)

    def result(self, status, *, declared=None):
        run = self.invoke(declared=declared)
        self.assertEqual(run.returncode, status, run.stderr)
        self.assertEqual(run.stderr, "")
        for value in (FIRST, SECOND, THIRD, "first.json", "second.json", str(self.root), "PRIVATE"):
            self.assertNotIn(value, run.stdout)
        return json.loads(run.stdout)

    def correct(self, original):
        head = deepcopy(original["article"])
        head["revision"] += 1
        event = dict(original["history"][-1], revision=head["revision"], op="correct")
        return dict(article=head, versions=[*original["versions"], deepcopy(original["article"])],
                    history=[*deepcopy(original["history"]), event])

    def link(self, source, target=SECOND):
        source["article"]["relations"].append(
            dict(kind="related_to", target=target, label="PRIVATE", refs=["source-1"])
        )

    def test_corrected_catalogue_is_repeatable_and_read_only(self):
        self.first["article"]["facts"] = [
            dict(fact(value, "unknown" if value is None else "documented"), id=f"sample-{index}")
            for index, value in enumerate((None, False, 0, 0.125, "0.125"))
        ]
        self.link(self.first)
        self.install(self.before, self.base)
        new = self.correct(self.first)
        new["article"]["facts"][1]["value"] = True
        self.install(self.after, {**self.base, "first.json": new})
        originals = {path: (path.read_bytes(), path.stat().st_mtime_ns)
                     for path in self.root.rglob("*") if path.is_file()}
        first = self.invoke()
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(self.invoke().stdout, first.stdout)
        self.assertEqual(json.loads(first.stdout)["after_totals"]["revisions"], 3)
        self.assertEqual({path: (path.read_bytes(), path.stat().st_mtime_ns)
                          for path in self.root.rglob("*") if path.is_file()}, originals)

    def test_missing_revision_and_event_after_valid_repack(self):
        new = self.correct(self.first)
        new["versions"].clear()
        new["history"].pop(0)
        self.install(self.after, {**self.base, "first.json": new})
        self.assertEqual(self.result(1)["issues"],
                         [dict(code="missing_revision", before_line=1, after_line=1, revision=1)])

    def test_historical_event_and_value_type_change(self):
        for old, replacement in ((False, 0), (0, 0.0), ("0", 0), (None, False)):
            with self.subTest(old=old, replacement=replacement):
                self.first["article"]["facts"] = [fact(old, "unknown" if old is None else "documented")]
                self.install(self.before, self.base)
                new = self.correct(self.first)
                new["versions"][0]["facts"] = [fact(replacement)]
                new["history"][0]["at"] = "2026-02-01T00:00:00+00:00"
                self.install(self.after, {**self.base, "first.json": new})
                self.assertEqual([row["code"] for row in self.result(1)["issues"]],
                                 ["changed_revision", "changed_event"])

    def test_decimal_precision(self):
        self.first["article"]["facts"] = [fact(0.1)]
        original = encode(self.first).replace(b'"value": 0.1', b'"value": 0.10000000000000000001')
        changed = original.replace(b'0.10000000000000000001', b'0.10000000000000000002')
        self.install(self.before, {**self.base, "first.json": original})
        self.install(self.after, {**self.base, "first.json": changed})
        self.assertEqual(self.result(1)["issues"][0]["code"], "changed_revision")

    def test_missing_file_and_dangling_links_across_revisions(self):
        self.link(self.first)
        self.install(self.before, self.base)
        self.install(self.after, {"first.json": self.correct(self.first)})
        issues = self.result(1)["issues"]
        self.assertEqual([row["code"] for row in issues],
                         ["missing_file", "missing_relation_target", "missing_relation_target"])
        self.assertEqual([row["current"] for row in issues[1:]], [False, True])
        result = self.result(1, declared=[SECOND])
        self.assertEqual(result["withdrawn"], 1)
        self.assertEqual([row["code"] for row in result["issues"]], ["relation_to_withdrawal"] * 2)

    def test_clean_withdrawal_and_unmatched_declarations(self):
        self.install(self.after, {"first.json": self.first})
        self.assertEqual(self.result(0, declared=[SECOND])["withdrawn"], 1)
        self.assertEqual([row["code"] for row in self.result(1, declared=[FIRST, SECOND, THIRD])["issues"]],
                         ["unknown_withdrawals", "withdrawal_still_present"])

    def test_correction_drops_current_link(self):
        self.link(self.first)
        self.install(self.before, self.base)
        new = self.correct(self.first)
        new["article"]["relations"].clear()
        self.install(self.after, {**self.base, "first.json": new})
        self.assertEqual(self.result(1)["issues"][0]["code"], "removed_current_relations")
        self.install(self.after, {"first.json": new})
        self.assertEqual([row["code"] for row in self.result(1, declared=[SECOND])["issues"]],
                         ["relation_to_withdrawal"])

    def test_filename_address_change_and_slug_collision(self):
        new = self.correct(self.first)
        new["article"]["slug"] = self.second["article"]["slug"]
        self.install(self.after, {"renamed.json": new, "second.json": self.second})
        self.assertEqual([row["code"] for row in self.result(1)["issues"]],
                         ["file_renamed", "address_review", "slug_collision"])

    def test_redacted_input_errors(self):
        self.install(self.after, self.base)
        for declared in ([SECOND, SECOND], ["PRIVATE"], {"PRIVATE": True}):
            run = self.invoke(declared=declared)
            self.assertEqual((run.returncode, run.stdout, run.stderr),
                             (2, "", "Invalid or unreadable withdrawals input.\n"))
        (self.after / "knowledges" / "first.json").unlink()
        run = self.invoke()
        self.assertEqual((run.returncode, run.stdout, run.stderr),
                         (2, "", "Inventory mismatch in after input.\n"))
        self.install(self.after, {**self.base, "first.json": dict(self.first, PRIVATE=True)})
        run = self.invoke()
        self.assertEqual((run.returncode, run.stdout, run.stderr),
                         (2, "", "Invalid or unreadable after input.\n"))


if __name__ == "__main__":
    unittest.main()

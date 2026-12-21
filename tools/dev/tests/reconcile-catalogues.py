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

    def invoke(self, *, declared=None, env=None):
        command = [sys.executable, "-IB", str(SCRIPT), "--before", str(self.before),
                   "--after", str(self.after)]
        if declared is not None:
            self.withdrawals.write_bytes(encode(declared))
            command.extend(("--withdrawals", str(self.withdrawals)))
        return subprocess.run(command, capture_output=True, text=True, check=False, env=env)

    def result(self, status, *, declared=None):
        run = self.invoke(declared=declared)
        self.assertEqual(run.returncode, status, run.stderr)
        self.assertEqual(run.stderr, "")
        for value in (FIRST, SECOND, THIRD, "first.json", "second.json", str(self.root),
                      "PRIVATE", "source-1", "source-2", "p. 1", "example.test"):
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
            dict(fact(value, "unknown" if value is None else "documented"),
                 id=f"sample-{index}", label=f"Sample {index}")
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
                         ["missing_file", "missing_relation_target", "missing_relation_target",
                          "historical_readability_loss"])
        self.assertEqual([row["current"] for row in issues[1:3]], [False, True])
        self.assertEqual(issues[-1]["losses"], dict(en=["relations"], fr=["relations"]))
        result = self.result(1, declared=[SECOND])
        self.assertEqual(result["withdrawn"], 1)
        self.assertEqual([row["code"] for row in result["issues"]],
                         ["relation_to_withdrawal", "relation_to_withdrawal", "historical_readability_loss"])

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
                         ["relation_to_withdrawal", "historical_readability_loss"])

    def test_filename_address_change_and_slug_collision(self):
        new = self.correct(self.first)
        new["article"]["slug"] = self.second["article"]["slug"]
        self.install(self.after, {"renamed.json": new, "second.json": self.second})
        self.assertEqual([row["code"] for row in self.result(1)["issues"]],
                         ["file_renamed", "address_review", "slug_collision", "historical_readability_loss"])

    def test_retained_revision_loses_citation_continuity(self):
        source = self.first["article"]["sources"][0]
        source["policy"] = dict(source["policy"], quote=True)
        self.install(self.before, self.base)
        changes = (
            {"locator": "PRIVATE locator"},
            {"edition": "PRIVATE edition"},
            {"url": "https://example.test/other"},
            {"title": "PRIVATE offline title"},
            {"id": "source-2"},
            {"policy": dict(source["policy"], quote=False)},
            {"policy": dict(source["policy"], reference=False)},
        )
        for change in changes:
            with self.subTest(change=change):
                new = self.correct(self.first)
                new["article"]["sources"][0].update(change)
                if "id" in change:
                    new["article"]["leadRefs"] = ["source-2"]
                    new["article"]["sections"][0]["refs"] = ["source-2"]
                self.assertEqual(encode(new["versions"][0]), encode(self.first["article"]))
                self.install(self.after, {**self.base, "first.json": new})
                self.assertEqual(self.result(1)["issues"], [
                    dict(code="historical_readability_loss", before_line=1, after_line=1,
                         revision=1, losses=dict(en=["revision"], fr=["revision"])),
                ])

    def test_online_title_change_and_already_hidden_revision(self):
        self.first["article"]["sources"][0]["locator"] = "https://example.test/ref — p. 1"
        self.install(self.before, self.base)
        new = self.correct(self.first)
        new["article"]["sources"][0]["title"] = "PRIVATE new title"
        self.install(self.after, {**self.base, "first.json": new})
        self.assertEqual(self.result(0)["issues"], [])

        hidden = self.correct(new)
        hidden["article"]["sources"][0]["locator"] = "https://example.test/ref — p. 2"
        bundle = {**self.base, "first.json": hidden}
        self.install(self.before, {**self.base, "first.json": new})
        self.install(self.after, bundle)
        self.assertEqual([row["revision"] for row in self.result(1)["issues"]], [1, 2])
        self.install(self.before, bundle)
        self.assertEqual(self.result(0)["issues"], [])
        self.install(self.after, {**self.base, "first.json": self.correct(hidden)})
        self.assertEqual(self.result(0)["issues"], [])

    def test_partial_citation_withdrawal(self):
        article = self.first["article"]
        article["sources"].append(dict(article["sources"][0], id="source-2", locator="p. 2"))
        article["sections"].append(dict(heading="Other", text="Other text.", refs=["source-2"]))
        article["facts"] = [fact(1)]
        self.link(self.first)
        self.install(self.before, self.base)
        new = self.correct(self.first)
        head = new["article"]
        head["sources"].pop(0)
        head["sections"].pop(0)
        head["leadRefs"] = ["source-2"]
        head["facts"][0]["refs"] = ["source-2"]
        head["relations"][0]["refs"] = ["source-2"]
        self.install(self.after, {**self.base, "first.json": new})
        losses = ["sources", "sections", "facts", "relations", "lead"]
        self.assertEqual(self.result(1)["issues"], [
            dict(code="historical_readability_loss", before_line=1, after_line=1,
                 revision=1, losses=dict(en=losses, fr=losses)),
        ])

    def test_unavailable_php_stops_history_comparison(self):
        self.install(self.after, {**self.base, "first.json": self.correct(self.first)})
        run = self.invoke(env={"PATH": str(self.root)})
        self.assertEqual((run.returncode, run.stdout, run.stderr),
                         (2, "", "Could not evaluate catalogue history with the local PHP reader.\n"))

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

"""Offline repository delivery tests with synthetic public projections."""

from copy import deepcopy
import json
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile


SCRIPT = Path(__file__).resolve().parents[1] / "catalogue-delivery.py"
DELIVERY = runpy.run_path(str(SCRIPT))
encode = DELIVERY["encode"]
inventory = DELIVERY["inventory"]
sha = DELIVERY["sha"]
Conflict = DELIVERY["Conflict"]
FIRST = "article-" + "a" * 24
SECOND = "article-" + "b" * 24
THIRD = "article-" + "c" * 24
AT = "2026-01-01T00:00:00+00:00"


def entry(identity, revision=1):
    policy = dict(read=True, reference=True, quote=False, export=False,
                  attribution="Synthetic source", revoked=False)
    article = dict(id=identity, revision=revision, slug="example", title="Example",
                   lang="en", lead="An example.", kind="subject", type="Article",
                   published=True, allowed=True, policy=policy,
                   sections=[dict(heading="Scope", text="Synthetic text.", refs=["source-1"])],
                   facts=[], relations=[], leadRefs=["source-1"],
                   sources=[dict(id="source-1", title="Synthetic source", url="",
                                 locator="p. 1", edition="Test", policy=policy)])
    return dict(article=article, versions=[],
                history=[dict(id=identity, revision=revision, at=AT, op="correct")])


def snapshot(*entries, hidden=()):
    catalog = {row["article"]["id"]: row["article"] for row in entries}
    versions = {row["article"]["id"]: row["versions"] for row in entries}
    return dict(catalog=catalog, catalogVersions=versions, history=[
        event for row in entries for event in row["history"]],
        localArticleIds=[*catalog, *hidden], legacyOverlays={}, reservedPaths={})


def fact(value, status="documented"):
    return dict(id="sample", label="Sample", value=value, status=status,
                reason="Unknown in this edition." if status == "unknown" else "",
                refs=["source-1"])


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.root = self.work / "catalogue"
        self.directory = self.root / "knowledges"
        self.directory.mkdir(parents=True)
        self.output = self.work / "candidate.zip"
        self.old = entry(FIRST)
        self.other = entry(SECOND)
        self.files = {"old-name.json": encode(self.old), "other.json": encode(self.other)}
        self.install(self.files)

    def install(self, files):
        for path in self.directory.iterdir():
            path.unlink()
        for name, data in files.items():
            (self.directory / name).write_bytes(data)
        (self.root / "knowledges.sha256").write_bytes(inventory(files))

    def invoke(self, public, allowed, *, output=False):
        source_file = self.work / "v1_public.snapshot"
        allowed_file = self.work / "allow.json"
        # Feed malformed input (including NaN and infinity) to the reader independently of the strict writer.
        source_file.write_text(json.dumps(public, allow_nan=True), encoding="utf-8")
        allowed_file.write_bytes(encode(allowed))
        command = [sys.executable, "-IB", str(SCRIPT), "--snapshot", str(source_file),
                   "--allow", str(allowed_file), "--catalogue", str(self.root)]
        if output:
            command.extend(("--output", str(self.output)))
        return subprocess.run(command, capture_output=True, text=True, check=False)

    def success(self, public, allowed, operation, *, output=False):
        result = self.invoke(public, allowed, output=output)
        self.assertEqual(result.returncode, 0, result.stderr)
        receipt = json.loads(result.stdout)
        self.assertEqual(receipt["changes"][0]["operation"], operation)
        self.assertEqual(receipt["mode"], "candidate" if output else "preview")
        return receipt

    def conflict(self, public, allowed, message):
        result = self.invoke(public, allowed, output=True)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn(message, result.stderr)
        self.assertEqual(result.stdout, "")

    def unpack(self):
        with ZipFile(self.output) as archive:
            data = {name.removeprefix("knowledges/"): archive.read(name) for name in archive.namelist()}
        manifest = data.pop("knowledges.sha256")
        self.assertEqual(manifest, inventory(data))
        return data

    def test_preview_scoped_add_and_retry(self):
        public = snapshot(entry(THIRD))
        public["reservedPaths"]["private-marker"] = "excluded"
        public["legacyOverlays"][SECOND] = {"private-marker": "excluded"}
        scope = {THIRD: dict(action="upsert", expected=None)}
        self.success(public, scope, "add")
        self.assertFalse(self.output.exists())
        self.success(public, scope, "add", output=True)
        before = self.output.stat()
        delivered = self.unpack()
        self.assertEqual(delivered, {**self.files, f"{THIRD}.json": encode(entry(THIRD))})
        self.success(public, scope, "add", output=True)
        self.assertEqual(before.st_ino, self.output.stat().st_ino)
        self.assertEqual(DELIVERY["load_inventory"](self.root)[1], self.files)
        self.install(delivered)
        self.success(public, scope, "unchanged", output=True)

    def test_identical_archive_across_clock_changes(self):
        def write(path, now):
            with patch("time.time", return_value=now):
                DELIVERY["write_candidate"](path, self.root, inventory(self.files), self.files)

        write(self.output, 1700000000)
        first = self.output.stat()
        other = self.work / "later.zip"
        write(other, 1800000000)
        self.assertEqual(self.output.read_bytes(), other.read_bytes())
        write(self.output, 1900000000)
        self.assertEqual(first.st_ino, self.output.stat().st_ino)
        with ZipFile(self.output) as candidate:
            self.assertEqual({row.date_time for row in candidate.infolist()}, {(1980, 1, 1, 0, 0, 0)})

    def test_revision_and_history(self):
        new = entry(FIRST, 2)
        new["versions"] = [self.old["article"]]
        new["history"] = self.old["history"] + new["history"]
        scope = {FIRST: dict(action="upsert", expected=sha(self.files["old-name.json"]))}
        self.success(snapshot(new), scope, "revise", output=True)
        files = self.unpack()
        self.assertEqual(json.loads(files["old-name.json"]), new)
        self.assertEqual(files["other.json"], self.files["other.json"])
        self.install(files)
        self.success(snapshot(new), scope, "unchanged", output=True)
        self.conflict(snapshot(self.old), scope, "Stale or divergent revision")

    def test_typed_facts_survive_candidate_and_replay(self):
        new = entry(THIRD, 2)
        previous = entry(THIRD)
        previous["article"]["facts"] = [fact(None, "unknown")]
        new["versions"] = [previous["article"]]
        new["history"] = previous["history"] + new["history"]
        values = ["1.25", 0, 1.25, False, True]
        new["article"]["facts"] = [dict(fact(value), id=f"sample-{index}")
                                   for index, value in enumerate(values)]
        scope = {THIRD: dict(action="upsert", expected=None)}
        self.success(snapshot(new), scope, "add", output=True)
        files = self.unpack()
        delivered = json.loads(files[f"{THIRD}.json"])
        self.assertEqual(delivered, new)
        actual = [row["value"] for row in delivered["article"]["facts"]]
        self.assertEqual(list(map(type, actual)), list(map(type, values)))
        self.install(files)
        self.success(snapshot(new), scope, "unchanged", output=True)

    def test_fact_values_fail_closed(self):
        scope = {THIRD: dict(action="upsert", expected=None)}
        for item, message in (
            (fact(None), "Invalid public fact value"),
            (fact(False, "unknown"), "Invalid public fact value"),
            (fact({"private": "marker"}), "Invalid public fact value"),
            (fact(["private-marker"]), "Invalid public fact value"),
            (fact(float("nan")), "Invalid public fact value"),
            (fact(float("inf")), "Invalid public fact value"),
            (fact(float("-inf")), "Invalid public fact value"),
            (dict(fact(False), evidence=["private-marker"]), "Unsupported public article item"),
            (dict(fact(False), reason={"private": "marker"}), "Unsupported public article item"),
        ):
            with self.subTest(item=item):
                new = entry(THIRD)
                new["article"]["facts"] = [item]
                self.conflict(snapshot(new), scope, message)
                self.assertFalse(self.output.exists())

    def test_boolean_and_number_are_different_revision_values(self):
        self.old["article"]["facts"] = [fact(False)]
        self.files["old-name.json"] = encode(self.old)
        self.install(self.files)
        scope = {FIRST: dict(action="upsert", expected=sha(self.files["old-name.json"]))}
        changed = deepcopy(self.old)
        changed["article"]["facts"][0]["value"] = 0
        self.conflict(snapshot(changed), scope, "Stale or divergent revision")
        new = entry(FIRST, 2)
        new["versions"] = [changed["article"]]
        new["history"] = self.old["history"] + new["history"]
        self.conflict(snapshot(new), scope, "Divergent historical revision")
        self.assertFalse(self.output.exists())

    def test_overlapping_history_events_are_immutable(self):
        head = entry(FIRST, 2)
        head["versions"] = [self.old["article"]]
        head["history"] = self.old["history"] + head["history"]
        self.files["old-name.json"] = encode(head)
        self.install(self.files)
        scope = {FIRST: dict(action="upsert", expected=sha(self.files["old-name.json"]))}
        new = entry(FIRST, 3)
        new["versions"] = [*head["versions"], head["article"]]
        new["history"] = head["history"] + new["history"]
        for index in (0, 1):
            for field, value in (("at", "2026-01-02T00:00:00+00:00"), ("op", "publish")):
                with self.subTest(revision=index + 1, field=field):
                    changed = deepcopy(new)
                    changed["history"][index][field] = value
                    self.conflict(snapshot(changed), scope, "Divergent historical event")
                    self.assertFalse(self.output.exists())
        new["versions"].pop(0)
        new["history"].pop(0)
        receipt = self.success(snapshot(new), scope, "revise", output=True)
        self.assertEqual(receipt["changes"][0]["omittedRevisions"], [1])
        self.assertEqual(json.loads(self.unpack()["old-name.json"]), new)

    def test_withdrawal_requires_reviewed_incoming_links(self):
        self.other["article"]["relations"].append(
            dict(kind="related", target=FIRST, label="Example", refs=["source-1"]))
        self.files["other.json"] = encode(self.other)
        self.install(self.files)
        scope = {FIRST: dict(action="withdraw", expected=sha(self.files["old-name.json"]))}
        self.conflict(snapshot(hidden=[FIRST]), scope, "Missing current relation")
        self.assertFalse(self.output.exists())
        revised = entry(SECOND, 2)
        revised["versions"] = [self.other["article"]]
        revised["history"] = self.other["history"] + revised["history"]
        scope[SECOND] = dict(action="upsert", expected=sha(self.files["other.json"]))
        self.success(snapshot(revised, hidden=[FIRST]), scope, "withdraw", output=True)
        self.assertEqual(json.loads(self.unpack()["other.json"]), revised)

    def test_withdrawal_and_restoration(self):
        scope = {FIRST: dict(action="withdraw", expected=sha(self.files["old-name.json"]))}
        self.conflict(snapshot(self.old), scope, "still public")
        self.conflict(snapshot(), scope, "absent from the source")
        self.success(snapshot(hidden=[FIRST]), scope, "withdraw", output=True)
        files = self.unpack()
        self.assertEqual(files, {"other.json": self.files["other.json"]})
        self.install(files)
        self.success(snapshot(hidden=[FIRST]), scope, "unchanged", output=True)
        self.output.unlink()
        scope = {FIRST: dict(action="restore", expected=None)}
        self.success(snapshot(self.old), scope, "restore", output=True)
        self.assertEqual(json.loads(self.unpack()[f"{FIRST}.json"]), self.old)
        self.install(self.unpack())
        self.success(snapshot(self.old), scope, "unchanged", output=True)

    def test_stale_baseline_and_same_revision_conflict(self):
        new = entry(FIRST, 2)
        scope = {FIRST: dict(action="upsert", expected="0" * 64)}
        self.conflict(snapshot(new), scope, "Baseline file hash differs")
        scope[FIRST]["expected"] = sha(self.files["old-name.json"])
        new["versions"] = [dict(self.old["article"], title="Divergent historical text")]
        new["history"] = self.old["history"] + new["history"]
        self.conflict(snapshot(new), scope, "Divergent historical revision")
        changed = deepcopy(self.old)
        changed["article"]["title"] = "Divergent"
        self.conflict(snapshot(changed), scope, "Stale or divergent revision")
        self.assertFalse(self.output.exists())

    def test_private_and_malformed_payloads_fail_closed(self):
        candidate = entry(THIRD)
        scope = {THIRD: dict(action="upsert", expected=None)}
        for problem, value, message in (
            ("allowed", False, "withheld"),
            ("_composition", {}, "Unsupported public article fields"),
            ("sections", [dict(heading="A", text="B", refs=["source-1"], private="secret")],
             "Unsupported public article item"),
            ("leadRefs", ["unresolved"], "Unresolved public citation"),
        ):
            with self.subTest(problem=problem):
                modified = deepcopy(candidate)
                modified["article"][problem] = value
                self.conflict(snapshot(modified), scope, message)
        public = snapshot(candidate)
        public["legacyOverlays"][THIRD] = {}
        self.conflict(public, scope, "Legacy overlay")
        self.conflict(snapshot(candidate), {}, "explicit identity list")
        self.conflict(snapshot(candidate), {"../outside": scope[THIRD]}, "Invalid identity authorization")
        self.assertFalse(self.output.exists())

    def test_inventory_mismatch_and_competing_output(self):
        public = snapshot(entry(THIRD))
        scope = {THIRD: dict(action="upsert", expected=None)}
        path = self.directory / "old-name.json"
        path.write_bytes(path.read_bytes() + b"\n")
        self.conflict(public, scope, "inventory mismatch")
        self.install(self.files)
        self.output.write_bytes(b"concurrent output")
        self.conflict(public, scope, "already has different contents")
        self.assertEqual(self.output.read_bytes(), b"concurrent output")

    def test_recheck_and_retry_after_failed_link(self):
        baseline = inventory(self.files)
        new_files = {**self.files, f"{THIRD}.json": encode(entry(THIRD))}
        self.install({**self.files, "other.json": encode(entry(SECOND, 2))})
        with self.assertRaisesRegex(Conflict, "changed during delivery"):
            DELIVERY["write_candidate"](self.output, self.root, baseline, new_files)
        self.assertFalse(self.output.exists())
        self.install(self.files)
        with patch("os.link", side_effect=OSError("interrupted")), self.assertRaises(OSError):
            DELIVERY["write_candidate"](self.output, self.root, baseline, new_files)
        self.assertFalse(self.output.exists())
        self.assertEqual(list(self.work.glob(".catalogue-*")), [])
        DELIVERY["write_candidate"](self.output, self.root, baseline, new_files)
        self.assertEqual(self.unpack(), new_files)

    def test_inventory_symlink_and_filename_collision(self):
        public = snapshot(entry(THIRD))
        scope = {THIRD: dict(action="upsert", expected=None)}
        self.install({**self.files, f"{THIRD}.json": encode(entry("article-" + "d" * 24))})
        self.conflict(public, scope, "filename collision")
        path = self.directory / "old-name.json"
        copy = self.work / "external.json"
        copy.write_bytes(path.read_bytes())
        path.unlink()
        path.symlink_to(copy)
        self.conflict(public, scope, "failed while reading")
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()

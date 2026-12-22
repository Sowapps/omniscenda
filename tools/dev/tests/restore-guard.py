"""Exercise restoration checks against disposable local Git histories."""

from copy import deepcopy
import os
from pathlib import Path
import runpy
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest


DEV = Path(__file__).resolve().parents[1]
GUARD = runpy.run_path(str(DEV / "restore-guard.py"))
KNOWLEDGE = GUARD["KNOWLEDGE"]
DELIVERY = KNOWLEDGE["DELIVERY"]
FIXTURES = runpy.run_path(str(Path(__file__).with_name("catalogue-delivery.py")))
entry, snapshot = FIXTURES["entry"], FIXTURES["snapshot"]
SUBJECT, OTHER = FIXTURES["FIRST"], FIXTURES["SECOND"]
DEPTH = KNOWLEDGE["DEFAULT_DEPTH"]
GROUP = "philosophy/epistemology"


def revisions(*rows):
    return {"article": rows[-1]["article"], "versions": [row["article"] for row in rows[:-1]],
            "history": [row["history"][-1] for row in rows]}


class RestoreGuardTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                        GIT_ALLOW_PROTOCOL="", GIT_AUTHOR_NAME="Fixture", GIT_COMMITTER_NAME="Fixture",
                        GIT_AUTHOR_EMAIL="fixture@example.invalid", GIT_COMMITTER_EMAIL="fixture@example.invalid")
        self.git("init", "--quiet", "--template=", "--initial-branch=main")
        self.reference = self.root / "knowledges"
        self.reference.mkdir()
        self.subject = self.directory(SUBJECT)
        self.index(None)
        self.commit("Empty reference")
        self.first, self.second, self.third = (entry(SUBJECT, i) for i in range(1, 4))

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, env=self.env).decode().strip()

    def commit(self, message):
        self.git("add", "--all")
        self.git("commit", "--quiet", "-m", message)
        return self.git("rev-parse", "HEAD")

    def directory(self, identity):
        return self.reference / KNOWLEDGE["dossier"](identity, DEPTH)

    def index(self, identity, *, alias="first-alias", filename="original.json", group=GROUP):
        order = ["article", "versions", "history"]
        entries = [[alias, identity, filename, order]] if identity else []
        groups = {identity: group} if identity else {}
        (self.reference / "index.json").write_bytes(KNOWLEDGE["reference_index"](entries, DEPTH, groups))

    def write(self, row, **metadata):
        identity = row["article"]["id"]
        directory = self.directory(identity)
        if directory.exists():
            shutil.rmtree(directory)
        for name, raw in KNOWLEDGE["subject_files"]("", row, False).items():
            path = directory / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        self.index(identity, **metadata)
        return self.commit("Write public subject")

    def withdraw(self):
        shutil.rmtree(self.subject)
        self.index(None)
        return self.commit("Withdraw subject")

    def validate(self, parent, *rows):
        return GUARD["validate"](self.root, parent, SUBJECT, snapshot(*rows), DELIVERY)

    def test_new_subject_uses_pinned_ancestry_and_ignores_other_subjects(self):
        before = self.write(entry(OTHER))
        self.write(self.first)
        self.assertIsNone(self.validate(before, self.first))

    def test_latest_index_only_metadata_and_read_only_restore(self):
        self.write(revisions(self.first, self.second))
        self.index(SUBJECT, alias="latest-alias", filename="latest.json", group="science/history")
        self.commit("Change index metadata only")
        parent = self.withdraw()
        self.index(SUBJECT, alias="dirty-alias")
        index = self.reference / "index.json"
        dirty = index.read_bytes()
        status = self.git("status", "--porcelain")
        public = snapshot(revisions(self.first, self.second, self.third))
        original = deepcopy(public)
        self.assertEqual(GUARD["validate"](self.root, parent, SUBJECT, public, DELIVERY),
                         {"filename": "latest.json", "alias": "latest-alias", "group": "science/history"})
        self.assertEqual(public, original)
        self.assertEqual(index.read_bytes(), dirty)
        self.assertEqual(self.git("status", "--porcelain"), status)
        self.assertEqual(self.git("rev-parse", "HEAD"), parent)

    def test_omission_in_an_earlier_git_edition_is_refused(self):
        self.write(self.first)
        self.write(self.second)
        parent = self.withdraw()
        with self.assertRaisesRegex(ValueError, r"omits historical revisions \[1\]"):
            self.validate(parent, revisions(self.second, self.third))
        self.assertEqual(self.validate(parent, revisions(self.first, self.second, self.third))["group"], GROUP)

    def test_rewritten_content_and_events_are_refused(self):
        self.write(revisions(self.first, self.second))
        parent = self.withdraw()
        for key, field, altered, error in (
            ("article", "lead", "Different historical content.", "historical revision"),
            ("history", "at", "2026-02-01T00:00:00+00:00", "historical event"),
        ):
            with self.subTest(field=field):
                changed = deepcopy(self.first)
                target = changed[key] if key == "article" else changed[key][0]
                target[field] = altered
                with self.assertRaisesRegex(ValueError, error):
                    self.validate(parent, revisions(changed, self.second, self.third))

    def test_stale_restore_and_missing_projection_are_refused(self):
        self.write(self.first)
        parent = self.withdraw()
        with self.assertRaisesRegex(ValueError, "Stale or divergent revision"):
            self.validate(parent, self.first)
        with self.assertRaisesRegex(ValueError, "no public projection"):
            self.validate(parent, entry(OTHER))

    def test_merged_branch_history_is_required(self):
        self.write(self.first)
        self.git("branch", "side")
        self.withdraw()
        self.git("checkout", "--quiet", "side")
        self.write(revisions(self.first, self.second), alias="side-alias")
        self.withdraw()
        self.git("checkout", "--quiet", "main")
        self.git("merge", "--quiet", "--no-ff", "-m", "Merge side history", "side")
        parent = self.git("rev-parse", "HEAD")
        with self.assertRaisesRegex(ValueError, r"omits historical revisions \[2\]"):
            self.validate(parent, revisions(self.first, self.third))
        self.assertEqual(self.validate(parent, revisions(self.first, self.second, self.third))["alias"],
                         "first-alias")

    def test_metadata_from_a_subject_only_on_a_merged_branch(self):
        self.git("checkout", "--quiet", "-b", "side")
        self.write(self.first)
        self.index(SUBJECT, alias="last-side-alias")
        self.commit("Change side index metadata only")
        self.git("checkout", "--quiet", "main")
        self.git("merge", "--quiet", "--no-ff", "-s", "ours", "-m", "Merge side history", "side")
        parent = self.git("rev-parse", "HEAD")
        self.assertEqual(self.validate(parent, revisions(self.first, self.second))["alias"],
                         "last-side-alias")

    def test_malformed_historical_index_is_refused(self):
        self.write(self.first)
        self.index(OTHER)
        self.commit("Lose the subject index entry")
        parent = self.withdraw()
        with self.assertRaisesRegex(ValueError, "identify the subject exactly once"):
            self.validate(parent, revisions(self.first, self.second))

    def test_incomplete_git_history_is_refused(self):
        self.write(revisions(self.first, self.second))
        (self.subject / "revisions/1/record.json").unlink()
        self.commit("Lose an archived record")
        parent = self.withdraw()
        with self.assertRaisesRegex(ValueError, "Cannot read Git restoration history with cat-file"):
            self.validate(parent, revisions(self.first, self.second, self.third))
        (self.root / ".git/shallow").write_text(parent + "\n", encoding="ascii")
        with self.assertRaisesRegex(ValueError, "complete Git history"):
            self.validate(parent, self.third)


if __name__ == "__main__":
    unittest.main()

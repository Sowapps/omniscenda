"""One-shot delivery using synthetic D09 responses and an isolated repository."""
import os
from pathlib import Path
import runpy
import subprocess
import unittest
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
C = runpy.run_path(str(HERE.parent / "campaign.py"))
F = runpy.run_path(str(HERE / "campaign-projection.py"))
KEY = F["THIRD"]


class Campaign(unittest.TestCase):
    def setUp(self):
        fixture = F["CampaignProjection"]()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.root = fixture.root
        environment = patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                                              "PATH": os.environ["PATH"]}, clear=True)
        environment.start()
        self.addCleanup(environment.stop)
        fixture.apply({"tools/dev/git/git-check.py": b"import sys\nassert sys.argv[1:] == ['staged']\n",
                       ".gitignore": b"local/\n"})
        self.git("init", "--initial-branch=feat/delivery")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")
        self.git("add", ".")
        self.git("commit", "-m", "Base")
        self.base = self.git("rev-parse", "HEAD")
        self.snapshot = F["snapshot"](F["entry"](KEY))
        self.permit = dict(action="upsert", expected=None, decision="decision", revision=1,
                           digest=C["revision_digest"](self.snapshot, KEY), group=F["GROUP"], omittedRevisions=[])
        self.current = dict(
            article=dict(id=KEY, revision=1), producedCurrentArticle=True, currentSubjectRevision=4, appliedRevision=4,
            controllingDecisionId="decision", effectiveDecisionId="decision",
            decision=dict(id="decision", kind="proposal", status="applied", outcome="approve", appliedRevision=4),
            effects=[dict(target=t, status="completed") for t in ("subject", "wiki")])

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, text=True).strip()

    def deliver(self, read=None):
        docs = {f"docs/specifications/{area}/acquisition.md": b"Test release\n" for area in ("current", "target")}
        return C["deliver"](self.root, self.root / "local/delivery", "feat/delivery", self.base,
                            {KEY: self.permit}, docs, "Publish reviewed subject",
                            lambda: self.snapshot, read or (lambda key: self.current))

    def test_scoped_delivery_without_export(self):
        self.assertFalse(self.snapshot["catalog"][KEY]["policy"]["export"])
        result = self.deliver()
        self.assertNotEqual(result, self.base)
        self.assertEqual(self.deliver(), result)
        self.assertEqual(self.git("rev-list", "--count", "HEAD"), "2")
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_recover_after_supersession(self):
        publish = C["publish"]

        def interrupted(*args, **kwargs):
            verify = kwargs["checkpoint"]

            def stop(phase):
                verify(phase)
                if phase == "after_commit":
                    raise InterruptedError

            return publish(*args, checkpoint=stop)

        with patch.dict(C["deliver"].__globals__, publish=interrupted):
            with self.assertRaises(InterruptedError):
                self.deliver()
        commit = self.git("rev-parse", "HEAD")
        self.assertNotEqual(commit, self.base)
        self.snapshot.clear()
        self.assertEqual(self.deliver(lambda key: self.fail("Unexpected D09")), commit)
        self.permit["decision"] = "different"
        with self.assertRaises((ValueError, RuntimeError)):
            self.deliver()
        self.assertEqual(self.git("rev-parse", "HEAD"), commit)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_changed_authority_before_commit(self):
        calls = iter([self.current, dict(self.current, effectiveDecisionId="other")])
        with self.assertRaises(ValueError):
            self.deliver(lambda key: next(calls))
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)
        self.assertNotEqual(self.deliver(), self.base)

    def test_interrupted_preparation_then_supersession(self):
        publish = C["publish"]

        def interrupted(*args, **kwargs):
            def stop(phase):
                if phase == "before_commit":
                    raise InterruptedError

            return publish(*args, checkpoint=stop)

        with patch.dict(C["deliver"].__globals__, publish=interrupted):
            with self.assertRaises(InterruptedError):
                self.deliver()
        self.assertTrue(self.git("status", "--porcelain"))
        with self.assertRaises(ValueError):
            self.deliver(lambda key: dict(self.current, effectiveDecisionId="other"))
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)
        self.assertNotEqual(self.deliver(), self.base)

    def test_old_proposal_still_bound_to_current_article(self):
        for value in (False, None):
            with self.assertRaisesRegex(ValueError, "did not produce"):
                self.deliver(lambda key: dict(self.current, producedCurrentArticle=value))
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)

    def test_supersession_inside_commit_hook(self):
        marker = self.root / ".git/replaced"
        hook = self.root / ".git/hooks/pre-commit"
        hook.write_text("#!/bin/sh\ntouch .git/replaced\n")
        hook.chmod(0o755)

        def live(key):
            return dict(self.current, producedCurrentArticle=not marker.exists())

        with self.assertRaisesRegex(ValueError, "did not produce"):
            self.deliver(live)
        self.assertTrue(marker.exists())
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_refused_changes(self):
        for changed in [dict(self.current, currentSubjectRevision=5),
                        dict(self.current, article=dict(id=KEY, revision=2)),
                        dict(self.current, effects=[]), dict(self.current, controllingDecisionId="new")]:
            with self.assertRaises(ValueError):
                self.deliver(lambda key: changed)
        self.snapshot["catalog"][KEY]["lead"] = "Unreviewed text"
        with self.assertRaises(ValueError):
            self.deliver()
        self.assertEqual(self.git("status", "--porcelain"), "")


if __name__ == "__main__":
    unittest.main()

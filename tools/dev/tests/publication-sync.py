"""Use normal OS editorial effects and a disposable Git branch for delivery."""
from contextlib import contextmanager
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
S = runpy.run_path(str(HERE.parent / "publication-sync.py"))
G = runpy.run_path(str(HERE / "campaign.py"))
O = runpy.run_path(str(HERE.parents[2] / "app/tests/v1-origins.py"))


class PublicationSync(unittest.TestCase):
    def setUp(self):
        self.repo = G["Campaign"]()
        self.repo.setUp()
        self.addCleanup(self.repo.doCleanups)
        self.root, self.git = self.repo.root, self.repo.git
        for area, label in (("current", "Last synchronized change"), ("target", "Regression baseline")):
            path = self.root / f"docs/specifications/{area}/acquisition.md"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(label + " · initial.\n")
        self.git("add", "docs")
        self.git("commit", "-m", "Initialize contracts")
        self.base = self.git("rev-parse", "HEAD")
        self.os = O["OriginsTests"]()
        self.os.setUp()
        self.addCleanup(self.os.doCleanups)
        self.instance = S["Instance"](self.os.home)

    def sync(self):
        return S["step"](self.root, self.instance, "feat/delivery", self.base, [], G["F"]["GROUP"])

    def journey(self, test, expected):
        signals = self.os.signals
        commits = []

        def observe():
            events = signals()
            while commit := self.sync():
                self.assertEqual(self.git("rev-parse", "HEAD"), commit)
                commits.append(commit)
                self.assertEqual(self.git("status", "--porcelain"), "")
                knowledge = S["K"]
                reference = knowledge["scan"](self.root / "knowledges")
                knowledge["compare"](knowledge["application_files"](reference),
                                     knowledge["installed_files"](self.root / "app/catalogue"))
            self.assertIsNone(self.sync())
            return events

        with patch.object(self.os, "signals", observe):
            test()
        self.assertEqual(len(commits), expected)
        self.assertEqual(len(set(commits)), expected)

    def test_programme_import_request_discovery_contribution(self):
        self.journey(self.os.test_five_channels_application_and_recovery, 2)

    def test_incidental_and_distinct_producers(self):
        actor = self.os
        claims = [dict(id="lamp", text="The lantern was returned to the register.", evidence=[actor.evidence])]
        found = actor.call(actor.curator, "A10", origin="incidental", edition="Synthetic edition 1",
                           accessBasis=actor.evidence, claims=claims, gaps=[])
        result = actor.approve(found["review"], found["result"]["claims"])
        draft = actor.call(actor.curator, "P03", title="Fictional Lantern", statement="A lamp.",
                           claims=result["claims"], locale="en")
        actor.call(actor.curator, "A31", id=draft["id"], revision=draft["revision"],
                   resultId=result["id"], resultRevision=result["revision"], claimId=claims[0]["id"])
        approved = actor.publish(draft)
        self.assertIn("incidental-result", [item["channel"] for item in actor.trace(approved)["origins"]])
        self.assertIsNotNone(self.sync())
        self.assertIsNone(self.sync())

    def test_withdraw_restore(self):
        first = self.publish()
        self.assertIsNotNone(self.sync())
        for kind, field in (("withdrawal", "target"), ("correction", "base")):
            first = self.publish(type=kind, **{field: first["article"]})
            self.assertIsNotNone(self.sync())
            self.assertIsNone(self.sync())
        key = first["article"]["id"]
        _, _, entries = S["D"]["load_inventory"](self.root / "app/catalogue")
        self.assertEqual([e["revision"] for e in entries[key][1]["history"]], [1, 3])

    def publish(self, **params):
        draft = self.os.call(self.os.curator, "P03", title="Fictional Lantern", statement="Recorded.",
                             locale="en", claims=[dict(id="lamp", text="First entry.", evidence=[self.os.evidence])],
                             **params)
        return self.os.signal_of(self.os.publish(draft))

    def test_incomplete_predecessor_does_not_block_independent_article(self):
        draft = self.os.call(self.os.curator, "P03", title="Lead only", statement="Intro.",
                             locale="en", sources=[self.os.evidence])
        self.os.publish(draft)
        self.assertIsNone(self.sync())
        complete = self.publish()
        self.assertIsNotNone(self.sync())
        _, _, entries = S["D"]["load_inventory"](self.root / "app/catalogue")
        self.assertIn(complete["article"]["id"], entries)
        self.assertEqual(len(entries), 3)
        self.assertIsNone(self.sync())

    def test_concurrent_supervisor(self):
        reserve = self.instance.reserve

        @contextmanager
        def interleave():
            with reserve():
                with self.assertRaises(BlockingIOError):
                    self.sync()
                yield

        self.publish()
        with patch.object(self.instance, "reserve", interleave):
            self.assertIsNotNone(self.sync())
        self.assertIsNone(self.sync())

    def test_crash_after_ref_update(self):
        self.publish()
        write = S["write_state"]

        def crash(path, state):
            if not state["pending"]:
                raise InterruptedError
            write(path, state)

        with patch.dict(S["step"].__globals__, write_state=crash):
            with self.assertRaises(InterruptedError):
                self.sync()
        commit = self.git("rev-parse", "HEAD")
        self.assertNotEqual(commit, self.base)
        self.assertEqual(self.sync(), commit)
        self.assertIsNone(self.sync())


if __name__ == "__main__":
    unittest.main()

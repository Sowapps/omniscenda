"""Exercise intake through real private instances and a synthetic route."""
from contextlib import redirect_stdout
from io import StringIO
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import investigate_batch as batch
from v1_core import Problem
from v1_investigation import Investigation


class Intake(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.umask, os.umask(0o077))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())) / "batch"
        self.request = "Trois sujets"
        self.parent = batch.commission(self.request, 30, 20)
        batch.investigate.prepare(self.home, self.parent)
        self.items = [dict(title=name, english=name, scope="Expliquer", domain="general",
                           facets=["Définition"]) for name in ("Test Alpha", "Test Beta", "Test Gamma")]

    def test_scoped_pilots(self):
        def answer(*args, usage, **kw):
            usage.update(requests=1)
            return dict(subjects=self.items, signal="none")
        with Investigation(self.home, **self.parent) as study, patch("model_adapter.invoke", side_effect=answer) as fake:
            for _ in range(2):
                self.assertEqual(batch.route(study, self.request, 20), self.items)
            fake.assert_called_once()
            batch.reserve(study, 1, 10)
            batch.reserve(study, 1, 10)
            with self.assertRaises(Problem):
                batch.reserve(study, 2, 10)
            with self.assertRaises(Problem):
                batch.reserve(study, 1, 8)
            batch.reserve(study, 2, 9)
            with self.assertRaises(Problem):
                batch.reserve(study, 3, 11)
            batch.reserve(study, 3, 10)
        with redirect_stdout(StringIO()) as out:
            for _ in range(2):
                batch.execute(self.home, self.parent, 1, 10, "prepare", {})
        self.assertIn('"calls":0', out.getvalue())
        with Investigation(self.home, **self.parent) as study:
            child, _ = batch.reserve(study, 1, 10)
        folder = self.home.parent / (self.home.name+"-"+child["target"]["id"])
        with Investigation(folder, **child) as study, redirect_stdout(StringIO()) as out, \
                patch("investigate.authorize", side_effect=AssertionError):
            study.save(phase="held", turns=[dict(stage="study-repair", status="running")])
            batch.execute(self.home, self.parent, 1, 10, "status", {})
            self.assertIn('"phase":"research"', out.getvalue())
        with self.assertRaises(Problem):
            batch.execute(self.home, self.parent, 2, 1, "status", {})

    def test_spare_capacity_after_a_hold(self):
        from v1_investigation import ceiling
        with Investigation(self.home, **self.parent) as batch_run:
            batch_run.save(subjects=self.items, request=self.request, reservations={}, pilot=20,
                           turns=[dict(status="done")])
            batch.reserve(batch_run, 1, 10)
            batch.reserve(batch_run, 2, 9)
            child, brief = batch.reserve(batch_run, 3, 5)
            home = self.home.parent / "other"
            batch.investigate.prepare(home, child)
            with Investigation(home, **child) as work:
                work.save(brief=brief, phase="held", pending=[dict(theme="Test")])
                with self.assertRaises(Problem):
                    batch.allocate(batch_run, work, 3, 11, brief)
                with self.assertRaises(Problem):
                    batch.check_capacity(batch_run.state, batch_run.state["reservations"], {"1": 11})
                with patch.object(work, "save", side_effect=OSError), self.assertRaises(OSError):
                    batch.allocate(batch_run, work, 3, 10, brief)
                self.assertEqual(ceiling(work.state), 5)
                for _ in range(2):
                    batch.allocate(batch_run, work, 3, 10, brief)
                    self.assertEqual(ceiling(work.state), 10)
                with self.assertRaises(Problem):
                    batch.allocate(batch_run, work, 3, 9, brief)

    def test_stored_route_at_limit(self):
        def answer(*args, usage, **kw):
            usage.update(requests=1)
            return dict(subjects=self.items, signal="none")
        with Investigation(self.home, **self.parent) as study, patch("model_adapter.invoke", side_effect=answer) as fake:
            batch.route(study, self.request, 1)
            del study.state["subjects"]
            self.assertEqual(batch.route(study, self.request, 1), self.items)
            del study.state["subjects"]
            study.state["turns"][0]["status"] = "failed"
            with self.assertRaises(Problem):
                batch.route(study, self.request, 1)
            fake.assert_called_once()

    def test_contradictory_dispatch(self):
        from v1_study_recovery import dispatch_count
        row = dict(status="failed", stage="editorial-author-1", telemetry=dict(dispatch_confirmed=True))
        for value in (True, 0, 2, None, "1"):
            with self.assertRaises(Problem):
                dispatch_count([dict(row, usage={"requests": value})])
        self.assertEqual(dispatch_count([row, dict(row, usage={"requests": 1})]), 2)

    def test_no_other_subject_in_scope(self):
        from v1_research import apply_scope
        from types import SimpleNamespace
        item = self.items[0]
        data = {"task": "Check the article."}
        apply_scope(SimpleNamespace(state={"brief": dict(request="Alpha and Beta", commission=item)}), data)
        self.assertEqual(data["commission"], item)
        self.assertNotIn("Beta", str(data))

    def test_survey_without_extra_leads(self):
        from v1_research import survey
        from types import SimpleNamespace
        reply = dict(identity="sample", discipline="sample", subjectType="sample",
                     questions=["What is this?"], leads=[], signal="sources", bibliography=[],
                     comparisons=[dict(reference="example", scope="use", missing="depth")],
                     relations=[], subtopics=[])
        turn = dict(role="reviewer", stage="study-blind", status="done", events=[{"urls":["https://example.org"]}],
                    reply=reply)
        study = SimpleNamespace(state={"turns":[turn]})
        with patch("v1_research.consult", side_effect=AssertionError):
            self.assertEqual(survey(study, "study-blind", "reviewer", {}), reply)
            turn["events"] = []
            with self.assertRaises(Problem):
                survey(study, "study-blind", "reviewer", {})

    def test_duplicate(self):
        with self.assertRaises(Problem):
            batch.validate(dict(subjects=self.items*2))


if __name__ == "__main__":
    unittest.main()

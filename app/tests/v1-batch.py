"""Exercise intake with disposable private ledgers and synthetic authority and routing."""
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import investigate_batch as batch
from v1_core import Problem
from v1_investigation import Investigation, private_json, read_private, study_path


class Intake(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.umask, os.umask(0o077))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())) / "batch"
        self.request = "Trois sujets"
        self.parent = batch.commission(self.request, 30, 20)
        self.enterContext(patch.object(batch.investigate, "prepare", side_effect=self.provision))
        self.enterContext(patch.object(batch.investigate, "authorize", side_effect=self.authorize))
        self.owner = self.enterContext(patch.object(batch.investigate, "LocalAPI"))
        self.owner.return_value.return_value = {"id": "founder", "founder": True}
        batch.investigate.prepare(self.home, self.parent)
        self.items = [dict(title=name, english=name, scope="Expliquer", domain="general",
                           facets=["Définition"]) for name in ("Test Alpha", "Test Beta", "Test Gamma")]

    def provision(self, home, commission):
        if not home.exists():
            home.mkdir()
            private_json(home / "commission.json", dict(commission=commission))
        self.authorize(home, commission)

    def authorize(self, home, commission):
        record = read_private(home / "commission.json")
        if record["commission"] != commission:
            raise Problem(403, "Different commission.")
        return {}, record

    def routed(self):
        with Investigation(self.home, **self.parent) as study:
            study.save(subjects=self.items, request=self.request, reservations={}, pilot=20, phase="routed",
                       turns=[dict(stage="study-route", role="author", status="done", usage=dict(requests=1))])

    def cli(self, action, index=1, budget=10, *flags, total=30, pilot=20):
        argv = ["investigate_batch.py", action, "--home", str(self.home), "--request", self.request,
                "--total", str(total), "--pilot", str(pilot), "--index", str(index), "--budget", str(budget),
                *flags]
        with patch.object(sys, "argv", argv), redirect_stdout(StringIO()) as out:
            batch.main()
        reports = [json.loads(line) for line in out.getvalue().splitlines()]
        return reports[0] if len(reports) == 1 else reports

    def amendment(self, reference="decision-1", total=35, pilot=24, allocation=14, *, index=1, budget=10):
        return self.cli("amend", index, budget, "--authorization", reference, "--authorized-total", str(total),
                        "--authorized-pilot", str(pilot), "--allocation", str(allocation))

    def selected(self, index, budget):
        with Investigation(self.home, **self.parent) as study:
            child, _ = batch.reserve(study, index, budget)
        return self.home.with_name(self.home.name+"-"+child["target"]["id"]), child

    def checkpoint(self, home, commission):
        return study_path(home, "general", commission["target"])

    def held(self):
        self.routed()
        self.cli("prepare")
        folder, child = self.selected(1, 10)
        with Investigation(folder, **child) as work:
            work.save(phase="held", pending=[dict(theme="Test")], blocked="further-research",
                      turns=[dict(stage="study-blind", role="reviewer", status="done", usage=dict(requests=1)),
                             dict(stage="study-theme-0", role="author", status="failed", usage=dict(requests=1))])
        return folder, child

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

    def test_amend_preserves_original_commissions_and_ordinary_resumption(self):
        folder, child = self.held()
        self.cli("prepare", 2, 9)
        self.cli("prepare", 3, 10)
        sibling, other = self.selected(2, 9)
        sibling_path = self.checkpoint(sibling, other)
        sibling_before = sibling_path.read_bytes()
        child_path = self.checkpoint(folder, child)
        before = read_private(child_path)

        self.assertEqual(self.amendment()["limit"], 14)
        self.assertEqual(read_private(child_path), dict(before, batchAllocation=14))
        self.assertEqual(sibling_path.read_bytes(), sibling_before)
        self.owner.assert_has_calls([
            call(self.home, self.home / "keys" / "founder.key"), call()("O01", {}),
            call(folder, folder / "keys" / "founder.key"), call()("O01", {}),
        ])
        parent = read_private(self.checkpoint(self.home, self.parent))
        self.assertEqual((parent["limit"], parent["pilot"]), (30, 20))
        self.assertEqual(parent["reservations"], {"1": 10, "2": 9, "3": 10})
        self.assertEqual(parent["allocations"], {"1": 14})
        receipt, = parent["batchAmendments"]
        self.assertEqual(receipt["previous"], dict(total=30, pilot=20, allocation=10))
        self.assertEqual((receipt["routingCalls"], receipt["consumed"]), (1, 2))
        with patch("model_adapter.invoke", side_effect=AssertionError):
            self.assertEqual(self.cli("route")["calls"], 1)
            self.assertEqual(self.cli("prepare")["limit"], 14)
            self.assertEqual(self.cli("status")["phase"], "held")
            self.assertEqual(self.cli("metrics")["totals"]["requests"], dict(observed=2, missing=0))
            with patch("v1_library.index", side_effect=lambda study: study.remaining()) as index:
                # The ordinary worker sees the new capacity with the original child budget.
                self.assertEqual(self.cli("index")[0], 12)
                self.assertEqual(index.call_args.args[0].identity["limit"], 10)
        for kwargs in (dict(total=35), dict(pilot=24), dict(budget=14)):
            with self.subTest(kwargs=kwargs), self.assertRaises(Problem):
                self.cli("status", **kwargs)

    def test_amend_recovers_a_partial_write_only_with_the_matching_reference(self):
        folder, child = self.held()
        self.cli("prepare", 2, 9)
        parent_path = self.checkpoint(self.home, self.parent)
        child_path = self.checkpoint(folder, child)
        original_save = Investigation.save

        def fail_child(study, **fields):
            if study.home == folder and "batchAllocation" in fields:
                raise OSError("Child checkpoint interrupted.")
            return original_save(study, **fields)

        initial = child_path.read_bytes()
        with patch.object(Investigation, "save", fail_child), self.assertRaises(OSError):
            self.amendment()
        committed = parent_path.read_bytes()
        self.assertEqual(read_private(parent_path)["allocations"], {"1": 14})
        self.assertEqual(child_path.read_bytes(), initial)
        for attempt in (lambda: self.amendment(allocation=13), lambda: self.amendment("different"),
                        lambda: self.cli("allocate", 1, 10, "--allocation", "14"),
                        lambda: self.cli("status")):
            with self.assertRaises(Problem):
                attempt()
        self.assertEqual(self.cli("status", 2, 9)["limit"], 9)
        self.assertEqual(parent_path.read_bytes(), committed)
        for _ in range(2):
            self.assertEqual(self.amendment()["limit"], 14)
            self.assertEqual(parent_path.read_bytes(), committed)
        self.assertEqual(self.amendment("decision-2", total=35, pilot=25, allocation=15)["limit"], 15)
        latest = parent_path.read_bytes()
        self.assertEqual(self.amendment()["limit"], 15)
        with self.assertRaisesRegex(Problem, "Authorization already used"):
            self.amendment(index=2, budget=9)
        self.assertEqual(parent_path.read_bytes(), latest)

    def test_amend_rejects_missing_authority_and_invalid_limits(self):
        folder, child = self.held()
        self.cli("prepare", 2, 9)
        self.cli("prepare", 3, 10)
        parent_path = self.checkpoint(self.home, self.parent)
        child_path = self.checkpoint(folder, child)
        original = (parent_path.read_bytes(), child_path.read_bytes())
        for options in (dict(reference=""), dict(reference="../bad"), dict(total=29), dict(total=1001),
                        dict(total=30), dict(pilot=19), dict(pilot=23), dict(pilot=36), dict(allocation=9),
                        dict(allocation=1001), dict(total=30, pilot=20, allocation=10),
                        dict(index=2, budget=8), dict(index=4)):
            with self.subTest(options=options), self.assertRaises(Problem):
                self.amendment(**options)
        for denied in (self.home, folder):
            with self.subTest(denied=denied), patch.object(batch.investigate, "LocalAPI",
                    side_effect=lambda home, _: lambda *args: dict(id="founder", founder=home != denied)):
                with self.assertRaisesRegex(Problem, "Founder required"):
                    self.amendment()

        def revoked(home, commission):
            if home == folder:
                raise Problem(403, "Commission expired.")
            self.authorize(home, commission)

        with patch.object(batch.investigate, "authorize", side_effect=revoked):
            with self.assertRaisesRegex(Problem, "Commission expired"):
                self.amendment()
        for flags in ([], ["--authorization", "decision"], ["--authorized-total", "35", "--authorized-pilot", "24"]):
            with self.assertRaises(Problem):
                self.cli("amend", 1, 10, *flags, "--allocation", "14")
        with self.assertRaises(Problem):
            self.cli("status", 1, 10, "--authorized-pilot", "24")
        self.assertEqual((parent_path.read_bytes(), child_path.read_bytes()), original)

    def test_amend_rejects_unprepared_active_and_unsettled_studies(self):
        folder, child = self.held()
        self.selected(3, 5)
        with self.assertRaisesRegex(Problem, "Prepare the selected subject first"):
            self.amendment(index=3, budget=5)
        parent_path = self.checkpoint(self.home, self.parent)
        child_path = self.checkpoint(folder, child)
        parent_before = parent_path.read_bytes()
        child_before = read_private(child_path)
        for change in (dict(phase="research"), dict(phase="published"), dict(plan=dict(id="active")),
                       dict(preparation=dict(operation="approve")), dict(outcome=dict(settlement="pending")),
                       dict(turns=[dict(status="running")]), dict(turns=[dict(status="done")]*11),
                       dict(brief={}), dict(batchAllocation=11)):
            with self.subTest(change=change):
                private_json(child_path, dict(child_before, **change))
                snapshot = child_path.read_bytes()
                with self.assertRaises(Problem):
                    self.amendment()
                self.assertEqual(child_path.read_bytes(), snapshot)
        private_json(child_path, child_before)
        with Investigation(folder, **child), self.assertRaises(BlockingIOError):
            self.amendment()
        self.assertEqual(parent_path.read_bytes(), parent_before)
        parent = read_private(parent_path)
        private_json(parent_path, dict(parent, turns=[dict(status="running")]))
        with self.assertRaisesRegex(Problem, "settled held"):
            self.amendment()

    def test_initial_preparation_after_amendment_keeps_its_own_budget(self):
        self.held()
        # A previous allocation is included in the amended ceiling and never counted twice.
        self.assertEqual(self.cli("allocate", 1, 10, "--allocation", "12")["limit"], 12)
        self.assertEqual(self.amendment()["limit"], 14)
        self.assertEqual(self.cli("prepare", 2, 9)["limit"], 9)
        self.assertEqual(self.cli("prepare", 3, 11)["limit"], 11)
        parent = read_private(self.checkpoint(self.home, self.parent))
        self.assertEqual(parent["reservations"], {"1": 10, "2": 9, "3": 11})
        self.assertEqual(parent["allocations"], {"1": 14})
        self.assertEqual(parent["batchAmendments"][0]["previous"]["allocation"], 12)

    def test_amend_nonpilot_reservation_keeps_the_pilot_ceiling(self):
        self.routed()
        self.cli("prepare")
        self.cli("prepare", 2, 9)
        self.cli("prepare", 3, 10)
        folder, child = self.selected(3, 10)
        with Investigation(folder, **child) as work:
            work.save(phase="held", blocked="capacity")
        self.assertEqual(self.amendment(total=32, pilot=20, allocation=12, index=3)["limit"], 12)
        with self.assertRaisesRegex(Problem, "Batch budget exceeded"):
            self.amendment("pilot", total=33, pilot=20, allocation=11)
        self.assertEqual(self.cli("status")["limit"], 10)
        self.assertEqual(self.cli("status", 2, 9)["limit"], 9)
        self.assertEqual(self.cli("status", 3, 10)["blockers"], ["capacity"])

    def test_renew_preflights_the_child_and_retries_in_parent_first_order(self):
        folder, child = self.held()
        self.selected(3, 5)
        child_path = self.checkpoint(folder, child)
        private_json(child_path, dict(read_private(child_path), plan=dict(id="closed"),
                                      outcome=dict(settlement="settled")))
        before = child_path.read_bytes()
        attempts = 0

        def renew(home, commission, reference):
            nonlocal attempts
            with Investigation(home, **commission):
                if home == folder:
                    attempts += 1
                    if attempts == 1:
                        raise OSError("Child renewal interrupted.")

        with patch.object(batch.investigate, "renew", side_effect=renew, create=True) as adapter, \
                patch.object(batch.investigate, "authorize", side_effect=AssertionError):
            with self.assertRaises(Problem):
                self.cli("renew", 3, 5, "--authorization", "renew-1")
            with self.assertRaises(Problem):
                self.cli("renew", 1, 10, "--authorization", "renew-1", "--authorized-total", "35")
            with self.assertRaises(Problem):
                self.cli("renew")
            saved = read_private(child_path)
            private_json(child_path, dict(saved, outcome=dict(settlement="pending")))
            with self.assertRaisesRegex(Problem, "unsettled"):
                self.cli("renew", 1, 10, "--authorization", "renew-1")
            private_json(child_path, saved)
            adapter.assert_not_called()
            with self.assertRaises(OSError):
                self.cli("renew", 1, 10, "--authorization", "renew-1")
            self.assertEqual(self.cli("renew", 1, 10, "--authorization", "renew-1")["limit"], 10)
            self.assertEqual(adapter.call_args_list,
                             [call(self.home, self.parent, "renew-1"), call(folder, child, "renew-1")]*2)
        self.assertEqual(self.checkpoint(folder, child).read_bytes(), before)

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

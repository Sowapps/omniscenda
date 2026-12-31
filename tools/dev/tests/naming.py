"""Offline checks for the study. Never use a real provider or a published catalogue."""
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "naming"))
import protocol as p
import study
import results


class Study(unittest.TestCase):
    def test_strata_and_blind_prompts(self):
        rows = p.cases()
        self.assertEqual(len({c.title for c in rows}), 60)
        self.assertEqual([sum(c.level == i for c in rows) for i in range(1, 5)], [15] * 4)
        self.assertFalse({c.family for c in rows[:45]} & {c.family for c in rows[45:]} - {"-"})
        for n in range(1, 6):
            stage = [c for c in rows if c.stage == n]
            self.assertEqual(len({c.level for c in stage}), 4)
            self.assertEqual(len(stage), [5, 10, 15, 15, 15][n-1])
            for label, group in study.batches(n):
                prompt, schema = p.request(label.split("-")[-1], [c.title for c in group])
                self.assertEqual(len(group), 5)
                self.assertNotIn("anchors", prompt)
                self.assertNotIn("identity", str(schema))
                self.assertEqual(len({c.identity for c in group}), 5)

    def test_semantics_and_ambiguity(self):
        planet = dict(name="Mercure", noun="Planète", detail="", role="entite")
        self.assertTrue(p.assess(p.cases()[4], "guided", planet)["passed"])
        unrelated = dict(planet, slug="unrelated")
        self.assertFalse(p.assess(p.cases()[4], "direct", unrelated)["passed"])
        self.assertFalse(p.assess(p.cases()[5], "guided", planet)["passed"])
        self.assertTrue(p.assess(p.cases()[27], "facts", dict(planet, yes=[1, 10]))["passed"])
        self.assertFalse(p.assess(p.cases()[27], "direct", dict(planet, role="ambigu", slug="java"))["passed"])
        self.assertEqual(p.classify("facts", dict(yes=[])), "inconnu")
        row = dict(name="Mercure", detail="", definition="une planète du système solaire", yes=[10])
        self.assertEqual(p.projection("facts", row), ("entite", "mercure-planete"))
        self.assertNotIn("noun", str(p.request("facts", ["Titre"])[1]))

    def test_bounds_and_aliases(self):
        self.assertEqual(p.path_for(["Lac Ontario", "lac"]), "lac-ontario")
        self.assertNotEqual(p.normalized("C++"), p.normalized("C#"))
        self.assertLessEqual(len(p.path_for(["long" * 50])), 64)
        self.assertEqual(len(p.conflicts([dict(id=1, slug="a"), dict(id=2, slug="a"),
                                          dict(id=3, slug="b")], {1:1, 2:2, 3:1})), 2)

    def test_conflicting_claims_are_visible_and_unknowns_stay_pending(self):
        rows = [dict(id=i, level=i, syntax=True, role="classe", slug="same") for i in [1,2]]
        rows.append(dict(id=3, level=3, syntax=True, role="inconnu", slug="provisional"))
        replay = results.replay(rows, p.cases()[:3])
        self.assertEqual(replay["general_first"], dict(changed=[2], pending=[2,3]))
        self.assertEqual(replay["specific_first"], dict(changed=[1], pending=[1,3]))
        self.assertIn(3, replay["neighbors_first"]["pending"])

    def test_paired_counts_ignore_unmatched_subjects_and_repeats(self):
        def row(i, m, ok, repeat=0):
            return dict(id=i, method=m, passed=ok, repeat=repeat)
        rows = [row(1, "a", True), row(2, "a", False), row(1, "b", False),
                row(1, "b", True, 1), row(3, "b", True)]
        self.assertEqual(results.contrasts(rows)["a/b"], dict(n=1, left_only=[1], right_only=[]))

    def test_repeated_abstention_and_wrong_paths_are_not_reliable_addresses(self):
        first = [dict(id=i, role="classe", slug=value, passed=True)
                 for i, value in enumerate(["", "a", "b", "c"])]
        trials = [dict(r, passed=r["id"] != 1) for r in first[:3]]
        trials.append(dict(first[0], id=42))
        self.assertEqual(results.stability(first, trials),
                         dict(n=3, slug=3, role=3, same_nonempty=2, same_passing=1))

    def test_review_questions_without_changing_primary_score(self):
        records = {"s1-0-0-facts": dict(ids=[1, 2, 3], answers=[
            dict(yes=[10, 2], definition="divinité"),
            dict(yes=[8], definition=""),
            dict(yes=[True, 12], definition="dégradation")])}
        records["s1-0-1-facts"] = records["s1-0-0-facts"]
        audit = results.question_audit(records, p.cases()[:3])
        self.assertEqual(audit["priority_miss"], [1])
        self.assertEqual(audit["missing_definition"], [2])
        self.assertEqual(audit["invalid_answers"], [3])
        self.assertEqual(audit["no_match"], [])
        self.assertNotIn("ambigu", audit["questions"])
        self.assertEqual(audit["questions"]["entite"], dict(positive=1, compatible=1))

    def test_existing_paths_depend_on_order(self):
        baseline = results.control(p.cases()[:5])
        self.assertEqual(baseline["former"], "planet")
        self.assertEqual(len(baseline["titles"]), 5)
        self.assertNotEqual(*baseline["order"].values())

    def test_unknown_use_and_incomplete_dispatch(self):
        with self.assertRaises(ValueError):
            p.cost({"total_tokens": 2})
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "s1-0-0-guided.started").touch()
            self.assertEqual(study.read(Path(d), reporting=True), {})
            with self.assertRaisesRegex(ValueError, "Unconfirmed"):
                study.read(Path(d))

    def test_only_a_lost_repeat_may_be_excluded_after_the_deadline(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            name = "s1-0-1-direct"
            study.save(base / (name + ".started"), dict(time=0))
            with self.assertRaises(ValueError):
                study.exclude(base, "s1-0-0-direct", "bad")
            study.exclude(base, name, "signal after dispatch")
            study.exclude(base, name, "signal after dispatch")
            self.assertEqual(study.exclusions(base), {name})
            self.assertEqual(study.read(base), {})

    def test_primary_exclusion_requires_two_arms_and_survives_upgrade(self):
        import hashlib
        import json
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            groups = dict(study.batches(3))
            label = "s3-1-0-facts"
            study.save(base / (label + ".started"), dict(time=0))
            for method in ("direct", "guided"):
                with self.assertRaisesRegex(ValueError, "covered"):
                    study.exclude(base, label, "termination")
                name = "s3-1-0-" + method
                study.save(base / (name + ".json"), dict(run=name, ids=[c.id for c in groups[name]],
                                                       answers=[{}] * 5))
            study.exclude(base, label, "termination")
            source = Path(study.__file__).read_bytes()
            old = source + b"\n# earlier version"
            previous = hashlib.sha256(b"\0".join([(p.HERE / x).read_bytes() for x in
                                                  ("cases.tsv", "protocol.py")] + [old])).hexdigest()
            study.save(base / "protocol.json", dict(fingerprint=previous, weekly=79))
            with patch.object(study.subprocess, "check_output", return_value=source), self.assertRaises(ValueError):
                study.upgrade(base, "a" * 40)
            with patch.object(study.subprocess, "check_output", return_value=old):
                study.upgrade(base, "a" * 40)
                study.upgrade(base, "a" * 40)
            self.assertEqual(json.loads((base / "protocol.json").read_bytes())["fingerprint"], study.fingerprint())
            self.assertEqual(study.exclusions(base), {label})
            self.assertEqual(len(study.read(base)), 2)

    def test_pressure_blocks_and_idle_cpu_can_disambiguate_load(self):
        with patch.object(study.host_room, "refusal", side_effect=lambda n: "load" if n else None), \
                patch.object(study.host_room, "waiting", return_value=80) as disk, \
                patch.object(study.host_room, "memory", return_value=3000), \
                patch.object(study.time, "sleep"), patch.object(study, "cpu_sample") as sample:
            self.assertFalse(study.room())
            sample.assert_not_called()
            disk.return_value = 10
            sample.side_effect = [(0, 0), (100, 25), (100, 25), (200, 105)]
            self.assertFalse(study.room())
            self.assertTrue(study.room())
            disk.return_value = None
            self.assertFalse(study.room())

    def test_consumption_is_observed_and_restart_skips_completed_batches(self):
        def tiny(prompt, schema, *args, usage, **kw):
            usage.update(total_tokens=50025, cached_input_tokens=15)
            kw["quota"]["10080"] = {"used": 95}
            return dict(rows=[dict(name="A", noun="B", detail="", role="entite", description="?", definition="example", yes=[], slug="a")]*5)
        options = SimpleNamespace(stage=1, wait=0, review=[])
        with tempfile.TemporaryDirectory() as d, patch.dict("os.environ", {}), \
                patch.object(study.model_adapter, "invoke", side_effect=tiny) as fn:
            study.stage(Path(d), options)
            study.stage(Path(d), options)
            self.assertEqual(fn.call_count, 7)
            rows = study.read(Path(d))
            self.assertEqual(results.report(rows)["guided"]["uncached"], 100020)
            with patch.object(study, "fingerprint", return_value="changed"), self.assertRaisesRegex(ValueError, "changed"):
                study.stage(Path(d), options)


if __name__ == "__main__":
    unittest.main()

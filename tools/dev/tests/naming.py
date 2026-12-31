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

    def test_existing_paths_depend_on_order(self):
        baseline = results.control(p.cases()[:5])
        self.assertEqual(len(baseline["titles"]), 5)
        self.assertNotEqual(*baseline["order"].values())

    def test_unknown_use_and_incomplete_dispatch(self):
        with self.assertRaises(ValueError):
            p.cost({"total_tokens": 2})
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "s1-0-0-guided.started").touch()
            with self.assertRaisesRegex(ValueError, "Unconfirmed"):
                study.read(Path(d))

    def test_budget_and_restart(self):
        def tiny(prompt, schema, *args, usage, **kw):
            usage.update(total_tokens=25, cached_input_tokens=15)
            return dict(rows=[dict(name="A", noun="B", detail="", role="entite", description="?", yes=[], slug="a")]*5)
        options = SimpleNamespace(weekly_limit=79, budget=17000, stage=1, reserve=10000, review=[])
        with tempfile.TemporaryDirectory() as d, patch.dict("os.environ", {}), \
                patch.object(study.model_adapter, "invoke", side_effect=tiny) as fn:
            with self.assertRaisesRegex(ValueError, "forecast"):
                study.stage(Path(d), options)
            fn.assert_not_called()
            options.reserve = 1000
            study.stage(Path(d), options)
            study.stage(Path(d), options)
            self.assertEqual(fn.call_count, 7)
            rows = study.read(Path(d))
            self.assertEqual(results.report(rows)["guided"]["uncached"], 20)
            options.reserve -= 1
            with self.assertRaisesRegex(ValueError, "reserve changed"):
                study.stage(Path(d), options)
            options.budget += 1
            with self.assertRaisesRegex(ValueError, "changed"):
                study.stage(Path(d), options)


if __name__ == "__main__":
    unittest.main()

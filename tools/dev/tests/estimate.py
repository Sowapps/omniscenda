"""Deterministic forecast with parallel tasks, serial controls and explicit overhead."""
from pathlib import Path
import runpy
import unittest

model = runpy.run_path(str(Path(__file__).resolve().parents[1] / "estimate.py"))


class Estimate(unittest.TestCase):
    def test_fractional_seconds_and_contract(self):
        agents = [dict(name=k, duration=v) for k, v in zip("abc", (0.2, 0.06, 0.04))]
        row = dict(parallel=["a"], review=["b", "c"], elapsed=0.3)
        self.assertEqual(model["sample"](row, agents)["delivery"], 0)
        for override in (dict(parallel="a"), dict(review="bc"), dict(review=["b"]),
                         dict(elapsed=0.29999)):
            with self.assertRaises(ValueError):
                model["sample"](row | override, agents)

    def test_five_minute_boundary(self):
        plan = dict(slots=1, groups=[["single"]], reviews=3, deliveries=0,
                    volumes={}, allowances={"setup": 13.8})
        sample = dict(round=30, review=85.4, delivery=0)
        for setup, minutes in ((13.8, 5), (13.80001, 10)):
            result = model["forecast"](plan | dict(allowances=dict(setup=setup)), [sample])
            for label in ("median", "maximum"):
                self.assertEqual(result[label]["minutes"], minutes)

    def test_rounds(self):
        agents = [dict(name=k, duration=v) for k, v in zip("abcd", (120, 200, 30, 70))]
        row = dict(parallel=["a", "b"], review=["c", "d"], elapsed=350)
        sample = model["sample"](row, agents)
        self.assertEqual(sample, dict(round=200, review=100, delivery=50))
        plan = dict(slots=2, groups=[["a", "b", "c"], ["d"]], reviews=2,
                    deliveries=1, volumes={"items": 900}, allowances={"unknown": 60})
        result = model["forecast"](plan, [sample])
        self.assertEqual(result["median"]["estimated_seconds"], 850)
        self.assertEqual(result["maximum"]["minutes"], 20)
        sized = plan | {"batch_costs": {"items": {"units": 400, "seconds": 30}}}
        self.assertEqual(model["forecast"](sized, [sample])["batch_seconds"], 90)
        for override in (dict(slots=0), dict(groups=[["a"], ["a"]]), dict(reviews=True),
                         dict(allowances=dict(test=float("nan")))):
            with self.assertRaises(ValueError):
                model["forecast"](plan | override, [sample])
        with self.assertRaises(ValueError):
            model["sample"](row | dict(elapsed=100), agents)


if __name__ == "__main__":
    unittest.main()

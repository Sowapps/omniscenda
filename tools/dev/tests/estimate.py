"""Deterministic forecast with parallel tasks, serial controls and explicit overhead."""
from pathlib import Path
import runpy
import unittest

model = runpy.run_path(str(Path(__file__).resolve().parents[1] / "estimate.py"))


class Estimate(unittest.TestCase):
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

"""A visitor waits 8 seconds at most. The editorial command waits longer, within a bound."""
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import investigate
import v1_catalogue
import v1_core
import v1_legacy
import v1_public


class Time(unittest.TestCase):
    def test_one_bounded_setting(self):
        for value, seconds in ((None, 8), ("60", 60), ("1", 8), ("999", 120), ("abc", 8), ("-5", 8), ("", 8)):
            with self.subTest(value=value), patch.dict(os.environ, {} if value is None else dict(OS_CATALOGUE_SECONDS=value)):
                if value is None:
                    os.environ.pop("OS_CATALOGUE_SECONDS", None)
                self.assertEqual(v1_core.catalogue_seconds(), seconds)

    def readings(self):
        ctx = SimpleNamespace(home=Path("/tmp/none"))
        origin = dict(id="x", protectedReason=None)
        return ((v1_catalogue, lambda: v1_catalogue.catalogue(ctx, "fr"), dict(edition="e", articles=[]), None),
                (v1_public, lambda: v1_public.catalogue_projection(ctx.home, "reserve", {}), dict(paths={}), None),
                (v1_legacy, lambda: v1_legacy.read_origin(ctx, "x"), dict(status=200, origin=origin), origin))

    def test_a_catalogue_replaced_meanwhile_is_read_again(self):
        """What a delivery does to a publication: one or more refused readings, then a whole catalogue."""
        for module, call, answer, value in self.readings():
            good = SimpleNamespace(stdout=json.dumps(answer).encode())
            refused = subprocess.CalledProcessError(255, "php") if module is not v1_legacy else SimpleNamespace(stdout='{"status":503}')
            with self.subTest(module=module.__name__), patch.dict(os.environ, OS_CATALOGUE_SECONDS="60"), patch("time.sleep") as wait, \
                    patch.object(module.subprocess, "run", side_effect=[refused, refused, good]) as run:
                self.assertEqual(call(), value or answer)
                self.assertEqual((run.call_count, wait.call_count), (3, 2))
                self.assertTrue(all(50 < c.kwargs["timeout"] <= 60 for c in run.call_args_list))

    def test_a_lasting_failure_stops_and_a_visitor_never_waits_twice(self):
        for seconds, attempts in (("60", 4), ("8", 1)):
            for module, call, _, _ in self.readings():
                with self.subTest(module=module.__name__, seconds=seconds), patch.dict(os.environ, OS_CATALOGUE_SECONDS=seconds), patch("time.sleep"), \
                        patch.object(module.subprocess, "run", side_effect=OSError) as run, self.assertRaises(v1_core.Problem):
                    call()
                self.assertEqual(run.call_count, attempts)
                self.assertLessEqual(run.call_args.kwargs["timeout"], int(seconds))

    def test_a_definite_answer_is_not_asked_again(self):
        with patch.dict(os.environ, OS_CATALOGUE_SECONDS="60"), patch.object(v1_legacy.subprocess, "run", return_value=SimpleNamespace(stdout='{"status":404}')) as run, \
                self.assertRaises(v1_core.Problem) as refused:
            v1_legacy.read_origin(SimpleNamespace(home=Path("/tmp/none")), "x")
        self.assertEqual((refused.exception.status, run.call_count), (404, 1))

    def test_only_the_editorial_command_sets_it(self):
        with patch.dict(os.environ), patch.object(sys, "argv", ["investigate.py"]), patch.object(sys, "stderr"), self.assertRaises(SystemExit):
            os.environ.pop("OS_CATALOGUE_SECONDS", None)
            try:
                investigate.main()
            finally:
                self.assertEqual(os.environ["OS_CATALOGUE_SECONDS"], "60")


if __name__ == "__main__":
    unittest.main()

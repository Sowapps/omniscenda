"""A visitor waits 8 seconds at most. The editorial command waits longer, within a bound."""
import os
from pathlib import Path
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

    def test_the_three_readings_use_it(self):
        ctx = SimpleNamespace(home=Path("/tmp/none"))
        with patch.dict(os.environ, OS_CATALOGUE_SECONDS="60"):
            for module, call in ((v1_catalogue, lambda: v1_catalogue.catalogue(ctx, "fr")), (v1_public, lambda: v1_public.catalogue_projection(ctx.home, "reserve", {})), (v1_legacy, lambda: v1_legacy.read_origin(ctx, "x"))):
                with self.subTest(module=module.__name__), patch.object(module.subprocess, "run", side_effect=OSError) as run, self.assertRaises(v1_core.Problem):
                    call()
                self.assertEqual(run.call_args.kwargs["timeout"], 60)

    def test_only_the_editorial_command_sets_it(self):
        with patch.dict(os.environ), patch.object(sys, "argv", ["investigate.py"]), patch.object(sys, "stderr"), self.assertRaises(SystemExit):
            os.environ.pop("OS_CATALOGUE_SECONDS", None)
            try:
                investigate.main()
            finally:
                self.assertEqual(os.environ["OS_CATALOGUE_SECONDS"], "60")


if __name__ == "__main__":
    unittest.main()

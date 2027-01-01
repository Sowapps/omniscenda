"""Acceptance tests using a disposable assignment and no provider."""
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

api = runpy.run_path(str(Path(__file__).resolve().parents[1] / "git/acceptance.py"))


class Review(unittest.TestCase):
    def test_exact_mandate(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            job = dict(type="reviewer", id="R", base="head", issue=1, brief="contract")
            status = dict(issue=1, mission="R", fingerprint=api["sha"](job), state="exited",
                          exit_code=0, report_bytes=6, report_sha256=api["hashlib"].sha256(b"ACCEPT").hexdigest())
            (folder / "mandate.json").write_text(json.dumps(job))
            (folder / "status.json").write_text(json.dumps(status))
            report = folder / "REPORT.md"
            report.write_text("ACCEPT")
            verify = api["verify"]
            self.assertTrue(verify(folder,1,"head","contract"))
            (folder / "status.json").write_text(json.dumps(dict(status, report_sha256=api["hashlib"].sha256(b"REVISE").hexdigest())))
            with self.assertRaises(ValueError):
                verify(folder,1,"head","contract")
            (folder / "status.json").write_text(json.dumps(status))
            for changes in [(1,"other","contract"), (2,"head","contract"), (1,"head","changed")]:
                with self.assertRaises(ValueError):
                    verify(folder,*changes)
            for verdict in ["REVISE", "ACCEPT\nREVISE"]:
                report.write_text(verdict)
                with self.assertRaises(ValueError):
                    verify(folder,1,"head","contract")

    def test_acceptance_never_loads_the_benchmark_and_keeps_other_checks(self):
        gate = api["gate"]
        paths = b"app/bin/model_adapter.py\napp/src/One.php\napp/config/settings.json\ntools/dev/checks/operations.py"
        def git(command, *_):
            return {"status": b"", "rev-parse": b"head", "diff": paths}[command]
        with tempfile.TemporaryDirectory() as d, patch.dict(gate.__globals__, ROOT=Path(d)), \
                patch("runpy.run_path", side_effect=AssertionError("Benchmark loaded")), \
                patch("subprocess.run") as run:
            with self.assertRaises((ValueError, FileNotFoundError)):
                gate("base", None, 0, git)
            with patch.dict(gate.__globals__, contract=lambda _: "contract", verify=lambda *_: "checked"):
                gate("base", "contract", 1, git)
            run.assert_called_once()
            self.assertEqual(run.call_args.args[0][-2:], ["tools/verify-v1.py", "agent-research"])
            self.assertTrue(run.call_args.kwargs["check"])
            self.assertFalse((Path(d) / "local").exists())


if __name__ == "__main__":
    unittest.main()

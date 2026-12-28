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
                          exit_code=0, report_bytes=6)
            (folder / "mandate.json").write_text(json.dumps(job))
            (folder / "status.json").write_text(json.dumps(status))
            report = folder / "REPORT.md"
            report.write_text("ACCEPT")
            verify = api["verify"]
            self.assertTrue(verify(folder,1,"head","contract"))
            for changes in [(1,"other","contract"), (2,"head","contract"), (1,"head","changed")]:
                with self.assertRaises(ValueError):
                    verify(folder,*changes)
            for verdict in ["REVISE", "ACCEPT\nREVISE"]:
                report.write_text(verdict)
                with self.assertRaises(ValueError):
                    verify(folder,1,"head","contract")

    def test_the_same_code_must_be_measured_with_both_sizes(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "tools/dev/checks").mkdir(parents=True)
            (root / "local/state/measures").mkdir(parents=True)
            (root / "tools/dev/checks/operations.py").write_text('SIZE = 2000\nLIMITS = {"reading": {}, "exchange": {}}\ndef measured_code():\n    return "abc"\n')
            measured = api["measured"]
            receipt = root / "local/state/measures/abc.json"
            with patch.dict(measured.__globals__, ROOT=root):
                with self.assertRaisesRegex(ValueError, "not measured with this code"):
                    measured()
                receipt.write_text(json.dumps(dict(reading={"present": 583, "more": 2000}, exchange={"present": 583})))
                with self.assertRaisesRegex(ValueError, "exchange with 2,000 knowledges"):
                    measured()
                # Twice the same size proves nothing of the growth.
                receipt.write_text(json.dumps(dict(reading={"present": 2000, "more": 2000}, exchange={"present": 2000, "more": 2000})))
                with self.assertRaisesRegex(ValueError, "more knowledges than the first"):
                    measured()
                receipt.write_text(json.dumps(dict(reading={"present": 583, "more": 2000}, exchange={"present": 721, "more": 2001})))
                with self.assertRaisesRegex(ValueError, "same two numbers"):
                    measured()
                receipt.write_text(json.dumps(dict(reading={"present": 583, "more": 2000}, exchange={"present": 583, "more": 2000})))
                measured()


if __name__ == "__main__":
    unittest.main()

"""Acceptance tests using a disposable assignment and no provider."""
import json
from pathlib import Path
import runpy
import tempfile
import unittest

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


if __name__ == "__main__":
    unittest.main()

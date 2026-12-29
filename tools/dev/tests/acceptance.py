"""Acceptance tests using a disposable assignment and no provider."""
import hashlib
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
            job = dict(type="reviewer", id="R", base="head", against="start", issue=1, brief="contract")
            status = dict(issue=1, mission="R", fingerprint=api["sha"](job), state="exited",
                          exit_code=0, report_bytes=0)
            read = "## Fichiers relus\n- app/a.py : lu en entier avec ses appels et ses fichiers\n- `app/b.py` : lu en entier avec ses essais et leurs données\n- [app/c d.py](x) : non\n"

            def write(text, whole=True):
                report.write_text(text)
                (folder / "status.json").write_text(json.dumps(dict(status, report_bytes=len(text.encode()), report_sha256=hashlib.sha256((text if whole else "other").encode()).hexdigest())))
            (folder / "mandate.json").write_text(json.dumps(job))
            (folder / "status.json").write_text(json.dumps(status))
            report = folder / "REPORT.md"
            write(read + "ACCEPT")
            verify, names = api["verify"], ["app/a.py", "app/b.py"]
            self.assertTrue(verify(folder,1,"head","contract","start",names))
            with self.assertRaisesRegex(ValueError, "what was read of: app/c.py"):  # One file left out is no review.
                verify(folder,1,"head","contract","start",[*names,"app/c.py"])
            for changes in [(1,"other","contract","start",names), (2,"head","contract","start",names), (1,"head","changed","start",names), (1,"head","contract","other",names)]:
                with self.assertRaises(ValueError):
                    verify(folder,*changes)
            spaced = "- app/new file.py : lu en entier avec ses appels et leurs effets\n"
            write(read + spaced + "ACCEPT")
            self.assertTrue(verify(folder,1,"head","contract","start",[*names,"app/new file.py"]))
            for text in (read.replace("## Fichiers relus", "## Limites") + "ACCEPT", read.replace("lu en entier avec ses essais", "fichier jamais ouvert, faute de temps") + "ACCEPT", read.replace("lu en entier avec ses essais", "Je n’ai consulté que le diff pour ce fichier.") + "ACCEPT",
                         read.replace("lu en entier avec ses essais", "lu en entier") + "ACCEPT", read.replace("avec ses essais", "sauf les deux dernières fonctions du fichier") + "ACCEPT", read.replace("`app/b.py`", "app/b.py(copie)") + "ACCEPT"):
                write(text)
                with self.assertRaisesRegex(ValueError, "what was read of"):
                    verify(folder,1,"head","contract","start",names)
            write(read + "ACCEPT", whole=False)  # The verdict was changed after the review.
            with self.assertRaisesRegex(ValueError, "did not accept"):
                verify(folder,1,"head","contract","start",names)
            for verdict in ["REVISE", "ACCEPT\nREVISE"]:
                write(read + verdict)
                with self.assertRaises(ValueError):
                    verify(folder,1,"head","contract","start",names)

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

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
            files = lambda job: names
            self.assertTrue(verify(folder,1,"head","contract","start",files))
            with self.assertRaisesRegex(ValueError, "what was read of: app/c.py"):  # One file left out is no review.
                verify(folder,1,"head","contract","start",lambda job: [*names,"app/c.py"])
            for changes in [(1,"other","contract","start",files), (2,"head","contract","start",files), (1,"head","changed","start",files), (1,"head","contract","other",files)]:
                with self.assertRaises(ValueError):
                    verify(folder,*changes)
            spaced = "- app/new file.py : lu en entier avec ses appels et leurs effets\n"
            write(read + spaced + "ACCEPT")
            self.assertTrue(verify(folder,1,"head","contract","start",lambda job: [*names,"app/new file.py"]))
            for text in (read.replace("## Fichiers relus", "## Limites") + "ACCEPT", read.replace("lu en entier avec ses essais", "fichier jamais ouvert, faute de temps") + "ACCEPT", read.replace("lu en entier avec ses essais", "Je n’ai consulté que le diff pour ce fichier.") + "ACCEPT",
                         read.replace("lu en entier avec ses essais et leurs données", "lu en entier") + "ACCEPT", read.replace("app/b.py", "app/B.py") + "ACCEPT", read.replace("avec ses essais", "sauf les deux dernières fonctions du fichier") + "ACCEPT", read.replace("`app/b.py`", "app/b.py(copie)") + "ACCEPT"):
                write(text)
                with self.assertRaisesRegex(ValueError, "what was read of"):
                    verify(folder,1,"head","contract","start",files)
            write(read + "ACCEPT", whole=False)  # The verdict was changed after the review.
            with self.assertRaisesRegex(ValueError, "is not the one that the reviewer gave"):
                verify(folder,1,"head","contract","start",files)
            for verdict in ["REVISE", "ACCEPT\nREVISE"]:
                write(read + verdict)
                with self.assertRaises(ValueError):
                    verify(folder,1,"head","contract","start",files)

    def test_the_next_reviews_answer_for_the_corrections_only(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)

            def review(issue, base, verdict, *read, **fields):
                folder = root / str(issue)
                folder.mkdir()
                job = dict(type="reviewer", id="R", base=base, against="start", issue=issue, brief="contract", **fields)
                text = "## Fichiers relus\n" + "".join(f"- {name} : lu en entier, puis vérifié ses appels\n" for name in read) + verdict
                (folder / "mandate.json").write_text(json.dumps(job))
                (folder / "REPORT.md").write_text(text)
                (folder / "status.json").write_text(json.dumps(dict(issue=issue, mission="R", fingerprint=api["sha"](job), state="exited", exit_code=0, report_bytes=len(text.encode()),
                                                                    report_sha256=hashlib.sha256(text.encode()).hexdigest())))
            files = lambda job: ["a.py", "b.py"] if "since" not in job else ["b.py"]
            ask = lambda issue, head: api["verify"](root / str(issue), issue, head, "contract", "start", files)
            review(1, "one", "REVISE", "a.py", "b.py")
            review(2, "two", "ACCEPT", "b.py", since="one", after=1)
            self.assertTrue(ask(2, "two"))
            review(3, "two", "ACCEPT", since="one", after=1)
            with self.assertRaisesRegex(ValueError, "report 3 does not say what was read of: b.py"):
                ask(3, "two")
            review(4, "zero", "REVISE", "b.py")  # The first one left a file out, so nothing after it counts.
            review(5, "two", "ACCEPT", "b.py", since="zero", after=4)
            with self.assertRaisesRegex(ValueError, "report 4 does not say what was read of: a.py"):
                ask(5, "two")
            review(6, "two", "ACCEPT", "b.py", since="other", after=1)
            with self.assertRaisesRegex(ValueError, "does not follow"):
                ask(6, "two")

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

"""Every kind of loss is named, an addition is not one, and a delivery stops on a loss. No model."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

DEV = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, DEV / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


losses, revise = load("losses"), load("revise")
KEY, OTHER = "article-0123456789abcdef01234567", "article-aaaaaaaaaaaaaaaaaaaaaaaa"


def record(**fields):
    base = dict(id=KEY, revision=1, title="Lac", slug="lac", lead="Un lac de 68\u202f000 km² près de [Ville](article-aaaaaaaaaaaaaaaaaaaaaaaa).",
                sections=[dict(heading="Histoire", text="Asséché il y a 17 300 ans, il compte 3,5 millions de riverains.")],
                facts=[dict(label="Profondeur", value="81 m")], relations=[dict(kind="related_to", target=OTHER)], sources=[dict(url="https://a.example/x", locator="p. 1"), dict(url="", locator="https://b.example/y — Table 2")])
    return base | fields


class Losses(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(dir="/tmp"))).resolve()
        self.enterContext(patch.dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_AUTHOR_NAME="T", GIT_AUTHOR_EMAIL="t@example.org", GIT_COMMITTER_NAME="T", GIT_COMMITTER_EMAIL="t@example.org"))
        self.file = self.root / "knowledges/01" / KEY / "record.json"
        self.image = self.root / f"app/catalogue/illustrations/{KEY}.json"
        for path in (self.file, self.image):
            path.parent.mkdir(parents=True)
        self.file.write_text(json.dumps(record()))
        self.image.write_text("{}")
        self.git("init", "-q", "-b", "main"); self.git("add", "."); self.git("commit", "-qm", "Before")

    def git(self, *args):
        return sp.check_output(["git", *args], cwd=self.root, text=True).strip()

    def found(self, **fields):
        self.file.write_text(json.dumps(record(revision=2, **fields)))
        return losses.losses(self.root, "HEAD")[0].get("Lac", [])

    def test_an_addition_loses_nothing(self):
        base = record()
        self.assertEqual(self.found(), [])
        self.assertEqual(self.found(sections=[*base["sections"], dict(heading="Pêche", text="500 000 tonnes.")], sources=[*base["sources"], dict(url="https://c.example/", locator="")]), [])
        # A measure that ends with a figure never runs into the figure that follows. Another space inside a number is the same number.
        self.file.write_text(json.dumps(record(facts=[dict(label="Étages", value=88)])))
        self.git("commit", "-qam", "Measure")
        self.assertEqual(self.found(facts=[dict(label="Étages", value=88), dict(label="Année", value=1898), dict(label="Marches", value=189)]), [])
        self.assertEqual(losses.numbers(record(lead="88 1898 et 12 500", sections=[], facts=[])), {"88": 1, "1898": 1, "12 500": 1})
        self.file.write_text(json.dumps(record()))
        self.git("commit", "-qam", "Back")
        self.assertEqual(self.found(lead=base["lead"].replace("\u202f", " ")), [])

    def test_each_loss_has_its_name(self):
        base = record()
        for fields, expected in ((dict(facts=[]), 'measure Profondeur "81 m"'), (dict(relations=[], lead="Un lac de 68 000 km²."), "link to " + OTHER), (dict(sources=base["sources"][:1]), "source https://b.example/y"),
                                 (dict(sections=[dict(heading="Histoire", text="Il compte 3,5 millions de riverains.")]), "figure 17 300"), (dict(lead=base["lead"] + " Il a 17 300 ans.", sections=[]), "figure 3,5"), (dict(slug="lac-neuf"), "slug lac"), (dict(title="Lac Neuf"), "title Lac")):
            with self.subTest(expected=expected):
                self.assertIn(expected, self.found(**fields))
        # Given twice before and once now: one passage lost it.
        self.file.write_text(json.dumps(record(lead=base["lead"] + " Il y a 17 300 ans.")))
        self.git("commit", "-qam", "Twice")
        self.assertEqual(self.found(), ["figure 17 300"])
        self.file.write_text(json.dumps(record()))
        self.git("commit", "-qam", "Once")
        self.image.unlink()
        self.assertEqual(self.found(), ["illustration"])
        self.file.unlink()
        self.assertEqual(losses.losses(self.root, "HEAD")[0]["Lac"], ["the whole subject", "illustration"])

    def test_a_forgotten_statement_comes_with_its_addresses(self):
        folder = self.file.parent
        sources = [dict(id="a", url="https://a.example/x", locator=""), dict(id="b", url="", locator="https://b.example/y — Table 2")]
        first = record(leadRefs=["a"], sources=sources, sections=[dict(heading="Histoire", text="Asséché il y a 17 300 ans. Il compte 3,5 millions de riverains.", refs=["b"])])
        (folder / "revisions/1").mkdir(parents=True)
        (folder / "revisions/1/record.json").write_text(json.dumps(first))
        self.file.write_text(json.dumps(dict(first, revision=2, sections=[dict(heading="Vie", text="On y compte 3,5 millions de riverains.", refs=["a"])])))
        self.assertEqual(losses.forgotten(folder), [dict(statement="Asséché il y a 17 300 ans.", revision=1, addresses=["https://b.example/y"])])
        self.file.write_text(json.dumps(dict(first, revision=2)))
        self.assertEqual(losses.forgotten(folder), [])

    def test_a_delivery_stops_on_a_loss_and_keeps_an_illustration_in_the_same_commit(self):
        """The real step on a real checkout. Only the reader of the image is a stand-in."""
        tools = self.root / "scripts/dev"
        tools.mkdir(parents=True)
        (tools / "losses.py").write_text((DEV / "losses.py").read_text())
        (self.root / "app/bin").mkdir(parents=True)
        (self.root / "app/bin/knowledge_losses.py").write_text((DEV.parents[1] / "app/bin/knowledge_losses.py").read_text())
        self.git("add", "."); self.git("commit", "-qm", "Tools")
        base = self.git("rev-parse", "HEAD")
        said = []
        with patch.object(revise, "ROOT", self.root):
            revision = revise.Revision(dict(id=KEY, revision=1, title="Lac"), time.time(), say=lambda text, **_: said.append(text))

            def deliver(reader, **fields):
                self.git("reset", "-q", "--hard", base)
                self.file.write_text(json.dumps(record(revision=2, **fields)))
                self.image.unlink()
                self.git("add", "-A", "knowledges", "app"); self.git("commit", "-qm", "Synchronize")
                (tools / "illustrate.py").write_text(reader)
                self.git("update-index", "--assume-unchanged", "scripts/dev/illustrate.py") if self.git("ls-files", "scripts/dev/illustrate.py") else (self.root / ".git/info/exclude").write_text("scripts/dev/illustrate.py\n/local/\n")
                return revision.keep(self.root, self.git("rev-parse", "HEAD"))
            back = f"import pathlib; pathlib.Path('app/catalogue/illustrations/{KEY}.json').write_text('{{}}'); print('PLACED Lac')"
            commit = deliver(back)
            self.assertEqual((self.git("rev-parse", commit + "~1"), self.git("log", "-1", "--format=%s", commit)), (base, "Synchronize"))
            self.assertEqual(self.git("diff", "--name-only", base, commit), f"knowledges/01/{KEY}/record.json")
            self.assertIn("nothing lost", said[-1])
            for reader, fields, reason in ((back, dict(facts=[]), "would lose something, LOST Lac: measure Profondeur"), ("print('nothing to do')", {}, "LOST Lac: illustration"),
                                           ("import sys; print('WAITS Lac: la légende est fausse'); sys.exit(1)", {}, "LOST Lac: illustration \\(WAITS Lac: la légende"), ("raise SystemExit('no quota')", {}, "illustration \\(no quota\\)"), ("import time; time.sleep(30)", {}, "did not answer in time")):
                with self.subTest(reason=reason), patch.object(revise, "IMAGE", 2), self.assertRaisesRegex(revise.Stop, reason):
                    deliver(reader, **fields)
            # An illustration that already waited is not lost by this edition.
            self.git("reset", "-q", "--hard", base); self.image.unlink(); self.git("commit", "-qam", "Already waiting")
            base = self.git("rev-parse", "HEAD")
            self.image.write_text("")
            deliver("import sys; print('WAITS Lac: refusée'); sys.exit(1)")
            self.assertIn("nothing lost", said[-1])


if __name__ == "__main__":
    unittest.main()

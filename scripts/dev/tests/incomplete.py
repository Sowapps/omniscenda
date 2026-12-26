"""A mark names one published edition, an unknown title writes nothing and the next edition clears it. No model, no network."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

DEV = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DEV))
spec = importlib.util.spec_from_file_location("incomplete", DEV / "incomplete.py")
incomplete = importlib.util.module_from_spec(spec)
spec.loader.exec_module(incomplete)


class Marks(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(dir="/tmp")))
        (self.root / "app/catalogue").mkdir(parents=True)
        self.file = self.root / "app/catalogue/to-complete.json"
        self.publish("a", "L’Eau", 2)
        self.publish("b", "Terre", 1)

    def publish(self, key, title, revision):
        folder = self.root / f"knowledges/0/article-{key}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "record.json").write_text(json.dumps(dict(id="article-" + key, title=title, revision=revision, lead="Un mot.", sections=[dict(text="Deux mots.")])))

    def run_it(self, *args):
        out = io.StringIO()
        with patch.object(sys, "argv", ["incomplete.py", *args]), contextlib.redirect_stdout(out):
            try:
                incomplete.main(self.root)
            except SystemExit as stop:
                return stop.code
        return out.getvalue()

    def test_a_mark_lasts_until_the_next_edition(self):
        self.assertEqual(self.run_it(), "0 to complete\n")
        self.assertFalse(self.file.exists(), "A list writes nothing")
        self.assertIn("L’Eau, revision 2, short, 4 words", self.run_it("--mark", "l'eau", "Terre"))
        self.assertEqual(json.loads(self.file.read_text())["article-a"], dict(revision=2, reason="short"))
        self.publish("a", "L’Eau", 3)
        self.assertEqual(self.run_it(), "1 to complete\nTerre, revision 1, short, 4 words\n")
        self.assertEqual(self.run_it("--clear", "Terre"), "0 to complete\n")
        self.assertEqual(json.loads(self.file.read_text()), {})

    def test_an_unknown_title_writes_nothing(self):
        self.assertEqual(self.run_it("--mark", "Terre", "Inconnu"), "Not published: Inconnu")
        self.assertFalse(self.file.exists())


if __name__ == "__main__":
    unittest.main()

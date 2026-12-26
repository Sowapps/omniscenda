"""An illustration comes back only after a favorable opinion, with its own words, on the exact edition. No model."""
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
import unittest
from unittest.mock import patch

DEV = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("illustrate", DEV / "illustrate.py")
illustrate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(illustrate)
K = illustrate.KNOWLEDGE


class Placement(unittest.TestCase):
    """On a copy of the real catalogue, where every placement is first sent back to an earlier edition."""
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(dir="/tmp"))).resolve()
        for name in ("knowledges", "app/catalogue"):
            shutil.copytree(illustrate.ROOT / name, self.root / name)
        self.asked = []
        entries, _, _, depth, _, assets = K["reference"](K["scan"](self.root / "knowledges"))
        self.owners = {}
        for identity, files in assets.items():
            if "diagram.json" in files:
                folder = self.root / "knowledges" / K["dossier"](identity, depth) / "assets"
                placement = dict(K["decode"](files["diagram.json"]), revision=entries[identity][1]["article"]["revision"] - 1,
                                 caption={"fr": "Le schéma montre un rayon. Les 4 % indiqués plus haut diffèrent.", "en": "The diagram shows a ray. The 4% above differs."})
                (folder / "diagram.json").write_bytes(K["encode"](placement))
                (folder / "index.json").write_bytes(K["encode"]({n: K["DELIVERY"]["sha"]((folder / n).read_bytes()) for n in K["decode"](files["index.json"])}))
                self.owners[identity] = folder
        self.assertTrue(self.owners)
        shutil.rmtree(self.root / "app/catalogue/illustrations", ignore_errors=True)

    def launch(self, *answers, write=True):
        def invoke(prompt, *_, **__):
            self.asked.append(json.loads(prompt))
            return answers[min(len(self.asked), len(answers)) - 1]
        out = io.StringIO()
        with patch.object(sys, "argv", ["illustrate.py", *(["--write"] if write else [])]), contextlib.redirect_stdout(out):
            try:
                illustrate.main(invoke, self.root)
                code = 0
            except SystemExit as stop:
                code = stop.code
        return code, out.getvalue()

    def state(self):
        return {p.relative_to(self.root): hashlib.sha256(p.read_bytes()).hexdigest() for p in self.root.rglob("*") if p.is_file()}

    def test_a_favorable_opinion_places_it_on_the_exact_edition(self):
        code, out = self.launch(dict(fits=True, keep=[1], reason="La première phrase reste vraie."))
        self.assertEqual(code, 0, out)
        self.assertIn("Caption shortened", out)
        for identity in self.owners:
            shown = json.loads((self.root / f"app/catalogue/illustrations/{identity}.json").read_text())
            article = (self.root / f"app/catalogue/knowledges/{identity}.json").read_bytes()
            self.assertEqual((shown["revision"], shown["digest"]), (json.loads(article)["article"]["revision"], hashlib.sha256(article).hexdigest()))
            self.assertEqual(shown["caption"], {"fr": "Le schéma montre un rayon.", "en": "The diagram shows a ray."})
        done = sp.run([sys.executable, "-IB", str(illustrate.ROOT / "tools/dev/knowledge.py"), "check", "--source", str(self.root / "knowledges"), "--catalogue", str(self.root / "app/catalogue")],
                      capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        # Nothing waits any more, so no reader is asked again.
        asked = len(self.asked)
        self.assertEqual((self.launch(dict(fits=False, keep=[], reason="x"))[0], len(self.asked)), (0, asked))

    def test_a_refusal_or_an_empty_caption_changes_nothing(self):
        before = self.state()
        for answer in (dict(fits=False, keep=[1, 2], reason="Le texte ne parle plus de ce cas."), dict(fits=True, keep=[], reason="Aucune phrase."), dict(fits=True, keep=[7], reason="Hors liste.")):
            code, out = self.launch(answer)
            self.assertEqual(code, 1, out)
            self.assertIn("WAITS", out)
        self.launch(dict(fits=True, keep=[1, 2], reason="Tout reste vrai."), write=False)
        self.assertEqual(self.state(), before)

    def test_a_caption_never_gains_a_word(self):
        placement = {"caption": {"fr": "Un. Deux.", "en": "One. Two."}}
        files = {"diagram.png": b"x", "index.json": K["encode"]({"diagram.json": "", "diagram.png": ""})}
        placed = lambda caption: illustrate.place(files, placement, dict(revision=2), "0" * 64, caption)
        self.assertEqual(json.loads(placed({"fr": "Deux.", "en": "Two."})["diagram.json"])["caption"]["fr"], "Deux.")
        for caption in ({"fr": "Un. Trois.", "en": "One."}, {"fr": "Deux. Un.", "en": "Two."}, {"fr": "Un.", "en": "One. Three."}):
            with self.subTest(caption=caption), self.assertRaisesRegex(Exception, "can only lose sentences"):
                placed(caption)

    def test_captions_that_do_not_pair_stay_whole(self):
        for folder in self.owners.values():
            data = json.loads((folder / "diagram.json").read_text())
            data["caption"]["en"] = "One sentence only."
            (folder / "diagram.json").write_bytes(K["encode"](data))
            (folder / "index.json").write_bytes(K["encode"]({n: K["DELIVERY"]["sha"]((folder / n).read_bytes()) for n in json.loads((folder / "index.json").read_text())}))
        self.launch(dict(fits=True, keep=[1], reason="Vrai."), write=False)
        self.assertEqual([len(q["caption"]) for q in self.asked], [1] * len(self.owners))


if __name__ == "__main__":
    unittest.main()

"""Offline attribution must never guess a revision from its title or length."""
from pathlib import Path
import runpy
import unittest

audit = runpy.run_path(str(Path(__file__).resolve().parents[1] / "revision-audit.py"))


class Attribution(unittest.TestCase):
    def test_receipt_identity(self):
        sections = [dict(heading="Scope", text="First sentence.")]
        article = dict(title="Lake", lead="An introduction", sections=sections, facts=[], relations=[], revision=2)
        entries = {"a": (None, dict(article=article, versions=[dict(article, revision=1)]))}
        key = audit["prose"]("Lake", "An introduction", sections)
        matches = {key: [dict(decision="first", base=None, pathMode="manual"),
                         dict(decision="second", base=dict(id="a", revision=1), pathMode="import")]}
        first, second = audit["audit"](entries, matches)
        self.assertEqual((first["mode"], second["mode"]), ("manual", "import"))
        self.assertEqual((second["leadWords"], second["proseWords"]), (2, 4))
        matches[key].append(dict(matches[key][0], decision="other"))
        self.assertEqual(next(audit["audit"](entries, matches))["mode"], "unresolved")
        sections[0]["text"] = "Second sentence."
        self.assertTrue(all(row["mode"] == "unresolved" for row in audit["audit"](entries, matches)))


if __name__ == "__main__":
    unittest.main()

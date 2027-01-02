"""Check partial vocabulary updates with a synthetic prior register."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest


class Register(unittest.TestCase):
    def setUp(self):
        area = tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.folder = Path(area.name)
        (self.folder / "snapshot").write_text(json.dumps({
            "lake": {"type": "Lac", "title": "Lac Michigan"},
        }))
        self.base = dict(types={"lac": "lake", "cours d’eau": "watercourse"},
                         bindings={"0" * 64: "cours d’eau"}, titles={"1" * 64: "Old name"})

    def generate(self, base, title, translation="lake", ok=True):
        (self.folder / "base").write_text(json.dumps(base))
        (self.folder / "terms").write_text(f"lake\tlac\t{translation}\t{title}\n")
        result = subprocess.run(["php", Path(__file__).resolve().with_name("classify.php"),
                                 "snapshot", "terms", "base"], cwd=self.folder,
                                capture_output=True, timeout=15, text=True)
        if not ok:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Conflicting translation", result.stderr)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_partial_review_retains_others_and_repeats(self):
        updated = self.generate(self.base, "Lake Michigan")
        self.assertEqual(updated["types"], self.base["types"])
        self.assertEqual(updated["bindings"], self.base["bindings"])
        self.assertCountEqual(updated["titles"].values(), ["Old name", "Lake Michigan"])
        self.assertEqual(updated, self.generate(updated, "Lake Michigan"))
        self.assertEqual(self.generate(updated, "Lac Michigan"), self.base)

    def test_existing_meaning_cannot_change_silently(self):
        self.generate(self.base, "Lake Michigan", "pond", ok=False)


if __name__ == "__main__":
    unittest.main()

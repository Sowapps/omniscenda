"""Exercise active document checks on an isolated copy, outside Git."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[3]


class RegisterTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for directory in ("docs", "app", "tools", "scripts", "notes", "docker", "toolkit", "knowledges"):
            shutil.copytree(ROOT / directory, self.root / directory, symlinks=True,
                            ignore=shutil.ignore_patterns("vendor", "var", ".env*", "__pycache__", "node_modules"))
        for name in ("README.md", "AGENTS.md", "CLAUDE.md"):
            shutil.copyfile(ROOT / name, self.root / name)

    def verify(self, error=None):
        result = subprocess.run([sys.executable, "-IB", "tools/dev/docs.py", "check"],
                                cwd=self.root, capture_output=True, text=True)
        if error is None:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)

    def test_recovery_without_archives(self):
        for name in ("history", "handover"):
            shutil.rmtree(self.root / "notes" / name)
        subprocess.run([sys.executable, "-IB", "scripts/dev/agents/continuity.py"],
                       cwd=self.root, capture_output=True, check=True)

    def test_active_links_and_registers(self):
        self.verify()
        for name, old, new, error in (
            ("specifications/target/acquisition.md", "#draft-discovery", "#gone", "missing heading"),
            ("../notes/README.md", "#loss-of-private-state", "#missing", "missing heading"),
            ("project/requirements.md", "| F17 |", "| F18 |", "F17"),
            ("decisions/recovered.md", "D29 |", "D30 |", "D29"),
            ("specifications/current/reader.md", "# Reading", "[test](unknown.md)\n# Reading", "unknown.md"),
        ):
            with self.subTest(name=name):
                page = self.root / "docs" / name
                original = page.read_text()
                self.assertIn(old, original)
                page.write_text(original.replace(old, new, 1))
                self.verify(error)
                page.write_text(original)


if __name__ == "__main__":
    unittest.main()

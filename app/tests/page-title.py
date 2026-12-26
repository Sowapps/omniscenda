"""The title of a source is the title of its page, never the name of an icon drawn in it."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
from discovery import _Page


class Titles(unittest.TestCase):
    def test_the_page_names_itself(self):
        icon = "<svg><title>Lock</title><path/></svg>"
        for html, title in (
            (f"<head><title>Statue facts</title></head><body>{icon}<main><h1>Facts</h1><p>Text.</p></main>", "Statue facts"),
            (f"<body>{icon}<main><h1>Facts</h1><p>Text.</p></main>", ""),
            (f"{icon}<title>Late title</title><h1>Facts</h1>", "Late title"),
            ("<title>First</title><title>Second</title><h1>Facts</h1>", "First"),
            ("<title> </title><title>Second</title><h1>Facts</h1>", "Second"),
        ):
            with self.subTest(html=html):
                page = _Page(html, "")
                self.assertEqual((page.title, page.first_heading), (title, "Facts"))
        self.assertEqual([p[2] for p in _Page(f"<main><p>Before {icon} after.</p></main>", "").paragraphs][:1], ["Before after."])


if __name__ == "__main__":
    unittest.main()

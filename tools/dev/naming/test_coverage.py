"""Small synthetic checks for the coverage report's offline CLI."""

from html.parser import HTMLParser
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest


COMMAND = Path(__file__).with_name("coverage.py").resolve()
OBSERVED = 1_767_308_400


def row(key, reason="clear", verified=False, **fields):
    return {
        "id": "internal-record-" + key,
        "title": key.capitalize(),
        "fr": key + "-fr",
        "en": key + "-en",
        "reason": reason,
        "verified": verified,
        **fields,
    }


class ReportParser(HTMLParser):
    def __init__(self, report):
        super().__init__()
        self.tags = []
        self.feed(report)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def with_tag(self, tag):
        return [attrs for name, attrs in self.tags if name == tag]


class CoverageTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.input = self.directory / "private-input.json"
        self.base = self.directory / "frozen.json"
        self.output = self.directory / "coverage.html"

    def snapshot(self, rows, edition="Mesure initiale", observed=OBSERVED):
        self.input.write_text(json.dumps({
            "edition": edition,
            "observed": observed,
            "rows": rows,
        }), encoding="utf-8")

    def command(self, *args, source=None, base=None, output=None):
        return [
            sys.executable, "-IB", str(COMMAND), str(source or self.input),
            str(base or self.base), str(output or self.output), *args,
        ]

    def run_report(self, *args, success=True, **paths):
        result = subprocess.run(
            self.command(*args, **paths), capture_output=True, text=True, timeout=5,
            umask=0o077,
        )
        self.assertEqual(result.returncode, 0 if success else 1, result.stderr)
        self.assertNotIn(str(self.directory), result.stderr)
        return result

    def test_freeze_once_and_refresh_without_changing_sources(self):
        self.snapshot([row("first", verified=True)])
        original = self.input.read_bytes()
        self.run_report("--init")
        first_report = self.output.read_bytes()
        for path in (self.base, self.output):
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600 if path == self.base else 0o644)
        self.assertEqual(self.base.read_bytes(), original)
        self.assertEqual(self.input.read_bytes(), original)

        self.snapshot([row("second")], edition="Nouvelle mesure")
        current = self.input.read_bytes()
        result = self.run_report("--init", success=False)
        self.assertIn("already exists", result.stderr)
        self.assertEqual(self.output.read_bytes(), first_report)
        self.run_report()
        self.assertEqual(self.base.read_bytes(), original)
        self.assertEqual(self.input.read_bytes(), current)
        self.assertNotEqual(self.output.read_bytes(), first_report)
        self.assertEqual(stat.S_IMODE(self.output.stat().st_mode), 0o644)
        self.assertEqual(set(self.directory.iterdir()), {self.input, self.base, self.output})

    def test_later_review_loss_and_two_language_alerts(self):
        self.snapshot([row("mixed")])
        self.run_report("--init")
        for reasons in [["unknown-type", "length"], ["length", "unknown-type"]]:
            self.snapshot([row("mixed", reasons[0], previouslyVerified=True, languages=reasons)])
            self.run_report()
            report = self.output.read_text()
            self.assertIn("row.dataset.causes.split(' ').includes(cause.value)", report)
            self.assertIn('data-causes="length unknown-type"', report)
            self.assertIn("Vérification perdue", report)
            self.assertIn("Longueur (1)", report)
            self.assertIn("Type inconnu (1)", report)

    def test_fixed_denominator_and_reasons(self):
        baseline = [
            row("confirmed", verified=True),
            row("flagged", "unregistered-type", verified=True),
            row("missing", verified=True),
            row("changed", verified=True),
            row("lost-review", verified=True),
            row("lost-stability"),
            row("pending", "length"),
        ]
        self.snapshot(baseline)
        self.run_report("--init")
        self.snapshot([
            baseline[0], baseline[1], row("changed", verified=True, en="changed-new"),
            row("lost-review"), row("lost-stability", "conflict", verified=True),
            row("pending", "length"), row("new-unresolved", "unknown-type"),
            row("new-verified", verified=True),
        ], edition="Nouvelle mesure", observed=OBSERVED + 60)
        self.run_report()
        report = self.output.read_text(encoding="utf-8")
        for label, count in (
            ("Sans alerte", 3), ("Stables avec alerte", 1), ("À corriger", 2), ("Vérifiées", 2), ("Absences", 1), ("Régressions à examiner", 2)
        ):
            self.assertIn(f"{label} <strong>{count} / 7", report)
        self.assertIn("Ajouts <strong>2</strong>1 stables · 1 vérifiées", report)
        self.assertIn("Derniers slugs observés", report)
        self.assertNotIn("changed-en", report)
        self.assertNotIn("missing-en", report)
        self.assertIn("changed-new", report)
        self.assertIn("Stabilité perdue", report)
        self.assertIn("Vérification perdue", report)
        self.assertIn("Comparer à la référence", report)
        self.assertIn("Retrouver la fiche", report)
        parsed = ReportParser(report)
        cards = [attrs for attrs in parsed.with_tag("li") if attrs.get("class") == "record"]
        self.assertEqual(len(cards), 9)
        self.assertEqual(sum(card["data-regression"] == "true" for card in cards), 2)
        self.assertEqual(sum(card["data-scope"] == "absent" for card in cards), 1)
        self.assertEqual(sum(card["data-scope"] == "arrival" for card in cards), 2)
        options = {attrs["value"] for attrs in parsed.with_tag("option")}
        self.assertTrue({"clear", "unknown-type", "unregistered-type", "length", "conflict", "absent"} <= options)

    def test_empty_reference_and_missing_bilingual_measurement(self):
        self.snapshot([])
        self.run_report("--init")
        self.snapshot([row("incomplete", verified=True, fr="")])
        self.run_report()
        report = self.output.read_text(encoding="utf-8")
        self.assertIn("Vérifiées <strong>0 / 0</strong>", report)
        self.assertIn("Ajouts <strong>1</strong>0 stables · 0 vérifiées", report)
        self.assertIn('data-cause="missing-slug"', report)

    def test_public_html_is_escaped_standalone_and_dated(self):
        self.snapshot([
            row("with-private-metadata", "/private/unpublished", title='<img src="local">',
                fr="</script>&", en="émoji-🪶"),
        ], edition="<b>édition</b>")
        self.run_report("--init")
        report = self.output.read_text(encoding="utf-8")
        parsed = ReportParser(report)
        self.assertEqual(len(parsed.with_tag("script")), 1)
        self.assertFalse(any("src" in attrs or "href" in attrs for _, attrs in parsed.tags))
        self.assertIn("&lt;img src=&quot;local&quot;&gt;", report)
        self.assertIn("&lt;/script&gt;&amp;", report)
        self.assertIn("&lt;b&gt;édition&lt;/b&gt;", report)
        self.assertIn("émoji-🪶", report)
        self.assertIn('data-cause="other"', report)
        for private in ("internal-record-", "/private/unpublished", self.input.name, str(self.directory)):
            self.assertNotIn(private, report)
        notice = next(attrs for attrs in parsed.with_tag("p") if attrs.get("id") == "freshness")
        self.assertEqual(notice["data-expires"], str((OBSERVED + 600) * 1000))
        self.assertEqual(notice["data-stale"], "true")
        self.assertEqual(parsed.with_tag("time")[0]["datetime"], "2026-01-01T23:00:00+00:00")
        self.assertIn("02/01/2026 à 00:00:00", report)
        self.assertIn("setInterval(checkFreshness, 1000)", report)
        self.assertIn("setTimeout(() => location.reload(), 60000)", report)

    def test_invalid_inputs_do_not_replace_existing_files(self):
        self.snapshot([row("valid")])
        self.run_report(success=False)
        self.assertFalse(self.base.exists())
        self.run_report("--init")
        original_base = self.base.read_bytes()
        original_report = self.output.read_bytes()
        for record in ([row("duplicate")] * 2, [row("wrong-type", verified=1)]):
            with self.subTest(record=record):
                self.snapshot(record)
                self.run_report(success=False)
        self.snapshot([], observed=float("nan"))
        self.run_report(success=False)
        self.input.write_bytes(b'{"edition":"x","edition":"y","observed":0,"rows":[]}')
        self.run_report(success=False)
        self.assertEqual(self.base.read_bytes(), original_base)
        self.assertEqual(self.output.read_bytes(), original_report)
        self.input.write_bytes(original_base)
        self.base.write_bytes(b"truncated")
        self.run_report(success=False)
        self.assertEqual(self.base.read_bytes(), b"truncated")
        self.assertEqual(self.output.read_bytes(), original_report)

    def test_links_and_nonregular_paths_are_refused(self):
        self.snapshot([row("valid")])
        original = self.input.read_bytes()
        alias = self.directory / "link"
        alias.symlink_to(self.input)
        for paths in ({"source": alias}, {"base": alias}, {"output": alias}):
            with self.subTest(paths=paths):
                self.run_report("--init", success=False, **paths)
                self.assertFalse(self.base.exists())
                self.assertFalse(self.output.exists())
                self.assertTrue(alias.is_symlink())
                self.assertEqual(self.input.read_bytes(), original)
        alias.unlink()
        alias.symlink_to(self.output)
        self.run_report("--init", success=False, output=alias)
        self.assertTrue(alias.is_symlink())
        alias.unlink()
        alias.symlink_to(self.directory, target_is_directory=True)
        self.run_report("--init", success=False, output=alias / self.output.name)
        fifo = self.directory / "fifo"
        os.mkfifo(fifo)
        self.run_report("--init", success=False, source=fifo)
        self.assertFalse(self.base.exists())
        self.assertFalse(self.output.exists())

    def test_source_and_destination_aliases_do_not_overwrite_observations(self):
        self.snapshot([row("valid")])
        original = self.input.read_bytes()
        subdirectory = self.directory / "subdirectory"
        subdirectory.mkdir()
        self.run_report("--init", success=False, output=subdirectory / ".." / self.input.name)
        os.link(self.input, self.output)
        self.run_report("--init", success=False)
        self.output.unlink()
        self.run_report("--init")
        self.run_report(success=False, output=self.base)
        self.assertEqual(self.input.read_bytes(), original)
        self.assertEqual(self.base.read_bytes(), original)

    def test_concurrent_initialization_has_one_winner(self):
        self.snapshot([row("first")])
        other = self.directory / "other.json"
        self.snapshot([row("second")])
        self.input.replace(other)
        self.snapshot([row("first")])

        with subprocess.Popen(self.command("--init"), stdout=subprocess.PIPE, stderr=subprocess.PIPE) as first:
            second = subprocess.run(
                self.command("--init", source=other), capture_output=True, timeout=5,
            )
            first.communicate(timeout=5)
        self.assertEqual(sorted([first.returncode, second.returncode]), [0, 1])
        winner = self.input if first.returncode == 0 else other
        self.assertEqual(self.base.read_bytes(), winner.read_bytes())
        self.assertIn("First" if first.returncode == 0 else "Second", self.output.read_text(encoding="utf-8"))
        self.assertFalse(list(self.directory.glob(".coverage-*.tmp")))


if __name__ == "__main__":
    unittest.main()

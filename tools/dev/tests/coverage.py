"""Regression checks for offline catalogue coverage."""
from copy import deepcopy
import json
from pathlib import Path
import runpy
import tempfile
import unittest

TOOL = runpy.run_path(str(Path(__file__).resolve().parents[1] / "coverage.py"))
DATA = TOOL["DATA"]


class CoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rows = runpy.run_path(str(TOOL["APP"] / "bin" / "catalogue-requests.py"))["requests"]()
        cls.requests = {key: tuple(row["body"]["text"].split(" : ", 1)) for key, row in rows.items()}
        cls.articles = TOOL["load_articles"](DATA / "knowledges")
        cls.original = TOOL["parse_json"]((DATA / "coverage.json").read_bytes())

    def setUp(self):
        self.inventory = deepcopy(self.original)
        self.entry = next(e for e in self.inventory["entries"] if e["requestKey"] == "computing.formats.03")

    def check(self, requests=None, articles=None):
        return TOOL["check"](self.inventory, self.requests if requests is None else requests,
                             self.articles if articles is None else articles)

    def test_native_campaign(self):
        names = {e["requestKey"]: e for e in self.inventory["entries"]}
        for group in ("geometry", "statistics"):
            for number in range(1, 11):
                entry = names[f"math.{group}.{number:02}"]
                self.assertEqual(entry["status"], "covered")
                self.assertFalse(entry["gaps"])
        self.assertGreaterEqual(self.check()["requestsReviewed"], 54)

    def test_initial_review(self):
        initial_keys = {
            "computing.formats.03", "heritage.mobility.05", "heritage.mobility.07",
            "heritage.structures.01", "history.primary.04", "places.rivers.06",
            "space.solar.01", "space.solar.04", "space.solar.08", "space.solar.10",
        }
        self.check()
        self.inventory["entries"] = [
            entry for entry in self.inventory["entries"] if entry["requestKey"] in initial_keys
        ]
        for entry in self.inventory["entries"]:
            self.assertGreaterEqual(entry["articleRevision"], 2)
            anchors = {a for part in entry["covered"] for a in part["anchors"]}
            self.assertTrue({"sections/sec-3", "sections/sec-4"} <= anchors)
        self.assertEqual(self.check()["matchCounts"], {"literal": 9, "reviewed": 1})
        self.assertEqual(self.check()["statusCounts"], {"covered": 10, "partial": 0, "uncovered": 0})

    def test_unaddressable_section_does_not_invalidate_lead(self):
        key = self.entry["articleId"]
        article, digest = self.articles[key]
        changed = {**article, "sections": [{"heading": "No stable ID", "refs": article["leadRefs"]}]}
        articles = {**self.articles, key: (changed, digest)}
        self.entry["covered"] = [{"portion": "Supported by the introduction.", "anchors": ["lead"]}]
        self.check(articles=articles)
        self.entry["covered"][0]["anchors"] = ["sections/sec-1"]
        with self.assertRaisesRegex(ValueError, "unknown passage anchor"):
            self.check(articles=articles)

    def test_duplicate_keys(self):
        self.inventory["entries"].append(deepcopy(self.entry))
        with self.assertRaisesRegex(ValueError, "duplicate coverage request key"):
            self.check()
        with self.assertRaisesRegex(ValueError, "duplicate JSON member"):
            TOOL["parse_json"](b'{"schemaVersion": 1, "schemaVersion": 1}')
        with tempfile.TemporaryDirectory(dir="/tmp") as directory:
            path = Path(directory)
            for name in ("a.json", "b.json"):
                (path / name).write_bytes(b'{"article":{"id":"subject"}}')
            with self.assertRaisesRegex(ValueError, "duplicate current article ID"):
                TOOL["load_articles"](path)

    def test_invalid_statuses_and_anchors(self):
        self.entry["gaps"] = ["Example of an unresolved detail."]
        for status in ("complete", "covered", "uncovered"):
            with self.subTest(status=status), self.assertRaisesRegex(ValueError, "status"):
                self.entry["status"] = status
                self.check()
        self.entry["status"] = "partial"
        self.entry["covered"][0]["anchors"] = ["sections/missing"]
        with self.assertRaisesRegex(ValueError, "unknown passage anchor"):
            self.check()

    def test_status_covered_and_unresolved_citation(self):
        self.entry["gaps"] = []
        self.entry["status"] = "covered"
        self.assertGreaterEqual(self.check()["statusCounts"]["covered"], 1)
        article_id = self.entry["articleId"]
        article, _ = self.articles[article_id]
        with tempfile.TemporaryDirectory(dir="/tmp") as directory:
            path = Path(directory) / "article.json"
            path.write_text(json.dumps({"article": {**article, "leadRefs": ["missing"]}}),
                            encoding="utf-8")
            changed = TOOL["load_articles"](path.parent)
            self.entry["articleSha256"] = changed[article_id][1]
            with self.assertRaisesRegex(ValueError, "missing or unresolved citations for lead"):
                self.check(articles={**self.articles, **changed})

    def test_stale_request(self):
        requests = self.requests.copy()
        key = self.entry["requestKey"]
        subject, question = requests[key]
        for modified in ((subject + " changed", question), (subject, question + " changed")):
            with self.subTest(modified=modified), self.assertRaisesRegex(ValueError, "stale request"):
                requests[key] = modified
                self.check(requests=requests)

    def test_stale_article(self):
        article_id = self.entry["articleId"]
        article, digest = self.articles[article_id]
        for change, expected in (
            (({**article, "revision": article["revision"] + 1}, digest), "stale article revision"),
            ((article, "0" * 64), "stale article file digest"),
            (({**article, "published": False}, digest), "article unavailable"),
        ):
            with self.subTest(expected=expected), self.assertRaisesRegex(ValueError, expected):
                self.check(articles={**self.articles, article_id: change})
        articles = self.articles.copy()
        del articles[article_id]
        with self.assertRaisesRegex(ValueError, "ID missing"):
            self.check(articles=articles)

    def test_ambiguous_literal_match(self):
        entry = next(entry for entry in self.inventory["entries"] if entry["match"]["kind"] == "literal")
        article, digest = self.articles[entry["articleId"]]
        articles = {**self.articles, "namesake": ({**article, "id": "namesake"}, digest)}
        with self.assertRaisesRegex(ValueError, "literal title match missing or ambiguous"):
            self.check(articles=articles)

    def test_twenty_four_more_subjects(self):
        requests, articles = self.requests.copy(), self.articles.copy()
        total = len(self.inventory["entries"])
        template, digest = self.articles[self.entry["articleId"]]
        for number in range(24):
            key, article_id, title = f"fixture.subject.{number}", f"fixture-{number}", f"Fixture {number}"
            requests[key] = title, self.entry["questionFr"]
            articles[article_id] = ({**template, "id": article_id, "title": title}, digest)
            self.inventory["entries"].append({
                **self.entry, "requestKey": key, "subjectFr": title, "articleId": article_id,
                "articleTitle": title, "match": {"kind": "literal"},
            })
        self.assertEqual(self.check(requests, articles)["requestsReviewed"], total + 24)


if __name__ == "__main__":
    unittest.main()

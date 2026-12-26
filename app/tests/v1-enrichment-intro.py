"""Verify the stored campaign option and readable editions without external services."""

from pathlib import Path
import runpy
import sys
import tempfile
import unittest

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "bin"))

from v1_api import CONTRACTS
from v1_core import Context, Problem, connect, digest
from v1_drafts import handle
from v1_legacy import presentation
from v1_public import append_enrichment, project, public_editions, research_url


ARTICLE = "article-" + "0" * 24
BASE = {"id": ARTICLE, "revision": 1}
ACTOR = {"id": "author", "controller": "author", "kind": "human"}
URL = "https://archive.example.org/passage?a=1&b=2#note"
OFFLINE = "https://127.0.0.1/source — page 7"


class IntroductionTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.db = connect(self.home)
        self.addCleanup(self.db.close)
        self.ctx = Context(self.db, self.home, ACTOR, "P03")
        for key, locator in (("original", URL), ("intro", URL), ("section", "p. 10"),
                             ("context", "https://archive.example.org/background"),
                             ("upstream", "https://archive.example.org/upstream"),
                             ("compound", OFFLINE)):
            self.ctx.save("evidence", key, {
                "source": key, "edition": "1", "locator": locator, "custody": "retained",
                "digest": digest(key), "origin": "fixture",
                "upstream": ["upstream"] if key == "intro" else [],
                "authenticated": True, "authenticatedByController": "verifier",
                "rights": dict.fromkeys(("cite", "display", "retain", "redistribute"), True),
            })

    def input(self):
        return {
            "type": "correction", "base": BASE, "locale": "en", "statement": "Further explanation.",
            "claims": [
                {"id": "first", "text": "Further explanation.", "evidence": ["intro", "context"]},
                {"id": "second", "text": "A separate section.", "heading": "Details",
                 "evidence": ["section", "compound"]},
            ],
        }

    def draft(self, enabled):
        self.ctx.campaign_result = "result-fixture"
        self.ctx.enrichment_target = BASE
        self.ctx.extend_intro = enabled
        return handle(self.ctx, self.input())

    def accepted(self, draft):
        """Store an already approved review and proposal for the projection tests."""
        findings = {}
        for claim in draft["claims"]:
            findings[claim["id"]] = {
                "verdict": "supported", "evidence": [key for key in claim["evidence"] if key != "context"],
            }
        name = "decision-" + draft["id"]
        review = self.ctx.save("review", "review-" + draft["id"], {"assessment": {"findings": findings}})
        self.ctx.save("decision", name, {
            "reviewId": review["id"], "reviewRevision": review["revision"],
            "authority": {"kind": "human", "founder": True}, "subjectRevision": draft["revision"],
        })
        return self.ctx.save("proposal", draft["id"], dict(draft, status="approved", decisionId=name),
                             draft["revision"])

    def article(self, proposal, expected=0):
        return self.ctx.save("article", ARTICLE, {
            "proposal": proposal["id"], "proposalRevision": proposal["revision"], "status": "visible",
        }, expected)

    def incumbent(self):
        return self.article(self.accepted(handle(self.ctx, {
            "statement": "Original introduction.", "locale": "en",
            "claims": [
                {"id": "lead", "text": "Original introduction.", "evidence": ["original"]},
                {"id": "section", "heading": "Background", "text": "Original section.", "evidence": ["original"]},
            ],
        })))

    def source_id(self, evidence):
        return "source-" + digest([self.ctx.domain, evidence])[:24]

    def test_only_the_internal_campaign_p03_can_set_the_option(self):
        data = self.input()
        for injection in ("extendIntro", "extend_intro"):
            with self.subTest(injection=injection):
                injected = dict(data, **{injection: True})
                with self.assertRaisesRegex(Problem, "Unexpected input field"):
                    CONTRACTS.check_and_bind({"op": "P03"}, injected)
                self.assertNotIn("extendIntro", handle(self.ctx, injected))
        self.ctx.extend_intro = True
        self.assertNotIn("extendIntro", handle(self.ctx, data))
        self.ctx.enrichment_target = BASE
        self.assertNotIn("extendIntro", handle(self.ctx, data))
        self.assertNotIn("extendIntro", self.draft(1))
        draft = self.draft(True)
        self.assertIs(draft["extendIntro"], True)
        self.ctx.extend_intro = False
        ref = {"id": draft["id"], "revision": draft["revision"]}
        self.ctx.op = "P06"
        with self.assertRaisesRegex(Problem, "Recommission campaign material"):
            handle(self.ctx, dict(ref, reason="Switch modes", replacement=dict(data, extendIntro=False)))
        self.ctx.op = "P07"
        checked = handle(self.ctx, ref)
        self.ctx.op = "P08"
        submitted = handle(self.ctx, dict(ref, checkId=checked["checkId"]))
        self.assertTrue(submitted["submitted"])
        self.assertIs(self.ctx.get("proposal", draft["id"])["extendIntro"], True)

    def test_native_extension_keeps_prior_edition_and_separate_citations(self):
        incumbent = self.incumbent()
        original = project(self.ctx, incumbent)
        updated = self.article(self.accepted(self.draft(True)), 1)
        visible = project(self.ctx, updated)
        self.assertEqual(visible["lead"], "Original introduction. Further explanation.")
        self.assertEqual(visible["leadRefs"], original["leadRefs"]
                         + [self.source_id("intro"), self.source_id("context")])
        self.assertEqual(visible["sections"], [*original["sections"], {
            "heading": "Details", "text": "A separate section.",
            "refs": [self.source_id("section"), self.source_id("compound")],
        }])
        sources = {source["id"]: source for source in visible["sources"]}
        self.assertEqual([source["id"] for source in visible["sources"][:1]], original["leadRefs"])
        self.assertEqual(sources[self.source_id("intro")]["url"], URL)
        self.assertEqual(sources[self.source_id("intro")]["locator"], URL)
        for key in ("original", "context", "upstream", "section", "compound"):
            self.assertEqual(sources[self.source_id(key)]["url"], "")
        self.assertEqual(sources[self.source_id("compound")]["locator"], f"({OFFLINE})")
        editions = public_editions(self.ctx, updated, visible)
        self.assertEqual(editions["versions"], [original])
        self.assertEqual([event["revision"] for event in editions["history"]], [1, 2])
        self.assertNotIn("extendIntro", visible)
        self.assertEqual(editions["article"], visible)
        self.assertEqual([row["id"] for row in [*editions["versions"], editions["article"]]], [ARTICLE, ARTICLE])

        # Render the actual Python bibliography with the PHP wiki citation renderer.
        overlay = runpy.run_path(str(Path(__file__).with_name("v1-overlay-citations.py")))["OverlayCitationsTest"]()
        overlay.setUp()
        overlay.base = original
        delta = presentation(self.ctx, {
            "origin": {"revision": 1}, "revision": 1, "status": "corrected",
            "display": dict(updated, enrichment=True), "decision": self.ctx.get("proposal", updated["proposal"])["decisionId"],
            "updated": updated["updated"],
        })
        self.assertIs(delta["extendIntro"], True)
        overlay.correction = delta["article"]
        php = overlay.page(enrichment=True, extend_intro=delta["extendIntro"], inspect=True)
        self.assertEqual(php["head"], visible)
        self.assertEqual(php["versions"], [original])
        self.assertIn('href="https://archive.example.org/passage?a=1&amp;b=2#note"', php["html"])
        self.assertNotIn('href="https://127.0.0.1/source"', php["html"])

        self.ctx.enrichment_target = None
        relation = handle(self.ctx, {
            "type": "relation", "target": dict(BASE, revision=2), "locale": "en",
            "statement": "A later relationship.", "sources": ["intro"],
        })
        relation = self.ctx.save("proposal", relation["id"], dict(relation, relations=[
            {"target": "other", "kind": "part_of", "label": "Part of", "refs": ["intro"]},
        ]), relation["revision"])
        later = project(self.ctx, self.article(self.accepted(relation), 2))
        self.assertEqual(later["lead"], visible["lead"])
        self.assertEqual(later["sources"], visible["sources"])
        self.assertEqual(later["relations"][0]["refs"], [self.source_id("intro")])

        item = self.ctx.get("evidence", "intro")
        self.ctx.save("evidence", "intro", dict(item, rights=dict(item["rights"], display=False)), item["revision"])
        self.assertIsNone(project(self.ctx, updated))
        self.assertEqual(project(self.ctx, incumbent), original)

    def test_legacy_proposal_without_option_keeps_the_section_only_contract(self):
        incumbent = self.incumbent()
        original = project(self.ctx, incumbent)
        draft = self.draft(False)
        self.assertNotIn("extendIntro", draft)
        updated = self.article(self.accepted(draft), 1)
        visible = project(self.ctx, updated)
        self.assertEqual(visible["lead"], original["lead"])
        self.assertEqual(visible["leadRefs"], original["leadRefs"])
        self.assertEqual(visible["sections"][-1], {
            "heading": "Details", "text": "Further explanation.\n\nA separate section.",
            "refs": [self.source_id(key) for key in ("intro", "context", "section", "compound")],
        })
        self.assertTrue(all(not source["url"] for source in visible["sources"]))

    def test_a_url_without_independent_verification_stays_offline(self):
        self.incumbent()
        item = self.ctx.get("evidence", "intro")
        del item["authenticatedByController"]
        self.ctx.save("evidence", "intro", item, item["revision"])
        visible = project(self.ctx, self.article(self.accepted(self.draft(True)), 1))
        source = next(source for source in visible["sources"] if source["id"] == self.source_id("intro"))
        self.assertIn(source["id"], visible["leadRefs"])
        self.assertEqual(source["locator"], URL)
        self.assertEqual(source["url"], "")

    def test_append_refuses_duplicates_and_composition_and_can_reuse_a_source(self):
        original = project(self.ctx, self.incumbent())
        source = original["sources"][0]
        source_id = source["id"]
        delta = dict(original, lead=" ORIGINAL  introduction. ", leadRefs=[source_id], sections=[])
        self.assertFalse(append_enrichment(original, delta))
        self.assertFalse(append_enrichment(dict(original, _composition={}), dict(delta, lead="Addendum.")))
        delta = dict(delta, lead="Addendum.", sources=[dict(source, url=URL)])
        self.assertTrue(append_enrichment(original, delta))
        self.assertEqual(original["leadRefs"], [source_id])
        self.assertEqual(original["sources"], [source])
        self.assertFalse(append_enrichment(original, delta))

    def test_url_syntax_rejects_local_hosts_credentials_and_injection(self):
        for valid in (URL, "https://example.org", "https://www.example.org:443/a%20b", "https://en.wikipedia.org/wiki/Hubble%27s_law"):
            self.assertEqual(research_url(valid), valid)
        for invalid in (
            "", "p. 7", OFFLINE, "http://example.org/a", "//example.org",
            "https://name:password@example.org/", "https://name@example.org",
            "https://example.org@127.0.0.1", "https://example.org:8443/path",
            "https://127.0.0.1/path", "https://127.1", "https://0x7f.0x1/",
            "https://[::1]/", "https://2130706433/", "https://localhost/",
            "https://app.localhost", "https://box.internal", "https://box.local",
            "https://example.org./", "https://example.org\\@bad.org", "https://example..org",
            "https://example.org/a%0d%0aHeader:value", "https://example.org/a%ZZ",
            "https://example.org/%5c%22", "https://example.org/a%2522", "https://example.org/a\n",
            'https://example.org/a"onclick="attack', "https://example.org/ — p. 7",
        ):
            with self.subTest(invalid=invalid):
                self.assertEqual(research_url(invalid), "")

    def test_a_written_edition_links_the_same_sources_as_the_approved_one(self):
        import json
        import subprocess
        urls = [f"https://example.org/a%{code:02x}b" for code in range(256)] + [
            "https://example.org/a%ZZ", "https://example.org/a%2", "https://example.org/a b", "http://example.org/a", "https://localhost/a", "https://127.0.0.1/a",
            "https://0x7f.0x1/", "https://[::1]/", "https://name@example.org/", "https://example.org:443/a", "https://example.org:8443/a", "https://example.org./",
            "https://example..org", "https://-a.org/", "https://a-.org/", "https://app.localhost", "https://box.internal/a", "https://example.org/a#b", "https://example.org/a#b#c",
            "https://example.org", "https://example.org?q=1", "https://example.org/é", "https://example.org/a'b", "https://EXAMPLE.org/A_(b)", "https://" + "a" * 64 + ".org/",
            "https://" + "a." * 130 + "org/", "https://example.org/a\n", "p. 7", ""]
        script = r"""require $argv[1] . '/vendor/autoload.php'; $rows = array_map(static fn($u) => ['url'=>'', 'locator'=>$u], json_decode(stream_get_contents(STDIN), true));
            $row = (new ReflectionMethod(App\PrivateV1\BundledKnowledge::class, 'withUrls'))->invoke(null, ['sources'=>$rows]); echo json_encode(array_column($row['sources'], 'url'));"""
        shown = json.loads(subprocess.run(["php", "-r", script, str(Path(__file__).resolve().parents[1])], input=json.dumps(urls),
                                          capture_output=True, text=True, check=True, timeout=30).stdout)
        for url, linked in zip(urls, shown, strict=True):
            self.assertEqual(linked, research_url(url), url)


if __name__ == "__main__":
    unittest.main()

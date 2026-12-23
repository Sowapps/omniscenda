"""Exercise the legacy overlay and composed reader with synthetic projections."""

import json
from pathlib import Path
import subprocess
import unittest


APP = Path(__file__).resolve().parents[1]
PHP = r"""
require $argv[1] . '/vendor/autoload.php';
[$base, $correction, $enrichment, $bundled, $hold, $lang] = json_decode(stream_get_contents(STDIN), true, 512, JSON_THROW_ON_ERROR);
$id = $base['id'];
$state = ['catalog'=>[$id=>$base], 'history'=>[]];
$bundle = [];
if ($bundled) {
    foreach (App\PrivateV1\BundledKnowledge::read() as $id => $entry) {
        if (isset($entry['illustration'])) {
            $bundle[$id] = $entry;
            break;
        }
    }
    $state = ['catalog'=>['omniscenda'=>array_replace($base, ['id'=>'omniscenda', 'slug'=>'omniscenda'])]];
    $correction['id'] = $id;
    $correction['lang'] = $entry['article']['lang'];
    $correction['revision'] = $entry['article']['revision'] + 1;
    if ($hold) {
        $state['mediaHolds'][$entry['illustration']['asset']] = true;
    }
}
$incumbent = App\PrivateV1\BundledKnowledge::includeIn($state, ['bundle'=>$bundle]);
$origin = App\PrivateV1\ArticleOverlay::origin($incumbent, $id);
$overlay = ['origin'=>$origin, 'versions'=>[], 'current'=>[
    'mode'=>'corrected', 'revision'=>$correction['revision'], 'article'=>$correction,
    'at'=>'2026-12-22T00:00:00+00:00', 'enrichment'=>$enrichment,
]];
$merged = App\PrivateV1\Application::merge($state, ['bundle'=>$bundle, 'legacyOverlays'=>[$id=>$overlay]]);
$page = App\PrivateV1\PageLibrary::build($merged, $lang, false)['pages'][$id] ?? null;
echo json_encode($page, JSON_THROW_ON_ERROR);
"""


class OverlayCitationsTest(unittest.TestCase):
    def setUp(self):
        policy = {"read": True, "reference": True, "export": True, "quote": False,
                  "attribution": "Synthetic archive", "revoked": False}

        def source(key):
            return {"id": key, "title": f"Synthetic {key}", "locator": "p. 7",
                    "url": "", "policy": policy}

        self.base = {
            "id": "old-station", "slug": "old-station", "title": "Old station",
            "lead": "Original introduction.", "leadRefs": ["original"],
            "type": "Building", "lang": "en", "kind": "subject", "allowed": True,
            "published": True, "revision": 7, "policy": policy, "facts": [],
            "sections": [], "relations": [], "sources": [source("original")],
        }
        self.correction = dict(
            self.base, revision=8, lead="Corrected introduction.", leadRefs=["intro"],
            sections=[{"id": "history", "heading": "History", "text": "Corrected section.",
                       "refs": ["section"]}],
            sources=[source("intro"), source("section")],
        )

    def page(self, *, enrichment=False, bundled=False, hold=False, lang="en"):
        result = subprocess.run(
            ["php", "-d", "display_errors=stderr", "-r", PHP, str(APP)], check=True,
            text=True, encoding="utf-8", capture_output=True,
            input=json.dumps([self.base, self.correction, enrichment, bundled, hold, lang]),
        )
        self.assertEqual(result.stderr, "")
        return json.loads(result.stdout)

    def test_corrected_fields_keep_distinct_citations(self):
        page = self.page()
        self.assertEqual(page["revision"], 8)
        introduction, sections = page["body"]
        self.assertEqual(introduction["text"], "Corrected introduction.")
        self.assertEqual(introduction["refs"], ["old-station:8:intro"])
        section, = sections["children"]
        paragraph, = section["children"]
        self.assertEqual(paragraph["text"], "Corrected section.")
        self.assertEqual(paragraph["refs"], ["old-station:8:section"])

    def test_invalid_lead_references_hide_the_overlay(self):
        for refs in ([], ["intro", "intro"], ["intro", "unknown"], ["original"], [1], None, "intro"):
            with self.subTest(refs=refs):
                self.correction["leadRefs"] = refs
                self.assertIsNone(self.page())

    def test_older_projection_without_lead_refs_keeps_its_bibliography(self):
        del self.correction["leadRefs"]
        introduction = self.page()["body"][0]
        self.assertEqual(introduction["refs"], ["old-station:8:intro", "old-station:8:section"])

    def test_enrichment_preserves_implicit_lead_refs_and_translated_fields(self):
        del self.base["leadRefs"]
        self.base["sections"] = [{"id": "old", "heading": "Original heading", "text": "Original section",
                                  "refs": ["original"]}]
        self.base["variants"] = {"lead": [{"lang": "fr", "text": "Introduction historique",
                                           "reviewed": True, "revision": 7}]}
        page = self.page(enrichment=True, lang="fr")
        introduction, sections = page["body"]
        self.assertEqual(introduction["text"], "Introduction historique")
        self.assertEqual(introduction["refs"], ["old-station:8:original"])
        self.assertEqual([part["heading"] for part in sections["children"]], ["Original heading", "History"])
        self.assertEqual(sections["children"][1]["children"][0]["refs"], ["old-station:8:section"])

    def test_enrichment_refuses_source_and_section_collisions(self):
        self.base["sections"] = [{"id": "history", "heading": "Old heading", "text": "Old section",
                                  "refs": ["original"]}]
        self.assertIsNone(self.page(enrichment=True))
        self.base["sections"] = []
        self.correction["sources"][0]["id"] = "original"
        self.assertIsNone(self.page(enrichment=True))

    def test_enrichment_refuses_to_drop_an_uncited_section(self):
        self.correction["sections"][0]["refs"] = ["unknown"]
        self.assertIsNone(self.page(enrichment=True))

    def test_bundled_illustration_remains_visible_under_current_media_holds(self):
        page = self.page(enrichment=True, bundled=True)
        self.assertIn("bundled-illustration", {node["key"] for node in page["body"]})
        held = self.page(enrichment=True, bundled=True, hold=True)
        self.assertNotIn("bundled-illustration", {node["key"] for node in held["body"]})
        self.assertEqual(held["technical"]["sections"], page["technical"]["sections"])


if __name__ == "__main__":
    unittest.main()

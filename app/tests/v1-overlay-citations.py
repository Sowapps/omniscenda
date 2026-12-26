"""Exercise the legacy overlay and composed reader with synthetic projections."""

import json
from pathlib import Path
import subprocess
import unittest


APP = Path(__file__).resolve().parents[1]
PHP = r"""
if (is_file($argv[1] . '/vendor/autoload.php')) {
    require $argv[1] . '/vendor/autoload.php';
} else {
    spl_autoload_register(static function (string $class) use ($argv): void {
        if (str_starts_with($class, 'App\\')) {
            require $argv[1] . '/src/' . str_replace('\\', '/', substr($class, 4)) . '.php';
        }
    });
}
[$base, $correction, $enrichment, $extendIntro, $bundled, $hold, $lang, $export, $inspect] =
    json_decode(stream_get_contents(STDIN), true, 512, JSON_THROW_ON_ERROR);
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
    if ($bundle === []) {
        exit(3);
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
if ($extendIntro) {
    $overlay['current']['extendIntro'] = true;
}
$merged = App\PrivateV1\Application::merge($state, ['bundle'=>$bundle, 'legacyOverlays'=>[$id=>$overlay]]);
$library = App\PrivateV1\PageLibrary::build($merged, $lang, $export);
$page = $library['pages'][$id] ?? null;
echo json_encode($inspect && $page ? [
    'page'=>$page, 'versions'=>$merged['catalogVersions'][$id], 'history'=>$merged['history'],
    'head'=>$merged['catalog'][$id],
    'previous'=>App\PrivateV1\ReadingHistory::read($merged, $lang, $id, $base['revision'], $base['revision']),
    'html'=>App\PrivateV1\WikiHtml::render($page, $library['urls'], $lang, '', []),
] : $page, JSON_THROW_ON_ERROR);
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

    def page(self, *, enrichment=False, extend_intro=False, bundled=False, hold=False, lang="en",
             export=False, inspect=False):
        result = subprocess.run(
            ["php", "-d", "display_errors=stderr", "-r", PHP, str(APP)],
            text=True, encoding="utf-8", capture_output=True,
            input=json.dumps([self.base, self.correction, enrichment, extend_intro, bundled, hold, lang,
                              export, inspect]),
        )
        if bundled and result.returncode == 3:
            self.skipTest("No illustration is installed.")
        self.assertEqual(result.returncode, 0, result.stderr)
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

    def test_enrichment_extends_lead_and_preserves_a_readable_predecessor(self):
        self.base["variants"] = {
            "title": [{"lang": "fr", "text": "Ancienne gare", "reviewed": True, "revision": 7}],
            "lead": [{"lang": "fr", "text": "Introduction historique", "reviewed": True, "revision": 7}],
        }
        source = self.correction["sources"][0]
        source["url"] = source["locator"] = "https://archive.example.org/facts?edition=2&view=full"
        for explicit in (True, False):
            with self.subTest(explicit=explicit):
                if not explicit:
                    del self.base["leadRefs"]
                result = self.page(enrichment=True, extend_intro=True, lang="fr", inspect=True)
                introduction, sections = result["page"]["body"]
                self.assertEqual(introduction["text"], "Original introduction. Corrected introduction.")
                self.assertEqual(introduction["refs"], ["old-station:8:original", "old-station:8:intro"])
                self.assertEqual(sections["children"][0]["children"][0]["refs"], ["old-station:8:section"])
                self.assertEqual(result["head"]["variants"], {
                    "title": [dict(self.base["variants"]["title"][0], revision=8)],
                })
                self.assertEqual(result["versions"], [self.base])
                self.assertEqual(result["previous"]["revisions"], [7, 8])
                self.assertEqual(result["previous"]["article"]["lead"], "Introduction historique")
                self.assertEqual([(event["op"], event["revision"]) for event in result["history"]], [("correct", 8)])
                self.assertIn('href="https://archive.example.org/facts?edition=2&amp;view=full"', result["html"])

    def test_extension_refuses_missing_or_invalid_lead_support_and_duplicates(self):
        for refs in (None, [], ["unknown"], ["intro", "intro"], ["original"], [False]):
            with self.subTest(refs=refs):
                self.correction["leadRefs"] = refs
                self.assertIsNone(self.page(enrichment=True, extend_intro=True))
        self.correction["leadRefs"] = ["intro"]
        self.correction["lead"] = "  ORIGINAL   introduction. "
        self.assertIsNone(self.page(enrichment=True, extend_intro=True))
        self.correction["lead"] = "An extension."
        self.correction["sections"] = []
        self.assertIsNone(self.page(enrichment=True, extend_intro=True))

    def test_extension_obeys_source_read_and_export_rights(self):
        source = self.correction["sources"][0]
        source["policy"] = dict(source["policy"], export=False)
        self.assertIsNotNone(self.page(enrichment=True, extend_intro=True))
        self.assertIsNone(self.page(enrichment=True, extend_intro=True, export=True))
        source["policy"]["read"] = False
        self.assertIsNone(self.page(enrichment=True, extend_intro=True))

    @unittest.skipUnless((APP / "vendor/autoload.php").is_file(), "Bundled JSON reader dependency is unavailable.")
    def test_bundled_illustration_remains_visible_under_current_media_holds(self):
        page = self.page(enrichment=True, bundled=True)
        self.assertIn("bundled-illustration", {node["key"] for node in page["body"]})
        held = self.page(enrichment=True, bundled=True, hold=True)
        self.assertNotIn("bundled-illustration", {node["key"] for node in held["body"]})
        self.assertEqual(held["technical"]["sections"], page["technical"]["sections"])


if __name__ == "__main__":
    unittest.main()

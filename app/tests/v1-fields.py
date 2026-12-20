"""Exercise the V1 fields integration boundaries and the real offline PHP reader."""

from copy import deepcopy
from decimal import Decimal
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

BASE_APP = os.environ.get("V1_FIELDS_BASE_APP")
APP = Path(BASE_APP or Path(__file__).resolve().parents[1]).resolve()
sys.path[:0] = [str(APP / "bin"), str(Path(__file__).resolve().parents[1] / "bin")]

import v1_decisions
import v1_drafts
import v1_fields
import v1_public
from v1_core import Context, Problem, connect, digest


AUTHOR = {"id": "author", "controller": "author", "kind": "human"}
REVIEWER = {"id": "reviewer", "controller": "reviewer", "kind": "human", "actions": ["D02", "D04"]}
VALIDATOR = {"id": "validator", "controller": "validator", "kind": "human", "founder": True}
NOW = 1800000000
BASE_EDIT = v1_drafts.edit_fields
BASE_SUPPORT = v1_decisions.check_support
BASE_PROJECT = v1_public.project

PHP = r"""
spl_autoload_register(static function (string $class) use ($argv): void {
    if (str_starts_with($class, 'App\\')) {
        require $argv[1] . '/src/' . str_replace('\\', '/', substr($class, 4)) . '.php';
    }
});
[$article, $lang, $export] = json_decode(stream_get_contents(STDIN), true, 512, JSON_THROW_ON_ERROR);
$id = $article['id'];
$state = ['catalog' => [$id => $article]];
$catalog = $state['catalog'];
$visitor = App\PrivateV1\Visitor::project($catalog, $lang, $export);
$pages = App\PrivateV1\PageLibrary::build($state, $lang, $export);
$variants = $article['variants'] ?? [];
$type = App\PrivateV1\Languages::resolve($variants['type'] ?? [], $lang, $article['revision']);
$fact = App\PrivateV1\Languages::resolve($variants['fact.measure.label'] ?? [], $lang, $article['revision']);
echo json_encode([$visitor, $pages['pages'][$id] ?? null, $type, $fact], JSON_THROW_ON_ERROR);
"""


def edit(ctx, data, kind, now, existing=None):
    return v1_fields.edit_fields(ctx, data, BASE_EDIT(ctx, data, kind, now, existing), existing)


def check_support(ctx, kind, row, assessment):
    BASE_SUPPORT(ctx, kind, row, assessment)
    if kind == "proposal":
        v1_fields.check_review(ctx, row, assessment)


class FieldsTests(unittest.TestCase):
    def setUp(self):
        work = Path(os.environ.get("V1_FIELDS_TEST_ROOT", ".")).resolve()
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(dir=work)))
        (self.home / "data").mkdir(mode=0o700)
        self.db = connect(self.home)
        self.addCleanup(self.db.close)
        if BASE_APP:
            self.enterContext(patch.object(v1_drafts, "edit_fields", edit))
            self.enterContext(patch.object(v1_decisions, "check_support", check_support))
        self.passage("source")

    def context(self, operation, actor=VALIDATOR, now=NOW):
        return Context(self.db, self.home, actor, operation, now=now)

    def passage(self, key, *, expiry=None, export=True, translate=True, upstream=()):
        ctx = self.context("P14")
        return ctx.save("evidence", key, {
            "source": key, "edition": "edition-1", "locator": "p. 7", "status": "active",
            "digest": digest(key), "custody": "retained", "upstream": list(upstream), "origin": key,
            "authenticated": True, "authenticatedByController": "evidence-operator",
            "rights": {"cite": True, "retain": True, "display": True,
                       "translate": translate, "redistribute": export},
            "expires": {"translate": expiry} if expiry else {},
        })

    def data(self):
        return {
            "statement": "A test document records the subject.",
            "title": "Original title", "locale": "en", "sources": ["source"],
            "category": "Reference", "date": "2024-02-29", "granularity": "A single component",
            "facts": [
                {"id": "measure", "label": "Measure", "status": "documented",
                 "value": Decimal("1.234567890123456789"), "evidence": ["source"]},
                {"id": "gap", "label": "Unknown start", "status": "unknown", "value": None,
                 "reason": "The inspected edition leaves the start unreported.", "evidence": ["source"]},
                {"id": "estimate", "label": "Duration", "status": "uncertain", "value": 0,
                 "reason": "An estimate within the original notation.", "evidence": ["source"]},
                {"id": "contest", "label": "Attributed origin", "status": "contested",
                 "value": "Contemporaneous attribution", "reason": "Sources disagree.", "evidence": ["source"]},
            ],
            "sections": [{"id": "history", "heading": "History", "text": "Original passage.",
                          "evidence": ["source"]}],
            "variants": [{"field": "title", "lang": "fr", "text": "Titre traduit"},
                         {"field": "title", "lang": "fr-CA", "text": "Titre canadien"},
                         {"field": "section.history.heading", "lang": "fr", "text": "Histoire"},
                         {"field": "type", "lang": "fr", "text": "Référence"},
                         {"field": "fact.measure.label", "lang": "fr", "text": "Mesure"}],
        }

    def draft(self, data=None):
        return v1_drafts.handle(self.context("P03", AUTHOR), self.data() if data is None else data)

    def prepare(self, data=None, *, draft=None, omit=None, inspect=None):
        proposed = draft if draft is not None else self.draft(data)
        pointer = {"id": proposed["id"], "revision": proposed["revision"]}
        checked = v1_drafts.handle(self.context("P07", AUTHOR), pointer)
        self.assertTrue(checked["eligible"], checked)
        pending = v1_drafts.handle(self.context("P08", AUTHOR), dict(pointer, checkId=checked["checkId"]))
        key = pending["reviewId"]
        review = v1_decisions.handle(self.context("D02", REVIEWER),
                                     {"id": key, "revision": 1, "duration": 120})
        findings = [{"claimId": claim["id"], "verdict": "supported", "reason": "Inspected fixture.",
                     "evidence": claim["evidence"][:1]} for claim in proposed["claims"] if claim["id"] != omit]
        assessed = v1_decisions.handle(self.context("D04", REVIEWER), {
            "id": key, "revision": review["revision"], "assignmentId": review["assignment"]["id"],
            "recommendation": "approve", "reason": "Independent assessment.",
            "findings": findings, "evidenceInspected": inspect if inspect is not None else proposed["evidence"],
        })
        return {"kind": "proposal", "subjectId": proposed["id"], "revision": pending["revision"],
                "reviewId": key, "reviewRevision": assessed["revision"], "outcome": "approve"}

    def publish(self, spec):
        preview = v1_decisions.handle(self.context("D06"), spec)
        self.assertEqual(preview["status"], "ready", preview)
        decision = v1_decisions.handle(self.context("D07"),
                                       {"previewId": preview["id"], "reason": "Approved for the fixture."})
        ctx = self.context("D13")
        result = v1_decisions.handle(ctx, {"id": decision["id"], "decisionId": decision["id"],
                                          "revision": spec["revision"]})
        v1_public.process(ctx, result)
        return ctx.get("article", ctx.get("articleBinding", spec["subjectId"])["article"])

    def catalogue(self, article, *, now=NOW, row=None, relations=()):
        ctx = self.context("R02", now=now)
        base = BASE_PROJECT(ctx, article)
        if base is None or (not BASE_APP and row is None and not relations):
            return base
        row = row or ctx.get("proposal", article["proposal"], article["proposalRevision"])
        ids = {}
        for ref in row["evidence"]:
            pending = [ref]
            while pending:
                key = pending.pop()
                if key not in ids:
                    ids[key] = "source-" + digest([ctx.domain, key])[:24]
                    pending.extend(ctx.get("evidence", key)["upstream"])
        return v1_fields.project(ctx, article, row, dict(base, relations=list(relations)), ids)

    def php(self, article, lang="fr", export=False):
        result = subprocess.run(
            ["php", "-d", "display_errors=stderr", "-r", PHP, str(APP)], check=True,
            text=True, encoding="utf-8", capture_output=True, input=json.dumps([article, lang, export]),
        )
        self.assertEqual(result.stderr, "")
        return json.loads(result.stdout)

    def test_public_facts_and_translations_with_php(self):
        article = self.catalogue(self.publish(self.prepare()))
        visitor, page, category, fact = self.php(article, "fr-CA")
        visible, = visitor
        self.assertEqual(visible["title"], "Titre canadien")
        self.assertEqual(visible["languages"]["title"], {"lang": "fr-CA", "fallback": False})
        self.assertEqual(visible["languages"]["lead"], {"lang": "en", "fallback": True})
        section, = visible["sections"]
        self.assertEqual((section["id"], section["heading"], section["headingLang"], section["textLang"]),
                         ("history", "Histoire", "fr", "en"))
        self.assertEqual([row["status"] for row in visible["facts"]],
                         ["documented", "unknown", "estimated", "disputed", "documented", "documented"])
        self.assertEqual([row["value"] for row in visible["facts"]],
                         ["1.234567890123456789", None, 0, "Contemporaneous attribution",
                          "2024-02-29", "A single component"])
        self.assertTrue(all(row["refs"] == [visible["sources"][0]["id"]] for row in visible["facts"]))
        self.assertEqual(page["title"], "Titre canadien")
        self.assertEqual(page["technical"]["facts"], visible["facts"])
        self.assertEqual((category["text"], fact["text"]), ("Référence", "Mesure"))
        self.assertEqual((visible["type"], visible["facts"][0]["label"]), ("Référence", "Mesure"))
        self.assertTrue(category["fallback"])
        self.assertEqual(self.php(article, "fr-FR")[0][0]["title"], "Titre traduit")
        self.assertEqual(self.php(article, "en")[0][0]["title"], "Original title")
        self.assertEqual(self.php(article, "fr-CA", export=True)[0][0]["title"], "Titre canadien")

    def test_missing_finding_and_uninspected_source_block(self):
        with self.assertRaisesRegex(Problem, "verdict is required for every claim"):
            self.prepare(omit=v1_fields.claim_id("fact.gap"))
        self.passage("other")
        data = self.data()
        data["facts"][0]["evidence"].append("other")
        spec = self.prepare(data, inspect=["source"])
        preview = v1_decisions.handle(self.context("D06"), spec)
        self.assertEqual(preview["status"], "blocked")
        self.assertIn("lacks inspected evidence", preview["reason"])

    def test_translation_rights_include_later_original_support(self):
        self.passage("original-support", translate=False)
        row = self.draft()
        updated = v1_drafts.handle(self.context("P12", AUTHOR), {
            "id": row["id"], "revision": row["revision"], "evidenceId": "original-support",
            "claimId": v1_fields.claim_id("title"), "role": "support",
        })["proposal"]
        preview = v1_decisions.handle(self.context("D06"), self.prepare(draft=updated))
        self.assertEqual(preview["status"], "blocked")
        self.assertIn("title@fr lacks inspected evidence or current rights", preview["reason"])

    def test_duplicate_original_section_text_disables_ambiguous_translation(self):
        data = self.data()
        part, = data["sections"]
        data["sections"].append(dict(part, id="second-history"))
        article = self.catalogue(self.publish(self.prepare(data)))
        visible, = self.php(article)[0]
        self.assertEqual([row["heading"] for row in visible["sections"]], ["History", "History"])

    def test_imported_page_correction_keeps_reviewed_fields_on_reinstatement(self):
        import v1_legacy
        article = self.publish(self.prepare())
        overlay = dict(article, id="imported", revision=8)
        current = v1_legacy.project(self.context("R02"), overlay)
        self.assertEqual(current["facts"][1]["status"], "unknown")
        overlay.pop("decision")
        self.assertEqual(v1_legacy.project(self.context("R02"), overlay), current)
        overlay["decision"] = "different"
        self.assertIsNone(v1_legacy.project(self.context("R02"), overlay))

    def test_exact_decision_and_tampered_content(self):
        item = self.publish(self.prepare())
        ctx = self.context("R02")
        row = deepcopy(ctx.get("proposal", item["proposal"], item["proposalRevision"]))
        row["articleFields"]["facts"][0]["value"] = "Unreviewed replacement"
        self.assertIsNone(self.catalogue(item, row=row))
        self.assertIsNone(self.catalogue(dict(item, decision="unrecognized")))
        result = self.catalogue(item, relations=[{"target": "other", "label": "unreviewed", "kind": "related"}])
        self.assertEqual(result["relations"], [])

    def test_expired_upstream_translation_falls_back(self):
        self.passage("origin", expiry=NOW + 1)
        self.passage("derivative", upstream=["origin"])
        data = self.data()
        data["variants"][0]["evidence"] = ["derivative"]
        reviewed = self.draft(data)
        ctx = self.context("P12", AUTHOR)
        attached = v1_drafts.handle(ctx, {"id": reviewed["id"], "revision": reviewed["revision"],
                                         "evidenceId": "origin", "claimId": v1_fields.claim_id("title@fr"),
                                         "role": "support"})["proposal"]
        item = self.publish(self.prepare(draft=attached, inspect=["source", "derivative", "origin"]))
        self.assertEqual(self.php(self.catalogue(item))[0][0]["title"], "Titre traduit")
        visible = self.php(self.catalogue(item, now=NOW + 1))[0][0]
        self.assertEqual(visible["title"], "Original title")
        self.assertEqual(visible["languages"]["title"], {"lang": "en", "fallback": True})
        self.assertEqual(visible["sections"][0]["heading"], "Histoire")

    def test_denied_redistribution_and_display(self):
        self.passage("limited", export=False)
        data = self.data()
        data["variants"][0]["evidence"] = ["limited"]
        item = self.publish(self.prepare(data))
        candidate = self.catalogue(item)
        self.assertEqual(self.php(candidate)[0][0]["title"], "Titre traduit")
        self.assertEqual(self.php(candidate, export=True)[:2], [[], None])
        ctx = self.context("P13")
        current = ctx.get("evidence", "limited")
        ctx.save("evidence", "limited", dict(current, rights=dict(current["rights"], display=False)),
                 current["revision"])
        fallback = self.catalogue(item)
        self.assertEqual(self.php(fallback)[0][0]["title"], "Original title")
        self.assertNotIn("Titre traduit", str(fallback))
        self.assertEqual(len(fallback["sources"]),1)

    def test_p06_rebinds_originals_and_drops_stale_variants(self):
        row = self.draft()
        replacement = {"statement": row["statement"], "title": "Revised title", "sources": ["source"]}
        result = v1_drafts.handle(self.context("P06", AUTHOR),
                                  {"id": row["id"], "revision": row["revision"],
                                   "reason": "Correct the title.", "replacement": replacement})
        updated = result["proposal"]
        self.assertEqual(result["invalidatedRevision"], row["revision"])
        self.assertEqual(updated["articleFields"]["facts"], row["articleFields"]["facts"])
        self.assertEqual([item["field"] for item in updated["articleFields"]["variants"]],
                         ["section.history.heading", "type", "fact.measure.label"])
        leading = {"statement": row["statement"], "sources": ["source"], "locale": "fr"}
        next_row = v1_drafts.handle(self.context("P06", AUTHOR),
                                    {"id": row["id"], "revision": updated["revision"],
                                     "reason": "Replace the original language.", "replacement": leading})["proposal"]
        self.assertEqual(next_row["articleFields"]["variants"], [])

    def test_invalid_data_and_legacy_drafts(self):
        for changed in (
            {"date": "2023-02-29"},
            {"facts": [{"id": "value", "label": "Missing", "status": "unknown", "value": 0,
                        "reason": "Gap", "evidence": ["source"]}]},
            {"variants": [{"field": "unknown", "lang": "fr", "text": "Texte"}]},
            {"variants": [{"field": "title", "lang": "fr", "text": "Texte", "reviewed": True}]},
            {"variants": [{"field": "title", "lang": "fr-CA", "text": "Un"},
                          {"field": "title", "lang": "FR-ca", "text": "Deux"}]},
        ):
            with self.subTest(changed=changed), self.assertRaises(Problem):
                self.draft(dict(self.data(), **changed))
        legacy = {"statement": "Basic proposal", "sources": ["source"]}
        row = self.draft(legacy)
        self.assertNotIn("articleFields", row)
        self.assertEqual(len(row["claims"]), 1)
        visitor, _, _, _ = self.php(self.catalogue(self.publish(self.prepare(draft=row))))
        self.assertEqual(visitor[0]["facts"], [])
        self.assertEqual(visitor[0]["lead"], "Basic proposal")


if __name__ == "__main__":
    unittest.main()

"""Offline developer tests for the V1 composition operations."""
import argparse
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import v1_composition as composition
from v1_core import Context, Problem, connect
from v1_decisions import handle as decision
from v1_drafts import check, create_proposal, submit

AUTHOR = {"id": "ana", "kind": "human", "controller": "author"}
OTHER = {"id": "eve", "kind": "human", "controller": "other", "founder": True}
CURATOR = {"id": "liz", "kind": "human", "controller": "curator"}
RIGHTS = dict.fromkeys(composition.USES, True)
PROOF_RIGHTS = dict.fromkeys(("cite", "display", "retain", "redistribute"), True)


def paragraph(key, text="Readable text", lang="en"):
    return {"key": key, "kind": "paragraph",
            "source": {"provider": "text.localized", "values": {lang: text}}}


def section(key, *children):
    return {"key": key, "kind": "section", "heading": {"en": key}, "children": list(children)}


def page(*body, version=1, **fields):
    return {"schema_version": 1, "page_id": "page-guide", "revision": version, "purpose": "guide",
            "title": {"provider": "text.localized", "values": {"en": "Example"}},
            "body": list(body), **fields}


def figure(asset, fragment=None, *, required=True):
    select = {"rendition": "primary"}
    if fragment:
        select["fragment"] = fragment
    return {"key": "sample", "kind": "figure", "required": required,
            "source": {"provider": "media.asset", "asset_id": asset}, "select": select,
            "display": {"alt": {"en": "An example"}}}


class MergeTests(unittest.TestCase):
    def test_move_and_local_translation_survive_template_update(self):
        base = page(section("one", paragraph("a"), paragraph("b")), section("two", paragraph("c")))
        local = deepcopy(base)
        local["body"][0]["children"][0]["source"]["values"]["fr"] = "Texte édité"
        local["extensions"] = {"author.note": {"review": [1, True, None]}}
        incoming = deepcopy(base)
        incoming["template"] = {"id": "guide", "version": 2}
        moved = incoming["body"][0]["children"].pop(0)
        moved["source"]["values"]["en"] = "New original text"
        incoming["body"][1]["children"].append(moved)
        result, conflicts = composition.merge_documents(base, local, incoming)
        self.assertEqual(conflicts, [])
        self.assertEqual(result["body"][1]["children"][1]["source"]["values"],
                         {"en": "New original text", "fr": "Texte édité"})
        self.assertEqual(result["extensions"], local["extensions"])
        self.assertEqual(result["template"], incoming["template"])

    def test_conflicting_text_and_delete_against_edit(self):
        base = page(paragraph("a"), paragraph("b"))
        local = page(paragraph("a", "Author"), paragraph("b"))
        replacement = page(paragraph("a", "Template"), paragraph("b"))
        for candidate in (replacement, page(paragraph("b"))):
            with self.subTest(candidate=candidate):
                result, conflicts = composition.merge_documents(base, local, candidate)
                self.assertIsNone(result)
                self.assertTrue(conflicts)

    def test_order_cycle_and_delete_against_reorder(self):
        first, second, third = (paragraph(key) for key in ("a", "b", "c"))
        base = page(first, second, third)
        local = page(second, first, third)
        conflict, paths = composition.merge_documents(base, local, page(first, third, second))
        self.assertIsNone(conflict)
        self.assertEqual(paths, [["order", None]])
        conflict, paths = composition.merge_documents(base, local, page(second, third))
        self.assertIsNone(conflict)
        self.assertIn(["body", "a", "order"], paths)

    def test_independent_insertions_and_reuse(self):
        reusable = {"kind": "include_page", "source": {"provider": "pages.fragment",
                                                        "page_id": "another", "node_key": "item"}}
        anchor = paragraph("start")
        result, conflicts = composition.merge_documents(
            page(anchor), page(anchor, dict(reusable, key="x")), page(anchor, dict(reusable, key="y")))
        self.assertEqual(conflicts, [])
        self.assertEqual([node["key"] for node in result["body"]], ["start", "x", "y"])

    def test_invalid_page_shapes(self):
        for document in (
            page(paragraph("same"), section("other", paragraph("same"))),
            page(paragraph("a"), required_features=["author.new"]),
            page(paragraph("a"), extensions={"bad": True}),
            page(paragraph("a"), schema_version=True),
            page(paragraph("a", "<script>unsafe</script>")),
            page({"key": "a", "kind": "paragraph", "source": {"provider": "unknown"}}),
        ):
            with self.subTest(document=document), self.assertRaises(Problem):
                composition.validate_document(document)

    def test_old_v1_document_preserves_optional_extension_and_decimal_layout(self):
        layout = {"key": "layout", "kind": "layout", "display": {"flow": "columns", "min_width_em": 20.5},
                  "children": [paragraph("a")], "extensions": {"author.note": {"count": 1.25, "obj": {}}}}
        document = page(layout)
        self.assertEqual(composition.validate_document(document), document)


class OperationTests(unittest.TestCase):
    work_dir = None

    def setUp(self):
        directory = tempfile.TemporaryDirectory(dir=self.work_dir)
        self.addCleanup(directory.cleanup)
        self.home = directory.name
        self.db = connect(self.home)
        self.addCleanup(self.db.close)
        self.now = 200
        curator = self.ctx("setup", CURATOR)
        self.proof = curator.save("evidence", "proof", {
            "source": "Synthetic permissions", "edition": "1", "locator": "clause 2",
            "digest": "a" * 64, "custody": "retained", "upstream": [],
            "origin": "Test", "authenticated": True, "authenticatedByController": "curator",
            "rights": PROOF_RIGHTS,
        })
        self.row = create_proposal(self.ctx("P03"), {"statement": "A synthetic proposal.",
                                                    "evidence": ["proof"]})
        self.target = curator.save("composition_target", self.row["id"], {
            "status": "authorized", "pageId": "page-guide", "purpose": "guide",
            "parents": ["help-index"], "urls": ["/en/wiki/guide"], "exportScopes": ["private"],
        })

    def ctx(self, operation, actor=AUTHOR, domain="optics"):
        return Context(self.db, self.home, actor, operation, domain, self.now)

    def call(self, operation, data, actor=AUTHOR, domain="optics"):
        self.db.execute("BEGIN IMMEDIATE")
        with self.db:
            return composition.handle(self.ctx(operation, actor, domain), data)

    def denied(self, status, operation, data, actor=AUTHOR, domain="optics"):
        with self.assertRaises(Problem) as failure:
            self.call(operation, data, actor, domain)
        self.assertEqual(failure.exception.status, status, str(failure.exception))

    def edit(self, document, **values):
        return {"id": self.row["id"], "revision": self.row["revision"], "action": "preview",
                "reason": "Update reading example", "document": document, **values}

    def apply(self, request):
        preview = self.call("C02", request)
        output = self.call("C02", dict(request, action="apply", previewDigest=preview["previewDigest"]))
        self.row = self.ctx("read").get("proposal", self.row["id"])
        return output

    def source(self, key, mime="image/png", dimensions=None, *, seed="b", parent=None,
               uses=None, end=None):
        data = {"status": "authorized", "mime": mime, "dimensions": dimensions or {"width": 40, "height": 20},
                "size": 20, "sha256": seed * 64, "license": "Synthetic local grant",
                "evidence": composition.reference(self.proof), "credit": {"en": "Test author"},
                "rights": RIGHTS if uses is None else uses, "validFrom": 0, "validUntil": end,
                "derivedFrom": parent}
        return self.ctx("setup", CURATOR).save("composition_media_source", key, data)

    def rendition(self, local, **changes):
        return {"id": "primary", "source": composition.reference(local),
                "license": local["license"], "evidence": local["evidence"], "rights": local["rights"],
                "validFrom": local["validFrom"], "validUntil": local["validUntil"], **changes}

    def edition(self, key, source, **changes):
        request = {"id": key, "revision": 0, "reason": "Describe authorized local media",
                   "renditions": [self.rendition(source)]}
        return self.call("C03", dict(request, **changes))

    def test_preview_attachment_and_standard_review(self):
        self.assertIsNone(self.call("C01", {"id": self.row["id"]})["composition"])
        request = self.edit(page(paragraph("intro")))
        preview = self.call("C02", request)
        self.assertEqual(preview["composition"]["impact"]["parents"], ["help-index"])
        self.assertEqual(self.ctx("read").get("proposal", self.row["id"])["revision"], 1)
        self.denied(409, "C02", dict(request, action="apply", previewDigest="0" * 64))
        outcome = self.apply(request)
        self.assertTrue(outcome["applied"])
        self.assertEqual(outcome["revision"], 2)
        self.assertIsNone(self.call("C01", {"id": self.row["id"], "revision": 1})["composition"])
        verified = check(self.ctx("P07"), {"id": self.row["id"], "revision": 2})
        pending = submit(self.ctx("P08"), {"id": self.row["id"], "revision": 2, "checkId": verified["checkId"]})
        review = decision(self.ctx("D03", OTHER), {"id": pending["reviewId"]})
        self.assertEqual(review["subject"]["composition"]["document"], request["document"])
        self.assertEqual(composition.reviewed_composition(self.ctx("D03", OTHER), review["subject"])["media"], {})
        self.denied(409, "C02", dict(request, revision=pending["revision"]))

    def test_permissions_conflicts_and_transaction(self):
        request = self.edit(page(paragraph("intro")))
        self.denied(404, "C02", request, OTHER)
        self.denied(404, "C01", {"id": self.row["id"]}, OTHER)
        self.denied(404, "C01", {"id": self.row["id"]}, domain="another")
        with self.assertRaises(Problem) as failure:
            composition.handle(self.ctx("C02"), request)
        self.assertEqual(failure.exception.status, 503)
        self.apply(request)
        self.denied(409, "C02", request)
        self.denied(409, "C02", self.edit(page(paragraph("intro"))))
        document = page(paragraph("intro"), version=2, page_id="different")
        self.denied(409, "C02", self.edit(document))

    def test_preview_is_invalidated_by_changed_target(self):
        request = self.edit(page(paragraph("intro")))
        preview = self.call("C02", request)
        self.ctx("setup", CURATOR).save("composition_target", self.row["id"],
                                       dict(self.target, exportScopes=["different"]), 1)
        self.denied(409, "C02", dict(request, action="apply", previewDigest=preview["previewDigest"]))

    def test_template_upgrade_tracks_both_source_and_edited_revisions(self):
        curator = self.ctx("setup", CURATOR)
        curator.save("composition_template", "guide", {
            "status": "authorized", "document": page(paragraph("first"), paragraph("second")),
        })
        curator.save("composition_template", "guide", {
            "status": "authorized", "document": page(paragraph("first"), paragraph("second", "Changed")),
        }, 1)
        self.apply(self.edit(page(paragraph("first", "Local edit"), paragraph("second"),
                                  template={"id": "guide", "version": 1})))
        request = {"id": self.row["id"], "revision": self.row["revision"], "action": "preview",
                   "reason": "Upgrade template", "templateVersion": 2}
        result = self.apply(request)["composition"]["document"]
        self.assertEqual(result["template"], {"id": "guide", "version": 2})
        self.assertEqual(result["body"], [paragraph("first", "Local edit"), paragraph("second", "Changed")])

    def test_related_media_requires_an_exact_unique_evidenced_edge(self):
        source = self.source("local")
        self.edition("example", source)
        node = figure("example")
        node["source"].update(provider="knowledge.related_media", relation="illustrated_by",
                              direction="outgoing")
        article = page(node, purpose="article", subject={"provider": "knowledge.record", "id": "record"})
        curator = self.ctx("setup", CURATOR)
        target = curator.save("composition_target", self.row["id"],
                              dict(self.target, purpose="article", subjectId="record"), 1)
        self.denied(409, "C02", self.edit(article))
        edge = {"assetId": "example", "revision": 1, "direction": "outgoing", "relation": "illustrated_by"}
        target = curator.save("composition_target", self.row["id"], dict(target, mediaRelations=[edge, edge]), 2)
        self.denied(409, "C02", self.edit(article))
        target = curator.save("composition_target", self.row["id"], dict(target, mediaRelations=[edge]), 3)
        self.apply(self.edit(article))
        curator.save("composition_target", self.row["id"], dict(target, mediaRelations=[]), 4)
        with self.assertRaises(Problem):
            composition.reviewed_composition(self.ctx("read"), self.row, require_current_impact=False)

    def test_registered_media_coordinates_and_exact_binding(self):
        cases = [
            ("image/png", {"width": 40, "height": 20},
             {"kind": "region", "x": 39, "y": 19, "width": 1, "height": 1}, "width"),
            ("application/pdf", {"pages": 12}, {"kind": "page", "number": 12}, "number"),
            ("audio/wav", {"duration_ms": 450}, {"kind": "time", "start_ms": 0, "end_ms": 450}, "end_ms"),
        ]
        for index, (mime, dimensions, coordinates, out_of_bounds) in enumerate(cases):
            key = f"synthetic-{index}"
            with self.subTest(mime=mime):
                source = self.source(key, mime, dimensions)
                fragment = dict(coordinates, revision=1)
                incorrect = dict(fragment, **{out_of_bounds: fragment[out_of_bounds] + 1})
                self.denied(409, "C03", {"id": key, "revision": 0, "reason": "Test bounds",
                                         "renditions": [self.rendition(source, fragments=[incorrect])]})
                output = self.edition(key, source, renditions=[self.rendition(source, fragments=[fragment])])
                self.assertEqual(output["renditions"]["primary"]["fragments"], [fragment])
                self.assertNotIn("source", self.call("C04", {"id": key})["renditions"]["primary"])
                preview = self.call("C02", self.edit(page(figure(key, fragment))))
                pin = preview["composition"]["media"]["sample"]
                self.assertEqual(pin["fragment"], fragment)
                self.assertEqual(pin["sha256"], source["sha256"])
                self.denied(409, "C02", self.edit(page(figure(key, incorrect))))
                self.denied(400, "C02", self.edit(page(figure(key, fragment)), mediaRevisions={"sample": 2}))

    def test_untrusted_files_and_licenses_are_refused(self):
        source = self.source("local")
        request = {"id": "synthetic", "revision": 0, "reason": "Test metadata"}
        variants = [
            (400, self.rendition(source, url="https://invalid.example/file")),
            (400, self.rendition(source, source={"id": "../local", "revision": 1})),
            (404, self.rendition(source, source={"id": "missing", "revision": 1})),
            (409, self.rendition(source, license="Claimed without evidence")),
        ]
        for status, rendition in variants:
            self.denied(status, "C03", dict(request, renditions=[rendition]))
        self.denied(404, "C04", {"id": "synthetic"})
        self.denied(404, "C03", dict(request, renditions=[self.rendition(source)]), domain="another")
        encoding = self.source("second", "image/jpeg", seed="e")
        renditions = [self.rendition(source), self.rendition(encoding, id="alternative")]
        self.denied(400, "C03", dict(request, renditions=[renditions[0], renditions[0]]))
        self.assertEqual(set(self.call("C03", dict(request, renditions=renditions))["renditions"]),
                         {"primary", "alternative"})

    def test_fragment_rights_and_export_fail_closed(self):
        flags = dict(RIGHTS, transform=False, redistribute=False)
        source = self.source("display-only", uses=flags)
        self.edition("display-only", source)
        region = {"kind": "region", "revision": 1, "x": 0, "y": 0, "width": 20, "height": 20}
        self.denied(409, "C02", self.edit(page(figure("display-only", region))))
        self.apply(self.edit(page(figure("display-only", required=False))))
        self.assertIn("sample", composition.reviewed_composition(self.ctx("read"), self.row)["media"])
        projected = composition.reviewed_composition(self.ctx("export"), self.row, for_export=True,
                                                     allow_optional_omissions=True)
        self.assertEqual(projected["media"], {})
        self.assertEqual(projected["omissions"][0]["key"], "sample")

    def test_derivative_and_withdrawal_block_frozen_publication(self):
        parent = self.source("original", seed="c")
        self.edition("original", parent)
        child = self.source("cropped", parent=composition.reference(parent))
        self.denied(409, "C03", {"id": "cropped", "revision": 0, "reason": "Missing lineage",
                                 "renditions": [self.rendition(child)]})
        edge = {"id": "original", "revision": 1, "rendition": "primary"}
        self.edition("cropped", child, renditions=[self.rendition(child, derivedFrom=edge)])
        self.apply(self.edit(page(figure("cropped"))))
        self.assertIn("sample", composition.reviewed_composition(self.ctx("read"), self.row)["media"])
        self.ctx("setup", CURATOR).save("composition_media_source", "original",
                                        dict(parent, status="withdrawn"), 1)
        with self.assertRaises(Problem):
            composition.reviewed_composition(self.ctx("read"), self.row)
        self.assertEqual(self.call("C04", {"id": "cropped", "revision": 1})["revision"], 1)
        self.denied(409, "C02", self.edit(page(figure("cropped"), version=2)))

    def test_new_encoding_preserves_pins_and_current_restriction_overrides_history(self):
        original = self.source("original", seed="c")
        replacement = self.source("replacement", seed="d")
        self.edition("example", original)
        self.apply(self.edit(page(figure("example"))))
        self.edition("example", replacement, revision=1)
        proposal_preview = self.call("C02", self.edit(page(figure("example"), version=2)))
        self.assertEqual(proposal_preview["composition"]["media"]["sample"]["sha256"], original["sha256"])
        kept = self.call("C04", {"id": "example", "revision": 1})
        self.assertEqual(kept["renditions"]["primary"]["sha256"], original["sha256"])
        self.edition("example", replacement, revision=2,
                     renditions=[self.rendition(replacement, rights=dict(RIGHTS, display=False))])
        with self.assertRaises(Problem):
            composition.reviewed_composition(self.ctx("read"), self.row)

    def test_current_evidence_restriction_and_exclusive_end(self):
        source = self.source("expiring", end=201)
        self.edition("expiring", source)
        self.apply(self.edit(page(figure("expiring"))))
        self.now = 201
        with self.assertRaises(Problem):
            composition.reviewed_composition(self.ctx("read"), self.row)
        self.now = 200
        self.ctx("setup", CURATOR).save("evidence", "proof",
                                        dict(self.proof, rights=dict(PROOF_RIGHTS, display=False)), 1)
        with self.assertRaises(Problem):
            composition.reviewed_composition(self.ctx("read"), self.row)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--work-dir", required=True, type=Path)
    args, unittest_args = parser.parse_known_args()
    OperationTests.work_dir = args.work_dir.resolve(strict=True)
    unittest.main(argv=[sys.argv[0], *unittest_args])

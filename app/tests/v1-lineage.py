"""Offline regression tests for lineage with the shared V1 revision store."""

from copy import deepcopy
from pathlib import Path
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))

import v1_decisions
from v1_core import Context, Problem, connect, digest
from v1_decisions import evidence_snapshot
from v1_lineage import check, handle


AUTHOR = {"id": "author", "controller": "author", "kind": "human"}
REVIEWER = {"id": "reviewer", "controller": "reviewer", "kind": "human", "actions": ["D02", "D04"]}
FOUNDER = {"id": "founder", "controller": "founder", "kind": "human", "founder": True}
NOW = 1800000000


class LineageTests(unittest.TestCase):
    def setUp(self):
        # A caller can point this at an authorized local work directory.
        root = Path(os.environ.get("V1_LINEAGE_TEST_ROOT", ".")).resolve()
        self.home = self.enterContext(tempfile.TemporaryDirectory(dir=root))
        self.db = connect(self.home)
        self.addCleanup(self.db.close)

    def context(self, op="D06", actor=FOUNDER, domain="general", now=NOW):
        return Context(self.db, self.home, actor, op, domain, now=now)

    def transact(self, callback):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            result = callback()
        except BaseException:
            self.db.rollback()
            raise
        self.db.commit()
        return result

    def passage(self, key, *, upstream=(), source=None, edition="edition-1", origin=None,
                authenticated=True, custody="retained", checksum=None, status="active", expires=None):
        return self.context("P14").save("evidence", key, {
            "source": source or key, "edition": edition, "digest": checksum or digest(key),
            "locator": "p. 7", "status": status, "custody": custody,
            "upstream": list(upstream), "origin": origin if origin is not None else key,
            "authenticated": authenticated, "authenticatedByController": "evidence-operator",
            "rights": {"cite": authenticated, "retain": authenticated and custody == "retained"},
            "expires": expires or {},
        })

    def store_subject(self, refs, *, key="candidate", kind="result", claim_kind="fact", attachments=()):
        ctx = self.context("P08", AUTHOR)
        extra = [link["evidenceId"] for link in attachments]
        return ctx.save(kind, key, {"status": "pending", "authorController": "author",
                                    "claims": [{"id": "claim", "text": "The source reports a date.",
                                                "evidence": refs, "kind": claim_kind}],
                                    "evidence": list(dict.fromkeys([*refs, *extra])),
                                    "attachments": list(attachments)})

    def assess(self, row, refs, inspected, *, kind="result"):
        review = v1_decisions.open_review(self.context(actor=AUTHOR), kind, row)
        claimed = v1_decisions.handle(self.context("D02", REVIEWER),
                                      {"id": review["id"], "revision": 1, "duration": 120})
        return v1_decisions.handle(self.context("D04", REVIEWER), {
            "id": review["id"], "revision": claimed["revision"], "assignmentId": claimed["assignment"]["id"],
            "recommendation": "approve", "reason": "Independent assessment.",
            "findings": [{"claimId": "claim", "verdict": "supported", "evidence": refs,
                          "reason": "Passages checked."}], "evidenceInspected": inspected,
        })

    def profile(self, source, *, edition="edition-1", operation="S02", revision=0,
                classification="identified", restrictions=(), grants=("read", "reference", "store"), domain="general"):
        return self.transact(lambda: handle(self.context(operation, domain=domain), {
            "id": source, "edition": edition, "revision": revision, "classification": classification,
            "reason": "The authorized operator reviewed this edition.",
            "grants": [use if isinstance(use, dict) else {"use": use} for use in grants],
            "restrictions": list(restrictions),
        }))

    def refusal(self, row, assessment, *, kind="result"):
        with self.assertRaises(Problem) as failure:
            check(self.context(), kind, row, assessment)
        self.assertEqual(failure.exception.status, 409)
        return str(failure.exception)

    def test_derivative_needs_inspected_retained_origin_and_groups_mirrors(self):
        first = self.passage("first", origin="observation")
        self.passage("mirror", origin="mirror-origin", checksum=first["digest"])
        self.passage("article", upstream=["first"], custody="external")
        row = self.store_subject(["article", "mirror"])
        review = self.assess(row, ["article", "mirror"], ["article", "mirror", "first"])
        receipt = check(self.context(), "result", row, review["assessment"])
        self.assertEqual(receipt["parts"][0]["originGroups"]["support"], [["mirror-origin", "observation"]])
        assessment = deepcopy(review["assessment"])
        assessment["evidenceInspected"].remove("first")
        self.assertIn("origin_not_inspected", self.refusal(row, assessment))

    def test_doubtful_cycle_allows_documented_attribution_only(self):
        self.passage("paper", upstream=["summary"])
        self.passage("summary", upstream=["paper"])
        fact = self.store_subject(["paper"], key="fact")
        review = self.assess(fact, ["paper"], ["paper"])
        self.assertIn("cyclic_lineage", self.refusal(fact, review["assessment"]))
        self.profile("paper", classification="doubtful")
        self.assertIn("passage_use_unavailable", self.refusal(fact, review["assessment"]))
        attributed = self.store_subject(["paper"], key="attributed", claim_kind="attribution")
        review = self.assess(attributed, ["paper"], ["paper"])
        part, = check(self.context(), "result", attributed, review["assessment"])["parts"]
        self.assertEqual(part["kind"], "attribution")
        self.assertIn({"reason": "cyclic_lineage"}, part["links"][0]["issues"])
        with patch.object(v1_decisions, "check_support", check):
            preview = v1_decisions.handle(self.context("D06"), {
                "kind": "result", "subjectId": attributed["id"], "revision": attributed["revision"],
                "reviewId": review["id"], "reviewRevision": review["revision"], "outcome": "approve",
            })
            self.assertEqual(preview["status"], "ready")
            decision = v1_decisions.handle(self.context("D07"), {"previewId": preview["id"],
                                                                  "reason": "The edition attests to its statement."})
            applied = v1_decisions.handle(self.context("D13"), {
                "id": decision["id"], "decisionId": decision["id"], "revision": attributed["revision"],
            })
            self.assertEqual(applied["subject"]["status"], "approved")

    def test_missing_origin_cannot_support_a_fact(self):
        self.passage("summary", upstream=["missing"])
        row = self.store_subject(["summary"])
        review = self.assess(row, ["summary"], ["summary"])
        self.assertIn("missing_lineage", self.refusal(row, review["assessment"]))

    def test_unknown_profile_and_unverified_object_do_not_supply_evidence(self):
        self.passage("unverified", authenticated=False)
        self.profile("unverified", classification="unknown")
        shown = handle(self.context("S01"), {"id": "unverified", "edition": "edition-1"})
        self.assertEqual(shown["profile"]["classification"], "unknown")
        row = self.store_subject(["unverified"], claim_kind="attribution")
        review = self.assess(row, ["unverified"], ["unverified"])
        self.assertIn("passage_use_unavailable", self.refusal(row, review["assessment"]))
        self.assertIsNotNone(self.context().get("evidence", "unverified"))
        unknown = self.profile("Undated document with no held copy", classification="unknown")
        self.assertEqual(unknown["impact"]["editionEvidence"], [])

    def test_withdrawal_and_current_evidence_expiry(self):
        self.passage("root", expires={"cite": NOW + 1})
        self.passage("relay", upstream=["root"])
        row = self.store_subject(["relay"])
        review = self.assess(row, ["relay"], ["relay", "root"])
        check(self.context(), "result", row, review["assessment"])
        with self.assertRaisesRegex(Problem, "unavailable_lineage"):
            check(self.context(now=NOW + 1), "result", row, review["assessment"])
        ctx = self.context()
        root = ctx.get("evidence", "root")
        ctx.save("evidence", "root", dict(root, status="withdrawn"), root["revision"])
        self.assertIn("Reviewed evidence changed", self.refusal(row, review["assessment"]))
        current = dict(review["assessment"], evidence=evidence_snapshot(ctx, row))
        self.assertIn("unavailable_lineage", self.refusal(row, current))

    def test_profile_rights_are_scoped_and_never_grant_passage_rights(self):
        self.passage("plate", source="Atlas")
        self.passage("external", source="Atlas", custody="external")
        self.profile("Atlas", restrictions=[{"use": "reference", "scope": {"claimId": "claim"}}])
        for key in ("plate", "external"):
            row = self.store_subject([key], key=key)
            review = self.assess(row, [key], [key])
            self.assertIn("passage_use_unavailable", self.refusal(row, review["assessment"]))
        self.profile("Atlas", revision=1)
        external = self.context().get("result", "external")
        review = self.context().get("review", v1_decisions.open_review(self.context(), "result", external)["id"])
        self.assertIn("unverified_or_unavailable_origin", self.refusal(external, review["assessment"]))
        self.profile("Atlas", edition="edition-2", classification="doubtful")
        row = self.context().get("result", "plate")
        review = v1_decisions.open_review(self.context(), "result", row)
        check(self.context(), "result", row, review["assessment"])

    def test_profile_expiration_rechecked_on_apply_and_record(self):
        self.passage("root")
        row = self.store_subject(["root"])
        review = self.assess(row, ["root"], ["root"])

        def decision(op, data, now=NOW):
            return self.transact(lambda: v1_decisions.handle(self.context(op, now=now), data))

        spec = {"kind": "result", "subjectId": row["id"], "revision": row["revision"], "reviewId": review["id"],
                "reviewRevision": review["revision"], "outcome": "approve"}
        with patch.object(v1_decisions, "check_support", check):
            preview = decision("D06", spec)
            self.profile("root", restrictions=[{"use": "store"}])
            with self.assertRaises(Problem):
                decision("D07", {"previewId": preview["id"], "reason": "Approved."})
            self.profile("root", revision=1, grants=["read", "reference", {"use": "store",
                         "expires": "2027-01-15T08:00:01Z"}])
            preview = decision("D06", spec)
            record = decision("D07", {"previewId": preview["id"], "reason": "Approved."})
            with self.assertRaises(Problem):
                decision("D13", {"id": record["id"], "decisionId": record["id"], "revision": row["revision"]},
                         now=NOW + 1)
            self.assertEqual(self.context().get("result", row["id"])["status"], "pending")
            self.assertEqual(self.context().get("decision", record["id"])["status"], "recorded")

    def test_impact_covers_historical_dependencies_without_changing_decision(self):
        self.passage("original", source="Atlas")
        self.passage("derived", upstream=["original"])
        row = self.store_subject(["derived"])
        review = self.assess(row, ["derived"], ["derived", "original"])
        ctx = self.context()
        decision = ctx.save("decision", "decision-1", {
            "status": "applied", "subjectId": row["id"], "subjectRevision": row["revision"], "kind": "result",
            "reviewId": review["id"], "reviewRevision": review["revision"], "authority": {"kind": "human"},
        })
        evidence = ctx.get("evidence", "derived")
        ctx.save("evidence", "derived", dict(evidence, upstream=[]), evidence["revision"])
        impact = self.profile("Atlas", classification="doubtful")["impact"]
        self.assertEqual(impact["dependentEvidence"], [])
        affected, = impact["decisions"]
        self.assertEqual(affected["claims"], ["claim"])
        self.assertEqual(affected["evidence"], ["original"])
        self.assertTrue(affected["protected"])
        self.assertEqual(ctx.get("decision", decision["id"]), decision)

    def test_impact_follows_current_transitive_links_in_scope(self):
        self.passage("original", source="Atlas")
        self.passage("derived", upstream=["original"])
        self.passage("relay", upstream=["derived"])
        row = self.store_subject(["relay"])
        result = handle(self.context("S03"), {"id": "Atlas", "edition": "edition-1"})
        self.assertEqual(result["dependentEvidence"], ["derived", "relay"])
        self.assertEqual(result["subjects"][0]["id"], row["id"])
        self.assertEqual(result["subjects"][0]["claims"], ["claim"])
        self.assertEqual(handle(self.context("S03", domain="other"),
                                {"id": "Atlas", "edition": "edition-1"})["subjects"], [])

    def test_profile_revision_conflicts_and_invalid_windows_are_atomic(self):
        first = self.profile("Atlas")["profile"]
        for revision, grants, code in (
            (0, ["read"], 409),
            (1, [{"use": "read", "startsAt": "2027-02-01T00:00:00Z", "expires": "2027-01-01T00:00:00Z"}], 400),
        ):
            with self.assertRaises(Problem) as failure:
                self.profile("Atlas", revision=revision, grants=grants)
            self.assertEqual(failure.exception.status, code)
        second = self.profile("Atlas", revision=1, classification="doubtful")["profile"]
        self.assertEqual(second["previous"], first["revision"])
        self.assertNotEqual(second["decisionId"], first["decisionId"])
        self.assertEqual(self.context().get("source_profile", first["id"], 1), first)
        other = self.profile("Atlas", domain="other")["profile"]
        self.assertNotEqual(second["id"], other["id"])

    def test_check_uses_stored_record_and_independent_inspection(self):
        self.passage("paper", upstream=["paper"])
        row = self.store_subject(["paper"])
        review = self.assess(row, ["paper"], ["paper"])
        fake = dict(row, claims=[dict(row["claims"][0], kind="attribution")])
        self.assertIn("cyclic_lineage", self.refusal(fake, review["assessment"]))
        assessment = deepcopy(review["assessment"])
        assessment["actor"]["controller"] = AUTHOR["controller"]
        self.assertIn("independent", self.refusal(row, assessment))

    def test_inspected_contradiction_blocks_approval(self):
        self.passage("support")
        self.passage("counter")
        row = self.store_subject(["support"], attachments=[
            {"evidenceId": "counter", "claimId": "claim", "role": "contradiction"}])
        review = self.assess(row, ["support"], ["support", "counter"])
        self.assertIn("ambiguous", self.refusal(row, review["assessment"]))

    def test_no_claim_subjects_keep_affirmative_assessment_path(self):
        ctx = self.context(actor=AUTHOR)
        row = ctx.save("plan", "programme", {"claims": [], "status": "pending", "authorController": "author"})
        snapshot = evidence_snapshot(ctx, row)
        result = check(ctx, "plan", row, {"recommendation": "approve", "evidence": snapshot,
                                         "actor": REVIEWER, "findings": {}})
        self.assertEqual(result["parts"], [])


if __name__ == "__main__":
    unittest.main()

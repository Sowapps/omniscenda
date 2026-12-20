"""Offline regression checks for the V1 evidence module."""

import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))

from requests_evidence import assess_request, review_links, revise_source_profile, source_use


NOW = "2026-12-20T08:30:00Z"
SCOPE = {"period": "2035", "unit": "mm"}
BODY = {"text": "Quel résultat a été mesuré ?", "locale": "fr",
        "context": {"domain": "optics"}, "intendedUse": "reference"}


def passage(identifier, digit, *, upstream=(), origin=None, custody="retained"):
    return {"id": identifier, "source": identifier, "edition": "1", "digest": digit * 64,
            "locator": "p. 1", "upstream": list(upstream), "origin": origin,
            "custody": custody, "authenticated": True}


def profile(row, *, grants=("read", "store", "reference"), restrictions=(), revision=1):
    return {"source": row["source"], "edition": row["edition"], "revision": revision,
            "previous": revision - 1 or None, "decisionId": f"{row['id']}-decision-{revision}",
            "reason": "The authorized source-use decision was recorded.",
            "grants": [{"use": use} for use in grants], "restrictions": list(restrictions)}


def reference(row):
    return {"evidence": row["id"], **{key: row[key] for key in ("edition", "digest", "locator")}}


def link(row, *origins, role="support", basis="observation"):
    return {**reference(row), "role": role, "basis": basis, "scope": SCOPE.copy(),
            "inspectedOrigins": [reference(origin) for origin in origins]}


def fact(identifier, *links, kind="fact", verdict="supported"):
    claim = "The lab reported a 24 mm result." if kind == "attribution" else "The result was 24 mm."
    binding = {"subject": "synthetic-optics", "revision": 3, "claim": claim, "scope": SCOPE.copy()}
    return {"id": identifier, "target": "target-" + identifier, "binding": binding,
            "kind": kind, "protected": False, "relatedProtected": False,
            "assessment": {"binding": deepcopy(binding), "kind": kind, "author": "author",
                           "reviewer": "reviewer", "independence": "verified",
                           "verdict": verdict, "reason": "The passages were inspected.", "links": list(links)}}


def receipt(facts, evidence, profiles=None, body=BODY):
    qualification = {"requestId": "request-1", "requestRevision": 2, "assessmentId": "assessment-1",
                     "guideRevision": "guide-7", "facts": facts}
    if profiles is None:
        profiles = [profile(row) for row in evidence]
    return assess_request(body, qualification, evidence, profiles, now=NOW)


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.primary = passage("lab-log", "a", origin="observation-1")
        self.independent = passage("second-lab", "b", origin="observation-2")
        self.article = passage("article", "c", upstream=["lab-log"], custody="external")

    def test_request_receipt_positive_and_immutable(self):
        facts = [fact("measurement", link(self.article, self.primary),
                      link(self.independent, self.independent))]
        evidence = [self.article, self.primary, self.independent]
        before = deepcopy((facts, evidence, BODY))
        result = receipt(facts, evidence)
        self.assertEqual((facts, evidence, BODY), before)
        self.assertEqual(result["gaps"], [])
        self.assertEqual(result["request"], BODY)
        self.assertEqual(result["requestRevision"], 2)
        part = result["parts"][0]
        self.assertEqual(part["verdict"], "supported")
        self.assertTrue(part["delegatedReviewReady"])
        self.assertEqual(part["originGroups"]["support"], [["observation-1"], ["observation-2"]])
        self.assertEqual(json.loads(json.dumps(result)), result)
        result["request"]["context"].clear()
        self.assertEqual(BODY["context"], {"domain": "optics"})

    def test_common_origins_and_shared_data_analysis(self):
        mirror = passage("mirror", "a", origin="mirror-origin")
        same_observation = passage("reprinted-log", "d", origin="observation-1")
        relay = passage("relay", "e", upstream=["article"])
        findings = [link(relay, self.primary), link(mirror, mirror), link(same_observation, same_observation)]
        analysis = link(self.article, self.primary, basis="analysis")
        evidence = [self.article, self.primary, mirror, same_observation, relay]
        first, second = receipt([fact("fact", *findings, analysis), fact("analysis", analysis)], evidence)["parts"]
        self.assertEqual(first["originGroups"]["support"], [["mirror-origin", "observation-1"]])
        self.assertEqual(first["originGroups"]["analysis"], [["observation-1"]])
        self.assertEqual(second["verdict"], "insufficient")

    def test_citation_cycle_preserves_independent_attribution(self):
        first = passage("paper", "e", upstream=["summary"])
        second = passage("summary", "f", upstream=["paper"])
        result = receipt([fact("claimed", link(first)), fact("attributed", link(first, basis="attribution"),
                                                           kind="attribution")], [first, second])
        claim, attribution = result["parts"]
        self.assertEqual(claim["links"][0]["issues"], [{"reason": "cyclic_lineage"}])
        self.assertEqual(claim["verdict"], "insufficient")
        self.assertEqual(attribution["verdict"], "supported")
        self.assertEqual(result["gaps"], [{"id": "claimed", "target": "target-claimed", "reason": "insufficient"}])

    def test_missing_and_partially_inspected_lineage(self):
        missing = receipt([fact("missing", link(self.article))], [self.article])["parts"][0]
        self.assertEqual(missing["links"][0]["issues"],
                         [{"reason": "missing_lineage", "evidence": ["lab-log"]}])
        combined = passage("combined", "f", upstream=["lab-log", "second-lab"])
        rows = [combined, self.primary, self.independent]
        partial = receipt([fact("partial", link(combined, self.primary))], rows)["parts"][0]
        self.assertEqual(partial["verdict"], "insufficient")
        self.assertEqual(partial["links"][0]["issues"],
                         [{"reason": "origin_not_inspected", "evidence": "second-lab"}])

    def test_use_conditions_and_rights_history(self):
        initial = profile(self.primary, grants=("read",))
        initial["grants"].append({"use": "quote", "scope": {"period": "2035"},
                                  "startsAt": NOW, "expires": "2026-12-21T08:30:00Z"})
        history = revise_source_profile([], initial, expected_revision=None)
        self.assertEqual(source_use(self.primary, initial, "quote", SCOPE, now=NOW)["verdict"], "allowed")
        self.assertEqual(source_use(self.primary, initial, "quote", {"period": 2035}, now=NOW)["verdict"], "held")
        self.assertEqual(source_use(self.primary, initial, "quote", SCOPE,
                                    now="2026-12-21T08:30:00Z")["verdict"], "held")
        restricted = profile(self.primary, revision=2, restrictions=[
            {"use": "read", "scope": SCOPE.copy(), "reviewAt": "2026-12-19T08:30:00Z"},
        ])
        history = revise_source_profile(history, restricted, expected_revision=1)
        self.assertEqual(source_use(self.primary, restricted, "read", SCOPE, now=NOW)["verdict"], "denied")
        self.assertEqual(source_use(self.primary, restricted, "read", {}, now=NOW)["verdict"], "allowed")
        restored = profile(self.primary, revision=3)
        latest = revise_source_profile(history, restored, expected_revision=2)
        self.assertEqual([entry["revision"] for entry in latest], [1, 2, 3])
        self.assertEqual([entry["revision"] for entry in history], [1, 2])
        self.assertEqual(source_use(self.primary, latest[-1], "read", SCOPE, now=NOW)["verdict"], "allowed")
        with self.assertRaisesRegex(ValueError, "stale"):
            revise_source_profile(history, restored, expected_revision=1)

    def test_no_decisive_fact_if_only_external_or_revoked(self):
        for changed in (dict(self.primary, custody="external"), dict(self.primary, revoked=True)):
            with self.subTest(changed=changed):
                part = receipt([fact("held", link(self.article, changed))], [self.article, changed])["parts"][0]
                self.assertEqual(part["verdict"], "insufficient")
        result = receipt([fact("quote", link(self.primary, self.primary))], [self.primary],
                         body=dict(BODY, intendedUse="quote"))["parts"][0]
        self.assertEqual(result["verdict"], "insufficient")
        self.assertEqual(result["links"][0]["uses"][-1]["reason"], "no_current_grant")

    def test_scope_and_revision_are_exact(self):
        wrong_scope = link(self.primary, self.primary)
        wrong_scope["scope"]["period"] = "2036"
        wrong_edition = link(self.primary, self.primary)
        wrong_edition["edition"] = "0"
        stale = fact("stale", link(self.primary, self.primary))
        stale["assessment"]["binding"]["revision"] -= 1
        parts = receipt([fact("scope", wrong_scope), fact("edition", wrong_edition), stale],
                        [self.primary])["parts"]
        self.assertEqual([part["verdict"] for part in parts], ["insufficient"] * 3)
        self.assertEqual(parts[0]["links"][0]["issues"], [{"reason": "scope_mismatch"}])
        self.assertEqual(parts[1]["links"][0]["issues"], [{"reason": "stale_or_missing_passage"}])
        self.assertEqual(parts[2]["assessmentStatus"], "stale_binding")

    def test_adverse_findings_recusal_and_protected_relations(self):
        supporting = link(self.primary, self.primary)
        opposing = link(self.independent, self.independent, role="contradict")
        recused = fact("recused", supporting)
        recused["assessment"]["independence"] = "recused"
        self_review = fact("self", supporting)
        self_review["assessment"]["reviewer"] = self_review["assessment"]["author"]
        protected = dict(fact("protected", supporting), relatedProtected=True)
        unknown = fact("unknown", supporting)
        del unknown["protected"]
        parts = receipt([fact("conflict", supporting, opposing), fact("adverse", opposing, verdict="contradicted"),
                         fact("limited", supporting, verdict="insufficient"), recused, self_review,
                         protected, unknown], [self.primary, self.independent])["parts"]
        self.assertEqual([part["verdict"] for part in parts],
                         ["ambiguous", "contradicted", "insufficient", "insufficient", "insufficient",
                          "supported", "supported"])
        self.assertEqual(parts[3]["assessmentStatus"], "recused")
        self.assertEqual(parts[4]["assessmentStatus"], "independence_unverified")
        self.assertEqual(parts[5]["protection"], "protected_human_decision")
        self.assertEqual(parts[6]["protection"], "unknown_human_protection")
        self.assertFalse(any(part["delegatedReviewReady"] for part in parts))

    def test_review_impact_is_transitive_and_preserves_prior_decision(self):
        decision = {"decisionId": "approved-17", "factId": "claim", "revision": 3,
                    "evidence": ["article"], "protected": True, "relatedProtected": False}
        duplicate = dict(decision, evidence=["article", "second-lab"])
        unaffected = dict(decision, factId="other", evidence=["second-lab"])
        links = [decision, duplicate, unaffected]
        before = deepcopy(links)
        candidates = review_links(links, ["lab-log", "lab-log"], [self.article, self.independent])
        self.assertEqual(links, before)
        self.assertEqual(candidates, [{"decisionId": "approved-17", "factId": "claim", "revision": 3,
                                       "evidence": ["article", "second-lab"], "triggers": ["lab-log"],
                                       "dependencyIssues": [{"reason": "missing_lineage", "evidence": ["lab-log"]}],
                                       "protection": "protected_human_decision"}])

    def test_request_validates_optional_fields_and_ambiguous_snapshot(self):
        result = receipt([], [], body={"text": "A question", "locale": "en"})
        self.assertEqual(result["request"], {"text": "A question", "locale": "en"})
        with self.assertRaises(ValueError):
            receipt([], [], body=dict(BODY, context=[]))
        with self.assertRaises(ValueError):
            receipt([], [self.primary, self.primary])


if __name__ == "__main__":
    unittest.main()

"""Exercise the decision workflow against the private V1 revision store."""
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
import unittest

app = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(app / "bin"))
from v1_core import Context, Problem, connect
from v1_decisions import complete_publication, handle, open_review, publication_input
from v1_drafts import handle as drafts
from v1_operations import handle as operations

ACTIONS = [f"D{i:02}" for i in range(1, 20)]
AUTHOR = {"id": "ana", "controller": "author", "kind": "human", "actions": []}
REVIEWER = {"id": "bob", "controller": "reviewer", "kind": "agent", "actions": ACTIONS}
HUMAN = {"id": "cam", "controller": "validator", "kind": "human", "actions": ACTIONS}
AGENT = {"id": "dia", "controller": "automated", "kind": "agent", "actions": ACTIONS}


def editorial_agent(key, role, actions):
    return {"id": key, "controller": key, "kind": "agent", "editorialRole": role, "actions": actions}


class DecisionsTest(unittest.TestCase):
    def setUp(self):
        working_root = Path(os.environ.get("V1_DECISIONS_TEST_ROOT", ".")).resolve()
        home = self.enterContext(tempfile.TemporaryDirectory(dir=working_root))
        self.home = Path(home)
        self.db = connect(home)
        self.addCleanup(self.db.close)
        self.now = 1800000000

        def register_legacy(ctx):
            for actor in (REVIEWER, AGENT):
                ctx.save("actor", actor["id"], dict(actor, expires=None, suspensions={}), global_scope=True)
                ctx.save("grant", "grant-" + actor["id"], dict(principal=actor["id"], actions=["D04"],
                         issuedAt=ctx.now, expires=ctx.now + 86400, ceiling=0))
        self.transact(self.context("O03", dict(HUMAN, id="reviewer")), register_legacy)


    def context(self, op, actor=HUMAN, domain="music"):
        return Context(self.db, self.home, actor, op, domain=domain, now=self.now)

    def transact(self, ctx, callback):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            result = callback(ctx)
        except BaseException:
            self.db.rollback()
            raise
        self.db.commit()
        return result

    def call(self, op, data=None, actor=HUMAN, domain="music"):
        handler = operations if op in ("O15", "O16") else handle
        return self.transact(self.context(op, actor, domain), lambda ctx: handler(ctx, data or {}))

    def refused(self, status, op, data, actor=HUMAN, domain="music"):
        with self.assertRaises(Problem) as failure:
            self.call(op, data, actor, domain)
        self.assertEqual(failure.exception.status, status)

    def create(self, key="song", kind="proposal", with_evidence=True, cycle=False, cite_until=None):
        def seed(ctx):
            evidence = []
            if with_evidence:
                evidence = [f"{key}-evidence"]
                ctx.save("evidence", evidence[0], {
                    "source": "register", "edition": "edition1", "locator": "p. 7", "digest": "a" * 64, "authenticatedByController": "curator",
                    "status": "active", "origin": "original", "custody": "retained", "authenticated": True,
                    "rights": {"cite": True, "retain": True}, "upstream": evidence if cycle else [],
                    "expires": {"cite": cite_until},
                })
            row = ctx.save(kind, key, {
                "status": "pending", "authorController": AUTHOR["controller"], "evidence": evidence,
                "claims": [{"id": "claim", "text": "The date is recorded.", "evidence": evidence}]
                if with_evidence else [],
            })
            case = open_review(ctx, kind, row)
            self.assertEqual(open_review(ctx, kind, row), case)
            return case

        return self.transact(self.context("P08", AUTHOR), seed)

    def claim(self, case, duration=60, actor=REVIEWER):
        return self.call("D02", {"id": case["id"], "revision": case["revision"], "duration": duration}, actor)

    def assessment_input(self, case, recommendation="approve", refs=None):
        evidence = [case["subjectId"] + "-evidence"] if refs is None else refs
        return {"id": case["id"], "revision": case["revision"], "assignmentId": case["assignment"]["id"],
                "reason": "The record was consulted.", "recommendation": recommendation,
                "evidenceInspected": evidence, "findings": [
                    {"claimId": "claim", "verdict": "supported", "reason": "The date matches.", "evidence": evidence}
                ] if evidence else []}

    def assess(self, case, recommendation="approve", refs=None):
        claimed = self.claim(case)
        return self.call("D04", self.assessment_input(claimed, recommendation, refs), REVIEWER)

    def item(self, case, outcome="approve"):
        return {"kind": case["kind"], "subjectId": case["subjectId"], "revision": case["subjectRevision"],
                "reviewId": case["id"], "reviewRevision": case["revision"], "outcome": outcome}

    def record(self, case, outcome="approve", actor=HUMAN, predecessor=None, effective_at=None):
        preview = self.call("D06", self.item(case, outcome), actor)
        self.assertEqual(preview["status"], "ready", preview)
        data = {"previewId": preview["id"], "reason": "Reviewed determination."}
        if predecessor:
            data["id"] = predecessor
        if effective_at is not None:
            data["effectiveAt"] = effective_at
        return self.call("D12" if predecessor else "D07", data, actor)

    def application(self, decision):
        return {"id": decision["id"], "decisionId": decision["id"], "revision": decision["subjectRevision"]}

    def reopen(self, decision, rev, *, actor=HUMAN, **extra):
        data = {"id": decision["id"], "revision": rev, "configurationRevision": 0,
                "requestId": "new-look", "reason": "A reasoned request for a second look.",
                "scope": "replacement", **extra}
        return self.call("D11", data, actor)

    def withdraw_evidence(self, key):
        ctx = self.context("P13")
        return self.transact(ctx, lambda tx: tx.save("evidence", key, {
            "status": "restricted", "digest": "a" * 64, "authenticatedByController": "curator", "rights": {"cite": False, "retain": False}
        }, 1))

    def test_end_to_end_and_protected_replacement(self):
        case = self.create()
        self.assertEqual(self.call("D01", {"conflict": False}, REVIEWER)["items"][0]["review"], case)
        self.assertEqual(self.call("D03", {"id": case["id"]})["subject"]["id"], "song")
        decision = self.record(self.assess(case))
        result = self.call("D13", self.application(decision))
        self.assertEqual(result["subject"]["status"], "approved")
        self.assertEqual(self.call("D13", self.application(decision)), result)
        self.assertEqual(self.call("D08", {"status": "applied"})["items"][0]["id"], decision["id"])
        self.assertEqual(len(self.call("D14", {"id": decision["id"]})["items"]), 2)
        challenge = self.call("D10", {"id": decision["id"], "reason": "Question the date."}, AGENT)
        self.assertEqual(self.call("D09", {"id": decision["id"]})["effectiveDecisionId"], decision["id"])
        reopened = self.reopen(decision, 2, challengeId=challenge["id"])
        self.assertEqual(self.reopen(decision, 2, challengeId=challenge["id"])["review"], reopened["review"])
        assessed = self.assess(reopened["review"], "decline")
        blocked = self.call("D06", self.item(assessed, "decline"), AGENT)
        self.assertEqual(blocked["reason"], "Protected human decision.")
        successor = self.record(assessed, "decline", predecessor=decision["id"])
        self.assertEqual(self.call("D09", {"id": successor["id"]})["effectiveDecisionId"], decision["id"])
        effects = self.call("D14", {"id": decision["id"], "target": "wiki"})["items"]
        self.assertEqual(effects[0]["status"], "superseded")
        self.assertEqual(self.call("D13", self.application(successor))["subject"]["status"], "declined")

    def test_revoked_legacy_agent_review_cannot_support_a_decision(self):
        assessed = self.assess(self.create("legacy-revocation", "plan", False), refs=[])
        validator = editorial_agent("agent-validator", "validator", ["D06", "D07", "D13"])
        decision = self.record(assessed, actor=validator)

        def revoke(ctx):
            grant = ctx.get("grant", "grant-bob")
            ctx.save("grant", grant["id"], dict(grant, revokedAt=ctx.now), grant["revision"])

        self.transact(self.context("O08"), revoke)
        self.refused(403, "D13", self.application(decision), validator)

    def test_dedicated_agents_submit_decide_and_independently_reassess(self):
        author = editorial_agent("agent-author", "author", ["P03", "P07", "P08", "P10", "D02"])
        verifier = editorial_agent("agent-verifier", "verifier", ["P14"])
        reviewer = editorial_agent("agent-reviewer", "reviewer", ["D02", "D04", "D06", "D11"])
        validator = editorial_agent("agent-validator", "validator",
                                    ["D02", "D03", "D06", "D07", "D11", "D12", "D13", "D15"])
        fresh_reviewer = dict(reviewer, id="fresh-reviewer", controller="fresh-reviewer")

        def register(ctx):
            for actor in (reviewer, fresh_reviewer):
                ctx.save("actor", actor["id"], dict(actor, expires=None, suspensions={}), global_scope=True)
                ctx.save("grant", "grant-" + actor["id"], {
                    "principal": actor["id"], "actions": ["D04"], "ceiling": 0,
                    "issuedAt": ctx.now, "expires": ctx.now + 600,
                })

        self.transact(self.context("O03"), register)

        def contribute(op, actor, data):
            return self.transact(self.context(op, actor), lambda ctx: drafts(ctx, data))

        rights = {"cite": True, "retain": True, "display": False, "translate": False, "redistribute": False}
        evidence = contribute("P10", author, {"source": "Register", "edition": "1", "locator": "p. 7",
                                             "digest": "a" * 64, "custody": "retained", "origin": "record",
                                             "rights": rights})
        evidence_id = evidence["evidenceId"]
        contribute("P14", verifier, {"id": evidence_id, "revision": evidence["revision"],
                                     "restrictionId": evidence["verificationId"], "rights": rights,
                                     "reason": "Independent verification", "verification": "custody-reference"})
        draft = contribute("P03", author, {"statement": "The date is recorded.", "claims": [
            {"id": "claim", "text": "The date is recorded.", "evidence": [evidence_id]}
        ]})
        self.assertEqual(draft["authorController"], author["id"])
        checked = contribute("P07", author, {"id": draft["id"], "revision": draft["revision"]})
        submitted = contribute("P08", author, {"id": draft["id"], "revision": draft["revision"],
                                              "checkId": checked["checkId"]})
        case = self.context("D02", reviewer).get("review", submitted["reviewId"])
        claim_input = {"id": case["id"], "revision": case["revision"], "duration": 60}
        for actor in (author, validator, dict(reviewer, actions=[]), dict(reviewer, controller=author["id"])):
            self.refused(403, "D02", claim_input, actor)
        claim = self.claim(case, actor=reviewer)
        assessed = self.call("D04", self.assessment_input(claim, refs=[evidence_id]), reviewer)
        self.assertEqual(assessed["assessment"]["actor"]["editorialRole"], "reviewer")
        self.refused(403, "D06", self.item(assessed), reviewer)
        decision = self.record(assessed, actor=validator)
        self.assertEqual(decision["authority"]["editorialRole"], "validator")
        self.refused(403, "D13", self.application(decision), dict(validator, actions=["D13"]))
        self.refused(403, "D13", self.application(decision), dict(validator, editorialRole="reviewer"))
        def set_suspensions(ctx, scopes):
            account = ctx.get("actor", reviewer["id"], global_scope=True)
            ctx.save("actor", reviewer["id"], dict(account, suspensions=scopes),
                     account["revision"], global_scope=True)

        self.transact(self.context("O04"), lambda ctx: set_suspensions(ctx, {"music": {}}))
        self.refused(403, "D13", self.application(decision), validator)
        self.transact(self.context("O05"), lambda ctx: set_suspensions(ctx, {}))
        applied = self.call("D13", self.application(decision), validator)
        self.assertEqual(applied["subject"]["status"], "approved")
        self.assertTrue(self.call("D03", {"id": case["id"]}, validator)["canReopen"])

        resumed = self.reopen(decision, applied["subject"]["revision"], actor=validator)
        self.assertEqual(resumed, self.reopen(decision, applied["subject"]["revision"], actor=validator))
        self.assertEqual(resumed["review"]["openedBy"]["id"], validator["id"])
        second = resumed["review"]
        self.refused(403, "D02", {"id": second["id"], "revision": second["revision"], "duration": 60}, reviewer)
        fresh = self.claim(second, actor=fresh_reviewer)
        assessed = self.call("D04", self.assessment_input(fresh, "decline", refs=[evidence_id]), fresh_reviewer)
        self.assertEqual(self.call("D06", self.item(assessed, "exclude"), validator)["reason"],
                         "Permanent exclusions require human authority.")
        successor = self.record(assessed, "decline", actor=validator, predecessor=decision["id"])
        self.refused(409, "D13", self.application(decision), validator)
        latest = self.call("D13", self.application(successor), validator)
        self.assertEqual(latest["subject"]["status"], "declined")

        intervention = self.reopen(successor, latest["subject"]["revision"])
        human_assessment = self.assess(intervention["review"], "approve", refs=[evidence_id])
        human = self.record(human_assessment, actor=HUMAN, predecessor=successor["id"])
        human_applied = self.call("D13", self.application(human))
        self.assertFalse(self.call("D03", {"id": case["id"]}, validator)["canReopen"])
        with self.assertRaisesRegex(Problem, "Protected human decision"):
            self.reopen(human, human_applied["subject"]["revision"], actor=validator, requestId="human-recheck")
        wiki = next(item for item in human_applied["effects"] if item["target"] == "wiki")
        failed = self.transact(self.context("local"), lambda ctx: complete_publication(
            ctx, wiki["id"], wiki["revision"], "Synthetic projection failure"))
        self.refused(403, "D15", {"id": human["id"], "receiptId": failed["id"],
                                "revision": failed["revision"], "reason": "Retry projection"}, validator)

    def test_superseded_unapplied_decision_and_future_effect(self):
        first = self.record(self.assess(self.create("old", "plan", False), refs=[]), actor=AGENT)
        reopened = self.reopen(first, 1)
        second = self.record(self.assess(reopened["review"], "decline", refs=[]), "decline",
                             predecessor=first["id"], effective_at=self.now + 5)
        self.refused(409, "D13", self.application(first), AGENT)
        self.refused(409, "D13", self.application(second))
        self.now += 5
        self.assertEqual(self.call("D13", self.application(second))["subject"]["status"], "declined")

    def test_independence_release_expiry_and_domain(self):
        case = self.create()
        params = {"id": case["id"], "revision": case["revision"], "duration": 30}
        shared = dict(REVIEWER, controller=AUTHOR["controller"])
        self.refused(403, "D02", params, shared)
        self.refused(404, "D02", params, REVIEWER, domain="science")
        claimed = self.claim(case, duration=2)
        self.refused(409, "D02", dict(params, revision=claimed["revision"]), AGENT)
        recused = self.call("D05", {"id": case["id"], "revision": claimed["revision"],
                                  "assignmentId": claimed["assignment"]["id"], "reason": "Recusal.",
                                  "disposition": "recusal"}, REVIEWER)
        self.assertEqual(recused["release"]["disposition"], "recusal")
        assessed = self.assess(recused)
        same_controller = dict(HUMAN, controller=REVIEWER["controller"])
        self.assertEqual(self.call("D06", self.item(assessed), same_controller)["status"], "blocked")
        decision = self.record(assessed)
        self.refused(403, "D13", self.application(decision), dict(HUMAN, actions=["D13"]))
        self.now += 60
        self.refused(409, "D13", self.application(decision))

    def test_abstention_requeues_review_and_preserves_history(self):
        first = self.record(self.assess(self.create("abstention", "plan", False), refs=[]))
        reopened = self.reopen(first, 1)
        claimed = self.claim(reopened["review"])
        abstained = self.call("D04", self.assessment_input(claimed, "abstain", []), REVIEWER)
        self.assertEqual(abstained["status"], "queued")
        self.assertIsNone(abstained["assignment"])
        self.assertEqual(abstained["assessment"]["recommendation"], "abstain")
        detail = self.call("D03", {"id": abstained["id"]}, REVIEWER)
        self.assertFalse(detail["assessmentCurrent"])
        self.assertEqual(detail["controllingDecisionId"], first["id"])
        eligible = self.call("D01", {"conflict": False}, AGENT)["items"]
        self.assertIn(abstained["id"], [item["review"]["id"] for item in eligible])
        job_id = reopened["job"]["id"]
        job = self.call("O15", {"id": job_id}, dict(HUMAN, actions=["O15"]))["job"]
        self.assertEqual((job["status"], job["attempts"]), ("queued", 1))
        self.assertEqual(job["result"]["reviewRevision"], abstained["revision"])
        claimed_again = self.claim(abstained, actor=AGENT)
        self.refused(403, "D04", self.assessment_input(claimed_again, "decline", []), REVIEWER)
        assessed = self.call("D04", self.assessment_input(claimed_again, "decline", []), AGENT)
        job = self.call("O15", {"id": job_id}, dict(HUMAN, actions=["O15"]))["job"]
        self.assertEqual((job["status"], job["attempts"]), ("completed", 2))
        self.assertEqual(job["result"]["reviewRevision"], assessed["revision"])
        self.assertEqual(self.context("D03").get("review", abstained["id"], abstained["revision"]), abstained)
        self.now += 60
        self.refused(409, "D02", {"id": assessed["id"], "revision": assessed["revision"], "duration": 30}, AGENT)

    def test_admin_stop_blocks_reassessment_claim_and_submission(self):
        first = self.record(self.assess(self.create("stop", "plan", False), refs=[]))
        stopper = dict(HUMAN, actions=["O15", "O16"])
        for state in ("queued", "running"):
            with self.subTest(state=state):
                reopened = self.reopen(first, 1, requestId="stop-" + state)
                case = self.claim(reopened["review"], duration=2) if state == "running" else reopened["review"]
                job_id = reopened["job"]["id"]
                job = self.call("O15", {"id": job_id}, stopper)["job"]
                stop = self.call("O16", {"id": job_id, "revision": job["revision"], "reason": "Pause."}, stopper)
                self.assertTrue(stop["confirmed"])
                self.assertEqual(stop["job"]["status"], "stopped")
                self.assertEqual(self.call("O16", {"id": job_id, "revision": stop["job"]["revision"],
                                                  "reason": "Again."}, stopper), stop)
                for actor, permitted in ((HUMAN, False), (dict(REVIEWER, actions=ACTIONS + ["O15"]), False),
                                         (dict(HUMAN, actions=ACTIONS + ["O15"]), True)):
                    detail = self.call("D03", {"id": case["id"]}, actor)
                    self.assertEqual(detail["canTrackJob"], permitted)
                    self.assertFalse(detail["reviewActive"])
                if state == "running":
                    self.refused(409, "D04", self.assessment_input(case, "decline", []), REVIEWER)
                blocked = self.call("D01", {"conflict": True}, REVIEWER)["items"]
                conflicts = {item["review"]["id"]: item["conflicts"] for item in blocked}
                self.assertEqual(conflicts[case["id"]], ["case-closed"])
                if state == "running":
                    self.now += 2
                eligible = self.call("D01", {"conflict": False}, AGENT)["items"]
                self.assertNotIn(case["id"], [item["review"]["id"] for item in eligible])
                self.refused(409, "D02", {"id": case["id"], "revision": case["revision"], "duration": 30}, AGENT)
                self.assertEqual(self.context("D03").get("review", case["id"]), case)
                self.assertEqual(self.call("O15", {"id": job_id}, stopper)["job"], stop["job"])

    def test_expired_citation_hidden_from_review_and_decision_history(self):
        assessed = self.assess(self.create(cite_until=self.now + 5))
        decision = self.record(assessed)
        for offset in (4, 1):
            self.now += offset
            for op, key in (("D03", assessed["id"]), ("D09", decision["id"])):
                detail = self.call(op, {"id": key})
                assessment = detail["review"]["assessment"] if op == "D03" else detail["assessment"]
                evidence = assessment["evidence"]["items"]["song-evidence"]
                if op == "D03":
                    self.assertEqual(detail["evidence"]["items"]["song-evidence"], evidence)
                if offset == 4:
                    self.assertEqual(evidence["locator"], "p. 7")
                else:
                    self.assertEqual(evidence, {"revision": 1, "unavailable": True})

    def test_evidence_revision_and_current_eligibility(self):
        case = self.create("changed")
        claimed = self.claim(case)
        self.withdraw_evidence("changed-evidence")
        self.refused(409, "D04", self.assessment_input(claimed), REVIEWER)
        case = self.create()
        assessed = self.assess(case)
        preview = self.call("D06", self.item(assessed))
        with patch("v1_drafts.eligible", return_value=False):
            self.refused(409, "D07", {"previewId": preview["id"], "reason": "Approval."})

        decision = self.record(assessed)
        self.withdraw_evidence("song-evidence")
        self.refused(409, "D13", self.application(decision))
        detail = self.call("D09", {"id": decision["id"]})
        self.assertEqual(detail["assessment"]["evidence"]["items"]["song-evidence"],
                         {"revision": 1, "unavailable": True})

    def test_adverse_findings_missing_verdict_and_cycles(self):
        case = self.create()
        claimed = self.claim(case)
        assessment = self.assessment_input(claimed)
        self.refused(400, "D04", dict(assessment, findings=[]), REVIEWER)
        assessment["findings"][0]["verdict"] = "contradicted"
        assessed = self.call("D04", assessment, REVIEWER)
        self.assertEqual(self.call("D06", self.item(assessed))["status"], "blocked")
        declined = self.record(assessed, "decline")
        self.assertEqual(self.call("D13", self.application(declined))["subject"]["status"], "declined")
        cyclic = self.assess(self.create("cycle", cycle=True))
        self.assertEqual(self.call("D06", self.item(cyclic))["status"], "blocked")

    def test_wiki_receipt_failure_and_reconciliation(self):
        decision = self.record(self.assess(self.create()))
        result = self.call("D13", self.application(decision))
        local, wiki = result["effects"]
        adapter = self.context("wiki-project")
        fetched = self.transact(adapter, lambda ctx: publication_input(ctx, wiki["id"]))
        self.assertEqual(fetched["subject"], result["subject"])
        failed = self.transact(adapter, lambda ctx:
                               complete_publication(ctx, wiki["id"], wiki["revision"], error="Wiki unavailable."))
        self.refused(409, "D15", {"id": decision["id"], "receiptId": local["id"], "revision": 1})
        retry = self.call("D15", {"id": decision["id"], "receiptId": failed["id"],
                                 "revision": failed["revision"], "reason": "Wiki is available."})
        self.assertEqual(retry["status"], "queued")
        done = self.transact(adapter, lambda ctx: complete_publication(ctx, retry["id"], retry["revision"]))
        self.assertEqual(done["attempts"], 2)
        self.assertEqual([item["status"] for item in self.call("D14", {"id": decision["id"]})["items"]],
                         ["completed", "completed"])

    def test_batch_isolation_and_frozen_sample(self):
        items = [self.item(self.assess(self.create(key, "result", False), refs=[]), outcome)
                 for key, outcome in (("x", "approve"), ("y", "approve"), ("z", "decline"))]
        batch = self.call("D18", {"items": items, "limit": 4, "rule": "independent-items-v1"})
        case = self.context("A13", AUTHOR).get("result", "y")
        self.transact(self.context("A13", AUTHOR),
                      lambda ctx: ctx.save("result", "y", dict(case, status="withdrawn"), 1))
        data = {"batchId": batch["id"], "digest": batch["digest"], "items": [
            {"kind": item["kind"], "subjectId": item["subjectId"], "reason": "Each case reviewed."}
            for item in items
        ]}
        job = self.call("D19", data)
        self.assertEqual([item["status"] for item in job["result"]["items"]], ["recorded", "refused", "recorded"])
        self.assertEqual(self.call("D19", data), job)
        decision = self.context("D09").get("decision", job["result"]["items"][0]["decisionId"])
        self.assertEqual(self.call("D13", self.application(decision))["subject"]["status"], "approved")
        params = {"from": self.now - 1, "to": self.now + 1, "size": 2, "seed": "seed"}
        sample = self.call("D16", params)
        self.assertEqual(sample["selection"], self.call("D16", params)["selection"])
        self.assertIsNone(self.call("D17", {"id": sample["id"]})["populationCorrectionRate"])
        reopened = self.reopen(decision, 2, sampleId=sample["id"])
        assessment = self.assess(reopened["review"], "decline", refs=[])
        successor = self.record(assessment, "decline", predecessor=decision["id"])
        self.call("D13", self.application(successor))
        result = self.call("D17", {"id": sample["id"]})
        self.assertEqual((result["completed"], result["corrections"]), (1, 1))
        self.assertEqual(result["sample"]["selectedIds"], sample["selectedIds"])
        historical = self.call("D16", dict(params, decisionIds=[decision["id"]]))
        self.assertEqual(historical["selectedIds"], [decision["id"]])
        detail = self.call("D09", {"id": decision["id"]})
        self.assertEqual(detail["controllingDecisionId"], successor["id"])
        self.refused(409, "D11", {"id": decision["id"], "revision": detail["currentSubjectRevision"],
                                "configurationRevision": 0, "requestId": "historical-review",
                                "reason": "Sample reassessment.", "sampleId": historical["id"]})

    def test_dependency_preview_and_comparison_only(self):
        case = self.assess(self.create())
        decision = self.record(case)
        detail = self.call("D03", {"id": case["id"],
                                   "dependency": {"kind": "edition", "value": "edition1"}})
        self.assertEqual(detail["dependencyAnalysis"]["eligible"][0]["decisionId"], decision["id"])
        reopened = self.reopen(decision, 1, scope="comparison",
                               dependency=detail["dependencyAnalysis"]["dependency"],
                               dependencyDigest=detail["dependencyDigest"])
        compared = self.assess(reopened["review"], "decline")
        self.assertEqual(self.call("D06", self.item(compared, "decline"))["status"], "blocked")
        self.assertIsNone(self.call("D09", {"id": decision["id"]})["effectiveDecisionId"])
        comparison = self.call("D03", {"id": compared["id"]})["comparison"]
        self.assertEqual((comparison["previousOutcome"], comparison["recommendation"]), ("approve", "decline"))

    def test_application_after_configuration_change(self):
        reviewed = self.assess(self.create("configuration", "plan", False), refs=[])
        decision = self.record(reviewed)
        self.transact(self.context("configuration"), lambda ctx: ctx.save(
            "adjudication_settings", "current", {"policyId": "new-policy"}))
        self.refused(409, "D13", self.application(decision))
        self.refused(409, "D11", {"id": decision["id"], "revision": 1, "configurationRevision": 0,
                               "requestId": "stale-configuration", "reason": "Reassess."})
        reopened = self.reopen(decision, 1, configurationRevision=1)
        self.assertEqual(reopened["job"]["settings"]["policyId"], "new-policy")


if __name__ == "__main__":
    unittest.main()

"""Replay the private draft/evidence workflow with the shared SQLite Context."""
import argparse
from decimal import Decimal
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
from v1_core import Context, Problem, connect
from v1_drafts import create_proposal, eligible, handle


AUTHOR = {"id": "ana", "kind": "agent", "controller": "contributor"}
AUTHOR_PEER = {"id": "ana-peer", "kind": "human", "controller": "contributor"}
CURATOR = {"id": "liz", "kind": "human", "controller": "custodian"}
FOUNDER = {"id": "pat", "kind": "human", "controller": "founder", "founder": True}
READER = {"id": "zoe", "kind": "human", "controller": "reader"}
VERIFIER = {"id": "evidence-check", "kind": "agent", "controller": "evidence-check",
            "editorialRole": "verifier", "actions": ["P13", "P14"]}
RIGHTS = {"cite": True, "retain": True, "display": False, "translate": False, "redistribute": False}


def review_double(ctx, kind, row):
    assert kind == "proposal" and row["status"] == "pending"
    assert ctx.get("proposal", row["id"]) == row
    return ctx.save("review", "review-" + row["id"], {"subjectRevision": row["revision"]})


class DraftTests(unittest.TestCase):
    work_dir = None

    def setUp(self):
        directory = tempfile.TemporaryDirectory(dir=self.work_dir)
        self.addCleanup(directory.cleanup)
        self.home = directory.name
        self.db = connect(self.home)
        self.addCleanup(self.db.close)
        self.now = 1_798_016_400
        module = types.ModuleType("v1_decisions")
        module.open_review = review_double
        from v1_decisions import controlling
        module.controlling = controlling
        modules = patch.dict(sys.modules, {"v1_decisions": module})
        modules.start()
        self.addCleanup(modules.stop)

    def ctx(self, op, actor=AUTHOR, domain="optics"):
        return Context(self.db, self.home, actor, op, domain, self.now)

    def call(self, operation, data, actor=AUTHOR, domain="optics"):
        self.db.execute("BEGIN IMMEDIATE")
        with self.db:
            return handle(self.ctx(operation, actor, domain), data)

    def denied(self, status, operation, data, actor=AUTHOR, domain="optics"):
        with self.assertRaises(Problem) as failure:
            self.call(operation, data, actor, domain)
        self.assertEqual(failure.exception.status, status)

    def register(self, *, custody="retained", upstream=None, actor=AUTHOR, **extra):
        rights = dict(RIGHTS, retain=custody == "retained")
        metadata = {"source": "experiment", "edition": "edition-1", "locator": "table 4, row 2",
                    "digest": "a" * 64, "custody": custody, "upstream": upstream or [],
                    "origin": "laboratory", "rights": rights, **extra}
        return self.call("P10", metadata, actor)

    def verify(self, record, *, actor=CURATOR, rights=None, **extra):
        return self.call("P14", {"id": record["evidenceId"], "revision": record["revision"],
                                 "restrictionId": record["verificationId"], "rights": rights or RIGHTS,
                                 "reason": "Independent custody and use review",
                                 "verification": "custody-record-19", **extra}, actor)

    def add_proof(self):
        result = self.register()
        return self.verify(result)

    def check(self, row):
        return self.call("P07", {"id": row["id"], "revision": row["revision"]})

    def submit(self, check):
        return self.call("P08", {"id": check["proposalId"], "revision": check["revision"],
                                 "checkId": check["checkId"]})

    def restrict(self, evidence, operation, actor=FOUNDER):
        return self.call("P13", {"id": evidence["evidenceId"], "revision": evidence["revision"],
                                 "operation": operation, "reason": "Rights suspended",
                                 "reviewDate": "2027-01-02"}, actor)

    def restore_right(self, evidence, rights, actor=FOUNDER, **extra):
        return self.call("P14", {"id": evidence["evidenceId"], "revision": evidence["revision"],
                                 "restrictionId": evidence["restrictionId"], "rights": rights,
                                 "reason": "Independent rights review",
                                 "verification": "rights-record-20", **extra}, actor)

    def test_exact_measurement_and_private_original_receipt(self):
        proof = self.add_proof()
        literal = "9007199254740993.012345678900"
        request = json.loads('{"change":{"value":' + literal + '}}', parse_float=Decimal)
        request.update(proposal_id="P-" + "0" * 32, base="a" * 40,
                       target={"id": "measurement", "revision": "r3"}, sources=[proof["evidenceId"]])
        request["change"].update(kind="replace_measurement", unit="mm")
        first = self.call("P01", request)
        self.assertEqual(first["change"]["value"], literal)
        self.assertEqual(first["disposition"], "needs_qualification")
        self.assertEqual(first, self.call("P01", request))
        query = {"id": request["proposal_id"]}
        self.denied(404, "P02", query, READER)
        self.denied(404, "P02", query, FOUNDER)
        self.denied(404, "P02", query, domain="elsewhere")
        self.assertEqual(first, self.call("P02", query))
        self.restrict(proof, "retain")
        self.assertEqual(first, self.call("P02", query))
        request["change"]["value"] = Decimal("1.234567890123456789e-40")
        self.denied(409, "P01", request)
        request["proposal_id"] = "bad-exact"
        request["change"]["value"] = 1.25
        self.denied(400, "P01", request)

    def test_measurement_with_legacy_source_metadata(self):
        request = {"contract": "os-service/1", "proposal_schema": "os-proposal/1",
                   "operation": "submit_proposal", "proposal_id": "P-" + "a" * 32,
                   "base": "b" * 40, "target": {"id": "optics", "revision": "optics-r1"},
                   "change": {"kind": "replace_measurement", "value": "5e-7", "unit": "ms"},
                   "sources": [{"source_id": "experiment", "revision": "edition-1", "sha256": "a" * 64,
                                "role": "indispensable", "retention": "retain"}]}
        receipt = self.call("P01", request)
        self.assertEqual(receipt["disposition"], "hold")
        self.assertEqual(receipt["change"]["value"], "5e-7")

    def test_check_reports_competing_exact_measurements(self):
        proof = self.add_proof()
        request = {"proposal_id": "first", "base": "b" * 40,
                   "target": {"id": "optics", "revision": "optics-r1"},
                   "change": {"kind": "replace_measurement", "value": "1.2300", "unit": "ms"},
                   "sources": [proof["evidenceId"]]}
        first = self.call("P01", request)
        request.update(proposal_id="second", change=dict(request["change"], value="1.23"))
        self.call("P01", request)
        request.update(proposal_id="third", change=dict(request["change"], value="1.230000000000001"))
        third = self.call("P01", request)
        checked = self.check({"id": first["proposalId"], "revision": first["revision"]})
        self.assertEqual([item["proposalId"] for item in checked["contradictions"]], [third["proposalId"]])

    def test_a13_create_scope_and_filtered_queue(self):
        self.db.execute("BEGIN IMMEDIATE")
        with self.db:
            row = create_proposal(self.ctx("A13"), {"statement": "A first item", "owner": "forged",
                                                   "id": "forged", "authorController": "forged",
                                                   "time": "2026-12-20"})
        self.assertEqual(row["owner"], AUTHOR["id"])
        self.assertEqual(row["authorController"], AUTHOR["controller"])
        self.assertNotEqual(row["id"], "forged")
        again = self.call("P03", {"statement": "a  FIRST item", "time": "2026-12-21"})
        self.assertEqual(again["duplicateHints"], [row["id"]])
        self.assertEqual(self.call("P04", {"date": "2026-12-20"})["items"][0]["id"], row["id"])
        self.assertEqual(self.call("P04", {}, READER)["items"], [])
        self.assertEqual(len(self.call("P04", {"owner": AUTHOR["id"]}, FOUNDER)["items"]), 2)
        page = self.call("P04", {"limit": 1})
        self.assertEqual(self.call("P04", {"cursor": page["next"]})["items"][0]["id"], again["id"])
        self.denied(404, "P05", {"id": row["id"]}, READER)
        self.denied(404, "P05", {"id": row["id"]}, domain="elsewhere")
        self.denied(400, "P03", {"type": "correction", "statement": "Correction without base"})

    def test_revision_history_role_and_review_rollback(self):
        proof = self.add_proof()
        row = self.call("P03", {"statement": "Original wording"})
        blocked = self.check(row)
        self.assertFalse(blocked["eligible"])
        self.assertFalse(self.submit(blocked)["submitted"])
        changed = self.call("P06", {"id": row["id"], "revision": 1, "reason": "More exact",
                                    "replacement": {"statement": "New wording"}})["proposal"]
        self.denied(409, "P08", {"id": row["id"], "revision": 2, "checkId": blocked["checkId"]})
        attached = self.call("P12", {"id": row["id"], "revision": 2, "role": "support",
                                     "evidenceId": proof["evidenceId"]})
        row = attached["proposal"]
        self.assertEqual(row["claims"][0]["evidence"], [proof["evidenceId"]])
        old = self.call("P05", {"id": row["id"], "revision": 1})
        self.assertEqual(old["proposal"]["statement"], "Original wording")
        diff = self.call("P05", {"id": row["id"], "revision": changed["revision"]})["diff"]
        self.assertEqual(diff["statement"]["before"], "Original wording")
        checked = self.check(row)

        def fail(ctx, kind, item):
            review_double(ctx, kind, item)
            raise Problem(409, "Simulated review failure")

        with patch.object(sys.modules["v1_decisions"], "open_review", fail):
            self.denied(409, "P08", {"id": row["id"], "revision": row["revision"],
                                     "checkId": checked["checkId"]})
        self.assertEqual(self.ctx("P05").get("proposal", row["id"]), row)
        self.assertIsNone(self.ctx("P05").get("review", "review-" + row["id"], optional=True))
        submitted = self.submit(checked)
        self.assertTrue(submitted["submitted"])
        withdrawal = {"id": row["id"], "revision": submitted["revision"], "reason": "Author withdrew"}
        self.assertEqual(self.call("P09", withdrawal)["status"], "withdrawn")
        self.denied(409, "P09", withdrawal)

    def test_withdraw_returns_a_decision_committed_in_the_meantime(self):
        proof = self.add_proof()
        row = self.call("P03", {"statement": "A measured fact", "sources": [proof["evidenceId"]]})
        pending = self.submit(self.check(row))
        ctx = self.ctx("D13", FOUNDER)
        self.db.execute("BEGIN IMMEDIATE")
        with self.db:
            current = ctx.get("proposal", row["id"])
            ctx.save("proposal", row["id"], dict(current, status="approved", decisionId="decision-1"),
                     current["revision"])
        result = self.call("P09", {"id": row["id"], "revision": pending["revision"], "reason": "Correction"})
        self.assertEqual(result["decisionId"], "decision-1")
        self.assertEqual(result["status"], "approved")

    def test_independent_authentication_and_right_specific_inspection(self):
        record = self.register(authenticated=True, owner="forged", passage="omitted")
        key = record["evidenceId"]
        denied = self.call("P11", {"id": key, "purpose": "cite"})
        self.assertFalse(denied["authenticated"])
        self.assertNotIn("locator", denied)
        for actor in (AUTHOR, AUTHOR_PEER):
            request = {"id": key, "revision": 1, "restrictionId": record["verificationId"], "rights": RIGHTS,
                       "reason": "Verification request", "verification": "review-1"}
            self.denied(403, "P14", request, actor)
        after = self.verify(record)
        display = self.call("P11", {"id": key, "purpose": "display"})
        self.assertFalse(display["allowed"])
        self.assertIn("locator", display)
        self.assertNotIn("passage", display)
        self.denied(404, "P11", {"id": key}, CURATOR, "elsewhere")
        self.assertTrue(self.call("P11", {"id": key, "purpose": "cite"})["allowed"])
        self.assertEqual(after["revision"], 2)

    def test_restrictions_compose_and_separate_rights(self):
        proof = self.add_proof()
        first = self.restrict(proof, "cite")
        second = self.restrict(first, "cite", CURATOR)
        self.assertTrue(second["rights"]["retain"])
        self.assertFalse(second["rights"]["cite"])
        self.denied(403, "P14", {"id": proof["evidenceId"], "revision": second["revision"],
                                 "restrictionId": first["restrictionId"]}, CURATOR)
        self.denied(403, "P13", {"id": proof["evidenceId"], "revision": second["revision"]}, AUTHOR)
        restored_first = self.restore_right(dict(first, revision=second["revision"]), {"cite": True})
        self.assertFalse(restored_first["rights"]["cite"])
        self.assertTrue(self.restore_right(dict(second, revision=restored_first["revision"]),
                                           {"cite": True})["rights"]["cite"])

    def test_scoped_agent_verifier_preserves_independence_and_human_restrictions(self):
        registration = self.register()
        request = {"id": registration["evidenceId"], "revision": 1,
                   "restrictionId": registration["verificationId"], "rights": RIGHTS,
                   "reason": "Independent verification", "verification": "custody-record"}
        for actor in (dict(VERIFIER, actions=["P13"]), dict(VERIFIER, editorialRole="author"),
                      dict(VERIFIER, kind="service"), dict(VERIFIER, controller=AUTHOR["controller"])):
            self.denied(403, "P14", request, actor)
        self.denied(404, "P14", request, VERIFIER, "elsewhere")
        proof = self.verify(registration, actor=VERIFIER)
        registered_here = self.register(actor=VERIFIER)
        self.denied(403, "P14", dict(request, id=registered_here["evidenceId"],
                                     restrictionId=registered_here["verificationId"]), VERIFIER)
        own = self.restrict(proof, "cite", VERIFIER)
        human = self.restrict(own, "cite", CURATOR)
        restored = self.restore_right(dict(own, revision=human["revision"]), {"cite": True}, VERIFIER)
        self.assertFalse(restored["rights"]["cite"])
        with self.assertRaisesRegex(Problem, "Human evidence restrictions"):
            self.restore_right(dict(human, revision=restored["revision"]), {"cite": True}, VERIFIER)
        self.assertTrue(self.restore_right(dict(human, revision=restored["revision"]),
                                           {"cite": True}, CURATOR)["rights"]["cite"])
        self.denied(403, "P03", {"statement": "A verifier cannot write a draft."}, VERIFIER)

    def test_agent_restoration_preserves_human_refusal_and_replays(self):
        from v1_api import run

        proof = self.verify(self.register(), rights=dict(RIGHTS, cite=False))
        own = self.restrict(proof, "cite", VERIFIER)
        key = own["evidenceId"]
        request = {"op": "P14", "home": self.home, "public": False, "cli": True,
                   "token": "restore-cite", "body": json.dumps({
                       "domain": "optics", "id": key, "revision": own["revision"],
                       "restrictionId": own["restrictionId"], "rights": {"cite": True},
                       "reason": "Independent review", "verification": "rights-record-20"})}
        with patch("v1_api.identity", return_value=(VERIFIER, None)), patch(
                "v1_accounts.authorize", return_value=VERIFIER):
            restored = run(request)
            self.assertEqual(restored, run(request))
            with self.assertRaisesRegex(Problem, "Revision conflict"):
                run(dict(request, token="restore-cite-new"))
        self.assertFalse(restored["rights"]["cite"])
        self.assertIn("cite", restored["unresolved"])
        self.assertEqual(len(list(self.ctx("P11").scan("evidence_access"))), 4)
        exposed = self.call("P11", {"id": key})
        self.assertEqual(exposed["revision"], own["revision"] + 1)
        self.assertNotIn("locator", exposed)

        human = self.restrict(restored, "cite", CURATOR)
        self.assertTrue(self.restore_right(human, {"cite": True}, CURATOR)["rights"]["cite"])

    def test_agent_restoration_can_restore_a_permitted_use_within_the_human_expiry(self):
        end = self.now + 10
        proof = self.verify(self.register(), rights=dict(RIGHTS, display=True), validUntil=end)
        for requested, expected in ((self.now + 2, self.now + 2), (self.now + 20, end), (None, end)):
            with self.subTest(validUntil=requested):
                own = self.restrict(proof, "cite", VERIFIER)
                proof = self.restore_right(own, {"cite": True}, VERIFIER, validUntil=requested)
                self.assertTrue(proof["rights"]["cite"])
                self.assertEqual(self.ctx("P11").get("evidence", proof["evidenceId"])["expires"]["cite"], expected)

        unrelated = self.restrict(proof, "display", CURATOR)
        proof = self.restore_right(unrelated, {"display": True}, CURATOR)
        self.now = end
        self.assertFalse(self.call("P11", {"id": proof["evidenceId"]})["allowed"])
        self.assertTrue(self.call("P11", {"id": proof["evidenceId"], "purpose": "display"})["allowed"])
        own = self.restrict(proof, "cite", VERIFIER)
        proof = self.restore_right(own, {"cite": True}, VERIFIER)
        self.assertFalse(proof["rights"]["cite"])
        human = self.restrict(proof, "cite", CURATOR)
        self.assertTrue(self.restore_right(human, {"cite": True}, CURATOR)["rights"]["cite"])

    def test_legacy_human_limits_are_recovered_per_use_after_unrelated_revisions(self):
        save = Context.save

        def legacy_save(ctx, kind, key, content, *args, **kwargs):
            if kind == "evidence":
                content = {name: value for name, value in content.items() if name != "humanRights"}
            return save(ctx, kind, key, content, *args, **kwargs)

        end = self.now + 10
        with patch.object(Context, "save", legacy_save), patch("v1_drafts.human_right_limits", return_value={}):
            proof = self.verify(self.register(), rights=dict(RIGHTS, cite=False), validUntil=end)
            original_revision = proof["revision"]
            for operation in ("cite", "retain"):
                own = self.restrict(proof, operation, VERIFIER)
                proof = self.restore_right(own, {operation: True}, VERIFIER)
            unrelated = self.restrict(proof, "display", CURATOR)
            proof = self.restore_right(unrelated, {"display": True}, CURATOR)

        key = proof["evidenceId"]
        ctx = self.ctx("P11")
        raw = ctx.get("evidence", key, proof["revision"])
        current = ctx.get("evidence", key)
        self.assertFalse(current["rights"]["cite"])
        self.assertEqual(current["expires"]["retain"], end)
        self.assertEqual(next(row for _, row in ctx.scan("evidence") if row["id"] == key), current)
        original = ctx.get("evidence", key, original_revision)
        self.assertNotIn("humanRights", raw)
        self.assertTrue(raw["rights"]["cite"])
        self.assertIsNone(raw["expires"]["retain"])
        self.assertFalse(self.call("P11", {"id": key})["allowed"])
        draft = self.call("P03", {"statement": "A claim with legacy evidence", "sources": [key]})
        self.assertFalse(self.check(draft)["eligible"])
        self.assertEqual(ctx.get("evidence", key, proof["revision"]), raw)
        self.now = end
        self.assertFalse(self.call("P11", {"id": key, "purpose": "retain"})["allowed"])

        own = self.restrict(proof, "cite", VERIFIER)
        restored = self.restore_right(own, {"cite": True}, VERIFIER)
        self.assertFalse(restored["rights"]["cite"])
        self.assertFalse(restored["rights"]["retain"])
        self.assertTrue(restored["rights"]["display"])
        current = ctx.get("evidence", key)
        self.assertFalse(current["declaredRights"]["cite"])
        self.assertEqual(current["expires"]["retain"], end)
        self.assertEqual(ctx.get("evidence", key, original_revision), original)

    def test_no_restoration_before_initial_verification(self):
        proof = self.register()
        restricted = self.restrict(proof, "retain")
        self.denied(409, "P14", {"id": proof["evidenceId"], "revision": restricted["revision"],
                                 "restrictionId": restricted["restrictionId"]}, FOUNDER)
        after = self.verify(dict(proof, revision=restricted["revision"]))
        self.assertFalse(after["rights"]["retain"])
        self.assertTrue(after["rights"]["cite"])

    def test_live_evidence_recheck_and_external_only_claim(self):
        retained = self.add_proof()
        record = self.register(custody="external", upstream=[retained["evidenceId"]])
        external = self.verify(record, rights=dict(RIGHTS, retain=False))
        row = self.call("P03", {"statement": "A claim with two links",
                                "sources": [retained["evidenceId"], external["evidenceId"]]})
        self.assertTrue(eligible(self.ctx("D06"), row))
        exact = self.check(row)
        restriction = self.restrict(retained, "retain")
        self.assertFalse(eligible(self.ctx("D06"), row))
        self.assertFalse(eligible(self.ctx("D06", domain="elsewhere"), row))
        self.assertEqual(restriction["impact"]["dependentEvidence"], [external["evidenceId"]])
        self.assertEqual(restriction["impact"]["proposals"][0]["nextAction"], "hold")
        self.assertFalse(self.submit(exact)["submitted"])
        self.restore_right(restriction, {"retain": True}, validUntil=self.now + 1)
        self.assertTrue(eligible(self.ctx("D06"), row))
        self.assertFalse(self.submit(exact)["submitted"])
        self.now += 1
        self.assertFalse(eligible(self.ctx("D13"), row))
        self.assertFalse(self.call("P11", {"id": retained["evidenceId"], "purpose": "retain"})["allowed"])

    def test_contradiction_is_visible_and_cannot_count_as_support(self):
        proof = self.add_proof()
        row = self.call("P03", {"statement": "A contested claim"})
        result = self.call("P12", {"id": row["id"], "revision": 1, "role": "contradiction",
                                   "evidenceId": proof["evidenceId"]})
        row = result["proposal"]
        check = self.check(row)
        self.assertEqual(check["contradictions"], [result["attachment"]])
        self.assertFalse(eligible(self.ctx("D06"), row))
        self.assertFalse(check["eligible"])
        self.denied(409, "P12", {"id": row["id"], "revision": 2, "role": "support",
                                 "evidenceId": proof["evidenceId"]})

    def test_every_claim_needs_support_independent_of_its_author(self):
        shared = self.add_proof()
        row = self.call("P03", {"statement": "Two claims",
                                "claims": [{"id": "first", "text": "First", "evidence": [shared["evidenceId"]]},
                                           {"id": "second", "text": "Second", "evidence": []}]})
        self.assertFalse(eligible(self.ctx("D06"), row))
        borrowed = self.call("P03", {"statement": "Statement by verifier", "sources": [shared["evidenceId"]]},
                             CURATOR)
        self.assertFalse(eligible(self.ctx("D06"), borrowed))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work-dir", type=Path, help="directory for disposable SQLite instances")
    args, unittest_args = parser.parse_known_args()
    DraftTests.work_dir = args.work_dir
    unittest.main(argv=[sys.argv[0], *unittest_args])

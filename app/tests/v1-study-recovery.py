"""Verify study preparation against a disposable store with interrupted replies."""
from collections import Counter
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import v1_api
from v1_campaign import call
from v1_core import Context, Problem, canonical, connect, digest
from v1_investigation import Investigation, read_private
from v1_research import adjudicate, review_stage
from v1_runner import LocalAPI
from v1_study_campaign import commission, publish


class Interrupted(KeyboardInterrupt):
    pass


class SyntheticAPI(LocalAPI):
    """Supply actor labels in process. No key files or provider are needed."""

    def __init__(self, fixture, actor):
        self.fixture, self.actor = fixture, actor
        self.home = fixture.home

    def __call__(self, op, data, token=None, *, precondition=None):
        fault = self.fixture.fault
        result = v1_api.run(dict(op=op, home=str(self.home), cli=True, public=True,
                                 actor=self.actor, body=canonical(data), token=token),
                            precondition=precondition)
        self.fixture.replies.setdefault(op, []).append((self.actor, token, result))
        if fault == (op, "after"):
            raise Interrupted(op)
        if fault == (op, "transport"):
            raise ConnectionError("Synthetic lost reply")
        return result


class StudyRecovery(unittest.TestCase):
    STEPS = ("A01", "D02", "D04", "D06", "D07")
    WRITES = Counter({"S02": 2, "P10": 4, "P14": 4, "A25": 1, "A01": 2, "D02": 1,
                      "D04": 1, "D06": 1, "D07": 2, "D13": 3})

    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(dir="/tmp")))
        self.db = connect(self.home)
        self.addCleanup(self.db.close)
        self.now = int(time.time())
        self.fault = None
        self.replies = {}
        self.application_handler = v1_api.handle
        self.enterContext(patch("v1_api.handle", side_effect=self.handle))
        clock = SimpleNamespace(time=lambda: self.now, monotonic=time.monotonic,
                                strftime=time.strftime, gmtime=time.gmtime)
        self.enterContext(patch("v1_api.time", clock))
        self.enterContext(patch("v1_study_campaign.time", clock))
        self.enterContext(patch("v1_api.identity", side_effect=lambda db, message, now:
                                (self.identify(message["actor"]), "")))
        self.enterContext(patch("model_adapter.invoke", side_effect=AssertionError("Unexpected provider call")))
        self.enterContext(patch("v1_study_campaign.run_next", side_effect=AssertionError("Unexpected dispatch")))
        grants = dict(author=["A01", "A03", "P10"], reviewer=["D02", "D04"],
                      validator=["D06", "D07", "D13"], verifier=["P14", "S02", "P11", "S01"])
        for role, actions in grants.items():
            self.seed_actor(role, role, actions)
        self.apis = {role: SyntheticAPI(self, role) for role in (*grants, "founder")}
        self.team = {role: self.apis[role] for role in ("author", "reviewer", "validator")}
        self.enterContext(patch("v1_study_campaign.LocalAPI",
                                side_effect=lambda home, key_file: self.apis[key_file.stem]))
        roles = {}
        for role in self.team:
            proposal = call(self.apis["founder"], "general", "G02", id=role)
            approval = call(self.apis["founder"], "general", "G03", id=role, revision=proposal["revision"],
                            comparisonDigest=proposal["comparisonDigest"], reason="Synthetic role")
            roles[role] = approval["role"]["revision"]
        self.config = dict(roles=roles)
        self.scope = dict(title="Synthetic observatory", target=dict(id="recovery", revision=0), limit=12)
        with Investigation(self.home, **self.scope) as study:
            self.path = study.path
            notes = [dict(title=name, origin=name, url=f"https://{name}.org/doc", edition="Edition 1",
                          passage=f"Synthetic observation from {name}.", lens="primary")
                     for name in ("agency", "reference")]
            questions = ["What was observed?"]
            report = dict(complete=True, originalsChecked=True, conflictsResolved=True, signal="none",
                          draftingDecision="approve", draftingReason="Independent synthetic assessment.",
                          repairs=[], questions=[dict(question=questions[0], essential=True, basis=[0, 1],
                                                      reason="Both notes address the question.")],
                          sources=[dict(index=i, retain=True, sameSubject=True, currentForUse=True, safe=True,
                                        reliableForUse=True, permitted=True, circular=False, primaryForUse=True,
                                        independentOrigin=note["origin"], assessment="Synthetic source.")
                                   for i, note in enumerate(notes)])
            usable, essential, missing = adjudicate(notes, report, questions)
            study.save(phase="review", pending=[], assessment=report, results=[dict(notes=notes)],
                       notes=usable, questions=questions, essential=essential, missing=missing,
                       turns=[dict(stage=review_stage(notes, report), status="done", role="validator", reply=report)],
                       clearance=digest([study.identity, notes, report, usable, essential]))

    def identify(self, actor):
        return v1_api.FOUNDER if actor == "founder" else {"id": actor}

    def handle(self, ctx, data):
        result = self.application_handler(ctx, data)
        if self.fault == (ctx.op, "before"):
            raise Interrupted(ctx.op)
        return result

    def seed_actor(self, actor, role, actions):
        ctx = Context(self.db, self.home, v1_api.FOUNDER, "fixture", now=self.now)
        ctx.save("actor", actor, dict(kind="agent", controller=actor, editorialRole=role,
                                    expires=None, suspensions={}), global_scope=True)
        ctx.save("grant", "grant-" + actor, dict(principal=actor, actions=actions,
                                                issuedAt=self.now, expires=self.now + 3600, ceiling=100))

    def prepare(self):
        with Investigation(self.home, **self.scope) as study:
            commission(study, self.team, self.config)
            return study.state["plan"]

    def interrupt(self, operation, timing="after"):
        self.fault = (operation, timing)
        try:
            with self.assertRaisesRegex(Interrupted, operation):
                self.prepare()
        finally:
            self.fault = None
        state = read_private(self.path)
        self.assertEqual(state["preparation"]["operation"], operation)
        self.assertEqual(state["phase"], "review")
        self.assertNotIn("plan", state)

    def writes(self):
        return Counter(dict(self.db.execute("SELECT operation,count(*) FROM history GROUP BY operation")))

    def assert_prepared(self, pointer):
        counts = self.writes()
        self.assertEqual({op: counts[op] for op in self.WRITES}, self.WRITES)
        self.assertEqual(self.db.execute("SELECT kind FROM records WHERE kind IN ('job','article','reservation')").fetchall(), [])
        self.assertEqual(self.db.execute("SELECT count(*) FROM records WHERE kind='plan'").fetchone()[0], 1)
        plan = self.apis["author"]("A03", dict(id=pointer["id"]))["plan"]
        self.assertEqual((plan["revision"], plan["status"], plan["owner"]), (2, "approved", "author"))
        decision = self.replies["D07"][-1][2]
        self.assertEqual(plan["decisionId"], decision["id"])
        self.assertEqual(decision["authority"]["id"], "validator")
        self.assertEqual(self.replies["D04"][-1][2]["assessment"]["actor"]["id"], "reviewer")
        self.assertEqual(self.prepare(), pointer)
        self.assertEqual(self.writes(), counts)

    def forget(self, operation):
        actor, token, _ = self.replies[operation][-1]
        self.assertEqual(self.db.execute("DELETE FROM receipts WHERE actor=? AND token=?", (actor, token)).rowcount, 1)

    def test_lost_replies_at_every_step(self):
        for operation in ("A25", *self.STEPS, "D13"):
            with self.subTest(operation=operation):
                self.interrupt(operation)
                self.now += 1
        self.assert_prepared(self.prepare())
        for operation in ("A25", *self.STEPS, "D13"):
            self.assertGreaterEqual(len(self.replies[operation]), 2)
            self.assertTrue(all(reply == self.replies[operation][0] for reply in self.replies[operation]))

    def test_interruption_before_commit(self):
        for operation in self.STEPS:
            with self.subTest(operation=operation):
                self.interrupt(operation, "before")
                self.assertEqual(self.writes()[operation], 0)
        self.assert_prepared(self.prepare())

    def test_adapter_error_after_commit_retains_step(self):
        self.fault = ("A01", "transport")
        try:
            with self.assertRaisesRegex(Problem, "A01: The outcome is unconfirmed") as failure:
                self.prepare()
            self.assertEqual(failure.exception.status, 503)
            self.assertEqual(read_private(self.path)["preparation"]["operation"], "A01")
        finally:
            self.fault = None
        self.assert_prepared(self.prepare())

    def test_legacy_checkpoint_reuses_existing_plan(self):
        self.interrupt("A01")
        with Investigation(self.home, **self.scope) as study:
            del study.state["preparation"]
            study.save()
        self.assert_prepared(self.prepare())
        self.assertEqual(self.replies["A01"][0], self.replies["A01"][1])

    def assert_blocked(self, message):
        counts = self.writes()
        with Investigation(self.home, **self.scope) as study, self.assertRaisesRegex(Problem, message) as failure:
            publish(study, self.team, self.config)
        self.assertEqual(failure.exception.status, 409)
        self.assertEqual(self.writes(), counts)
        self.assertNotIn("plan", read_private(self.path))

    def test_missing_plan_receipt_blocks_duplicate_plan(self):
        self.interrupt("A01")
        self.forget("A01")
        self.assert_blocked("A01: A plan already exists")

    def test_missing_preview_receipt_blocks_duplicate_preview(self):
        self.interrupt("D06")
        self.forget("D06")
        self.assert_blocked("D06: A preview already exists")

    def test_missing_earlier_receipt_blocks_replay(self):
        self.interrupt("D04")
        self.forget("D02")
        self.assert_blocked("D02: The receipt for a completed step is missing")

    def test_missing_assignment_receipt_blocks_reclaim(self):
        self.interrupt("D02")
        self.forget("D02")
        self.assert_blocked("D02: Revision conflict")

    def test_missing_assessment_receipt_blocks_resubmission(self):
        self.interrupt("D04")
        self.forget("D04")
        self.assert_blocked("D04: Revision conflict")

    def test_missing_decision_receipt_blocks_second_recording(self):
        self.interrupt("D07")
        self.forget("D07")
        self.assert_blocked("D07: Controlling decision changed")

    def test_expired_review_cannot_be_replaced(self):
        self.interrupt("D02")
        self.now += 301
        self.assert_blocked("D04: An unexpired assignment is required")

    def test_expired_preview_cannot_be_replaced(self):
        self.interrupt("D06")
        self.now += 301
        self.assert_blocked("D07: Preview expired")

    def test_expired_assessment_returns_preview_diagnostic(self):
        self.interrupt("D04")
        self.now += 301
        self.assert_blocked("D06: An unexpired assessment is required")
        self.assertNotIn("D07", self.replies)

    def test_expired_recorded_decision_is_retained(self):
        self.interrupt("D07")
        self.now += 301
        self.assert_blocked("D13: An unexpired assessment is required")

    def test_protected_intervening_decision_is_retained(self):
        self.interrupt("D06")
        preview = self.replies["D06"][-1][2]
        founder = self.apis["founder"]
        human = call(founder, "general", "D06", kind="plan", subjectId=preview["subjectId"],
                     revision=preview["subjectRevision"], reviewId=preview["reviewId"],
                     reviewRevision=preview["reviewRevision"], outcome="hold")
        decision = call(founder, "general", "D07", previewId=human["id"], reason="Protected synthetic hold.")
        self.assertTrue(decision["protected"])
        self.assert_blocked("D07: Controlling decision changed")

    def test_changed_role_revision_blocks_preparation(self):
        self.interrupt("A01")
        self.config["roles"]["reviewer"] += 1
        self.assert_blocked("Plan preparation inputs changed")

    def test_changed_reviewer_blocks_preparation(self):
        self.interrupt("D02")
        self.seed_actor("replacement", "reviewer", ["D02", "D04"])
        self.team["reviewer"] = SyntheticAPI(self, "replacement")
        self.assert_blocked("Plan preparation inputs changed")

    def test_changed_evidence_binding_blocks_preparation(self):
        self.interrupt("A01")
        with Investigation(self.home, **self.scope) as study:
            study.save(evidence=list(reversed(study.state["evidence"])))
        self.assert_blocked("Plan preparation evidence changed")

    def test_revised_evidence_invalidates_original_assessment(self):
        self.interrupt("D04")
        key = read_private(self.path)["evidence"][0]
        ctx = Context(self.db, self.home, v1_api.FOUNDER, "fixture", now=self.now)
        evidence = ctx.get("evidence", key)
        ctx.save("evidence", key, evidence, evidence["revision"])
        self.assert_blocked("D06: Reviewed evidence changed")

    def test_stale_application_receipt_blocks_completion(self):
        self.interrupt("D13")
        plan = self.replies["D13"][-1][2]["subject"]
        ctx = Context(self.db, self.home, v1_api.FOUNDER, "fixture", now=self.now)
        ctx.save("plan", plan["id"], dict(plan, status="held"), plan["revision"])
        self.assert_blocked("D13: The application receipt is stale")


if __name__ == "__main__":
    unittest.main()

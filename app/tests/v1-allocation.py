"""Offline developer tests for T01, T02 and the programme lifecycle hooks."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sys
import tempfile
from threading import Barrier
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))

import v1_allocation as allocation
import v1_programmes as programmes
import v1_workers as workers
from requests_priority import default_policy
from requests_store import RequestStore
from v1_core import Context, Problem, canonical, connect
from v1_decisions import current_review_subject, save_update
from v1_requests import handle as request


NOW = 1_800_000_000
FOUNDER = {"id": "founder", "controller": "founder", "founder": True, "kind": "human"}
WORKER = {"id": "worker", "controller": "operations", "kind": "service",
          "actions": ["A08", "A27", "R02"], "ceiling": 50}
POLICY = default_policy()["version"]
DIMENSIONS = {"identity": "subject-1", "predicate": "fact", "qualifiers": {},
              "language": "en", "period": None, "intendedUse": "reading", "accessScope": "general"}


class AllocationTests(unittest.TestCase):
    def setUp(self):
        work = Path("local")
        work.mkdir(exist_ok=True)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(dir=work))).resolve()
        self.now = NOW
        self.store = RequestStore(self.home)
        self.write("capacity", "provider", {"unit": "tokens", "domains": ["general"],
                   "required": ["window"], "windows": [{
                       "id": "window-1", "class": "window", "startsAt": NOW - 10, "endsAt": NOW + 300,
                       "observedAt": NOW - 1, "refreshAt": NOW + 200, "remaining": 500, "protected": 10,
                   }]})

    def call(self, operation, callback, *, actor=FOUNDER, domain="general"):
        with closing(connect(self.home)) as db:
            db.execute("BEGIN IMMEDIATE")
            ctx = Context(db, self.home, actor, operation, domain, now=self.now)
            ctx.public = False
            try:
                result = callback(ctx)
            except BaseException:
                db.rollback()
                raise
            db.commit()
            return result

    def write(self, kind, key, data, **kwargs):
        return self.call("fixture", lambda ctx: ctx.save(kind, key, data), **kwargs)

    def plan(self, **kwargs):
        return self.call("A01", lambda ctx: programmes.create_plan(ctx, {
            "topic": "Synthetic programme", "scope": "A bounded scope", "sources": [],
            "recurrence": "once", "timeZone": "UTC", "deadline": NOW + 250, "provider": "provider",
            "limits": {"budget": 100, "perRun": 20},
        }), **kwargs)

    def need(self, label, *, dims=None, text="Private wording"):
        who = canonical(["general", label])
        self.store.create(who, label, {"text": text, "locale": "en"})
        result = self.store.qualify("reviewer", who, label, 1, "manual", {
            "reason": "Synthetic gap", "guideRevision": "fixture",
            "parts": [{"id": "gap", "disposition": "gap",
                       "target": dict(DIMENSIONS, identity=label) if dims is None else dims}],
        })
        return result["history"][-1]["assessment"]["parts"][0]["targetId"]

    def prioritise(self, key, score, *, revision=1, **changes):
        def set_priority(ctx):
            ctx.token = f"synthetic-{revision}"
            return request(ctx, dict(id=key, revision=revision, policy=POLICY, rationale="Synthetic value",
                                     guideRevision="fixture", confidence=95, scores={"benefit": score}, **changes))
        return self.call("A24", set_priority)["target"]["revision"]

    def attach(self, plan, *items, **kwargs):
        return self.call("T02", lambda ctx: allocation.handle(ctx, {
            "id": plan["id"], "revision": plan["revision"], "reason": "Review shared targets",
            "targets": [{"id": key, "revision": revision, "amount": amount}
                        for key, revision, amount in items],
        }), **kwargs)

    def approve(self, row):
        # The decision suite exercises D13. Here the exact approved revision is the fixture.
        return self.call("fixture", lambda ctx: save_update(ctx, "plan", row, status="approved",
                                                           decisionId="synthetic-approval"))

    def queue(self, plan, **params):
        return self.call("T01", lambda ctx: allocation.handle(ctx, {
            "programmeId": plan["programmeId"], "planId": plan["id"], **params,
        }))

    def run_job(self, plan, amount=10, *, callback=None):
        def run(ctx):
            receipt = programmes.run_plan(ctx, {
                "planId": plan["id"], "revision": plan["revision"], "windowStart": NOW,
                "windowEnd": NOW + 100, "expiresAt": NOW + 30, "amount": amount,
            })
            binding = allocation.reserve_for_job(ctx, plan, receipt["job"], receipt["reservation"])
            if callback:
                callback()
            return dict(receipt, binding=binding)
        return self.call("A08", run)

    def claim(self, run, actor=WORKER):
        def claim(ctx):
            binding = allocation.claim_for_job(ctx, run["job"], run["reservation"])
            job = programmes.claim_acquisition_attempt(ctx, {
                "id": run["job"]["id"], "revision": run["job"]["revision"],
                "attemptId": run["reservation"]["attemptId"],
            })["job"]
            return job, binding
        return self.call("A08", claim, actor=actor)

    def finish(self, job, status, **attempt_fields):
        return self.call("fixture", lambda ctx: save_update(
            ctx, "job", job, status=status,
            attempts=job["attempts"][:-1] + [dict(job["attempts"][-1], status=status, **attempt_fields)]))

    def release(self, reserve, actual, *, hook=True):
        def release(ctx):
            row = programmes.release_capacity(ctx, {
                "id": reserve["id"], "revision": reserve["revision"], "actual": actual,
                "attemptId": reserve["attemptId"], "reason": "Synthetic meter receipt",
            })["reservation"]
            return row, allocation.release_for_reservation(ctx, row) if hook else None
        return self.call("A18", release)

    def problem(self, status, call, *args, **kwargs):
        with self.assertRaises(Problem) as failure:
            call(*args, **kwargs)
        self.assertEqual(failure.exception.status, status)
        return str(failure.exception)

    def test_priority_review_and_scope(self):
        low, high = self.need("low"), self.need("high", text="Private wording from Beta")
        other = self.need("restricted", dims=dict(DIMENSIONS, accessScope="restricted"))
        pristine = self.plan()
        draft = pristine["plan"]
        low_r = self.prioritise(low, 25)
        high_r = self.prioritise(high, 80)
        self.problem(404, self.attach, draft, (other, 1, 10))
        self.problem(409, self.attach, draft, (high, 1, 10))
        self.problem(400, self.attach, draft, (high, high_r, 10), (high, high_r, 10))
        principal = {"id": "reader", "kind": "agent", "controller": "staff", "actions": ["T01"]}
        self.problem(403, self.attach, draft, (high, high_r, 10), actor=principal)
        prepared = self.attach(draft, (low, low_r, 10), (high, high_r, 10))
        plan = prepared["plan"]
        self.assertEqual(plan["id"], draft["id"])
        self.assertEqual(plan["revision"], draft["revision"] + 1)
        self.assertNotEqual(pristine["review"]["id"], prepared["review"]["id"])
        self.problem(409, self.call, "D02", lambda ctx: current_review_subject(ctx, pristine["review"]))
        self.problem(409, self.attach, draft, (high, high_r, 10))
        page = self.queue(plan)
        self.assertEqual([item["id"] for item in page["items"]], [high, low])
        self.assertEqual(page["items"][0]["order"]["effectivePriority"], 80)
        self.assertIn("plan_not_approved", page["items"][0]["blockers"])
        self.assertNotIn("Private wording from Beta", canonical(page))
        self.assertNotIn(other, canonical(page))
        approved = self.approve(plan)
        self.problem(409, self.attach, approved, (high, high_r, 10))
        page = self.queue(approved, limit="1")
        self.assertTrue(page["items"][0]["eligible"])
        self.assertEqual(self.queue(approved, cursor=page["next"])["items"][0]["id"], low)
        run = self.run_job(approved)
        self.assertEqual(run["binding"]["targetId"], high)
        self.assertEqual(self.run_job(approved), run)
        self.problem(409, self.queue, approved, cursor=page["next"])

    def test_cross_programme_lock_and_atomic_rollback(self):
        key = self.need("shared")
        plans = [self.approve(self.attach(self.plan()["plan"], (key, 1, 10))["plan"]) for _ in range(2)]
        self.problem(409, self.run_job, plans[0], 11)
        def fail():
            raise Problem(409, "Synthetic rollback after target binding")
        self.problem(409, self.run_job, plans[0], callback=fail)
        self.assertEqual(self.call("fixture", lambda c: list(c.scan("targetReservation"))), [])
        barrier = Barrier(2)
        def start(plan):
            barrier.wait(timeout=5)
            try:
                return self.run_job(plan)
            except Problem as error:
                return error.status
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(start, plans))
        self.assertEqual(outcomes.count(409), 1)
        winner = next(value for value in outcomes if isinstance(value, dict))
        loser = next(plan for plan in plans if plan["id"] != winner["job"]["planId"])
        self.assertEqual(len(self.call("fixture", lambda c: list(c.scan("capacityReservation")))), 1)
        self.assertIn("target_reserved", self.queue(loser)["items"][0]["blockers"])
        self.assertEqual(winner["binding"]["creditedProgrammes"], sorted(p["programmeId"] for p in plans))
        self.finish(winner["job"], "stopped", effectState="none")
        receipt, binding = self.release(winner["reservation"], None)
        self.assertEqual(binding["status"], "reconcile")
        self.problem(409, self.run_job, loser)
        receipt, binding = self.release(receipt, 0)
        self.assertEqual(binding["status"], "released")
        new = self.run_job(loser)
        self.assertEqual(new["binding"]["targetId"], key)
        self.assertEqual(self.release(receipt, 0)[1], binding)
        self.assertIn("target_reserved", self.queue(loser)["items"][0]["blockers"])

    def test_metering_stopped_work_waits_for_an_effect_decision(self):
        for effect, expected in (("none", "released"), ("applied", "completed")):
            with self.subTest(effect=effect):
                key = self.need(effect, dims=dict(DIMENSIONS, identity=effect))
                first, second = [self.approve(self.attach(self.plan()["plan"], (key, 1, 10))["plan"])
                                 for _ in range(2)]
                run = self.run_job(first)
                job, _ = self.claim(run)
                stopped = self.call("O16", lambda ctx: workers.stop_attempt(
                    ctx, job, job["attempts"][-1], "Synthetic stop"))

                def meter(state, **fields):
                    return self.call("W04", lambda ctx: workers.recover(ctx, dict(
                        id=job["id"], revision=state["job"]["revision"],
                        attemptId=run["reservation"]["attemptId"], actual=3,
                        reservationRevision=state["reservation"]["revision"],
                        reason="Synthetic reconciliation", **fields)))

                measured = meter(stopped)
                self.assertEqual(measured["reservation"]["status"], "settled")
                self.assertEqual(measured["job"]["attempts"][-1]["effectState"], "unknown")
                self.problem(409, self.run_job, second)
                self.assertIn("target_awaiting_reconciliation", self.queue(second)["items"][0]["blockers"])
                reason = self.problem(409, self.call, "O17", lambda ctx: workers.retry(ctx, {
                    "id": job["id"], "revision": measured["job"]["revision"],
                    "attemptId": run["reservation"]["attemptId"], "checkpoint": measured["job"].get("checkpoint"),
                    "expiresAt": NOW + 25, "reason": "Retry before reviewing effects",
                }))
                self.assertIn("Usage and effects require reconciliation", reason)
                self.assertEqual(meter(measured), measured)
                if effect == "applied":
                    # The older allocation code could persist a released lock for this same receipt.
                    def legacy_release(ctx):
                        lock = ctx.get("targetAllocation", key)
                        link = ctx.get("targetReservation", run["reservation"]["id"])
                        save_update(ctx, "targetAllocation", lock, status="released")
                        save_update(ctx, "targetReservation", link, status="released")

                    self.call("fixture", legacy_release)
                    self.assertIn("target_awaiting_reconciliation", self.queue(second)["items"][0]["blockers"])
                    self.problem(409, self.run_job, second)
                reviewed = meter(measured, effect=effect)
                self.assertEqual(reviewed["job"]["attempts"][-1]["effectState"], effect)
                link = self.call("fixture", lambda ctx: ctx.get("targetReservation", run["reservation"]["id"]))
                self.assertEqual((link["status"], link["actual"]), (expected, 3))
                self.assertEqual(meter(reviewed, effect=effect), reviewed)
                if effect == "none":
                    fresh = self.run_job(second)
                    self.assertEqual(fresh["binding"]["targetId"], key)
                    fresh_job = fresh["job"]
                    self.call("O16", lambda ctx: workers.stop_attempt(
                        ctx, fresh_job, fresh_job["attempts"][-1], "Cancel queued control"))
                else:
                    self.assertIn("target_completed_at_revision", self.queue(second)["items"][0]["blockers"])
                    self.problem(409, self.run_job, second)

    def test_withdrawal_and_current_automatic_coverage(self):
        person = {"id": "person-1", "revision": 1, "title": "Emile Beaumont", "type": "person",
                  "slug": "person-1", "lang": "en", "facts": [], "sources": [], "relations": []}
        gap_pages = [{"id": person["id"], "title": person["title"], "technical": person,
                      "url": "/en/wiki/person-1"}]
        wording = {"text": "When was Emile Beaumont born?", "locale": "en"}
        with patch("v1_requests.articles", return_value=gap_pages):
            first, second = [self.call("A19", lambda ctx: request(ctx, wording)) for _ in range(2)]
        key = first["history"][-1]["assessment"]["parts"][0]["targetId"]
        self.assertEqual(second["history"][-1]["assessment"]["parts"][0]["targetId"], key)
        plan = self.approve(self.attach(self.plan()["plan"], (key, 1, 10))["plan"])
        run = self.run_job(plan)
        principal = canonical(["general", FOUNDER["id"]])
        self.store.revise(principal, first["id"], 1, "Withdraw one", action="withdraw")
        source = {"id": "source-1", "title": "Synthetic register", "url": "", "locator": "Folio 1"}
        fact = {"label": "Date de naissance", "value": "1905-04-03", "status": "documented",
                "refs": ["source-1"]}
        covered = dict(gap_pages[0], technical=dict(person, revision=2, facts=[fact], sources=[source]))
        with patch.object(allocation, "articles", return_value=[covered]):
            self.assertIn("coverage", self.problem(409, self.claim, run))
        with patch.object(allocation, "articles", return_value=gap_pages):
            self.problem(403, self.claim, run, actor=dict(WORKER, actions=["A08"]))
            job, link = self.claim(run)
            self.assertEqual((job["status"], link["status"]), ("running", "running"))
        self.finish(job, "completed")
        _, binding = self.release(run["reservation"], 10, hook=False)
        self.assertIsNone(binding)
        result = self.call("W04", allocation.reconcile_targets)
        self.assertEqual(result[0]["status"], "completed")
        self.assertIn("target_completed_at_revision", self.queue(plan)["items"][0]["blockers"])
        self.store.revise(principal, second["id"], 1, "Withdraw other", action="withdraw")
        self.assertIn("need_inactive", self.queue(plan)["items"][0]["blockers"])

    def test_claim_rejects_last_withdrawal_and_changed_identity(self):
        key = self.need("single")
        plan = self.approve(self.attach(self.plan()["plan"], (key, 1, 10))["plan"])
        run = self.run_job(plan)
        self.store.revise(canonical(["general", "single"]), "single", 1, "Withdraw", action="withdraw")
        self.assertIn("need_inactive", self.problem(409, self.claim, run))
        revived = self.need("replace", dims=dict(DIMENSIONS, identity="single"))
        self.assertEqual(revived, key)
        wrong = dict(run["reservation"], attemptId="different")
        self.problem(409, self.claim, dict(run, reservation=wrong))
        self.problem(403, self.claim, run, actor=dict(WORKER, actions=[]))
        with self.store._transaction(write=True) as db:
            # Inject inconsistent synthetic storage to exercise the exact dimension check.
            raw = db.execute("SELECT dimensions FROM targets WHERE id=?", (key,)).fetchone()[0]
            db.execute("UPDATE targets SET dimensions=? WHERE id=?", (raw.replace("single", "changed"), key))
        self.assertIn("target_identity_changed", self.problem(409, self.claim, run))

    def test_no_target_plan_and_expiry_keep_expected_behaviour(self):
        plain = self.approve(self.plan()["plan"])
        run = self.run_job(plain)
        self.assertIsNone(run["binding"])
        job, binding = self.claim(run)
        self.assertEqual(job["status"], "running")
        self.assertIsNone(binding)
        # Settle the fixture's first attempt before allocating another provider slot.
        self.finish(job, "completed")
        self.release(run["reservation"], 0)
        key = self.need("expires")
        plan = self.approve(self.attach(self.plan()["plan"], (key, 1, 10))["plan"])
        run = self.run_job(plan)
        self.now = NOW + 30
        result = self.call("W04", allocation.reconcile_targets)
        self.assertEqual(result, [{"id": run["reservation"]["id"], "status": "reconcile"}])
        self.assertIn("target_awaiting_reconciliation", self.queue(plan)["items"][0]["blockers"])
        self.problem(409, self.claim, run)

    def test_retry_keeps_target_and_charges_the_new_attempt_once(self):
        old, other = self.need("original"), self.need("other")
        rev = self.prioritise(old, 80)
        plan = self.approve(self.attach(self.plan()["plan"], (old, rev, 10), (other, 1, 10))["plan"])
        run = self.run_job(plan)
        failed = self.finish(run["job"], "failed", effectState="none")
        self.release(run["reservation"], 3)
        self.prioritise(other, 100)

        def retry(ctx):
            receipt = programmes.retry_acquisition(ctx, {
                "id": failed["id"], "revision": failed["revision"], "attemptId": run["reservation"]["attemptId"],
                "expiresAt": NOW + 25, "reason": "Synthetic retry",
            })
            binding = allocation.reserve_for_job(ctx, plan, receipt["job"], receipt["reservation"])
            return dict(receipt, binding=binding)

        retried = self.call("O17", retry)
        self.assertEqual(retried["binding"]["targetId"], old)
        self.assertNotEqual(retried["binding"]["attemptId"], run["binding"]["attemptId"])
        job, binding = self.claim(retried)
        self.assertEqual(binding["target"]["dimensions"]["identity"], "original")
        self.finish(job, "failed", effectState="none")
        self.release(retried["reservation"], 2)
        view = self.call("A16", lambda ctx: programmes.capacity(ctx, "provider", NOW))
        self.assertEqual(view["windows"][0]["consumed"], 5)

    def test_due_and_unknown_capacity_block_selection(self):
        key = self.need("future")
        record = {"tier": "recheck", "classes": ["corrections"], "dueAt": NOW + 20, "createdAt": NOW - 5}
        self.write("priority", key, record)
        plan = self.approve(self.attach(self.plan()["plan"], (key, 1, 10))["plan"])
        item = self.queue(plan)["items"][0]
        self.assertIn("not_due", item["blockers"])
        self.assertEqual(item["order"]["payingClass"], "corrections")
        self.problem(409, self.run_job, plan)

        def expire_observation(ctx):
            existing = ctx.get("capacity", "provider", global_scope=True)
            window = dict(existing["windows"][0], refreshAt=NOW + 20)
            return save_update(ctx, "capacity", existing, windows=[window])
        self.call("fixture", expire_observation)
        self.now = NOW + 20
        self.assertIn("capacity_unknown", self.queue(plan)["items"][0]["blockers"])
        self.problem(409, self.run_job, plan)
        self.assertEqual(self.call("fixture", lambda c: list(c.scan("job"))), [])

    def test_priority_override_from_real_a24_can_expire(self):
        key = self.need("override")
        rev = self.prioritise(key, 3, override={"priority": 95, "reason": "Temporary", "expiresAt": NOW + 3})
        plan = self.approve(self.attach(self.plan()["plan"], (key, rev, 10))["plan"])
        self.assertEqual(self.queue(plan)["items"][0]["order"]["effectivePriority"], 95)
        self.now = NOW + 3
        self.assertEqual(self.queue(plan)["items"][0]["order"]["effectivePriority"], 3)


if __name__ == "__main__":
    unittest.main()

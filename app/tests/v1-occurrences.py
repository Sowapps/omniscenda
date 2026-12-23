"""Offline recurrence and reservation checks using the V1 SQLite store."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))

from v1_core import Context, Problem, connect
import v1_occurrences as occurrences
import v1_programmes as programmes
import v1_workers as workers


def epoch(value):
    return int(datetime.fromisoformat(value + "+00:00").timestamp())


NOW = epoch("2026-03-20T09:10")
START = epoch("2026-03-20T09:00")
FOUNDER = {"id": "founder", "kind": "human", "controller": "founder", "founder": True}
OPERATOR = {"id": "operator", "kind": "human", "controller": "founder", "ceiling": 50}


class Occurrences(unittest.TestCase):
    def setUp(self):
        path = self.enterContext(tempfile.TemporaryDirectory(dir=os.getenv("V1_OCCURRENCES_TEST_WORK")))
        self.home = Path(path)
        self.db = connect(self.home)
        self.addCleanup(self.db.close)
        self.now = NOW
        self.save("evidence", "edition", {"authenticated": True, "status": "verified",
                                          "rights": {"cite": True}})
        self.set_capacity()
        self.plan()

    def transaction(self, op, callback, actor=FOUNDER, domain="general"):
        self.db.execute("BEGIN" if op == "W11" else "BEGIN IMMEDIATE")
        try:
            result = callback(Context(self.db, self.home, actor, op, domain, self.now))
        except BaseException:
            self.db.rollback()
            raise
        self.db.commit()
        return result

    def save(self, kind, key, value, revision=0, **scope):
        return self.transaction("fixture", lambda ctx: ctx.save(kind, key, value, revision), **scope)

    def set_capacity(self, *, remaining=100, revision=0, end=NOW + 1200):
        self.save("capacity", "provider", {"unit": "tokens", "domains": ["general"],
                  "required": ["short"], "windows": [{
                      "id": "window", "class": "short", "startsAt": NOW - 1000, "endsAt": end,
                      "observedAt": NOW - 1000, "refreshAt": NOW + 1000,
                      "remaining": remaining, "protected": 0,
                  }]}, revision)

    def plan(self, key="plan", *, schedule=True, revision=0, **fields):
        plan = {"status": "approved", "decisionId": "decision", "provider": "provider",
                "programmeId": key, "authorController": "founder", "timeZone": "UTC",
                "recurrence": "daily", "deadline": epoch("2026-12-01T00:00"), "sources": ["edition"],
                "limits": {"budget": 100, "perRun": 40}, **fields}
        if schedule is not None:
            value = {"startLocal": "2026-03-17T09:00", "windowSeconds": 3600, "amount": 20}
            if schedule is not True:
                value.update(schedule)
            plan["schedule"] = occurrences.schedule_fields(plan, value)
        return self.save("plan", key, plan, revision)

    def call(self, op, data, actor=FOUNDER, handler=occurrences.handle, **scope):
        return self.transaction(op, lambda ctx: handler(ctx, data), actor=actor, **scope)

    def preview(self, ids="plan", **scope):
        before = self.db.total_changes
        result = self.call("W11", {"planIds": ids}, **scope)["items"]
        self.assertEqual(self.db.total_changes, before)
        return result

    def submit(self, actor=FOUNDER, **changes):
        return self.call("W12", dict(planId="plan", revision=1, windowStart=START) | changes, actor)

    def command(self, **changes):
        return dict(planId="plan", revision=1, windowStart=START, windowEnd=START + 3600,
                    expiresAt=NOW + 300, amount=20) | changes

    def reject(self, code, call, *args, **kwargs):
        with self.assertRaises(Problem) as failure:
            call(*args, **kwargs)
        self.assertEqual(failure.exception.status, code)

    def records(self):
        return {kind: count for kind, count in self.db.execute(
            "SELECT kind, COUNT(*) FROM records GROUP BY kind")}

    def test_incompatible_stored_window_isolated(self):
        from unittest.mock import patch
        with patch("v1_programmes.minimum_amount", return_value=1):
            self.plan("old", schedule={"amount": 1}, execution="codex",
                      roleRevisions={"author": 1, "reviewer": 1, "validator": 1})
        rows = self.preview("old,plan")
        self.assertEqual([(row["planId"], row["state"]) for row in rows],
                         [("plan", "due"), ("old", "blocked")])

    def test_schedule_validation_and_legacy_plan(self):
        legacy = self.plan("legacy", schedule=None)
        self.assertEqual(self.preview("legacy")[0]["state"], "unscheduled")
        self.assertIsNone(occurrences.schedule_fields(legacy, None))
        raw = {"startLocal": "2026-03-17T09:00", "windowSeconds": 3600, "amount": 20}
        for changes in ({"amount": 41}, {"windowSeconds": True}, {"windowSeconds": 86401},
                        {"startLocal": "2026-02-29T09:00"}, {"startLocal": "2026-03-17T9:00"},
                        {"exceptions": ["2026-03-18", "2026-03-18"]}, {"priority": False},
                        {"extra": "value"}, {"exceptions": ["2026-03-16"]}):
            with self.subTest(changes=changes):
                self.reject(400, occurrences.schedule_fields, legacy, raw | changes)
        config = occurrences.schedule_fields(legacy, raw | {"exceptions": ["2026-03-20", "2026-03-19"]})
        self.assertEqual(config["exceptions"], ["2026-03-19", "2026-03-20"])
        self.assertNotIn("schedule", legacy)
        self.reject(409, self.submit, planId="legacy")

    def test_coalescence_priority_and_no_capacity_mutation(self):
        self.plan("priority", schedule={"priority": 5})
        self.plan("exception", schedule={"exceptions": ["2026-03-20"]})
        self.plan("future", schedule={"startLocal": "2026-03-21T09:00"})
        rows = self.preview("future,plan,exception,priority")
        self.assertEqual([(r["planId"], r["state"]) for r in rows],
                         [("priority", "due"), ("plan", "due"), ("exception", "skipped"), ("future", "future")])
        self.assertEqual(rows[1]["windowStart"], START)
        self.assertEqual(rows[1]["occurrence"], "2026-03-20")
        self.assertEqual(rows[1]["nextWindow"]["windowStart"], START + 86400)
        self.assertEqual(rows[1]["expiresAt"], NOW + 1200)
        self.reject(409, self.submit, windowStart=START - 86400)
        self.reject(409, self.submit, planId="exception")
        self.assertNotIn("job", self.records())

    def test_weekly_day_and_iso_year(self):
        self.plan("weekly", recurrence="weekly",
                  schedule={"startLocal": "2024-12-30T09:00"}, deadline=epoch("2025-01-08T00:00"))
        self.now = epoch("2024-12-30T09:20")
        row = self.preview("weekly")[0]
        self.assertEqual(row["occurrence"], "2025-W01")
        self.assertEqual(row["nextWindow"]["localStart"], "2025-01-06T09:00")
        self.assertEqual(row["state"], "blocked")  # No observed capacity on this date.

    def test_dst_gap_skips_and_fold_uses_earlier_instant(self):
        self.plan("dst", timeZone="Europe/Paris",
                  schedule={"startLocal": "2026-03-26T02:30", "windowSeconds": 10800})
        self.now = epoch("2026-03-29T02:00")
        row = self.preview("dst")[0]
        self.assertEqual((row["state"], row["reason"]), ("skipped", "nonexistent-local-time"))
        self.assertEqual(row["nextWindow"]["windowStart"], epoch("2026-03-30T00:30"))
        self.now = epoch("2026-10-25T01:40")
        row = self.preview("dst")[0]
        self.assertEqual(row["windowStart"], epoch("2026-10-25T00:30"))
        self.assertEqual(row["occurrence"], "2026-10-25")
        self.reject(409, self.submit, planId="dst", windowStart=epoch("2026-10-25T01:30"))

    def test_once_deadline_is_exclusive(self):
        self.plan("one", recurrence="once", deadline=NOW + 1,
                  schedule={"startLocal": "2026-03-20T09:00"})
        self.assertEqual(self.preview("one")[0]["windowEnd"], NOW + 1)
        self.now += 1
        self.assertEqual(self.preview("one")[0]["state"], "missed")
        self.assertIsNone(self.preview("one")[0]["nextWindow"])
        self.reject(409, self.submit, planId="one")

    def test_reservation_reuse_and_recorded_receipt(self):
        prior = self.call("A17", self.command(), handler=programmes.handle)["reservation"]
        row = self.preview()[0]
        self.assertEqual((row["state"], row["expiresAt"]), ("due", prior["expiresAt"]))
        first = self.submit()
        self.assertEqual(first["reservation"], prior)
        self.assertEqual(first["job"]["status"], "queued")
        self.now += 86400
        self.assertEqual(self.submit(), dict(first, replayed=True))
        self.assertEqual(self.records()["capacityReservation"], 1)
        self.assertEqual(self.records()["job"], 1)

    def test_manual_intervention_shares_period_binding(self):
        manual = self.call("A08", self.command(windowEnd=START + 1800), handler=programmes.handle)
        self.assertEqual(manual["job"]["status"], "queued")
        self.assertEqual(self.preview()[0]["state"], "blocked")
        self.reject(409, self.submit)
        self.assertEqual(self.records()["job"], 1)

    def test_approved_successor_cannot_duplicate_a_programme_slot(self):
        first = self.submit()
        self.plan("successor", programmeId="plan", previousPlanId="plan", previousPlanRevision=1)
        row = self.preview("successor")[0]
        self.assertEqual((row["state"], row["occurrence"]), ("blocked", "2026-03-20"))
        self.reject(409, self.submit, planId="successor")
        self.assertEqual(self.records()["capacityReservation"], 1)
        self.assertEqual(self.records()["job"], 1)
        self.assertEqual(self.submit(), dict(first, replayed=True))

    def test_refused_run_can_resume_without_debit(self):
        self.set_capacity(remaining=10, revision=1)
        self.assertEqual(self.preview()[0]["expectedShortfall"], 10)
        before = self.records()
        self.reject(409, self.submit)
        self.assertEqual(self.records(), before)
        self.set_capacity(revision=2)
        with patch("v1_allocation.reserve_for_job", side_effect=Problem(409, "Target refused.")):
            self.reject(409, self.submit)
        self.assertEqual(self.records(), before)
        self.assertFalse(self.submit()["replayed"])

    def test_expired_unattached_reservation_is_not_replaced(self):
        self.call("A17", self.command(expiresAt=NOW + 1), handler=programmes.handle)
        self.now += 1
        self.assertEqual(self.preview()[0]["state"], "blocked")
        self.reject(409, self.submit)
        self.assertEqual(self.records()["capacityReservation"], 1)
        self.assertNotIn("job", self.records())

    def test_pause_revision_scope_and_input_bounds(self):
        self.save("planPause", "plan", {"status": "paused"})
        self.assertEqual(self.preview()[0]["reason"], "Programme is paused.")
        self.reject(409, self.submit)
        self.reject(409, self.submit, revision=2)
        self.reject(404, self.call, "W11", {"planIds": "plan"}, domain="other")
        self.reject(400, self.preview, "plan,plan")
        self.reject(400, self.preview, ",".join(f"plan-{i}" for i in range(31)))
        self.reject(400, self.submit, amount=1)
        self.assertNotIn("capacityReservation", self.records())

    def test_submit_checks_live_w01_and_a08_ceilings(self):
        self.save("actor", "operator", dict(OPERATOR, expires=None, suspensions=[]))
        base = {"principal": "operator", "issuedAt": NOW - 1, "expires": NOW + 60}
        self.save("grant", "w01", dict(base, actions=["W01"], ceiling=50))
        self.reject(403, self.submit, OPERATOR)
        self.save("grant", "a08", dict(base, actions=["A08"], ceiling=19))
        self.reject(403, self.submit, OPERATOR)
        self.save("grant", "a08", dict(base, actions=["A08"], ceiling=30), 1)
        self.save("grant", "w01", dict(base, actions=["W01"], ceiling=19), 1)
        self.reject(403, self.submit, OPERATOR)
        self.save("grant", "w01", dict(base, actions=["W01"], ceiling=30), 2)
        self.reject(403, self.submit, dict(OPERATOR, ceiling=19))
        receipt = self.submit(OPERATOR)
        self.assertEqual(receipt["job"]["owner"], OPERATOR["id"])
        cached = lambda ctx: occurrences.replay(ctx, receipt)
        self.assertEqual(self.transaction("W12", cached, OPERATOR), receipt)
        self.now += 60
        self.reject(403, self.submit, OPERATOR)
        self.reject(403, self.transaction, "W12", cached, OPERATOR)

    def test_two_transactions_share_one_reservation(self):
        def submit():
            with closing(connect(self.home)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                ctx = Context(db, self.home, FOUNDER, "W12", now=NOW)
                return occurrences.handle(ctx, {"planId": "plan", "revision": 1, "windowStart": START})

        with ThreadPoolExecutor(2) as pool:
            receipts = list(pool.map(lambda _: submit(), range(2)))
        self.assertEqual({receipt["replayed"] for receipt in receipts}, {True, False})
        self.assertEqual(receipts[0]["job"], receipts[1]["job"])
        self.assertEqual(receipts[0]["reservation"], receipts[1]["reservation"])

    def test_legacy_w01_and_schedule_share_a_receipt(self):
        window = self.command()
        first = self.call("W01", {"mode": "execute", "windows": [window]}, handler=workers.handle)
        self.assertEqual(self.submit(), dict(first, replayed=True))


if __name__ == "__main__":
    unittest.main()

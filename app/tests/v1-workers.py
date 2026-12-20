"""Offline worker contract checks against the real V1 SQLite store."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))

from v1_core import Context, Problem, connect
import v1_programmes
import v1_workers


NOW = 1_800_000_000
FOUNDER = {"id": "founder", "kind": "human", "controller": "founder", "founder": True}
WORKER = {"id": "worker", "kind": "service", "controller": "founder", "ceiling": 30}
OTHER = dict(WORKER, id="other")
FOREIGN = dict(WORKER, id="foreign", controller="foreign")
METER = dict(WORKER, id="meter")


class Workers(unittest.TestCase):
    def setUp(self):
        path = self.enterContext(tempfile.TemporaryDirectory(dir=os.getenv("V1_WORKERS_TEST_WORK")))
        self.home = Path(path)
        self.db = connect(self.home)
        self.addCleanup(self.db.close)
        self.now = NOW
        for actor in (WORKER, OTHER, FOREIGN, METER):
            self.seed("actor", actor["id"], dict(actor, expires=NOW + 100, suspensions=[]))
            self.seed("grant", "grant-" + actor["id"], {
                "principal": actor["id"], "issuedAt": NOW - 1,
                "expires": NOW + (100 if actor == METER else 80),
                "actions": ["A08", "A18", "A27"], "ceiling": 30,
            })
        self.seed("evidence", "edition", {"authenticated": True, "status": "verified",
                  "rights": {"cite": True}, "edition": "edition-v1", "upstream": ["upstream"]})
        self.seed("capacity", "provider", {"unit": "tokens", "domains": ["general"],
                  "required": ["short"], "windows": [{
                      "id": "window", "class": "short", "startsAt": NOW - 100, "endsAt": NOW + 200,
                      "observedAt": NOW - 100, "refreshAt": NOW + 90, "remaining": 300, "protected": 10,
                  }]})
        self.seed_plan("plan")

    def transaction(self, op, callback, actor=FOUNDER, domain="general"):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            result = callback(Context(self.db, self.home, actor, op, domain, now=self.now))
        except BaseException:
            self.db.rollback()
            raise
        self.db.commit()
        return result

    def seed(self, kind, key, payload, expected=0, **kwargs):
        return self.transaction("fixture", lambda ctx: ctx.save(kind, key, payload, expected), **kwargs)

    def seed_plan(self, key, actor=FOUNDER, **fields):
        return self.seed("plan", key, dict({
            "status": "approved", "decisionId": "decision", "provider": "provider",
            "programmeId": key, "authorController": "founder", "timeZone": "UTC", "recurrence": "daily",
            "deadline": NOW + 120, "sources": ["edition"], "limits": {"budget": 100, "perRun": 40},
        }, **fields), actor=actor)

    def call(self, op, data, actor=FOUNDER, *, handler=None, domain="general"):
        handler = handler or v1_workers.handle
        return self.transaction(op, lambda ctx: handler(ctx, data), actor=actor, domain=domain)

    def read(self, kind, key):
        return self.transaction("fixture", lambda ctx: ctx.get(kind, key))

    def window(self, **fields):
        return dict({"planId": "plan", "revision": 1, "amount": 20, "windowStart": NOW,
                     "windowEnd": NOW + 110, "expiresAt": NOW + 95}, **fields)

    def schedule(self, **fields):
        return self.call("W01", {"mode": "execute", "windows": [self.window(**fields)]})

    def pin(self, job, **fields):
        return dict(id=job["id"], revision=job["revision"], attemptId=job["attempts"][-1]["id"], **fields)

    def claim(self, job, *, actor=WORKER, host="host-a"):
        return self.call("A27", self.pin(job, hostId=host), actor, handler=v1_workers.claim)["job"]

    def reject(self, status, call, *args, **kwargs):
        with self.assertRaises(Problem) as failure:
            call(*args, **kwargs)
        self.assertEqual(failure.exception.status, status)

    def test_schedule_simulation_and_same_occurrence_replay(self):
        earlier = self.window(windowStart=NOW - 30, windowEnd=NOW - 3, expiresAt=NOW - 4)
        later = self.window(windowStart=NOW + 4)
        data = {"mode": "simulate", "windows": [later, self.window(), earlier]}
        self.assertEqual([x["state"] for x in self.call("W01", data)["items"]], ["missed", "due", "future"])
        count = self.db.execute("SELECT COUNT(*) FROM records WHERE kind IN ('job','capacityReservation')")
        self.assertEqual(count.fetchone()[0], 0)
        self.reject(409, self.call, "W01", {"mode": "execute", "windows": [earlier]})
        self.reject(400, self.call, "W01", {"mode": "execute", "windows": [earlier, later]})
        receipt = self.schedule()
        self.assertEqual(self.schedule(), dict(receipt, replayed=True))
        self.reject(409, self.schedule, amount=19)
        self.assertEqual([x["state"] for x in self.call("W01", data)["items"]],
                         ["occurrence-bound", "recorded", "occurrence-bound"])

    def test_schedule_uses_a08_grant_ceiling(self):
        self.seed_plan("service-plan", actor=WORKER)
        subject = self.window(planId="service-plan")
        self.reject(403, self.call, "W01", {"mode": "execute", "windows": [dict(subject, amount=31)]},
                    dict(WORKER, ceiling=50))
        self.reject(403, self.call, "W01", {"mode": "execute", "windows": [subject]}, dict(WORKER, ceiling=19))
        receipt = self.call("W01", {"mode": "execute", "windows": [subject]}, WORKER)
        self.assertEqual(receipt["job"]["status"], "queued")

    def test_two_transactions_share_one_occurrence_and_reservation(self):
        data = {"mode": "execute", "windows": [self.window()]}

        def reserve():
            with closing(connect(self.home)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                return v1_workers.handle(Context(db, self.home, FOUNDER, "W01", now=NOW), data)

        with ThreadPoolExecutor(2) as pool:
            futures = [pool.submit(reserve) for _ in range(2)]
            receipts = [future.result() for future in futures]
        self.assertEqual({receipt["replayed"] for receipt in receipts}, {False, True})
        self.assertEqual(receipts[0]["job"], receipts[1]["job"])
        self.assertEqual(receipts[0]["reservation"], receipts[1]["reservation"])

    def test_transfer_heartbeat_and_grant_revocation(self):
        job = self.schedule()["job"]
        self.reject(403, self.call, "W03", self.pin(job, action="transfer", reason="move",
                    workerId=FOREIGN["id"], hostId="host-b"))
        assigned = self.call("W03", self.pin(job, action="transfer", reason="move",
                             workerId=OTHER["id"], hostId="host-b"))["job"]
        self.reject(409, self.claim, job)
        self.reject(403, self.claim, assigned)
        self.reject(403, self.claim, assigned, actor=OTHER)
        running = self.claim(assigned, actor=OTHER, host="host-b")
        self.assertEqual(running["attempts"][-1]["leaseExpiresAt"], NOW + 80)
        self.now += 1
        self.reject(403, self.call, "W02", self.pin(running, hostId="host-a"), OTHER)
        beat = self.call("W02", self.pin(running, hostId="host-b"), OTHER)
        self.assertEqual(beat["job"]["attempts"][-1]["heartbeatAt"], self.now)
        self.reject(409, self.call, "W02", self.pin(running, hostId="host-b"), OTHER)
        self.reject(409, self.call, "W03", self.pin(beat["job"], action="transfer", reason="move",
                    workerId=WORKER["id"], hostId="host-a"))
        grant = self.read("grant", "grant-other")
        self.seed("grant", grant["id"], dict(grant, revokedAt=self.now), grant["revision"])
        self.reject(403, self.call, "W02", self.pin(beat["job"], hostId="host-b"), OTHER)
        self.assertEqual(self.call("W04", {"reason": "revoked"})["items"][0]["job"]["status"], "stopped")

    def test_recovery_unknown_late_receipt_and_overrun(self):
        first = self.schedule()
        job = self.claim(first["job"])
        self.now = NOW + 80
        self.reject(409, self.call, "W02", self.pin(job, hostId="host-a"), WORKER)
        self.seed_plan("alternative")
        self.reject(409, self.schedule, planId="alternative")
        result = self.call("W04", {"reason": "recover expired lease"})["items"][0]
        self.assertEqual(result["job"]["status"], "stopped")
        self.assertEqual(result["reservation"]["status"], "uncertain")
        self.assertIsNone(result["reservation"]["actual"])
        self.assertEqual(self.call("W04", {"reason": "repeat"})["items"], [])
        receipt = self.pin(result["job"], reservationRevision=result["reservation"]["revision"],
                           actual=21, reason="late meter")
        settled = self.call("W04", receipt, METER)
        self.assertEqual(settled["overrun"], 1)
        self.assertEqual(settled["reservation"]["measuredBy"], "meter")
        self.reject(409, self.call, "W04", receipt, METER)
        new_receipt = dict(receipt, reservationRevision=settled["reservation"]["revision"], actual=22)
        self.reject(409, self.call, "W04", new_receipt, METER)
        self.reject(409, self.call, "O17", self.pin(result["job"], checkpoint=job["checkpoint"],
                    reason="retry", expiresAt=NOW + 96), handler=v1_workers.retry)
        view = self.call("W05", {"id": job["id"]})["job"]
        self.assertEqual(view["usage"]["confirmed"], 21)
        self.assertEqual(view["effectState"], "unknown")
        self.assertIn("operator-review", view["recoveryOptions"])

    def test_stop_late_report_and_explicit_recovery(self):
        job = self.claim(self.schedule()["job"])
        stopped = self.call("O16", {"id": job["id"], "revision": job["revision"], "reason": "hold"},
                            handler=v1_workers.stop)["job"]
        data = {"jobId": job["id"], "jobRevision": stopped["revision"], "hostId": "host-a",
                "attemptId": job["attempts"][-1]["id"], "edition": "edition-v1", "accessBasis": "edition",
                "claims": [], "gaps": ["synthetic gap"]}
        self.reject(409, self.call, "A10", data, WORKER, handler=v1_workers.report)
        reservation = self.read("capacityReservation", job["attempts"][-1]["reservationId"])
        receipt = self.pin(stopped, reservationRevision=reservation["revision"], actual=2, reason="meter and journal")
        self.reject(403, self.call, "W04", dict(receipt, effect="none"), METER)
        metered = self.call("W04", receipt, METER)
        retry = self.pin(stopped, checkpoint=job["checkpoint"], reason="manual recovery", expiresAt=NOW + 99)
        self.reject(409, self.call, "O17", retry, handler=v1_workers.retry)
        reviewed = self.call("W04", dict(receipt, reservationRevision=metered["reservation"]["revision"],
                                         effect="none"))["job"]
        result = self.call("O17", dict(retry, revision=reviewed["revision"]), handler=v1_workers.retry)
        self.assertEqual(result["job"]["status"], "queued")
        self.assertEqual(result["job"]["attempts"][-1]["previousAttemptId"], retry["attemptId"])
        self.assertIsNone(result["job"]["stopRequested"])
        usage = self.call("W05", {"id": stopped["id"]})["job"]["usage"]
        self.assertIsNone(usage["confirmed"])
        self.assertEqual(usage["confirmedTotal"], 2)
        self.assertEqual(usage["reservedTotal"], 20)

    def test_legacy_recovery_and_scoped_ordered_queue(self):
        self.seed_plan("queued")
        queued = self.schedule(planId="queued")["job"]
        first = self.schedule()
        legacy = self.call("A08", self.pin(first["job"]), WORKER, handler=v1_programmes.claim_acquisition_attempt)["job"]
        self.reject(404, self.call, "W02", self.pin(legacy, hostId="host-a"), WORKER)
        self.reject(404, self.call, "W05", {"id": queued["id"]}, domain="other")
        self.assertEqual(self.call("W05", {}, FOREIGN)["items"], [])
        first_page = self.call("W05", {"limit": "1"})
        self.assertEqual(first_page["items"][0]["id"], legacy["id"])
        second_page = self.call("W05", {"limit": "1", "cursor": first_page["next"]})
        self.assertEqual(second_page["items"][0]["id"], queued["id"])
        self.assertEqual(self.call("W04", {"reason": "recover old lease"})["items"][0]["trigger"],
                         "lease-expired-or-unrecorded")
        released = self.call("W03", self.pin(queued, action="release", reason="no dispatch"))
        self.assertEqual(released["reservation"]["actual"], 0)

    def test_active_report_completes_and_leaves_usage_open(self):
        job = self.claim(self.schedule()["job"])
        data = {"jobId": job["id"], "jobRevision": job["revision"], "hostId": "host-a",
                "attemptId": job["attempts"][-1]["id"], "edition": "edition-v1", "accessBasis": "edition",
                "claims": [], "gaps": ["synthetic gap"]}
        result = self.call("A10", data, WORKER, handler=v1_workers.report)
        self.assertEqual(result["job"]["status"], "completed")
        self.assertEqual(result["result"]["evidenceRevisions"], {"edition": 1})
        self.assertTrue(self.call("W05", {"id": job["id"]})["job"]["usage"]["reconciliationRequired"])

    def test_scoped_restart_stops_an_unexpired_worker(self):
        job = self.claim(self.schedule()["job"])
        self.assertEqual(self.call("W04", {"reason": "restart", "restartHost": "host-b"})["items"], [])
        stopped, = self.call("W04", {"reason": "restart", "restartHost": "host-a"})["items"]
        self.assertEqual(stopped["trigger"], "worker-restarted")
        self.assertEqual(stopped["reservation"]["status"], "uncertain")
        self.reject(409, self.call, "W02", self.pin(stopped["job"], hostId="host-a"), WORKER)

    def test_retrieval_policy_grant_and_source_revision(self):
        self.seed("policy", "source-policy", {"effectiveAt": NOW, "rules": [
            {"id": "run", "outcome": "allow", "match": {"operation": "A08"}},
            {"id": "retrieve", "outcome": "allow", "match": {"operation": "retrieve"}},
        ]})
        self.seed_plan("restricted", sourcePolicy="source-policy")
        job = self.claim(self.schedule(planId="restricted")["job"])
        request = self.pin(job, hostId="host-a", evidenceId="edition", evidenceRevision=1,
                           edition="edition-v1", upstreamId="upstream")

        def verify(data, granted):
            return self.transaction("A27", lambda ctx: v1_workers.check_retrieval(
                ctx, data, lambda _, binding: granted and binding["evidenceId"] == "edition"), actor=WORKER)

        self.reject(403, verify, request, False)
        self.assertEqual(verify(request, True)["upstreamId"], "upstream")
        evidence = self.read("evidence", "edition")
        self.seed("evidence", "edition", dict(evidence, status="withdrawn"), 1)
        self.reject(409, verify, request, True)
        self.assertEqual(self.call("W04", {"reason": "withdrawn evidence"})["items"][0]["trigger"],
                         "worker-or-plan-authority-changed")


if __name__ == "__main__":
    unittest.main()

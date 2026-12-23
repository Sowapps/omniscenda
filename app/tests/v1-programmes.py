"""Offline A01–A18 contract tests using the real SQLite Context."""
import os
import sys
import tempfile
import unittest
from unittest import mock
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))

from v1_core import Context, Problem, connect, digest
from v1_programmes import claim_acquisition_attempt, handle, retry_acquisition


NOW = 1_800_000_000
HUMAN = {"id": "operator", "kind": "human", "controller": "staff", "ceiling": 50}
AGENT = {"id": "agent", "kind": "agent", "controller": "automation", "ceiling": 50}
WORKER = {"id": "worker", "kind": "service", "controller": "staff", "ceiling": 50}


def open_review(ctx, kind, row):
    return ctx.save("review", kind + "-" + row["id"], {
        "status": "pending", "subjectId": row["id"], "subjectRevision": row["revision"],
        "authorController": row["authorController"],
    })


def create_proposal(ctx, data):
    claim, = data["claims"]
    return {"proposal": ctx.save("proposal", "sample-" + claim["id"],
                                 dict(data, status="pending", authorController=ctx.actor["controller"]))}


class Programmes(unittest.TestCase):
    def setUp(self):
        working = os.environ.get("V1_PROGRAMMES_TEST_WORK")
        home = self.enterContext(tempfile.TemporaryDirectory(dir=working))
        self.home = Path(home)
        self.now = NOW
        self.db = connect(home)
        self.addCleanup(self.db.close)
        for name, function in (("v1_decisions", open_review), ("v1_drafts", create_proposal)):
            self.enterContext(mock.patch(name + "." + function.__name__, function))
        for domain in ("general", "history"):
            self.write("evidence", "source-" + domain, {
                "source": "register-" + domain,
                "status": "approved", "edition": "edition-1", "authenticated": True,
                "rights": {"cite": True, "retain": True}, "origin": "original", "upstream": ["edition-1"],
            }, domain=domain)
        self.seed()

    def transact(self, op, callback, *, actor=HUMAN, domain="general", db=None):
        db = self.db if db is None else db
        db.execute("BEGIN IMMEDIATE")
        try:
            result = callback(Context(db, self.home, actor, op, domain, now=self.now))
        except BaseException:
            db.rollback()
            raise
        db.commit()
        return result

    def call(self, op, data, **kwargs):
        return self.transact(op, lambda ctx: handle(ctx, data), **kwargs)

    def write(self, kind, key, payload, expected=0, **kwargs):
        return self.transact("seed", lambda ctx: ctx.save(kind, key, payload, expected), **kwargs)

    def seed(self, *, remaining=55, refresh=NOW + 100, expected=0):
        windows = []
        for name, amount in (("short", remaining), ("weekly", 70)):
            windows.append({"id": name + "-1", "class": name, "startsAt": NOW - 60,
                            "endsAt": NOW + 300, "observedAt": NOW - 1, "refreshAt": refresh,
                            "remaining": amount, "protected": 5, "nextRenewal": NOW + 300})
        self.write("capacity", "provider", {"unit": "tokens", "domains": ["general", "history"],
                                           "required": ["short", "weekly"], "windows": windows}, expected)

    def decide(self, kind, row, status="approved", **kwargs):
        return self.write(kind, row["id"], dict(row, status=status, decisionId="decision"),
                          row["revision"], **kwargs)

    def plan(self, *, amount=60, recurrence="weekly", domain="general"):
        receipt = self.call("A01", {
            "topic": "Source catalogue", "scope": "A bounded scope", "sources": ["source-" + domain],
            "recurrence": recurrence, "timeZone": "UTC", "deadline": NOW + 300, "provider": "provider",
            "limits": {"budget": amount, "perRun": min(amount, 40)},
        }, domain=domain)
        self.assertEqual(receipt["plan"]["status"], "pending")
        self.assertEqual(receipt["review"]["subjectRevision"], 1)
        return self.decide("plan", receipt["plan"], domain=domain)

    def run_data(self, plan, *, amount=30):
        return {"planId": plan["id"], "revision": plan["revision"], "windowStart": NOW,
                "windowEnd": NOW + 80, "expiresAt": NOW + 60, "amount": amount}

    def simulation_data(self, plan, *, amount=30):
        inputs = self.run_data(plan, amount=amount)
        inputs["id"] = inputs.pop("planId")
        return inputs

    def reject(self, status, call, *args, **kwargs):
        with self.assertRaises(Problem) as failure:
            call(*args, **kwargs)
        self.assertEqual(failure.exception.status, status)

    def test_plan_revision_and_human_pause(self):
        plan = self.plan()
        self.assertEqual(self.call("A02", {"dueBefore": str(NOW + 400)})["items"], [plan])
        newer = self.call("A04", {"id": plan["id"], "revision": plan["revision"],
                                  "changes": {"scope": "Narrowed"}, "reason": "Reduce scope"})
        self.assertEqual(newer["changed"], ["scope"])
        self.assertEqual(self.call("A03", {"id": plan["id"], "revision": "1"})["plan"]["status"], "pending")
        self.assertEqual(self.call("A03", {"id": plan["id"]})["plan"]["status"], "approved")
        resumed_input = {"id": plan["id"], "revision": plan["revision"], "reason": "Resume",
                         "pauseRevision": 1}
        self.call("A06", {"id": plan["id"], "revision": plan["revision"],
                         "reason": "Operator hold", "until": NOW + 2})
        self.now += 3
        self.reject(403, self.call, "A07", resumed_input, actor=AGENT)
        self.assertEqual(self.call("A07", resumed_input)["nextRunState"], "explicit-window-required")
        successor = self.decide("plan", newer["plan"])
        self.reject(409, self.call, "A08", self.run_data(plan))
        self.assertTrue(self.call("A05", self.simulation_data(successor))["eligible"])

    def test_atomic_run_and_late_usage(self):
        plan = self.plan()
        inputs = self.run_data(plan)
        preview = self.call("A05", self.simulation_data(plan))
        self.assertTrue(preview["eligible"])
        self.assertEqual(self.call("A16", {"provider": "provider"})["available"], 50)
        hold = self.call("A17", inputs)["reservation"]
        queued = self.call("A08", inputs)
        self.assertEqual(queued["reservation"], hold)
        self.assertEqual(self.call("A08", inputs), queued)
        self.assertEqual(len(self.call("A09", {"status": "queued"})["items"]), 1)
        self.reject(409, self.call, "A08", dict(inputs, windowStart=NOW - 1))
        stopped = self.call("A06", {"id": plan["id"], "revision": plan["revision"], "reason": "Stop"})
        self.assertEqual(stopped["stopped"][0]["id"], queued["job"]["id"])
        release = {"id": hold["id"], "revision": hold["revision"], "attemptId": hold["attemptId"],
                   "reason": "Waiting for the meter", "actual": None}
        uncertain = self.call("A18", release)["reservation"]
        self.assertTrue(self.call("A16", {"provider": "provider"})["unresolved"])
        self.reject(409, self.call, "A07", {"id": plan["id"], "revision": plan["revision"],
                                            "pauseRevision": 1, "reason": "Resume"})
        release.update(revision=uncertain["revision"], actual=33, reason="Meter receipt")
        settled = self.call("A18", release)
        self.assertEqual((settled["overrun"], settled["capacity"]["available"]), (3, 17))
        self.assertEqual(self.call("A18", release), settled)

    def test_supervisor_run_retains_operational_guards(self):
        supervisor = {"id": "supervisor", "controller": "supervisor", "kind": "agent",
                      "supervisor": True, "actions": ["A06", "A07", "A08", "A09"], "ceiling": 30}
        plan = self.plan()
        self.write("job", "other-work", {"kind": "decision-reassessment", "status": "queued"})
        inputs = self.run_data(plan)
        self.reject(403, self.call, "A08", dict(inputs, amount=31), actor=supervisor)
        self.assertEqual(self.call("A09", {}, actor=supervisor)["items"], [])
        queued = self.call("A08", inputs, actor=supervisor)
        self.assertEqual(self.call("A08", inputs, actor=supervisor), queued)
        self.assertEqual(self.call("A09", {}, actor=supervisor)["items"], [queued["job"]])
        self.assertEqual(self.call("A16", {"provider": "provider"})["available"], 20)
        self.assertFalse({"result", "roleRun", "sourcePolicy"} & queued["job"].keys())
        ref = {"id": plan["id"], "revision": plan["revision"]}
        pause = self.call("A06", dict(ref, reason="Stop shared work"), actor=supervisor)
        self.assertEqual(pause["stopped"], [{"id": queued["job"]["id"], "checkpoint": {"step": "reserved"}}])
        self.reject(409, self.call, "A07", dict(ref, pauseRevision=pause["pause"]["revision"],
                                               reason="Wait for settlement"), actor=supervisor)

    def test_overlapping_provider_windows_and_serialized_reservations(self):
        first = self.plan()
        second = self.plan(domain="history")
        def submit(plan, domain):
            db = connect(self.home)
            try:
                return self.call("A08", self.run_data(plan), domain=domain, db=db)
            except Problem as error:
                return error.status
            finally:
                db.close()
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = [pool.submit(submit, first, "general"), pool.submit(submit, second, "history")]
            values = [future.result() for future in outcomes]
        self.assertCountEqual([value if isinstance(value, int) else 200 for value in values], [200, 409])
        self.assertEqual([win["available"] for win in self.call("A16", {"provider": "provider"})["windows"]],
                         [20, 35])
        self.seed(remaining=None, expected=1)
        self.assertTrue(self.call("A16", {"provider": "provider"})["unknown"])

    def test_simulation_reports_known_shortfall_without_writing(self):
        plan = self.plan()
        self.seed(remaining=29, expected=1)
        forecast = self.call("A05", self.simulation_data(plan))
        self.assertEqual(forecast["expectedShortfall"], 6)
        self.assertFalse(forecast["eligible"])
        self.assertEqual(self.call("A09", {})["items"], [])
        self.assertEqual(self.call("A16", {"provider": "provider"})["available"], 24)

    def test_retries_preserve_receipts_and_expired_holds(self):
        plan = self.plan()
        output = self.call("A08", self.run_data(plan))
        job, hold = output["job"], output["reservation"]
        failed = self.write("job", job["id"], dict(job, status="failed"), job["revision"])
        retry = {"id": job["id"], "revision": failed["revision"], "reason": "Retry after failure",
                 "attemptId": hold["attemptId"], "expiresAt": NOW + 50}
        dispatch = lambda: self.transact("O17", lambda ctx: retry_acquisition(ctx, retry))
        self.reject(409, dispatch)
        self.call("A18", {"id": hold["id"], "revision": hold["revision"], "attemptId": hold["attemptId"],
                          "reason": "Confirmed no debit", "actual": 0})
        second = dispatch()
        self.assertEqual(second["job"]["checkpoint"], job["checkpoint"])
        self.assertNotEqual(second["reservation"]["attemptId"], hold["attemptId"])
        self.reject(409, dispatch)
        self.now = NOW + 51
        self.assertTrue(self.call("A16", {"provider": "provider"})["unresolved"])
        self.assertEqual(len(second["job"]["attempts"]), 2)

    def report(self, **origin):
        return {"edition": "edition-1", "accessBasis": "source-general", "gaps": ["Missing detail"],
                "claims": [{"id": "claim", "text": "Claim with citation", "evidence": ["source-general"]}],
                **origin}

    def test_result_review_proposal_and_withdrawal(self):
        receipt = self.call("A10", self.report(origin="Incidental observation"))
        row = receipt["result"]
        self.assertEqual(self.call("A11", {"id": row["id"]})["result"], row)
        request = {"id": row["id"], "revision": row["revision"], "claimIds": ["claim"]}
        self.reject(409, self.call, "A13", request)
        approved = self.decide("result", row)
        request["revision"] = approved["revision"]
        self.assertEqual(len(self.call("A13", request)["proposals"]), 1)
        self.assertEqual(len(self.call("A13", request)["duplicates"]), 1)
        self.assertEqual(len(self.call("A12", {"id": row["id"], "revision": approved["revision"]})["affectedProposals"]), 1)
        self.reject(404, self.call, "A11", {"id": row["id"]}, domain="history")
        self.write("evidence", "source-general", {"status": "withdrawn", "rights": {}}, 1)
        self.reject(409, self.call, "A13", request)
        self.assertFalse(self.call("A11", {"id": row["id"]})["detailsAvailable"])

    def test_running_result_and_atomic_review_failure(self):
        plan = self.plan()
        job = self.call("A08", self.run_data(plan))["job"]
        attempt = {"id": job["id"], "revision": job["revision"], "attemptId": job["attempts"][0]["id"]}
        def claim():
            return self.transact("A08", lambda ctx: claim_acquisition_attempt(ctx, attempt), actor=WORKER)
        row = claim()["job"]
        self.reject(409, claim)
        report = self.report(jobId=row["id"], jobRevision=row["revision"], attemptId=attempt["attemptId"])
        self.reject(403, self.call, "A10", report)
        with mock.patch("v1_decisions.open_review", side_effect=Problem(409, "Review failed")):
            self.reject(409, self.call, "A10", report, actor=WORKER)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM records WHERE kind='result'").fetchone()[0], 0)
        receipt = self.call("A10", report, actor=WORKER)
        self.assertEqual(receipt["job"]["status"], "completed")
        self.reject(409, self.call, "A10", report, actor=WORKER)

    def test_programme_service_cannot_report_without_a_lease(self):
        self.write("actor", WORKER["id"], dict(WORKER, programmeWorker=True))
        plan = self.plan()
        job = self.call("A08", self.run_data(plan))["job"]
        attempt = {"id": job["id"], "revision": job["revision"], "attemptId": job["attempts"][0]["id"]}
        def claim():
            return self.transact("A08", lambda ctx: claim_acquisition_attempt(ctx, attempt), actor=WORKER)
        self.reject(403, claim)
        # Reproduce an already claimed, unleased job from an older local worker.
        with mock.patch("v1_accounts.programme_worker", return_value=None):
            claimed = claim()
        report = self.report(jobId=job["id"], jobRevision=claimed["job"]["revision"],
                             attemptId=claimed["attemptId"])
        self.reject(409, self.call, "A10", report, actor=WORKER)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM records WHERE kind='result'").fetchone()[0], 0)

    def test_conflicting_registered_rows_are_quarantined_across_pages(self):
        item = {"ref": "same", "edition": "edition-1", "statement": "Recorded value"}
        entries = [item, dict(item, statement="Competing value"), dict(item, scope="other"),
                   dict(reversed(list(item.items())))]
        self.write("importPackage", "conflicts", {"status": "registered", "entries": entries,
                   "digest": digest(entries), "source": "source-general", "rights": "source-general"})
        data = {"packageId": "conflicts", "packageRevision": 1, "digest": digest(entries),
                "rights": "source-general", "source": "source-general", "pageSize": 2,
                "mapping": {"key": "ref", "text": "statement", "edition": "edition"}}
        first = self.call("A14", data)["job"]
        self.assertEqual(first["result"], {"staged": 1, "quarantined": 1})
        self.reject(409, self.call, "A14", dict(data, offset=1))
        self.reject(409, self.call, "A14", dict(data, pageSize=3))
        final = self.call("A14", dict(data, offset=2))["job"]
        self.assertEqual(final["result"], {"staged": 1, "quarantined": 2, "duplicate": 1})
        self.assertTrue(self.call("A14", data)["replayed"])
        self.reject(409, self.call, "A14", dict(data, offset=4))
        self.assertTrue(self.call("A14", dict(data, offset=2))["replayed"])
        rows = self.call("A15", {"id": final["id"]})["items"]
        self.assertEqual([r["status"] for r in rows], ["staged", "quarantined", "quarantined", "duplicate"])
        self.assertEqual(rows[0]["resultId"], rows[-1]["resultId"])
        for conflict in rows[1:3]:
            self.assertIn("Conflicting content", conflict["reason"])
            self.assertNotIn("resultId", conflict)
        self.assertEqual(self.call("A11", {"id": rows[0]["resultId"]})["result"]["claims"][0]["text"],
                         item["statement"])

    def test_import_paging_digest_quarantine_and_deduplication(self):
        sample = {"ref": "sample", "edition": "edition-1", "statement": "A bounded finding"}
        entries = [sample, None, sample]
        package = {"status": "registered", "entries": entries, "digest": digest(entries),
                   "source": "source-general", "rights": "source-general"}
        self.write("importPackage", "package", package)
        data = {"packageId": "package", "packageRevision": 1, "digest": package["digest"],
                "rights": "source-general", "source": "source-general", "pageSize": 2,
                "mapping": {"key": "ref", "text": "statement", "edition": "edition"}}
        self.reject(409, self.call, "A14", dict(data, digest="f" * 64))
        page = self.call("A14", data)["job"]
        self.assertEqual(page["checkpoint"]["nextOffset"], 2)
        self.assertTrue(self.call("A14", data)["replayed"])
        self.reject(409, self.call, "A14", dict(data, offset=3))
        completed = self.call("A14", dict(data, offset=2))["job"]
        self.assertEqual(completed["result"], {"staged": 1, "quarantined": 1, "duplicate": 1})
        first = self.call("A15", {"id": page["id"], "limit": 1})
        next_page = self.call("A15", {"id": page["id"], "cursor": first["next"]})
        self.assertEqual([item["status"] for item in next_page["items"]], ["quarantined", "duplicate"])
        self.assertEqual(first["items"][0]["resultId"], next_page["items"][1]["resultId"])


if __name__ == "__main__":
    unittest.main()

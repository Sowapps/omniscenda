"""Offline checks for O09–O20 against the application store and Python adapter."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))

from v1_api import FOUNDER, run
from v1_core import Context, Problem, connect
from v1_operations import handle

ANA = {"id": "ana", "controller": "ana", "kind": "human",
       "actions": [f"O{i:02}" for i in range(9, 21)], "ceiling": 3, "founder": False}
BOB = dict(ANA, id="bob", controller="bob")
RULES = [
    {"id": "local", "match": {"kind": "import"}, "outcome": "allow"},
    {"id": "restricted", "match": {"provider": "restricted"}, "outcome": "deny"},
]
KEY = "a" * 64


class OperationsTest(unittest.TestCase):
    def setUp(self):
        instance = tempfile.TemporaryDirectory()
        self.addCleanup(instance.cleanup)
        self.home = Path(instance.name)
        keys = self.home / "keys"
        keys.mkdir(mode=0o700)
        key = keys / "founder.key"
        key.touch(mode=0o600)
        key.write_text(KEY, encoding="ascii")
        self.db = connect(self.home)
        self.addCleanup(self.db.close)

    def call(self, operation, data=None, actor=ANA, domain="arts", now=100):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            result = handle(Context(self.db, self.home, actor, operation, domain, now), data or {})
        except BaseException:
            self.db.rollback()
            raise
        self.db.commit()
        return result

    def seed(self, kind, key, content, actor=ANA, domain="arts", revision=0, now=95):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            result = Context(self.db, self.home, actor, "seed", domain, now).save(kind, key, content, revision)
        except BaseException:
            self.db.rollback()
            raise
        self.db.commit()
        return result

    def api(self, operation, data, token=None, key=KEY, path=None):
        return run({"op": operation, "home": str(self.home), "key": key, "public": False,
                    "body": json.dumps({"domain": "arts", **data}), "token": token, "path": path or {}})

    def refuse(self, status, call, *args, **kwargs):
        with self.assertRaises(Problem) as failure:
            call(*args, **kwargs)
        self.assertEqual(failure.exception.status, status)

    def create_policy(self):
        return self.call("O11", {"id": "sources", "revision": 0, "rules": RULES, "reason": "Approved rules"},
                         FOUNDER)

    def test_policy_versions_and_due_dates(self):
        self.seed("plan", "programme", {"policyId": "sources", "status": "active"})
        self.seed("plan", "foreign", {"policyId": "sources"}, domain="other")
        self.refuse(403, self.call, "O11", {"id": "sources", "revision": 0, "rules": RULES, "reason": "Unapproved"})
        created = self.create_policy()
        self.assertEqual(created["pendingRechecks"]["sample"], [{"kind": "plan", "id": "programme", "revision": 1}])
        change = {"id": "sources", "revision": 1, "rules": [], "reason": "Hold", "effectiveAt": 200}
        self.refuse(403, self.call, "O11", dict(change, authority="ana"), FOUNDER)
        self.call("O11", change, FOUNDER)
        self.refuse(409, self.call, "O11", change, FOUNDER)
        first = self.call("O09", {"id": "sources", "limit": "1"})
        self.assertEqual((first["activeVersion"], first["latestVersion"], first["next"]), (1, 2, "1"))
        history = self.call("O09", {"id": "sources", "cursor": first["next"], "version": "2"})
        self.assertEqual(history["policy"]["revision"], 2)
        self.assertEqual(history["history"][0]["reason"], "Hold")
        self.assertEqual(self.call("O09", {"id": "sources"}, now=200)["activeVersion"], 2)
        self.refuse(404, self.call, "O09", {"id": "sources", "version": "1"}, FOUNDER, "other")
        self.refuse(400, self.call, "O09", {"id": "sources", "version": True})

    def test_policy_simulates_conflicts_and_pinned_authorized_samples(self):
        self.create_policy()
        hypothetical = self.call("O10", {"rules": RULES, "cases": [
            {"kind": "import", "provider": "restricted"}, {"kind": "import"}, {}]})
        self.assertEqual([row["after"]["outcome"] for row in hypothetical["cases"]], ["deny", "allow", "hold"])
        self.assertEqual((hypothetical["changed"], hypothetical["conflicts"]), (2, 1))
        self.seed("job", "work", {"status": "failed", "kind": "import"})
        self.seed("job", "work", {"status": "failed", "kind": "research"}, revision=1)
        query = {"id": "sources", "version": 1, "sample": [{"id": "work", "revision": 1}], "rules": []}
        sample = self.call("O10", query)
        self.assertEqual((sample["cases"][0]["before"]["outcome"], sample["changed"]), ("allow", 1))
        self.refuse(404, self.call, "O10", query, BOB)
        self.refuse(400, self.call, "O10", {"rules": RULES, "cases": [], "sample": query["sample"]})
        self.refuse(400, self.call, "O10", {"rules": RULES + RULES, "cases": [{}]})

    def test_audit_and_metrics_are_scoped_and_redacted(self):
        self.db.executemany("INSERT INTO audit VALUES(NULL,?,?,?,?,?,?,?)", [
            (95, "ana", "O16", "arts", "work", 200, 4),
            (96, "ana", "O17", "arts", "work", 409, 8),
            (97, "bob", "O16", "arts", "private", 403, 2),
            (98, "ana", "O16", "other", "foreign", 200, 4),
        ])
        self.refuse(403, self.call, "O12", {"actor": "bob"})
        first = self.call("O12", {"entity": "work", "limit": "1"})
        second = self.call("O12", {"cursor": first["next"], "action": "O17", "result": "409"})
        self.assertEqual([r["result"] for r in first["items"] + second["items"]], [200, 409])
        self.assertEqual(len(self.call("O12", {}, FOUNDER)["items"]), 3)
        self.assertNotIn("content", first["items"][0])
        usage = {"id": "receipt-1", "unit": "tokens", "amount": 12}
        cohort = {"provider": "synthetic", "planId": "programme"}
        self.seed("job", "work", dict(cohort, status="completed", usageReceipt=usage))
        self.seed("result", "end", dict(cohort, status="satisfied", usageReceipt=usage))
        self.seed("job", "pending", dict(cohort, status="queued"))
        self.seed("job", "secret", dict(cohort, status="queued"), BOB)
        self.seed("decision", "reverse", {"status": "reversed"})
        view = self.call("O13", {"from": "90", "to": "99"})
        self.assertEqual((view["traffic"]["refusals"], view["traffic"]["meanLatencyMs"], view["reversals"]),
                         (1, 6, 1))
        self.assertEqual(view["cost"]["observedByUnit"], {"tokens": 12})
        self.assertEqual(view["cost"]["missingObservations"], 1)
        selected = self.call("O13", {"provider": "synthetic", "planId": "programme"})
        self.assertEqual((selected["funnel"]["job"], selected["traffic"], selected["coverage"]), (2, None, {"satisfied": 1}))
        self.seed("result", "conflict", dict(cohort, usageReceipt=dict(usage, amount=13)))
        conflict = self.call("O13")["cost"]
        self.assertEqual((conflict["observedByUnit"], conflict["conflictingReceipts"]), ({}, 1))

    def test_jobs_visibility_and_stop_receipt(self):
        self.seed("job", "work", {"kind": "import", "status": "running", "checkpoint": {"offset": 4},
                                  "activeReservation": "reservation-A", "usageReceipt": {"id": "usage-A"}})
        self.seed("job", "queue", {"kind": "import", "status": "queued"})
        self.seed("job", "secret", {"kind": "import", "status": "running"}, BOB)
        self.seed("job", "foreign", {"kind": "import", "status": "running"}, domain="other")
        self.assertEqual([j["id"] for j in self.call("O14", {"kind": "import", "state": "running"})["items"]], ["work"])
        self.assertEqual(len(self.call("O14", {"limit": "2"}, FOUNDER)["items"]), 2)
        self.refuse(404, self.call, "O15", {"id": "secret"})
        self.refuse(404, self.call, "O15", {"id": "foreign"}, FOUNDER)
        self.refuse(403, self.call, "O16", {"id": "work", "revision": 1, "reason": "Stop", "authority": "bob"})
        first = self.call("O16", {"id": "work", "revision": 1, "reason": "Pause at checkpoint"})
        self.assertFalse(first["confirmed"])
        self.assertEqual(first["job"]["status"], "running")
        self.assertEqual(first["stop"]["checkpoint"], {"offset": 4})
        self.assertEqual(first["job"]["activeReservation"], "reservation-A")
        self.assertEqual(first["job"]["usageReceipt"], {"id": "usage-A"})
        self.assertEqual(self.call("O15", {"id": "work"}), {"job": first["job"]})
        self.refuse(409, self.call, "O16", {"id": "work", "revision": 1, "reason": "Stale"})
        repeated = self.call("O16", {"id": "work", "revision": 2, "reason": "Again"})
        self.assertEqual(repeated["stop"], first["stop"])
        self.assertTrue(self.call("O16", {"id": "queue", "revision": 1, "reason": "Stop early"})["confirmed"])

    def test_retry_recovery_keeps_accounting_and_respects_bounds(self):
        job = {"kind": "import", "status": "failed", "checkpoint": {"offset": 1},
               "attempts": [{"id": "failed-A", "status": "failed"}], "maxAttempts": 2,
               "result": "partial", "usageReceipt": {"id": "actual-A", "amount": 5, "unit": "tokens"}}
        self.seed("job", "work", job)
        request = {"id": "work", "revision": 1, "attempt": "failed-A", "checkpoint": {"offset": 1}}
        self.refuse(409, self.call, "O17", dict(request, attempt="stale"))
        self.refuse(409, self.call, "O17", dict(request, checkpoint={"offset": True}))
        recovered = self.call("O17", request)
        self.assertEqual(recovered["attempt"]["previous"], "failed-A")
        self.assertFalse(recovered["attempt"]["dispatchAuthorized"])
        self.assertTrue(recovered["job"]["recoveryOnly"])
        self.assertEqual(recovered["job"]["usageReceipt"], job["usageReceipt"])
        self.assertEqual(recovered["job"]["result"], "partial")
        self.assertEqual(recovered["job"]["attempts"][0], job["attempts"][0])
        self.refuse(409, self.call, "O17", request)
        self.seed("job", "work", dict(recovered["job"], status="failed"), revision=2)
        self.refuse(409, self.call, "O17", dict(request, revision=3, attempt=recovered["attempt"]["id"]))
        self.seed("job", "settled", dict(job, effectReceipt="effect"))
        self.assertTrue(self.call("O17", dict(request, id="settled"))["reused"])
        self.seed("job", "billable", dict(job, unresolvedSpend=True))
        self.refuse(409, self.call, "O17", dict(request, id="billable"))
        self.seed("job", "unreconciled", dict(job, attempts=[{"id": "failed-A", "status": "running"}]))
        self.refuse(409, self.call, "O17", dict(request, id="unreconciled"))
        self.seed("plan", "blocked", {"status": "paused"})
        self.seed("job", "planned", dict(job, planId="blocked"))
        self.refuse(409, self.call, "O17", dict(request, id="planned"))
        self.seed("job", "protected", dict(job, status="stopped", stopRequested={"actor": "founder"}))
        self.refuse(403, self.call, "O17", dict(request, id="protected"))
        self.seed("job", "older", dict(job, attempts=1))
        self.assertEqual(self.call("O17", dict(request, id="older", attempt=1))["job"]["attempts"], 2)

    def test_notices_are_personal_even_for_the_founder(self):
        self.seed("notice", "news", {"recipient": "ana", "status": "issued", "text": "Decision followed up"}, BOB)
        self.seed("notice", "private", {"recipient": "bob", "status": "issued"})
        self.seed("notice", "legacy", {"status": "issued"})
        self.seed("notice", "foreign", {"recipient": "ana"}, domain="other")
        self.assertEqual([n["id"] for n in self.call("O18")["items"]], ["news", "legacy"])
        self.assertFalse(self.call("O18", {}, FOUNDER)["items"])
        self.refuse(403, self.call, "O18", {"recipient": "ana"}, FOUNDER)
        self.refuse(404, self.call, "O19", {"id": "news", "revision": 1}, FOUNDER)
        self.refuse(404, self.call, "O19", {"id": "private", "revision": 1})
        receipt = self.call("O19", {"id": "news", "revision": 1})
        self.refuse(409, self.call, "O19", {"id": "news", "revision": 1})
        repeated = self.call("O19", {"id": "news", "revision": 2})
        self.assertEqual(receipt, repeated)
        notices = self.call("O18", {"state": "acknowledged"})["items"]
        self.assertEqual([(n["id"], n["status"], n["text"]) for n in notices],
                         [("news", "issued", "Decision followed up")])

    def test_health_tracks_backup_journal_precondition(self):
        from contextlib import closing
        import sqlite3
        from requests_store import RequestStore
        from v1_maintenance import REQUESTS
        RequestStore(self.home)
        with closing(sqlite3.connect(self.home / "requests" / REQUESTS)) as db:
            self.assertEqual(db.execute("PRAGMA journal_mode=WAL").fetchone()[0], "wal")
        self.assertFalse(self.api("O20", {})["ready"])

    def test_adapter_routes_and_replays_receipts(self):
        self.refuse(401, self.api, "O20", {}, key=None)
        self.assertFalse(self.api("O20", {})["ready"])
        self.assertFalse((self.home / "requests").exists())
        from requests_store import RequestStore
        RequestStore(self.home)
        self.assertEqual(self.api("O20", {})["dependencies"],
                         {"repository": "ready", "workers": "unknown", "providers": "unknown"})
        policy = {"revision": 0, "rules": RULES, "reason": "Approved"}
        created = self.api("O11", policy, "create-policy", path={"id": "sources"})
        self.assertEqual(self.api("O11", policy, "create-policy", path={"id": "sources"}), created)
        self.refuse(409, self.api, "O11", dict(policy, reason="Changed"), "create-policy", path={"id": "sources"})
        self.assertEqual(self.api("O09", {"version": "1"}, path={"id": "sources"})["latestVersion"], 1)
        self.seed("job", "work", {"status": "failed", "attempts": [], "checkpoint": None})
        attempt = {"revision": 1, "attempt": None, "checkpoint": None}
        with ThreadPoolExecutor(max_workers=2) as pool:
            calls = [pool.submit(self.api, "O17", attempt, "recover", KEY, {"id": "work"}) for _ in range(2)]
        one, two = (result.result() for result in calls)
        self.assertEqual(one, two)
        self.assertEqual(len(one["job"]["attempts"]), 1)
        self.refuse(409, self.api, "O17", attempt, "different-recover", path={"id": "work"})
        self.assertEqual(self.api("O13", {})["traffic"]["refusals"], 3)

    def test_adapter_process_protocol(self):
        executable = Path(__file__).resolve().parents[1] / "bin" / "v1_api.py"
        request = {"home": str(self.home), "op": "O20", "public": True, "key": KEY, "body": "{}"}
        response = subprocess.run([sys.executable, "-IB", str(executable)], input=json.dumps(request),
                                  capture_output=True, text=True, check=True, timeout=10)
        status, body = response.stdout.splitlines()
        self.assertEqual(status, "200")
        self.assertFalse(json.loads(body)["ready"])


if __name__ == "__main__":
    unittest.main()

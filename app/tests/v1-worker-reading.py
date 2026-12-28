"""Restricted reader delegation through the offline V1 request adapter."""
from contextlib import closing
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))

import v1_api
from v1_accounts import _actor_operations
from v1_core import Context, Problem, connect
from v1_decisions import save_update


NOW = 1_800_000_000
PERSON = {"id": "person-1", "revision": 1, "title": "Emile Beaumont", "type": "person",
          "slug": "person-1", "lang": "en", "facts": [], "sources": [], "relations": [],
          "sections": [], "url": "/en/wiki/person-1"}


class WorkerReadingTest(unittest.TestCase):
    def setUp(self):
        self.home = self.enterContext(tempfile.TemporaryDirectory(dir=Path.cwd()))
        connect(self.home).close()
        self.enterContext(patch.dict("os.environ", {"OS_READER_MODE": "restricted"}))
        self.enterContext(patch("v1_api.time.time", return_value=NOW))
        _actor_operations.cache_clear()
        self.addCleanup(_actor_operations.cache_clear)

    def call(self, operation, token=None, *, actor=v1_api.FOUNDER, **data):
        message = {"op": operation, "home": self.home, "public": False, "cli": True,
                   "body": json.dumps(data), "token": token}
        with patch("v1_api.identity", return_value=(actor, None)):
            return v1_api.run(message)

    def grant(self, actor, token, *actions, **scope):
        return self.call("O07", token, principal=actor["id"], actions=list(actions), ceiling=20,
                         expires=NOW + 100, **scope)

    def test_explicit_restricted_read_grant_unlocks_automatic_target_claim(self):
        author = self.call("O03", "author", kind="agent", identityRef="fixture:author",
                           editorialRole="author", fingerprint="a" * 64)
        worker = self.call("O03", "worker", kind="service", identityRef="fixture:worker",
                           controller=author["id"], fingerprint="b" * 64)
        self.assertEqual(author["controller"], author["id"])
        self.assertEqual(worker["controller"], author["id"])
        self.grant(author, "plan-grant", "A01", "T02", "A08")
        self.grant(worker, "claim-grant", "A08", "A27")
        for operation in ("R01", "A19", "D04"):
            with self.assertRaisesRegex(Problem, "An operation cannot be delegated") as denied:
                self.grant(worker, "unrelated-" + operation, operation)
            self.assertEqual(denied.exception.status, 403)

        projection = {"edition": "fixture", "articles": [PERSON]}
        with patch("v1_requests.catalogue", return_value=projection):
            receipt = self.call("A19", "need", text="When was Emile Beaumont born?", locale="en")
        part, = receipt["history"][-1]["assessment"]["parts"]
        target = part["targetId"]
        self.assertTrue(part["automatic"])

        plan = self.call("A01", "plan", actor=author, topic="Synthetic programme",
                         scope="One missing date", sources=[], recurrence="once", timeZone="UTC",
                         deadline=NOW + 250, provider="fixture", limits={"budget": 100, "perRun": 20})["plan"]
        plan = self.call("T02", "attach", actor=author, id=plan["id"], revision=plan["revision"],
                         reason="Check automatic gap", targets=[{"id": target, "revision": 1, "amount": 10}])["plan"]
        with closing(connect(self.home)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            ctx = Context(db, self.home, v1_api.FOUNDER, "fixture", now=NOW)
            plan = save_update(ctx, "plan", plan, status="approved", decisionId="fixture-approval")
        self.call("A25", "capacity", provider="fixture", unit="items", domains=["general"],
                  required=["short"], windows=[{"id": "window", "class": "short", "startsAt": NOW - 10,
                  "endsAt": NOW + 300, "observedAt": NOW, "refreshAt": NOW + 200, "remaining": 500,
                  "protected": 10}])
        run = self.call("A08", "queue", actor=author, planId=plan["id"], revision=plan["revision"],
                        windowStart=NOW, windowEnd=NOW + 100, expiresAt=NOW + 30, amount=10)
        job = run["job"]
        self.assertEqual(run["allocation"]["targetId"], target)
        claim = {"id": job["id"], "revision": job["revision"], "attemptId": job["attempts"][-1]["id"],
                 "hostId": "fixture-host"}
        with self.assertRaisesRegex(Problem, "No active grant") as denied:
            self.call("R02", actor=worker, id=PERSON["id"], lang="en")
        self.assertEqual(denied.exception.status, 403)
        with self.assertRaisesRegex(Problem, "Current coverage requires reading authority") as denied:
            self.call("A27", "claim", actor=worker, **claim)
        self.assertEqual(denied.exception.status, 403)
        with closing(connect(self.home)) as db:
            ctx = Context(db, self.home, v1_api.FOUNDER, "fixture", now=NOW)
            self.assertEqual(ctx.get("job", job["id"]), job)
            self.assertEqual(ctx.get("targetReservation", run["reservation"]["id"])["status"], "reserved")

        self.grant(worker, "other-domain-grant", "R02", domain="other")
        with self.assertRaisesRegex(Problem, "Current coverage requires reading authority") as denied:
            self.call("A27", "claim", actor=worker, **claim)
        self.assertEqual(denied.exception.status, 403)

        grant = self.grant(worker, "read-grant", "R02")
        self.assertEqual(self.grant(worker, "read-grant", "R02"), grant)
        with patch("v1_reader.bridge", return_value=dict(edition=projection["edition"], article=PERSON)):
            self.assertEqual(self.call("R02", actor=worker, id=PERSON["id"], lang="en")["article"], PERSON)
        with patch("v1_requests.catalogue", return_value=projection) as reread:
            claimed = self.call("A27", "claim", actor=worker, **claim)
            self.assertEqual(self.call("A27", "claim", actor=worker, **claim), claimed)
            reread.assert_called_once()
        self.assertEqual(claimed["target"]["identity"], PERSON["id"])
        attempt = claimed["job"]["attempts"][-1]
        self.assertEqual((attempt["status"], attempt["worker"], attempt["hostId"]),
                         ("running", worker["id"], claim["hostId"]))
        with self.assertRaisesRegex(Problem, "No active grant") as denied:
            self.call("R01", actor=worker, q=PERSON["title"])
        self.assertEqual(denied.exception.status, 403)
        self.call("O08", "revoke-read", id=grant["id"], revision=grant["revision"], reason="End reading grant")
        with self.assertRaisesRegex(Problem, "No active grant") as denied:
            self.call("R02", actor=worker, id=PERSON["id"], lang="en")
        self.assertEqual(denied.exception.status, 403)


if __name__ == "__main__":
    unittest.main()

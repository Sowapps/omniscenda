"""Replay the named-account contract against the real V1 Context and SQLite store."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))

from v1_accounts import authenticate, authorize, handle, resume
from v1_core import Context, Problem, connect


FOUNDER = {"id": "founder", "founder": True, "ceiling": 50}
ALICE_KEY = "11" * 32
AGENT_KEY = "22" * 32
OTHER_KEY = "33" * 32


def fingerprint(key):
    return hashlib.sha256(key.encode()).hexdigest()


class AccountsTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = temporary.name
        self.db = connect(self.home)
        self.addCleanup(self.db.close)
        self.alice = self.register(ALICE_KEY, "human", "directory:alice", expires=300)
        self.agent = self.register(AGENT_KEY, "agent", "registry:assistant", controller=self.alice["id"])

    def call(self, operation, data=None, *, actor=FOUNDER, domain="general", now=100):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            ctx = Context(self.db, self.home, actor, operation, domain, now)
            if operation in {f"O{number:02d}" for number in range(1, 9)}:
                return handle(ctx, {} if data is None else data)
            return authorize(ctx)

    def rejected(self, status, function, *args, **kwargs):
        with self.assertRaises(Problem) as failure:
            function(*args, **kwargs)
        self.assertEqual(failure.exception.status, status)

    def register(self, key, kind, reference, **extra):
        return self.call("O03", dict(kind=kind, identityRef=reference, fingerprint=fingerprint(key), **extra))

    def grant(self, principal, *, actions=None, ceiling=20, expires=180, domain="general"):
        return self.call("O07", {
            "principal": principal["id"], "actions": actions if actions is not None else ["P03"],
            "ceiling": ceiling, "expires": expires,
        }, domain=domain)

    def test_registration_authentication_and_secret_free_views(self):
        self.assertEqual(self.alice["revision"], 1)
        self.assertEqual(self.alice["controller"], self.alice["id"])
        self.assertEqual(self.agent["controller"], self.alice["id"])
        identity = authenticate(self.db, ALICE_KEY, 100)
        self.assertEqual(identity, resume(self.db, self.alice["id"], fingerprint(ALICE_KEY), 100))
        self.assertEqual(set(identity), {"id", "kind", "controller", "founder", "expires"})
        who = self.call("O01", actor=identity)
        self.assertEqual(who["actions"], ["O01", "O06"])
        self.assertEqual(who["expires"], 300)
        self.assertEqual(who["ceiling"], 0)
        self.rejected(403, self.call, "P03", actor=identity)
        projection = json.dumps([self.alice, self.agent, who, self.call("O02")])
        history = [row["content"] for row in self.db.execute("SELECT content FROM history WHERE kind='actor'")]
        for key in (ALICE_KEY, AGENT_KEY):
            self.assertNotIn(key, projection)
            self.assertNotIn(fingerprint(key), projection)
            self.assertTrue(all(fingerprint(key) not in content and key not in content for content in history))
        self.rejected(400, self.call, "O03", {
            "kind": "human", "identityRef": "directory:new", "key": OTHER_KEY,
        })

    def test_authentication_refuses_malformed_expired_or_mismatched_identity(self):
        for key in (None, "f" * 63, "A" * 64, OTHER_KEY, fingerprint(ALICE_KEY)):
            self.rejected(401, authenticate, self.db, key, 100)
        self.rejected(401, resume, self.db, self.agent["id"], fingerprint(ALICE_KEY), 100)
        self.rejected(401, resume, self.db, None, fingerprint(ALICE_KEY), 100)
        self.rejected(401, authenticate, self.db, ALICE_KEY, 300)
        self.rejected(401, resume, self.db, self.alice["id"], fingerprint(ALICE_KEY), 300)

    def test_registration_invariants_and_rollback(self):
        self.rejected(409, self.register, ALICE_KEY, "human", "directory:second")
        self.rejected(409, self.register, OTHER_KEY, "human", "directory:alice")
        self.rejected(400, self.register, OTHER_KEY, "service", "registry:test")
        self.rejected(403, self.register, OTHER_KEY, "service", "registry:test", controller=self.agent["id"])
        self.rejected(403, self.register, OTHER_KEY, "service", "registry:test", controller="missing")
        self.rejected(400, self.register, OTHER_KEY, "human", OTHER_KEY)
        service = self.register(OTHER_KEY, "service", "registry:test", controller="founder")
        self.assertEqual(authenticate(self.db, OTHER_KEY, 100)["id"], service["id"])
        self.assertEqual(len(self.call("O02")["items"]), 3)
        self.assertFalse(any(row["founder"] for row in self.call("O02")["items"]))

    def test_founder_controls_and_self_inspection(self):
        self.grant(self.alice)
        identity = authenticate(self.db, ALICE_KEY, 100)
        for op in ("O02", "O03", "O04", "O05", "O07", "O08", "O11"):
            self.rejected(403, self.call, op, actor=identity)
        self.rejected(403, self.call, "O06", {"principal": self.agent["id"]}, actor=identity)
        self.rejected(403, self.call, "O06", {"domain": "other"}, actor=identity)
        self.assertEqual(self.call("O06", actor=identity)["items"][0]["principal"], self.alice["id"])
        self.assertEqual(self.call("O01", actor=FOUNDER)["id"], "founder")

    def test_persistence_and_transaction_rollback(self):
        self.db.execute("BEGIN IMMEDIATE")
        ctx = Context(self.db, self.home, FOUNDER, "O03", now=100)
        handle(ctx, {"kind": "human", "identityRef": "directory:uncommitted",
                     "fingerprint": fingerprint(OTHER_KEY)})
        self.db.rollback()
        reader = connect(self.home)
        try:
            self.rejected(401, authenticate, reader, OTHER_KEY, 100)
            self.assertEqual(authenticate(reader, ALICE_KEY, 100)["id"], self.alice["id"])
        finally:
            reader.close()
        self.assertEqual(self.register(OTHER_KEY, "human", "directory:uncommitted")["revision"], 1)

    def test_delegation_policy_and_action_specific_ceiling(self):
        self.grant(self.agent, actions=["P03"], ceiling=10)
        self.grant(self.agent, actions=["P03"], ceiling=15, expires=120)
        self.grant(self.agent, actions=["P05"], ceiling=40)
        identity = authenticate(self.db, AGENT_KEY, 100)
        for operation, ceiling in (("P03", 15), ("P05", 40)):
            self.assertEqual(self.call(operation, actor=identity)["ceiling"], ceiling)
        self.assertEqual(self.call("P03", actor=identity, now=120)["ceiling"], 10)
        self.assertEqual(self.call("O01", actor=identity)["ceilings"], {"P03": 15, "P05": 40})
        self.rejected(403, self.call, "P03", actor=identity, domain="arts")
        self.rejected(403, self.call, "P03", actor=identity, now=180)
        for forbidden in ("O07", "O11", "R01", "O24", "P99"):
            self.rejected(403, self.grant, self.agent, actions=[forbidden])
        self.rejected(400, self.grant, self.agent, actions=["P03", "P03"])
        self.rejected(403, self.grant, self.agent, ceiling=51)
        self.rejected(400, self.grant, self.agent, ceiling=True)
        self.rejected(403, self.grant, self.alice, expires=301)
        self.rejected(403, self.grant, FOUNDER)
        self.rejected(403, self.call, "O07", {
            "principal": self.alice["id"], "actions": ["P03"], "ceiling": 5, "expires": 150, "scope": "*",
        })

    def test_scoped_suspension_and_matching_restoration(self):
        self.grant(self.agent, domain="arts")
        self.grant(self.agent, domain="science")
        agent = authenticate(self.db, AGENT_KEY, 100)
        actor_id = self.alice["id"]
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            ctx = Context(self.db, self.home, {"id": agent["id"]}, "A08", "arts", 100)
            ctx.save("job", "queued-arts", {"status": "queued"})
        suspended = self.call("O04", {"id": actor_id, "revision": 1, "reason": "Account review"}, domain="arts")
        self.assertEqual(suspended["status"], "suspended")
        self.assertEqual(suspended["invalidateSessionsFor"], [])
        self.assertEqual(suspended["affectedAssignments"]["items"], [
            {"kind": "job", "id": "queued-arts", "domain": "arts"}
        ])
        self.assertEqual(authenticate(self.db, AGENT_KEY, 101), agent)
        self.rejected(403, self.call, "O01", actor=agent, domain="arts", now=101)
        self.assertEqual(self.call("P03", actor=agent, domain="science", now=101)["ceiling"], 20)
        restore = dict(id=actor_id, revision=2, suspensionId=suspended["suspensionId"],
                       reviewRef="review:restore", reason="Review complete")
        self.rejected(409, self.call, "O05", dict(restore, revision=1), domain="arts", now=102)
        self.rejected(409, self.call, "O05", restore, domain="science", now=102)
        self.assertEqual(self.call("O05", restore, domain="arts", now=102)["status"], "active")
        self.assertEqual(self.call("P03", actor=agent, domain="arts", now=102)["ceiling"], 20)

    def test_global_suspension_marks_sessions_and_keeps_revocation_and_expiry(self):
        revoked = self.grant(self.agent, expires=200)
        self.grant(self.agent, actions=["P05"], expires=110)
        self.grant(self.agent, actions=["P06"], expires=200)
        agent = authenticate(self.db, AGENT_KEY, 100)
        suspended = self.call("O04", {"id": self.alice["id"], "revision": 1,
                                     "scope": "*", "reason": "Global review"}, now=103)
        self.assertEqual(set(suspended["invalidateSessionsFor"]), {self.alice["id"], self.agent["id"]})
        self.rejected(401, authenticate, self.db, AGENT_KEY, 104)
        self.rejected(401, resume, self.db, self.alice["id"], fingerprint(ALICE_KEY), 104)
        self.rejected(403, self.call, "P06", actor=agent, now=104)
        self.call("O08", {"id": revoked["id"], "revision": 1, "reason": "Withdraw authority"}, now=105)
        restored = self.call("O05", {"id": self.alice["id"], "revision": 2, "scope": "*",
                                     "suspensionId": suspended["suspensionId"], "reviewRef": "review:clear",
                                     "reason": "Identity confirmed"}, now=112)
        self.assertEqual(restored["expiredGrantCount"], 1)
        self.assertEqual(restored["revokedGrantCount"], 1)
        agent = authenticate(self.db, AGENT_KEY, 112)
        self.rejected(403, self.call, "P03", actor=agent, now=112)
        self.rejected(403, self.call, "P05", actor=agent, now=112)
        self.assertEqual(self.call("P06", actor=agent, now=112)["ceiling"], 20)

    def test_scheduled_revocation_bounds_and_stale_grant_revision(self):
        grant = self.grant(self.alice)
        revoke = {"id": grant["id"], "revision": 1, "reason": "Policy end", "effectiveAt": 130}
        self.rejected(404, self.call, "O08", revoke, domain="arts", now=110)
        self.rejected(409, self.call, "O08", dict(revoke, revision=2), now=110)
        self.rejected(400, self.call, "O08", dict(revoke, effectiveAt=109), now=110)
        receipt = self.call("O08", revoke, now=110)
        self.assertEqual(receipt["status"], "active")
        self.assertEqual(receipt["revision"], 2)
        self.assertEqual(receipt["pendingEffects"]["effectiveAt"], 130)
        self.rejected(409, self.call, "O08", revoke, now=110)
        alice = authenticate(self.db, ALICE_KEY, 129)
        self.assertEqual(self.call("P03", actor=alice, now=129)["ceiling"], 20)
        self.rejected(403, self.call, "P03", actor=alice, now=130)
        self.assertEqual(self.call("O06", {"from": "130"}, actor=alice, now=130)["items"], [])
        grants = self.call("O06", {"from": "129", "until": "130"}, actor=alice, now=130)["items"]
        self.assertEqual(grants[0]["status"], "revoked")

    def test_filters_and_cursor_validate_before_listing(self):
        services = self.call("O02", {"kind": "agent", "limit": "1"})
        self.assertEqual([row["id"] for row in services["items"]], [self.agent["id"]])
        first = self.call("O02", {"limit": 1})
        follow = self.call("O02", {"cursor": first["next"], "limit": 1})
        self.assertEqual(follow["items"][0]["id"], self.agent["id"])
        self.assertIsNone(follow["next"])
        self.grant(self.alice, actions=["P04"])
        self.grant(self.agent, actions=["P03"])
        filtered = self.call("O06", {"operation": "P03", "limit": 1})
        self.assertEqual(filtered["items"][0]["principal"], self.agent["id"])
        self.assertIsNone(filtered["next"])
        for bad in (None, "-1", False, 101, [], "1.5"):
            self.rejected(400, self.call, "O02", {"limit": bad})


if __name__ == "__main__":
    unittest.main()

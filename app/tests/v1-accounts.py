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

    def test_a_temporary_key_only_serves_to_make_the_real_one(self):
        renew = lambda key, now: handle(Context(self.db, self.home, authenticate(self.db, key, now), "O27", "general", now), dict(fingerprint=fingerprint(new)))
        temporary, new = "88" * 32, "99" * 32
        person = self.register(temporary, "human", "directory:operator", temporary=True)
        self.grant(person, actions=["A19", "K02"], expires=100000)
        self.rejected(400, self.register, "aa" * 32, "agent", "registry:robot", controller=person["id"], temporary=True)
        early = authenticate(self.db, temporary, 699)
        self.assertEqual(early["id"], person["id"])
        # Even with a grant, it reads nothing and launches nothing.
        self.assertEqual(self.call("O01", actor=early, now=699)["actions"], ["O01", "O27"])
        # The transport checks once, then the operation checks again with what it received.
        ctx = Context(self.db, self.home, early, "O01", "general", 699)
        ctx.actor = authorize(ctx)
        profile = handle(ctx, {})
        self.assertEqual((profile["actions"], profile["ceilings"]), (["O01", "O27"], {}))
        for operation in ("K02", "A19", "O06"):
            self.rejected(403, self.call, operation, actor=early, now=699)
        self.rejected(401, authenticate, self.db, temporary, 700)
        # Too late, a new link replaces it. A living key is never replaced by someone else.
        again = "bb" * 32
        self.call("O03", dict(kind="human", identityRef="directory:operator", fingerprint=fingerprint(again), temporary=True, recoverActor=person["id"], revision=1), now=800)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            renew(again, 900)
        self.rejected(401, authenticate, self.db, again, 901)
        self.assertEqual(authenticate(self.db, new, 100000)["id"], person["id"])
        self.rejected(409, self.call, "O03", dict(kind="human", identityRef="directory:operator", fingerprint=fingerprint("cc" * 32), recoverActor=person["id"], revision=1), now=901)
        # The digest of a former key opens nothing again, and nobody renews the key of an agent or of the founder.
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self.rejected(409, renew, new, 902)
            self.rejected(403, handle, Context(self.db, self.home, FOUNDER, "O27", "general", 902), dict(fingerprint="dd" * 32))
            self.rejected(403, handle, Context(self.db, self.home, authenticate(self.db, AGENT_KEY, 200), "O27", "general", 200), dict(fingerprint="dd" * 32))
        actor = self.call("K02", actor=authenticate(self.db, new, 902), now=902)
        self.assertEqual(set(actor["actions"]), {"O01", "O06", "O27", "A19", "K02"})

    def test_programme_worker_obeys_author_lifetime_and_role(self):
        author = self.register(OTHER_KEY, "agent", "editor:writer", editorialRole="author", expires=150)
        key = "77" * 32
        self.rejected(403, self.register, key, "agent", "editor:impostor", controller=author["id"])
        worker = self.register(key, "service", "editor:worker", controller=author["id"])
        self.assertEqual(worker["controller"], author["id"])
        self.rejected(403, self.grant, worker, actions=["D04"])
        self.grant(worker, actions=["A08", "A27", "A10", "A18"])
        actor = authenticate(self.db, key, 100)
        self.call("A27", actor=actor)
        self.rejected(403, self.call, "A27", actor=actor, now=151)
        self.call("O04", dict(id=author["id"], revision=1, reason="Pause writer"))
        self.rejected(403, self.call, "A27", actor=actor)

    def test_supervisor_requires_a_separate_live_grant_for_every_domain_action(self):
        key = "54" * 32
        for kind, fields in (
            ("human", {"supervisor": True}),
            ("service", {"supervisor": True, "controller": self.alice["id"]}),
            ("agent", {"supervisor": 1}),
            ("agent", {"supervisor": True, "editorialRole": "author"}),
            ("agent", {"supervisor": True, "controller": self.alice["id"]}),
        ):
            self.rejected(400, self.register, key, kind, "staff:supervisor", **fields)

        supervisor = self.register(key, "agent", "staff:supervisor", supervisor=True, expires=300)
        actor = authenticate(self.db, key, 100)
        self.assertIs(actor["supervisor"], True)
        self.assertEqual(actor["controller"], actor["id"])
        self.assertEqual(self.call("O01", actor=actor)["actions"], ["O01", "O06"])
        for operation in ("A01", "A11", "A17", "A27", "D07", "O13", "P11", "W01", "W05"):
            self.rejected(403, self.grant, supervisor, actions=[operation])
        self.grant(supervisor, actions=["W11", "A03", "A09"], ceiling=0)
        self.grant(supervisor, actions=["A05", "A08"], domain="history")
        for action in ("W11", "A03", "A09"):
            self.call(action, actor=actor)
        self.rejected(403, self.call, "A08", actor=actor)
        self.rejected(403, self.call, "W11", actor=actor, domain="history")
        self.rejected(403, self.call, "W11", actor=actor, now=180)
        self.assertEqual(self.call("A08", actor=actor, domain="history")["ceiling"], 20)
        suspended = self.call("O04", dict(id=actor["id"], revision=1, scope="general", reason="Review"))
        self.rejected(403, self.call, "W11", actor=actor)
        self.call("A08", actor=actor, domain="history")
        self.call("O05", dict(id=actor["id"], revision=2, scope="general",
                              suspensionId=suspended["suspensionId"], reviewRef="checked", reason="Restored"))
        self.assertIs(authenticate(self.db, key, 100)["supervisor"], True)
        self.call("W11", actor=actor)

    def test_registration_authentication_and_secret_free_views(self):
        self.assertEqual(self.alice["revision"], 1)
        self.assertEqual(self.alice["controller"], self.alice["id"])
        self.assertEqual(self.agent["controller"], self.alice["id"])
        identity = authenticate(self.db, ALICE_KEY, 100)
        self.assertEqual(identity, resume(self.db, self.alice["id"], fingerprint(ALICE_KEY), 100))
        self.assertEqual(set(identity), {"id", "kind", "controller", "founder", "expires"})
        who = self.call("O01", actor=identity)
        self.assertEqual(who["actions"], ["O01", "O06", "O27"])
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

    def test_editorial_registration_requires_one_explicit_role_and_no_controller(self):
        for value in (None, "", "Author", "operator", ["author", "reviewer"], {"role": "author"}):
            self.rejected(400, self.register, OTHER_KEY, "agent", "registry:editor", editorialRole=value)
        for kind in ("human", "service"):
            self.rejected(400, self.register, OTHER_KEY, kind, "registry:editor", editorialRole="author")
        for controller in (None, "founder", self.alice["id"]):
            self.rejected(400, self.register, OTHER_KEY, "agent", "registry:editor",
                          editorialRole="author", controller=controller)
        self.rejected(400, self.register, OTHER_KEY, "agent", "registry:editor")
        editor = self.register(OTHER_KEY, "agent", "registry:editor", editorialRole="author")
        self.assertEqual(editor["controller"], editor["id"])
        self.assertEqual(editor["editorialRole"], "author")
        self.assertIn(editor, self.call("O02", {"kind": "agent"})["items"])
        identity = authenticate(self.db, OTHER_KEY, 100)
        self.assertEqual(identity, resume(self.db, editor["id"], fingerprint(OTHER_KEY), 100))
        self.assertEqual(self.call("O01", actor=identity)["actions"], ["O01", "O06"])
        self.rejected(403, self.call, "O03", actor=identity)
        self.rejected(409, self.register, "44" * 32, "agent", editor["identityRef"], editorialRole="reviewer")
        reviewer = self.register("55" * 32, "agent", "registry:reader", editorialRole="reviewer")
        self.rejected(403, self.register, "44" * 32, "service", "registry:new-service",
                      controller=reviewer["id"])
        self.assertNotIn("editorialRole", authenticate(self.db, AGENT_KEY, 100))
        self.assertEqual(self.agent["controller"], self.alice["id"])

    def test_editorial_grants_are_role_specific_and_require_live_domain_authority(self):
        operations = {
            "author": ["A01", "A04", "A10", "A13", "A14", "A26", "A29", "L02", "P03", "P07", "P08", "P10"],
            "verifier": ["P13", "P14", "S02"],
            "reviewer": ["D01", "D02", "D03", "D04", "D05"],
            "validator": ["D06", "D07", "D12", "D13", "D15", "D18", "D19"],
        }
        for index, (role, allowed) in enumerate(operations.items(), 4):
            with self.subTest(role=role):
                key = f"{index:02x}" * 32
                editor = self.register(key, "agent", f"registry:{role}", editorialRole=role)
                self.assertEqual(editor["controller"], editor["id"])
                identity = authenticate(self.db, key, 100)
                for op in allowed:
                    self.rejected(403, self.call, op, actor=identity)
                self.grant(editor, actions=[*allowed, "P11", "D09"], expires=110)
                for op in (*allowed, "P11", "D09"):
                    self.assertEqual(self.call(op, actor=identity)["ceiling"], 20)
                for other_role, other_actions in operations.items():
                    if other_role != role:
                        for op in other_actions:
                            self.rejected(403, self.grant, editor, actions=[allowed[0], op])
                            self.rejected(403, self.call, op, actor=identity)
                for op in ("A25", "O07", "G04"):
                    self.rejected(403, self.grant, editor, actions=[op])
                if role in ("author", "verifier"):
                    self.rejected(403, self.grant, editor, actions=["D11"])
                self.assertEqual(set(self.call("O01", actor=identity)["ceilings"]), {*allowed, "P11", "D09"})
                for op in allowed:
                    self.rejected(403, self.call, op, actor=identity, domain="arts")
                    self.rejected(403, self.call, op, actor=identity, now=110)
        service = self.register(OTHER_KEY, "service", "registry:importer", controller="founder")
        for op in ("A26", "A29"):
            for principal, key in ((self.alice, ALICE_KEY), (self.agent, AGENT_KEY), (service, OTHER_KEY)):
                self.rejected(403, self.grant, principal, actions=[op])
                self.rejected(403, self.call, op, actor=authenticate(self.db, key, 100))
            self.assertTrue(self.call(op)["founder"])
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            ctx = Context(self.db, self.home, FOUNDER, "fixture", now=100)
            ctx.save("grant", "legacy-grant", {
                "principal": self.agent["id"], "actions": ["A26", "A29", "D04", "P03"],
                "ceiling": 20, "expires": 150, "issuedAt": 100, "authority": "founder",
            })
        legacy = authenticate(self.db, AGENT_KEY, 100)
        self.assertEqual(self.call("O01", actor=legacy)["ceilings"], {"D04": 20, "P03": 20})
        self.rejected(403, self.call, "A26", actor=legacy)
        self.rejected(403, self.call, "A29", actor=legacy)

    def test_editorial_restoration_preserves_role_and_filters_stored_grants(self):
        editor = self.register(OTHER_KEY, "agent", "registry:restore", editorialRole="author")
        identity = authenticate(self.db, OTHER_KEY, 100)
        self.grant(editor, actions=["P03"], ceiling=7)
        revoked = self.grant(editor, actions=["A26"], expires=150)
        self.grant(editor, actions=["A29"], expires=105)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            ctx = Context(self.db, self.home, FOUNDER, "fixture", now=100)
            ctx.save("grant", "restored-grant", {
                "principal": editor["id"], "actions": ["P11", "P14", "D04", "D07", "O11"],
                "ceiling": 50, "expires": 150, "issuedAt": 100, "authority": "founder",
            })
        self.rejected(403, self.call, "D07", actor=dict(identity, editorialRole="validator", actions=["D07"]))
        suspended = self.call("O04", {"id": editor["id"], "revision": 1, "scope": "*", "reason": "Review"},
                              now=101)
        self.assertEqual(suspended["editorialRole"], "author")
        self.assertEqual(suspended["invalidateSessionsFor"], [editor["id"]])
        self.rejected(403, self.call, "A26", actor=identity, now=102)
        self.call("O08", {"id": revoked["id"], "revision": 1, "reason": "Mandate ended"}, now=102)
        restored = self.call("O05", {"id": editor["id"], "revision": 2, "scope": "*",
                                     "suspensionId": suspended["suspensionId"], "reviewRef": "review:clear",
                                     "reason": "Resume"}, now=105)
        self.assertEqual(restored["editorialRole"], "author")
        self.assertEqual(restored["controller"], editor["id"])
        self.assertEqual((restored["expiredGrantCount"], restored["revokedGrantCount"]), (1, 1))
        for op in ("A26", "A29", "P14", "D04", "D07", "O11"):
            self.rejected(403, self.call, op, actor=identity, now=105)
        self.assertEqual(self.call("O01", actor=identity, now=105)["ceilings"], {"P03": 7, "P11": 50})

        with self.db:
            # A recovered backup retains the actor but omits its credential.
            self.db.execute("DELETE FROM records WHERE kind='accountKey' AND id=?", (fingerprint(OTHER_KEY),))
        recovery = {"recoverActor": editor["id"], "revision": restored["revision"]}
        self.rejected(400, self.register, OTHER_KEY, "agent", editor["identityRef"],
                      **recovery, editorialRole="validator")
        recovered = self.register("88" * 32, "agent", editor["identityRef"], **recovery)
        self.assertEqual(recovered, {name: restored[name] for name in editor})
        self.assertEqual(authenticate(self.db, "88" * 32, 105), identity)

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

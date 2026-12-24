"""Verify inspection transport with disposable accounts and the live grant checks."""
from contextlib import closing
import json
from pathlib import Path
import secrets
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))

import v1_accounts as accounts
from v1_api import OPERATIONS, fingerprint, run
from v1_core import Context, Problem, connect


READS = {"O01", "O06", "A02", "A03", "A09", "A16", "W11"}
GRANTS = sorted((READS - {"O01", "O06"}) | {"A06", "A08"})


class Inspection(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        directory = self.home / "keys"
        directory.mkdir(mode=0o700)
        key_file = directory / "founder.key"
        key_file.touch(mode=0o600)
        self.founder = secrets.token_hex(32)
        key_file.write_text(self.founder, encoding="ascii")
        connect(self.home).close()
        self.now = int(time.time())
        self.enterContext(patch("v1_api.time.time", return_value=self.now))
        flags = self.flags = {}
        identity = accounts._identity

        def with_supervisor(row):
            profile = identity(row)
            if row["id"] in flags:
                profile["supervisor"] = flags[row["id"]]
            return profile

        self.enterContext(patch.object(accounts, "_identity", with_supervisor))
        self.supervisor, self.key = self.account("supervisor", "agent", grants=GRANTS, supervisor=True)

    def call(self, operation, *, key=None, cookie=None, path=None, **data):
        message = dict(home=str(self.home), public=True, key=key, session=cookie,
                       op=operation, body=json.dumps(data), token=secrets.token_hex(12))
        if path is not None:
            message["path"] = path
        return run(message)

    def account(self, name, kind, *, grants=(), **fields):
        key = secrets.token_hex(32)
        if kind != "human" and not fields.get("supervisor"):
            fields["controller"] = "founder"
        actor = self.call("O03", key=self.founder, identityRef=name, kind=kind,
                          fingerprint=fingerprint(key), **fields)
        if grants:
            self.call("O07", key=self.founder, principal=actor["id"], actions=grants,
                      ceiling=50, expires=self.now + 1800)
        return actor["id"], key

    def login(self):
        return self.call("inspection-login", key=self.key)["session"]

    def reject(self, code, op, **args):
        with self.assertRaises(Problem) as failure:
            self.call(op, **args)
        self.assertEqual(failure.exception.status, code, (op, str(failure.exception)))

    def save(self, kind, key, payload, *, owner=None, domain="general"):
        with closing(connect(self.home)) as db:
            db.execute("BEGIN")
            ctx = Context(db, self.home, {"id": owner or self.supervisor}, "fixture", domain, self.now)
            ctx.save(kind, key, payload)
            db.commit()

    def test_explicit_login_and_human_sessions(self):
        self.reject(401, "inspection-login")
        self.reject(403, "login", key=self.key)
        self.reject(403, "inspection-login", key=self.founder)
        for kind, flag in (("agent", None), ("agent", 1), ("service", True), ("human", True)):
            with self.subTest(kind=kind, flag=flag):
                principal, key = self.account(f"other-{kind}-{flag}", kind)
                if flag is not None:
                    self.flags[principal] = flag
                self.reject(403, "inspection-login", key=key)
                if kind == "human":
                    personal = self.call("login", key=key)["session"]
                    self.assertEqual(self.call("O01", cookie=personal)["id"], principal)
                    self.call("logout", cookie=personal)
        login = self.call("login", key=self.founder)
        cookie = login["session"]
        self.assertEqual(login["sessionExpires"], self.now + 3600)
        self.reject(403, "inspection-login", key=self.key, cookie=cookie)
        self.assertTrue(self.call("O01", cookie=cookie)["founder"])
        self.assertIn("id", self.call("P03", cookie=cookie, statement="A synthetic observation.", locale="en"))
        self.call("logout", cookie=cookie)
        self.reject(401, "O01", cookie=cookie)

    def test_allowlist_and_grants(self):
        cookie = self.login()
        profile = self.call("O01", cookie=cookie, path={})
        self.assertEqual(profile["id"], self.supervisor)
        self.assertEqual(profile["kind"], "agent")
        self.assertFalse(profile["founder"])
        self.assertEqual(profile["sessionMode"], "inspection")
        self.assertEqual(set(profile["actions"]), READS)
        self.assertEqual(set(profile["ceilings"]), READS - {"O01", "O06"})
        self.assertEqual(set(profile), {"id", "kind", "controller", "founder", "domain",
                                        "ceiling", "ceilings", "actions", "sessionMode", "supervisor"})
        self.assertEqual(set(self.call("O01", cookie=cookie, domain="other")["actions"]), {"O01", "O06"})
        for op, args in (
            ("A02", {}), ("A03", {"path": {"id": "plan"}}), ("A09", {}),
            ("A16", {"provider": "provider"}), ("W11", {"planIds": "plan"}),
        ):
            self.reject(403, op, cookie=cookie, domain="other", **args)

        plan = {"status": "approved", "programmeId": "programme", "authorController": "founder", "timeZone": "UTC",
                "limits": {"budget": 100}}
        self.save("plan", "plan", plan)
        self.save("plan", "another-plan", plan, owner="other-owner")
        self.save("plan", "other-domain-plan", plan, domain="other")
        self.save("job", "job", {"kind": "acquisition", "programmeId": "programme", "planId": "plan",
                                 "status": "completed", "attempts": [], "windowStart": self.now})
        self.save("job", "other-domain-job", {"kind": "import", "status": "completed"}, domain="other")
        self.save("capacity", "provider", {"unit": "tokens", "domains": ["general"],
                                          "required": [], "windows": []})
        for op, data in (
            ("O06", {}), ("A02", {}), ("A03", {"path": {"id": "plan"}}),
            ("A09", {}), ("A16", {"provider": "provider"}), ("W11", {"planIds": "plan"}),
        ):
            with self.subTest(op=op):
                self.assertEqual(self.call(op, cookie=cookie, **data), self.call(op, key=self.key, **data))
        self.reject(404, "A03", cookie=cookie, path={"id": "other-domain-plan"})
        self.reject(403, "O06", cookie=cookie, principal="other-owner")

    def test_disallowed_operations_and_mixed_credentials(self):
        cookie = self.login()
        self.assertIn("A06", self.call("O01", key=self.key)["actions"])
        self.reject(403, "O18", key=self.key)
        draft = {"statement": "A synthetic observation.", "locale": "en"}
        self.reject(403, "P03", key=self.key, **draft)
        with closing(connect(self.home)) as db:
            before = db.execute("SELECT COUNT(*) FROM records").fetchone()[0]
            for op in OPERATIONS.keys() - READS:
                with self.subTest(op=op):
                    self.reject(403, op, cookie=cookie)
            for op, fields in (("O18", {}), ("P03", draft), ("R02", {"path": {"id": "article"}})):
                self.reject(403, op, cookie=cookie, **fields)
                self.reject(403, op, cookie=cookie, key=self.founder, **fields)
            for op in ("O01", "logout", "login", "inspection-login"):
                self.reject(403, op, cookie=cookie, key=self.key)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM records").fetchone()[0], before)
        self.reject(401, "O01", cookie=cookie.split("-", 1)[1])
        self.assertEqual(self.call("O01", cookie=cookie)["id"], self.supervisor)

    def test_expiry_logout_and_live_supervisor_flag(self):
        login = self.call("inspection-login", key=self.key)
        cookie = login["session"]
        self.assertEqual(login["sessionExpires"], self.now + 900)
        self.flags[self.supervisor] = False
        self.reject(401, "O01", cookie=cookie)
        self.assertEqual(self.call("logout", cookie=cookie), {"id": self.supervisor})
        del self.flags[self.supervisor]
        self.reject(401, "O01", cookie=cookie)
        cookie = self.login()
        with patch("v1_api.time.time", return_value=self.now + 900):
            self.reject(401, "O01", cookie=cookie)
        _, key = self.account("short-lived", "agent", expires=self.now + 30, supervisor=True)
        self.assertEqual(self.call("inspection-login", key=key)["sessionExpires"], self.now + 30)

    def test_domain_and_global_suspension(self):
        cookie = self.login()
        self.call("O04", key=self.founder, id=self.supervisor, revision=1,
                  scope="other", domain="other", reason="Synthetic domain suspension.")
        self.reject(403, "O01", cookie=cookie, domain="other")
        self.reject(403, "inspection-login", key=self.key, domain="other")
        self.assertEqual(self.call("O01", cookie=cookie)["id"], self.supervisor)
        self.call("O04", key=self.founder, id=self.supervisor, revision=2,
                  scope="*", reason="Synthetic global suspension.")
        self.reject(401, "O01", cookie=cookie)
        self.reject(401, "inspection-login", key=self.key)


if __name__ == "__main__":
    unittest.main()

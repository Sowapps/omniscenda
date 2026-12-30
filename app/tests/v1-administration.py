"""Exercise the installed HTTP API through two isolated loopback origins."""
import hashlib
import json
from pathlib import Path
import runpy
import secrets
import subprocess
import sys
import time
import unittest

handoff = runpy.run_path(str(Path(__file__).with_name("v1-handoff.py")))
from admin import Client, Refusal
from v1_api import run
from v1_core import connect, Problem
from v1_supervision import READ_ACTIONS, CONTROL_ACTIONS


class Site(handoff["HandoffTest"]):
    def open(self, name):
        self.setUp()
        connect(self.home).close()
        self.founder = self.credential("founder")
        self.name = name
        self.observer, key = self.actor("observer", ["H01"], service=True)
        self.binding = dict(instance=name, domain="general", identityRef="astra", observer=self.observer)
        self.private("administration.json", self.binding)
        self.start_http()
        self.profile = dict(origin=self.origin, instance=name, domain="general",
                            identityRef="astra", lookupFile=str(key))

    def private(self, name, value):
        path = self.home / name
        path.write_text(json.dumps(value))
        path.chmod(0o600)
        return path

    def owner(self, op, **data):
        return run(dict(op=op, home=str(self.home), key=self.founder.read_text(),
                        token=secrets.token_hex(8), public=False, cli=True, body=json.dumps(data)))

    def actor(self, name, actions, service=False):
        file = self.credential(name)
        row = self.owner("O03", kind="service" if service else "agent",
                         identityRef=name, fingerprint=hashlib.sha256(file.read_bytes()).hexdigest(),
                         **({"controller": "founder"} if service else {"supervisor": True}))
        grant = self.owner("O07", principal=row["id"], actions=sorted(actions), ceiling=50,
                           expires=int(time.time()) + 600)
        if not service:
            self.grant = grant
        return row["id"], file

    def designate(self, actions=None):
        self.actor_id, key = self.actor("astra", actions or READ_ACTIONS | CONTROL_ACTIONS)
        self.profile["keyFile"] = str(key)
        return Client(self.profile)


class Administration(unittest.TestCase):
    def site(self, name="first"):
        site = Site()
        self.addCleanup(site.doCleanups)
        site.open(name)
        return site

    def test_isolated_instances_and_handover(self):
        site, other = self.site(), self.site("second")
        self.assertEqual(Client(other.profile).identity()["status"], "absent")
        client = site.designate()
        proof = client.identity()
        self.assertEqual(proof["actorId"], site.actor_id)
        self.assertEqual(proof["authentication"], "verified")
        self.assertIn("A06", proof["actions"])
        self.assertEqual(Client(dict(site.profile, instance="second")).identity()["status"], "unknown")
        lost = Client(dict(site.profile, keyFile=None)).identity()
        self.assertEqual((lost["status"], lost["authentication"]), ("active", "missing-key"))
        lost = Client(dict(site.profile, keyFile=other.profile["lookupFile"])).identity()
        self.assertEqual((lost["status"], lost["authentication"]), ("active", 401))
        self.assertEqual(Client(dict(site.profile, identityRef="other")).identity()["status"], "unknown")
        self.assertEqual(Client(dict(site.profile, domain="other")).identity()["status"], "unknown")
        profile = site.private("client.json", site.profile)
        cmd = [sys.executable, "-IB", str(handoff["APP"] / "bin/admin.py"), str(profile), "identity"]
        response = subprocess.run(cmd, capture_output=True, timeout=15)
        self.assertEqual(response.returncode, 0, response.stderr)
        self.assertEqual(json.loads(response.stdout)["actorId"], site.actor_id)
        profile.chmod(0o644)
        self.assertNotEqual(subprocess.run(cmd, capture_output=True, timeout=15).returncode, 0)

    def test_suspension_and_untrusted_lookup(self):
        site = self.site()
        client = site.designate()
        _, other = site.actor("outsider", ["H01"], service=True)
        self.assertEqual(Client(dict(site.profile, keyFile=None, lookupFile=str(other))).identity()["status"], "unknown")
        site.owner("O04", id=site.actor_id, revision=1, scope="general", reason="trial")
        self.assertEqual(client.identity()["status"], "suspended")
        with self.assertRaises(Refusal):
            client.perform("A02", {})

    def test_revocation(self):
        site = self.site()
        client = site.designate({"A02", "H01"})
        self.assertIn("A02", client.identity()["actions"])
        site.owner("O08", id=site.grant["id"], revision=1, reason="trial")
        self.assertNotEqual(client.identity()["authentication"], "verified")
        with self.assertRaises(Refusal):
            client.perform("A02", {})

    def test_expired_actor_and_lost_lookup(self):
        site = self.site()
        client = site.designate()
        from v1_core import Context
        from v1_accounts import account_status
        db = connect(site.home)
        self.addCleanup(db.close)
        ctx = Context(db, site.home, {}, "H01")
        expiring = self.site("expiring")
        expiring.owner("O03", kind="agent", identityRef="astra", supervisor=True,
                       fingerprint=secrets.token_hex(32), expires=int(time.time()) + 300)
        other = connect(expiring.home)
        self.addCleanup(other.close)
        future = Context(other, expiring.home, {}, "H01", now=ctx.now + 600)
        self.assertEqual(account_status(future, "astra")["status"], "expired")
        site.owner("O04", id=site.observer, revision=1, scope="general", reason="trial")
        self.assertEqual(Client(dict(site.profile, keyFile=None)).identity()["status"], "unknown")
        self.assertEqual(client.identity()["authentication"], "verified")


    def test_error_scope_and_missing_telemetry(self):
        site = self.site()
        client = site.designate()
        with self.assertRaises(Refusal):
            client.request("H01", {"identityRef": "secret-reference"})
        report = client.perform("H02", {"seconds": 300})
        self.assertIn(403, [r["status"] for r in report["errors"]])
        self.assertNotIn("secret-reference", json.dumps(report))
        self.assertNotIn(site.actor_id, json.dumps(report))
        self.assertEqual(report["components"]["decoder"]["state"], "unknown")
        self.assertIsNone(report["providerWindows"])
        with self.assertRaises(Refusal):
            client.request("H02", {"seconds": 86401})

    def test_observed_capacity_and_stale_worker(self):
        site = self.site()
        client = site.designate()
        now = int(time.time())
        site.private("knowledge-service.json", dict(seen=now, measured=now, model=True, writing=2,
                     windows={"10080": {"used": 33, "renews": now+7000}}))
        site.private("decoder-health.json", dict(seen=now, healthy=False))
        result = client.request("H02", {})
        self.assertEqual(result["components"]["writer"]["working"], 2)
        self.assertEqual(result["components"]["decoder"]["state"], "failed")
        self.assertEqual(result["providerWindows"][0]["usedPercent"], 33)
        site.private("knowledge-service.json", dict(seen=now-310))
        self.assertEqual(client.request("H02", {})["components"]["writer"]["state"], "unknown")

    def test_shared_schedule_and_protected_pause(self):
        from v1_core import Context
        site = self.site()
        client = site.designate()
        db = connect(site.home)
        self.addCleanup(db.close)
        ctx = Context(db, site.home, {"id": "person"}, "A01")
        ctx.save("plan", "sample", dict(status="approved", decisionId="reviewed",
                 programmeId="calendar", deadline=ctx.now+600, sources=[]))
        fields = dict(id="sample", revision=1, reason="maintenance")
        paused = client.perform("A06", fields, "pause-1")
        self.assertEqual(client.perform("A06", fields, "pause-1"), paused)
        result = client.perform("A07", dict(fields, pauseRevision=1), "resume-1")
        self.assertEqual(result["nextRunState"], "explicit-window-required")
        protected = site.owner("A06", **fields)
        with self.assertRaises(Refusal) as error:
            client.perform("A07", dict(fields, pauseRevision=protected["pause"]["revision"]), "resume-2")
        self.assertEqual(error.exception.status, 403)


if __name__ == "__main__":
    unittest.main(defaultTest="Administration")

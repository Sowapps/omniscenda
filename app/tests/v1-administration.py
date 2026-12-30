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
    def open(self, name, exchange=None):
        self.setUp()
        if exchange:
            self.env.update(OS_KNOWLEDGE_HOME=str(exchange.folder), OS_KNOWLEDGE_ORIGIN=exchange.origin)
        connect(self.home).close()
        self.founder = self.credential("founder")
        self.name = name
        self.observer, key = self.actor("observer", ["H01"], service=True)
        self.binding = dict(instance=name, domain="general", identityRef="astra", observer=self.observer)
        if exchange:
            self.binding["knowledgeHome"] = str(exchange.folder)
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
    def site(self, name="first", exchange=None):
        site = Site()
        self.addCleanup(site.doCleanups)
        site.open(name, exchange)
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
        result = client.identity()
        self.assertEqual(result["authentication"], "verified")
        self.assertFalse(result["bound"])
        self.assertNotIn("A02", result["actions"])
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
        self.assertEqual(report["components"]["scheduler"]["state"], "unknown")
        self.assertIsNone(report["providerWindows"])
        with self.assertRaises(Refusal):
            client.request("H02", {"seconds": 86401})

    def test_observed_capacity_and_stale_worker(self):
        site = self.site()
        client = site.designate()
        now = int(time.time())
        site.private("knowledge-service.json", dict(instance=site.name, seen=now, measured=now, model=True, writing=2,
                     windows={"10080": {"used": 33, "renews": now+7000}}))
        site.private("decoder-health.json", dict(instance=site.name, seen=now, healthy=False))
        site.private("scheduler-health.json", dict(instance=site.name, seen=now, stopped=True))
        result = client.request("H02", {})
        self.assertEqual(result["components"]["scheduler"]["state"], "stopped")
        self.assertEqual(result["components"]["writer"]["working"], 2)
        self.assertEqual(result["components"]["decoder"]["state"], "failed")
        self.assertEqual(result["providerWindows"][0]["usedPercent"], 33)
        site.private("administration.json", dict(site.binding, instance="copy"))
        copied = Client(dict(site.profile, instance="copy")).request("H02", {})
        self.assertIsNone(copied["providerWindows"])
        for component in ("writer", "decoder", "scheduler"):
            self.assertEqual(copied["components"][component]["state"], "unknown")
        site.private("administration.json", site.binding)
        site.private("knowledge-service.json", dict(instance=site.name, seen=now-310))
        self.assertEqual(client.request("H02", {})["components"]["writer"]["state"], "unknown")

    def test_quota_visible_at_ceiling(self):
        from unittest.mock import patch, MagicMock
        import model_adapter as model
        server = MagicMock()
        renewal = int(time.time()) + 3600
        server.request.return_value = {"rateLimits": {"primary": dict(windowDurationMins=300,
                                                                      usedPercent=100, resetsAt=renewal)}}
        with (patch.object(model, "_alternate", return_value=None), patch.object(model, "_launch") as launch,
              patch.object(model, "_initialize"), patch.object(model, "_start_thread"), patch.object(model, "_model"),
              patch.object(model, "_chatgpt_account", return_value=True)):
            launch.return_value.__enter__.return_value = server
            result = model.check()
        self.assertFalse(result["available"])
        self.assertEqual(result["blockers"], ["quota_exhausted"])
        self.assertEqual(result["windows"]["300"]["used"], 100)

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
        _, other = site.actor("other", ["A06"])
        other_client = Client(dict(site.profile, keyFile=str(other)))
        with self.assertRaises(Refusal) as denied:
            other_client.request("A06", fields, "pause-1")
        self.assertEqual(denied.exception.status, 403)
        paused = client.perform("A06", fields, "pause-1")
        site.private("administration.json", dict(site.binding, identityRef="other"))
        with self.assertRaises(Refusal) as denied:
            client.request("A06", fields, "pause-1")
        self.assertEqual(denied.exception.status, 403)
        site.private("administration.json", site.binding)
        self.assertEqual(client.perform("A06", fields, "pause-1"), paused)
        import http.client
        from unittest.mock import patch
        request = http.client.HTTPConnection.request
        def omit_header(conn, method, path, body, headers):
            headers.pop("X-OS-Instance")
            return request(conn, method, path, body, headers)
        with patch.object(http.client.HTTPConnection, "request", omit_header):
            with self.assertRaises(Refusal) as denied:
                client.request("A06", fields, "pause-1")
            self.assertEqual(denied.exception.status, 409)
            (site.home / "administration.json").unlink()
            for caller, token in ((client, "pause-1"), (other_client, "pause-2")):
                with self.assertRaises(Refusal) as denied:
                    caller.request("A06", fields, token)
                self.assertEqual(denied.exception.status, 503)
        site.private("administration.json", site.binding)
        result = client.perform("A07", dict(fields, pauseRevision=1), "resume-1")
        self.assertEqual(result["nextRunState"], "explicit-window-required")
        protected = site.owner("A06", **fields)
        with self.assertRaises(Refusal) as error:
            client.perform("A07", dict(fields, pauseRevision=protected["pause"]["revision"]), "resume-2")
        self.assertEqual(error.exception.status, 403)


    def exchanges(self):
        test = runpy.run_path(str(Path(__file__).with_name("v1-exchange.py")))
        fixture = test["ExchangeTests"]()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        fixture.connect()
        return fixture, test

    def test_lost_cli_push_reconciled_by_service(self):
        import os
        from unittest.mock import patch
        import knowledge_exchange as exchange
        from knowledge_service import Service
        fixture, test = self.exchanges()
        peer = fixture.production
        site = self.site(exchange=peer)
        client = site.designate()
        fixture.accept(peer, 4, test["entry"](4))
        env = dict(OS_KNOWLEDGE_HOME=str(peer.folder), OS_KNOWLEDGE_REMOTE=peer.remote,
                   OS_KNOWLEDGE_ORIGIN=peer.origin)
        with fixture.lost_push_reply() as pushes:
            with patch.dict(os.environ, env), patch.object(sys, "argv", [
                    "knowledge_exchange.py", "send", "--home", str(site.home)]):
                with self.assertRaisesRegex(SystemExit, "TimeoutExpired"):
                    exchange.main()
            self.assertEqual(peer.status()["sendingAtSource"], [site.name, peer.source()])
            worker = Service(site.home, exchange=peer)
            self.assertEqual(worker.finish_batch(), "remote up to date, no new push acknowledged")
            self.assertEqual(len(pushes), 1)
        health = client.perform("H03", {})["service"]
        self.assertEqual(health["observedCommit"], fixture.remote_tip())
        self.assertTrue(health["observed"])
        for key in ("sent", "sentCommit", "sending"):
            self.assertIsNone(health[key])
        self.assertEqual(worker.finish_batch(), "nothing to send")
        peer.remote += ".different"
        worker.exchange_signal()
        self.assertIsNone(client.perform("H03", {})["service"]["observedCommit"])

    def test_scheduled_manual_and_restart(self):
        from knowledge_service import Service
        fixture, test = self.exchanges()
        instance = fixture.production
        site = self.site(exchange=instance)
        client = site.designate()
        service = Service(site.home, exchange=instance)
        initial = client.perform("H03", {})
        self.assertTrue(initial["automatic"])
        change = dict(automatic=False, revision=0)
        self.assertEqual(client.perform("H04", change, "pause"), client.perform("H04", change, "pause"))
        with self.assertRaises(Refusal):
            client.request("H04", change, "stale")
        before = client.inventory()
        other = self.site("second", fixture.forge).designate()
        new = test["entry"](4)
        fixture.accept(fixture.forge, 4, new)
        fixture.forge.send()
        self.assertNotEqual(before, other.inventory())
        instance.status(tried=0)
        service.step_exchange()
        self.assertEqual(before, client.inventory())
        self.assertEqual(service.finish_batch(), "exchange paused")
        ticket = client.perform("H05", {"revision": 1}, "one-shot")
        with self.assertRaises(Refusal):
            client.request("H05", {"revision": 1}, "overlapping")
        restarted = Service(site.home, exchange=instance)
        restarted.step_exchange()
        self.assertEqual(client.perform("H05", {"revision": 1}, "one-shot"), ticket)
        report = client.perform("H03", {"transfer": ticket["transfer"]})
        self.assertFalse(report["automatic"])
        self.assertEqual(report["receipt"]["status"], "completed")
        # A restore carries the durable records but discards transport receipts.
        with connect(site.home) as db:
            db.execute("DELETE FROM receipts")
        db.close()
        self.assertEqual(client.request("H05", {"revision": 1}, "one-shot"), ticket)
        self.assertIsNone(client.request("H03", {})["active"])
        with self.assertRaises(Refusal):
            client.request("H05", {"revision": 2}, "one-shot")
        self.assertEqual(client.inventory(), other.inventory())
        self.assertEqual(client.request("H04", dict(automatic=True, revision=1), "resume")["revision"], 2)

    def test_interruption_and_stale_grant(self):
        from knowledge_service import Service
        import exchange_control
        fixture, _ = self.exchanges()
        site = self.site(exchange=fixture.production)
        client = site.designate()
        service = Service(site.home, exchange=fixture.production)
        client.perform("H04", dict(automatic=False, revision=0), "pause")
        ticket = client.request("H05", {"revision": 1}, "once")
        exchange_control.store(service, exchange_control.claim)
        self.assertEqual(client.request("H03", {})["active"]["status"], "running")
        service.step_exchange()
        result = client.request("H03", {"transfer": ticket["transfer"]})
        self.assertEqual(result["receipt"]["status"], "interrupted")
        ticket = client.request("H05", {"revision": 1}, "later")
        site.owner("O08", id=site.grant["id"], revision=1, reason="retire")
        service.step_exchange()
        row = service.store(lambda ctx: ctx.get("transfer", ticket["transfer"]), readonly=True)
        self.assertEqual(row["status"], "refused")

    def test_copied_transfer_and_backup(self):
        import exchange_control
        from knowledge_service import Service
        fixture, _ = self.exchanges()
        site = self.site(exchange=fixture.production)
        site.owner("O23", action="install")
        client = site.designate()
        service = Service(site.home, exchange=fixture.production)
        self.assertIsNotNone(service.trade("receive"))
        service.exchange_problem("receive", "trial failure")
        service.exchange_signal()
        observed = client.request("H03", {})["service"]
        self.assertTrue(observed["received"] and observed["failed"] and observed["problem"])
        source = observed["source"]
        self.assertNotIn(str(fixture.root), source)
        site.private("administration.json", dict(site.binding, instance="copy"))
        service.exchange_signal()
        copied = Client(dict(site.profile, instance="copy")).request("H03", {})["service"]
        self.assertIsNone(copied["received"])
        self.assertIsNone(copied["failed"])
        self.assertFalse(copied["problem"])
        site.private("administration.json", site.binding)
        service.exchange.remote = str(fixture.root / "different.git")
        service.exchange_signal()
        changed = client.request("H03", {})["service"]
        self.assertNotEqual(source, changed["source"])
        self.assertFalse(changed["problem"])
        for field in ("received", "sent", "remote", "failed", "receivedFrom"):
            self.assertIsNone(changed[field])
        ticket = client.request("H05", {"revision": 0}, "once")["transfer"]
        exchange_control.store(service, exchange_control.claim)
        site.private("administration.json", dict(site.binding, instance="copy"))
        with self.assertRaises(Refusal):
            Client(dict(site.profile, instance="copy")).request("H03", {"transfer": ticket})
        with self.assertRaises(Problem):
            exchange_control.store(service, exchange_control.claim)
        site.private("administration.json", site.binding)
        self.assertEqual(client.request("H03", {"transfer": ticket})["receipt"]["status"], "running")
        exchange_control.store(service, exchange_control.claim)
        client.request("H04", dict(automatic=False, revision=0), "pause")
        client.request("H07", dict(component="code", kind="tag", reference="v2"), "select")
        archive = fixture.root / "backup.zip"
        receipt = site.owner("O24", scope="instance", destination=str(archive))
        site.owner("O25", backup=str(archive), sha256=receipt["sha256"])

    def test_inventory_and_conflict(self):
        from knowledge_service import Service
        fixture, _ = self.exchanges()
        site = self.site(exchange=fixture.production)
        client = site.designate()
        page = client.perform("H06", dict(limit=1))
        with self.assertRaises(Refusal):
            client.request("H06", dict(cursor=page["next"], edition="stale"))
        instance = fixture.production
        service = Service(site.home, exchange=instance)
        instance.status(conflicts=[{"title":"private"}])
        client.request("H04", dict(automatic=False, revision=0), "pause")
        ticket = client.request("H05", {"revision": 1}, "once")
        service.step_exchange()
        result = client.request("H03", {"transfer": ticket["transfer"]})
        self.assertNotIn("private", json.dumps(result))
        self.assertEqual(result["receipt"]["status"], "conflict")


    def hosting(self, name="first"):
        from release_host import Host, seal, replace_link
        fixture, test = self.exchanges()
        site = self.site(name, exchange=fixture.production)
        self.client = site.designate()
        import tempfile
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name) / "host"
        root.mkdir(mode=0o700)
        self.host = Host(site.home, root, fixture.production)
        self.source = root / "source.git"
        self.source.mkdir()
        self.git("init", "--quiet", "-b", "stable")
        self.policy = dict(instance=site.name, tagOnly=False, releases={}, knowledgeHome=str(fixture.production.folder))
        codes = []
        for number in ("1", "2"):
            page = self.source / "version.txt"
            page.write_text(number)
            self.git("add", "version.txt")
            self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                     "commit", "-qm", number)
            self.git("tag", "v" + number)
            code = self.git("rev-parse", "HEAD")
            slot = root / "releases" / code
            slot.mkdir(parents=True)
            (slot / page.name).write_bytes(page.read_bytes())
            (slot / "revision.txt").write_text(code)
            import shutil
            for part in ("src", "bin", "config"):
                shutil.copytree(handoff["APP"] / part, slot / part, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            handler = slot / "src/PrivateV1/Application.php"
            handler.write_text(handler.read_text().replace("BUILD_REVISION = null", f"BUILD_REVISION = '{code}'"))
            self.policy["releases"][code] = dict(format=1, digest=seal(slot))
            codes.append(code)
        self.old, self.new = codes
        replace_link(root / "current", self.old)
        # A separate worker pointer lets the test leave a real OS process on the old slot.
        self.worker = root / "worker"
        self.worker.symlink_to(self.host.link)
        router = root / "listener.php"
        router.write_text(r"""<?php
use App\PrivateV1\Application;
use Symfony\Component\HttpFoundation\Request;
$loader = require getenv('DEPS');
clearstatcache(true);
$source = realpath(__DIR__ . '/worker') . '/src';
$loader->addPsr4('App\\', $source, true);
require $source . '/PrivateV1/Application.php';
require $source . '/PrivateV1/InstalledCatalogue.php';
$request = Request::createFromGlobals();
$probe = $request->getPathInfo() === '/runtime';
if ($probe) {
    $name = getenv('SITE');
    $request = Request::create('/v1/administration/releases', 'GET', ['instance'=>$name, 'domain'=>'general']);
    $request->headers->set('Authorization', 'Bearer ' . trim(file_get_contents(getenv('TRIAL_KEY'))));
    $request->headers->set('X-OS-Instance', $name);
    $request->headers->set('X-OS-Probe', $_SERVER['HTTP_X_OS_PROBE'] ?? '');
}
$response = Application::route($request, $request->getPathInfo(), getenv('OS_PRIVATE_HOME'));
if (!$probe) {
    $response->send();
    return;
}
$proof = json_decode($response->getContent(), true)['runtime'] ?? null;
http_response_code($proof ? 200 : 503);
echo json_encode($proof);
""")
        import socket
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        self.policy["probePort"] = port
        origin = f"127.0.0.1:{port}"
        server = subprocess.Popen(["php", "-S", origin, str(router)],
                                  cwd=root, env=dict(site.env, SITE=name, TRIAL_KEY=site.profile["keyFile"],
                                  DEPS=str(handoff["APP"] / "vendor/autoload.php")),
                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(site.stop_http, server)
        for _ in range(100):
            with socket.socket() as sock:
                if not sock.connect_ex(("127.0.0.1", port)):
                    break
            time.sleep(.02)
        self.assertIsNone(server.poll())
        self.client = Client(dict(site.profile, origin="http://" + origin))
        self.policy_path = root / "policy.json"
        self.policy_path.write_text(json.dumps(self.policy))
        self.policy_path.chmod(0o600)
        return fixture, test

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.source), *args], text=True).strip()

    def select(self, kind, reference, component="code"):
        fields = dict(kind=kind, reference=reference, component=component)
        token = secrets.token_hex(8)
        row = self.client.perform("H07", fields, token)
        self.assertEqual(self.client.request("H07", fields, token), row)
        return row["id"]

    def test_code_slots(self):
        self.hosting()
        before = self.host.operate()
        ticket = self.select("tag", "v2")
        preview = self.host.operate(ticket)
        self.assertEqual(preview["commit"], self.new, preview)
        with self.assertRaises(Problem):
            self.host.operate(ticket, self.old)
        done = self.host.operate(ticket, self.new)
        self.assertEqual(done["after"], dict(before, code=self.new))
        self.assertEqual((self.host.link / "version.txt").read_text(), "2")
        self.assertEqual(self.host.operate(ticket, self.new), done)
        report = self.client.perform("H08", dict(request=ticket))
        self.assertTrue(report["fresh"])
        self.assertEqual(report["request"], done)
        self.assertEqual(report["versions"]["code"], self.new)
        back = self.select("commit", self.old)
        self.host.operate(back)
        self.assertEqual(self.host.operate(back, self.old)["after"], before)

    def test_moving_reference(self):
        self.hosting()
        ticket = self.select("branch", "stable")
        self.assertEqual(self.host.operate(ticket)["commit"], self.new)
        self.git("update-ref", "refs/heads/stable", self.old)
        self.assertEqual(self.host.operate(ticket, self.new)["reason"], "selection-changed")
        self.policy["tagOnly"] = True
        self.policy["releases"][self.new]["format"] = 2
        self.policy_path.write_text(json.dumps(self.policy))
        self.assertEqual(self.host.operate(self.select("commit", self.new))["reason"], "tags-only")
        self.assertEqual(self.host.operate(self.select("tag", "v2"))["status"], "refused")
        self.assertEqual(self.host.observe()["code"], self.old)
        with self.assertRaises(Refusal):
            self.select("tag", "../v2")

    def test_recover_code(self):
        from unittest.mock import patch
        from release_host import replace_link
        self.hosting()
        ticket = self.select("tag", "v2")
        self.host.operate(ticket)
        def cut(path, commit):
            replace_link(path, commit)
            raise SystemExit
        with patch("release_host.replace_link", cut), self.assertRaises(SystemExit):
            self.host.operate(ticket, self.new)
        with self.assertRaises(Problem):
            self.host.operate(ticket, self.new)
        restored = self.host.operate(ticket, recover=True)
        self.assertEqual(restored["status"], "restored")
        self.assertEqual(restored["after"], restored["before"])
        self.assertTrue(self.client.request("H03", {})["automatic"])

    def test_interrupted_knowledge(self):
        from unittest.mock import patch
        import knowledge_exchange as exchange
        fixture, test = self.hosting()
        ex = fixture.production
        first = self.host.operate()
        dossier = fixture.accept(fixture.forge, 4, test["entry"](4))
        fixture.forge.send()
        ex.receive()
        latest = self.host.operate()
        ticket = self.select("commit", first["knowledge"], "knowledge")
        self.host.operate(ticket)
        write = exchange.write
        def cut(path, data):
            write(path, data)
            if path == ex.folder / "current":
                raise SystemExit
        with patch.object(exchange, "write", cut), self.assertRaises(SystemExit):
            self.host.operate(ticket, first["knowledge"])
        self.assertFalse(self.host.service.take())
        self.assertEqual(ex.current().name, first["edition"])
        for action in (ex.receive, ex.send, ex.build, lambda: ex.accept(dossier)):
            with self.assertRaisesRegex(exchange.Refused, "host recovery required"):
                action()
        self.assertEqual(ex.current().name, first["edition"])
        self.assertEqual(self.host.operate(ticket, recover=True)["after"], latest)
        self.assertFalse(ex.status()["switching"])
        # A cut after the final transaction but before clearing the fence is idempotent.
        ex.status(switching=ticket)
        self.assertEqual(self.host.operate(ticket, recover=True)["after"], latest)
        self.assertFalse(ex.status()["switching"])

    def test_pinned_knowledge(self):
        fixture, test = self.hosting("second")
        ex = fixture.production
        initial = self.host.operate()
        before = self.client.inventory()
        dossier = fixture.accept(fixture.forge, 4, test["entry"](4))
        fixture.forge.send()
        ex.receive()
        after = self.client.inventory()
        self.assertNotEqual(before, after)
        ticket = self.select("commit", initial["knowledge"], "knowledge")
        self.assertEqual(self.host.operate(ticket)["status"], "prepared")
        done = self.host.operate(ticket, initial["knowledge"])
        self.assertEqual(done["after"], initial)
        self.assertEqual(before, self.client.inventory())
        ex.build()
        self.assertEqual(before, self.client.inventory())
        newer = fixture.instance("other-build", fixture.base | {5: test["entry"](5)},
                                 folder=ex.folder, origin="production")
        self.assertFalse(newer.build())
        self.assertEqual(self.host.operate(), initial)
        self.assertEqual(before, self.client.inventory())
        from knowledge_exchange import Refused
        for action in (ex.receive, ex.send, lambda: ex.accept(dossier)):
            with self.assertRaisesRegex(Refused, "explicit resumption"):
                action()
            self.assertEqual(before, self.client.inventory())
        self.assertFalse(self.host.service.take())
        ex.status(tried=0)
        self.host.service.step_exchange()
        self.assertEqual(before, self.client.inventory())
        pause = self.client.request("H03", {})
        self.assertEqual(pause["pinned"], initial["knowledge"])
        with self.assertRaises(Refusal):
            self.client.request("H05", dict(revision=pause["revision"]), "pinned")
        self.client.request("H04", dict(automatic=True, revision=pause["revision"]), "resume")
        self.host.service.step_exchange()
        self.assertEqual(after, self.client.inventory())
        self.assertFalse(ex.status()["historical"])

    def test_withdrawal_survives_rollback(self):
        fixture, test = self.hosting()
        initial = self.host.operate()
        removed = test["exchange"].withdraw(test["packed"](1, fixture.base[1]))
        fixture.remote_commit({test["address"](1): None} | test["wire"](1, removed))
        fixture.production.receive()
        ex = fixture.production
        ordinary = ex.current()
        missing = ordinary.with_name("lost")
        ordinary.rename(missing)
        try:
            with self.assertRaises(Refusal) as error:
                self.client.inventory()
            self.assertEqual(error.exception.status, 503)
        finally:
            missing.rename(ordinary)
        catalogue = test["exchange"].Catalogue(ordinary)
        manifest = ordinary / "knowledges.sha256"
        original = manifest.read_bytes()
        manifest.write_bytes(original.partition(b"\n")[2])
        try:
            with self.assertRaises(Refusal) as error:
                self.client.inventory()
            self.assertEqual(error.exception.status, 503)
        finally:
            manifest.write_bytes(original)
        record = ordinary / "knowledges" / next(iter(catalogue.listed))
        record.rename(missing)
        try:
            with self.assertRaises(Refusal) as error:
                self.client.inventory()
            self.assertEqual(error.exception.status, 503)
        finally:
            missing.rename(record)
        ticket = self.select("commit", initial["knowledge"], "knowledge")
        self.host.operate(ticket)
        done = self.host.operate(ticket, initial["knowledge"])
        self.assertEqual(done["status"], "completed")
        self.assertNotIn(test["identity"](1), self.client.inventory())
        # A missing edition must never bring back the withdrawn bundled copy.
        ex = fixture.production
        pinned = ex.current()
        missing = pinned.with_name("unavailable")
        loader = str(handoff["APP"] / "vendor/autoload.php")
        reader = r"""require $argv[1];
            try {echo App\PrivateV1\InstalledCatalogue::resolve($argv[2]);}
            catch (RuntimeException $error) {echo 'unavailable';}"""
        def read():
            return subprocess.check_output(["php", "-r", reader, loader, str(ex.folder)], text=True, timeout=5)
        self.assertEqual(read(), str(pinned))
        pinned.rename(missing)
        try:
            self.assertEqual(read(), "unavailable")
            with self.assertRaises(Refusal) as failure:
                self.client.inventory()
            self.assertEqual(failure.exception.status, 503)
        finally:
            missing.rename(pinned)
        status = ex.folder / "status.json"
        saved = status.read_bytes()
        status.unlink()
        try:
            with self.assertRaisesRegex(test["exchange"].Refused, "missing exchange status"):
                ex.build()
            pinned.rename(missing)
            self.assertEqual(read(), "unavailable")
            with self.assertRaises(Refusal) as failure:
                self.client.inventory()
            self.assertEqual(failure.exception.status, 503)
        finally:
            if missing.exists():
                missing.rename(pinned)
            status.write_bytes(saved)
        self.assertNotIn(test["identity"](1), self.client.inventory())


    def test_knowledge_refs_and_expiry(self):
        fixture, _ = self.hosting()
        commit = self.host.operate()["knowledge"]
        subprocess.run(["git", "-C", str(fixture.remote), "-c", "user.name=Test",
                        "-c", "user.email=test@example.invalid", "tag", "-a", "sample",
                        "-m", "Sample", commit], check=True)
        for kind, ref in (("tag", "sample"), ("branch", "knowledges")):
            ticket = self.select(kind, ref, "knowledge")
            self.assertEqual(self.host.operate(ticket)["commit"], commit)
        self.assertIn(ticket, [item["id"] for item in self.client.request("H08", {})["requests"]])
        self.host.service.clock = lambda: time.time() + 3700
        with self.assertRaises(Problem):  # The shorter-lived grant expired before application.
            self.host.operate(ticket, commit)
        self.assertTrue(self.client.request("H03", {})["automatic"])


    def test_misdirected_write_and_missing_binding(self):
        site = self.site()
        client = site.designate()
        self.assertTrue(client.identity()["bound"])
        site.private("administration.json", dict(site.binding, instance="different"))
        with self.assertRaises(Refusal) as failure:
            client.request("A06", dict(id="sample", revision=1, reason="maintenance"), "wrong-site")
        self.assertEqual(failure.exception.status, 409)
        other = self.site("second")
        limited = other.designate({"A02"})
        status = limited.identity()
        self.assertEqual((status["authentication"], status["status"], status["bound"]),
                         ("verified", "active", False))
        self.assertIn("A02", status["actions"])
        Path(other.profile["keyFile"]).chmod(0o644)
        lost = limited.identity()
        self.assertEqual((lost["authentication"], lost["status"]), ("unreadable-key", "active"))

    def test_wrong_knowledge_and_stale_runtime(self):
        fixture, _ = self.hosting()
        from release_host import Host
        wrong = Host(self.host.home, self.host.root, fixture.forge)
        with self.assertRaises(Problem):
            wrong.operate()
        from knowledge_exchange import Exchange
        missing = fixture.root / "wrong-root"
        with self.assertRaises(Problem):
            Host(self.host.home, self.host.root, Exchange(folder=missing)).operate()
        self.assertFalse(missing.exists())
        stale = self.host.link.resolve()
        self.worker.unlink()
        self.worker.symlink_to(stale)
        ticket = self.select("tag", "v2")
        self.host.operate(ticket)
        result = self.host.operate(ticket, self.new)
        self.assertEqual(result["status"], "restored")
        self.assertEqual(result["after"]["code"], self.old)
        self.assertEqual(self.host.link.resolve(), stale)

    def test_scheduler_poll_failure(self):
        from knowledge_service import Service
        from unittest.mock import patch
        site = self.site()
        client = site.designate()
        service = Service(site.home, probe=lambda: dict(available=False))
        def state():
            return client.request("H02", {})["components"]["scheduler"]["state"]
        service.take()
        self.assertEqual(state(), "running")
        with patch.object(service, "next", side_effect=OSError), self.assertRaises(OSError):
            service.take()
        self.assertEqual(state(), "failed")


if __name__ == "__main__":
    unittest.main(defaultTest="Administration")

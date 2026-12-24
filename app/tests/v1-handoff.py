"""Exercise the local HTTP-to-console request handoff with synthetic actors."""

from contextlib import closing
import hashlib
from http.client import HTTPConnection
from http.cookies import SimpleCookie
import json
import os
import sys
from pathlib import Path
import secrets
from selectors import DefaultSelector, EVENT_READ
import socket
import subprocess
import tempfile
import time
import unittest


APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "bin"))
from v1_core import connect

HOST = "127.0.0.1"
REQUESTS = "/v1/knowledge-requests"


@unittest.skipUnless((APP / "vendor/autoload.php").is_file(), "app/vendor/autoload.php is required")
class HandoffTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="v1-handoff-")
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name).resolve()
        (self.home / "keys").mkdir(mode=0o700)
        (self.home / "data").mkdir(mode=0o700)
        self.env = {
            "PATH": os.environ["PATH"],
            "HOME": str(self.home),
            "TMPDIR": str(self.home),
            "OS_PRIVATE_HOME": str(self.home),
            "OS_READER_MODE": "restricted",
        }

    def credential(self, name):
        path = self.home / "keys" / f"{name}.key"
        with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as stream:
            stream.write(secrets.token_hex(32))
        return path

    def console(self, command, credential, data, *, token=None, refusal=None):
        args = ["php", str(APP / "bin/console"), command, "--key-file", str(credential)]
        if token is not None:
            args.extend(["--request-id", token])
        result = subprocess.run(args, input=json.dumps(data), text=True, capture_output=True,
                                cwd=self.home, env=self.env, timeout=15)
        if refusal is not None:
            self.assertEqual(result.returncode, 1, (command, result.stderr))
            self.assertEqual(result.stdout, "")
            self.assertEqual(json.loads(result.stderr), {"error": refusal})
            return
        self.assertEqual(result.returncode, 0, (command, result.stderr))
        return json.loads(result.stdout)

    def register(self, founder, name, actions):
        credential = self.credential(name)
        actor = self.console("actor:register", founder, {
            "kind": "human", "identityRef": f"fixture:{name}",
            "fingerprint": hashlib.sha256(credential.read_bytes()).hexdigest(),
        }, token=f"register-{name}")
        self.console("grant:issue", founder, {
            "principal": actor["id"], "actions": actions, "ceiling": 0,
            "expires": int(time.time()) + 600,
        }, token=f"grant-{name}")
        return actor["id"], credential

    def start_http(self):
        with closing(socket.socket()) as listener:
            listener.bind((HOST, 0))
            self.port = listener.getsockname()[1]
        self.origin = f"http://{HOST}:{self.port}"
        env = dict(self.env, OS_PRIVATE_PORT=str(self.port), OS_PRIVATE_LOOPBACK=HOST)
        server = subprocess.Popen([
            "php", "-S", f"{HOST}:{self.port}", "-t", str(APP / "public/workspace"),
            str(APP / "bin/private.php"),
        ], cwd=self.home, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE, text=True)
        self.addCleanup(server.stderr.close)
        self.addCleanup(self.stop_http, server)
        with DefaultSelector() as selector:
            selector.register(server.stderr, EVENT_READ)
            self.assertTrue(selector.select(timeout=5), "PHP server startup timed out")
            startup = server.stderr.readline()
        self.assertIn(f"Development Server ({self.origin}) started", startup)

    @staticmethod
    def stop_http(server):
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait(timeout=5)

    def http(self, method, path, *, data=None, headers=None):
        request_headers = {"Origin": self.origin, **(headers or {})}
        if data is not None:
            request_headers["Content-Type"] = "application/json"
        with closing(HTTPConnection(HOST, self.port, timeout=10)) as connection:
            connection.request(method, path, None if data is None else json.dumps(data), request_headers)
            with connection.getresponse() as response:
                body = response.read()
                self.assertEqual(response.status, 200, (method, path, body))
                return json.loads(body), response.headers

    def test_browser_request_continues_in_console(self):
        connect(self.home, initialize=True).close()
        founder = self.credential("founder")
        owner_id, owner = self.register(founder, "requester", ["A19", "A20", "A21", "A22"])
        other_id, other = self.register(founder, "other", ["A21", "A22"])
        self.assertNotEqual(owner_id, other_id)
        self.start_http()
        session, headers = self.http("POST", "/v1/session", data={}, headers={
            "Authorization": "Bearer " + owner.read_text(encoding="ascii"),
        })
        self.assertEqual(session, {"id": owner_id})
        cookie = SimpleCookie(headers["Set-Cookie"])["os_session"]
        self.assertTrue(cookie["httponly"])
        browser = {"Cookie": f"os_session={cookie.value}"}

        original = {"text": "Nacrevale: birth date", "locale": "en"}
        created, _ = self.http("POST", REQUESTS, data=original, headers={
            **browser, "Idempotency-Key": "browser-create",
        })
        request_id = created["id"]
        lookup = {"id": request_id}
        self.assertEqual(created["revision"], 1)
        self.assertEqual(created["payload"], original)
        self.assertEqual(created["history"][0]["event"], "created")
        self.assertEqual(self.console("request:show", owner, lookup), created)

        updated_payload = dict(original, text="Nacrevale: birth date and birthplace")
        edit = dict(lookup, revision=created["revision"], action="revise",
                    reason="Clarified the synthetic question in the console", payload=updated_payload)
        revised = self.console("request:revise", owner, edit, token="console-revise")
        self.assertEqual(revised["id"], request_id)
        self.assertEqual(revised["createdAt"], created["createdAt"])
        self.assertEqual(revised["revision"], 2)
        self.assertEqual(revised["payload"], updated_payload)
        self.assertEqual(revised["revisions"], created["revisions"] + [{"revision": 2, "payload": updated_payload}])
        history_before = created["history"]
        self.assertEqual(revised["history"][:len(history_before)], history_before)
        changes = revised["history"][len(history_before):]
        self.assertEqual([(event["event"], event["revision"]) for event in changes],
                         [("revise", 2), ("qualified", 2)])
        self.assertEqual(changes[0]["reason"], edit["reason"])

        # A new console process retries the original action after the first commit.
        self.assertEqual(self.console("request:revise", owner, edit, token="console-revise"), revised)
        self.console("request:revise", owner, edit, token="stale-revise", refusal="request revision has changed")
        self.console("request:revise", other, dict(edit, revision=2), token="other-revise",
                     refusal="Request unavailable.")
        self.console("request:show", other, lookup, refusal="Request unavailable.")

        final, _ = self.http("GET", f"{REQUESTS}/{request_id}", headers=browser)
        self.assertEqual(final, revised)
        listing = self.console("request:list", owner, {})
        self.assertEqual([(row["id"], row["revision"]) for row in listing["requests"]], [(request_id, 2)])
        self.assertIsNone(listing["nextCursor"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

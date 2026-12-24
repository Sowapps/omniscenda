"""Verify submission policy, existing grants and the PHP process boundary."""
from contextlib import closing
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "bin"))
from requests_store import RequestStore
from v1_api import fingerprint, run
from v1_core import Problem, connect


HUMAN = "11" * 32
AUTHOR = "22" * 32
FOUNDER = "33" * 32
OPERATOR = "44" * 32
UNGRANTED = "55" * 32

REQUEST = {"text": "Which instruments were in the fictional observatory?", "locale": "en"}
DRAFT = {"statement": "A fictional telescope was used at the observatory.", "locale": "en"}
EVIDENCE = {"source": "Fictional logbook", "edition": "1", "locator": "p. 5", "origin": "fixture",
            "digest": "9" * 64, "custody": "retained", "upstream": [],
            "rights": dict.fromkeys(("cite", "retain", "display", "translate", "redistribute"), True)}

PHP = r"""
namespace Symfony\Component\HttpFoundation {
    class Response {
        public function __construct(public array $data = [], public int $status = 200) {}
        public function prepare(Request $unused): self { return $this; }
    }
    class JsonResponse extends Response {
        public static function fromJsonString(string $json, int $status): self {
            return new self(json_decode($json, true, 16, JSON_THROW_ON_ERROR), $status);
        }
    }
    class Request {
        public object $headers;
        public object $query;
        public object $cookies;
        public function __construct(private array $input) {
            $this->headers = new class ($input['key']) {
                public function __construct(private ?string $key) {}
                public function has(string $name): bool { return $this->get($name) !== null; }
                public function get(string $name, ?string $fallback = null): ?string {
                    return match ($name) {
                        'authorization' => $this->key === null ? null : 'Bearer ' . $this->key,
                        'host' => 'wiki.example.invalid',
                        'idempotency-key' => 'fixture-http',
                        default => $fallback,
                    };
                }
            };
            $this->query = new class { public function count(): int { return 0; } };
            $this->cookies = new class { public function get(string $name): ?string { return null; } };
        }
        public function getRealMethod(): string { return 'POST'; }
        public function getRequestUri(): string { return $this->input['path']; }
        public function getContentTypeFormat(): string { return 'json'; }
        public function getContent(): string { return json_encode($this->input['body'], JSON_THROW_ON_ERROR); }
        public function isSecure(): bool { return true; }
    }
}
namespace {
    use App\PrivateV1\{Application, Hosted, WikiHtml};
    use Symfony\Component\HttpFoundation\Request;

    spl_autoload_register(static function (string $class) use ($argv): void {
        $prefix = 'App\\PrivateV1\\';
        if (str_starts_with($class, $prefix)) {
            require $argv[1] . '/src/PrivateV1/' . substr($class, strlen($prefix)) . '.php';
        }
    });
    $input = json_decode(stream_get_contents(STDIN), true, 16, JSON_THROW_ON_ERROR);
    if (isset($input['lang'])) {
        echo WikiHtml::render(null, [], $input['lang'], '', []);
        return;
    }
    if (isset($input['legacyGrant'])) {
        $keys = $input['home'] . '/keys';
        $access = new App\PrivateV1\Access($keys);
        $access->issueDelegation($input['key'], 'fixture-author', 'author', 'fixture-controller', 'M1',
            $input['legacyGrant'], time() + 600);
        $input['key'] = file_get_contents($keys . '/delegate.fixture-author/key');
    }
    $request = new Request($input);
    $response = Hosted::check($request, $input['home']);
    if ($response === null && str_starts_with($input['path'], '/v')) {
        $response = Application::route($request, $input['path'], $input['home']);
    }
    echo json_encode([$response?->status, $response?->data], JSON_THROW_ON_ERROR);
}
"""


class Submissions(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name).resolve()
        (self.home / "keys").mkdir(mode=0o700)
        key = self.home / "keys/founder.key"
        key.touch(mode=0o600)
        key.write_text(FOUNDER, encoding="ascii")
        (self.home / "data").mkdir(mode=0o700)
        (self.home / "data/state.json").write_text("{}", encoding="ascii")
        RequestStore(self.home)
        connect(self.home).close()
        self.serial = 0

        actions = ["A19", "A20", "A21", "A22", "P01", "P02", "P03", "P04", "P05", "P06", "P07",
                   "P08", "P09", "P10", "P11", "P12", "L01", "L02", "L03", "C01", "C02", "C03",
                   "C04", "C07", "D10"]
        self.account(HUMAN, "human", "fixture-human", actions + ["D01", "A02", "A09"])
        self.account(AUTHOR, "agent", "fixture-author", ["A19", "P03"], editorialRole="author")
        self.account(OPERATOR, "human", "fixture-operator", ["A01", "A10", "P10", "P03"])
        self.account(UNGRANTED, "agent", "fixture-ungranted", ["P04"], editorialRole="author")

    def account(self, key, kind, name, actions, **fields):
        actor = self.call("O03", dict(kind=kind, identityRef=name, fingerprint=fingerprint(key), **fields),
                          key=FOUNDER)
        self.call("O07", dict(principal=actor["id"], actions=actions, ceiling=100,
                              expires=int(time.time()) + 600), key=FOUNDER)

    def call(self, operation, data=None, *, key=HUMAN, session=None, token=None, path=None):
        self.serial += 1
        message = dict(op=operation, body=json.dumps(data or {}), key=key, session=session,
                       public=operation.startswith("R"),
                       home=str(self.home), token=token or f"fixture-{self.serial}")
        if path is not None:
            message["path"] = path
        return run(message)

    def closed(self, op, data=None, **metadata):
        with self.assertRaises(Problem) as failure:
            self.call(op, data, **metadata)
        self.assertEqual((failure.exception.status, str(failure.exception)), (403, "Submissions are closed."))

    def php(self, mode, path="/v1/knowledge-requests", body=REQUEST, key=HUMAN, **fields):
        env = dict(PATH=os.defpath, OS_PUBLIC_ORIGIN="https://wiki.example.invalid", OS_READER_MODE="restricted")
        if mode is not None:
            env["OS_SUBMISSIONS"] = mode
        return subprocess.check_output(
            ["php", "-d", "display_errors=stderr", "-r", PHP, str(APP)],
            input=json.dumps(dict(home=str(self.home), path=path, body=body, key=key, **fields)),
            env=env, text=True, timeout=15,
        )

    def test_requests_proposals_replays_and_live_grants(self):
        with patch.dict(os.environ):
            os.environ.pop("OS_SUBMISSIONS", None)
            request = self.call("A19", REQUEST, token="open-request")
            self.assertEqual(self.call("O01")["closedSubmissionActions"], [])
            os.environ["OS_SUBMISSIONS"] = "open"
            draft = self.call("P03", DRAFT, token="open-draft")
            login = self.call("login")
            session = dict(key=None, session=login["session"])

            with closing(connect(self.home)) as db:
                before = db.execute("SELECT COUNT(*) FROM receipts").fetchone()[0]
            for mode in ("closed", "", "unexpected"):
                os.environ["OS_SUBMISSIONS"] = mode
                self.closed("A19", REQUEST)
                self.closed("A19", REQUEST, token="open-request")
                self.closed("P03", DRAFT, token="open-draft", **session)
                self.closed("A22", dict(revision=request["revision"], reason="New wording", payload=REQUEST),
                            path={"id": request["id"]}, **session)
                self.closed("A22", dict(revision=request["revision"], reason="Clarify", action="clarify",
                                        payload=REQUEST), path={"id": request["id"]})
                self.closed("P06", dict(revision=draft["revision"], reason="New statement", **DRAFT),
                            path={"id": draft["id"]})
            with closing(connect(self.home)) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM receipts").fetchone()[0], before)
            me = self.call("O01", **session)
            self.assertIn("A19", me["actions"])
            self.assertIn("A19", me["closedSubmissionActions"])
            received = self.call("A21", path={"id": request["id"]}, **session)
            self.assertEqual(received["revision"], request["revision"])
            self.assertEqual(self.call("P05", path={"id": draft["id"]})["proposal"]["revision"], draft["revision"])
            self.call("A20")
            self.call("D01")
            self.call("A02")
            self.call("A09")
            with patch("v1_reader.bridge", return_value={"edition": "fixture", "hits": [], "total": 0}):
                self.call("R01", {"q": "telescope", "lang": "en"}, key=None)
            with patch("v1_reader.bridge", return_value={"edition": "fixture", "packages": []}):
                self.call("R05", {"scope": "edition", "lang": "en", "format": "json"}, key=None)

            self.call("P03", DRAFT, key=AUTHOR)
            self.call("A19", REQUEST, key=AUTHOR)
            self.call("P03", DRAFT, key=FOUNDER)
            evidence = self.call("P10", EVIDENCE, key=OPERATOR)
            source = evidence["evidenceId"]
            self.call("P14", dict(id=source, revision=1, restrictionId=evidence["verificationId"],
                                  rights=EVIDENCE["rights"], reason="Checked fixture", verification="fixture"),
                      key=FOUNDER)
            self.call("A10", dict(origin="Fixture", edition="1", accessBasis=source,
                                  claims=[dict(id="fixture", text=DRAFT["statement"], evidence=[source])], gaps=[]),
                      key=OPERATOR)
            deadline = int(time.time()) + 86400
            start_local = time.strftime("%Y-%m-%dT%H:%M", time.gmtime())
            plan = self.call("A01", dict(topic="Fictional observatory", scope="Fixture", sources=[source],
                                       recurrence="daily", timeZone="UTC", deadline=deadline, provider="fixture",
                                       limits={"budget": 100, "perRun": 20}, schedule={
                                           "startLocal": start_local, "windowSeconds": 3600, "amount": 20,
                                       }), key=OPERATOR)
            self.assertEqual(self.call("W11", {"planIds": plan["plan"]["id"]}, key=FOUNDER)["items"][0]["planId"],
                             plan["plan"]["id"])
            self.closed("P03", DRAFT, key=OPERATOR)
            with self.assertRaisesRegex(Problem, "No active grant"):
                self.call("P03", DRAFT, key=UNGRANTED)
            withdrawn = self.call("A22", dict(revision=request["revision"], reason="Withdraw", action="withdraw"),
                                  path={"id": request["id"]}, **session)
            archived = self.call("A22", dict(revision=withdrawn["revision"], reason="Archive", action="archive"),
                                 path={"id": request["id"]}, **session)
            self.assertTrue(archived["archived"])
            self.call("logout", **session)
            with self.assertRaisesRegex(Problem, "Session expired"):
                self.call("O01", **session)

            os.environ["OS_SUBMISSIONS"] = "open"
            self.assertEqual(self.call("P03", DRAFT, token="open-draft")["id"], draft["id"])

    def test_alternate_write_routes(self):
        revision = dict(id="fixture-record", revision=1, reason="Fixture change")
        cases = {
            "P01": dict(proposal_id="fixture-measurement", base="a" * 40, target={"id": "test", "revision": 1},
                        change={"kind": "replace_measurement", "value": "3", "unit": "mm"}, sources=["fixture"]),
            "P07": dict(id="fixture-record", revision=1),
            "P08": dict(id="fixture-record", revision=1, checkId="fixture-check"),
            "P10": EVIDENCE,
            "P12": dict(id="fixture-record", revision=1, evidenceId="fixture", role="support"),
            "L02": dict(revision, questionnaireVersion="fixture", answers={}),
            "L03": dict(revision, findingId="fixture"),
            "C02": dict(revision, action="apply", document={}, previewDigest="a" * 64),
            "C03": dict(revision, renditions=[]),
            "C07": dict(revision, relations=[]),
            "D10": dict(id="fixture-decision", reason="Fixture objection"),
        }
        with patch.dict(os.environ, OS_SUBMISSIONS="closed"):
            for op, data in cases.items():
                with self.subTest(op=op):
                    self.closed(op, data)

    def test_hosted_process_boundary_and_wiki(self):
        for mode, status in ((None, 200), ("open", 200), ("closed", 403), ("", 403), ("OPEN", 403)):
            with self.subTest(mode=mode):
                result, body = json.loads(self.php(mode))
                self.assertEqual(result, status, body)
                if status == 403:
                    self.assertEqual(body, {"error": "Submissions are closed."})
                for lang in ("en", "fr"):
                    html = self.php(mode, lang=lang)
                    self.assertEqual('class="request-prompt"' in html, status == 200)
                    self.assertIn(f'href="/inbox/?lang={lang}"', html)
                    self.assertIn(f'action="/{lang}/wiki/"', html)
        self.assertEqual(json.loads(self.php("closed", path="/api/submit"))[0], 403)
        self.assertEqual(json.loads(self.php("closed", path="/api/list"))[0], None)
        self.assertEqual(json.loads(self.php("open", path="/api/submit"))[0], None)
        allowed = self.php("closed", path="/api/submit", key=FOUNDER, legacyGrant=["submit"])
        self.assertEqual(json.loads(allowed)[0], None)


if __name__ == "__main__":
    unittest.main()

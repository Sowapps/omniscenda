"""Check the registered transport contracts, OpenAPI projection and dispatcher journeys."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


APP = Path(__file__).resolve().parents[1]
CONFIG = APP / "config"
SCHEMA = CONFIG / "parameters.json"
sys.path.insert(0, str(APP / "bin"))
from v1_core import connect


def no_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate catalogue member: {key}")
        result[key] = value
    return result


def read(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=no_duplicates)


def php(source, *arguments):
    return subprocess.run(
        ["php", "-r", source, str(APP), *map(str, arguments)],
        check=True, capture_output=True, text=True, timeout=15,
    ).stdout


PHP_START = r"""
use App\PrivateV1\{Application,Http,OperationSchema};
foreach (['Application','Http','OperationSchema'] as $name) {
    require $argv[1] . '/src/PrivateV1/' . $name . '.php';
}
"""


def describe(reader_mode, page_mode, hosted=False):
    return json.loads(php(PHP_START + r"""
        putenv($argv[2] === 'unset' ? 'OS_READER_MODE' : 'OS_READER_MODE=' . $argv[2]);
        putenv('OS_PAGE_MODE=' . $argv[3]);
        echo json_encode(Http::description($argv[4] === 'True'), JSON_THROW_ON_ERROR);
    """, reader_mode, page_mode, hosted))


class Contracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = read(SCHEMA)
        cls.rows = cls.manifest["operations"]
        cls.base = read(CONFIG / "operations.json")
        cls.extensions = read(CONFIG / "extensions.json")
        cls.openapi = describe("public", "pages")

    def test_exact_registrations_and_bindings(self):
        self.assertEqual(len(self.base), 96)
        original_extensions = {
            "A25", "A26", "A27", "A28", "A29", "A30", "A31", "G01", "G02", "G03", "G04", "G05",
            "S01", "S02", "S03", "W01", "W02", "W03", "W04", "W05",
        }
        self.assertLessEqual(original_extensions, self.extensions.keys())
        self.assertTrue(self.base.keys().isdisjoint(self.extensions))
        catalogue = self.base | self.extensions
        self.assertEqual(self.rows.keys(), catalogue.keys())
        for operation, row in self.rows.items():
            with self.subTest(operation=operation):
                for key in ("access", "command", "route"):
                    self.assertEqual(row[key], catalogue[operation][key])
                if row["route"] is None:
                    authenticated = {"A30","A31","C05","W06","W07","W08","W09","W10"}
                    self.assertEqual(row["access"], "actor" if operation in authenticated else "local")
                    continue
                method, path = row["route"].split()
                description = self.openapi["paths"][path][method.lower()]
                self.assertEqual(description["operationId"], row["command"])
                self.assertEqual(description["x-contract-version"], self.manifest["version"])
                self.assertEqual(
                    [p["name"] for p in description.get("parameters", []) if p["in"] == "path"],
                    row.get("path", []),
                )

    def test_openapi_examples_and_wire_types(self):
        paths = self.openapi["paths"]
        query = paths["/v1/knowledge/{id}/diff"]["get"]["parameters"]
        self.assertEqual({p["name"] for p in query if p["in"] == "query" and p["required"]},
                         {"from", "to"})
        self.assertEqual(next(p["schema"]["type"] for p in query if p["name"] == "from"), "integer")
        role = paths["/v1/roles/{id}"]["get"]["parameters"]
        self.assertEqual(next(p["schema"]["type"] for p in role if p["name"] == "revision"), "string")
        request = paths["/v1/knowledge-requests"]["post"]
        self.assertEqual(request["security"], [{"bearer": []}, {"personalSession": []}])
        body = request["requestBody"]["content"]["application/json"]
        self.assertEqual(body["schema"]["required"], ["text"])
        self.assertIn("intendedUse", body["example"])
        self.assertFalse(body["schema"]["additionalProperties"])
        run = paths["/v1/acquisition-plans/{id}/runs"]["post"]
        self.assertNotIn("planId", run["requestBody"]["content"]["application/json"]["schema"]["properties"])
        self.assertIn("413", run["responses"])
        self.assertEqual(paths["/v1/session"]["post"]["security"], [{"bearer": []}])
        self.assertEqual(paths["/openapi.json"]["get"]["security"], [])
        description = paths["/openapi.json"]
        self.assertIn("without a query string", description["get"]["description"])
        self.assertEqual(description["get"]["description"], description["head"]["description"])
        self.assertIn("/api/researchpreview", paths)

    def test_reader_openapi_modes(self):
        prefix = "/api/reader"
        legacy = {"", "/export", "/package"}
        composed = {"/search", "/pages/{id}", "/pages/{id}/export", "/history/{id}",
                    "/sources/{key}", "/notices/{id}"}
        modes = [
            ("unset", "", False, legacy | composed),
            ("public", "pages", False, legacy | composed),
            ("restricted", "pages", False, legacy | composed),
            ("restricted", "pages", True, legacy | composed),
            ("public", "legacy", False, legacy),
            ("restricted", "legacy", False, legacy),
            ("", "pages", False, set()),
            ("disabled", "pages", False, set()),
        ]
        for reader, page, hosted, expected in modes:
            with self.subTest(reader=reader, page=page, hosted=hosted):
                paths = describe(reader, page, hosted)["paths"]
                self.assertEqual({path for path in paths if path.startswith(prefix)},
                                 {prefix + suffix for suffix in expected})
                for suffix in expected:
                    methods = paths[prefix + suffix]
                    self.assertEqual(methods.keys(), {"get", "head"})
                    security = [{"personalSession": []}] if reader == "restricted" else []
                    for verb, action in methods.items():
                        self.assertEqual(action["security"], security)
                        forbidden = action["responses"]["403"]
                        if reader == "restricted":
                            self.assertIn("reader access", forbidden["description"])
                        self.assertEqual("content" in forbidden, verb == "get")
                    self.assertTrue(all("content" not in response
                                        for response in methods["head"]["responses"].values()))
                if expected:
                    package = paths[prefix + "/package"]["get"]["responses"]
                    media = {"application/json"}
                    if page != "legacy":
                        media.update({"application/vnd.os.pages+json", "application/vnd.uk.pages+json"})
                    self.assertEqual(package["200"]["content"].keys(), media)
                    self.assertIn("406", package)

    def test_session_openapi(self):
        paths = self.openapi["paths"]
        login = paths["/v1/session"]["post"]
        inspection = paths["/v1/session/inspection"]["post"]
        logout = paths["/v1/session/logout"]["post"]
        self.assertEqual(login["security"], [{"bearer": []}])
        self.assertEqual(inspection["security"], [{"bearer": []}])
        self.assertEqual(logout["security"], [{"personalSession": []}, {"bearer": []}])
        for operation, origin_required in ((login, True), (inspection, True), (logout, False)):
            origin, = operation["parameters"]
            self.assertEqual((origin["name"], origin["in"], origin["required"]),
                             ("Origin", "header", origin_required))
            self.assertIn("match", origin["description"])
            body = operation["requestBody"]
            self.assertFalse(body["required"])
            self.assertEqual(body["content"]["application/json"]["schema"]["type"], "object")
            for requirement in ("empty body", "JSON media type", "query parameters", "unique member names"):
                self.assertIn(requirement, body["description"])
            self.assertIn("Set-Cookie", operation["responses"]["200"]["headers"])
            self.assertLessEqual({"400", "401", "403", "413", "503"}, operation["responses"].keys())
        self.assertIn("session cookie is sent", logout["parameters"][0]["description"])
        self.assertIn("15 minutes", inspection["description"])
        profile = paths["/v1/me"]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
        self.assertEqual(profile["properties"]["sessionMode"]["enum"], ["inspection"])
        self.assertNotIn("sessionMode", profile["required"])

    def test_inspection_origin_gate(self):
        result = php(r"""
            namespace Symfony\Component\HttpFoundation {
                class Response {
                    public function __construct(public array $body, public int $status) {}
                }
                class JsonResponse extends Response {}
                class Request {
                    public object $headers;
                    public object $cookies;
                    public object $query;
                    public function __construct(?string $origin, ?string $cookie) {
                        $bag = fn(array $values) => new class($values) {
                            public function __construct(private array $values) {}
                            public function get(string $key): mixed { return $this->values[$key] ?? null; }
                            public function has(string $key): bool { return isset($this->values[$key]); }
                            public function count(): int { return count($this->values); }
                        };
                        $this->headers = $bag(['origin'=>$origin]);
                        $this->cookies = $bag(['os_session'=>$cookie]);
                        $this->query = $bag([]);
                    }
                    public function getRealMethod(): string { return 'POST'; }
                    public function getSchemeAndHttpHost(): string { return 'https://fixture.invalid'; }
                    public function getContentTypeFormat(): string { return 'json'; }
                    public function getContent(): string { throw new \LogicException('Forwarded'); }
                }
            }
            namespace {
                use App\PrivateV1\Application;
                use Symfony\Component\HttpFoundation\Request;
                require $argv[1] . '/src/PrivateV1/Application.php';
                $codes = [];
                foreach (['/v1/session/inspection'=>null, '/v1/session/logout'=>'inspection-fixture'] as $path=>$cookie) {
                    foreach ([null, 'https://foreign.invalid', 'https://fixture.invalid'] as $origin) {
                        try {
                            $codes[] = Application::route(new Request($origin, $cookie), $path, 'unused')->status;
                        } catch (\LogicException $error) {
                            $codes[] = $error->getMessage();
                        }
                    }
                }
                echo json_encode($codes, JSON_THROW_ON_ERROR);
            }
        """)
        self.assertEqual(json.loads(result), [403, 403, "Forwarded", 403, 403, "Forwarded"])

    def test_registration_drift_sensitive_name_and_future_extension(self):
        result = php(PHP_START + r"""
            $catalogue = Application::operations();
            $config = json_decode(file_get_contents($argv[1] . '/config/parameters.json'), true, 64, JSON_THROW_ON_ERROR);
            $broken = $config;
            $broken['operations']['G01']['route'] = 'GET /v1/roles/{role}';
            try {
                OperationSchema::validateCatalogue($broken, $catalogue);
                throw new RuntimeException('Route drift accepted.');
            } catch (LogicException $e) {}
            $broken = $config;
            $broken['operations']['R01']['input']['properties']['bearer_token'] = ['type'=>'string'];
            try {
                OperationSchema::validateCatalogue($broken, $catalogue);
                throw new RuntimeException('Sensitive field accepted.');
            } catch (LogicException $e) {}
            $id = 'X900';
            $catalogue[$id] = ['command'=>'example:health','route'=>'GET /v1/example-health','access'=>'actor'];
            $row = $config['operations']['O20'];
            $config['operations'][$id] = $catalogue[$id] + $row;
            OperationSchema::validateCatalogue($config, $catalogue);
            echo 'OK';
        """)
        self.assertEqual(result, "OK")

    def test_dispatcher_query_post_and_console(self):
        with tempfile.TemporaryDirectory(dir=self.work_dir) as folder:
            home = Path(folder).resolve()
            (home / "keys").mkdir(mode=0o700)
            key = "a" * 64
            credential = home / "keys/founder.key"
            credential.touch(mode=0o600)
            credential.write_text(key, encoding="ascii")
            connect(home).close()

            def invoke(op, fields, *, path=None, cli=False, credential=key, token=None, status=200):
                result = subprocess.run(
                    [sys.executable, "-IB", str(APP / "bin/v1_api.py")],
                    input=json.dumps({
                        "op": op, "home": str(home), "body": json.dumps(fields), "path": path or {},
                        "public": False, "cli": cli, "key": credential, "token": token,
                    }),
                    check=True, capture_output=True, text=True, timeout=15,
                )
                code, payload = result.stdout.split("\n", 1)
                self.assertEqual(int(code), status, (op, payload, result.stderr))
                data = json.loads(payload)
                if status == 200:
                    self.assertLessEqual(set(self.rows[op]["response"]["required"]), data.keys())
                return data

            result = invoke("G01", {"revision": "0"}, path={"id": "author"})
            self.assertEqual(result["revision"], 0)
            invoke("G01", {"revision": "0"}, path={"id": "author"}, credential=None, status=401)
            invoke("G01", {"id": "different"}, path={"id": "author"}, status=400)
            draft = invoke("P03", {"statement": "A synthetic observation.", "locale": "en"}, token="create-draft")
            shown = invoke("P05", {"id": draft["id"], "revision": 1}, cli=True)
            self.assertEqual(shown["proposal"]["statement"], draft["statement"])
            invoke("O22", {}, status=403)
            if self.enforced:
                invoke("P03", {"statement": "Example.", "key": "opaque"}, token="bad-name", status=400)
                invoke("O20", {"extra": "value"}, status=400)
                invoke("P03", {"statement": 42.5}, token="bad-type", status=400)
                invoke("W05", {"limit": True}, cli=True, status=400)
                allocation = {"revision": 1, "windowStart": 100, "windowEnd": 200,
                              "amount": 10, "expiresAt": 190}
                # Passing validation reaches the handler, which cannot find this plan.
                invoke("A08", allocation, path={"id": "missing-plan"}, token="missing-plan", status=404)
                invoke("A08", dict(allocation, planId="different"), path={"id": "missing-plan"},
                       token="conflicting-plan", status=400)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work-dir", type=Path, required=True, help="existing directory for a disposable instance")
    parser.add_argument("--enforced", action="store_true", help="expect the Python host to enforce the schema")
    args = parser.parse_args()
    Contracts.work_dir = args.work_dir.resolve()
    Contracts.enforced = args.enforced
    unittest.main(argv=[sys.argv[0]])

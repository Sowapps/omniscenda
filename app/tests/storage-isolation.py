"""Exercise the application storage boundary in a disposable copy using Python and PHP CLI."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest


SOURCE = Path(__file__).resolve().parents[1]

# The HTTP and Composer doubles let the test call the actual hosted entry point
# with a synthetic request over CLI, without a listener or installed packages.
AUTOLOAD = r"""<?php
namespace Symfony\Component\HttpFoundation {
    class Request {
        public object $headers;
        public string $uri = '/readyz';
        public function __construct() {
            $this->headers = new HeaderBag(['host'=>'wiki.example.test']);
        }
        public static function createFromGlobals(): self { return new self(); }
        public function getRealMethod(): string { return 'GET'; }
        public function getRequestUri(): string { return $this->uri; }
        public function getPathInfo(): string { return $this->uri; }
        public function getClientIp(): string { return '127.0.0.1'; }
    }
    class HeaderBag {
        public function __construct(private array $values = []) {}
        public function get(string $name, mixed $default = null): mixed {
            return $this->values[$name] ?? $default;
        }
        public function has(string $name): bool { return isset($this->values[$name]); }
        public function add(array $headers): void { $this->values += $headers; }
    }
    class Response {
        public HeaderBag $headers;
        public function __construct(private string $body, private int $status = 200, array $headers = []) {
            $this->headers = new HeaderBag($headers);
        }
        public function prepare(Request $request): self { return $this; }
        public function getStatusCode(): int { return $this->status; }
        public function getContent(): string { return $this->body; }
        public function isSuccessful(): bool { return $this->status === 200; }
        public function send(): void { echo $this->status, "\n", $this->body; }
    }
    class JsonResponse extends Response {
        public function __construct(array $data, int $status = 200) {
            parent::__construct(json_encode($data, JSON_THROW_ON_ERROR), $status);
        }
        public static function fromJsonString(string $result, int $status): self {
            return new self(json_decode($result, true, flags: JSON_THROW_ON_ERROR), $status);
        }
    }
}
namespace App\PrivateV1 {
    class WikiMarkdown {
        public static function checkInstallation(): void {}
    }
}
namespace {
    spl_autoload_register(static function (string $class): void {
        if (str_starts_with($class, 'App\\')) {
            require dirname(__DIR__) . '/src/' . str_replace('\\', '/', substr($class, 4)) . '.php';
        }
    });
    $module = dirname(__DIR__) . '/packages/php-service/src/';
    foreach (['Knowledge/JsonCodec.php', 'Knowledge/LosslessJsonCodec.php', 'ExactJson.php'] as $name) {
        require $module . $name;
    }
}
"""


class StorageIsolation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(cls.enterClassContext(tempfile.TemporaryDirectory(prefix="os-storage-")))
        cls.root = root
        cls.repo = root / "checkout"
        cls.app = cls.repo / "app"
        for name in ("bin", "config", "packages", "public", "src", "web"):
            shutil.copytree(SOURCE / name, cls.app / name, symlinks=True)
        vendor = cls.app / "vendor"
        vendor.mkdir()
        (vendor / "autoload.php").write_text(AUTOLOAD)

    def setUp(self):
        self.local = self.repo / "local"
        self.local.mkdir(exist_ok=True)
        self.protected = self.local / "protected"
        if not self.protected.exists():
            self.protected.write_bytes(b"synthetic operator data")
        self.alias = self.root / "alias"
        if not self.alias.is_symlink():
            self.alias.symlink_to(self.local, target_is_directory=True)
        self.durable = Path(self.enterContext(tempfile.TemporaryDirectory(dir=self.root, prefix="durable-")))
        self.home = self.durable / "instance"

    def invoke(self, *args, home=None, body=None):
        env = {"PATH": os.defpath, "OS_PUBLIC_ORIGIN": "https://wiki.example.test"}
        if home is not None:
            env["OS_PRIVATE_HOME"] = str(home)
        return subprocess.run(args, cwd=self.app, env=env, input=body or "", text=True,
                              capture_output=True, timeout=15)

    def php(self, *args, **kwargs):
        return self.invoke("php", *args, **kwargs)

    def python(self, *args, **kwargs):
        return self.invoke(sys.executable, "-B", *args, **kwargs)

    def request(self, operation, home, payload):
        reply = self.python("-I", "bin/v1_api.py", body=json.dumps({
            "home": str(home), "op": operation, "cli": True, "public": False,
            "body": json.dumps(payload),
        }))
        self.assertEqual(reply.returncode, 0, reply.stderr)
        status, content = reply.stdout.split("\n", 1)
        return int(status), json.loads(content)

    def prepare_fixture(self, home):
        home.mkdir(mode=0o700)
        (home / "data").mkdir(mode=0o700)
        (home / "keys").mkdir(mode=0o700)
        # Fixed test-only founder value, with no external account or service.
        founder = home / "keys/founder.key"
        founder.write_text("0" * 64)
        founder.chmod(0o600)
        payload = '{"version":0}'
        state = home / "data/state.json"
        state.write_text(json.dumps({
            "version": 1, "payload": payload, "sha256": hashlib.sha256(f"1\n{payload}".encode()).hexdigest(),
        }))
        state.chmod(0o600)
        status, result = self.request("O23", home, {"action": "install"})
        self.assertEqual(status, 200, result)
        return result["revision"]

    def test_entry_points_refuse_missing_operator_and_alias_paths(self):
        for home in (None, "", self.local, self.local / "private-v1", self.alias / "missing",
                     self.repo / "app" / ".." / "local" / "new"):
            with self.subTest(home=home):
                attempts = (
                    self.php("bin/private.php", "init", home=home),
                    self.php("bin/console", "repository:verify", home=home),
                    self.python("bin/install.py", "--prepare", home=home),
                    self.python("bin/worker.py", "drain", home=home),
                    self.python("bin/v1_mcp.py", "--home", str(home or "")),
                    self.python("bin/dispatch.py", "--roster", str(self.protected),
                                "--sources", str(self.protected), "--once", home=home),
                    self.python("bin/isolated.py", "author", "invalid-command", home=home),
                )
                for attempt in attempts:
                    self.assertNotEqual(attempt.returncode, 0, attempt)
                    self.assertRegex(attempt.stderr, "OS_PRIVATE_HOME|instance|storage|workspace|symbolic", attempt)
                self.assertEqual(self.php("web/index.php", home=home).stdout.splitlines()[0], "503")
        self.assertEqual(list(self.local.iterdir()), [self.protected])
        self.assertEqual(self.protected.read_bytes(), b"synthetic operator data")

    def test_existing_external_volume_prepare_console_http_and_worker(self):
        revision = self.prepare_fixture(self.home)
        self.assertFalse((self.home / ".page-editions").exists())
        prepared = self.python("bin/install.py", "--prepare", home=self.home)
        self.assertEqual(prepared.returncode, 0, prepared.stderr)
        self.assertIn("Instance existing", prepared.stdout)
        self.assertEqual(self.php("web/index.php", home=self.home).stdout, "200\nOK")
        loopback = self.php("-r", r"""
        require 'vendor/autoload.php';
        $request = new Symfony\Component\HttpFoundation\Request();
        $request->uri = '/';
        $request->headers = new Symfony\Component\HttpFoundation\HeaderBag(['host'=>'127.0.0.1:18090']);
        App\PrivateV1\Http::serve($request, getenv('OS_PRIVATE_HOME'));
        """, home=self.home)
        self.assertTrue(loopback.stdout.startswith("200\n"), loopback.stderr)
        reply = self.php("bin/console", "repository:verify", home=self.home)
        self.assertEqual(reply.returncode, 0, reply.stderr)
        self.assertEqual(json.loads(reply.stdout)["revision"], revision)
        drained = self.python("bin/worker.py", "drain", "--home", str(self.home))
        self.assertEqual(drained.returncode, 0, drained.stderr)
        self.assertTrue((self.home / "research/drain").is_file())
        self.assertEqual(self.request("O23", self.home, {})[1]["revision"], revision)

    def test_a_working_copy_serves_the_instance_that_its_private_file_names(self):
        other = self.root / "of-the-host"
        self.prepare_fixture(other)
        inside = self.app / "var/forge-os/instance"
        inside.parent.mkdir(parents=True, mode=0o700)
        (self.app / "var").chmod(0o700)
        self.addCleanup(shutil.rmtree, self.app / "var")
        self.prepare_fixture(inside)
        setting = self.app / "var/site.json"
        ask = ("putenv('OS_PUBLIC_ORIGIN=https://wiki.example.test'); ob_start(); require 'web/index.php'; ob_end_clean(); echo getenv('OS_PRIVATE_HOME'), ' ', http_response_code() ?: '';")

        def served():
            return self.php("-r", ask, home=other).stdout.strip(), self.php("web/index.php", home=other).stdout.splitlines()[0]

        def write(value, mode=0o600):
            setting.unlink(missing_ok=True)
            setting.write_text(value)
            setting.chmod(mode)

        # Without the file nothing changes, and an instance inside the code stays refused.
        self.assertEqual(served(), (str(other), "200"))
        self.assertEqual(self.php("web/index.php", home=inside).stdout.splitlines()[0], "503")
        write(json.dumps(dict(instance="forge-os/instance")))
        self.assertEqual(served(), (str(inside), "200"))
        # A setting that names nothing usable closes the site. It never falls back on other accounts.
        for value, mode in ((json.dumps(dict(instance="forge-os/instance")), 0o644), ("{", 0o600), (json.dumps(dict(instance="../of-the-host")), 0o600),
                            (json.dumps(dict(instance="cache/pages")), 0o600), ('{"instance": "forge-os/absent", "instance": "forge-os/instance"}', 0o600), ('{"instance": "forge-os/absent", "inst\\u0061nce": "forge-os/instance"}', 0o600), (json.dumps(dict(instance="forge-os/absent")), 0o600)):
            write(value, mode)
            self.assertEqual(served()[1], "503", value)
        # A folder that others write in, or that nobody can look into, closes the site too.
        write(json.dumps(dict(instance="forge-os/instance")))
        var = self.app / "var"
        for mode in (0o777, 0o755, 0o600):
            var.chmod(mode)
            self.assertEqual(served()[1], "503", oct(mode))
        var.chmod(0o700)
        (var / "knowledge").symlink_to(self.root)
        self.assertEqual(served()[1], "503")
        (var / "knowledge").unlink()
        self.assertEqual(served(), (str(inside), "200"))
        setting.unlink()
        self.assertEqual(served(), (str(other), "200"))

    def test_the_command_of_the_forge_writes_a_setting_that_the_site_accepts(self):
        import runpy
        command = SOURCE.parent / "scripts/dev/knowledges.py"
        if not command.is_file():
            self.skipTest("the application alone holds no command of the forge")
        tool = runpy.run_path(str(command))
        home = self.app / "var/forge-os/instance"
        home.parent.mkdir(parents=True, mode=0o700)
        (self.app / "var").chmod(0o700)
        self.addCleanup(shutil.rmtree, self.app / "var")
        self.prepare_fixture(home)
        tool["served"].__globals__.update(APP=self.app, HOME=home)
        (home / "application.sqlite").rename(home / "aside")
        with self.assertRaisesRegex(SystemExit, "Missing: application.sqlite"):
            tool["served"]("on")
        self.assertFalse((self.app / "var/site.json").exists())
        (home / "aside").rename(home / "application.sqlite")
        self.assertIn("serves the accounts", tool["served"]("on"))
        setting = self.app / "var/site.json"
        self.assertEqual((json.loads(setting.read_text()), setting.stat().st_mode & 0o777), (dict(instance="forge-os/instance"), 0o600))
        self.assertEqual(self.php("web/index.php", home=self.root / "nowhere").stdout.splitlines()[0], "200")
        (home / "requests/requests.sqlite3").rename(home / "aside")
        with self.assertRaisesRegex(SystemExit, "is closed"):
            tool["served"]()
        (home / "requests/requests.sqlite3").mkdir()  # A folder with that name serves no request.
        with self.assertRaisesRegex(SystemExit, "Missing: requests/requests.sqlite3"):
            tool["served"]("on")
        (home / "requests/requests.sqlite3").rmdir()
        (home / "aside").rename(home / "requests/requests.sqlite3")
        setting.write_text("{")
        with self.assertRaisesRegex(SystemExit, "is closed"):
            tool["served"]()
        (self.app / "var").chmod(0o755)
        with self.assertRaisesRegex(SystemExit, "open to other accounts"):
            tool["served"]("on")
        (self.app / "var").chmod(0o700)
        self.assertIn("instance of its host", tool["served"]("off"))
        self.assertFalse(setting.exists())
        # A right that ended, or an account far in the list, is not mistaken.
        pages = {None: dict(items=[1, 2], next="7"), "7": dict(items=[3], next=None)}
        tool["every"].__globals__["call"] = lambda op, limit, cursor=None: pages[cursor]
        self.assertEqual(list(tool["every"]("O02")), [1, 2, 3])
        # The key of an invitation comes before its rights, and the page of another person stays.
        share, calls, soon = self.root / "share", [], int(time.time()) + 60
        share.mkdir()
        people = [dict(id="actor-1", identityRef="known", revision=3, kind="human"), dict(id="actor-2", identityRef="robot", revision=1, kind="service")]
        (share / "connexion-old.html").symlink_to("nowhere")
        grants = [dict(status="active", expires=soon + 90 * 86400, revokedAt=soon, actions=tool["ASKER"])]

        def call(op, **data):
            calls.append(op)
            if op == "O03" and refused:
                raise ValueError("Identity already has a key.")
            return dict(items=people if op == "O02" else grants, next=None) if op in ("O02", "O06") else dict(id="actor-1")
        tool["invite"].__globals__.update(call=call, ROOT=self.root, served=lambda wanted=None: calls.append("site"), prepared=lambda: None)
        refused = False
        first = tool["invite"]("known", "https://wiki.example.test")
        self.assertEqual(calls, ["O02", "site", "O03", "O06", "O07"])  # A right that will be taken back soon is given again.
        del grants[0]["revokedAt"]
        for name, expected in (("known", ["O02", "site", "O03", "O06"]), ("other", ["O02", "site", "O03", "O07"])):
            calls.clear()
            self.assertNotEqual(tool["invite"](name, "https://wiki.example.test"), first)
            self.assertEqual(calls, expected)
        self.assertEqual(len(list(share.glob("*.html"))), 3)
        refused = True
        for name, message, expected in (("robot", "belongs to a program", ["O02"]), ("known", "already has a key", ["O02", "site", "O03"])):
            calls.clear()
            with self.assertRaisesRegex(SystemExit, message):
                tool["invite"](name, "https://wiki.example.test")
            self.assertEqual(calls, expected)  # Neither receives a right.
        for wrong in ("https://wiki.example.test:8443", "https://wiki.example.test?mode=1", "https://wiki.example.test/x", "http://wiki.example.test"):
            with self.assertRaises(SystemExit):
                tool["invite"]("known", wrong)

    def test_normal_api_and_worker_leave_absent_or_empty_instance_alone(self):
        status, _ = self.request("O23", self.home, {})
        self.assertEqual(status, 503)
        self.assertFalse(self.home.exists())
        self.home.mkdir(mode=0o700)
        status, _ = self.request("O23", self.home, {})
        self.assertEqual(status, 503)
        drained = self.python("bin/worker.py", "drain", home=self.home)
        self.assertNotEqual(drained.returncode, 0)
        self.assertEqual(list(self.home.iterdir()), [])
        # A normal connection also refuses an unversioned, empty SQLite file.
        empty = self.home / "application.sqlite"
        empty.touch(mode=0o600)
        status, _ = self.request("O23", self.home, {})
        self.assertEqual(status, 409)
        self.assertEqual(empty.stat().st_size, 0)

    def test_nested_links_and_explicit_files_are_refused(self):
        incomplete = self.durable / "incomplete"
        incomplete.mkdir(mode=0o700)
        (incomplete / "requests").symlink_to(self.alias, target_is_directory=True)
        self.assertEqual(self.request("O23", incomplete, {"action": "install"})[0], 503)
        self.assertFalse((incomplete / "application.sqlite").exists())
        self.prepare_fixture(self.home)
        sidecar = self.home / "application.sqlite-wal"
        sidecar.symlink_to(self.protected)
        self.assertEqual(self.request("O23", self.home, {})[0], 503)
        sidecar.unlink()
        research = self.home / "research"
        research.symlink_to(self.alias, target_is_directory=True)
        drained = self.python("bin/worker.py", "drain", home=self.home)
        self.assertNotEqual(drained.returncode, 0)
        self.assertFalse((self.local / "drain").exists())
        target = self.alias / "backup"
        backup = self.php("bin/private.php", "backup", str(target), home=self.home)
        self.assertNotEqual(backup.returncode, 0)
        response = self.php("bin/console", "repository:verify", "--input",
                            str(self.protected), home=self.home)
        self.assertNotEqual(response.returncode, 0)
        self.assertFalse((self.local / "backup").exists())
        self.assertEqual(self.protected.read_bytes(), b"synthetic operator data")

    def test_operator_can_relocate_a_quiescent_instance_offline(self):
        revision = self.prepare_fixture(self.home)
        (self.home / "evidence").mkdir(mode=0o700)
        (self.home / "evidence/receipt").write_bytes(b"synthetic evidence")
        # Only the test harness acts as the operator for the copy.
        original = self.local / "legacy"
        self.home.rename(original)
        self.addCleanup(shutil.rmtree, original)
        refused = self.python("bin/install.py", "--check", home=original)
        self.assertNotEqual(refused.returncode, 0)
        shutil.copytree(original, self.home)
        for path in original.rglob("*"):
            copy = self.home / path.relative_to(original)
            self.assertEqual(path.stat().st_mode, copy.stat().st_mode)
            if path.is_file():
                self.assertEqual(path.read_bytes(), copy.read_bytes())
        prepared = self.python("bin/install.py", "--prepare", home=self.home)
        self.assertEqual(prepared.returncode, 0, prepared.stderr)
        self.assertEqual(self.request("O23", self.home, {})[1]["revision"], revision)
        self.assertEqual((self.home / "evidence/receipt").read_bytes(), b"synthetic evidence")

    def test_offline_file_tools_refuse_reserved_inputs_and_destinations(self):
        for args in (
            ("bin/package.py", "verify", str(self.protected)),
            ("bin/page-package.py", str(self.protected)),
            ("bin/page-inspect.py", str(self.alias / self.protected.name)),
            ("bin/repository.py", "add", str(self.alias / "new"), str(self.protected)),
            ("bin/edition-check.py", str(self.local), "--plan-sha256", "0" * 64),
            ("bin/clearance.py", str(self.protected), str(self.protected),
             "--inventory-sha256", "0" * 64, "--use", "redistribution"),
        ):
            with self.subTest(script=args[0]):
                response = self.python("-I", *args)
                self.assertNotEqual(response.returncode, 0, response)
                self.assertNotIn("Traceback", response.stderr)
        response = self.php("bin/page-validate.php", "--input", str(self.protected))
        self.assertEqual(response.returncode, 1)
        self.assertIn("safe local regular file", response.stdout)
        self.assertFalse((self.local / "new").exists())

    def test_isolated_launchers_mount_only_code_and_explicit_private_input(self):
        source = r"""
import os
from pathlib import Path
import sys
from unittest.mock import patch
sys.path.insert(0, str(Path('bin').resolve()))
import isolated
import role
home = Path(sys.argv[1])
home.mkdir(mode=0o700)
(home / 'keys').mkdir(mode=0o700)
key = home / 'keys/author.key'
key.touch(mode=0o600)
argv = ['isolated.py', 'author', 'php', '/acquire.php', '/role.key']
with patch.dict(os.environ, {'OS_PRIVATE_HOME': str(home)}), patch.object(sys, 'argv', argv):
    with patch.object(isolated.subprocess, 'run') as launch:
        launch.return_value.returncode = 0
        assert isolated.main() == 0
        command = launch.call_args.args[0]
        mounts = [command[i + 2] for i, flag in enumerate(command) if flag == '--ro-bind']
        assert set(mounts) == {'/usr', '/etc/php', '/acquire.php', '/src/PrivateV1/StoragePath.php', '/role.key'}
        assert command[command.index('/role.key') - 1] == str(key)
mailbox = home / 'mailbox'
mailbox.mkdir(mode=0o700)
os.chdir(mailbox)
with patch.object(sys, 'argv', ['role.py', 'receive', '--wait', '0']):
    with patch.object(role.subprocess, 'run') as launch:
        launch.return_value.returncode = 0
        launch.return_value.stdout = launch.return_value.stderr = b''
        assert role.main() == 0
        command = launch.call_args.args[0]
        mounts = [command[i + 2] for i, flag in enumerate(command) if flag == '--ro-bind']
        assert {path for path in mounts if path.startswith('/client/')} == {
            '/client/role.py', '/client/exchange.py', '/client/storage_path.py',
        }
        assert command[command.index('--bind-fd') + 2] == '/mailbox'
"""
        result = self.python("-I", "-c", source, str(self.home))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_cache_is_private_and_refuses_redirects(self):
        path_probe = r"""
        require 'src/PrivateV1/StoragePath.php';
        $home = App\PrivateV1\StoragePath::instance($argv[1], new: true);
        echo App\PrivateV1\StoragePath::editionCache() ?? 'disabled';
        """
        first = self.php("-r", path_probe, str(self.home))
        second = self.php("-r", path_probe, str(self.durable / "another"))
        for result in (first, second):
            self.assertEqual(result.returncode, 0, result.stderr)
            path = Path(result.stdout)
            self.assertEqual(path.parent, self.app / "var/cache")
            self.assertEqual(path.stat().st_mode & 0o777, 0o700)
        # A file there is named by all that it was prepared from, so two instances share only what is the same.
        self.assertEqual(first.stdout, second.stdout)
        self.assertFalse(self.home.exists())
        cache_root = self.app / "var/cache"
        shutil.rmtree(cache_root)
        cache_root.symlink_to(self.alias, target_is_directory=True)
        try:
            self.assertEqual(self.php("-r", path_probe, str(self.home)).stdout, "disabled")
            self.assertEqual(list(self.local.iterdir()), [self.protected])
        finally:
            cache_root.unlink()

    def test_read_only_release_uses_a_private_temporary_cache(self):
        probe = r"""
        require 'src/PrivateV1/StoragePath.php';
        App\PrivateV1\StoragePath::instance($argv[1], new: true);
        echo App\PrivateV1\StoragePath::editionCache() ?? 'disabled';
        """
        shared = self.durable / "shared-temporary"
        shared.mkdir()
        shared.chmod(0o1777)
        var = self.app / "var"
        shutil.rmtree(var, ignore_errors=True)
        var.mkdir(mode=0o500)

        def cache():
            done = self.php("-d", f"sys_temp_dir={shared}", "-r", probe, str(self.home))
            self.assertEqual(done.returncode, 0, done.stderr)
            return done.stdout
        try:
            path = Path(cache())
            self.assertEqual((path.parent, path.stat().st_mode & 0o777), (shared, 0o700))
            self.assertIn("omniscenda-prepared-pages-", path.name)
            self.assertEqual(cache(), str(path))
            path.chmod(0o750)
            self.assertEqual(cache(), "disabled")
            path.rmdir()
            path.symlink_to(self.alias, target_is_directory=True)
            self.assertEqual(cache(), "disabled")
            path.unlink()
            path.write_text("")
            self.assertEqual(cache(), "disabled")
            path.unlink()
            # Another account could rename our directory in a shared parent without the sticky bit.
            shared.chmod(0o777)
            self.assertEqual(cache(), "disabled")
            self.assertEqual(list(shared.iterdir()), [])
        finally:
            var.chmod(0o700)
            shutil.rmtree(var)


if __name__ == "__main__":
    unittest.main(verbosity=2)

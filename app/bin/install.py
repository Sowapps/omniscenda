"""Diagnose and start an independent local Omniscenda workspace."""

import argparse
import http.client
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile


PLATFORM = Path(__file__).resolve().parents[1]
PRIVATE_CLI = PLATFORM / "bin/private.php"
HOST = os.environ.get('OS_PRIVATE_LOOPBACK') or '127.0.0.1'

PHP_CHECK = r"""
if (PHP_VERSION_ID < 80401 || PHP_INT_SIZE !== 8) {
    fwrite(STDOUT, "64-bit PHP CLI 8.4.1 or newer is required.");
    exit(1);
}
foreach (['ctype', 'filter', 'iconv', 'intl', 'json', 'mbstring', 'posix', 'sodium'] as $name) {
    if (!extension_loaded($name)) {
        fwrite(STDOUT, 'Missing PHP extension: ' . $name . '.');
        exit(1);
    }
}
if (($argv[1] === 'local' && !function_exists('pcntl_exec')) || !function_exists('posix_geteuid') || !function_exists('proc_open')) {
    fwrite(STDOUT, 'PHP process or ownership functions are disabled.');
    exit(1);
}
"""

AUTOLOAD_CHECK = r"""
require $argv[1];
foreach ([App\PrivateV1\Http::class, App\PrivateV1\Service::class,
          Symfony\Component\HttpFoundation\Request::class,
          Symfony\Component\HttpFoundation\JsonResponse::class,
          Omniscenda\Knowledge\ExactJson::class,
          Omniscenda\Json\LosslessJsonCodec::class] as $class) {
    if (!class_exists($class)) {
        exit(1);
    }
}
"""


def preflight(hosted=False) -> Path:
    if sys.platform != "linux" or sys.version_info < (3, 12):
        raise RuntimeError("Linux and Python 3.12 or newer are required.")
    if not hosted and (not Path("/proc/sys/kernel/random/boot_id").is_file() or not Path("/proc/net/tcp").is_file()):
        raise RuntimeError("The local Linux process and TCP tables are required.")
    for path in (PRIVATE_CLI, PLATFORM / "bin/console", PLATFORM / "bin/runtime.py", PLATFORM / "bin/recovery.py",
                 PLATFORM / "public/workspace/index.html"):
        if not path.is_file():
            raise RuntimeError(f"Missing platform file: {path.relative_to(PLATFORM)}.")
    executable = shutil.which("php")
    if executable is None:
        raise RuntimeError("PHP CLI is not available on PATH.")
    php = Path(executable).resolve(strict=True)
    env = {"PATH": os.defpath}
    check = subprocess.run([php, "-r", PHP_CHECK, "hosted" if hosted else "local"], cwd=PLATFORM, env=env,
                           capture_output=True, text=True, timeout=10)
    if check.returncode:
        raise RuntimeError(check.stdout or "The local PHP CLI probe failed.")
    autoload = PLATFORM / "vendor/autoload.php"
    if not autoload.is_file() or subprocess.run(
        [php, "-r", AUTOLOAD_CHECK, str(autoload)], cwd=PLATFORM, env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10,
    ).returncode:
        raise RuntimeError("Prepared platform dependencies are unavailable. Check vendor/autoload.php.")
    if subprocess.run(
        [php, "-r", r"require $argv[1]; App\PrivateV1\WikiMarkdown::checkInstallation();", str(autoload)],
        cwd=PLATFORM, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10,
    ).returncode:
        raise RuntimeError("Bundled knowledge is missing or inconsistent.")
    return php


def instance_path(home: Path) -> Path:
    if not home.is_absolute() or home != home.resolve() or home == home.parent:
        raise RuntimeError("Use a canonical absolute instance path without symbolic links.")
    if any(home.is_relative_to((PLATFORM / name).resolve()) for name in ("public", "web")):
        raise RuntimeError("Place the private instance outside the platform's web directories.")
    if not home.parent.is_dir():
        raise RuntimeError("The instance parent directory must already exist.")
    return home


def private_directory(path: Path) -> None:
    info = path.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) != 0o700):
        raise RuntimeError(f"The {path.name} directory must be owned by this user with mode 0700.")


def php_instance(php: Path, home: Path, *args: str, body: str = "") -> None:
    result = subprocess.run(
        [php, PRIVATE_CLI, *args], cwd=PLATFORM,
        env={"PATH": os.defpath, "OS_PRIVATE_HOME": str(home)}, input=body, text=True,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15,
    )
    if result.returncode:
        if args[0] == "init":
            raise RuntimeError("The PHP initializer failed. Check the local platform and filesystem.")
        if args[0] == "project":
            raise RuntimeError("Could not install the Omniscenda article.")
        raise RuntimeError("The PHP list probe failed. Check founder access and instance state.")


def validate_instance(php: Path, home: Path) -> None:
    for directory in (home, home / "data", home / "keys"):
        private_directory(directory)
    # The existing PHP command authenticates via the file and reads through the store.
    php_instance(php, home, "call", "list", str(home / "keys/founder.key"), body="{}")


def initialize(php: Path, home: Path) -> bool:
    from recovery import RecoveryError, publish_instance, sync_directory

    sync_directory(home.parent)
    with tempfile.TemporaryDirectory(prefix=".os-install-", dir=home.parent) as work:
        staged = Path(work) / "instance"
        php_instance(php, staged, "init")
        php_instance(php, staged, "project", str(staged / "keys/founder.key"))
        validate_instance(php, staged)
        result = subprocess.run(
            [php, PLATFORM / "bin/console", "repository:verify"], cwd=PLATFORM,
            env={"PATH": os.defpath, "OS_PRIVATE_HOME": str(staged)},
            input='{"action":"install"}', text=True, timeout=15,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        if result.returncode:
            raise RuntimeError("Cannot initialize and verify the application and request stores.")
        for directory in (staged / "data", staged / "keys", staged):
            sync_directory(directory)
        try:
            publish_instance(staged, home)
        except FileExistsError:
            # A concurrent initializer may have published a complete instance first.
            return False
        except RecoveryError as error:
            raise RuntimeError(str(error)) from error
        try:
            sync_directory(home.parent)
        except OSError as error:
            raise RuntimeError("Instance published, but durability is uncertain. Check it before retrying.") from error
    return True


def verify_http(port) -> None:
    connection = http.client.HTTPConnection(HOST, port, timeout=3)
    try:
        connection.request("HEAD", "/")
        with connection.getresponse() as response:
            if response.status != 200 or response.headers.get_content_type() != "text/html":
                raise RuntimeError(f"Unexpected workspace response (HTTP {response.status}).")
        connection.request("POST", "/api/list", body="{}", headers={"Content-Type": "application/json"})
        with connection.getresponse() as response:
            if response.status != 401:
                raise RuntimeError(f"Unexpected anonymous list response (HTTP {response.status}).")
    except (OSError, http.client.HTTPException) as error:
        raise RuntimeError("The private server failed the HTTP probe. See runtime.log.") from error
    finally:
        connection.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=os.environ.get("OS_PRIVATE_HOME") or None,
                        help="absolute instance directory (defaults to OS_PRIVATE_HOME)")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check", action="store_true", help="diagnose without initializing or starting")
    modes.add_argument("--prepare", action="store_true", help="prepare persistent storage without a listener")
    args = parser.parse_args()
    if args.home is None:
        parser.error("set --home or OS_PRIVATE_HOME to the instance directory")

    os.umask(0o077)
    sys.dont_write_bytecode = True
    instance_status = "existing"
    try:
        php = preflight(args.prepare)
        if not args.prepare:
            from runtime import ensure_server, configured_port, authority
            port = configured_port()
        home = instance_path(args.home)
        if args.prepare and home.is_relative_to(PLATFORM):
            raise RuntimeError("Use a persistent directory outside app/.")
        if not home.exists():
            if not os.access(home.parent, os.W_OK | os.X_OK):
                raise RuntimeError("The instance parent is not writable by this user.")
            if args.check:
                print("Dependencies available. Instance absent and ready for initialization.")
                return 0
            if initialize(php, home):
                instance_status = "initialized"
        if args.prepare:
            for name in ("application.sqlite", "requests/requests.sqlite3", "data/state.json"):
                if not (home / name).is_file() or (home / name).resolve() != home / name:
                    raise RuntimeError(f"Incomplete instance. Inspect {name} before recovery.")
        validate_instance(php, home)
        if args.prepare:
            subprocess.run(
                [php, PLATFORM / "bin/console", "repository:verify"], cwd=PLATFORM,
                env={"PATH": os.defpath, "OS_PRIVATE_HOME": str(home)},
                input='{"action":"verify"}', text=True, timeout=60, check=True,
                stdout=subprocess.DEVNULL,
            )
            print(f"Instance {instance_status}. Storage verified. No listener started.")
            return 0
        if args.check:
            print("Dependencies available. Existing instance and founder access verified.")
            return 0

        result = ensure_server(home)
        verify_http(port)
    except (ImportError, OSError, RuntimeError, subprocess.SubprocessError, ValueError) as error:
        print(f"Installation check failed: {error}", file=sys.stderr)
        return 1

    print(f"Instance {instance_status}. Server {result['status']} (PID {result['pid']}).")
    print(f"Workspace: http://{authority(port)}/")
    print(f"Founder key file: {home / 'keys/founder.key'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

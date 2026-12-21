"""Run selected V1 suites on a disposable extraction of the committed application."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
WITH_WORK_DIR = {"assets", "composition", "contracts", "maintenance", "reconcile", "reconcile-import"}
SUITE_TIMEOUT = 120


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True, timeout=30).strip()


def run_suite(name, path, work):
    args = [sys.executable, "-B", str(path)]
    if name in WITH_WORK_DIR:
        args.extend(["--work-dir", str(work)])
    if name == "contracts":
        args.append("--enforced")
    env = {"PATH": os.environ["PATH"], "HOME": str(work), "TMPDIR": str(work),
           "V1_WORKERS_TEST_WORK": str(work), "V1_DECISIONS_TEST_ROOT": str(work),
           "PYTHONDONTWRITEBYTECODE": "1", "LANG": "C.UTF-8"}
    with subprocess.Popen(args, cwd=work, env=env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          start_new_session=True) as process:
        try:
            stdout, stderr = process.communicate(timeout=SUITE_TIMEOUT)
        except subprocess.TimeoutExpired as error:
            output = ((error.stdout or b"") + (error.stderr or b"")).decode("utf-8", errors="replace")
            return False, f"FAIL {name}: timed out after {SUITE_TIMEOUT}s\n{output[-1600:]}"
        finally:
            # Suites can start PHP helpers. Stop the group before deleting its files.
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    output = (stdout + stderr).decode("utf-8", errors="replace")
    if process.returncode:
        return False, f"FAIL {name}\n{output[-1600:]}"
    skipped = re.search(r"skipped=(\d+)", output)
    return True, f"PASS {name}" + (f" ({skipped[0]})" if skipped else "")


def run_suites(selected, tests, base, jobs):
    def run(name):
        try:
            with tempfile.TemporaryDirectory(prefix=f"{name}-", dir=base) as directory:
                suite = Path(directory)
                work = suite / "work"
                work.mkdir()
                shutil.copytree(base / "app", suite / "app")
                return run_suite(name, suite / tests[name], work)
        except (OSError, subprocess.SubprocessError) as error:
            return False, f"FAIL {name}: {error}"

    passed = 0
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        try:
            for success, message in pool.map(run, selected):
                print(message, file=sys.stdout if success else sys.stderr, flush=True)
                passed += success
        except KeyboardInterrupt:
            pool.shutdown(wait=False, cancel_futures=True)
            raise
    return passed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all", action="store_true", help="Run all suites once")
    parser.add_argument("--list", action="store_true", help="Show available suite names")
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=1,
                        help="Maximum concurrent suites (default: 1)")
    parser.add_argument("suites", nargs="*")
    options = parser.parse_intermixed_args()
    revision = git("rev-parse", "HEAD")
    files = git("ls-tree", "-r", "--name-only", revision, "app/tests").splitlines()
    tests = {Path(p).stem[3:]: p for p in files if re.fullmatch(r"app/tests/v1-[a-z0-9-]+\.py", p)}
    if not tests:
        parser.error("No V1 suites in HEAD.")
    if sum((options.all, options.list, bool(options.suites))) != 1:
        parser.error("Specify suite names, --list or --all.")
    if options.list:
        print(" ".join(sorted(tests)))
        return 0
    selected = sorted(tests) if options.all else list(dict.fromkeys(options.suites))
    if set(selected) - tests.keys():
        parser.error("Unknown suite. Use --list.")
    if git("status", "--porcelain", "--", "app"):
        parser.error("The application differs from HEAD. Run individual working-tree tests directly.")
    tree = git("rev-parse", revision + ":app")
    print(f"Revision {revision} · app {tree}", flush=True)
    work_root = ROOT / "local"
    if work_root.is_symlink():
        parser.error("Use a local working directory.")
    work_root.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="verify-v1-", dir=work_root) as tmp:
        base = Path(tmp)
        archive = base / "application.tar"
        git("archive", "--output", str(archive), revision, "app")
        with tarfile.open(archive) as source:
            source.extractall(base, filter="data")
        app = base / "app"
        if (app / "composer.lock").read_bytes() != (ROOT / "app/composer.lock").read_bytes():
            parser.error("Working lock differs from the selected commit.")
        shutil.copytree(ROOT / "app/vendor", app / "vendor", ignore=shutil.ignore_patterns(".git"))
        passed = run_suites(selected, tests, base, options.jobs)
    print(f"{passed}/{len(selected)} suites passed")
    return int(passed != len(selected))


if __name__ == "__main__":
    os.umask(0o077)
    try:
        sys.exit(main())
    except (OSError, tarfile.TarError, subprocess.SubprocessError) as error:
        sys.exit(f"Verification failed. {error}")

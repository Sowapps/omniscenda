"""Exercise the V1 verifier with synthetic suites and a local archive."""
from contextlib import redirect_stderr, redirect_stdout
import importlib.util
import io
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import time
import unittest
from unittest.mock import patch


spec = importlib.util.spec_from_file_location(
    "verify_v1", Path(__file__).resolve().parents[2] / "verify-v1.py"
)
verifier = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verifier)


class VerifierTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.app = self.root / "app"
        self.tests = self.app / "tests"
        self.tests.mkdir(parents=True)
        (self.app / "vendor").mkdir()
        (self.app / "vendor/fixture").write_text("original")
        (self.app / "composer.lock").write_text("synthetic lock")
        self.events = self.root / "events"
        self.events.mkdir()

    def suite(self, name, body):
        (self.tests / f"v1-{name}.py").write_text(
            "import os, subprocess, sys, time\n"
            "from pathlib import Path\n"
            f"events = Path({str(self.events)!r})\n"
            f"assert not (events / {name!r}).exists(), 'Suite ran twice'\n"
            f"(events / {name!r}).touch()\n"
            "app = Path(__file__).resolve().parents[1]\n"
            "work = Path.cwd()\n"
            "for key in ('HOME', 'TMPDIR', 'V1_WORKERS_TEST_WORK', 'V1_DECISIONS_TEST_ROOT'):\n"
            "    assert Path(os.environ[key]) == work\n"
            "assert 'VERIFY_PARENT_ONLY' not in os.environ\n"
            "assert not (work / 'suite-state').exists()\n"
            "(work / 'suite-state').touch()\n"
            "fixture = app / 'vendor/fixture'\n"
            "assert fixture.read_text() == 'original'\n"
            "fixture.write_text('changed')\n"
            + body
        )

    def git(self, *args):
        if args == ("rev-parse", "HEAD"):
            return "revision"
        if args == ("ls-tree", "-r", "--name-only", "revision", "app/tests"):
            return "\n".join(str(path.relative_to(self.root)) for path in self.tests.iterdir())
        if args == ("status", "--porcelain", "--", "app"):
            return ""
        if args == ("rev-parse", "revision:app"):
            return "tree"
        if args[:2] == ("archive", "--output"):
            self.assertEqual(args[3:], ("revision", "app"))
            with tarfile.open(args[2], "w") as archive:
                for path in (self.tests, self.app / "composer.lock"):
                    archive.add(path, arcname=path.relative_to(self.root))
            return ""
        self.fail(f"Unexpected git call: {args}")

    def invoke(self, *args):
        output = io.StringIO()
        with (
            patch.object(verifier, "ROOT", self.root),
            patch.object(verifier, "git", side_effect=self.git) as git,
            patch.object(sys, "argv", ["verify-v1.py", *args]),
            patch.dict(os.environ, {"VERIFY_PARENT_ONLY": "parent"}),
            redirect_stdout(output),
            redirect_stderr(output),
        ):
            try:
                status = verifier.main()
            except SystemExit as error:
                status = error.code
        self.assertEqual((self.app / "vendor/fixture").read_text(), "original")
        self.assertFalse(list((self.root / "local").glob("verify-v1-*")))
        return status, output.getvalue(), git

    def test_parallel_selection_is_isolated_and_reported_in_selection_order(self):
        self.suite("contracts", """
assert sys.argv[1:] == ['--work-dir', str(work), '--enforced']
deadline = time.monotonic() + 5
while not (events / 'fast-finished').exists():
    assert time.monotonic() < deadline, 'Second suite did not overlap'
    time.sleep(0.01)
print('OK (skipped=2)')
""")
        self.suite("fast", """
assert sys.argv[1:] == []
time.sleep(0.1)
assert not (events / 'tail').exists(), 'Third suite started with both slots occupied'
print('synthetic failure', file=sys.stderr)
(events / 'fast-finished').touch()
sys.exit(7)
""")
        self.suite("tail", "assert (events / 'fast-finished').exists()\n")
        status, output, _ = self.invoke("contracts", "--jobs", "2", "fast", "contracts", "tail")
        self.assertEqual(status, 1)
        self.assertEqual(output.splitlines(), [
            "Revision revision · app tree",
            "PASS contracts (skipped=2)",
            "FAIL fast",
            "synthetic failure",
            "",
            "PASS tail",
            "2/3 suites passed",
        ])

    def test_all_defaults_to_sequential_sorted_execution(self):
        self.suite("zulu", "assert (events / 'alpha-finished').exists()\n")
        self.suite("alpha", """
time.sleep(0.1)
assert not (events / 'zulu').exists()
(events / 'alpha-finished').touch()
""")
        status, output, _ = self.invoke("--all")
        self.assertEqual(status, 0)
        self.assertEqual(output.splitlines()[1:], ["PASS alpha", "PASS zulu", "2/2 suites passed"])

    def test_list_and_argument_validation_do_not_extract(self):
        self.suite("zulu", "")
        self.suite("alpha", "")
        status, output, git = self.invoke("--list", "--jobs", "4")
        self.assertEqual((status, output), (0, "alpha zulu\n"))
        self.assertEqual(git.call_count, 2)
        for value in ("0", "5", "-1", "two"):
            with self.subTest(value=value):
                status, output, git = self.invoke("--all", "--jobs", value)
                self.assertEqual(status, 2)
                self.assertIn("--jobs", output)
                git.assert_not_called()
        for args in ((), ("--all", "--list"), ("--list", "alpha"), ("unknown",)):
            with self.subTest(args=args):
                status, _, git = self.invoke(*args)
                self.assertEqual(status, 2)
                self.assertEqual(git.call_count, 2)
        self.assertFalse(list(self.events.iterdir()))

    def test_timeout_reports_failure_and_stops_suite_helpers(self):
        self.suite("slow", """
helper = '''
import sys, time
from pathlib import Path
events = Path(sys.argv[1])
(events / 'helper-ready').touch()
while not (events / 'release-helper').exists():
    if not (events / 'slow').exists():
        sys.exit(0)
    time.sleep(0.01)
(events / 'helper-survived').touch()
'''
subprocess.Popen([sys.executable, '-B', '-c', helper, str(events)])
print('before timeout', flush=True)
time.sleep(60)
""")
        self.suite("next", "")
        with patch.object(verifier, "SUITE_TIMEOUT", 1.5):
            status, output, _ = self.invoke("--jobs", "2", "slow", "next")
        self.assertEqual(status, 1)
        self.assertIn("FAIL slow: timed out after 1.5s\nbefore timeout", output)
        self.assertTrue(output.endswith("PASS next\n1/2 suites passed\n"))
        self.assertTrue((self.events / "helper-ready").exists())
        (self.events / "release-helper").touch()
        time.sleep(0.2)
        self.assertFalse((self.events / "helper-survived").exists())


if __name__ == "__main__":
    unittest.main()

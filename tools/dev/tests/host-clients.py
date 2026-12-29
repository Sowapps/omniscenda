"""Exercise the host diagnostic without invoking any installed binaries."""
from contextlib import nullcontext, redirect_stdout
from io import StringIO
from pathlib import Path
import runpy
import subprocess
import sys
import unittest
from unittest.mock import patch

DEV = Path(__file__).resolve().parents[1]
ROOT = DEV.parents[1]
AGENTS = ROOT / "scripts/dev/agents"


class HostClientTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(sys, "path", [str(AGENTS), *sys.path]))
        self.enterContext(patch("subprocess.Popen", side_effect=AssertionError("Real subprocess")))
        self.commands = []
        self.enterContext(patch("subprocess.check_output", side_effect=self.output))
        self.enterContext(patch("shutil.which", side_effect=lambda name: f"/fixture/{name}"
                                if name in {"git", "bash", "php", "composer", "claude"} else None))

        command = runpy.run_path(str(AGENTS / "launch-role.py"))["command"]
        review = command(dict(provider="claude", type="reviewer", model="fixture", effort="low"),
                         ROOT, False)
        subscription_status = runpy.run_path(str(AGENTS / "quota.py"))["subscription_status"]
        with patch("tempfile.TemporaryDirectory", return_value=nullcontext("/fixture")), \
                patch("subprocess.run", side_effect=subprocess.TimeoutExpired("claude", 1)) as usage:
            with self.assertRaises(subprocess.TimeoutExpired):
                subscription_status()
        self.options = {arg for argv in (review, usage.call_args.args[0])
                        for arg in argv if arg.startswith("--")}
        self.claude_version = "2.0.0 (fixture)"
        self.claude_help = self.help_text(self.options)

    def help_text(self, options):
        lines = [f"  {'-p, ' if option == '--print' else ''}{option}  Fixture option"
                 for option in sorted(options)]
        return "Options:\n" + "\n".join(lines)

    def output(self, argv, **kwargs):
        self.commands.append(argv)
        self.assertEqual(kwargs["cwd"], ROOT)
        self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
        self.assertEqual(kwargs["timeout"], 10)
        if argv == ("claude", "--version"):
            if self.claude_version is None:
                raise FileNotFoundError("claude")
            return self.claude_version
        if argv == ("claude", "--help"):
            if self.claude_help is None:
                raise subprocess.CalledProcessError(1, argv)
            return self.claude_help
        return {
            ("php", "-r", "echo PHP_MAJOR_VERSION, '.', PHP_MINOR_VERSION;"): "8.5",
            ("php", "-r", "echo (int)(PHP_VERSION_ID >= 80401);"): "1",
            ("git", "rev-parse", "--show-toplevel"): str(ROOT),
            ("git", "config", "user.name"): "Fixture",
            ("git", "config", "user.email"): "fixture@example.invalid",
            ("git", "check-ignore", "local/AGENTS.md"): "local/AGENTS.md",
            ("git", "ls-files", "local/"): "",
        }[argv]

    def run_check(self, *args):
        self.commands.clear()
        script = str(DEV / "check-host.py")
        with patch.object(sys, "argv", [script, *args]), patch.object(sys, "platform", "linux"), \
                patch.object(sys, "version_info", (3, 12)), patch("os.access", return_value=True), \
                redirect_stdout(StringIO()) as stdout:
            with self.assertRaises(SystemExit) as result:
                runpy.run_path(script, run_name="__main__")
        return result.exception.code, stdout.getvalue()

    def test_missing_reader(self):
        with patch("pathlib.Path.is_file", return_value=False):
            code, report = self.run_check("--reader")
        self.assertEqual(code, 1)
        self.assertIn("Hosted product files", report)
        self.assertIn("Composer application", report)
        self.assertEqual([cmd[0] for cmd in self.commands], ["php"])

    def test_claude_is_opt_in(self):
        self.assertEqual(self.run_check()[0], 0)
        self.assertFalse(any(argv[0] == "claude" for argv in self.commands))

    def test_native_options_without_wrapper_or_client_session(self):
        code, report = self.run_check("--claude")
        self.assertEqual(code, 0, report)
        self.assertEqual([argv for argv in self.commands if argv[0] == "claude"],
                         [("claude", "--version"), ("claude", "--help")])

    def test_each_native_option_is_required(self):
        for option in sorted(self.options):
            with self.subTest(option=option):
                self.claude_help = (self.help_text(self.options - {option})
                                    + f"\n  {option}-extra  Mentions {option}")
                code, report = self.run_check("--claude")
                self.assertEqual(code, 1, report)
                self.assertIn(f"Claude options missing from help: {option}\n", report)

    def test_probe_failures(self):
        self.claude_help = None
        code, report = self.run_check("--claude")
        self.assertEqual(code, 1, report)
        self.assertIn("CHECK Claude native review and usage options", report)

        self.claude_version = None
        code, report = self.run_check("--claude")
        self.assertEqual(code, 1, report)
        self.assertIn("CHECK Claude\n", report)
        self.assertNotIn(("claude", "--help"), self.commands)


if __name__ == "__main__":
    unittest.main()

"""Inspect the selected tools without modifying settings or starting clients."""
import argparse
import json
import importlib.util
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess as sp
import sys

DEV = Path(__file__).resolve().parent
ROOT = DEV.parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--agents", action="store_true", help="Check Codex development clients")
parser.add_argument("--access", action="store_true", help="Also verify GitHub and client login")
parser.add_argument("--browser", action="store_true", help="Check the Playwright browser cache")
parser.add_argument("--claude", action="store_true", help="Check native Claude review and usage options")
parser.add_argument("--reader", action="store_true", help="Only check the hosted reader inside its container")
parser.add_argument("--project", type=Path, help="Reader project root")
parser.add_argument("--supervisor", action="store_true", help="Also check the private working directory and launcher")
args = parser.parse_args()
if args.project and not args.reader and args.project.resolve() != ROOT:
    parser.error("Use --project for a hosted reader only")
if args.reader:
    ROOT = (args.project or ROOT).resolve()
missing = []


def check(name, value):
    print("OK   " if value else "CHECK", name)
    if not value:
        missing.append(name)


def output(*argv):
    try:
        return sp.check_output(argv, cwd=ROOT, timeout=10, stderr=sp.DEVNULL,
                               stdin=sp.DEVNULL, text=True).strip()
    except (OSError, sp.SubprocessError):
        return ""


check("Linux, Python 3.12+ and SQLite", sys.platform == "linux" and
      sys.version_info >= (3, 12) and importlib.util.find_spec("sqlite3"))
if args.reader or args.supervisor:
    check("64-bit", sys.maxsize > 2**32)
    check("Hosted product files", all((ROOT / path).is_file() for path in (
        "app/composer.json", "app/web/index.php", "app/web/.htaccess", "app/hosting.md", "app/tests/hosted.py")))
if args.reader:
    check("PHP 8.5", output("php", "-r", "echo PHP_MAJOR_VERSION, '.', PHP_MINOR_VERSION;") == "8.5")
    check("Composer application", (ROOT / "app/vendor/autoload.php").is_file())
    print(json.dumps({"missing": missing}))
    sys.exit(int(bool(missing)))
if args.supervisor:
    check("rg", shutil.which("rg"))
    check("Product Git revision", output("git", "rev-parse", "--verify", "HEAD"))
    check("Writable private folder", (ROOT / "local").is_dir() and os.access(ROOT / "local", os.W_OK))
    check("Single launcher", (ROOT / "scripts/dev/adp.sh").is_file() and not (ROOT / "local/adp.sh").exists())
    for name in ("launch-agent.py", "coordinator.py", "recovery.py", "quota.py"):
        check("Agent " + name, (ROOT / "scripts/dev/agents" / name).is_file())
for tool in ("git", "bash", "php", "composer"):
    check(tool, shutil.which(tool))
check("PHP CLI 8.4.1+", output("php", "-r", "echo (int)(PHP_VERSION_ID >= 80401);") == "1")
check("Git checkout", output("git", "rev-parse", "--show-toplevel") == str(ROOT))
check("Git author", all(output("git", "config", k) for k in ("user.name", "user.email")))
check("Local state excluded", output("git", "check-ignore", "local/AGENTS.md") == "local/AGENTS.md"
      and not output("git", "ls-files", "local/"))
check("Writable checkout", os.access(ROOT, os.W_OK))
if args.agents or args.access or args.supervisor:
    check("tmux for Codex assignments", shutil.which("tmux"))
    options = runpy.run_path(str(ROOT / "scripts/dev/agents/codex-options.py"))["options"]
    check("Codex", output("codex", "--version"))
    for mode in ("exec", "resume", ""):
        try:
            flags = options(mode)
            ok = output("codex", *([mode] if mode else []), *flags, "--help")
        except (ValueError, OSError, sp.SubprocessError):
            ok = False
        check("Codex " + (mode or "interactive") + " options", ok)
    if args.supervisor:
        try:
            features = output("codex", *options(""), "features", "list")
            disabled = {row.split()[0] for row in features.splitlines() if row.strip() and row.split()[-1] == "false"}
            check("Subagent features disabled", {"multi_agent", "multi_agent_v2"} <= disabled)
        except (ValueError, OSError, sp.SubprocessError):
            check("Codex features available", False)
    print("INFO  Check quota under the active supervisor policy before dispatch.")
if args.access:
    try:
        login = sp.run(["codex", "login", "status"], stdin=sp.DEVNULL,
                       capture_output=True, timeout=10).returncode == 0
    except (OSError, sp.SubprocessError):
        login = False
    check("Codex login", login)
    check("GitHub repository write grant", output("gh", "api", "repos/Sowapps/omniscenda",
          "--jq", "select(.permissions.push == true) | .full_name") == "Sowapps/omniscenda")
    if args.supervisor:
        try:
            login = json.loads(output("claude", "auth", "status"))
            print("INFO  Claude login", "present" if login.get("loggedIn") else "absent")
        except (ValueError, AttributeError):
            print("INFO  Claude login unknown")
if args.claude:
    version = output("claude", "--version")
    check("Claude", version)
    native = runpy.run_path(str(ROOT / "scripts/dev/agents/claude-options.py"))["options"]
    required = {flag for flag in native() + native(dict(model="", effort="")) if flag.startswith("--")}
    help_text = output("claude", "--help") if version else ""
    declared = set(re.findall(r"^[ \t]*(?:-\w,[ \t]+)?(--[a-z][a-z0-9-]*)(?=[\s,=]|$)",
                              help_text, re.MULTILINE))
    check("Claude native review and usage options", required <= declared)
    if help_text and required - declared:
        print("INFO  Claude options missing from help: " + ", ".join(sorted(required - declared)))
if args.browser:
    if not args.supervisor:
        check("Node and Playwright", output("node", str(DEV / "tests/wiki.cjs"), "--check") == "ready")
    if args.supervisor:
        try:
            ok = sp.run(["node", str(DEV / "tests/check-browser.cjs")], timeout=35).returncode == 0
        except (OSError, sp.SubprocessError):
            ok = False
        print("OK    Playwright Chromium" if ok else "INFO  Optional browser unavailable")
if args.supervisor:
    print(json.dumps({"missing": missing}))
sys.exit(1 if missing else 0)

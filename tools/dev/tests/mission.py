"""Verify the real launcher with a temporary archive, mock client boundary and no network."""
from argparse import Namespace
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from unittest.mock import patch

agents = Path(__file__).resolve().parents[1] / "agents"
sys.path.insert(0, str(agents))
import capacity
import mission

execute = runpy.run_path(str(agents / "launch-agent.py"))["execute"]
command = execute.__globals__["command"]
base = mission.run("git", "rev-parse", "HEAD")
job = dict(issue=1, id="CHECK", type="reviewer", provider="codex", model="example",
           effort="low", base=base, brief="Examiner les entrées publiques.")
assert mission.validate(dict(repository=mission.PRODUCT, missions=[job])) == [job]
args = Namespace(issue=1, approved=mission.sha(job), interactive=False, retry_failed=False)
calls = []


def quota(engine, phase, issue):
    calls.append(phase)
    return True


def launch(argv, **kwargs):
    if argv[0] == "git":
        return real_run(argv, **kwargs)
    if argv[1:3] == ["login", "status"]:
        return subprocess.CompletedProcess(argv, 0)
    if argv[:3] == ["claude", "auth", "status"]:
        return subprocess.CompletedProcess(argv, 0, stdout=json.dumps(
            dict(loggedIn=True, authMethod="claude.ai", subscriptionType="max")))
    if argv[0] == "bwrap":
        index = argv.index("/work")
        assert argv[index-2] == "--ro-bind" and "--print" in argv
        assert argv[argv.index("--tools")+1] == "Bash,Glob,Grep,Read"
        kwargs["stdout"].write("Second review")
        return subprocess.CompletedProcess(argv, 0)
    assert argv[:2] == ["client", "exec"] and "read-only" in argv
    assert "approval_policy=\"never\"" in argv
    assert (kwargs["cwd"] / "app/composer.json").is_file()
    assert not (kwargs["cwd"] / "local").exists()
    assert "--output-last-message" in argv and not any("bwrap" in arg for arg in argv)
    report = Path(argv[argv.index("--output-last-message") + 1])
    assert report == kwargs["cwd"].parent / "REPORT.md"
    report.write_text("Review complete")
    assert capacity.report()["active"] == ["1"]
    try:
        with capacity.reserve(1):
            raise AssertionError("duplicate launch")
    except ValueError:
        pass
    calls.append("client")
    return subprocess.CompletedProcess(argv, 0)


real_run = subprocess.run
with tempfile.TemporaryDirectory() as tmp, \
        patch.object(capacity, "STATE", Path(tmp) / "waves"), \
        patch.object(capacity, "RESERVE", 0), \
        patch.dict(execute.__globals__, resolve=lambda args: [job], quota=quota), \
        patch.dict(command.__globals__, options=lambda *args: []), \
        patch("shutil.which", return_value="client"), patch.object(subprocess, "run", launch):
    assert execute(args) == 0
    assert calls == ["before", "client", "after"]
    assert capacity.report()["active"] == []
    assert (capacity.STATE / "1/REPORT.md").read_text() == "Review complete"
    assert json.loads((capacity.STATE / "1/status.json").read_text())["state"] == "exited"
    try:
        execute(args)
        raise AssertionError("delivered work replayed")
    except ValueError as exc:
        assert "Existing delivery" in str(exc)
    assert calls.count("client") == 1
    home = Path(tmp)/"account"
    key = home/".claude/.credentials.json"
    key.parent.mkdir(parents=True)
    key.touch(mode=0o600)
    binary = home/"client"
    binary.touch()
    job.update(issue=2, provider="claude")
    args.issue, args.approved = 2, mission.sha(job)
    args.confirm_claude_usage_credits_off = True
    with patch.object(Path, "home", return_value=home), patch("shutil.which", return_value=str(binary)):
        assert execute(args) == 0
    assert (capacity.STATE / "2/REPORT.md").read_text() == "Second review"
    assert capacity.report()["active"] == []
print("PASS clean archive, reviewer, quota, lock, receipt and replay protection")

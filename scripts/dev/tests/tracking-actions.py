"""Offline FORGE tooling tests. No network, host settings, credential or real decision."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import runpy
import subprocess as sp
import sys
import tempfile
from unittest.mock import patch
import uuid

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/dev/tracking"))
import cards
import approvemep
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tracking_fixture import fixture


def refused(action):
    try:
        action()
    except ValueError:
        return
    raise AssertionError("Unexpected success")


with tempfile.TemporaryDirectory() as folder:
    private = fixture(Path(folder))
    check = ROOT / "tools/dev/inspect-local.py"
    fake = private.parent / "tools/dev/inspect-local.py"
    fake.parent.mkdir(parents=True)
    fake.write_bytes(check.read_bytes())

    def transfer():
        return sp.run([sys.executable, "-IB", fake, "--transfer"], capture_output=True, timeout=10).returncode

    (private / "state").mkdir()
    (private / "state/job").write_text("not tracked")
    assert transfer() == 0
    (private / "docs").mkdir()
    assert transfer() == 2
    (private / "docs").rmdir()
    (private / "unlisted").write_text("new")
    assert transfer() == 2

    operator, message = str(uuid.uuid4()), str(uuid.uuid4())
    path = cards.prepare(private, operator, message, "handled")
    assert path.stat().st_mode & 0o777 == 0o600
    args = json.loads(path.read_text())["arguments"]
    assert (args["contact"], args["message_id"], args["resolution"]) == (operator, message, "handled")
    refused(lambda: cards.prepare(private, operator, message, "new"))
    refused(lambda: cards.question("v1.2.0-r1", "Candidate"))
    assert cards.question("v1.2.10", "Stable")["form"][0]["action"]["key"] == "os-mep-1-2-10"
    assert cards.question("v1.2.0", "Stable")["form"][0]["options"] == ["Mettre en production la 1.2.0"]
    with patch.object(cards.sp, "run", return_value=sp.CompletedProcess([], 1, "paired contact " + operator)):
        refused(lambda: cards.contact([]))

    row = dict(id="fixture", tag="v1.2.0", commit="a" * 40, status="waiting")
    answer = ("fixture", "v1.2.0", "a" * 40, "Exact answer")
    with patch.object(approvemep, "status", return_value=row), patch.object(approvemep, "request") as post:
        for i in range(4):
            wrong = list(answer)
            wrong[i] = ""
            refused(lambda: approvemep.deliver(*wrong))
        post.assert_not_called()
        with patch.object(approvemep, "status", side_effect=[row, dict(row, status="approved")]):
            approvemep.deliver(*answer)
        post.assert_called_once_with("--data-urlencode", "id=fixture", "--data-urlencode", "approval=Exact answer")
        row["status"] = "done"
        refused(lambda: approvemep.deliver(*answer))
        assert post.call_count == 1
        for after in (dict(row, id="other"), dict(row, status="waiting"), dict(row, status="failed")):
            with patch.object(approvemep, "status", side_effect=[dict(row, status="waiting"), after]):
                refused(lambda: approvemep.deliver(*answer))

private = runpy.run_path(str(ROOT / "tools/dev/git/git-check.py"))["private_host_path"]
assert private(b"/srv/forge/" + b"projects/example") and not private(b"/project")
gh = runpy.run_path(str(ROOT / "tools/dev/git/check-github.py"))
assert gh["approvals"](['[apps.connector_test.tools."github.create_issue"]', 'approval_mode = "approve"']) == {"create_issue"}
assert not gh["approvals"](['approval_mode = "approve"'])
agent = runpy.run_path(str(ROOT / "scripts/dev/agents/check-agent.py"))
with patch.object(agent["socket"], "getaddrinfo", side_effect=agent["socket"].gaierror), \
        patch.dict(agent["quota"], observe=lambda *_: {"windows": []}), redirect_stdout(io.StringIO()) as log:
    assert agent["main"]() == 1
    assert "DNS failed" in log.getvalue() and "quota unknown" in log.getvalue()
print("PASS inventory drift, card preparation, approvals, GitHub policy parser and isolated DNS diagnostic")

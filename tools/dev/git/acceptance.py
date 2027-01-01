"""Private acceptance evidence and independent review for a product integration."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/dev/agents"))
from mission import sha
import coordinator
import recovery


def require(ok, message):
    if not ok:
        raise ValueError(message)


def contract(path):
    path = Path(path).resolve()
    require(path.is_relative_to(ROOT / "local") and path.suffix == ".json", "Use private JSON under local/")
    data = json.loads(path.read_bytes())
    for name in ("evidence", "actor", "outcome", "restrictions", "counterexample", "proof"):
        require(isinstance(data.get(name), str) and data[name].strip(), "Missing requirement field " + name)
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def verify(folder, issue, head, fingerprint):
    job = json.loads((folder / "mandate.json").read_bytes())
    snapshot = (folder / "status.json").read_bytes()
    state = json.loads(snapshot)
    report = (folder / "REPORT.md").read_bytes()
    require(job["type"] == "reviewer" and job["base"] == head and state["issue"] == job["issue"] == issue
            and job["id"] == state["mission"] and fingerprint in job["brief"]
            and sha(job) == state["fingerprint"], "Missing or stale independent assignment")
    digest = hashlib.sha256(report).hexdigest()
    if state["state"] == "running":
        receipt = recovery.reconciled_result(folder.parent, issue, snapshot, coordinator.stopped)
        require(receipt and receipt["client_state"] == "exited" and receipt["report"]["sha256"] == digest,
                "Missing verified final review for this interrupted coordinator")
    else:
        require(state["state"] == "exited" and state["exit_code"] == 0 and state["report_bytes"] == len(report)
                and state.get("report_sha256") == digest,
                "Reviewer did not finish successfully")
    require(report.decode().strip().splitlines()[-1:] == ["ACCEPT"], "Reviewer did not accept the candidate")
    return digest


def gate(base, path, issue, git):
    require(issue and issue > 0 and path, "Supply the private contract and review issue")
    head = git("rev-parse", "HEAD").decode().strip()
    require(not git("status", "--porcelain"), "Review the clean candidate")
    report = verify(ROOT / "local/state/waves" / str(issue), issue, head, contract(path))
    changes = git("diff", "--name-only", base+"..."+head, "--").decode().splitlines()
    if any(re.match(r"app/bin/(v1_(agent|source|note_composition)|investigate|model_adapter)", p) for p in changes):
        subprocess.run([sys.executable, "-IB", "tools/verify-v1.py", "agent-research"], cwd=ROOT, check=True)
    require(git("rev-parse", "HEAD").decode().strip() == head and not git("status", "--porcelain"),
            "Candidate changed during acceptance")
    print("Independent acceptance", head, "report", report)


if __name__ == "__main__":
    print(contract(sys.argv[1]))

"""Private acceptance evidence and independent review for a product integration."""
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/dev/agents"))
from mission import changed, corrected, sha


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


def unread(report, names):
    """The files that the section « Fichiers relus » does not name with what was read of them."""
    found = re.search(r"^## Fichiers relus *\n(.*?)(?=^## |\Z)", report, re.M | re.S)
    lines, missed = found[1].splitlines() if found else [], []
    for name in names:
        row = re.compile(rf"\s*[-*]\s+(?:`?{re.escape(name)}`?|\[`?{re.escape(name)}`?\]\([^()]*\))\s*:\s*(?i:lu en entier)(?:,| puis| et| avec)(.*)")
        said = [m[1] for line in lines if (m := row.match(line))]
        # The words that the assignment asks for, then what was checked.
        if len(said) != 1 or len(re.findall(r"\w{3,}", said[0])) < 2 or re.match(r"\s*(?:puis\s+|et\s+)?(?:sauf|excepté|hormis|à part)\b", said[0], re.I):
            missed.append(name)
    return missed


def sealed(folder, issue):
    """An assignment and its report, as they were when the reviewer ended."""
    job = json.loads((folder / "mandate.json").read_bytes())
    state = json.loads((folder / "status.json").read_bytes())
    report = (folder / "REPORT.md").read_bytes()
    require(job["type"] == "reviewer" and state["issue"] == job["issue"] == issue and job["id"] == state["mission"]
            and sha(job) == state["fingerprint"], "Missing or stale independent assignment")
    require(state["state"] == "exited" and state["exit_code"] == 0 and state["report_bytes"] == len(report)
            and state.get("report_sha256") == hashlib.sha256(report).hexdigest(), "The report is not the one that the reviewer gave")
    return job, report.decode()


def verify(folder, issue, head, fingerprint, against, answered):
    """The candidate is accepted, and every file of its change was read: whole by the first review, then again by the next ones when it moved. `answered` gives the files of an assignment."""
    job, report = sealed(folder, issue)
    require(job["base"] == head and fingerprint in job["brief"], "Missing or stale independent assignment")
    require(job.get("against") == against, "The reviewer did not receive the whole change")
    require(report.strip().splitlines()[-1:] == ["ACCEPT"], "Reviewer did not accept the candidate")
    digest = hashlib.sha256(report.encode()).hexdigest()
    while True:
        missed = unread(report, answered(job))
        require(not missed, f"The report {job['issue']} does not say what was read of: " + ", ".join(missed[:20]))
        if "since" not in job:
            return digest  # The first review read the whole change.
        former, report = sealed(folder.parent / str(job["after"]), job["after"])
        require(former["base"] == job["since"] and "against" in former and former["issue"] < job["issue"], "A review does not follow the one that it names")
        job = former


def measured():
    """Every operation was measured with this very code, with the present knowledges and with 2,000, and none exceeded its limit."""
    tool = runpy.run_path(str(ROOT / "tools/dev/checks/operations.py"))
    code = tool["measured_code"]()
    path = ROOT / "local/state/measures" / f"{code}.json"
    found = json.loads(path.read_bytes()) if code and path.is_file() else {}
    missing = [f"{group} with {name}" for group in tool["LIMITS"] for size, name in (("present", "the present knowledges"), ("more", f"{tool['SIZE']:,} knowledges"))
               if size not in found.get(group, {})]
    require(not missing, "Operations not measured with this code, or over their limit: " + ", ".join(missing) + ". Run tools/dev/checks/operations.py")
    sizes = {(row["present"], row["more"]) for row in found.values()}
    require(len(sizes) == 1, "Every part must be measured with the same two numbers of knowledges.")
    require(all(more >= tool["SIZE"] and more > present for present, more in sizes),
            "The second measure must hold more knowledges than the first one. Give a larger number to --knowledges.")


def gate(base, path, issue, git, head):
    """`head` is the revision whose commits were just checked."""
    require(issue and issue > 0 and path, "Supply the private contract and review issue")
    require(git("rev-parse", "HEAD").decode().strip() == head and not git("status", "--porcelain"), "Review the clean candidate")
    start = git("merge-base", base, head).decode().strip()
    changes = changed(start, head, ROOT)
    report = verify(ROOT / "local/state/waves" / str(issue), issue, head, contract(path), start, lambda job: corrected(job, ROOT))
    # The number of the version changes nothing that can be measured.
    if any(p == part or p.startswith(part + "/") for p in changes if p != "app/config/version.json" for part in runpy.run_path(str(ROOT / "tools/dev/checks/operations.py"))["MEASURED"]):
        measured()
    if any(re.match(r"app/bin/(v1_(agent|source|note_composition)|investigate|model_adapter)", p) for p in changes):
        subprocess.run([sys.executable, "-IB", "tools/verify-v1.py", "agent-research"], cwd=ROOT, check=True)
    require(git("rev-parse", "HEAD").decode().strip() == head and not git("status", "--porcelain"),
            "Candidate changed during acceptance")
    print("Independent acceptance", head, "report", report)


if __name__ == "__main__":
    print(contract(sys.argv[1]))

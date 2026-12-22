"""An explicitly scoped, one-shot editorial handoff to a local feature branch.

Call deliver from a trusted campaign coordinator. The callbacks obtain a fresh
public projection and D09 responses from OS. No credentials enter this module.
"""
from pathlib import Path
import io
import re
import runpy
import subprocess
import tarfile
import tempfile


HERE = Path(__file__).resolve().parent
PROJECTION = runpy.run_path(str(HERE / "campaign-projection.py"))
DELIVERY = PROJECTION["DELIVERY"]
publish = runpy.run_path(str(HERE / "campaign-commit.py"))["publish"]
require = DELIVERY["require"]
encode = DELIVERY["encode"]
sha = DELIVERY["sha"]


def revision_digest(snapshot, identity):
    """Fingerprint exactly what the delivery planner will receive for this ID."""
    if identity not in snapshot["catalog"]:
        return None
    return sha(encode({
        "article": snapshot["catalog"][identity],
        "versions": snapshot["catalogVersions"][identity],
        "history": [event for event in snapshot["history"] if event["id"] == identity],
    }))


def confirm(identity, permit, current, snapshot):
    """Check a live decision independently of export to a reader."""
    require(isinstance(permit, dict) and set(permit) == {
        "action", "expected", "revision", "decision", "digest", "group", "omittedRevisions"
    }, "Incomplete or unexpected campaign scope.")
    number = permit["revision"]
    key = permit["decision"]
    require(type(number) is int and number > 0 and isinstance(key, str) and key,
            "Missing decision or invalid revision.")
    decision = current["decision"]
    require(decision["kind"] == "proposal" and decision["status"] == "applied"
            and decision["outcome"] == "approve"
            and key == decision["id"] == current["controllingDecisionId"] == current["effectiveDecisionId"],
            "A controlling applied approval is required.")
    require(type(current["appliedRevision"]) is int and current["appliedRevision"] > 0
            and current["appliedRevision"] == current["currentSubjectRevision"] == decision["appliedRevision"],
            "The reviewed proposal changed.")
    require(current.get("producedCurrentArticle") is True,
            "The decision did not produce the current article revision.")
    require(encode(current["article"]) == encode({"id": identity, "revision": number}),
            "Decision does not identify this article revision.")
    effects = current["effects"]
    require({item["target"] for item in effects} == {"subject", "wiki"}
            and all(item["status"] == "completed" for item in effects),
            "An editorial effect is incomplete.")
    if permit["action"] == "withdraw":
        require(permit["digest"] is None and identity not in snapshot["catalog"]
                and identity in snapshot["localArticleIds"], "Withdrawal not applied.")
    else:
        row = snapshot["catalog"].get(identity)
        require(row and row["revision"] == number and row["id"] == identity
                and revision_digest(snapshot, identity) == permit["digest"],
                "The approved public projection changed.")


def authorized(permits, read_snapshot, read_decision):
    require(isinstance(permits, dict) and permits, "Empty campaign.")
    snapshot = read_snapshot()
    DELIVERY["projection"](snapshot)
    for identity, permit in permits.items():
        confirm(identity, permit, read_decision(permit["decision"]), snapshot)
    return snapshot


def deliver(root, journal, branch, base, permits, specifications, message, read_snapshot, read_decision,
            *, guard_promotion=None, restored=None):
    """Build from the pinned parent even when resuming an interrupted checkout.

    Only the explicitly authorized actions can modify the catalogue. The caller
    owns the separately reviewed specification bytes and both read callbacks.
    """
    require(isinstance(base, str) and re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", base),
            "Use the full approved parent commit.")
    require(isinstance(specifications, dict) and all(
        isinstance(value, bytes) and value and re.fullmatch(
            r"docs/specifications/(current|target)/[a-z0-9-]+\.md", path)
        for path, value in specifications.items()), "Review specification files separately.")
    for area in ("current", "target"):
        require(any(path.startswith(f"docs/specifications/{area}/") for path in specifications),
                "Both specification areas are required.")
    receipt = Path(journal) / sha(encode(permits))
    head = subprocess.check_output(["git", "rev-parse", "--verify", "HEAD"], cwd=root).decode().strip()
    if head != base:
        # A receipt is historical evidence. This path cannot stage or commit.
        return publish(root, receipt, branch, base, specifications, message, recover_only=True)
    try:
        snapshot = authorized(permits, read_snapshot, read_decision)
    except ValueError:
        if (receipt / 'campaign-commit.json').is_file():
            publish(root, receipt, branch, base, specifications, message, cancel=True)
        raise
    scope = {k: {"action": v["action"], "expected": v["expected"]} for k, v in permits.items()}
    DELIVERY["authorization"](scope)
    groups = {k: v["group"] for k, v in permits.items() if v["group"] is not None}
    omissions = {k: v["omittedRevisions"] for k, v in permits.items() if v["omittedRevisions"] != []}
    # Rebuild from Git, never from potentially partial worktree files.
    with tempfile.TemporaryDirectory() as tmp:
        parent = Path(tmp)
        archive = subprocess.check_output(
            ["git", "--no-replace-objects", "archive", base, "--", "knowledges", "app/catalogue"],
            cwd=root)
        with tarfile.open(fileobj=io.BytesIO(archive)) as source:
            require(all(f.isdir() or f.isfile() for f in source), "Unexpected catalogue file type.")
            source.extractall(parent, filter="data")
        changes = PROJECTION["project"](parent, snapshot, scope, groups, omissions, restored=restored)
    require(changes, "No new catalogue change in this batch.")
    changes.update(specifications)

    def verify(phase):
        if phase == "before_promotion" and guard_promotion is not None:
            guard_promotion()
        if phase in ("before_commit", "before_promotion"):
            authorized(permits, read_snapshot, read_decision)

    return publish(root, receipt, branch, base, changes, message, checkpoint=verify)

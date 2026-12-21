"""Inspect existing corpus work through the application console."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
# Operation ID, console command, response envelope and identity field.
READS = {
    "request": ("A21", "request:show", None, "id"),
    "programme": ("A03", "acquisition:show", "plan", "id"),
    "discovery": ("L01", "proposal:relations", None, "proposalId"),
    "import": ("A15", "import:show", "job", "id"),
    "proposal": ("P05", "proposal:show", "proposal", "id"),
    "measurement-receipt": ("P02", "proposal:receipt", None, "proposal_id"),
    "review": ("D03", "review:show", "review", "id"),
    "decision": ("D09", "decision:show", "decision", "id"),
    "job": ("O15", "job:show", "job", "id"),
    "acquisition-job": ("W05", "worker:queue", "job", "id"),
    "result": ("A11", "acquisition:result", "result", "id"),
}
HISTORY = {"programme", "proposal"}
SUBJECTS = {"plan": "programme", "proposal": "proposal", "result": "result"}
STATES = {
    "request": "proposed accepted needs-clarification partially-satisfied satisfied rejected withdrawn abandoned",
    "programme": "pending approved declined changes hold excluded",
    "proposal": "draft pending approved declined changes hold excluded withdrawn",
    "measurement-receipt": "needs_qualification hold",
    "review": "queued claimed assessed",
    "decision": "recorded applied",
    "job": "queued running stopped failed completed",
    "result": "pending approved declined changes hold excluded",
}
QUEUE_BLOCKS = (
    "job-held reservation-unavailable window-expired plan-authority-changed "
    "lease-expired-or-unrecorded worker-unavailable worker-or-plan-authority-changed "
    "plan-authority-or-capacity-changed"
)


class DeskError(Exception):
    """An error safe to report without application output."""

    def __init__(self, message, code=1):
        super().__init__(message)
        self.code = code


def is_id(value):
    return isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,127}", value)


def is_revision(value):
    return type(value) is int and 0 < value < 2**63


def identifier(value):
    if not is_id(value):
        raise argparse.ArgumentTypeError("Expected an application identifier.")
    return value


def positive_revision(value):
    if not re.fullmatch(r"[0-9]{1,19}", value) or not is_revision(int(value)):
        raise argparse.ArgumentTypeError("Expected a positive revision.")
    return int(value)


def page_cursor(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,19}", value) or int(value) >= 2**63:
        raise argparse.ArgumentTypeError("Expected the numeric A15 cursor.")
    return value


def enum(value, allowed):
    return value if isinstance(value, str) and value in allowed.split() else "unknown"


def console(command, query, key_path):
    try:
        result = subprocess.run(
            ["php", str(ROOT / "app/bin/console"), command, "--key-file", key_path],
            input=json.dumps(query).encode("ascii"),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=30,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise DeskError("Console timed out. Inspection stopped.") from None
    except (OSError, ValueError):
        raise DeskError("Console could not be started. Inspection stopped.") from None
    if result.returncode:
        code = 2 if result.returncode == 2 else 1
        raise DeskError(f"Console exited with status {result.returncode}. Inspection stopped.", code)
    try:
        data = json.loads(result.stdout)
    except (ValueError, RecursionError):
        raise DeskError("Invalid console response. Inspection stopped.") from None
    if not isinstance(data, dict):
        raise DeskError("Invalid console response. Inspection stopped.")
    return data


def summarize(kind, row, data, report):
    blockers = report["blockers"]
    state = report["state"]
    if kind == "request":
        report["archived"] = row.get("archived") is True
        latest = next((event["assessment"] for event in reversed(row["history"])
                       if event["revision"] == row["revision"] and "assessment" in event), None)
        if latest is not None:
            counts = dict(Counter(enum(part.get("answerStatus"), "available withdrawn restricted superseded")
                                  for part in latest["parts"] if "answerStatus" in part))
            report["answerAvailability"] = counts
            report["partDispositions"] = dict(Counter(
                enum(part.get("disposition"), "answered gap unknown clarification rejected")
                for part in latest["parts"]))
            if any(status != "available" for status in counts):
                blockers.append("answer-availability-changed-or-unverified")
        if state in ("needs-clarification", "partially-satisfied"):
            blockers.append(state)
        if report["archived"]:
            blockers.append("archived")
    elif kind == "programme":
        pause = data.get("pause")
        if isinstance(pause, dict) and pause.get("status") == "paused":
            blockers.append("programme-paused")
        if state != "approved":
            blockers.append("plan-revision-not-approved")
        report["nextRunState"] = enum(data.get("nextRunState"), "queued explicit-window-required")
    elif kind == "discovery":
        report["missingQuestions"] = len(data["missing"])
        if data.get("needsRecheck") is True:
            blockers.append("discovery-dependencies-need-recheck")
        if data["missing"]:
            blockers.append("unanswered-questions")
        report["state"] = ("needs-recheck" if data.get("needsRecheck") is True else
                           "incomplete" if data["missing"] else "questions-answered")
    elif kind == "import":
        counts = dict(Counter(enum(item.get("status"), "staged duplicate quarantined")
                              for item in data["items"]))
        report["pageCounts"] = counts
        checkpoint = row.get("checkpoint", {})
        for key in ("nextOffset", "total"):
            if type(checkpoint.get(key)) is int and checkpoint[key] >= 0:
                report[key] = checkpoint[key]
        if counts.get("quarantined") or row.get("result", {}).get("quarantined"):
            blockers.append("quarantined-entries")
        if state != "completed":
            blockers.append("staging-incomplete-or-stopped")
    elif kind == "proposal":
        report["workflowHint"] = enum(data.get("nextAction"), "check revise await_review await_reassessment")
        if state == "hold":
            blockers.append("proposal-on-hold")
    elif kind == "measurement-receipt":
        if state == "hold":
            blockers.append("measurement-receipt-held")
    elif kind == "review":
        if data.get("reviewActive") is False:
            blockers.append("review-job-inactive")
        if row.get("subjectRevision") != data.get("currentSubjectRevision"):
            blockers.append("review-subject-revision-changed")
        for field in ("missing", "cycles"):
            if data["evidence"].get(field):
                blockers.append("review-evidence-" + field)
        if any(item.get("unavailable") is True
               for item in data["evidence"].get("items", {}).values()):
            blockers.append("review-evidence-unavailable")
        report["assessmentCurrent"] = data.get("assessmentCurrent") is True
        if state == "assessed" and not report["assessmentCurrent"]:
            blockers.append("assessment-no-longer-current")
    elif kind == "decision":
        report["controlsSubject"] = data.get("controllingDecisionId") == row["id"]
        report["effectiveForSubject"] = data.get("effectiveDecisionId") == row["id"]
        report["effectCounts"] = dict(Counter(
            enum(effect.get("status"), "queued completed failed superseded")
            for effect in data["effects"]))
        if not report["controlsSubject"]:
            blockers.append("decision-is-not-controlling")
        elif state == "recorded" and row.get("subjectRevision") != data.get("currentSubjectRevision"):
            blockers.append("decision-subject-revision-changed")
        if any(report["effectCounts"].get(status) for status in ("failed", "queued", "unknown")):
            blockers.append("decision-effects-unsettled")
    elif kind in ("job", "acquisition-job"):
        if row.get("stopRequested") or row.get("stop") or row.get("recoveryOnly"):
            blockers.append("job-stop-or-recovery")
        if state in ("stopped", "failed"):
            blockers.append("job-" + state)
        if kind == "acquisition-job":
            if row.get("block") is not None:
                block = enum(row["block"], QUEUE_BLOCKS)
                blockers.append(block if block != "unknown" else "unclassified-queue-block")
            if row["usage"].get("reconciliationRequired") is True:
                blockers.append("usage-requires-reconciliation")
            report["effectState"] = enum(row.get("effectState"), "none applied unknown")
            if report["effectState"] == "unknown" and state in ("stopped", "failed"):
                blockers.append("effects-require-reconciliation")
    elif kind == "result":
        if data.get("detailsAvailable") is not True:
            blockers.append("result-evidence-unavailable")
        if state != "approved":
            blockers.append("result-not-approved")


def links(kind, row, data, actor):
    """Yield related lookups using explicit references from the authorized response."""
    if kind in ("programme", "proposal", "result"):
        yield "decision", data.get("decisionId", row.get("decisionId")), None
    if kind == "programme":
        if data.get("nextRun"):
            yield "job", data["nextRun"].get("id"), None
        yield "programme", row.get("previousPlanId"), row.get("previousPlanRevision")
    if kind == "proposal":
        yield "result", row.get("acquisition"), None
        if (row["status"] in ("draft", "changes")
                and row.get("owner") == actor.get("id") and "measurement" not in row):
            yield "discovery", row["id"], row["revision"]
    if kind in ("measurement-receipt", "discovery"):
        yield "proposal", row["proposalId"], row["revision"]
    if kind == "review":
        if data.get("canTrackJob") is True:
            yield "job", row.get("jobId"), None
        yield "decision", data.get("controllingDecisionId"), None
    if kind in ("review", "decision"):
        subject_kind = row.get("kind")
        if isinstance(subject_kind, str) and subject_kind in SUBJECTS:
            yield SUBJECTS[subject_kind], row.get("subjectId"), row.get("subjectRevision")
    if kind == "decision":
        yield "review", row.get("reviewId"), row.get("reviewRevision")
        yield "decision", data.get("controllingDecisionId"), None
    if kind in ("job", "acquisition-job"):
        yield "programme", row.get("planId"), row.get("planRevision")
    if kind == "job":
        if row.get("kind") == "acquisition":
            yield "acquisition-job", row["id"], row["revision"]
        if row.get("kind") == "decision-reassessment":
            yield "review", row.get("checkpoint", {}).get("reviewId"), None
        yield "decision", row.get("decisionId"), None
        if isinstance(row.get("result"), dict):
            yield "result", row["result"].get("resultId"), None
    if kind == "result" and data.get("detailsAvailable") is True:
        yield "job", row.get("jobId"), None
        yield "import", row.get("importId"), None
        for key in data["proposalIds"]:
            yield "proposal", key, None
    if kind == "import":
        for item in data["items"]:
            if item.get("status") in ("staged", "duplicate"):
                yield "result", item.get("resultId"), None


def followups(args, row, data, actor):
    granted = actor.get("actions")
    if not isinstance(granted, list):
        raise DeskError("Invalid grant response. Inspection stopped.")
    entries = []
    seen = {(args.kind, args.id)}
    for kind, key, revision in links(args.kind, row, data, actor):
        op, command, _, _ = READS[kind]
        if op not in granted or not is_id(key) or (kind, key) in seen:
            continue
        seen.add((kind, key))
        options = [kind, key, "--domain", args.domain]
        if is_revision(revision):
            options.extend(["--revision", str(revision)])
        entries.append({"operation": op, "command": command, "arguments": options})
    if args.kind == "import" and "A15" in granted and data["next"] is not None:
        cursor = page_cursor(data["next"])
        entries.append({"operation": "A15", "command": READS["import"][1], "arguments": [
            "import", args.id, "--domain", args.domain, "--revision", str(row["revision"]),
            "--cursor", cursor,
        ]})
    return entries


def inspect(args, run):
    operation, command, envelope, identity_field = READS[args.kind]
    query = {"id": args.id, "domain": args.domain}
    if args.kind in HISTORY and args.revision is not None:
        query["revision"] = args.revision
    if args.cursor is not None:
        query["cursor"] = int(args.cursor)
    data = run(command, query, args.key_file)
    row = data[envelope] if envelope else data
    observed = row["revision"]
    head = data["currentRevision"] if args.kind in HISTORY else observed
    if row[identity_field] != args.id or not is_revision(observed) or not is_revision(head) or observed > head:
        raise DeskError("Unverifiable record identity or revision. Inspection stopped.")
    if args.kind in HISTORY and observed != (args.revision if args.revision is not None else head):
        raise DeskError("Console did not return the requested revision. Inspection stopped.")
    stale = args.revision is not None and args.revision != head
    state_kind = "job" if args.kind in ("import", "acquisition-job") else args.kind
    field = {"request": "state", "measurement-receipt": "disposition"}.get(args.kind, "status")
    report = {
        "kind": args.kind, "id": args.id, "domain": args.domain, "operation": operation,
        "revision": observed, "currentRevision": head, "requestedRevision": args.revision,
        "revisionCheck": ("historical" if stale and args.kind in HISTORY else
                          "mismatch" if stale else "current" if args.revision else "unbound"),
        "state": enum(row.get(field), STATES.get(state_kind, "")),
        "blockers": [],
        "nextReads": [],
    }
    if stale:
        report["blockers"].append("requested-revision-is-not-current")
        # A current-only operation cannot describe the requested revision.
        if args.kind not in HISTORY:
            report["state"] = None
        return report, 3

    summarize(args.kind, row, data, report)
    # O01 confirms domain grants. Each follow-up still checks object access.
    if args.kind != "request":
        actor = run("access:whoami", {"domain": args.domain}, args.key_file)
        report["nextReads"] = followups(args, row, data, actor)
    return report, 0


LISTS = {
    "request": ("A20", "request:list"),
    "programme": ("A02", "acquisition:list"),
    "proposal": ("P04", "proposal:list"),
    "review": ("D01", "review:list"),
    "decision": ("D08", "decision:list"),
    "job": ("O14", "job:list"),
}


def queue(args, run):
    query = {"domain": args.domain}
    actor = run("access:whoami", query, args.key_file)
    granted = actor["actions"]
    if not isinstance(granted, list):
        raise DeskError("Invalid grant response. Inspection stopped.")
    report = {}
    for kind, (op, command) in LISTS.items():
        if op not in granted:
            continue
        page = run(command, dict(query, limit=20), args.key_file)
        entries = []
        for record in page["requests" if kind == "request" else "items"]:
            row = record["review"] if kind == "review" else record
            key, revision = identifier(row["id"]), row["revision"]
            if not is_revision(revision):
                raise DeskError("Invalid item revision.")
            field = {"request": "state", "proposal": "stage"}.get(kind, "status")
            state = enum(row[field], STATES[kind])
            detail = "import" if kind == "job" and row.get("kind") == "import" else kind
            item = {"id": key, "revision": revision, "state": state}
            if kind == "review":
                item["conflict"] = bool(record.get("conflicts"))
            if READS[detail][0] in granted:
                item["inspect"] = [detail, key, "--domain", args.domain, "--revision", str(revision)]
            entries.append(item)
        report[kind] = {"operation": op, "command": command, "items": entries,
                        "hasMore": page.get("nextCursor" if kind == "request" else "next") is not None}
    return report, 0


def main(argv=None, *, run=console):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=[*READS, "queue"])
    parser.add_argument("id", type=identifier, nargs="?")
    parser.add_argument("--key-file", required=True, help="Path passed to the application console.")
    parser.add_argument("--domain", default="general", type=identifier)
    parser.add_argument("--revision", type=positive_revision)
    parser.add_argument("--cursor", type=page_cursor, help="A15 pagination cursor.")
    args = parser.parse_args(argv)
    if args.kind == "queue":
        if args.id is not None or args.revision is not None:
            parser.error("queue accepts no identifier or revision.")
    elif args.id is None:
        parser.error("An identifier is required for this item.")
    if args.cursor is not None and (args.kind != "import" or args.revision is None):
        parser.error("--cursor requires kind import and --revision.")
    try:
        report, code = queue(args, run) if args.kind == "queue" else inspect(args, run)
    except DeskError as error:
        print(str(error), file=sys.stderr)
        return error.code
    except (AttributeError, KeyError, TypeError, argparse.ArgumentTypeError):
        print("Invalid console response. Inspection stopped.", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())

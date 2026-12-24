"""Settle only a proven failed provider dispatch before any result submission."""
from v1_campaign import call
from v1_core import require
from v1_runner import LocalAPI


def dispatch_count(turns):
    count = 0
    for turn in turns:
        if not turn["stage"].startswith("editorial-"):
            continue
        usage, metrics = turn.get("usage", {}), turn.get("telemetry", {})
        # Older adapters populated these four keys solely after turn/start returned an ID.
        old = (turn["status"] == "failed" and bool(turn.get("quotaBefore"))
               and {"context_window_tokens", "last_input_tokens", "last_total_tokens",
                    "compaction_events"} == set(metrics))
        requests = usage.get("requests")
        confirmed = (type(requests) is int and requests == 1 if "requests" in usage
                     else metrics.get("dispatch_confirmed") is True or old)
        require(turn["status"] in ("done", "failed") and confirmed,
                "Unknown provider dispatch. Preserve the pending receipt.", 409)
        count += 1
    require(count, "No confirmed dispatch.", 409)
    return count


def reconcile(study, *, apply=False):
    """Use O16 and W04 on exactly one job. Do not retry, amend or assume any tokens."""
    from v1_workers import reservation_for
    state = study.state
    if state.get("reconciled") and state["phase"] == "held":
        return state["reconciled"]
    outcome = state.get("outcome", {})
    last = state["turns"][-1]
    rejected = (last.get("status") == "done" and last.get("role") == "author"
                and last.get("stage", "").startswith("editorial-author-")
                and last.get("reply", {}).get("signal") in ("sources", "conflict")
                and outcome.get("code") == "application-400")
    require(state["phase"] == outcome.get("status") == "reconcile"
            and outcome.get("phase") == "executing" and not outcome.get("resultId")
            and outcome.get("settlement") == "pending" and not outcome.get("report")
            and (last["status"] == "failed" or rejected), "No conclusive execution failure.", 409)
    count = dispatch_count(state["turns"][state.get("editorialOffset", 0):])
    admin = LocalAPI(study.home, study.home / "keys" / "founder.key")
    seen = {}

    def inspect(ctx):
        job = ctx.get("job", outcome["jobId"])
        attempt = job["attempts"][-1]
        reservation = reservation_for(ctx, job, attempt)
        report = ctx.get("runner_report", attempt["id"])
        require(job.get("planId") == state["plan"]["id"] and job["planRevision"] == state["plan"]["revision"]
                and attempt["id"] == outcome["attemptId"] and attempt["hostId"] == outcome["generation"]
                and report["worker"] == attempt["worker"] and report["jobId"] == job["id"]
                and report["status"] == "reconcile" and report["phase"] == "executing"
                and (not rejected or (report.get("code") == "application-400" and report.get("actual") == count
                                      and report.get("settlement") == "pending" and outcome.get("actual") == count))
                and report.get("actual") in (None, count) and not report.get("resultId") and not job.get("effectReceipt") and not job.get("result")
                and job["status"] in ("running", "stopped") and reservation["id"] == outcome["reservationId"]
                and count <= reservation["amount"] and reservation["status"] in ("reserved", "uncertain", "settled")
                and ctx.get("capacity", job["provider"], global_scope=True)["unit"] == "requests",
                "Unconfirmed job, charge or effect.", 409)
        seen.update(job=job, reservation=reservation)

    def verify():
        admin("O01", {}, precondition=inspect)
        return seen["job"], seen["reservation"]

    job, reservation = verify()
    receipt = dict(jobId=job["id"], requests=count, tokenUsageComplete=all(
        type(row.get("usage", {}).get("total_tokens")) is int for row in state["turns"]
        if row["stage"].startswith("editorial-")), effect="none")
    if not apply:
        return receipt
    reason = "Confirmed dispatches before a terminal pre-submission runner failure. No result or effect."
    if job["status"] == "running":
        call(admin, "general", "O16", id=job["id"], revision=job["revision"], reason=reason,
             precondition=inspect)
        job, reservation = verify()
    if reservation["status"] != "settled" or job["attempts"][-1].get("effectState") != "none":
        call(admin, "general", "W04", id=job["id"], revision=job["revision"],
             reservationRevision=reservation["revision"], attemptId=outcome["attemptId"],
             reason=reason, actual=count, effect="none", precondition=inspect)
        job, reservation = verify()
    require(job["status"] == "stopped" and job["attempts"][-1]["effectState"] == "none"
            and reservation["status"] == "settled" and reservation["actual"] == count,
            "Incomplete recovery.", 409)
    study.save(reconciled=receipt, phase="held", blocked="further-research")
    return receipt


def verify_closed(ctx, record):
    """The one-shot programme ended without an applicable acquisition result."""
    from v1_workers import reservation_for
    plan, outcome = record["plan"], record["outcome"]
    job = ctx.get("job", outcome["jobId"])
    attempt = job["attempts"][-1]
    require(job["planId"] == plan["id"] and job["planRevision"] == plan["revision"]
            and attempt["id"] == outcome["attemptId"] and ctx.get("plan", plan["id"])["recurrence"] == "once",
            "The original study job changed.", 409)
    charge = reservation_for(ctx, job, attempt)
    require(charge["status"] == "settled" and charge["id"] == outcome["reservationId"],
            "Resolve the original reservation first.", 409)
    if record.get("reconciled"):
        require(job["status"] == "stopped" and not job.get("result") and not job.get("effectReceipt")
                and attempt.get("effectState") == "none" and charge["actual"] == record["reconciled"]["requests"],
                "Unsettled job effect.", 409)
    else:
        require(outcome.get("status") == "held" and job["status"] == "completed"
                and charge["actual"] == outcome["actual"], "No confirmed incomplete assessment.", 409)
        result = ctx.get("result", outcome["resultId"])
        require(result.get("attemptId") == attempt["id"] and result["coverage"]["blocked"]
                and not result.get("decisionId"), "Do not replace an applicable result.", 409)


def editorial_feedback(state):
    """Project the latest attributable draft and unresolved issues. No prior vote is portable."""
    from v1_coverage import key
    mandatory = {key(q) for q in state.get("essential", [])}
    issues, remarks, concerns = {}, {}, {}
    latest = None
    for turn in state["turns"]:
        if turn["status"] != "done" or not turn["stage"].startswith("editorial-"):
            continue
        reply = turn["reply"]
        role = turn["role"]
        if role == "author":
            latest = reply
            # Only the latest writer can describe what is absent from the current proposal.
            # Earlier drafts and their reasons stay in the immutable turn history.
            remarks.clear()
        for row in reply.get("coverage", []):
            q = key(row["question"])
            if row["status"] == "covered":
                issues.pop((role, q), None)
            elif row["status"] == "essential" or q in mandatory:
                issues[role, q] = dict(row, role=role)
        for gap in reply.get("gaps", []):
            remarks[key(gap)] = gap
        concerns[role] = {k:reply[k] for k in ("signal", "leadReview", "articleReview", "reasons") if k in reply}
    return latest, dict(findings=list(issues.values()), gaps=list(remarks.values()), assessments=concerns)


def prior_draft(state):
    """Strip obsolete evidence IDs. Carry only text to reverify against newly cleared passages."""
    if not state.get("rounds"):
        return None
    latest, needs = editorial_feedback(state)
    if not latest or not latest.get("claims"):
        return None
    return dict(draft=[{k:c[k] for k in ("heading", "text", "id")} for c in latest["claims"]],
                history=needs, priorRevision=True)


def request_research(study, team):
    """Keep the original receipts and objections. Only new evidence can start another round."""
    state = study.state
    if state.get("blocked") == "further-research" and not state.get("plan"):
        return
    require(state["phase"] == "held" and state.get("plan")
            and (state.get("reconciled") or state.get("further")), "No evidence request.", 409)
    keys = ("plan", "outcome", "commissionedAt", "evidence", "preparation", "clearance",
            "reconciled", "further", "editorialOffset")
    record = {k:state[k] for k in keys if k in state}
    team["author"]("O01", {}, precondition=lambda ctx: verify_closed(ctx, record))
    turns = state["turns"][state.get("editorialOffset", 0):]
    replies = [turn["reply"] for turn in turns if turn["stage"].startswith("editorial-")
               and turn["status"] == "done"]
    require(replies and all(r.get("signal") != "rights" for r in replies), "Source rights unresolved.", 409)
    _, needs = editorial_feedback(state)
    objections = needs["findings"]
    issues = [dict(theme="Editorial findings", questions=[r["question"] for r in objections] or state["essential"],
                   leads=[])]
    record["notes"] = state["notes"]
    for key in keys:
        state.pop(key, None)
    study.save(rounds=state.get("rounds", []) + [record], pending=issues + state["assessment"]["repairs"],
               editorialNeeds=needs, blocked="further-research",
               editorialOffset=len(state["turns"]))

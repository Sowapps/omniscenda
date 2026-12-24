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
        require(turn["status"] in ("done", "failed") and
                (usage.get("requests") == 1 or metrics.get("dispatch_confirmed") is True or old),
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
    require(state["phase"] == outcome.get("status") == "reconcile"
            and outcome.get("phase") == "executing" and not outcome.get("resultId")
            and outcome.get("settlement") == "pending" and not outcome.get("report")
            and state["turns"][-1]["status"] == "failed", "No conclusive execution failure.", 409)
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
                and not report.get("resultId") and not job.get("effectReceipt") and not job.get("result")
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

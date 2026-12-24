"""Transactional scheduling, acquisition leases and conservative local recovery."""
from heapq import nsmallest

from v1_core import Context, Problem, canonical, field, identifier, require
import v1_programmes as programmes
import v1_supervision as supervision


LEASE_SECONDS = 300
STUDY_WINDOW = 1500
STOP_FLAGS = ("stopRequested", "withdrawn", "hold", "retired", "recoveryOnly")
RUN_FIELDS = set(programmes.INPUTS["A08"].split())


def scoped(ctx, op, actor=None):
    """Check the live grant for a secondary operation using its own ceiling."""
    actor = ctx.actor if actor is None else actor
    checked = Context(ctx.db, ctx.home, actor, op, ctx.domain, ctx.now)
    checked.public = getattr(ctx, "public", False)
    if not checked.admin:
        from v1_accounts import authorize

        checked.actor = authorize(checked)
        require(checked.actor["controller"] == actor["controller"], "Controller changed.", 403)
    return checked


def check_ceiling(ctx, amount):
    ceiling = ctx.actor.get("ceiling")
    require(ctx.admin or (type(ceiling) is int and amount <= ceiling),
            "Amount exceeds the operation ceiling.", 403)


def plan_controller(ctx, job):
    plan = ctx.get("plan", job["planId"], optional=True)
    return plan.get("authorController") if plan else None


def manages(ctx, job):
    return ctx.admin or (ctx.actor.get("kind") == "human"
                         and ctx.user in (job["owner"], plan_controller(ctx, job)))


def can_view(ctx, job):
    attempt = job["attempts"][-1]
    return (manages(ctx, job) or ctx.user == job["owner"]
            or (ctx.user in (attempt.get("worker"), attempt.get("assignedWorker"))
                and attempt.get("controller") == ctx.actor.get("controller")))


def acquisition(ctx, key, *, optional=False):
    job = ctx.get("job", key, optional=True)
    if job is None or job.get("kind") != "acquisition":
        require(optional, "Acquisition job unavailable.", 404)
        return None
    return job


def current_attempt(ctx, data, *, key="id", revision="revision"):
    job = acquisition(ctx, data.get(key))
    require(can_view(ctx, job), "Acquisition job unavailable.", 404)
    require(job["revision"] == programmes.number(data, revision, minimum=1),
            "Job revision conflict.", 409)
    attempt = job["attempts"][-1]
    require(identifier(data.get("attemptId")) == attempt["id"], "Attempt changed.", 409)
    return job, attempt


def reservation_for(ctx, job, attempt, *, optional=False):
    key = attempt.get("reservationId")
    row = ctx.get("capacityReservation", key, optional=True) if key else None
    valid = row and row["jobId"] == job["id"] and row["attemptId"] == attempt["id"]
    require(valid or optional, "Reservation binding unavailable.", 409)
    return row if valid else None


def checked_plan(ctx, job):
    plan = programmes.current(ctx, "plan", {"id": job["planId"], "revision": job["planRevision"]})
    programmes.approved(ctx, plan, at=ctx.now)
    return plan


def check_programme_budget(ctx, plan):
    charges = list(programmes.reservations(ctx, programme=plan["programmeId"]))
    require(not any(programmes.outstanding(row, ctx.now) for row in charges),
            "Programme usage requires reconciliation.", 409)
    require(not any(row["status"] == "settled" and row["actual"] > row["amount"] for row in charges),
            "Programme has a recorded overrun.", 409)
    require(sum(programmes.debit(row) for row in charges) <= plan["limits"]["budget"],
            "Programme budget exhausted.", 409)


def check_pending_usage(ctx, provider):
    """Block new progress for a provider until lost running leases are reconciled."""
    for row in programmes.reservations(ctx, provider=provider):
        if row["status"] != "reserved":
            continue
        job = ctx.get("job", row["jobId"], optional=True, global_scope=True)
        if not job:
            continue  # An unattached A17 reservation cannot start a worker.
        attempt = job["attempts"][-1]
        require(job["domain"] == row["domain"] and attempt["id"] == row["attemptId"]
                and job["status"] in programmes.LIVE_JOBS
                and not any(job.get(key) for key in STOP_FLAGS)
                and (job["status"] != "running" or attempt.get("leaseExpiresAt", 0) > ctx.now),
                "Provider usage requires reconciliation.", 409)


def check_run(ctx, job, reservation):
    require(not any(job.get(key) for key in STOP_FLAGS), "Job is held or stopped.", 409)
    require(reservation["status"] == "reserved" and reservation["expiresAt"] > ctx.now
            and job["windowStart"] <= ctx.now < job["windowEnd"], "Attempt has expired.", 409)
    plan = checked_plan(ctx, job)
    check_programme_budget(ctx, plan)
    check_pending_usage(ctx, reservation["provider"])
    programmes.check_capacity_binding(ctx, reservation)
    return plan


def worker_grants(ctx, job, worker, reservation):
    """Verify both claim grants for the named service, in the job controller's scope."""
    expected = plan_controller(ctx, job)
    require(expected and worker["controller"] == expected, "Worker controller differs.", 403)
    require(worker.get("kind") == "service" or worker.get("founder") is True,
            "A scoped worker service is required.", 403)
    a27 = scoped(ctx, "A27", worker)
    a08 = scoped(ctx, "A08", worker)
    check_ceiling(a27, reservation["amount"])
    check_ceiling(a08, reservation["amount"])
    return a08


def worker_access(ctx, job, worker, host):
    from v1_accounts import _effective_grants, execution_account_expiry

    reservation = reservation_for(ctx, job, job["attempts"][-1])
    a08 = worker_grants(ctx, job, worker, reservation)
    plan = check_run(a08, job, reservation)
    view = programmes.capacity(a08, reservation["provider"], ctx.now)
    # Dedicated multi-role studies share one attempt across several independently timed turns.
    duration = LEASE_SECONDS
    if (plan.get("sourcePolicy") == "study" and plan.get("execution") == "codex"
            and plan.get("scope", "").startswith("Whole-article research ")
            and set(job.get("roleRun", {}).get("roles", {})) == {"author", "reviewer", "validator"}):
        duration = min(STUDY_WINDOW, reservation["amount"] * LEASE_SECONDS)
    expires = min(ctx.now + duration, job["windowEnd"], reservation["expiresAt"],
                  *(window["refreshAt"] for window in view["windows"]))
    account_expiry = execution_account_expiry(a08)
    if account_expiry is not None:
        expires = min(expires, account_expiry)
    if not a08.admin:
        grants = list(_effective_grants(a08, a08.user))
        for operation in ("A08", "A27"):
            grant_expiry = max(min(grant["expires"], grant.get("revokedAt", grant["expires"]))
                               for grant in grants if operation in grant["actions"]
                               and grant["ceiling"] >= reservation["amount"])
            expires = min(expires, grant_expiry)
    require(expires > ctx.now, "Worker lease cannot be issued.", 409)
    return {"controller": plan["authorController"], "worker": worker["id"], "hostId": host, "workerFounder": a08.admin,
            "heartbeatAt": ctx.now, "leaseExpiresAt": expires}


def update_attempt(ctx, job, attempt, **fields):
    return programmes.replacement(ctx, "job", job,
                                  attempts=[*job["attempts"][:-1], attempt], **fields)


def effect_state(attempt):
    if attempt["status"] == "completed":
        return "applied"
    return attempt.get("effectState", "unknown")


def claim(ctx, data):
    """A27 hook. Bind one queued attempt to one worker and host before local work."""
    require(ctx.op == "A27", "Claim requires A27.", 403)
    require(set(data) == {"id", "revision", "attemptId", "hostId"}, "Invalid claim input.")
    job = acquisition(ctx, data.get("id"))
    require(ctx.admin or ctx.actor.get("controller") == plan_controller(ctx, job),
            "Acquisition job unavailable.", 404)
    require(job["revision"] == programmes.number(data, "revision", minimum=1),
            "Job revision conflict.", 409)
    attempt = job["attempts"][-1]
    require(job["status"] == attempt["status"] == "queued"
            and identifier(data["attemptId"]) == attempt["id"], "A current queued attempt is required.", 409)
    host = identifier(data["hostId"])
    require(not attempt.get("assignedWorker")
            or (attempt["assignedWorker"], attempt["assignedHost"]) == (ctx.user, host),
            "Attempt was assigned to a different worker or host.", 403)
    lease = worker_access(ctx, job, ctx.actor, host)
    from v1_roles import claim_role_run, check_retirement
    run = job.get("roleRun")
    evaluators = getattr(ctx, "campaign_evaluators", {})
    if programmes.campaign_plan(ctx.get("plan", job["planId"])):
        require(run and set(evaluators) == {"reviewer", "validator"}
                and "G04" in ctx.actor.get("actions", ()), "Commissioned assessment team required.", 403)
    if run:
        for role, settings in run["roles"].items():
            check_retirement(ctx, role, settings)
        if ctx.admin or "G04" in ctx.actor.get("actions", ()):
            run = claim_role_run(ctx, job, attempt["id"], {"author": ctx.actor, **evaluators})
    from v1_allocation import claim_for_job
    allocation = claim_for_job(ctx, job, reservation_for(ctx, job, attempt))
    claimed = update_attempt(ctx, job, dict(attempt, **lease, status="running"), status="running",
                             worker=ctx.user, roleRun=run)
    receipt = {"job": claimed, "attemptId": attempt["id"], "expiresAt": lease["leaseExpiresAt"]}
    if allocation:
        receipt["target"] = allocation["target"]["dimensions"]
    return receipt


def active_lease(ctx, job, attempt, host):
    require(job["status"] == attempt["status"] == "running"
            and attempt.get("leaseExpiresAt", 0) > ctx.now, "Worker lease unavailable or expired.", 409)
    require((ctx.user, ctx.actor.get("controller"), host)
            == (attempt.get("worker"), attempt.get("controller"), attempt.get("hostId")),
            "Worker, controller or host differs from lease.", 403)
    return worker_access(ctx, job, ctx.actor, host)


def replay_claim(ctx, data, receipt):
    """Return the original claim only while its full lease is still valid."""
    job = acquisition(ctx, data["id"])
    attempt = job["attempts"][-1]
    require(attempt["id"] == data["attemptId"], "Attempt changed.", 409)
    live = active_lease(ctx, job, attempt, data["hostId"])
    require(ctx.now < receipt["expiresAt"] <= min(attempt["leaseExpiresAt"], live["leaseExpiresAt"]),
            "Worker lease shortened or expired.", 409)
    return receipt


def heartbeat(ctx, data):
    job, attempt = current_attempt(ctx, data)
    lease = active_lease(ctx, job, attempt, identifier(data.get("hostId")))
    check_ceiling(ctx, reservation_for(ctx, job, attempt)["amount"])
    saved = update_attempt(ctx, job, dict(attempt, **lease))
    return {"job": saved, "expiresAt": lease["leaseExpiresAt"]}


def report(ctx, data):
    """A10 hook. A stale effect is rejected. Meter receipts use W04 independently."""
    require(ctx.op == "A10", "Report requires A10.", 403)
    if "jobId" not in data:
        return programmes.handle(ctx, data)
    job, attempt = current_attempt(ctx, data, key="jobId", revision="jobRevision")
    active_lease(ctx, job, attempt, identifier(data.get("hostId")))
    check_ceiling(ctx, reservation_for(ctx, job, attempt)["amount"])
    return programmes.handle(ctx, {key: value for key, value in data.items() if key != "hostId"})


def check_retrieval(ctx, data, authorize_use):
    """Local pre-use hook for a restricted source. The transport supplies the grant check."""
    from v1_operations import effective_policy, evaluate

    require(ctx.op == "A27", "Retrieval requires a scoped worker.", 403)
    job, attempt = current_attempt(ctx, data)
    lease = active_lease(ctx, job, attempt, identifier(data.get("hostId")))
    plan = ctx.get("plan", job["planId"])
    evidence_id = identifier(data.get("evidenceId"))
    require(evidence_id in plan["sources"], "Source is outside the approved plan.", 403)
    evidence, = programmes.evidence_rows(ctx, [evidence_id], available=True)
    revision = programmes.number(data, "evidenceRevision", minimum=1)
    edition, upstream = field(data, "edition", 512), identifier(data.get("upstreamId"))
    require(evidence["revision"] == revision and edition == evidence.get("edition")
            and upstream in (evidence.get("upstream") or [evidence_id]), "Source edition or lineage changed.", 409)
    key = plan.get("sourcePolicy")
    require(key, "A restricted retrieval requires a per-use policy.", 403)
    policy = effective_policy(ctx, key, ctx.get("policy", key))
    case = {"kind": "acquisition", "operation": "retrieve", "status": plan["status"],
            "provider": plan["provider"], "planId": plan["id"]}
    require(policy and evaluate(policy["rules"], case)["outcome"] == "allow",
            "Current policy does not allow restricted retrieval.", 403)
    binding = {"jobId": job["id"], "attemptId": attempt["id"], "evidenceId": evidence_id,
               "evidenceRevision": revision, "edition": edition, "upstreamId": upstream,
               "policyRevision": policy["revision"], "expiresAt": lease["leaseExpiresAt"]}
    require(authorize_use(ctx, dict(binding)) is True, "Retrieval grant unavailable.", 403)
    return binding


def stop_attempt(ctx, job, attempt, reason):
    reservation = reservation_for(ctx, job, attempt, optional=True)
    # A queued attempt has no dispatch lease. Legacy stopped/running work may
    # already have reached the provider even when the last receipt is missing.
    never_started = (job["status"] in ("queued", "stopped") and attempt["status"] == "queued"
                     and not attempt.get("worker") and not job.get("worker"))
    effect = "none" if never_started else attempt.get("effectState", "unknown")
    if reservation and reservation["status"] == "reserved":
        reservation = programmes.replacement(
            ctx, "capacityReservation", reservation, status="settled" if never_started else "uncertain",
            actual=0 if never_started else None, reconciliationReason=reason)
    saved = update_attempt(
        ctx, job, dict(attempt, status="stopped", effectState=effect),
        status="stopped", worker=None, stopReason=reason,
        stopRequested=job.get("stopRequested") or {"actor": ctx.user, "at": ctx.now, "reason": reason},
        retryAllowed=False)
    if reservation:
        from v1_allocation import release_for_reservation
        release_for_reservation(ctx, reservation)
    return {"job": saved, "reservation": reservation}


def stop(ctx, data):
    """O16 hook for acquisition jobs. Retain the checkpoint and stop authority."""
    require(ctx.op == "O16", "Stop requires O16.", 403)
    job = acquisition(ctx, data.get("id"))
    require(manages(ctx, job) or ctx.user == job["owner"], "Acquisition job unavailable.", 404)
    require(job["revision"] == programmes.number(data, "revision", minimum=1),
            "Job revision conflict.", 409)
    require("authority" not in data or identifier(data["authority"]) == ctx.user,
            "Authority mismatch.", 403)
    reason = field(data, "reason", 1000)
    require(job["status"] in programmes.LIVE_JOBS | {"stopped"}, "Job cannot be stopped.", 409)
    if job["status"] in programmes.LIVE_JOBS:
        job = stop_attempt(ctx, job, job["attempts"][-1], reason)["job"]
    return {"job": job, "stop": job.get("stopRequested"), "confirmed": True}


def handoff(ctx, data):
    job, attempt = current_attempt(ctx, data)
    action = data.get("action")
    require(action in ("release", "transfer"), "Invalid handoff action.")
    reason = field(data, "reason", 1000)
    require(job["status"] in programmes.LIVE_JOBS, "Job is not active.", 409)
    if action == "release":
        require(not ({"workerId", "hostId"} & data.keys()), "Release takes no destination.")
        require(manages(ctx, job) or (attempt.get("worker") == ctx.user
                and attempt.get("controller") == ctx.actor.get("controller")),
                "Only the manager or the bound worker can release this job.", 403)
        return stop_attempt(ctx, job, attempt, reason)

    require(manages(ctx, job), "A job manager must approve the handoff.", 403)
    require(job["status"] == attempt["status"] == "queued" and not attempt.get("worker"),
            "A dispatched attempt must be released and reconciled first.", 409)
    target = ctx.get("actor", data.get("workerId"), global_scope=True)
    host = identifier(data.get("hostId"))
    lease = worker_access(ctx, job, target, host)
    check_ceiling(ctx, reservation_for(ctx, job, attempt)["amount"])
    assigned = dict(attempt, assignedWorker=target["id"], assignedHost=host,
                    controller=lease["controller"], handoff={"at": ctx.now, "by": ctx.user, "reason": reason})
    return {"job": update_attempt(ctx, job, assigned), "reservationId": attempt["reservationId"]}


def retry(ctx, data):
    """O17 hook. Only an explicit, reconciled, in-window retry can queue a new attempt."""
    require(ctx.op == "O17", "Retry requires O17.", 403)
    job, attempt = current_attempt(ctx, data)
    require(manages(ctx, job), "A job manager must approve recovery.", 403)
    require("authority" not in data or identifier(data["authority"]) == ctx.user,
            "Authority mismatch.", 403)
    require("checkpoint" in data and canonical(data["checkpoint"]) == canonical(job.get("checkpoint")),
            "Job checkpoint is stale.", 409)
    require(job["status"] in programmes.RETRYABLE_JOBS and not job.get("effectReceipt")
            and not any(job.get(key) for key in STOP_FLAGS if key != "stopRequested"),
            "Job is held or unavailable for retry.", 409)
    from v1_operations import MAX_ATTEMPTS

    bound = job.get("maxAttempts", MAX_ATTEMPTS)
    require(type(bound) is int and len(job["attempts"]) < min(bound, MAX_ATTEMPTS),
            "Job attempt limit reached.", 409)
    stop_receipt = job.get("stopRequested")
    require(ctx.admin or not isinstance(stop_receipt, dict) or stop_receipt["actor"] == ctx.user,
            "Stop authority required for retry.", 403)
    prior = reservation_for(ctx, job, attempt)
    require(prior["status"] == "settled" and prior["actual"] <= prior["amount"]
            and attempt.get("effectState") == "none", "Usage and effects require reconciliation.", 409)
    run = scoped(ctx, "A08")
    check_ceiling(ctx, prior["amount"])
    plan = checked_plan(run, job)
    check_programme_budget(run, plan)
    check_pending_usage(run, prior["provider"])
    reason = field(data, "reason", 1000)
    key = programmes.saved_key("attempt", job["id"], len(job["attempts"]) + 1)
    request = {"amount": prior["amount"], "expiresAt": data.get("expiresAt"),
               "windowStart": job["windowStart"], "windowEnd": job["windowEnd"]}
    reserved = programmes.reserve(run, plan, request, programmes.saved_key("reservation", key), job["id"], key)
    queued = {"id": key, "status": "queued", "reservationId": reserved["id"],
              "previousAttemptId": attempt["id"], "reason": reason}
    saved = programmes.replacement(ctx, "job", job, status="queued", worker=None, stopRequested=None,
                                   retryAllowed=False, attempts=[*job["attempts"], queued])
    from v1_allocation import reserve_for_job
    reserve_for_job(ctx, plan, saved, reserved)
    return {"job": saved, "reservation": reserved}


def state_reason(ctx, job, attempt, reservation):
    if job["status"] not in programmes.LIVE_JOBS:
        return None
    if any(job.get(key) for key in STOP_FLAGS):
        return "job-held"
    if not reservation or reservation["status"] != "reserved":
        return "reservation-unavailable"
    if min(job["windowEnd"], reservation["expiresAt"]) <= ctx.now:
        return "window-expired"
    if job["status"] == "queued":
        try:
            checked_plan(Context(ctx.db, ctx.home, ctx.actor, "A08", ctx.domain, ctx.now), job)
        except Problem as error:
            if error.status not in (404, 409):
                raise
            return "plan-authority-changed"
    if job["status"] == "running":
        if attempt.get("leaseExpiresAt", 0) <= ctx.now:
            return "lease-expired-or-unrecorded"
        worker = (ctx.actor if attempt.get("worker") == ctx.user else
                  ctx.get("actor", attempt["worker"], optional=True, global_scope=True))
        if not worker and attempt.get("workerFounder") is True:
            worker = {"id": attempt["worker"], "kind": "human", "founder": True,
                      "controller": attempt["controller"]}
        if not worker:
            return "worker-unavailable"
        try:
            run = worker_grants(ctx, job, worker, reservation)
            checked_plan(run, job)
        except Problem as error:
            if error.status not in (403, 404, 409):
                raise
            return "worker-or-plan-authority-changed"
    return None


def meter(ctx, data, reason):
    job = acquisition(ctx, data.get("id"))
    attempt = job["attempts"][-1]
    require(manages(ctx, job) or (ctx.actor.get("kind") == "service"
            and ctx.actor.get("controller") == plan_controller(ctx, job)),
            "A scoped human or meter service is required.", 403)
    scoped(ctx, "A18")
    require(job["revision"] == programmes.number(data, "revision", minimum=1)
            and attempt["id"] == identifier(data.get("attemptId")), "Job revision or attempt changed.", 409)
    reservation = reservation_for(ctx, job, attempt)
    require(reservation["revision"] == programmes.number(data, "reservationRevision", minimum=1),
            "Reservation revision conflict.", 409)
    require("actual" in data, "Supply actual usage or explicit null.")
    actual = None if data["actual"] is None else programmes.number(data, "actual")
    require(job["status"] not in programmes.LIVE_JOBS, "Stop or complete the attempt before settlement.", 409)
    effect = data.get("effect")
    require("effect" not in data or effect in ("none", "applied", "unknown"), "Invalid effect state.")
    if effect in ("none", "applied"):
        require(manages(ctx, job), "A human manager must confirm effects.", 403)
        require(effect != "none" or (job["status"] != "completed" and not job.get("effectReceipt")
                                     and not job.get("result")),
                "A recorded effect cannot be cleared.", 409)
    previous_effect = attempt.get("effectState")
    require(previous_effect not in ("none", "applied") or effect in (None, previous_effect),
            "A different effect was already confirmed.", 409)
    if reservation["status"] == "settled":
        require(reservation["actual"] == actual, "A different usage receipt already exists.", 409)
    elif reservation["status"] != "uncertain" or actual is not None:
        reservation = programmes.replacement(ctx, "capacityReservation", reservation, actual=actual,
                    status="uncertain" if actual is None else "settled", reconciliationReason=reason,
                    measuredBy=ctx.user, measuredAt=ctx.now)
    if effect is not None and effect != previous_effect:
        job = update_attempt(ctx, job, dict(attempt, effectState=effect, effectReviewedBy=ctx.user,
                                            effectReviewedAt=ctx.now, effectReason=reason))
    from v1_allocation import release_for_reservation
    release_for_reservation(ctx, reservation)
    return {"job": job, "reservation": reservation,
            "overrun": None if actual is None else max(0, actual - reservation["amount"])}


def sweep(ctx, data, reason):
    require(ctx.admin or ctx.actor.get("kind") == "human", "A scoped human must recover jobs.", 403)
    limit = programmes.number(data, "limit", minimum=1) if "limit" in data else 30
    after = programmes.number(data, "cursor") if "cursor" in data else 0
    restart_host = identifier(data["restartHost"]) if "restartHost" in data else None
    require(limit <= 100, "Invalid page.")
    items = []
    last = None
    rows = ctx.scan("job", after=after)
    # Bound work per transaction even if most records are out of scope or already settled.
    for seq, job in rows:
        last = seq
        if job.get("kind") == "acquisition" and manages(ctx, job):
            attempt = job["attempts"][-1]
            reservation = reservation_for(ctx, job, attempt, optional=True)
            block = state_reason(ctx, job, attempt, reservation)
            if restart_host and job["status"] == "running" and attempt.get("hostId") == restart_host:
                block = "worker-restarted"
            if block:
                items.append(dict(stop_attempt(ctx, job, attempt, reason), trigger=block))
            elif (job["status"] not in programmes.LIVE_JOBS and reservation
                  and reservation["status"] == "reserved" and reservation["expiresAt"] <= ctx.now):
                saved = programmes.replacement(ctx, "capacityReservation", reservation,
                            status="uncertain", actual=None, reconciliationReason=reason)
                from v1_allocation import release_for_reservation
                release_for_reservation(ctx, saved)
                items.append({"job": job, "reservation": saved, "trigger": "usage-receipt-missing"})
        limit -= 1
        if limit == 0:
            return {"items": items, "next": last}
    return {"items": items, "next": None}


def recover(ctx, data):
    reason = field(data, "reason", 1000)
    if "id" in data:
        require(not ({"limit", "cursor", "restartHost"} & data.keys()), "A receipt takes no sweep parameters.")
        return meter(ctx, data, reason)
    require(data.keys() <= {"reason", "limit", "cursor", "restartHost"}, "A sweep takes no receipt fields.")
    return sweep(ctx, data, reason)


def due_window(ctx, window, execute):
    require(isinstance(window, dict) and window.keys() <= RUN_FIELDS, "Unexpected run window input.")
    plan = programmes.current(ctx, "plan", window, "planId")
    observe = ctx.op == "W11"
    if observe:
        require(not execute, "Occurrence inspection is read-only.", 403)
        # Evaluate the source policy for the prospective run. This context is
        # used only for the read-only eligibility checks below.
        run = Context(ctx.db, ctx.home, ctx.actor, "A08", ctx.domain, ctx.now)
    else:
        require(ctx.admin or plan["authorController"] == ctx.actor.get("controller")
                or supervision.permits(ctx, {"W12"}) or (supervision.personal_operator(ctx)
                and "W12" in ctx.actor["actions"]), "Plan unavailable.", 404)
        programmes.operator(ctx, plan)
        run = scoped(ctx, "A08")
    run_slot = programmes.slot(plan, window)
    amount = programmes.number(window, "amount", minimum=1)
    expiry = programmes.number(window, "expiresAt", minimum=run_slot["windowStart"] + 1)
    if not observe:
        check_ceiling(ctx, amount)
        check_ceiling(run, amount)
    provider = identifier(window.get("provider", plan["provider"]))
    require(provider == plan["provider"] and amount <= plan["limits"]["perRun"],
            "Window exceeds the approved provider or run limit.", 409)
    require(expiry <= run_slot["windowEnd"], "Reservation expiry exceeds the run window.")
    key = programmes.run_key(run, plan, run_slot)
    job = acquisition(run, key, optional=True)
    view = {"planId": plan["id"], "planRevision": plan["revision"], **run_slot}
    if job:
        reservation = ctx.get("capacityReservation", key)
        try:
            programmes.check_binding(run, reservation, plan, window, run_slot, observe=observe)
        except Problem as error:
            if execute or error.status != 409:
                raise
            return dict(view, state="occurrence-bound")
        if execute:
            return dict(programmes.handle(run, window), replayed=True)
        return dict(view, state="recorded", jobId=key)
    if ctx.now < run_slot["windowStart"] or ctx.now >= min(expiry, run_slot["windowEnd"]):
        require(not execute, "The window is not open.", 409)
        return dict(view, state="future" if ctx.now < run_slot["windowStart"] else "missed",
                    nextReviewAt=run_slot["windowStart"] if ctx.now < run_slot["windowStart"] else None)
    if execute:
        check_programme_budget(run, plan)
        check_pending_usage(run, provider)
        return dict(programmes.handle(run, window), replayed=False)
    try:
        check_programme_budget(run, plan)
        check_pending_usage(run, provider)
        reservation = ctx.get("capacityReservation", key, optional=True)
        if reservation:
            programmes.check_binding(run, reservation, plan, window, run_slot, observe=observe)
            require(reservation["status"] == "reserved", "Reservation unavailable.", 409)
            programmes.approved(run, plan, at=run.now)
            programmes.check_capacity_binding(run, reservation)
            preview = reservation
        else:
            preview = programmes.allocation(run, plan, window, run.now, observe=observe)
    except Problem as error:
        if error.status not in (404, 409):
            raise
        return dict(view, state="blocked", reason=str(error),
                    expectedShortfall=getattr(error, "amount", None))
    return dict(view, state="due", amount=preview["amount"], provider=preview["provider"],
                expiresAt=preview["expiresAt"], expectedShortfall=0)


def due(ctx, data):
    mode = data.get("mode")
    require(mode in ("simulate", "execute"), "Invalid scheduling mode.")
    windows = programmes.sequence(data, "windows")
    if mode == "execute":
        require(len(windows) == 1, "Execute requires exactly one window.")
        return due_window(ctx, windows[0], True)
    items = [due_window(ctx, window, False) for window in windows]
    items.sort(key=lambda item: (item["windowStart"], item["planId"], item["windowEnd"]))
    return {"items": items, "asOf": ctx.now}


def queue_entry(ctx, job):
    attempt = job["attempts"][-1]
    reservation = reservation_for(ctx, job, attempt, optional=True)
    block = state_reason(ctx, job, attempt, reservation)
    if job["status"] == "queued" and block is None:
        # A queued job can remain reserved while its plan is held or capacity changes.
        run = Context(ctx.db, ctx.home, ctx.actor, "A08", ctx.domain, ctx.now)
        try:
            check_run(run, job, reservation)
        except Problem as error:
            if error.status not in (403, 404, 409):
                raise
            block = "plan-authority-or-capacity-changed"
    status = reservation["status"] if reservation else "missing"
    actual = reservation.get("actual") if reservation else None
    amount = reservation.get("amount") if reservation else None
    overrun = max(0, actual - amount) if actual is not None else None
    unresolved = (status in ("uncertain", "missing") or
                  status == "reserved" and (job["status"] not in programmes.LIVE_JOBS
                                            or job["status"] == "running" and block is not None))
    confirmed_total = actual if actual is not None else 0
    reserved_total = amount if status in ("reserved", "uncertain") else 0
    overrun_total = overrun or 0
    unresolved_attempts = [attempt["id"]] if unresolved else []
    for previous in job["attempts"][:-1]:
        prior = reservation_for(ctx, job, previous, optional=True)
        if not prior or prior["status"] != "settled":
            unresolved_attempts.append(previous["id"])
            if prior:
                reserved_total += prior["amount"]
        else:
            confirmed_total += prior["actual"]
            overrun_total += max(0, prior["actual"] - prior["amount"])
    rank = 3
    if unresolved_attempts or overrun_total:
        rank = 0
    elif not block:
        rank = {"queued": 1, "running": 2}.get(job["status"], 3)
    options = []
    if block:
        options.append("recover")
    if unresolved and reservation and job["status"] not in programmes.LIVE_JOBS:
        options.append("reconcile-usage")
    if attempt["status"] in programmes.RETRYABLE_JOBS and effect_state(attempt) == "unknown":
        options.append("reconcile-effects")
    if overrun_total or status == "missing" or set(unresolved_attempts) - {attempt["id"]}:
        options.append("operator-review")
    return (rank, job["windowStart"], job["id"]), {
        "id": job["id"], "revision": job["revision"], "status": job["status"], "planId": job["planId"],
        "planRevision": job["planRevision"], "attemptId": attempt["id"], "worker": attempt.get("worker"),
        "controller": attempt.get("controller"), "assignedWorker": attempt.get("assignedWorker"),
        "hostId": attempt.get("hostId", attempt.get("assignedHost")), "checkpoint": job.get("checkpoint"),
        "heartbeatAt": attempt.get("heartbeatAt"), "leaseExpiresAt": attempt.get("leaseExpiresAt"),
        "windowStart": job["windowStart"], "windowEnd": job["windowEnd"],
        "ageSeconds": max(0, ctx.now - job["windowStart"]), "stop": job.get("stopRequested"), "block": block,
        "usage": {"status": status, "reservedAmount": amount if status in ("reserved", "uncertain") else 0,
                  "confirmed": actual, "overrun": overrun, "reconciliationRequired": bool(unresolved_attempts),
                  "reservationId": reservation["id"] if reservation else None,
                  "reservationRevision": reservation["revision"] if reservation else None,
                  "confirmedTotal": confirmed_total, "reservedTotal": reserved_total,
                  "overrunTotal": overrun_total, "unresolvedAttemptIds": unresolved_attempts},
        "effectState": effect_state(attempt),
        "recoveryOptions": options,
    }


def queue_entries(ctx, plan, status, cursor):
    for _, job in ctx.scan("job", status=status):
        if (job.get("kind") == "acquisition" and (plan is None or job["planId"] == plan)
                and can_view(ctx, job)):
            entry = queue_entry(ctx, job)
            if cursor is None or entry[0] > cursor:
                yield entry


def queue(ctx, data):
    limit = programmes.query_number(data, "limit", 1) if "limit" in data else 30
    require(limit <= 100, "Invalid page.")
    plan = identifier(data["planId"]) if "planId" in data else None
    status = identifier(data["status"]) if "status" in data else None
    require(status is None or status in programmes.LIVE_JOBS | programmes.RETRYABLE_JOBS | {"completed"},
            "Invalid job status.")
    cursor = None
    if "cursor" in data:
        require(isinstance(data["cursor"], str), "Invalid cursor.")
        parts = data["cursor"].split(":", 2)
        require(len(parts) == 3 and parts[0] in ("0", "1", "2", "3"), "Invalid cursor.")
        cursor = (int(parts[0]), programmes.query_number({"start": parts[1]}, "start"), identifier(parts[2]))
    if "id" in data:
        require(data.keys() == {"id"}, "A job lookup takes no queue filters.")
        job = acquisition(ctx, data["id"])
        require(can_view(ctx, job), "Acquisition job unavailable.", 404)
        return {"job": queue_entry(ctx, job)[1]}
    selected = nsmallest(limit + 1, queue_entries(ctx, plan, status, cursor), key=lambda entry: entry[0])
    return {"items": [entry[1] for entry in selected[:limit]],
            "next": ":".join(map(str, selected[limit - 1][0])) if len(selected) > limit else None,
            "asOf": ctx.now}


OPERATIONS = {
    "W01": (due, "mode windows"),
    "W02": (heartbeat, "id revision attemptId hostId"),
    "W03": (handoff, "id revision attemptId action reason workerId hostId"),
    "W04": (recover, "id revision attemptId reservationRevision actual effect reason limit cursor restartHost"),
    "W05": (queue, "id planId status limit cursor"),
}


def handle(ctx, data):
    operation = OPERATIONS.get(ctx.op)
    require(operation is not None, "Unsupported worker operation.", 404)
    handler, fields = operation
    require(isinstance(data, dict) and data.keys() <= set(fields.split()), "Unexpected worker input.")
    return handler(ctx, data)

"""Programme target selection and job-bound reservations for T01 and T02."""
import json

from requests_priority import default_policy, effective_priority
from requests_store import Conflict, NotFound
from storage_path import sqlite_path
from v1_core import Context, Problem, digest, field, identifier, require
from v1_decisions import authorize, controlling, open_review, save_update
from v1_programmes import (LIVE_JOBS, PROTECTED_STATES, approved, capacity, check_capacity_binding, current,
                           debit, number, operator, pause_row, query_number, successors)
from v1_requests import Intake, articles, can_read_catalogue
from requests_resolve import resolve


TIERS = ("rights_review", "recheck", "new")
LOCKED = {"reserved", "running", "reconcile"}
TERMINAL_ATTEMPTS = {"completed", "stopped", "failed", "cancelled"}


class TargetIntake(Intake):
    """Reuse the request store already attached to this transport transaction."""

    def __init__(self, ctx):
        path = sqlite_path(ctx.home / "requests" / "requests.sqlite3")
        attached = {row[1]: row[2] for row in ctx.db.execute("PRAGMA database_list")}
        if "intake" in attached:
            require(attached["intake"] == str(path), "Wrong request store.", 503)
            self.path, self.shared = path, ctx.db
        else:
            super().__init__(ctx)

    def needs(self, target_id):
        # Only current bindings are considered. Private wording stays inside the coverage check.
        with self._transaction() as db:
            return db.execute("""
                SELECT revisions.payload, events.performed_by, events.assessment_id
                FROM intake.bindings AS bindings
                JOIN intake.requests AS requests
                  ON requests.actor = bindings.actor AND requests.id = bindings.request_id
                JOIN intake.revisions AS revisions
                  ON revisions.actor = requests.actor AND revisions.request_id = requests.id
                     AND revisions.number = requests.revision
                LEFT JOIN intake.events AS events ON events.seq = (
                    SELECT seq FROM intake.events
                    WHERE actor = requests.actor AND request_id = requests.id
                      AND revision = requests.revision AND assessment_id IS NOT NULL
                    ORDER BY seq DESC LIMIT 1)
                WHERE bindings.target_id = ?
            """, (target_id,)).fetchall()

    def imported(self, target_id):
        with self._transaction() as db:
            return db.execute(
                "SELECT 1 FROM intake.import_items WHERE target_id = ? LIMIT 1", (target_id,)
            ).fetchone() is not None


def transaction(ctx):
    require(ctx.db.in_transaction, "Allocation requires the transport transaction.", 503)


def target_store(ctx):
    try:
        return TargetIntake(ctx)
    except Conflict as error:
        raise Problem(409, str(error)) from None


def attachment_map(plan):
    return {item["id"]: item for item in plan.get("targetAttachments", [])}


def priority(ctx, work, policy):
    row = ctx.get("priority", work["id"], optional=True) or {
        "revision": 1, "tier": "new", "classes": ["requests"],
    }
    return row, effective_priority(row, policy, now=ctx.now)


def lock_state(ctx, lock):
    status = lock["status"]
    if status == "released" and lock["domain"] == ctx.domain:
        # Older versions could release a lock on usage alone.
        link = ctx.get("targetReservation", lock["reservationId"])
        job = ctx.get("job", link["jobId"], optional=True)
        status = effect_disposition(job, link, link["actual"])
    return status


def cross_format_locks(ctx):
    """Index competing allocations once per scheduling operation, including detached needs."""
    groups = {}
    rows = ctx.db.execute("""
        SELECT records.content, targets.dimensions
          FROM records JOIN intake.targets ON targets.id = records.id
         WHERE records.kind = 'targetAllocation' AND records.domain = ?
           AND records.status IN ('reserved', 'running', 'reconcile', 'released')
    """, (ctx.domain,))
    for raw, dimensions in rows:
        lock, dims = json.loads(raw), json.loads(dimensions)
        if lock_state(ctx, lock) in LOCKED:
            scope = (dims["identity"], dims["language"], "question" in dims["qualifiers"])
            groups.setdefault(scope, []).append((lock["reservationId"], dims))
    return groups


def competing_lock(ctx, dims, own_lock):
    if not hasattr(ctx, "_coverage_locks"):
        ctx._coverage_locks = cross_format_locks(ctx)
    legacy = "question" in dims["qualifiers"]
    for reservation, other in ctx._coverage_locks.get((dims["identity"], dims["language"], not legacy), []):
        if reservation == own_lock:
            continue
        old, current = (dims, other) if legacy else (other, dims)
        if old["accessScope"] != current["accessScope"] or old["period"] != current["period"]:
            continue
        if old["intendedUse"] != (current["intendedUse"] or digest(None)):
            continue
        # Historic qualifiers cannot always distinguish two properties. Hold
        # uncertain matches only until the outstanding effect is reconciled.
        return True
    return False


def target_reasons(ctx, work, attachment, row, assessment, *, own_lock=None):
    reasons = list(assessment["constraints"])
    if work["dimensions"]["identity"].startswith("provisional:"):
        reasons.append("subject_qualification_required")
    elif competing_lock(ctx, work["dimensions"], own_lock):
        reasons.append("legacy_target_pending")
    if not work["active"]:
        reasons.append("need_inactive")
    if attachment and digest(work["dimensions"]) != attachment["identityDigest"]:
        reasons.append("target_identity_changed")
    if row.get("status", "queued") != "queued":
        reasons.append("target_not_queued")
    if row.get("dueAt") is not None and row["dueAt"] > ctx.now:
        reasons.append("not_due")
    lock = ctx.get("targetAllocation", work["id"], optional=True, global_scope=True)
    if lock and lock["reservationId"] != own_lock:
        status = lock_state(ctx, lock)
        if status in LOCKED:
            pending = status == "reconcile" or lock.get("expiresAt", ctx.now + 1) <= ctx.now
            reasons.append("target_awaiting_reconciliation" if pending else "target_reserved")
        elif status == "completed" and lock["targetRevision"] == row["revision"]:
            reasons.append("target_completed_at_revision")
    return reasons


def target(store, ctx, key):
    try:
        work = store.show_target(key)
    except NotFound:
        raise Problem(404, "Target unavailable.") from None
    require(work["dimensions"]["accessScope"] == ctx.domain, "Target unavailable.", 404)
    return work


def prepare(ctx, data):
    plan = current(ctx, "plan", data)
    operator(ctx, plan)
    require(plan["status"] == "pending" and not controlling(ctx, "plan", plan)
            and not plan.get("protected"), "An undecided, unprotected pending plan is required.", 409)
    require(not any(successors(ctx, plan)), "Plan already has a successor.", 409)
    entries = data.get("targets")
    require(isinstance(entries, list) and len(entries) <= 100, "Invalid target attachments.")
    reason = field(data, "reason")
    store = target_store(ctx) if entries else None
    attachments = {}
    for entry in entries:
        require(isinstance(entry, dict) and entry.keys() == {"id", "revision", "amount"},
                "Specify the target ID, revision and amount.")
        key = identifier(entry["id"])
        require(key not in attachments, "Duplicate target attachment.")
        work = target(store, ctx, key)
        row = ctx.get("priority", key, optional=True)
        require(work["active"] and (row["revision"] if row else 1) == number(entry, "revision", minimum=1),
                "Target revision or need changed.", 409)
        amount = number(entry, "amount", minimum=1)
        require(amount <= min(plan["limits"]["perRun"], plan["limits"]["budget"]),
                "Target amount exceeds plan limits.", 409)
        attachments[key] = {"id": key, "revision": entry["revision"], "amount": amount,
                            "identityDigest": digest(work["dimensions"])}
    proposed = [attachments[key] for key in sorted(attachments)]
    require(proposed != plan.get("targetAttachments", []), "Target attachments have not changed.", 409)
    updated = save_update(ctx, "plan", plan, targetAttachments=proposed, targetAttachmentReason=reason,
                          authorController=identifier(ctx.actor.get("controller")))
    return {"plan": updated, "review": open_review(ctx, "plan", updated)}


def programme_plan(ctx, data):
    programme = identifier(data.get("programmeId"))
    if "planId" in data:
        plan = ctx.get("plan", data["planId"])
        require(plan["programmeId"] == programme, "Plan unavailable for this programme.", 404)
        return plan
    plans = [row for _, row in ctx.scan("plan") if row["programmeId"] == programme]
    require(plans, "Programme unavailable.", 404)
    active = [p for p in plans if p["status"] in {"approved", "pending", *PROTECTED_STATES}]
    parents = {p.get("previousPlanId") for p in active}
    heads = [p for p in active if p["id"] not in parents]
    if not heads:
        return ctx.get("plan", programme)
    require(len(heads) == 1, "Specify a plan for this programme.", 409)
    return heads[0]


def class_balance(ctx, plan, policy, view):
    """Use the tightest current provider window and its single-unit charges."""
    windows = view["windows"]
    if view["unknown"] or not windows:
        return None, dict.fromkeys(policy["shares"], 0)
    window = min(windows, key=lambda item: (item["available"], item["id"]))
    amount = window["available"] + sum(window[key] for key in ("reserved", "consumed", "uncertain"))
    deficits = {key: share * amount for key, share in policy["shares"].items()}
    for _, link in ctx.scan("targetReservation"):
        if link["provider"] == plan["provider"] and window["id"] in link["windowIds"]:
            charge = link["actual"] if link["actual"] is not None else link["amount"]
            deficits[link["payingClass"]] -= 100 * charge
    return window["id"], deficits


def ranked(ctx, work, attachment, policy, deficits, *, own_lock=None):
    row, assessment = priority(ctx, work, policy)
    reasons = target_reasons(ctx, work, attachment, row, assessment, own_lock=own_lock)
    tier = row["tier"]
    classes = row["classes"]
    require(tier in TIERS and classes and all(key in deficits for key in classes),
            "Target scheduling policy is invalid.", 409)
    payer = min(classes, key=lambda key: (-deficits[key], key))
    score = assessment["effectivePriority"]
    due = row.get("dueAt")
    created = row.get("createdAt")
    order = {"tier": tier, "payingClass": payer, "deficitHundredths": deficits[payer],
             "effectivePriority": score, "dueAt": due, "createdAt": created}
    rank = (TIERS.index(tier), -deficits[payer], -score if score is not None else 1,
            due if due is not None else 2**63, created if created is not None else 2**63, work["id"])
    return rank, dict(work, revision=row["revision"], assessment=assessment, order=order,
                      amount=attachment["amount"] if attachment else None, blockers=reasons)


def plan_blockers(ctx, plan):
    if plan["status"] != "approved":
        pause = pause_row(ctx, plan)
        reasons = ["plan_not_approved"]
        if pause and pause["status"] == "paused":
            reasons.append("programme_paused")
        if ctx.now >= plan["deadline"]:
            reasons.append("plan_deadline_expired")
        return reasons
    try:
        execution = Context(ctx.db, ctx.home, ctx.actor, "A08", ctx.domain, ctx.now)
        approved(execution, plan, at=ctx.now)
        require(controlling(ctx, "plan", plan) == plan["decisionId"], "Plan decision changed.", 409)
    except Problem as error:
        return [str(error)]
    return []


def queue(ctx, data):
    plan = programme_plan(ctx, data)
    limit = query_number(data, "limit", minimum=1) if "limit" in data else 30
    require(limit <= 100, "Invalid limit.")
    requested = data.get("cursor")
    if requested is not None:
        identifier(requested)
    store = target_store(ctx)
    policy = default_policy()
    attachments = attachment_map(plan)
    view = capacity(ctx, plan["provider"], ctx.now)
    window, deficits = class_balance(ctx, plan, policy, view)
    common = plan_blockers(ctx, plan)
    if view["unknown"]:
        common.append("capacity_unknown")
    if view["unresolved"]:
        common.append("capacity_reconciliation_required")
    budget = plan["limits"]["budget"] - sum(
        debit(row) for _, row in ctx.scan("capacityReservation")
        if row["programmeId"] == plan["programmeId"])
    candidates = []
    after = None
    while True:
        page = store.list_targets(active=None if attachments else True, cursor=after, limit=100)
        for work in page["targets"]:
            key = work["id"]
            if work["dimensions"]["accessScope"] != ctx.domain or (not work["active"] and key not in attachments):
                continue
            attachment = attachments.get(key)
            rank, item = ranked(ctx, work, attachment, policy, deficits)
            if not attachment:
                item["blockers"].append("target_not_attached")
            else:
                amount = item["amount"]
                if budget < amount:
                    item["blockers"].append("programme_budget_insufficient")
                if view["available"] is not None and view["available"] < amount:
                    item["blockers"].append("capacity_insufficient")
            item["blockers"].extend(common)
            item["eligible"] = not item["blockers"]
            candidates.append(((not item["eligible"], not bool(attachment), *rank), item))
        after = page["nextCursor"]
        if not after:
            break
    ordered = [item for _, item in sorted(candidates)]
    # Include live ranking inputs in the token so a change cannot silently skip entries.
    snapshot = digest([plan["id"], plan["revision"], window,
                       [[item["id"], item["revision"], item["order"], item["blockers"]] for item in ordered]])
    offset = 0
    if requested is not None:
        token, separator, position = requested.partition(":")
        require(separator and position.isascii() and position.isdecimal()
                and len(position) <= 16, "Invalid queue cursor.")
        require(token == snapshot and 0 < int(position) < len(ordered), "Queue changed. Restart paging.", 409)
        offset = int(position)
    end = offset + limit
    return {"programmeId": plan["programmeId"], "planId": plan["id"], "planRevision": plan["revision"],
            "policy": policy["version"], "capacityWindow": window,
            "items": ordered[offset:end], "next": f"{snapshot}:{end}" if end < len(ordered) else None}


def stored_binding(ctx, reservation, job):
    """Validate the adapter's records against persistent identity and current revisions."""
    stored = ctx.get("capacityReservation", reservation["id"])
    require(stored == reservation, "Capacity reservation changed.", 409)
    saved_job = ctx.get("job", reservation["jobId"], optional=True)
    require(saved_job == job, "Acquisition job changed.", 409)
    if job is not None:
        attempt = next((a for a in job["attempts"] if a["id"] == reservation["attemptId"]), None)
        require(job["kind"] == "acquisition" and attempt
                and all(job[key] == reservation[key] for key in ("planId", "planRevision", "programmeId",
                                                                "provider", "windowStart", "windowEnd"))
                and attempt["reservationId"] == reservation["id"],
                "Attempt and capacity reservation do not match.", 409)


def current_plan(ctx, job, plan=None):
    row = ctx.get("plan", job["planId"])
    require(row["revision"] == job["planRevision"] and row["programmeId"] == job["programmeId"]
            and (plan is None or row == plan), "Approved plan revision changed.", 409)
    approved(ctx, row, at=ctx.now)
    require(controlling(ctx, "plan", row) == row["decisionId"], "Plan decision changed.", 409)
    return row


def verify_link(ctx, link, reservation):
    require(all(link[key] == reservation[key] for key in (
        "jobId", "attemptId", "planId", "planRevision", "programmeId", "provider", "expiresAt",
        "amount", "windowIds")), "Target reservation binding changed.", 409)
    return ctx.get("targetAllocation", link["targetId"], optional=True, global_scope=True)


def live_capacity(ctx, reservation):
    require(reservation["status"] == "reserved" and reservation["expiresAt"] > ctx.now
            and reservation["windowStart"] <= ctx.now < reservation["windowEnd"],
            "A live capacity reservation is required.", 409)
    actor_expiry = ctx.actor.get("expires")
    require(actor_expiry is None or ctx.now < actor_expiry, "Actor authority expired.", 403)
    check_capacity_binding(ctx, reservation)


def credited_programmes(ctx, target_id, identity):
    plans = [row for _, row in ctx.scan("plan")]
    superseded = {plan.get("previousPlanId") for plan in plans
                  if plan["status"] in {"approved", *PROTECTED_STATES}}
    programmes = set()
    for plan in plans:
        if plan["status"] != "approved" or plan["id"] in superseded:
            continue
        attachment = attachment_map(plan).get(target_id)
        if (attachment and attachment["identityDigest"] == identity and plan.get("decisionId")
                and controlling(ctx, "plan", plan) == plan["decisionId"]):
            programmes.add(plan["programmeId"])
    return sorted(programmes)


def reserve_for_job(ctx, plan, job, reservation):
    """Bind the highest-ranked eligible target after A08 or O17 queues the attempt."""
    if not plan.get("targetAttachments"):
        return None
    transaction(ctx)
    authorize(ctx, ctx.op)
    require(ctx.op in {"A08", "O17"}, "Job creation authority required.", 403)
    operator(ctx, job)
    stored_binding(ctx, reservation, job)
    prior = ctx.get("targetReservation", reservation["id"], optional=True)
    if prior:
        verify_link(ctx, prior, reservation)
        return prior
    require(job["status"] == "queued" and job["attempts"][-1]["id"] == reservation["attemptId"]
            and job["attempts"][-1]["status"] == "queued", "A current queued attempt is required.", 409)
    plan = current_plan(ctx, job, plan)
    live_capacity(ctx, reservation)
    view = capacity(ctx, reservation["provider"], ctx.now)
    store = target_store(ctx)
    policy = default_policy()
    window, deficits = class_balance(ctx, plan, policy, view)
    options = []
    retry_target = None
    if len(job["attempts"]) > 1:
        previous = ctx.get("targetReservation", job["attempts"][-2]["reservationId"])
        require(previous["jobId"] == job["id"] and previous["status"] == "released",
                "The previous target attempt must be released before retry.", 409)
        retry_target = previous["targetId"]
    for attachment in plan["targetAttachments"]:
        if retry_target and attachment["id"] != retry_target:
            continue
        if attachment["amount"] != reservation["amount"]:
            continue
        work = target(store, ctx, attachment["id"])
        rank, item = ranked(ctx, work, attachment, policy, deficits)
        priority_row = ctx.get("priority", work["id"], optional=True) or {}
        ends = min(value for value in (plan["deadline"], priority_row.get("deadline"),
                                      priority_row.get("authorityExpiresAt")) if value is not None)
        if not item["blockers"] and reservation["expiresAt"] <= ends:
            options.append((rank, item, attachment))
    require(options, "No attached target is eligible for this reservation amount and term.", 409)
    _, item, attachment = min(options)
    key = item["id"]
    existing = ctx.get("targetAllocation", key, optional=True, global_scope=True)
    require(existing is None or existing["domain"] == ctx.domain, "Target unavailable.", 404)
    link = ctx.save("targetReservation", reservation["id"], {
        **{key: reservation[key] for key in ("jobId", "attemptId", "planId", "planRevision", "programmeId",
                                             "provider", "amount", "windowIds", "expiresAt")},
        "status": "reserved", "targetId": key, "targetRevision": item["revision"],
        "identityDigest": attachment["identityDigest"], "actual": None, "selection": item["order"],
        "payingClass": item["order"]["payingClass"], "rankingWindow": window, "policy": policy["version"],
        "creditedProgrammes": credited_programmes(ctx, key, attachment["identityDigest"]),
        "priorityBasis": item["assessment"]["basis"],
        "assessmentId": item["assessment"]["assessmentId"],
        "nextEvaluationAt": item["assessment"]["nextEvaluationAt"],
    })
    ctx.save("targetAllocation", key, {"status": "reserved", "reservationId": link["id"],
                                     "targetRevision": item["revision"], "expiresAt": reservation["expiresAt"]},
             existing["revision"] if existing else 0)
    return link


def recheck_need(ctx, store, work):
    """Rerun current automatic coverage without returning any request content."""
    from v1_requests import automatic_target

    key = work["id"]
    dims = work["dimensions"]
    require(not dims["identity"].startswith("provisional:"),
            "Identify and qualify the provisional subject before starting research.", 409)
    if store.imported(key):
        return
    needs = store.target_assessments(key)
    require(needs, "The target has no current need.", 409)
    automatic = []
    for raw, receipt, performer, assessment_id in needs:
        parts = [part for part in json.loads(receipt)["parts"] if part.get("targetId") == key]
        legacy = performer == "coverage" and assessment_id.startswith("coverage-")
        # Explicit qualification still authorizes a manually bound target.
        if not legacy and any(not part.get("automatic") for part in parts):
            return
        if parts:
            automatic.append(json.loads(raw))
    require(can_read_catalogue(ctx),
            "Current coverage requires reading authority.", 403)
    read = Context(ctx.db, ctx.home, ctx.actor, "R02", ctx.domain, ctx.now)
    read.public = getattr(ctx, "public", False)
    by_locale = {}
    legacy_dimensions = "question" in dims["qualifiers"]
    for body in automatic:
        locale = body.get("locale", "fr")
        if locale not in by_locale:
            by_locale[locale] = articles(read, locale)
        result = resolve(body, by_locale[locale], legacy_parts=legacy_dimensions)
        verification_parts = {gap["part"] for gap in result["gaps"] if gap["kind"] == "verification"}
        for gap in result["gaps"]:
            if legacy_dimensions:
                if (result["status"] != "ambiguous" and gap.get("subjectId") == dims["identity"]
                        and gap["kind"] == dims["predicate"]
                        and {"question": digest([gap["query"], body.get("context", {})])} == dims["qualifiers"]
                        and locale == dims["language"] and dims["period"] is None
                        and digest(body.get("intendedUse")) == dims["intendedUse"]):
                    return
            elif automatic_target(ctx.domain, body, gap, gap["part"] in verification_parts) == dims:
                return
    raise Problem(409, "Current coverage no longer confirms this target; reassessment is required.")


def claim_for_job(ctx, job, reservation):
    """Call before the trusted A27/A08 claim, committing both transitions together."""
    key = reservation["id"]
    link = ctx.get("targetReservation", key, optional=True)
    historical_plan = ctx.get("plan", job["planId"], job["planRevision"])
    if not link and not historical_plan.get("targetAttachments"):
        return None
    transaction(ctx)
    authorize(ctx, ctx.op)
    authorize(ctx, "A08")
    require(ctx.op in {"A27", "A08"} and (ctx.admin or ctx.actor.get("kind") == "service"),
            "A scoped worker is required.", 403)
    stored_binding(ctx, reservation, job)
    require(link and job["status"] == "queued" and job["attempts"][-1]["id"] == reservation["attemptId"]
            and job["attempts"][-1]["status"] == "queued", "A current queued target binding is required.", 409)
    lock = verify_link(ctx, link, reservation)
    require(link["status"] == "reserved" and lock and lock["reservationId"] == key
            and lock["status"] == "reserved", "Target lease is not available.", 409)
    plan = current_plan(ctx, job)
    live_capacity(ctx, reservation)
    if not ctx.admin and ctx.op == "A08":
        require(type(ctx.actor.get("ceiling")) is int and reservation["amount"] <= ctx.actor["ceiling"],
                "Run amount exceeds the worker ceiling.", 403)
    attachment = attachment_map(plan).get(link["targetId"])
    require(attachment and attachment["identityDigest"] == link["identityDigest"]
            and attachment["amount"] == link["amount"], "Approved target attachment changed.", 409)
    store = target_store(ctx)
    work = target(store, ctx, link["targetId"])
    row, assessment = priority(ctx, work, default_policy())
    reasons = target_reasons(ctx, work, attachment, row, assessment, own_lock=key)
    require(not reasons, "Target blocked: " + ", ".join(reasons), 409)
    require(all(row.get(key) is None or reservation["expiresAt"] <= row[key]
                for key in ("deadline", "authorityExpiresAt")), "Target authority term changed.", 409)
    recheck_need(ctx, store, work)
    save_update(ctx, "targetAllocation", lock, status="running")
    running = save_update(ctx, "targetReservation", link, status="running", worker=ctx.user,
                          recheckedAt=ctx.now, claimTargetRevision=row["revision"])
    return dict(running, target=work)


def bound_attempt(job, link):
    return next((item for item in job["attempts"] if item["id"] == link["attemptId"]), None) if job else None


def effect_disposition(job, link, actual):
    attempt = bound_attempt(job, link) or {}
    if attempt.get("status") == "completed" or attempt.get("effectState") == "applied":
        return "completed"
    if attempt.get("effectState") == "none":
        return "released"
    # A legacy cancellation can retain an unclaimed queued attempt.
    if (actual == 0 and "worker" not in link and not attempt.get("worker")
            and (job is None or attempt.get("status") == "queued")
            and attempt.get("effectState") is None):
        return "released"
    return "reconcile"


def release_for_reservation(ctx, reservation):
    """Reconcile the target only once usage and effects have both been resolved."""
    transaction(ctx)
    link = ctx.get("targetReservation", reservation["id"], optional=True)
    if not link:
        return None
    job = ctx.get("job", reservation["jobId"], optional=True)
    stored_binding(ctx, reservation, job)
    lock = verify_link(ctx, link, reservation)
    if link["status"] in {"released", "completed"}:
        require(reservation["status"] == "settled" and reservation["actual"] == link["actual"],
                "Conflicting settlement for target reservation.", 409)
        if (link["status"] == "completed" or not lock or lock["reservationId"] != link["id"]
                or effect_disposition(job, link, reservation["actual"]) == "released"):
            return link
    require(lock and lock["reservationId"] == link["id"] and lock["status"] == link["status"],
            "Target lease is inconsistent.", 409)
    require(reservation["status"] in {"reserved", "uncertain", "settled"},
            "Unknown capacity reservation state.", 409)
    if reservation["status"] == "reserved" and reservation["expiresAt"] > ctx.now:
        return link
    if reservation["status"] != "settled":
        if link["status"] == "reconcile":
            return link
        save_update(ctx, "targetAllocation", lock, status="reconcile")
        return save_update(ctx, "targetReservation", link, status="reconcile")
    actual = reservation["actual"]
    attempt = bound_attempt(job, link)
    ended = attempt and attempt["status"] in TERMINAL_ATTEMPTS and (
        job["attempts"][-1]["id"] != link["attemptId"] or job["status"] not in LIVE_JOBS)
    # O16 can stop a queued job without rewriting its never-claimed attempt.
    stopped_before_claim = (attempt and attempt["status"] == "queued" and job["status"] == "stopped"
                            and job["attempts"][-1]["id"] == link["attemptId"]
                            and "worker" not in link and actual == 0)
    cancelled = job is None and actual == 0 and "worker" not in link
    require(type(actual) is int and actual >= 0 and (ended or stopped_before_claim or cancelled),
        "Target release requires a certainly ended attempt and known usage.", 409)
    status = effect_disposition(job, link, actual)
    if status == "reconcile":
        if lock["status"] != status:
            save_update(ctx, "targetAllocation", lock, status=status)
        if link["status"] == status and link["actual"] == actual:
            return link
        return save_update(ctx, "targetReservation", link, status=status, actual=actual,
                           capacityRevision=reservation["revision"])
    save_update(ctx, "targetAllocation", lock, status=status,
                targetRevision=link.get("claimTargetRevision", link["targetRevision"]))
    credit = sorted(set(link["creditedProgrammes"]) | set(
        credited_programmes(ctx, link["targetId"], link["identityDigest"])))
    return save_update(ctx, "targetReservation", link, status=status, actual=actual, settledAt=ctx.now,
                       capacityRevision=reservation["revision"], creditedProgrammes=credit)


def reconcile_targets(ctx):
    """Run after W04 reconciles capacity and job state, in the same domain transaction."""
    transaction(ctx)
    results = []
    for _, link in ctx.scan("targetReservation"):
        if link["status"] not in LOCKED:
            continue
        reservation = ctx.get("capacityReservation", link["id"], optional=True)
        if reservation is None:
            results.append({"id": link["id"], "status": "reconcile", "reason": "capacity_receipt_missing"})
            continue
        row = release_for_reservation(ctx, reservation)
        results.append({"id": link["id"], "status": row["status"]})
    return results


def handle(ctx, data):
    transaction(ctx)
    require(isinstance(data, dict), "A JSON object is required.")
    if ctx.op == "T01":
        authorize(ctx, "T01")
        require(data.keys() <= {"programmeId", "planId", "limit", "cursor"}, "Unexpected queue input.")
        return queue(ctx, data)
    if ctx.op == "T02":
        authorize(ctx, "T02")
        require(data.keys() <= {"id", "revision", "targets", "reason"}, "Unexpected attachment input.")
        return prepare(ctx, data)
    raise Problem(404, "Unsupported target allocation operation.")

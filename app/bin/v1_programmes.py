"""Transactional acquisition plans, results, import staging and capacity."""
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from live_provider import LIVE
from v1_core import Problem, digest, field, identifier, new_id, require
import v1_supervision as supervision


LIVE_JOBS = {"queued", "running"}
RETRYABLE_JOBS = {"stopped", "failed"}
PROTECTED_STATES = {"hold", "excluded"}
METADATA = {"id", "owner", "domain", "revision", "updated"}
MAX_INT = 2**53 - 1


class CapacityShortfall(Problem):
    def __init__(self, message, amount):
        super().__init__(409, message)
        self.amount = amount


def number(data, key, *, minimum=0):
    value = data.get(key)
    require(type(value) is int and minimum <= value <= MAX_INT, f"Invalid {key}.")
    return value


def sequence(data, key, maximum=100):
    value = data.get(key)
    require(isinstance(value, list) and len(value) <= maximum, f"Invalid {key}.")
    return value


def names(data, key):
    values = [identifier(item) for item in sequence(data, key)]
    require(len(set(values)) == len(values), f"Duplicate {key}.")
    return values


def replacement(ctx, kind, row, **fields):
    payload = {key: value for key, value in row.items() if key not in METADATA}
    return ctx.save(kind, row["id"], dict(payload, **fields), row["revision"])


def current(ctx, kind, data, key="id", revision="revision"):
    row = ctx.get(kind, data.get(key))
    require(row["revision"] == number(data, revision, minimum=1), "Revision conflict.", 409)
    return row


def saved_key(prefix, *parts):
    return prefix + "-" + digest(parts)


def operator(ctx, row):
    if supervision.is_supervisor(ctx.actor):
        require(supervision.permits(ctx, supervision.CONTROL_ACTIONS),
                "A scoped supervisor action is required.", 403)
        return
    require(ctx.admin or ctx.actor.get("kind") == "human" or row["owner"] == ctx.user
            or row.get("programmeCreator") == ctx.user,
            "Operation requires the programme creator, owner or a scoped human operator.", 403)


def controller(ctx):
    return identifier(ctx.actor.get("controller"))


def evidence_rows(ctx, ids, *, available=False, right="cite"):
    rows = [ctx.get("evidence", item) for item in ids]
    if available:
        for row in rows:
            require(row.get("authenticated") is True
                    and row.get("status") not in {"withdrawn", "revoked", "hold", "excluded", "declined"}
                    and isinstance(row.get("rights"), dict) and row["rights"].get(right) is True
                    and (row.get("expires", {}).get(right) is None or row["expires"][right] > ctx.now),
                    "Current evidence or use rights unavailable.", 409)
    return rows


def claims(ctx, data):
    from v1_drafts import claim_fields
    result = []
    for item in sequence(data, "claims"):
        require(isinstance(item, dict), "Invalid claim.")
        refs = names(item, "evidence")
        require(refs, "A claim needs evidence.")
        evidence_rows(ctx, refs)
        result.append({"id": identifier(item.get("id")), "text": field(item, "text"), "evidence": refs,
                       **claim_fields(item)})
    require(len({item["id"] for item in result}) == len(result), "Duplicate claim ID.")
    return result


def reviewed(ctx, kind, key, payload, *, author_controller=None):
    from v1_decisions import open_review

    row = ctx.save(kind, key, dict(payload, status="pending",
                                 authorController=author_controller or controller(ctx)))
    return {kind: row, "review": open_review(ctx, kind, row)}


CAMPAIGN_ROLES = ("author", "reviewer", "validator")


def campaign_plan(plan):
    return plan.get("execution") == "codex" and all(
        plan.get("roleRevisions", {}).get(role) for role in CAMPAIGN_ROLES)


def minimum_amount(plan):
    """Only explicit assessed compositions use automatic decisions after one author."""
    from v1_note_composition import enabled
    if enabled(plan):
        return 1
    return len(CAMPAIGN_ROLES) if campaign_plan(plan) else 1


def plan_fields(ctx, data, *, frozen_roles=None):
    sources = names(data, "sources")
    evidence_rows(ctx, sources)
    time_zone = field(data, "timeZone", 100)
    try:
        require(not time_zone.startswith(("/", ".")) and ".." not in time_zone.split("/")
                and all(part and part.isascii() and all(c.isalnum() or c in "_+-" for c in part)
                        for part in time_zone.split("/")), "Invalid timeZone.")
        ZoneInfo(time_zone)
    except (ValueError, ZoneInfoNotFoundError):
        raise Problem(400, "Invalid timeZone.") from None
    limits = data.get("limits")
    require(isinstance(limits, dict), "Invalid limits.")
    budget = number(limits, "budget", minimum=1)
    per_run = number(limits, "perRun", minimum=1)
    require(per_run <= budget, "Run limit exceeds programme budget.")
    recurrence = data.get("recurrence")
    require(recurrence in ("once", "daily", "weekly"), "Invalid recurrence.")
    deadline = number(data, "deadline", minimum=1)
    require(deadline > ctx.now, "Plan deadline has passed.", 409)
    roles = data.get("roleRevisions", {})
    require(isinstance(roles, dict) and len(roles) <= 25, "Invalid roleRevisions.")
    revisions = {identifier(role): number(roles, role, minimum=1) for role in roles}
    source_policy = data.get("sourcePolicy")
    if source_policy is not None:
        source_policy = identifier(source_policy)
    from v1_roles import freeze_role_run
    overrides = data.get("roleOverrides", {})
    mode = data.get("execution","manual")
    require(mode in ("synthetic","fixture","codex","manual"), "Invalid execution mode.")
    if mode == "codex":
        require(revisions.get("author") and source_policy and data["provider"] in LIVE,
                "A live plan needs an explicit role revision, provider and policy.")
    elif mode != "manual":
        require(data.get("provider") == "synthetic", "A test plan needs the synthetic provider.")
    frozen = frozen_roles if frozen_roles is not None else freeze_role_run(
        ctx, overrides, source_policy=source_policy, revisions=revisions)
    payload = {"topic": field(data, "topic"), "scope": field(data, "scope"), "sources": sources,
            "roleOverrides": overrides, "roleRun": frozen, "execution":mode,
            "recurrence": recurrence, "timeZone": time_zone, "deadline": deadline,
            "provider": identifier(data.get("provider")), "sourcePolicy": source_policy,
            "roleRevisions": revisions, "limits": {"budget": budget, "perRun": per_run},
            "claims": claims(ctx, {"claims": data.get("claims", [])})}
    if "enrich" in data:
        target = data["enrich"]
        require(campaign_plan(payload) and recurrence == "once" and data.get("questions") and isinstance(target, dict)
                and target.keys() == {"id", "revision"}, "Enrichment requires questions and an exact one-off target.")
        payload["enrich"] = dict(id=identifier(target["id"]), revision=number(target, "revision", minimum=1))
    if data.get("questions") is not None:
        from v1_coverage import questions
        require(campaign_plan(payload), "Coverage requires a commissioned campaign.")
        payload["questions"] = questions(data["questions"])
    require(per_run >= minimum_amount(payload), "Reserve all commissioned turns.")
    if data.get("schedule") is not None:
        from v1_occurrences import schedule_fields
        payload["schedule"] = schedule_fields(payload, data["schedule"])
    return payload


def create_plan(ctx, data):
    key = new_id("plan")
    return reviewed(ctx, "plan", key, dict(plan_fields(ctx, data), programmeId=key))


def successors(ctx, row):
    return (plan for _, plan in ctx.scan("plan")
            if plan.get("previousPlanId") == row["id"])


def revise_plan(ctx, data):
    row = current(ctx, "plan", data)
    operator(ctx, row)
    require(row.get("status") not in PROTECTED_STATES, "Plan is protected by a decision.", 409)
    require(not any(plan["status"] in {"pending", "approved", *PROTECTED_STATES}
                    for plan in successors(ctx, row)), "An active successor already exists.", 409)
    changes = data.get("changes")
    editable = {"topic", "questions", "scope", "sources", "recurrence", "timeZone", "deadline",
                "provider", "limits", "claims", "sourcePolicy", "roleRevisions", "roleOverrides", "execution", "schedule"}
    require(isinstance(changes, dict) and changes and changes.keys() <= editable, "Invalid changes.")
    shared = supervision.permits(ctx, {"A04"})
    creator = row.get("programmeCreator")
    operational = (shared or ((ctx.admin or ctx.actor.get("kind") == "human")
                   and row["status"] in ("pending", "approved") and changes.keys() <= supervision.PLAN_CHANGES))
    if operational:
        original = current_approval(ctx, row) if shared or row["status"] == "approved" else row
        creator = original.get("programmeCreator", original["owner"])
        require(changes.keys() <= supervision.PLAN_CHANGES,
                "Supervisors may revise scheduling and budget fields.", 403)
    # An approved correction cannot silently turn into a creation or edit another identity.
    if row.get("enrich"):
        require(changes.get("topic", row["topic"]) == row["topic"], "Use a new plan for another title.")
    payload = plan_fields(ctx, dict(row, **changes), frozen_roles=row.get("roleRun") if operational else None)
    if creator:
        payload["programmeCreator"] = creator
    if row.get("targetAttachments"):
        payload.update(targetAttachments=row["targetAttachments"], targetAttachmentReason=row["targetAttachmentReason"])
    require(any(payload.get(key) != row.get(key) for key in changes), "Plan changes have no effect.", 409)
    reason = field(data, "reason")
    impact = sorted(key for key in payload.keys() | changes.keys() if row.get(key) != payload.get(key))
    result = reviewed(ctx, "plan", new_id("plan"),
                      dict(payload, programmeId=row["programmeId"], previousPlanId=row["id"],
                           previousPlanRevision=row["revision"], reason=reason),
                      author_controller=row["authorController"] if "programmeCreator" in payload else None)
    if shared:
        result = {"plan": supervision.plan_view(result["plan"]),
                  "review": supervision.fields(result["review"], "id", "status", "revision")}
        impact = sorted(key for key in supervision.PLAN_CHANGES if key in impact)
    return dict(result, changed=impact)


def list_plans(ctx, data):
    due = query_number(data, "dueBefore") if "dueBefore" in data else None
    owner = identifier(data["owner"]) if "owner" in data else None
    shared = supervision.permits(ctx, {"A02"})
    result = page(ctx, "plan", data, visible=lambda row: (
        (due is None or row["deadline"] <= due)
        and ("topic" not in data or data["topic"] == row["topic"])
        and (not shared or owner is None or owner == row.get("programmeCreator", row["owner"]))),
        owner=None if shared else owner,
        status=identifier(data["status"]) if "status" in data else None)
    if shared:
        result["items"] = [supervision.plan_view(row) for row in result["items"]]
    if ctx.domain == "general" and (ctx.admin or (shared and "A03" in ctx.actor["actions"])):
        from v1_investigation import live_status
        status = live_status(ctx.home)
        if status is not None:
            result["research"] = status
    return result


def show_plan(ctx, data):
    head = ctx.get("plan", data.get("id"))
    revision = query_number(data, "revision", minimum=1) if "revision" in data else head["revision"]
    row = ctx.get("plan", head["id"], revision)
    jobs = programme_jobs(ctx, row["programmeId"])
    counts = {}
    pending = []
    latest = None
    for job in jobs:
        if (job["planId"] == row["id"] and (job.get("result") or {}).get("resultId")
                and (latest is None or (job["updated"], job["id"]) > (latest["updated"], latest["id"]))):
            latest = job
        counts[job["status"]] = counts.get(job["status"], 0) + 1
        if job["status"] == "queued" and job["windowEnd"] > ctx.now:
            pending.append(job)
    next_job = min(pending, key=lambda job: (job["windowStart"], job["id"]), default=None)
    next_run = {key: next_job[key] for key in ("id", "windowStart", "windowEnd")} if next_job else None
    pause = pause_row(ctx, head)
    result = {"plan": row, "currentRevision": head["revision"], "pause": pause,
            "costCeiling": row["limits"]["budget"], "progress": counts, "nextRun": next_run,
            "nextRunState": "queued" if next_run else "explicit-window-required"}
    if campaign_plan(row):
        from v1_coverage import summary
        if row.get("scope", "").startswith("Whole-article research "):
            from v1_investigation import study_status
            if research := study_status(ctx, row):
                result["research"] = research
        coverage = summary(ctx, latest)
        if coverage is not None:
            result["coverage"] = coverage
    if supervision.permits(ctx, {"A03"}):
        result.update(plan=supervision.plan_view(row), pause=supervision.pause_view(pause),
                      controlling=False, canRevise=False)
        if revision == head["revision"]:
            try:
                current_approval(ctx, head)
            except Problem as error:
                if error.status not in (404, 409):
                    raise
            else:
                result.update(controlling=True, canRevise=not any(
                    plan["status"] == "pending" for plan in successors(ctx, head)))
    return result


def pause_row(ctx, plan):
    return ctx.get("planPause", plan["programmeId"], optional=True)


def current_approval(ctx, row):
    require(row.get("status") == "approved" and row.get("decisionId"),
            "A current approved plan is required.", 409)
    ancestor = row
    while ancestor.get("previousPlanId"):
        parent = ctx.get("plan", ancestor["previousPlanId"])
        require(parent["revision"] == ancestor["previousPlanRevision"]
                and parent.get("status") not in PROTECTED_STATES,
                "A predecessor has changed or is protected.", 409)
        require(not any(plan["id"] != ancestor["id"] and plan["status"] in {"approved", *PROTECTED_STATES}
                        for plan in successors(ctx, parent)), "A competing successor controls this programme.", 409)
        ancestor = parent
    require(not any(plan["status"] in {"approved", *PROTECTED_STATES}
                    for plan in successors(ctx, row)), "The plan has a controlling successor.", 409)
    return ancestor


def approved(ctx, row, *, at, check_pause=True):
    current_approval(ctx, row)
    require(at < row["deadline"], "Plan deadline has passed.", 409)
    if check_pause:
        paused = pause_row(ctx, row)
        require(not paused or paused["status"] != "paused", "Programme is paused.", 409)
    evidence_rows(ctx, row["sources"], available=True)
    if row.get("sourcePolicy"):
        from v1_operations import effective_policy, evaluate
        key = row["sourcePolicy"]
        latest = ctx.get("policy", key)
        applicable = effective_policy(ctx, key, latest)
        case = dict(kind="acquisition", operation=ctx.op, status=row["status"], provider=row["provider"],
                    planId=row["id"])
        require(applicable and evaluate(applicable["rules"], case)["outcome"] == "allow",
                "Current source policy does not permit this operation.", 409)


def check_creating_author(ctx, plan):
    if supervision.permits(ctx, {"A05", "A08", "W11"}):
        from v1_accounts import _active

        author = ctx.get("actor", plan["authorController"], optional=True, global_scope=True)
        if author is not None:
            _active(ctx, author, ctx.domain, 409)


def programme_jobs(ctx, programme):
    return (row for _, row in ctx.scan("job")
            if row.get("kind") == "acquisition" and row.get("programmeId") == programme)


def pause_plan(ctx, data):
    row = current(ctx, "plan", data)
    operator(ctx, row)
    shared = supervision.permits(ctx, {"A06"})
    if shared:
        current_approval(ctx, row)
    previous = pause_row(ctx, row)
    require(not previous or previous["status"] != "paused", "Programme is already paused.", 409)
    until = number(data, "until", minimum=ctx.now + 1) if "until" in data else None
    reason = field(data, "reason")
    paused = ctx.save("planPause", row["programmeId"], {
        "status": "paused", "planId": row["id"], "reason": reason, "until": until,
        "protected": ctx.admin or ctx.actor.get("kind") == "human", "actorId": ctx.user,
        "founder": ctx.admin,
    }, previous["revision"] if previous else 0)
    active = []
    for job in programme_jobs(ctx, row["programmeId"]):
        if job["status"] in LIVE_JOBS:
            if ctx.get("plan", job["planId"]).get("execution") == "codex":
                from v1_workers import stop_attempt
                stopped = stop_attempt(ctx, job, job["attempts"][-1], reason)["job"]
            else:
                # Legacy/manual work has no compulsory service lease.
                attempts = job["attempts"][:-1] + [dict(job["attempts"][-1], status="stopped")]
                stopped = replacement(ctx, "job", job, status="stopped", attempts=attempts,
                                      stopReason=reason, retryAllowed=False)
            checkpoint = stopped["checkpoint"]
            active.append({"id": job["id"], "checkpoint": (
                supervision.fields(checkpoint, "step") if shared else checkpoint)})
    if shared:
        paused = supervision.pause_view(paused)
    return {"pause": paused, "stopped": active}


def resume_plan(ctx, data):
    row = current(ctx, "plan", data)
    operator(ctx, row)
    previous = pause_row(ctx, row)
    require(previous and previous["status"] == "paused", "Programme has no active pause.", 409)
    require(previous["revision"] == number(data, "pauseRevision", minimum=1), "Pause changed.", 409)
    require(ctx.admin or (not previous["founder"] and (
            (previous["protected"] and ctx.actor.get("kind") == "human"
             and previous["actorId"] == ctx.user)
            or (not previous["protected"] and (
                previous["actorId"] == ctx.user or ctx.actor.get("kind") == "human")))),
            "A protected pause requires its human authority.", 403)
    approved(ctx, row, at=ctx.now, check_pause=False)
    require(not any(item["status"] != "settled" for item in reservations(ctx, programme=row["programmeId"])),
            "Outstanding usage must be reconciled.", 409)
    result = replacement(ctx, "planPause", previous, status="resumed",
                         resumeReason=field(data, "reason"), resumedBy=ctx.user)
    if supervision.permits(ctx, {"A07"}):
        result = supervision.pause_view(result)
    return {"pause": result, "nextRun": None, "nextRunState": "explicit-window-required"}


def query_number(data, key, minimum=0):
    value = data.get(key)
    if isinstance(value, str) and value.isascii() and value.isdecimal() and len(value) <= 16:
        value = int(value)
    return number({key: value}, key, minimum=minimum)


def page(ctx, kind, data, **filters):
    params = {"limit": query_number(data, "limit", 1) if "limit" in data else 30,
              "cursor": query_number(data, "cursor") if "cursor" in data else 0}
    require(params["limit"] <= 100, "Invalid page.")
    return ctx.page(kind, params, **filters)


def reservations(ctx, *, provider=None, programme=None):
    for _, row in ctx.scan("capacityReservation", global_scope=provider is not None):
        if (provider is None or row["provider"] == provider) and (
                programme is None or row["programmeId"] == programme):
            yield row


def outstanding(row, at):
    return row["status"] == "uncertain" or (row["status"] == "reserved" and row["expiresAt"] <= at)


def debit(row):
    return row["actual"] if row["status"] == "settled" else row["amount"]


def capacity(ctx, provider, at):
    snapshot = ctx.get("capacity", provider, optional=True, global_scope=True)
    require(snapshot is None or ctx.domain in snapshot.get("domains", []),
            "Capacity unavailable.", 404)
    configured = snapshot.get("windows", []) if snapshot else []
    required = snapshot.get("required", []) if snapshot else []
    charges = list(reservations(ctx, provider=provider))
    windows = []
    for window in configured:
        if not window["startsAt"] <= at < window["endsAt"]:
            continue
        consumed = reserved = uncertain = 0
        for row in charges:
            if window["id"] not in row["windowIds"]:
                continue
            if row["status"] == "settled":
                consumed += row["actual"]
            elif outstanding(row, at):
                uncertain += row["amount"]
            else:
                reserved += row["amount"]
        limit = window.get("remaining")
        fresh = (type(limit) is int and limit >= 0
                 and window["observedAt"] <= at < window["refreshAt"])
        balance = limit - window["protected"] - consumed - reserved - uncertain if fresh else None
        available = max(0, balance) if fresh else None
        windows.append({
            "id": window["id"], "class": window["class"], "startsAt": window["startsAt"],
            "endsAt": window["endsAt"], "observedAt": window["observedAt"],
            "refreshAt": window["refreshAt"], "nextRenewal": window.get("nextRenewal"),
            "protected": window["protected"], "reserved": reserved, "uncertain": uncertain,
            "consumed": consumed, "available": available, "shortfall": max(0, -balance) if fresh else None,
        })
    unknown = (not required or not set(required) <= {window["class"] for window in windows}
               or any(window["available"] is None for window in windows))
    # Keep uncertainty visible across renewal until the old attempt is settled.
    blocked = any(outstanding(row, at) for row in charges)
    available = None if unknown else min(window["available"] for window in windows)
    return {"provider": provider, "unit": snapshot.get("unit") if snapshot else None,
            "available": available, "unknown": unknown, "unresolved": blocked, "windows": windows}


def slot(plan, data):
    start = number(data, "windowStart", minimum=1)
    end = number(data, "windowEnd", minimum=start + 1)
    require(end <= plan["deadline"] and end - start <= 86400, "Invalid run window.")
    try:
        local = datetime.fromtimestamp(start, ZoneInfo(plan["timeZone"]))
    except (OverflowError, OSError, ValueError):
        raise Problem(400, "Invalid run window.") from None
    occurrence = "once"
    if plan["recurrence"] == "daily":
        occurrence = local.date().isoformat()
    elif plan["recurrence"] == "weekly":
        year, week, _ = local.isocalendar()
        occurrence = f"{year}-W{week:02}"
    return {"windowStart": start, "windowEnd": end, "occurrence": occurrence}


def allocation(ctx, plan, data, at, *, observe=False):
    approved(ctx, plan, at=at)
    check_creating_author(ctx, plan)
    from v1_workers import check_pending_usage, check_programme_budget
    check_programme_budget(ctx, plan)
    check_pending_usage(ctx, plan["provider"])
    run_slot = slot(plan, data)
    require(run_slot["windowStart"] <= at < run_slot["windowEnd"], "Run window is closed.", 409)
    amount = number(data, "amount", minimum=minimum_amount(plan))
    provider = identifier(data.get("provider", plan["provider"]))
    require(provider == plan["provider"], "Provider differs from the approved plan.", 409)
    require(amount <= plan["limits"]["perRun"], "Run amount exceeds the plan limit.", 409)
    if not (ctx.admin or observe):
        require(type(ctx.actor.get("ceiling")) is int and amount <= ctx.actor["ceiling"],
                "Run amount exceeds the actor ceiling.", 403)
    charges = list(reservations(ctx, programme=plan["programmeId"]))
    require(not any(outstanding(row, at) for row in charges),
            "Programme usage requires reconciliation.", 409)
    budget = plan["limits"]["budget"] - sum(debit(row) for row in charges)
    if amount > budget:
        raise CapacityShortfall("Programme budget exhausted.", amount - max(budget, 0))
    view = capacity(ctx, provider, at)
    require(not view["unknown"], "Required capacity is unknown.", 409)
    require(not view["unresolved"], "Provider usage requires reconciliation.", 409)
    if amount > view["available"]:
        raise CapacityShortfall("Insufficient capacity.", amount - view["available"])
    expiry = number(data, "expiresAt", minimum=at + 1)
    require(expiry <= min(run_slot["windowEnd"], *(w["endsAt"] for w in view["windows"])),
            "Reservation expiry exceeds the run or capacity window.")
    return dict(run_slot, status="reserved", planId=plan["id"], planRevision=plan["revision"],
                programmeId=plan["programmeId"], provider=provider, amount=amount,
                expiresAt=expiry, windowIds=[item["id"] for item in view["windows"]], actual=None)


def run_key(ctx, plan, run_slot):
    return saved_key("acquisition", ctx.domain, plan["programmeId"], run_slot["occurrence"])


def check_binding(ctx, row, plan, data, run_slot, *, observe=False):
    if not observe:
        operator(ctx, row)
    require(all(row.get(key) == value for key, value in dict(
        run_slot, planId=plan["id"], planRevision=plan["revision"],
        provider=data.get("provider", plan["provider"]), amount=data.get("amount"),
        expiresAt=data.get("expiresAt")).items()), "Run slot is already bound.", 409)


def reserve(ctx, plan, data, key, job_id, attempt_id):
    run_slot = slot(plan, data)
    previous = ctx.get("capacityReservation", key, optional=True)
    if previous:
        check_binding(ctx, previous, plan, data, run_slot)
        return previous
    payload = allocation(ctx, plan, data, ctx.now)
    return ctx.save("capacityReservation", key, dict(payload, jobId=job_id, attemptId=attempt_id))


def reservation_request(ctx, data):
    plan = current(ctx, "plan", data, "planId")
    operator(ctx, plan)
    run_slot = slot(plan, data)
    job_id = run_key(ctx, plan, run_slot)
    return plan, job_id


def simulate(ctx, data):
    plan = current(ctx, "plan", data)
    at = number(data, "pretendAt", minimum=ctx.now) if "pretendAt" in data else ctx.now
    try:
        operator(ctx, plan)
        job_id = run_key(ctx, plan, slot(plan, data))
        require(ctx.get("capacityReservation", job_id, optional=True) is None,
                "Run slot is already reserved.", 409)
        preview = allocation(ctx, plan, data, at)
    except CapacityShortfall as error:
        return {"eligible": False, "reason": str(error), "expectedShortfall": error.amount}
    except Problem as error:
        if error.status != 409:
            raise
        return {"eligible": False, "reason": str(error), "expectedShortfall": None}
    return {"eligible": True, "reservationPreview": preview, "expectedShortfall": 0}


def reserve_capacity(ctx, data):
    plan, job_id = reservation_request(ctx, data)
    attempt = saved_key("attempt", job_id, 1)
    return {"reservation": reserve(ctx, plan, data, job_id, job_id, attempt)}


def check_capacity_binding(ctx, reservation):
    view = capacity(ctx, reservation["provider"], ctx.now)
    require(not view["unknown"] and not view["unresolved"]
            and not any(item["shortfall"] for item in view["windows"])
            and set(reservation["windowIds"]) == {item["id"] for item in view["windows"]},
            "Capacity conditions changed since reservation.", 409)


def run_plan(ctx, data):
    plan, job_id = reservation_request(ctx, data)
    attempt = saved_key("attempt", job_id, 1)
    reservation = reserve(ctx, plan, data, job_id, job_id, attempt)
    existing = ctx.get("job", job_id, optional=True)
    if existing:
        return {"job": existing, "reservation": reservation}
    require(reservation["amount"] >= minimum_amount(plan), "Reservation below the commissioned minimum.", 409)
    approved(ctx, plan, at=ctx.now)
    check_creating_author(ctx, plan)
    require(reservation["status"] == "reserved" and reservation["expiresAt"] > ctx.now
            and reservation["windowStart"] <= ctx.now < reservation["windowEnd"],
            "The reservation cannot be attached to a job.", 409)
    require(ctx.admin or (type(ctx.actor.get("ceiling")) is int
                          and reservation["amount"] <= ctx.actor["ceiling"]),
            "Run amount exceeds the actor ceiling.", 403)
    require(sum(debit(item) for item in reservations(ctx, programme=plan["programmeId"]))
            <= plan["limits"]["budget"], "Programme budget exhausted.", 409)
    check_capacity_binding(ctx, reservation)
    from v1_roles import check_retirement, freeze_role_run
    frozen = plan.get("roleRun") or freeze_role_run(ctx, source_policy=plan.get("sourcePolicy"),
                                                     revisions=plan.get("roleRevisions"))
    for role, settings in frozen["roles"].items():
        check_retirement(ctx, role, settings)
    job = ctx.save("job", job_id, {
        "roleRun": frozen,
        "kind": "acquisition", "status": "queued", "planId": plan["id"],
        "planRevision": plan["revision"], "programmeId": plan["programmeId"],
        "provider": plan["provider"], "sourcePolicy": plan.get("sourcePolicy"),
        "roleRevisions": plan.get("roleRevisions", {}), "windowStart": reservation["windowStart"],
        "windowEnd": reservation["windowEnd"], "checkpoint": {"step": "reserved"},
        "result": {}, "attempts": [{"id": attempt, "status": "queued", "reservationId": reservation["id"]}],
        "stopConditions": ["pause", "deadline", "expired-reservation", "authority-change", "unknown-usage"],
    })
    return {"job": job, "reservation": reservation}


def claim_acquisition_attempt(ctx, data):
    """Internal legacy pairing only. Routed reports require A27 instead."""
    from v1_accounts import programme_worker
    require(programme_worker(ctx) is None, "A programme service must claim through A27.", 403)
    require(ctx.op == "A08" and (ctx.admin or ctx.actor.get("kind") == "service"),
            "A scoped worker is required.", 403)
    job = current(ctx, "job", data)
    require(job.get("kind") == "acquisition" and job["status"] == "queued",
            "A queued acquisition job is required.", 409)
    attempt = job["attempts"][-1]
    require(identifier(data.get("attemptId")) == attempt["id"] and attempt["status"] == "queued",
            "A current queued attempt is required.", 409)
    plan = current(ctx, "plan", {"id": job["planId"], "revision": job["planRevision"]})
    approved(ctx, plan, at=ctx.now)
    reservation = ctx.get("capacityReservation", attempt["reservationId"])
    require(reservation["status"] == "reserved" and reservation["expiresAt"] > ctx.now
            and job["windowStart"] <= ctx.now < job["windowEnd"], "Attempt has expired.", 409)
    require(ctx.admin or (type(ctx.actor.get("ceiling")) is int
                          and reservation["amount"] <= ctx.actor["ceiling"]),
            "Run amount exceeds the worker ceiling.", 403)
    check_capacity_binding(ctx, reservation)
    attempts = job["attempts"][:-1] + [dict(attempt, status="running", worker=ctx.user)]
    row = replacement(ctx, "job", job, status="running", worker=ctx.user, attempts=attempts)
    return {"job": row, "attemptId": attempt["id"], "expiresAt": reservation["expiresAt"]}


def retry_acquisition(ctx, data):
    """O17 integration path. Accept the retry inside the same transaction."""
    require(ctx.op == "O17", "Retry requires O17.", 403)
    job = current(ctx, "job", data)
    operator(ctx, job)
    require(job.get("kind") == "acquisition" and job["status"] in RETRYABLE_JOBS,
            "Job is not retryable.", 409)
    require(ctx.admin or job["status"] == "failed" or job.get("retryAllowed") is True,
            "The stop requires explicit retry authority.", 403)
    latest = job["attempts"][-1]
    require(identifier(data.get("attemptId")) == latest["id"], "Attempt changed.", 409)
    prior = ctx.get("capacityReservation", latest["reservationId"])
    require(prior["status"] == "settled", "Outstanding usage must be reconciled.", 409)
    plan = current(ctx, "plan", {"id": job["planId"], "revision": job["planRevision"]})
    reason = field(data, "reason")
    attempt = saved_key("attempt", job["id"], len(job["attempts"]) + 1)
    key = saved_key("reservation", attempt)
    receipt_data = {"amount": prior["amount"], "expiresAt": data.get("expiresAt"),
                    "windowStart": job["windowStart"], "windowEnd": job["windowEnd"]}
    reservation = reserve(ctx, plan, receipt_data, key, job["id"], attempt)
    attempts = job["attempts"] + [{"id": attempt, "status": "queued",
                                  "reservationId": reservation["id"], "previousAttemptId": latest["id"],
                                  "reason": reason}]
    return {"job": replacement(ctx, "job", job, status="queued", attempts=attempts, worker=None,
                               retryAllowed=False),
            "reservation": reservation}


def list_runs(ctx, data):
    since = query_number(data, "since") if "since" in data else 0
    before = query_number(data, "before") if "before" in data else MAX_INT
    status = identifier(data["status"]) if "status" in data else None
    shared = supervision.permits(ctx, {"A09"})
    require(not shared or "worker" not in data, "Worker filtering is unavailable to supervisors.", 403)
    result = page(ctx, "job", data, status=status, visible=lambda row: (
        row.get("kind") == "acquisition" and since <= row["windowStart"] < before
        and ("planId" not in data or data["planId"] == row["planId"])
        and ("worker" not in data or data["worker"] == row.get("worker"))))
    if shared:
        result["items"] = [supervision.job_view(row) for row in result["items"]]
    return result


def show_capacity(ctx, data):
    view = capacity(ctx, identifier(data.get("provider")), ctx.now)
    if "window" in data:
        selected = identifier(data["window"])
        view["windows"] = [window for window in view["windows"] if window["id"] == selected]
        require(view["windows"], "Window unavailable.", 404)
    return view


def release_capacity(ctx, data):
    row = ctx.get("capacityReservation", data.get("id"))
    job = ctx.get("job", row["jobId"], optional=True)
    if not job or ctx.actor.get("kind") != "service":
        operator(ctx, row)
    else:
        require(any(attempt["id"] == row["attemptId"] and attempt.get("worker") == ctx.user
                    for attempt in job["attempts"]), "Only the assigned worker may settle usage.", 403)
    require(identifier(data.get("attemptId")) == row["attemptId"], "Attempt mismatch.", 409)
    require("actual" in data, "Supply actual usage or explicit null.")
    actual = data["actual"]
    if actual is not None:
        actual = number(data, "actual")
    if row["status"] == "settled":
        require(actual == row["actual"], "A different usage receipt already exists.", 409)
    elif row["status"] != "uncertain" or actual is not None:
        require(row["revision"] == number(data, "revision", minimum=1), "Revision conflict.", 409)
        if job and job["attempts"][-1]["id"] == row["attemptId"]:
            require(job["status"] not in LIVE_JOBS, "Stop or complete the attempt before settlement.", 409)
        if not job:
            require(actual == 0, "Cancel an unattached reservation with zero usage.", 409)
        require(actual is None or not job or ctx.admin or ctx.actor.get("kind") in {"human", "service"},
                "A scoped human or meter service must confirm job usage.", 403)
        row = replacement(ctx, "capacityReservation", row, actual=actual,
                          status="uncertain" if actual is None else "settled",
                          reconciliationReason=field(data, "reason"))
    discrepancy = None if actual is None else max(0, actual - row["amount"])
    return {"reservation": row, "overrun": discrepancy,
            "capacity": capacity(ctx, row["provider"], ctx.now)}


def result_payload(ctx, data):
    findings = claims(ctx, data)
    gaps = sequence(data, "gaps")
    require(all(isinstance(gap, str) and gap.strip() and len(gap) <= 4096 for gap in gaps),
            "Invalid gaps.")
    require(findings or gaps, "Supply findings or explicit gaps.")
    basis = identifier(data.get("accessBasis"))
    edition = field(data, "edition")
    evidence = list(dict.fromkeys([basis, *(ref for claim in findings for ref in claim["evidence"])]))
    rows = evidence_rows(ctx, evidence, available=True)
    require(any(row.get("edition") == edition for row in rows), "Edition is missing from evidence.", 409)
    locale = data.get("locale", "fr")
    require(locale in ("fr", "en"), "Unsupported result language.")
    return {"edition": edition, "accessBasis": basis, "claims": findings, "gaps": gaps, "locale": locale,
            "evidence": evidence, "evidenceRevisions": {row["id"]: row["revision"] for row in rows}}


def report_result(ctx, data):
    from v1_accounts import programme_worker

    worker = programme_worker(ctx)
    if "jobId" not in data:
        require("coverage" not in data, "Coverage requires a campaign.")
        require(worker is None, "A programme service must report an assigned attempt.", 403)
        origin = field(data, "origin")
        key = new_id("result")
        return reviewed(ctx, "result", key, dict(result_payload(ctx, data), origin=origin))
    job = current(ctx, "job", data, "jobId", "jobRevision")
    require(job.get("kind") == "acquisition" and job["status"] == "running" and not job.get("stopRequested"),
            "A running acquisition job is required.", 409)
    attempt = job["attempts"][-1]
    require(identifier(data.get("attemptId")) == attempt["id"] and attempt["status"] == "running",
            "A current running attempt is required.", 409)
    require(attempt.get("worker") == ctx.user, "The assigned worker must report this attempt.", 403)
    if worker:
        require(attempt.get("leaseExpiresAt", 0) > ctx.now, "Worker lease unavailable or expired.", 409)
        require(attempt.get("controller") == worker["controller"], "Worker controller differs from lease.", 403)
    reservation = ctx.get("capacityReservation", attempt["reservationId"])
    require(reservation["status"] == "reserved" and reservation["expiresAt"] > ctx.now
            and job["windowStart"] <= ctx.now < job["windowEnd"], "Attempt has expired.", 409)
    plan = current(ctx, "plan", {"id": job["planId"], "revision": job["planRevision"]})
    approved(ctx, plan, at=ctx.now)
    payload = dict(result_payload(ctx, data), jobId=job["id"], attemptId=attempt["id"])
    if campaign_plan(plan):
        from v1_coverage import assessment
        payload["coverage"] = assessment(plan, payload["claims"], payload["gaps"], data.get("coverage"))
    else:
        require("coverage" not in data, "Coverage requires a campaign.")
    if plan.get("execution","manual") != "manual":
        from v1_broker import verify_submission
        payload["retrieval"] = verify_submission(ctx,job,data)
        if "coverage" in payload:
            # Even uncited passages may have informed a finding.
            payload["evidenceRevisions"].update(
                {ref["evidenceId"]: ref["revision"] for ref in payload["retrieval"]})
    report = reviewed(ctx, "result", saved_key("result", attempt["id"]), payload)
    attempts = job["attempts"][:-1] + [dict(attempt, status="completed")]
    finished = replacement(ctx, "job", job, status="completed", attempts=attempts,
                           checkpoint={"step": "reported"}, result={"resultId": report["result"]["id"]})
    return dict(report, job=finished)


def proposal_links(ctx, result_id):
    return [row for _, row in ctx.scan("resultProposal") if row["resultId"] == result_id]


def show_result(ctx, data):
    row = ctx.get("result", data.get("id"))
    try:
        check_result_evidence(ctx, row)
    except Problem as error:
        if error.status not in (404, 409):
            raise
        return {"result": {key: row.get(key) for key in ("id", "revision", "status")},
                "detailsAvailable": False, "decisionId": row.get("decisionId"), "proposalIds": []}
    return {"result": row, "proposalIds": [link["proposalId"] for link in proposal_links(ctx, row["id"])],
            "detailsAvailable": True, "decisionId": row.get("decisionId")}


def check_result_evidence(ctx, row):
    revisions = row.get("evidenceRevisions", {})
    for evidence in evidence_rows(ctx, set(row["evidence"]) | set(revisions), available=True):
        require(revisions.get(evidence["id"]) == evidence["revision"],
                "Evidence changed since result review.", 409)
        from v1_lineage import current_profile, now_utc, requests_evidence
        require(evidence.get("source") and evidence.get("edition"), "Missing source identity.", 409)
        profile = current_profile(ctx,evidence["source"],evidence["edition"])
        if profile:
            scope = {"kind":"result","domain":ctx.domain,"subjectId":row["id"]}
            require(all(requests_evidence.source_use(evidence,profile,use,scope,now=now_utc(ctx))["verdict"]
                        == "allowed" for use in ("read","reference")), "Current source use unavailable.",409)


def show_impact(ctx, data):
    row = current(ctx, "result", data)
    links = proposal_links(ctx, row["id"])
    supported = []
    for claim in row["claims"]:
        origins = []
        unavailable = []
        for ref in claim["evidence"]:
            try:
                evidence, = evidence_rows(ctx, [ref], available=True)
            except Problem as error:
                if error.status not in (404, 409):
                    raise
                unavailable.append(ref)
                continue
            if row.get("evidenceRevisions", {}).get(ref) != evidence["revision"]:
                unavailable.append(ref)
                continue
            origin = evidence.get("origin")
            upstream = evidence.get("upstream", [])
            if origin or upstream:
                origins.append({"evidenceId": ref, "origin": origin, "upstream": upstream})
        lineages = []
        for origin in origins:
            upstream = set(origin["upstream"])
            if origin["origin"]:
                upstream.add(origin["origin"])
            joined = [group for group in lineages if group & upstream]
            lineages = [group for group in lineages if group not in joined]
            lineages.append(upstream.union(*joined))
        supported.append({"claimId": claim["id"], "evidenceLineage": origins,
                          "unavailableEvidence": unavailable, "distinctKnownLineages": len(lineages),
                          "independentSupport": "requires-assessment"})
    proposals = []
    for link in links:
        proposal = ctx.get("proposal", link["proposalId"], optional=True)
        if proposal:
            proposals.append({"id": proposal["id"], "claimId": link["claimId"],
                              "revision": proposal["revision"], "status": proposal["status"]})
    from v1_public import project
    dependencies = [article for _,article in ctx.scan("article") if row["id"] in
                    article.get("dependencies", [article.get("acquisition")])]
    visible = any(project(ctx, article) for article in dependencies)
    return {"resultId": row["id"], "revision": row["revision"], "claims": supported,
            "affectedProposals": proposals,
            "publicationExposure": "visible" if visible else "hidden" if dependencies else "none"}


def result_proposal_key(result, claim):
    return saved_key("result-proposal", result["id"], claim["id"], digest(claim))


def propose_result(ctx, data):
    from v1_drafts import create_proposal

    row = current(ctx, "result", data)
    require(row.get("status") == "approved" and row.get("decisionId"),
            "A current approved result is required.", 409)
    check_result_evidence(ctx, row)
    selected = names(data, "claimIds")
    require(selected, "Select at least one finding.")
    findings = {claim["id"]: claim for claim in row["claims"]}
    require(all(key in findings for key in selected), "Unknown finding.")
    proposals, duplicates = [], []
    for key in selected:
        claim = findings[key]
        link_id = result_proposal_key(row, claim)
        previous = ctx.get("resultProposal", link_id, optional=True)
        if previous:
            duplicates.append({"claimId": key, "proposalId": previous["proposalId"]})
            continue
        created = create_proposal(ctx, {"statement": claim["text"], "claims": [claim],
                                        "locale": row.get("locale", "fr")})
        if created.get("id"):
            updated = ctx.save("proposal", created["id"], dict(created, acquisition=row["id"]), created["revision"])
            created = updated
        proposal = created.get("proposal", created)
        require(isinstance(proposal, dict) and proposal.get("id"), "Draft receipt unavailable.", 503)
        stored = ctx.get("proposal", proposal["id"])
        ctx.save("resultProposal", link_id, {"resultId": row["id"], "resultRevision": row["revision"],
                                            "claimId": key, "proposalId": stored["id"],
                                            "proposalRevision": stored["revision"]})
        proposals.append({"claimId": key, "receipt": created})
    return {"proposals": proposals, "duplicates": duplicates, "skipped": []}


def package_input(ctx, data):
    package = current(ctx, "importPackage", data, "packageId", "packageRevision")
    require(package.get("status") == "registered", "Package is not registered.", 409)
    entries = package["entries"]
    require(isinstance(entries, list) and len(entries) <= 10000, "Invalid registered package.")
    supplied = field(data, "digest", 64)
    require(supplied == package["digest"] == digest(entries), "Package digest differs.", 409)
    source = identifier(data.get("source"))
    rights = identifier(data.get("rights"))
    require(source == package["source"] and rights == package["rights"], "Package authority differs.", 409)
    source_row, = evidence_rows(ctx, [source], available=True)
    evidence_rows(ctx, [rights], available=True, right="retain")
    evidence_rows(ctx, [rights], available=True)
    mapping = data.get("mapping")
    require(isinstance(mapping, dict) and set(mapping) == {"key", "text", "edition"}, "Invalid mapping.")
    for name in mapping.values():
        identifier(name)
    return package, entries, source_row, rights, mapping


def stage_item(ctx, job, entry, offset, source, rights, mapping):
    item_key = saved_key("import-line", job["id"], offset)
    try:
        require(isinstance(entry, dict), "Entry must be an object.")
        key = identifier(entry.get(mapping["key"]))
        text = field(entry, mapping["text"])
        edition = field(entry, mapping["edition"])
        require(edition == source["edition"], "Entry edition differs from registered source.")
    except Problem as error:
        return ctx.save("importItem", item_key, {
            "stageId": job["id"], "offset": offset, "status": "quarantined", "reason": str(error)})
    seen_key = saved_key("import-key", job["id"], key)
    previous = ctx.get("importKey", seen_key, optional=True)
    if previous:
        # A stable key alone does not establish that the registered content is identical.
        # Older stages have no row digest. Hold the repeat for inspection in that case.
        if previous.get("entryDigest") != digest(entry):
            reason = ("Conflicting content for an existing import key." if "entryDigest" in previous
                      else "Cannot confirm a repeat without the original row digest.")
            return ctx.save("importItem", item_key, {"stageId": job["id"], "offset": offset,
                "status": "quarantined", "itemKey": key, "reason": reason})
        return ctx.save("importItem", item_key, {"stageId": job["id"], "offset": offset,
            "status": "duplicate", "itemKey": key, "resultId": previous["resultId"]})
    claim = {"id": key, "text": text, "evidence": [source["id"]]}
    payload = result_payload(ctx, {"edition": edition, "accessBasis": rights, "claims": [claim], "gaps": []})
    result_id = saved_key("import-result", job["id"], key)
    reviewed(ctx, "result", result_id, dict(payload, origin="import", importId=job["id"], itemKey=key))
    ctx.save("importKey", seen_key, {"stageId": job["id"], "itemKey": key, "resultId": result_id,
                                     "entryDigest": digest(entry)})
    return ctx.save("importItem", item_key, {
        "stageId": job["id"], "offset": offset, "status": "staged", "itemKey": key, "resultId": result_id})


def stage_import(ctx, data):
    package, entries, source, rights, mapping = package_input(ctx, data)
    key = saved_key("import", ctx.domain, package["id"], package["revision"])
    binding = {"packageId": package["id"], "packageRevision": package["revision"],
               "digest": package["digest"], "source": source["id"], "rights": rights, "mapping": mapping}
    previous = ctx.get("job", key, optional=True)
    offset = number(data, "offset") if "offset" in data else 0
    size = number(data, "pageSize", minimum=1) if "pageSize" in data else 25
    require(size <= 100, "Page size exceeds limit.")
    page_id = saved_key("import-page", key, offset)
    if previous:
        operator(ctx, previous)
        require(previous["binding"] == binding, "Import mapping or authority already bound.", 409)
        next_offset = previous["checkpoint"]["nextOffset"]
        if offset < next_offset or (offset == next_offset and previous["status"] == "completed"):
            receipt = ctx.get("importPage", page_id, optional=True)
            require(receipt and receipt["pageSize"] == size, "Import page differs or is unverified.", 409)
            return {"job": previous, "replayed": True}
        require(previous["status"] == "queued", "Import is stopped or unavailable.", 409)
    else:
        next_offset = 0
    require(offset == next_offset, "Import checkpoint differs.", 409)
    if not previous:
        previous = ctx.save("job", key, {
            "kind": "import", "status": "queued", "binding": binding,
            "checkpoint": {"nextOffset": 0, "total": len(entries)},
            "attempts": [{"id": saved_key("attempt", key, 1), "status": "queued"}],
            "result": {},
        })
    stop = min(offset + size, len(entries))
    counts = dict(previous["result"])
    for index in range(offset, stop):
        item = stage_item(ctx, previous, entries[index], index, source, rights, mapping)
        counts[item["status"]] = counts.get(item["status"], 0) + 1
    ctx.save("importPage", page_id, {"stageId": key, "offset": offset, "pageSize": size, "stop": stop})
    status = "completed" if stop == len(entries) else "queued"
    attempts = [dict(previous["attempts"][-1], status=status)]
    stage = replacement(ctx, "job", previous, status=status, attempts=attempts, result=counts,
                        checkpoint={"nextOffset": stop, "total": len(entries)})
    return {"job": stage, "replayed": False}


def show_import(ctx, data):
    job = ctx.get("job", data.get("id"))
    require(job.get("kind") == "import", "Import unavailable.", 404)
    entries = page(ctx, "importItem", data, visible=lambda row: row["stageId"] == job["id"])
    return dict(entries, job=job)


HANDLERS = {
    "A01": create_plan, "A02": list_plans, "A03": show_plan, "A04": revise_plan,
    "A05": simulate, "A06": pause_plan, "A07": resume_plan, "A08": run_plan,
    "A09": list_runs, "A10": report_result, "A11": show_result, "A12": show_impact,
    "A13": propose_result, "A14": stage_import, "A15": show_import,
    "A16": show_capacity, "A17": reserve_capacity, "A18": release_capacity,
}


INPUTS = {
    "A01": "topic questions enrich scope sources recurrence timeZone deadline provider limits claims sourcePolicy roleRevisions roleOverrides execution schedule",
    "A02": "status owner topic dueBefore limit cursor", "A03": "id revision",
    "A04": "id revision changes reason", "A05": "id revision windowStart windowEnd amount expiresAt provider pretendAt",
    "A06": "id revision reason until", "A07": "id revision pauseRevision reason",
    "A08": "planId revision windowStart windowEnd amount expiresAt provider",
    "A09": "planId status worker since before limit cursor",
    "A10": "jobId jobRevision attemptId origin edition accessBasis claims gaps locale coverage",
    "A11": "id", "A12": "id revision", "A13": "id revision claimIds",
    "A14": "packageId packageRevision digest mapping rights source pageSize offset",
    "A15": "id limit cursor", "A16": "provider window",
    "A17": "planId revision windowStart windowEnd amount expiresAt provider",
    "A18": "id revision attemptId actual reason",
}


def handle(ctx, data):
    require(isinstance(data, dict), "A JSON object is required.")
    handler = HANDLERS.get(ctx.op)
    require(handler is not None, "Unsupported acquisition operation.", 404)
    require(data.keys() <= set(INPUTS[ctx.op].split()), "Unexpected acquisition input.")
    receipt = handler(ctx, data)
    if ctx.op == "A08":
        from v1_allocation import reserve_for_job
        job = receipt["job"]
        binding = reserve_for_job(ctx, ctx.get("plan", job["planId"], job["planRevision"]), job,
                                  receipt["reservation"])
        if binding:
            receipt["allocation"] = binding
        if supervision.permits(ctx, {"A08"}):
            receipt = supervision.run_view(receipt)
    elif ctx.op == "A18":
        from v1_allocation import release_for_reservation
        release_for_reservation(ctx, receipt["reservation"])
    return receipt

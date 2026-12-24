"""Scoped operations and recovery controls for the private V1 application."""
import json
import sqlite3
from contextlib import closing

from v1_core import Problem, canonical, field, identifier, new_id, require

JOB_STATES = {"queued", "running", "stopped", "failed", "completed"}
RECHECK_KINDS = ("plan", "job", "proposal", "review", "decision")
SELECTORS = {"kind", "operation", "status", "provider", "planId"}
OUTCOMES = ("allow", "hold", "deny")
MAX_ATTEMPTS = 5


def integer(value, name, minimum=0, maximum=2**63 - 1, *, query=False):
    if query and isinstance(value, str) and value.isascii() and value.isdecimal() and len(value) <= 19:
        value = int(value)
    require(type(value) is int and minimum <= value <= maximum, f"Invalid {name}.")
    return value


def reference(data, name):
    return identifier(data[name]) if name in data else None


def period(data):
    start = integer(data.get("from", 0), "from", query=True)
    end = integer(data.get("to", 2**63 - 1), "to", query=True)
    require(start < end, "Invalid period.")
    return start, end


def pagination(data):
    return (integer(data.get("limit", 30), "limit", 1, 100, query=True),
            integer(data.get("cursor", 0), "cursor", query=True))


def own_records(ctx):
    return None if ctx.admin else ctx.user


def visible(ctx, record):
    return ctx.admin or record["owner"] == ctx.user


def revision(data, record):
    expected = integer(data.get("revision"), "revision")
    require(expected == (record["revision"] if record else 0), "Revision conflict.", 409)
    return expected


def authority(ctx, data):
    if "authority" in data:
        require(identifier(data["authority"]) == ctx.user, "Authority mismatch.", 403)
    return ctx.user


def policy_rules(rules):
    require(isinstance(rules, list) and len(rules) <= 100, "Invalid rules.")
    checked = []
    used = set()
    for rule in rules:
        require(isinstance(rule, dict) and set(rule) == {"id", "match", "outcome"}, "Invalid rule.")
        key = identifier(rule["id"])
        match, outcome = rule["match"], rule["outcome"]
        require(key not in used and isinstance(outcome, str) and outcome in OUTCOMES
                and isinstance(match, dict) and match.keys() <= SELECTORS, "Invalid rule.")
        checked.append({"id": key, "match": {k: identifier(v) for k, v in match.items()},
                        "outcome": outcome})
        used.add(key)
    return checked


def evaluate(rules, case):
    matches = [rule for rule in rules if all(case.get(k) == v for k, v in rule["match"].items())]
    outcomes = {rule["outcome"] for rule in matches}
    return {"outcome": next((o for o in reversed(OUTCOMES) if o in outcomes), "hold"),
            "conflict": len(outcomes) > 1, "matches": [rule["id"] for rule in matches]}


def effective_policy(ctx, key, latest):
    if latest["effectiveAt"] <= ctx.now:
        return latest
    row = ctx.db.execute(
        """SELECT content FROM history WHERE kind='policy' AND id=?
           AND json_extract(content,'$.domain')=? AND json_extract(content,'$.effectiveAt')<=?
           ORDER BY revision DESC LIMIT 1""", (key, ctx.domain, ctx.now)).fetchone()
    return json.loads(row[0]) if row else None


def policy_show(ctx, data):
    key = identifier(data.get("id"))
    latest = ctx.get("policy", key)
    active = effective_policy(ctx, key, latest)
    if "version" in data:
        number = integer(data["version"], "version", 1, query=True)
        selected = ctx.get("policy", key, number)
    else:
        selected = active
    limit, cursor = pagination(data)
    rows = ctx.db.execute(
        """SELECT revision,actor,changed,content FROM history WHERE kind='policy' AND id=?
           AND json_extract(content,'$.domain')=? AND revision>? ORDER BY revision LIMIT ?""",
        (key, ctx.domain, cursor, limit + 1)).fetchall()
    history = []
    for row in rows[:limit]:
        stored = json.loads(row["content"])
        history.append({"version": row["revision"], "actor": row["actor"], "changed": row["changed"],
                        "effectiveAt": stored["effectiveAt"], "reason": stored["reason"]})
    return {"policy": selected, "activeVersion": active["revision"] if active else None,
            "latestVersion": latest["revision"], "history": history,
            "next": str(history[-1]["version"]) if len(rows) > limit else None}


def simulation_cases(ctx, data):
    synthetic = "cases" in data
    require(synthetic != ("sample" in data), "Supply cases or a historical sample.")
    items = data["cases" if synthetic else "sample"]
    require(isinstance(items, list) and 1 <= len(items) <= 100, "Invalid simulation sample.")
    for item in items:
        require(isinstance(item, dict), "Invalid simulation case.")
        if synthetic:
            require(item.keys() <= SELECTORS, "Invalid simulation selector.")
            yield {k: identifier(v) for k, v in item.items()}, None
        else:
            require(set(item) == {"id", "revision"}, "Pin each sampled job revision.")
            key = identifier(item["id"])
            number = integer(item["revision"], "revision", 1)
            job = ctx.get("job", key, number)
            require(visible(ctx, job), "Record unavailable.", 404)
            yield {k: job[k] for k in SELECTORS if isinstance(job.get(k), str)}, item


def policy_simulate(ctx, data):
    proposed = policy_rules(data.get("rules"))
    key = reference(data, "id")
    baseline = None
    if key is not None:
        latest = ctx.get("policy", key)
        if "version" in data:
            baseline = ctx.get("policy", key, integer(data["version"], "version", 1))
        else:
            baseline = effective_policy(ctx, key, latest)
    else:
        require("version" not in data, "Policy ID required for a version.")
    cases = []
    for index, (case, sample) in enumerate(simulation_cases(ctx, data), 1):
        before = evaluate(baseline["rules"] if baseline else [], case)
        after = evaluate(proposed, case)
        cases.append({"case": index, "sample": sample, "before": before, "after": after,
                      "changed": before["outcome"] != after["outcome"]})
    return {"baseline": {"id": key, "version": baseline["revision"]} if baseline else None,
            "cases": cases, "changed": sum(row["changed"] for row in cases),
            "conflicts": sum(row["after"]["conflict"] for row in cases)}


def policy_revise(ctx, data):
    require(ctx.admin, "Founder approval required.", 403)
    key = identifier(data.get("id"))
    prior = ctx.get("policy", key, optional=True)
    expected = revision(data, prior)
    effective = integer(data.get("effectiveAt", ctx.now), "effectiveAt", ctx.now)
    require(prior is None or effective >= prior["effectiveAt"], "Effective date precedes the last version.", 409)
    rules = policy_rules(data.get("rules"))
    approved_by = authority(ctx, data)
    reason = field(data, "reason", 1000)
    rechecks = {"total": 0, "sample": []}
    for kind in RECHECK_KINDS:
        for _, record in ctx.scan(kind):
            if record.get("policyId") == key:
                rechecks["total"] += 1
                if len(rechecks["sample"]) < 100:
                    rechecks["sample"].append({"kind": kind, "id": record["id"], "revision": record["revision"]})
    policy = ctx.save("policy", key, {"status": "approved", "rules": rules, "authority": approved_by,
                                     "effectiveAt": effective, "reason": reason, "pendingRechecks": rechecks},
                      expected)
    return {"policy": policy, "pendingRechecks": rechecks}


def audit_scope(ctx, data):
    start, end = period(data)
    terms = ["domain=?", "at>=?", "at<?"]
    args = [ctx.domain, start, end]
    requested = reference(data, "actor")
    if not ctx.admin:
        require(requested in (None, ctx.user), "Actor out of scope.", 403)
        requested = ctx.user
    for column, value in (("actor", requested), ("target", reference(data, "entity")),
                          ("operation", reference(data, "action"))):
        if value is not None:
            terms.append(f"{column}=?")
            args.append(value)
    if "result" in data:
        terms.append("result=?")
        args.append(integer(data["result"], "result", 100, 599, query=True))
    return " AND ".join(terms), args


def audit_list(ctx, data):
    where, args = audit_scope(ctx, data)
    limit, cursor = pagination(data)
    rows = ctx.db.execute(
        f"""SELECT seq,at,actor,operation,domain,target,result,duration_ms FROM audit
            WHERE {where} AND seq>? ORDER BY seq LIMIT ?""", (*args, cursor, limit + 1)).fetchall()
    return {"items": [dict(row) for row in rows[:limit]],
            "next": str(rows[limit - 1]["seq"]) if len(rows) > limit else None}


def costs(records):
    receipts, conflicts = {}, set()
    missing = 0
    for record in records:
        observed = record.get("usageReceipt")
        if not isinstance(observed, dict):
            missing += 1
            continue
        key, unit, amount = (observed.get(name) for name in ("id", "unit", "amount"))
        if not (isinstance(key, str) and key and isinstance(unit, str) and unit
                and type(amount) is int and amount >= 0):
            missing += 1
            if isinstance(key, str) and key:
                conflicts.add(key)
            continue
        if key in receipts and receipts[key] != (unit, amount):
            conflicts.add(key)
        receipts[key] = unit, amount
    totals = {}
    for key, (unit, amount) in receipts.items():
        if key not in conflicts:
            totals[unit] = totals.get(unit, 0) + amount
    return {"observedByUnit": totals, "observedReceipts": len(receipts.keys() - conflicts),
            "missingObservations": missing, "conflictingReceipts": len(conflicts),
            "complete": bool(receipts) and missing == 0 and not conflicts}


def metrics_show(ctx, data):
    start, end = period(data)
    plan, provider = reference(data, "planId"), reference(data, "provider")
    funnel = {}
    states = {}
    cost_records = []
    for kind in ("plan", "job", "result", "proposal", "review", "decision"):
        funnel[kind] = 0
        states[kind] = {}
        for _, record in ctx.scan(kind, owner=own_records(ctx)):
            if (not start <= record["updated"] < end
                    or (plan is not None and record.get("planId", record["id"] if kind == "plan" else None) != plan)
                    or (provider is not None and record.get("provider") != provider)):
                continue
            funnel[kind] += 1
            status = record.get("status") or "unspecified"
            states[kind][status] = states[kind].get(status, 0) + 1
            if kind in {"job", "result"}:
                cost_records.append(record)
    traffic = None
    if plan is None and provider is None:
        where, args = audit_scope(ctx, data)
        row = ctx.db.execute(
            f"""SELECT COUNT(*) AS events, AVG(duration_ms) AS meanLatencyMs,
                MAX(duration_ms) AS maxLatencyMs,
                COUNT(CASE WHEN result BETWEEN 400 AND 499 THEN 1 END) AS refusals,
                COUNT(CASE WHEN result>=500 THEN 1 END) AS failures FROM audit WHERE {where}""",
            args).fetchone()
        traffic = dict(row)
    decisions = states["decision"]
    return {"domain": ctx.domain, "period": {"from": start, "to": end}, "planId": plan,
            "provider": provider, "funnel": funnel, "states": states, "traffic": traffic,
            "reversals": decisions.get("reversed", 0), "coverage": states["result"],
            "cost": costs(cost_records)}


def job_access(ctx, data):
    job = ctx.get("job", identifier(data.get("id")))
    require(visible(ctx, job), "Record unavailable.", 404)
    return job


def job_list(ctx, data):
    pagination(data)
    kind, state = reference(data, "kind"), reference(data, "state")
    require(state is None or state in JOB_STATES, "Invalid job state.")
    page = ctx.page("job", data, owner=own_records(ctx), status=state,
                    visible=lambda job: kind is None or job.get("kind") == kind)
    keys = ("id", "domain", "owner", "revision", "updated", "kind", "status", "checkpoint",
            "progress", "limits", "stopRequested", "latestAttempt", "recoveryOnly", "planId", "provider",
            "usageReceipt", "activeReservation", "reconciliationRequired")
    page["items"] = [{key: job[key] for key in keys if key in job} for job in page["items"]]
    return page


def job_show(ctx, data):
    return {"job": job_access(ctx, data)}


def job_accepts_review(job, *, submitting=False):
    states = ("running",) if submitting else ("queued", "running")
    return bool(job and job.get("status") in states and not job.get("stopRequested"))


def job_stop(ctx, data):
    job = job_access(ctx, data)
    expected = revision(data, job)
    approved_by = authority(ctx, data)
    reason = field(data, "reason", 1000)
    status = job.get("status")
    require(status in {"queued", "running", "stopped"}, "Job cannot be stopped in its current state.", 409)
    # D02/D04 operate on a local review lease in the same transaction as the job.
    # Stopping revokes submission immediately, including for a previously pending stop.
    local_review = job.get("kind") == "decision-reassessment"
    if status == "stopped" or (job.get("stopRequested") and not local_review):
        return {"job": job, "stop": job.get("stopRequested"), "confirmed": status == "stopped"}
    stop = job.get("stopRequested") or {
        "id": new_id("stop"), "actor": approved_by, "at": ctx.now, "reason": reason,
        "checkpoint": job.get("checkpoint")}
    stopped_now = status == "queued" or local_review
    saved = ctx.save("job", job["id"], dict(job, stopRequested=stop,
                                         status="stopped" if stopped_now else "running"), expected)
    return {"job": saved, "stop": stop, "confirmed": stopped_now}


def retry_history(job):
    attempts = job.get("attempts", [])
    require(isinstance(attempts, list) or type(attempts) is int and attempts >= 0,
            "Job attempts are unavailable.", 409)
    if type(attempts) is int:
        count = attempts
        latest = job.get("latestAttempt", count or None)
    else:
        count = len(attempts)
        latest = attempts[-1] if attempts else None
    if isinstance(latest, dict):
        require(latest.get("status") != "running", "Prior attempt is still active.", 409)
        latest = latest.get("id")
    require(latest is None or type(latest) in (str, int), "Prior attempt is unavailable.", 409)
    return attempts, count, latest


def job_retry(ctx, data):
    job = job_access(ctx, data)
    expected = revision(data, job)
    authority(ctx, data)
    if job.get("effectReceipt") or job.get("status") == "completed":
        return {"job": job, "attempt": None, "reused": True}
    if job.get("kind") == "acquisition":
        from v1_programmes import retry_acquisition
        return retry_acquisition(ctx, data)
    require(job.get("status") in {"failed", "stopped"}, "Job is active or unavailable for retry.", 409)
    attempts, count, previous = retry_history(job)
    bound = job.get("maxAttempts", MAX_ATTEMPTS)
    require(type(bound) is int and count < min(bound, MAX_ATTEMPTS), "Job attempt limit reached.", 409)
    require("attempt" in data and type(data["attempt"]) is type(previous) and data["attempt"] == previous,
            "Prior attempt is stale.", 409)
    require("checkpoint" in data and canonical(data["checkpoint"]) == canonical(job.get("checkpoint")),
            "Job checkpoint is stale.", 409)
    require(not any(job.get(key) for key in ("hold", "retired", "withdrawn", "unresolvedSpend",
                                             "activeReservation", "reconciliationRequired")),
            "Job requires reconciliation or review before retry.", 409)
    stop = job.get("stopRequested")
    require(ctx.admin or not isinstance(stop, dict) or stop.get("actor") == ctx.user,
            "Stop authority required for retry.", 403)
    if job.get("planId"):
        plan = ctx.get("plan", job["planId"], optional=True)
        require(plan is not None and plan.get("status") not in
                {"paused", "stopped", "withdrawn", "retired", "blocked", "suspended"},
                "Plan is unavailable for retry.", 409)
    entry = {"id": new_id("attempt"), "previous": previous, "checkpoint": job.get("checkpoint"),
             "actor": ctx.user, "at": ctx.now, "status": "queued", "mode": "local-recovery",
             "dispatchAuthorized": False}
    updated = dict(job, status="queued", attempts=attempts + [entry] if isinstance(attempts, list) else count + 1,
                   latestAttempt=entry, recoveryOnly=True)
    updated.pop("stopRequested", None)
    saved = ctx.save("job", job["id"], updated, expected)
    return {"job": saved, "attempt": entry, "reused": False}


def notice_recipient(notice):
    return notice.get("recipient", notice["owner"])


def notice_state(notice):
    return "acknowledged" if notice.get("acknowledgment") else "unread"


def notice_scope(ctx, data):
    require(reference(data, "recipient") in (None, ctx.user), "Recipient out of scope.", 403)


def notice_list(ctx, data):
    pagination(data)
    notice_scope(ctx, data)
    state = reference(data, "state")
    require(state in (None, "unread", "acknowledged"), "Invalid notice state.")
    return ctx.page("notice", data, visible=lambda notice: notice_recipient(notice) == ctx.user
                    and (state is None or notice_state(notice) == state))


def notice_acknowledge(ctx, data):
    notice_scope(ctx, data)
    notice = ctx.get("notice", identifier(data.get("id")))
    require(notice_recipient(notice) == ctx.user, "Record unavailable.", 404)
    expected = revision(data, notice)
    ack = notice.get("acknowledgment")
    if not ack:
        ack = {"id": new_id("ack"), "recipient": ctx.user, "at": ctx.now, "noticeRevision": expected}
        notice = ctx.save("notice", notice["id"], dict(notice, acknowledgment=ack), expected)
    return {"id": notice["id"], "revision": notice["revision"], "acknowledgment": ack}


def system_health(ctx, data):
    version = ctx.db.execute("PRAGMA user_version").fetchone()[0]
    tables = {row[0] for row in ctx.db.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
    ready = version == 1 and {"records", "history", "receipts", "audit", "sessions"} <= tables
    from v1_maintenance import private, sqlite_path, REQUESTS
    path = ctx.home / "requests" / REQUESTS
    try:
        private(path.parent,directory=True)
        sqlite_path(path)
        with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=0.25)) as intake:
            names = {row[0] for row in intake.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
            ready = (ready and all(db.execute("PRAGMA journal_mode").fetchone()[0] == "delete"
                                  for db in (ctx.db, intake))
                     and intake.execute("PRAGMA user_version").fetchone()[0] == 1 and
                     {"requests","revisions","events","targets","bindings","imports","import_pages","import_items"} <= names)
    except (OSError, sqlite3.Error, Problem, ValueError):
        ready = False
    return {"domain": ctx.domain, "ready": ready, "dependencies": {
        "repository": "ready" if ready else "unavailable", "workers": "unknown", "providers": "unknown"}}


OPERATIONS = {
    "O09": policy_show, "O10": policy_simulate, "O11": policy_revise, "O12": audit_list,
    "O13": metrics_show, "O14": job_list, "O15": job_show, "O16": job_stop, "O17": job_retry,
    "O18": notice_list, "O19": notice_acknowledge, "O20": system_health,
}


def handle(ctx, data):
    operation = OPERATIONS.get(ctx.op)
    if operation is None:
        raise Problem(404, "Operation unavailable.")
    return operation(ctx, data)

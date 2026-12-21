"""Operator observations, registered import data and worker handoff."""
from v1_core import Problem, digest, identifier, require
from v1_programmes import evidence_rows, names, number, reservations, saved_key, sequence
from v1_requests import Intake
from requests_priority import default_policy, effective_priority
from requests_store import Conflict


def observe(ctx, data):
    provider = identifier(data["provider"])
    required = names(data, "required")
    domains = names(data, "domains")
    unit = identifier(data["unit"])
    require(ctx.domain in domains and required, "Required windows and domain missing.")
    previous = ctx.get("capacity", provider, optional=True, global_scope=True)
    windows = []
    identifiers = set()
    for row in sequence(data, "windows"):
        key = identifier(row["id"])
        require(key not in identifiers, "Duplicate capacity window.")
        identifiers.add(key)
        group = identifier(row["class"])
        starts, ends, observed, refresh, protected = [
            number(row, field) for field in ("startsAt", "endsAt", "observedAt", "refreshAt", "protected")]
        require(starts <= observed <= ctx.now < refresh <= ends, "Invalid observation period.")
        remaining = row.get("remaining")
        if remaining is not None:
            number(row, "remaining")
        windows.append(dict(id=key, startsAt=starts, endsAt=ends, observedAt=observed, refreshAt=refresh,
                            protected=protected, remaining=remaining, **{"class":group}))
    if previous:
        require(previous["unit"] == unit, "Capacity units changed.", 409)
        for old in previous["windows"]:
            if old["endsAt"] <= ctx.now:
                continue
            current = next((w for w in windows if w["id"] == old["id"]), None)
            require(current and all(old[key] == current[key] for key in ("class", "startsAt", "endsAt"))
                    and current["observedAt"] >= old["observedAt"], "Active window mismatch.", 409)
    return ctx.save("capacity", provider, dict(unit=unit, domains=domains, required=required, windows=windows),
                    expected=data.get("revision", 0), global_scope=True)


def package(ctx, data):
    # The package survives backup even when the transport receipt is excluded.
    key = saved_key("package", ctx.domain, ctx.user, ctx.token)
    prior = ctx.get("importPackage", key, optional=True)
    entries = data["entries"]
    source, rights = identifier(data["source"]), identifier(data["rights"])
    valid = isinstance(entries, list) and 0 < len(entries) <= 10000 and digest(entries) == data["digest"]
    if prior is not None:
        require(valid and (prior["digest"], prior["source"], prior["rights"]) == (data["digest"], source, rights),
                "Package registration differs from the original request.", 409)
        row = prior
    else:
        require(valid, "Invalid package.")
        evidence_rows(ctx, [source, rights], available=True)
        evidence_rows(ctx, [rights], available=True, right="retain")
        row = ctx.save("importPackage", key, dict(entries=entries, digest=data["digest"],
                       source=source, rights=rights, status="registered"))
    return {k: v for k, v in row.items() if k != "entries"}


def targets(ctx, data):
    store = Intake(ctx)
    limit = int(data.get("limit", 30))
    require(1 <= limit <= 100, "Invalid limit.")
    items = []
    cursor = data.get("cursor")
    while True:
        page = store.list_targets(cursor=cursor, limit=limit)
        for work in page["targets"]:
            if work["dimensions"]["accessScope"] != ctx.domain:
                continue
            if len(items) == limit:
                return {"items":items, "next":items[-1]["id"]}
            ranked = ctx.get("priority", work["id"], optional=True)
            explanation = effective_priority(ranked, default_policy(), now=ctx.now) if ranked else None
            items.append(dict(work, revision=ranked["revision"] if ranked else 1, assessment=explanation))
        cursor = page["nextCursor"]
        if not cursor:
            return {"items":items, "next":None}


def handle(ctx, data):
    if ctx.op == "A27":
        from v1_workers import claim
        return claim(ctx, data)
    if ctx.op == "A28":
        return targets(ctx, data)
    delegated = (ctx.op in {"A26", "A29"} and ctx.actor.get("kind") == "agent"
                 and ctx.actor.get("editorialRole") == "author" and ctx.op in ctx.actor.get("actions", ()))
    require(ctx.admin or delegated, "Founder or delegated author authorization required.", 403)
    if ctx.op == "A25":
        return observe(ctx, data)
    if ctx.op == "A26":
        return package(ctx, data)

    def check_reservations():
        require(not any(r["status"] in ("uncertain", "reserved") for r in reservations(ctx)),
                "Reconcile active attempts before import.", 409)

    items = sequence(data, "items")
    for item in items:
        item["target"]["accessScope"] = ctx.domain
    try:
        # Preserve existing founder checkpoints. A delegated stream cannot
        # terminate or replay another principal's request import.
        scope = [ctx.domain, identifier(data["programme"])]
        if not ctx.admin:
            scope.append(ctx.user)
        return Intake(ctx).import_page(digest(scope), str(number(data, "revision", minimum=1)),
                                       data.get("cursor"), data.get("nextCursor"), items,
                                       before_new_page=check_reservations)
    except Conflict as error:
        raise Problem(409, str(error)) from None

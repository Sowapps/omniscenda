"""Persist the schedule and one-shot receipts independently of the transfer process."""
from v1_core import Context, Problem, identifier, new_id, require
from v1_administration import binding, signal, observed
from v1_accounts import authorize, account_status
from v1_operations import pagination


def mode(ctx):
    row = ctx.get("exchangeMode", "scheduler", optional=True, global_scope=True)
    instance = binding(ctx.home)["instance"]
    require(not row or (row["domain"] == ctx.domain and row.get("instance") == instance),
            "Reconcile the exchange instance and domain.", 409)
    return row or {"automatic": True, "revision": 0, "instance": instance}


def local(ctx, row):
    require(row["instance"] == binding(ctx.home)["instance"], "Wrong transfer instance.", 409)
    return row


def pending(ctx):
    return next((local(ctx, row) for state in ("running", "pending")
                 for _, row in ctx.scan("transfer", status=state)), None)


def transfer(row):
    return dict(transfer=row["id"], status=row["status"], updated=row["updated"],
                result=row.get("result")) if row else None


def view(ctx, row):
    return dict(automatic=row["automatic"], revision=row["revision"], active=transfer(pending(ctx)),
                pinned=row.get("pinned"))


def catalogue(exchange, data):
    from knowledge_exchange import Catalogue, Refused
    from v1_core import digest
    limit, cursor = pagination(data)
    try:
        path = exchange.current()
        rows = sorted(Catalogue(path, exchange.origin).lights(verify=True), key=lambda row: row["id"])
    except (Refused, OSError, ValueError, KeyError, RuntimeError):
        raise Problem(503, "Selected edition unavailable.") from None
    edition = digest(rows)
    require(not cursor or "edition" in data, "Supply the edition on subsequent pages.")
    require(data.get("edition", edition) == edition, "The catalogue changed. Restart the inventory.", 409)
    require(cursor <= len(rows), "Invalid page.")
    return dict(edition=edition, items=rows[cursor:cursor + limit], total=len(rows),
                next=cursor + limit if cursor + limit < len(rows) else None)


def revision(ctx, data):
    row = mode(ctx)
    require(row["revision"] == data["revision"], "The schedule changed.", 409)
    return row


def control(ctx, data):
    from knowledge_exchange import Exchange
    if ctx.op == "H06":
        return catalogue(Exchange(ctx.home), data)
    if ctx.op == "H03":
        info = signal(ctx.home, "exchange-health.json")
        if info.get("instance") != data["instance"]:
            info = {}
        health = observed(info, ctx.now)
        out = dict(view(ctx, mode(ctx)), instance=data["instance"], service=health)
        for key in ("received", "sent", "failed", "waiting", "conflicts", "commit", "remote", "edition",
                    "observed", "observedCommit", "sentCommit", "sending",
                    "source", "receivedFrom", "sentTo", "busy", "automatic", "problem"):
            health[key] = info.get(key)
        if "transfer" in data:
            out["receipt"] = transfer(local(ctx, ctx.get("transfer", identifier(data["transfer"]))))
        return out
    row = revision(ctx, data)
    if ctx.op == "H04":
        if row["automatic"] == data["automatic"]:
            return view(ctx, row)
        require(not row.get("deploying"), "Version switch in progress.", 409)
        return view(ctx, ctx.save("exchangeMode", "scheduler",
                                 dict(automatic=data["automatic"], instance=data["instance"]), row["revision"]))
    require(not row.get("deploying") and not row.get("pinned"), "Resume the pinned edition explicitly.", 409)
    require(not pending(ctx), "A transfer is already scheduled.", 409)
    return transfer(ctx.save("transfer", new_id("transfer"),
                    dict(status="pending", instance=data["instance"], supervisor=ctx.user,
                         schedule=row["revision"])))


def recheck(ctx, config, row, op):
    """The worker cannot keep a stale API grant alive."""
    require(row["instance"] == config["instance"], "Wrong instance.", 403)
    status = account_status(ctx, config["identityRef"])
    require(status.get("actorId") == row["supervisor"] and not status.get("keyRequired"),
            "Supervisor binding changed.", 403)
    authorize(Context(ctx.db, ctx.home, {"id": row["supervisor"]}, op, ctx.domain, ctx.now))


def configured(home):
    return (home / "administration.json").exists()


def installation(home, exchange):
    config = binding(home)
    require(config.get("knowledgeHome") == exchange.folder, "Wrong knowledge folder.", 409)
    return config


def store(service, change, readonly=False):
    config = installation(service.home, service.exchange)
    def bound(ctx):
        scoped = Context(ctx.db, ctx.home, ctx.actor, ctx.op, config["domain"], ctx.now)
        return change(scoped, config)
    return service.store(bound, readonly=readonly)


def automatic(service):
    if not configured(service.home):
        if not (service.home / "application.sqlite").is_file():
            return True
        # A binding removed during maintenance must never undo a durable pause.
        return service.store(lambda ctx: (ctx.get("exchangeMode", "scheduler", optional=True,
                              global_scope=True) or {}).get("automatic", True), readonly=True)
    return store(service, lambda ctx, config: mode(ctx)["automatic"], readonly=True)


def finish(ctx, row, status, result):
    local(ctx, row)
    ctx.save("transfer", row["id"], dict(row, status=status, result=result), row["revision"])


def claim(ctx, config):
    row = pending(ctx)
    if row is None:
        return None
    if row["status"] == "running":
        # The exchange role has a single process lock. A lost result is never replayed blindly.
        finish(ctx, row, "interrupted", "check-current-edition")
        return None
    try:
        recheck(ctx, config, row, "H05")
        require(mode(ctx)["revision"] == row["schedule"], "Changed schedule.", 409)
    except Problem:
        finish(ctx, row, "refused", "authority-or-schedule-changed")
        return None
    return ctx.save("transfer", row["id"], dict(row, status="running"), row["revision"])


def process(service):
    row = store(service, claim)
    if row is None:
        return False
    if not service.exchange_enabled():
        status, result = "refused", "exchange-disabled"
    else:
        outcome = service.trade("receive", manual=True)
        state = service.exchange.status()
        if outcome is None:
            status, result = "failed", "receive-error"
        elif state.get("conflicts") or state.get("aside"):
            status, result = "conflict", "review-required"
        else:
            status, result = "completed", "changed" if outcome else "unchanged"
    store(service, lambda ctx, config: finish(ctx, row, status, result))
    return True

"""Operations bound to an installation and its designated supervisor."""
import json
import os
import stat

from storage_path import storage_path
from v1_accounts import account_status
from v1_core import Problem, identifier, require
from v1_supervision import is_supervisor


def private_text(path):
    path = storage_path(path)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, encoding="utf-8", mode="r") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_mode & 0o077 or info.st_nlink != 1 or info.st_size > 16384):
            raise ValueError("An owner-only private file is required.")
        return stream.read().strip()


def binding(home):
    try:
        config = json.loads(private_text(home / "administration.json"))
        result = {key: identifier(config[key]) for key in ("instance", "domain", "identityRef", "observer")}
        if "knowledgeHome" in config:
            result["knowledgeHome"] = storage_path(config["knowledgeHome"])
        return result
    except (OSError, KeyError, ValueError, TypeError, Problem) as exc:
        raise Problem(503, "Administration is not configured.") from exc


def handle(ctx, data):
    config = binding(ctx.home)
    require(ctx.domain == config["domain"] and data["instance"] == config["instance"],
            "Unexpected instance or domain.", 409)
    if ctx.op == "H01":
        require(data["identityRef"] == config["identityRef"], "Unexpected reference.", 403)
        if not is_supervisor(ctx.actor):
            require(ctx.actor["kind"] == "service" and ctx.user == config["observer"],
                    "Dedicated lookup authority required.", 403)
    else:
        require(is_supervisor(ctx.actor), "Named supervisor required.", 403)
    status = account_status(ctx, config["identityRef"])
    if is_supervisor(ctx.actor):
        require(status.get("actorId") == ctx.user, "Unexpected supervisor.", 403)
    if ctx.op == "H01":
        return {"instance": config["instance"], "domain": ctx.domain, **status}
    if ctx.op == "H02":
        return diagnostics(ctx, data)
    if ctx.op in {"H07", "H08"}:
        from releases import request
        return request(ctx, data)
    if ctx.op in {"H03", "H04", "H05", "H06"}:
        from knowledge_exchange import Exchange
        require(config.get("knowledgeHome") == Exchange(ctx.home).folder, "Wrong knowledge folder.", 409)
        from exchange_control import control
        return control(ctx, data)
    raise Problem(403, "Unknown operation.")


def signal(home, name):
    """Missing, unreadable and stale telemetry cannot establish health."""
    try:
        row = json.loads(private_text(home / name))
        return row if isinstance(row, dict) and type(row.get("seen")) is int else {}
    except (OSError, ValueError):
        return {}


def observed(row, now):
    seen = row.get("seen")
    if seen is None or not 0 <= now - seen <= 300:
        return {"state": "unknown", "seen": seen}
    return {"state": "stopped" if row.get("stopped") else "running", "seen": seen}


def diagnostics(ctx, data):
    from v1_operations import system_health
    from v1_titles import SIGN
    seconds = int(data.get("seconds", 3600))
    require(1 <= seconds <= 86400, "Use a lookback of one second to a day.")
    since = ctx.now - seconds
    rows = ctx.db.execute(
        """SELECT at,operation,result FROM audit WHERE domain=? AND at BETWEEN ? AND ?
           AND result>=400 ORDER BY seq DESC LIMIT 51""", (ctx.domain, since, ctx.now)).fetchall()
    # No raw messages, arguments, URLs, credential or account identifiers.
    def local_signal(name):
        row = signal(ctx.home, name)
        return row if row.get("instance") == data["instance"] else {}
    writer = local_signal(SIGN)
    live = observed(writer, ctx.now)
    usage = writer.get("windows")
    measured = writer.get("measured")
    quota = None
    if (live["state"] == "running" and isinstance(usage, dict) and type(measured) is int
            and 0 <= ctx.now - measured <= 900):
        quota = [{"minutes": int(k), "usedPercent": v["used"], "renewal": v["renews"]}
                 for k, v in usage.items() if k.isdecimal() and len(k) <= 6 and isinstance(v, dict)
                 and type(v.get("used")) in (float, int) and 0 <= v["used"] <= 100
                 and type(v.get("renews")) is int and v["renews"] > ctx.now] or None
    decoder = local_signal("decoder-health.json")
    exchange = local_signal("exchange-health.json")
    scheduler = local_signal("scheduler-health.json")
    schedule = observed(scheduler, ctx.now)
    if schedule["state"] == "running" and scheduler.get("read") is not True:
        schedule["state"] = "failed" if scheduler.get("read") is False else "unknown"
    components = {"repository": system_health(ctx, {})["dependencies"]["repository"],
                  "scheduler": schedule,
                  "writer": live, "exchange": observed(exchange, ctx.now),
                  "decoder": observed(decoder, ctx.now)}
    if live["state"] == "running":
        live.update(working=writer.get("writing"), providerAvailable=writer.get("model"))
    if components["decoder"]["state"] == "running":
        components["decoder"]["state"] = "healthy" if decoder.get("healthy") is True else "failed"
    for name in ("received", "sent", "failed"):
        if type(exchange.get(name)) is int:
            components["exchange"][name] = exchange[name]
    return dict(instance=data["instance"], domain=ctx.domain, observed=ctx.now, since=since,
                components=components, providerWindows=quota, measured=measured, truncated=len(rows)>50,
                errors=[dict(at=r["at"], operation=r["operation"], status=r["result"]) for r in rows[:50]],
                coverage="application-audit-only")

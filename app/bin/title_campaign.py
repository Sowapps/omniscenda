"""Authorized title campaigns. All state changes share the OS queue transaction."""
from collections import Counter

from v1_core import Context, Problem, identifier, require
import v1_titles as titles

KIND = "acquisitionCampaign"


def register(ctx, spec):
    require(ctx.actor["kind"] == "service" and ctx.op == "service" and ctx.domain == "general",
            "Private local service command required", 403)
    require(isinstance(spec, dict) and set(spec) == {"name", "until", "recover", "waves"}, "Invalid campaign fields")
    key = identifier(spec["name"])
    require(type(spec["until"]) is int and isinstance(spec["recover"],list)
            and all(isinstance(item,dict) and type(item.get("revision")) is int for item in spec["recover"]),
            "Invalid deadline or recovery revision")
    previous = ctx.get(KIND, key, optional=True)
    if previous:
        require(previous["spec"] == spec, "Campaign name already used", 409)
        return previous
    require(type(spec["until"]) is int and ctx.now < spec["until"] <= ctx.now + titles.HORIZON,
            "Give a future intake deadline within a year")
    require(not any(ctx.scan(KIND, status="active")), "A campaign is already active", 409)
    waves, requests = spec["waves"], spec["recover"]
    require(isinstance(waves, list) and isinstance(requests, list) and (waves or requests), "Supply work")
    names = []
    for wave in waves:
        require(isinstance(wave, list) and titles.titles({"titles":wave}) == wave, "Invalid wave")
        names.extend(wave)
    original = []
    for item in requests:
        require(isinstance(item, dict) and set(item) == {"id","title","revision"}, "Pin each recovery")
        row = ctx.get(titles.KIND, item["id"])
        require(row["revision"] == item["revision"] and row["title"] == item["title"]
                and row["status"] in ("interrupted","choice") and not any(
                    row.get(flag) for flag in ("about","stop","move","complete","target")),
                "Only unchanged, unfinished new subjects may resume", 409)
        names.append(row["title"])
        original.append(row)
    unique = set(map(titles.plain, names))
    pinned = {v["id"] for v in original}
    require(len(unique) == len(names), "Repeated subject")
    current = list(titles.active(ctx))
    require(not any(titles.plain(r["title"]) in unique and r["id"] not in pinned for r in current),
            "A requested title is already open", 409)
    require(len(current) + sum(r["status"]=="interrupted" for r in original)
            <= titles.WAITING, "Insufficient queue space")
    known = list(titles.published(titles.catalogue(ctx.home)))
    precise = {r["title"] for r in original if r.get("meaning")}
    for name in names:
        if name not in precise:
            titles.reject_published(known, name, require)
    for row in original:
        # Keep the request and its existing study. No supervisor-supplied meaning.
        queued = dict(row, status="queued", at=ctx.now, reason="", begun=True)
        if row["status"] == "choice":
            queued["priorChoices"] = queued.pop("choices")
        ctx.save(titles.KIND, row["id"], queued, row["revision"])
    return ctx.save(KIND, key, dict(status="active" if waves else "supplied", spec=spec, cursor=0, started=ctx.now,
                                     ids=[r["id"] for r in original], batches=[], excluded=[]))


def summarize(ctx, key):
    campaign = ctx.get(KIND,key)
    rows = [ctx.get(titles.KIND, item) for item in campaign["ids"]]
    return dict(name=key, status=campaign["status"], counts=Counter(r["status"] for r in rows),
                started=campaign["started"], until=campaign["spec"]["until"],
                recoveries=[r["id"] for r in campaign["spec"]["recover"]],
                authorized=len(campaign["spec"]["recover"])+sum(map(len,campaign["spec"]["waves"])),
                remainingWaves=len(campaign["spec"]["waves"]) - campaign["cursor"],
                batches=campaign["batches"], excluded=campaign["excluded"], rows=[titles.view(r) for r in rows])


def current(ctx):
    return next((r for _,r in ctx.scan(KIND, status="active")), None)


def advance(ctx, capacity, windows, ready, running):
    """Release one explicitly authorized batch, never an inferred extension."""
    campaign = current(ctx)
    if not campaign:
        return "finite"
    spec, cursor = campaign["spec"], campaign["cursor"]
    if cursor == len(spec["waves"]) or ctx.now >= spec["until"]:
        state = "supplied" if cursor == len(spec["waves"]) else "expired"
        ctx.save(KIND, campaign["id"], dict(campaign,status=state), campaign["revision"])
        return state
    if not capacity:
        return "pressure"
    if any(w["used"] >= 100 and w.get("renews",ctx.now+1) > ctx.now for w in (windows or {}).values()):
        return "quota"
    # One ready title per spare place, adjusted for the last observed delivery rate.
    remaining = spec["until"] - ctx.now
    size = len(campaign["ids"])
    target = max(1,capacity-running)
    if size:
        completed = sum(ctx.get(titles.KIND, k)["status"] == "delivered" for k in campaign["ids"][-titles.LIMIT:])
        if completed:
            target = min(target, max(1, remaining * completed // max(1,ctx.now-campaign["started"])))
    if ready >= target:
        return "buffered"
    wave = spec["waves"][cursor]
    offset = campaign.get("offset",0)
    submit = Context(ctx.db,ctx.home,ctx.actor,"K02",ctx.domain,ctx.now)
    # A title can be covered by another instance between approval and intake.
    # Keep unrelated titles moving, and make the exclusion visible separately.
    known = list(titles.published(titles.catalogue(ctx.home)))
    opened = list(titles.active(ctx))
    busy = {titles.plain(row["title"]) for row in opened}
    room = titles.WAITING - len(opened)
    if room <= 0:
        return "queue-full"
    accepted, excluded = [], []
    for name in wave[offset:]:
        if len(accepted) >= room:
            break
        offset += 1
        try:
            require(titles.plain(name) not in busy, "Already open", 409)
            titles.reject_published(known,name,require)
        except Problem as conflict:
            excluded.append(dict(title=name,reason=titles.readable(conflict)))
        else:
            accepted.append(name)
    ids = []
    if accepted:
        result = titles.handle(submit, {"titles":accepted})
        ids = [row["id"] for row in result["items"]]
    if offset == len(wave):
        cursor, offset = cursor+1, 0
    updated = dict(campaign, cursor=cursor, offset=offset, ids=campaign["ids"]+ids, excluded=campaign["excluded"]+excluded,
                   batches=campaign["batches"]+[dict(at=ctx.now, ids=ids, target=target, ready=ready)])
    if cursor == len(spec["waves"]):
        updated["status"] = "supplied"
    ctx.save(KIND,campaign["id"],updated,campaign["revision"])
    return "supplied-wave"


def command(service, operation, value):
    """Local operator entry. Dispatch and editorial work stay in the normal OS writer."""
    if operation == "report":
        return service.store(lambda ctx:summarize(ctx, identifier(value)),readonly=True)
    require(operation == "submit", "Expected submit or report")
    saved = service.store(lambda ctx:register(ctx, value))
    return dict(name=saved["id"], intake=saved["status"], assigned=len(saved["ids"]),
                remainingWaves=len(saved["spec"]["waves"]) - saved["cursor"])

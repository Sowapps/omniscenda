"""The published knowledges as the people who look after them see them: a sentence to contest, a title to change, a source that moved, two texts to choose from."""
from contextlib import closing

import v1_correction as correction
import v1_titles as titles
from v1_core import identifier, new_id, Problem, require

LISTED = 20      # Names shown of a longer list.
SHOWN = 60       # Sources and conflicts of one answer.
TRANSLATED = "This knowledge has reviewed translations. They must be changed with it."


def published(ctx, key):
    """The edition that readers open now."""
    shown = titles.catalogue(ctx.home)
    dossier = shown.dossiers(only=key).get(key)
    require(dossier is not None and not dossier.withdrawn and dossier.entry["article"]["policy"]["read"], "No readable published knowledge has this address.", 404)
    return shown, dossier


def requests(ctx, key):
    """What was asked on this knowledge, the last one first."""
    rows = [row for _, row in ctx.scan(titles.KIND) if key in (row.get("target"), row.get("article"))]
    return sorted(rows, key=lambda row: -row["updated"])


def free(ctx, key):
    """One change at a time on one knowledge, so that none is written on an edition that another one replaces."""
    require(not any(row["status"] in titles.OPEN for row in requests(ctx, key)), "A request on this knowledge is already waiting.", 409)
    require(sum(row["status"] in titles.OPEN for _, row in ctx.scan(titles.KIND)) < titles.WAITING, f"At most {titles.WAITING} titles can wait at the same time.", 409)


def ask(ctx, key, title, **fields):
    free(ctx, key)
    return titles.view(ctx.save(titles.KIND, new_id("title"), dict(status="queued", title=title, at=ctx.now, target=key, **fields)))


def sheet(ctx, key):
    _, dossier = published(ctx, key)
    record = dossier.entry["article"]
    return dict(id=key, title=record["title"], revision=record["revision"], lang=record["lang"], group=dossier.meta["group"], sentences=correction.shown(record),
                sources=[dict(id=source["id"], title=source["title"].split(" · ")[0], address=correction.address(source)) for source in record["sources"]],
                requests=[titles.view(row) for row in requests(ctx, key)[:LISTED]], service=titles.service(ctx), now=ctx.now)


def contest(ctx, key, data):
    """A sentence that a person finds wrong. It becomes a request, and nothing changes in the text without a proof."""
    _, dossier = published(ctx, key)
    record = dossier.entry["article"]
    require(record["lang"] == "fr", "Only a French edition can be corrected by this service.", 409)
    require(not any(record.get("variants", {}).values()), TRANSLATED, 409)
    sentence, why, number = data.get("sentence"), data.get("why"), data.get("number")
    require(isinstance(sentence, str) and 0 < len(sentence) <= correction.LENGTH, f"Give one sentence of the text, {correction.LENGTH} characters at most.")
    require(isinstance(why, str) and 10 <= len(why.strip()) <= correction.WHY, f"Say in 10 to {correction.WHY} characters what is wrong.")
    require(type(data.get("revision")) is int and type(number) is int, "Give the current revision and the number of the sentence.")
    require(data["revision"] == record["revision"] and correction.find(record, sentence, number), "The text has changed. Choose the sentence again.", 409)
    return ask(ctx, key, record["title"], edition=record["revision"], contest=dict(number=number, sentence=sentence, why=" ".join(why.split())))


# Another title

def forms(dossier):
    return dossier.links.get("names", {}).get("forms", [])


def effects(ctx, key, data):
    """What another title touches, before anyone decides. `taken` refuses it, `bears` asks the person whether both subjects really differ."""
    shown, dossier = published(ctx, key)
    record, (title,) = dossier.entry["article"], titles.titles(dict(title=data.get("title")))
    require(title != record["title"], "This is already its title.", 409)
    plain, place, dossiers, opens = titles.plain, titles.address(title), shown.dossiers(), []
    require(place, "Give a title with letters or figures.")
    taken, bears = titles.taken(dossiers, key, title)
    twin = titles.shared(dossiers, key)
    taken = taken or twin
    for other, d in dossiers.items():
        if other == key or d.withdrawn:
            continue
        if any(row[2] == key for found in d.links.get("texts", {}).values() for row in found) or key in getattr(d, "row", {}).get("targets", ()):
            opens.append(dict(id=other, title=d.title))
    waiting = any(row["status"] in titles.OPEN and titles.named(title) in titles.claimed(row) for _, row in ctx.scan(titles.KIND))
    return dict(id=key, revision=record["revision"], former=record["title"], title=title, address=f"/{record['lang']}/wiki/{place}", formerAddress=None if twin else f"/{record['lang']}/wiki/{titles.address(record['title'])}", taken=taken, waiting=waiting, bears=bears[:LISTED],
                opens=sorted(opens, key=lambda row: plain(row["title"]))[:LISTED], count=len(opens), names=list(dict.fromkeys([record["title"], *forms(dossier)]))[:LISTED],
                translated=any(record.get("variants", {}).get("title", [])))


def rename(ctx, key, data):
    found = effects(ctx, key, data)
    require(data.get("revision") == found["revision"], "The knowledge has changed. Look at the effects again.", 409)
    require(found["taken"] is None, "This title already leads to « " + (found["taken"] or {}).get("title", "") + " ».", 409)
    require(not found["waiting"], "A request for this title is already waiting.", 409)
    require(not found["translated"], TRANSLATED, 409)
    require(not found["bears"] or data.get("apart") is True, "This is another name of « " + ", ".join(row["title"] for row in found["bears"][:3]) + " ». Confirm that both subjects differ.", 409)
    _, dossier = published(ctx, key)
    return ask(ctx, key, found["former"], edition=found["revision"], move=dict(title=found["title"], group=dossier.meta["group"], meaning=""))


# The pages that the texts cite

def moved(ctx):
    """The cited pages that disappeared or changed, with every sentence of the passages that cite them. A sentence decided since then leaves the list."""
    from knowledge_sources import cited, notes, read
    with closing(notes(ctx.home)) as db:
        told = read(db, "WHERE told > 0")  # A new doubt does not hide what was confirmed before.
        visited, last = db.execute("SELECT count(*), max(checked) FROM page").fetchone()
    items = []
    if told:
        decided = {}
        for _, row in ctx.scan(titles.KIND):
            if "contest" in row and row["status"] != "stopped":
                place = (row["target"], row["contest"]["sentence"])
                decided[place] = max(decided.get(place, 0), row["at"])
        dossiers = titles.catalogue(ctx.home).dossiers()
        for key in sorted({key for row in told.values() for key in row["cited"]} & dossiers.keys()):  # Only the texts that cite them are opened.
            dossier = dossiers[key]
            if dossier.withdrawn:
                continue
            record = dossier.entry["article"]
            for address in cited({key: dossier}).keys() & told.keys():
                row, ids = told[address], {s["id"] for s in record["sources"] if correction.address(s) == address}
                figures = set(row["lost"])
                sentences = [dict(line, missing=sorted(correction.figures(line["text"]) & figures)) for line, place in zip(correction.shown(record), correction.rows(record))
                             if ids & set(refs(record, place)) and decided.get((key, line["text"]), 0) < row["told"]]  # A check asked before this change says nothing of it.
                sentences.sort(key=lambda line: not line["missing"])  # Those with a figure of the page first.
                if sentences:
                    items.append(dict(address=address, state="gone" if row["state"] == "gone" else "changed", checked=row["checked"], id=key, title=record["title"], revision=record["revision"], lang=record["lang"], sentences=sentences[:LISTED], count=len(sentences)))
    items.sort(key=lambda item: (not item["sentences"][0]["missing"], item["title"]))
    return dict(items=items[:SHOWN], total=len(items), visited=visited, last=last)


def refs(record, place):
    """The works cited by the passage where a sentence stands."""
    return record["facts"][place["fact"]]["refs"] if "fact" in place else record.get("leadRefs", []) if place["part"] == 0 else record["sections"][place["part"] - 1]["refs"]


# Two texts of one knowledge

def conflicts(ctx):
    from knowledge_conflicts import choices, compared, sides
    from knowledge_exchange import Exchange, Refused
    exchange = Exchange(ctx.home)
    found = exchange.conflicts() if exchange.folder.exists() else []
    waiting = {row["settle"]["conflict"]: titles.view(row) for _, row in ctx.scan(titles.KIND) if "settle" in row and row["status"] in titles.OPEN}
    items = []
    for row in found[:SHOWN]:
        try:
            note, aside, shown = sides(exchange, row["folder"])
        except Refused:
            continue  # It was settled a moment ago, or its files are damaged. The exchange tells it.
        texts = compared(aside, shown)
        items.append(dict(id=row["folder"], reason=note["reason"], at=note["at"], choices=choices(aside, shown), waiting=waiting.get(row["folder"]),
                          shown=side(shown, texts[0]), aside=side(aside, texts[1])))
    return dict(items=items, total=len(found))


def side(dossier, sentences):
    return None if dossier is None else dict(id=dossier.identity, title=dossier.title, revision=dossier.revision, origin=dossier.meta["origin"], withdrawn=dossier.withdrawn, sentences=sentences)


def settle(ctx, name, data):
    item = next((row for row in conflicts(ctx)["items"] if row["id"] == name), None)
    require(item is not None, "This conflict is already settled.", 409)
    keep, fields = data.get("keep"), dict(conflict=name, keep=data.get("keep"))
    require(keep in item["choices"], "This conflict cannot be settled that way.", 409)
    if keep == "both":
        (title,) = titles.titles(dict(title=data.get("title")))
        titles.reject_published(list(titles.published(titles.catalogue(ctx.home))), title, lambda condition, reason: require(condition, reason, 409))
        fields["title"] = title
    return ask(ctx, item["shown"]["id"], item["shown"]["title"] or item["aside"]["title"], settle=fields)


def handle(ctx, data):
    require(ctx.domain == "general", "Published knowledges stand in the general domain.")
    if ctx.op == "K10":
        return moved(ctx)
    if ctx.op == "K11":
        return conflicts(ctx)
    act = {"K06": lambda key: sheet(ctx, key), "K07": lambda key: contest(ctx, key, data), "K08": lambda key: effects(ctx, key, data), "K09": lambda key: rename(ctx, key, data),
           "K12": lambda key: settle(ctx, key, data)}.get(ctx.op)
    if act is None:
        raise Problem(404, "Unknown operation.")
    return act(identifier(data.get("id")))

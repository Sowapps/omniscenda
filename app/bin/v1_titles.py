"""Acquisitions asked by their title: list them, launch or schedule them, stop them.

The schedule belongs to the project. Whoever holds the operation sees and drives every row, whatever account created it.
"""
import json
import re
import unicodedata

from v1_core import identifier, new_id, require

KIND = "titleAcquisition"
SIGN = "knowledge-service.json"  # In the private instance, replaced by the service at each sign of life.
OPEN = ("queued", "running", "choice")  # A choice waits for a person. It holds its title and never a place at work.
LIMIT = 24            # Titles in one request.
WAITING = 200         # Open titles at once, so that the page always shows every one of them.
HORIZON = 366 * 86400
SILENT = 300          # Seconds without a sign of the service.


def plain(title):
    """The same subject whatever its apostrophes, capitals or spaces."""
    return " ".join(unicodedata.normalize("NFKC", title).replace("’", "'").casefold().split())


def address(title):
    """The address that the site makes from a title. « Mont Blanc » and « Mont-Blanc » have the same one."""
    text = unicodedata.normalize("NFC", unicodedata.normalize("NFC", title).lower())
    return "-".join("".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in text).split())


def named(title):
    """The key of a title. Two titles with one address are one title, and the signs of « C++ » and « C# » tell them apart."""
    return address(title) or plain(title), "".join(c for c in title if c in "+#")


def claimed(row):
    """The titles that an open request will use: its own, and the one that a rename or a decision gives."""
    return {named(row["title"]), *(named(row[name]["title"]) for name in ("move", "settle") if row.get(name, {}).get("title"))}


def view(row):
    return {key: row[key] for key in ("id", "revision", "status", "title", "at", "owner", "updated", "reason", "article", "seconds", "tokens", "progress", "complete", "meaning", "choices", "about", "target", "contest", "answer", "move", "settle") if key in row}


def service(ctx):
    """What the separate process last said about itself, so that a page never promises what cannot start."""
    path = ctx.home / SIGN
    try:
        row = json.loads(path.read_bytes()) if path.is_file() and not path.is_symlink() else {}
    except (OSError, ValueError):
        row = {}
    seen = row.get("seen", 0)
    return dict(running=ctx.now - seen <= SILENT, seen=seen or None, model=row.get("model"), blockers=row.get("blockers", []), exchange=row.get("exchange"))


def titles(data):
    rows = data.get("titles") or ([data["title"]] if "title" in data else [])
    require(isinstance(rows, list) and 0 < len(rows) <= LIMIT and all(isinstance(t, str) for t in rows), f"Give 1 to {LIMIT} titles.")
    rows = [" ".join(t.split()) for t in rows]
    require(all(0 < len(t) <= 200 and t.isprintable() for t in rows), "Give titles of 200 characters at most.")
    require(len({named(t) for t in rows}) == len(rows), "The same title appears twice.")
    return rows


def catalogue(home):
    from knowledge_exchange import Catalogue, Exchange
    exchange = Exchange(home)
    return Catalogue(exchange.current(), exchange.origin)


def published(catalogue):
    """What readers can open: the title, the language and the number of each edition. Its text stays on the disk."""
    return catalogue.lights()


def matches(rows, title):
    return [row for row in rows if named(row["title"]) == named(title)]


def taken(dossiers, key, title):
    """The knowledge that already leads readers from this title, under its present title or a former one. Other names only look alike and are listed apart."""
    place, alike = address(title), []
    for other, d in dossiers.items():
        if other == key or d.withdrawn:
            continue
        if address(d.title) == place:
            return dict(id=other, title=d.title), alike
        if any(address(name) == place for name in d.links.get("names", {}).get("forms", [])):
            if any(address(version["title"]) == place for version in d.entry["versions"]):
                return dict(id=other, title=d.title, former=True), alike
            alike.append(dict(id=other, title=d.title))
    return None, alike


def shared(dossiers, key):
    """Another knowledge with the same address. The site then gives both a longer one, which no title can rebuild later."""
    place = address(dossiers[key].title)
    return next((dict(id=other, title=d.title) for other, d in dossiers.items() if other != key and not d.withdrawn and address(d.title) == place), None)


def completion(rows, title, check):
    found = matches(rows, title)
    check(bool(found), "No readable published knowledge has this exact title.")
    check(len(found) == 1, "Several readable published knowledges share this title.")
    check(found[0]["lang"] == "fr", "Only a French edition can be completed by this service.")
    return found[0]


def already(title):
    return f"This knowledge is already published as « {title} ». It can be completed."


def reject_published(rows, title, check):
    found = matches(rows, title)
    check(len(found) <= 1, "Several readable published knowledges share this title.")
    if found:
        check(found[0]["lang"] == "fr", "This knowledge is already published. Only a French edition can be completed by this service.")
        check(False, already(found[0]["title"]))


def marked(catalogue):
    marks = json.loads(catalogue.optional("to-complete.json") or b"{}")
    rows = [dict(id=row["id"], title=row["title"], reason=mark["reason"]) for row in published(catalogue)
            if (mark := marks.get(row["id"], {})).get("revision") == row["revision"]
            and mark.get("reason") and row["lang"] == "fr"]
    return sorted(rows, key=lambda row: plain(row["title"]))


def proposed(catalogue, waiting, most=40):
    """Subjects that published texts name and that nobody wrote, the most cited first. A person asks for them: nothing starts from here."""
    from v1_subjects import bare
    if not catalogue.registered():
        return []
    have, found = {bare(plain(title))[0] for title in waiting}, {}
    for key, row in catalogue.registry["rows"].items():  # One row at a time: the whole of them would weigh on each visit of this list.
        if key not in catalogue.withdrawn and row["readable"]:
            have.update(bare(plain(name))[0] for name in [row["title"], *row["links"].get("names", {}).get("forms", [])])
            for name in row.get("missing", []):
                bared = bare(plain(name))[0]
                found.setdefault(bared.rstrip("s"), dict(title=name[0].upper() + name[1:], names=set(), cited=[]))
                found[bared.rstrip("s")]["names"] |= {bared, bared.rstrip("s")}
                found[bared.rstrip("s")]["cited"].append(row["title"])
    found = {key: row for key, row in found.items() if not row["names"] & have}
    best = sorted(found.values(), key=lambda row: (-len(row["cited"]), plain(row["title"])))[:most]
    return [dict(title=row["title"], count=len(row["cited"]), cited=row["cited"][:3]) for row in best]


def handle(ctx, data):
    require(ctx.domain == "general", "New knowledges are acquired in the general domain.")
    if ctx.op == "K01":
        rows = [view(row) for _, row in ctx.scan(KIND)]
        rows.sort(key=lambda row: (row["status"] not in OPEN, row["at"] if row["status"] in OPEN else -row["updated"]))
        ended = sum(row["status"] in OPEN for row in rows)
        shown = catalogue(ctx.home)
        return dict(items=rows[:ended + 200], total=len(rows), service=service(ctx), now=ctx.now, toComplete=marked(shown),
                    proposed=proposed(shown, [row["title"] for row in rows[:ended]]))
    if ctx.op == "K02":
        at = data.get("at", ctx.now)
        require(type(at) is int and ctx.now - 300 <= at <= ctx.now + HORIZON, "Choose a time within a year.")
        wanted = titles(data)
        complete, meaning = data.get("complete", False), precision(data)
        require(type(complete) is bool, "complete must be a boolean.")
        require(not complete or len(wanted) == 1 and ("title" not in data or "titles" not in data), "Give one title to complete.")
        known = list(published(catalogue(ctx.home)))

        def check(condition, reason):
            require(condition, reason, 409)

        fields = {}
        require(meaning is None or not complete and len(wanted) == 1, "A precision goes with one new title.")
        if meaning:
            fields = dict(meaning=meaning)  # The writer compares it with the published knowledges that bear this name.
        elif complete:
            target = completion(known, wanted[0], check)
            wanted = [target["title"]]
            fields = dict(complete=True, target=target["id"])
        else:
            for title in wanted:
                reject_published(known, title, check)
        opened = [row for _, row in ctx.scan(KIND) if row["status"] in OPEN]
        # A question on a published text never holds its title for another subject.
        busy = {title for row in opened if not (meaning and "about" in row) for title in claimed(row)}
        again = [title for title in wanted if named(title) in busy]
        require(not again, "Already waiting: " + ", ".join(again[:3]), 409)
        require(len(opened) + len(wanted) <= WAITING, f"At most {WAITING} titles can wait at the same time.", 409)
        return dict(items=[view(ctx.save(KIND, new_id("title"), dict(status="queued", title=title, at=at, **fields))) for title in wanted], service=service(ctx))
    if ctx.op == "K05":
        from v1_questions import approve
        return approve(ctx, data)
    require(ctx.op in ("K03", "K04"), "Unknown operation.", 404)
    row = ctx.get(KIND, identifier(data.get("id")))
    if ctx.op == "K04":
        return view(ctx.save(KIND, row["id"], answered(ctx, row, data), data["revision"]))
    require(row["status"] in OPEN, "This acquisition is already finished.", 409)
    require(type(data.get("revision")) is int, "Give the current revision.")
    # A running text stops at its next step, and what was written stays for a later resumption.
    status = "stopped" if row["status"] in ("queued", "choice") else "running"
    return view(ctx.save(KIND, row["id"], dict(row, status=status, stop=True, reason="Stopped by request"), data["revision"]))


def join(ctx, question, title, cover, meaning=None, target=None):
    """A writing that a question needs. One already waiting on this subject is joined, never doubled."""
    opened = [row for _, row in ctx.scan(KIND) if row["status"] in OPEN]
    for row in opened:
        # The same name is joined even when a person gave it a precision: at worst the answer says what is missing, and nothing is paid twice.
        same = row.get("target") == target if target else not row.get("complete") and named(row["title"]) == named(title)
        if "about" not in row and "contest" not in row and same:
            covered = dict(cover=cover) if row["status"] == "queued" and "cover" not in row else {}
            return ctx.save(KIND, row["id"], dict(row, **covered, questions=list(dict.fromkeys([*row.get("questions", []), question]))), row["revision"])["id"]
    require(len(opened) < WAITING, f"At most {WAITING} titles can wait at the same time.", 409)
    fields = dict(complete=True, target=target) if target else dict(meaning=meaning)
    return ctx.save(KIND, new_id("title"), dict(status="queued", title=title, at=ctx.now, cover=cover, questions=[question], alone=True, **fields))["id"]


def precision(data):
    text = data.get("meaning")
    if text is None:
        return None
    require(isinstance(text, str), "Give the precision as a text.")
    text = " ".join(text.split())
    require(3 <= len(text) <= 240 and text.isprintable(), "Give a precision of 3 to 240 characters.")
    return text


def answered(ctx, row, data):
    """The choice of a person: one of the meanings shown, or a free precision for a new title."""
    require(row["status"] == "choice", "This request waits for no choice.", 409)
    require(type(data.get("revision")) is int, "Give the current revision.")
    number, meaning = data.get("choice"), precision(data)
    require((number is None) != (meaning is None), "Give one choice or one precision.")
    require(number is None or type(number) is int and 1 <= number <= len(row["choices"]), "Give the number of one choice.")
    rest = {key: value for key, value in row.items() if key not in ("choices", "reason")}
    if "about" not in row:
        return dict(rest, status="queued", at=ctx.now, reason="", meaning=meaning or row["choices"][number - 1]["meaning"])
    require(number is not None, "Choose one of the answers for a published knowledge.")
    chosen = row["choices"][number - 1]
    if chosen.get("keep"):
        return dict(rest, status="stopped", reason="Kept as it is")
    return dict(rest, status="queued", at=ctx.now, reason="", move={key: chosen[key] for key in ("title", "group", "meaning")})


def doubt(ctx, found):
    """A published text that seems to treat a homonym becomes a question. Nothing changes without an answer."""
    if not any(row["status"] == "choice" and row.get("about") == found["id"] for _, row in ctx.scan(KIND)):
        ctx.save(KIND, new_id("title"), dict(status="choice", title=found["title"], at=ctx.now, about=found["id"], target=found["id"], edition=found["revision"],
                                             choices=[found["right"], dict(keep=True)]))


def due(ctx, working=()):
    """The next title to acquire. A run that was cut comes first, because its text is already paid, then what a person waits for: a question or a contested sentence."""
    everything = [row for _, row in ctx.scan(KIND)]
    held = {row.get("target") for row in everything if row["id"] in working} - {None}  # Two changes of one knowledge never run together.
    rows = [row for row in everything if row["id"] not in working and row.get("target") not in held and (row["status"] == "running" or row["status"] == "queued" and row["at"] <= ctx.now)]
    return min(rows, key=lambda row: (row["status"] != "running", not row.get("begun"), not (row.get("questions") or row.get("contest")), row["at"], row["id"]), default=None)


def readable(reason):
    """One short line for a page, without a path of the host."""
    return re.sub(r"/(?:[\w.-]+/)+[\w.-]*", "…", " ".join(str(reason).split()))[:300]

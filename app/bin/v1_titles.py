"""Acquisitions asked by their title: list them, launch or schedule them, stop them.

The schedule belongs to the project. Whoever holds the operation sees and drives every row, whatever account created it.
"""
import heapq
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


def view(row):
    if row.get("move") and row.get("reason"):
        # Resolve the original child title before omitting the private move.
        row = dict(row, reason=duplicate_reason(row) or row["reason"])
    return {key: row[key] for key in ("id", "revision", "status", "title", "at", "owner", "updated", "started", "reason", "article", "seconds", "tokens", "progress", "complete", "meaning", "choices", "about") if key in row}


def last_sign(home):
    path = home / SIGN
    try:
        return json.loads(path.read_bytes()) if path.is_file() and not path.is_symlink() else {}
    except (OSError, ValueError):
        return {}


def service(ctx):
    """What the separate process last said about itself, so that a page never promises what cannot start."""
    row = last_sign(ctx.home)
    seen = row.get("seen", 0)
    return dict(running=not row.get("stopped") and ctx.now - seen <= SILENT, seen=seen or None, model=row.get("model"), blockers=row.get("blockers", []), exchange=row.get("exchange"))


def titles(data):
    rows = data.get("titles") or ([data["title"]] if "title" in data else [])
    require(isinstance(rows, list) and 0 < len(rows) <= LIMIT and all(isinstance(t, str) for t in rows), f"Give 1 to {LIMIT} titles.")
    rows = [" ".join(t.split()) for t in rows]
    require(all(0 < len(t) <= 200 and t.isprintable() for t in rows), "Give titles of 200 characters at most.")
    require(len({plain(t) for t in rows}) == len(rows), "The same title appears twice.")
    return rows


def catalogue(home):
    from knowledge_exchange import Catalogue, Exchange
    exchange = Exchange(home)
    return Catalogue(exchange.current(), exchange.origin)


def published(catalogue):
    """What readers can open: the title, the language and the number of each edition. Its text stays on the disk."""
    return catalogue.lights()


def matches(rows, title):
    return [row for row in rows if plain(row["title"]) == plain(title)]


def completion(rows, title, check):
    found = matches(rows, title)
    check(bool(found), "No readable published knowledge has this exact title.")
    check(len(found) == 1, "Several readable published knowledges share this title.")
    check(found[0]["lang"] == "fr", "Only a French edition can be completed by this service.")
    return found[0]


def already(title):
    return f"This knowledge is already published as « {title} ». It can be completed."


def existing_title(reason, *, raw=False):
    # Parse only the complete receipt produced by already().
    prefix, suffix = already("").split("« ", 1)
    start = prefix + "« "
    if reason.startswith(start) and reason.endswith(suffix):
        name = reason[len(start):-len(suffix)]
        if name and (raw or "…" not in name) and already(name) == reason:
            return name
    return None


REASON_LIMIT = 300
VERIFY_CATALOGUE = "Possible duplicate. Check the catalogue before resuming."
OTHER_EDITION = "This knowledge is already published. Only a French edition can be completed by this service."


def published_receipt(reason):
    return reason == OTHER_EDITION or existing_title(reason or "", raw=True) is not None


def duplicate_reason(row):
    """Accept the exact legacy prefix only. Never infer a title at the truncation boundary."""
    reason = row.get("reason") or ""
    if not reason or reason == VERIFY_CATALOGUE:
        return reason or None
    name = row["move"]["title"] if row.get("move") else row["title"]
    message = reason
    if ": " in name:
        legacy = readable(name.split(": ", 1)[1] + ": ") + " "
        message = reason.removeprefix(legacy)
    if len(reason) == REASON_LIMIT and message.startswith("This knowledge is already published"):
        return VERIFY_CATALOGUE
    return message if published_receipt(message) else None


def reject_published(rows, title, check):
    found = matches(rows, title)
    check(len(found) <= 1, "Several readable published knowledges share this title.")
    if found:
        check(found[0]["lang"] == "fr", OTHER_EDITION)
        check(False, already(found[0]["title"]))


def marked(catalogue):
    marks = json.loads(catalogue.optional("to-complete.json") or b"{}")
    rows = [dict(id=row["id"], title=row["title"], reason=mark["reason"]) for row in published(catalogue)
            if (mark := marks.get(row["id"], {})).get("revision") == row["revision"]
            and mark.get("reason") and row["lang"] == "fr"]
    return sorted(rows, key=lambda row: plain(row["title"]))


def active(ctx, statuses=OPEN):
    """Use the queue index. Admission priority is applied separately."""
    # A question joins the earliest matching request even after a rename.
    streams = (ctx.scan(KIND, status=status) for status in statuses)
    for _, row in heapq.merge(*streams, key=lambda pair: pair[0]):
        yield row


def handle(ctx, data):
    require(ctx.domain == "general", "New knowledges are acquired in the general domain.")
    if ctx.op == "K01":
        rows = [view(row) for _, row in ctx.scan(KIND)]
        rows.sort(key=lambda row: (row["status"] not in OPEN, row["at"] if row["status"] in OPEN else -row["updated"]))
        ended = sum(row["status"] in OPEN for row in rows)
        return dict(items=rows[:ended + 200], total=len(rows), service=service(ctx), now=ctx.now, toComplete=marked(catalogue(ctx.home)))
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
        opened = list(active(ctx))
        # A question on a published text never holds its title for another subject.
        busy = {plain(row["title"]) for row in opened if not (meaning and "about" in row)}
        again = [title for title in wanted if plain(title) in busy]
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
    opened = list(active(ctx))
    for row in opened:
        # The same name is joined even when a person gave it a precision: at worst the answer says what is missing, and nothing is paid twice.
        same = row.get("target") == target if target else not row.get("complete") and plain(row["title"]) == plain(title)
        if "about" not in row and same:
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
    if not any(row.get("about") == found["id"] for row in active(ctx, ("choice",))):
        ctx.save(KIND, new_id("title"), dict(status="choice", title=found["title"], at=ctx.now, about=found["id"], target=found["id"], edition=found["revision"],
                                             choices=[found["right"], dict(keep=True)]))


def queue_state(rows, now, working=()):
    """Count eligible and future rows in the same indexed pass as selection."""
    first = None
    ready = future = 0
    revisions = {}
    for row in rows:
        if row["status"] not in ("running", "queued") or row["id"] in working:
            continue
        revisions[row["id"]] = row["revision"]
        if row["status"] != "running" and row["at"] > now:
            future += 1
            continue
        ready += 1
        rank = (row["status"] != "running", not row.get("begun"), not row.get("questions"), row["at"], row["id"])
        if first is None or rank < best:
            first, best = row, rank
    return first, ready, future, revisions


def waiting(ctx, working=()):
    return queue_state(active(ctx, ("running", "queued")), ctx.now, working)


def due(ctx, working=()):
    return waiting(ctx, working)[0]


def readable(reason):
    """One short line for a page, without a path of the host."""
    return re.sub(r"/(?:[\w.-]+/)+[\w.-]*", "…", " ".join(str(reason).split()))[:REASON_LIMIT]

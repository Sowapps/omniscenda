"""A real question: which published knowledges answer it, what is missing, and a short answer written from them alone.

The program searches, numbers, limits and checks. Three roles of the model read or write: the documentalist, the answer writer and the
answer checker. Each one is a separate call. The words of the question never leave the private store of the instance.
"""
from collections import Counter
from collections.abc import Mapping
import math
import re
import unicodedata

from v1_core import canonical, require
from v1_layout import PARAGRAPH
from v1_research import TEXT, choice, many, obj
from v1_subjects import INTEGER, UNTRUSTED, bare, sentence
import v1_titles as titles

KIND = "question"
ASKING = frozenset("ou quand qui que quoi comment pourquoi combien quel quelle quels quelles est peut faut where when who whom whose what which why how is are does do can".split())
ALONE = 3         # Writings that one question starts without a choice.
POINTS = 6        # Points of one question.
NEAR = 8          # Knowledges shown to the documentalist.
BEST = 4          # Passages of each of them.
SHOWN = 24_000    # Characters of all these passages.
WHOLE = 60_000    # Characters of the knowledges given to the answer writer.
DAILY = 5         # Questions a day of a person who cannot launch a writing.
SENTENCES = 14    # Sentences of one answer.
TRIES = 5         # Faults of the host or of the model before a question is left.
MOVING = ("queued", "reading", "writing")  # What the service still has to do.
PERSONAL = re.compile(r"\b(?:je|moi|mon|ma|mes|nous|notre|nos)\b|\bj['’]|@|\d{6,}", re.I)
EMPTY = frozenset("alors apres au aucun aussi autre aux avant avec avoir ca car ce cela celle celui ces cet cette chaque chez comme comment dans de des "
                  "donc dont du elle elles en encore entre est et etait etre eux fait faire fois font il ils je la le les leur leurs lui ma mais me meme mes moi "
                  "mon ne nos notre nous on ont ou par parce pas peu peut plus pour pourquoi pouvoir quand que quel quelle quelles quels qui quoi sa sans se ses "
                  "si son sont sous sur ta te tes toi ton tous tout toute toutes tres tu un une vers voici voila vos votre vous "
                  "about and are can does for from how into is its of that the their there these this what when where which who why with difference".split())

DOCUMENTALIST = (
    "You are the documentalist of a French encyclopedia. " + UNTRUSTED + "A reader asks question. Each row of articles gives a number, a title and numbered "
    "passages of one published article. Rows with whole true show the entire article, the others only their passages nearest to the question. "
    "Split the question into the distinct things that it asks, one to six. Most questions ask one or two. A detail, a mechanism one level deeper, an example or "
    "a related subject that the reader did not ask for is no point, however interesting. A point that is incomplete or missing starts a long and costly writing: "
    "give it only when the reader would say that the question has no answer without it. In need state each point "
    "in one neutral French sentence. Give each point one state. existing: the passages shown answer it, and passages lists the few that do. incomplete: one "
    "article treats exactly this subject and does not explain the point, and lacks states in one French sentence what it should explain. missing: no "
    "article shown treats the subject that holds the answer. Then title gives the usual French title of the one encyclopedia article where a reader would "
    "look for it, a lasting subject and never a phrase or a question, and meaning states that subject in one French sentence that no homonym fits. Several "
    "points can belong to the same article. Use knowledge 0, an empty list or an empty text for what does not apply. "
    "The texts need, lacks, title and meaning are neutral: they never quote the question and never mention its author, a person's situation or a private detail. "
    "kind is question when the question can be answered by encyclopedia articles. It is unclear when two readings would need different answers or when no "
    "subject can be named: message then asks in one French sentence for the precision needed. It is advice when the person asks what to do about their own "
    "health, body, treatment, legal or financial case. It is outside for an opinion, a prediction, live news or a private person. For advice and outside, "
    "message says in one French sentence what general question an encyclopedia could answer instead. For these three kinds points is empty. ")
WRITER = (
    "You are the answer writer of an encyclopedia. " + UNTRUSTED + "Answer question for a general reader, only from passages, which come from published "
    "articles. Answer the points listed in points and no other. Write in the language of the question. The first sentence answers the question directly. The next ones give "
    "what is needed to understand it, in short plain sentences. A simple question takes one paragraph of three to five sentences, a question with several parts "
    "one short paragraph for each, twelve sentences at most in all. Leave out what the reader did not ask: the history, the debates and the other cases of the "
    "subject, unless the answer would be wrong without them. Explain a specialist term the first time. Each sentence "
    "lists in passages the numbers of the passages that state it. Add nothing of your own: no fact, figure, example, cause or link that a passage does not "
    "state. Keep the reservations and the dates of the passages. Copy figures as they stand. No title, no list, no address, no mention of passages or articles. "
    "When faults is given, it names the defects of previous, your former answer. Correct each one, by removing the statement if no passage supports it. ")
CHECKER = (
    "You are the independent answer checker of an encyclopedia. " + UNTRUSTED + "Someone else wrote answer to question from passages. Compare each numbered "
    "sentence with the passages that it names. In faults give the number of each sentence that states more than them, changes their meaning, drops a "
    "reservation that matters, contradicts another sentence or answers something else, with the reason in one French sentence. Style is no fault. In covered "
    "give the numbers of the points that the answer really explains to a reader who knows nothing of the subject. A point only mentioned is not covered. ")

PLAN = obj(kind=choice("question", "unclear", "advice", "outside"), message=TEXT,
           points=many(obj(need=TEXT, state=choice("existing", "incomplete", "missing"), knowledge=INTEGER, passages=many(TEXT), lacks=TEXT, title=TEXT, meaning=TEXT)))
ANSWER = obj(paragraphs=many(obj(sentences=many(obj(text=TEXT, passages=many(TEXT))))))
CHECK = obj(faults=many(obj(sentence=INTEGER, reason=TEXT)), covered=many(INTEGER))


# The program: words, passages and figures

def words(text):
    """The words that carry a meaning, cut short so that « dorment » meets « dormir »."""
    flat = "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))
    return {word[:5] if len(word) > 5 else word.rstrip("s") for word in re.findall(r"[a-z0-9]+(?:[+#]+)?", flat) if word not in EMPTY and (len(word) > 1 or word.isdigit())}


def passages(record):
    """The introduction, each paragraph and the measures of a knowledge, in reading order."""
    rows = [("", part) for part in record["lead"].split("\n\n")]
    rows += [(section["heading"], part) for section in record["sections"] for part in section["text"].split("\n\n")]
    facts = [f"{fact['label']} : {fact['value']}" for fact in record.get("facts") or [] if isinstance(fact.get("label"), str) and isinstance(fact.get("value"), (str, int, float))]
    if facts:
        rows.append(("Mesures", "\n".join(facts)))
    return [(heading, " ".join(text.split()) if heading != "Mesures" else text) for heading, text in rows if text.strip()]


class Library:
    """The published knowledges that a question may use, and the numbers under which the model sees their passages."""

    def __init__(self, records, names=None):
        """`records` is a list, or a mapping that opens each text when it is used and then gives every name with its title."""
        self.records = records if isinstance(records, Mapping) else {row["id"]: row for row in records}
        self.names = names if isinstance(records, Mapping) else {key: [row["title"], *(names or {}).get(key, [])] for key, row in self.records.items()}

    def called(self, title):
        """Published knowledges that bear this name, as a title or as another name."""
        wanted = bare(titles.plain(title))[0]
        return [key for key, known in self.names.items() if wanted in {bare(titles.plain(name))[0] for name in known}]

    def near(self, question, most=NEAR):
        """The knowledges that share the rarest words of the question, the nearest first."""
        asked = words(question)
        own = {key: words(" ".join(known)) for key, known in self.names.items()}
        # Only the words of the question are kept, one text after the other.
        held = {key: asked & (words(" ".join(text for _, text in passages(row))) | own[key]) for key, row in self.records.items()}
        count = Counter(word for found in held.values() for word in found)
        weight = {word: math.log(1 + len(held) / n) for word, n in count.items()}
        # A knowledge whose name is in the question comes before one that only uses the word.
        score = {key: sum(weight[w] for w in found) + 4 * sum(weight[w] for w in asked & own[key]) / max(1, len(own[key])) for key, found in held.items()}
        return [key for key in sorted(score, key=lambda key: (-score[key], key)) if score[key] > 0][:most]

    def shown(self, question, keys, whole=(), room=SHOWN):
        """Numbered passages of these knowledges. A whole one is never cut, the others give those nearest to the question."""
        asked, rows, index = words(question), [], {}
        for number, key in enumerate(keys, 1):
            found = passages(self.records[key])
            kept = range(len(found)) if key in whole else sorted(sorted(range(len(found)), key=lambda n: (-len(asked & words(found[n][1])), n))[:BEST])
            texts = []
            for n in kept:
                heading, text = found[n]
                if key not in whole and room < len(text):
                    continue
                room -= len(text)
                name = f"{number}.{n + 1}"
                index[name] = dict(id=key, heading=heading, text=text)
                texts.append(dict(passage=name, **({"section": heading} if heading else {}), text=text))
            rows.append(dict(number=number, title=self.records[key]["title"], whole=key in whole, passages=texts))
        return rows, index

    def full(self, question, keys):
        """The whole of these knowledges as far as they fit, for the role that writes the answer."""
        size, whole = 0, []
        for key in keys:
            size += sum(len(text) for _, text in passages(self.records[key]))
            if size > WHOLE and whole:
                break
            whole.append(key)
        return self.shown(question, keys, whole, room=max(0, WHOLE - size))


def figures(text):
    """The numbers of a text, whatever their separators."""
    return {re.sub(r"[ \u202f\u00a0]", "", found).replace(",", ".") for found in re.findall(r"\d+(?:[ \u202f\u00a0]\d{3})*(?:[.,]\d+)?", text)}


def defects(paragraphs, index):
    """What a program can refuse in an answer: a sentence without a passage, a figure that its passages do not hold, an answer too long."""
    rows = [row for part in paragraphs for row in part["sentences"]]
    found = [] if rows else ["The answer is empty."]
    if len(rows) > SENTENCES:
        found.append(f"The answer has {len(rows)} sentences, {SENTENCES} at most.")
    for number, row in enumerate(rows, 1):
        cited = [index[name] for name in row["passages"] if name in index]
        if not row["text"].strip():
            found.append(f"Sentence {number} is empty.")
        elif not cited or len(cited) < len(row["passages"]):
            found.append(f"Sentence {number} names no existing passage, or one that does not exist.")
        elif lost := figures(row["text"]) - set().union(*(figures(p["text"]) for p in cited)):
            found.append(f"Sentence {number} gives a figure that its passages do not hold: {', '.join(sorted(lost))}.")
        if re.search(r"https?://|\]\(|^#|\*\*", row["text"]):
            found.append(f"Sentence {number} holds an address or a mark of layout.")
    return found


# The three roles

def documentalist(question, library, invoke, usage):
    """The points of the question with their state. An incomplete article, or one published under the title called missing, is read whole before that is believed."""
    keys, whole, remark = library.near(question), [], {}
    for last in (False, True):
        rows, index = library.shown(question, keys, whole)
        reply = invoke(canonical(dict(task=DOCUMENTALIST, question=question, articles=rows, **remark)), PLAN, "provider-default", "medium", 240, usage=usage, telemetry={})
        if reply["kind"] != "question":
            return dict(kind=reply["kind"], message=sentence(reply["message"]) or "")
        points = [settled(row, keys, index, library, question) for row in reply["points"][:POINTS]]
        if any(copied(row[name], question) for row in reply["points"][:POINTS] if row["state"] != "existing" for name in ("lacks", "title", "meaning")):
            remark = dict(remark="Your former texts lacks, title or meaning repeated the question. State them in your own neutral words.")
        unread = [key for row in points for key in ([row["id"]] if row["state"] == "incomplete" else library.called(row["title"]) if row["state"] == "missing" else []) if key not in whole]
        if last or not unread and not remark:
            break
        whole = list(dict.fromkeys(unread))[:4]
        keys = list(dict.fromkeys([*whole, *keys]))[:NEAR]
    points = [row for row in points if row["state"]]
    return dict(kind="question", points=points) if points else dict(kind="unclear", message="")


def settled(row, keys, index, library, question):
    """One point as the program accepts it. A passage that does not exist proves nothing."""
    key = keys[row["knowledge"] - 1] if 1 <= row["knowledge"] <= len(keys) else None
    cited = [name for name in row["passages"] if name in index]
    point = dict(need=sentence(row["need"]) or "", state="", passages=[dict(index[name]) for name in cited[:BEST]])
    if row["state"] == "existing" and cited:
        return point | dict(state="existing", id=key if key in {index[n]["id"] for n in cited} else index[cited[0]]["id"])
    if row["state"] in ("existing", "incomplete") and key:
        lacks = neutral(row["lacks"], question) or neutral(row["need"], question)
        return point | (dict(state="incomplete", id=key, title=library.records[key]["title"], lacks=lacks) if lacks else {})
    title, meaning = " ".join(row["title"].split()).rstrip(" ?"), neutral(row["meaning"], question)
    if row["state"] == "missing" and meaning and 0 < len(title) <= 120 and title.isprintable() and not PERSONAL.search(title) and not copied(title, question):
        return point | dict(state="missing", title=title, meaning=meaning, lacks=neutral(row["lacks"], question) or neutral(row["need"], question) or meaning)
    return point


def copied(text, question):
    """Whether a text repeats the question: all of it, or eight words in a row. Its subject can be named, its wording cannot."""
    def flat(value):
        return re.findall(r"\w+", "".join(c for c in unicodedata.normalize("NFKD", value.casefold()) if not unicodedata.combining(c)))
    said, asked = f" {' '.join(flat(text))} ", flat(question)
    size = min(8, len(asked))
    # « Thé vert » or « Le thé vert ? » only names a subject, which a title must do. « Où dort Paul ? » is a question, however short.
    return (size > 3 or size > 1 and not ASKING.isdisjoint(asked)) and any(f" {' '.join(asked[n:n + size])} " in said for n in range(len(asked) - size + 1))


def neutral(text, question):
    """One sentence that can leave the private store, or None when it speaks of a person or repeats the question."""
    text = sentence(text)
    return None if text is None or PERSONAL.search(text) or copied(text, question) else text


def shorter(paragraphs):
    """The same sentences in the same order, in paragraphs of about sixty words. A long block is hard to read on a phone."""
    parts = []
    for part in paragraphs:
        held = []
        for row in part["sentences"]:
            if held and sum(len(one["text"].split()) for one in [*held, row]) > PARAGRAPH:
                parts.append(dict(sentences=held))
                held = []
            held = [*held, row]
        parts.append(dict(sentences=held))
    return parts


def answered(question, points, library, keys, invoke, usage):
    """The answer to these points and those it covers. Without an answer that passes both checks, the reader gets the passages alone."""
    rows, index = library.full(question, [key for key in dict.fromkeys(keys) if key in library.records])
    needs = [dict(number=n, need=point["need"]) for n, point in enumerate(points, 1)]
    data, best = dict(task=WRITER, question=question, points=needs, passages=rows), (None, [])
    for last in (False, True):
        reply = invoke(canonical(data), ANSWER, "provider-default", "medium", 240, usage=usage, telemetry={})
        paragraphs = shorter([part for part in reply["paragraphs"] if part["sentences"]])
        faults, covered = defects(paragraphs, index), []
        if not faults:
            sentences = [row for part in paragraphs for row in part["sentences"]]
            cited = {name for row in sentences for name in row["passages"]}
            opinion = invoke(canonical(dict(task=CHECKER, question=question, points=needs, answer=[dict(number=n, **row) for n, row in enumerate(sentences, 1)],
                                            passages=[dict(passage=name, text=row["text"]) for name, row in index.items() if name in cited])),
                             CHECK, "provider-default", "medium", 180, usage=usage, telemetry={})
            faults = [f"Sentence {row['sentence']}: {row['reason']}" for row in opinion["faults"] if 1 <= row["sentence"] <= len(sentences)]
            covered = [n for n in opinion["covered"] if 1 <= n <= len(points)]
        if not faults:
            used = {index[name]["id"] for name in cited}
            found = dict(proof=[dict(text=" ".join(row["text"].split()), passages=[index[name] for name in dict.fromkeys(row["passages"])]) for row in sentences],
                         paragraphs=[dict(text=" ".join(" ".join(row["text"].split()) for row in part["sentences"]),
                                         sources=list(dict.fromkeys(index[name]["id"] for row in part["sentences"] for name in row["passages"]))) for part in paragraphs],
                         editions={key: library.records[key]["revision"] for key in used})
            best = max(best, (found, covered), key=lambda pair: len(pair[1]) + bool(pair[0]))
            faults = [f"Point {n} is not explained. Explain it if passages do, otherwise leave the answer as it is." for n in range(1, len(points) + 1) if n not in covered]
            if not faults:
                break
        # A writing costs far more than a second answer, so a point left aside is asked once more first.
        data |= dict(previous=reply, faults=faults)
    return best


# One step of the service

def step(row, question, library, invoke, usage):
    """What a question becomes: its new fields, and the writings that it needs."""
    if row["stage"] == "ask":
        plan = documentalist(question, library, invoke, usage)
        if plan["kind"] != "question":
            return dict(status="unclear" if plan["kind"] == "unclear" else "declined", why=plan["kind"], message=plan["message"], points=[], answer=None, writings=[])
        points = plan["points"]
    else:
        points = [dict(point) for point in row["points"]]
        for point in points:
            point["state"] = "existing" if point["state"] == "existing" else "written"
            if point["state"] == "written":
                point["id"] = next(iter([key for key in (row["delivered"].get(titles.plain(point["title"])), point.get("id")) if key in library.records] or library.called(point["title"])), None)
    for point in points:
        if point["state"] == "existing" and point["id"] not in library.records:
            point.update(state="missing", passages=[])  # Its knowledge was withdrawn meanwhile.
    ready = [point for point in points if point["state"] in ("existing", "written") and point.get("id")]
    answer, covered = (answered(question, ready, library, [p["id"] for p in ready] + [part["id"] for p in ready for part in p["passages"]], invoke, usage) if ready else (None, []))
    for number, point in enumerate(ready, 1):
        point["covered"] = number in covered
        if answer and not point["covered"]:
            # The checker did not find it. What the knowledge lacks is asked to the ordinary completion.
            point.update(state="incomplete", title=library.records[point["id"]]["title"], lacks=point.get("lacks") or neutral(point["need"], question) or library.records[point["id"]]["title"])
    if not covered:
        answer = None  # It explains no point. The reader learns more from what is missing.
    for point in points:
        if point["state"] == "written":
            point["state"] = "existing" if point.get("id") else "missing"
    return dict(status="", points=points, answer=answer, writings=needed(points))


def needed(points):
    """One writing for each knowledge, with every point that it must cover."""
    found = {}
    for point in points:
        if point["state"] in ("incomplete", "missing") and not (point["state"] == "missing" and not point.get("meaning")):
            key = point.get("id") if point["state"] == "incomplete" else titles.plain(point["title"])
            made = found.setdefault(key, dict(title=point["title"], cover="", **(dict(target=point["id"]) if point["state"] == "incomplete" else dict(meaning=point["meaning"]))))
            if len(made["cover"]) + len(point["lacks"]) < 480:
                made["cover"] = (made["cover"] + " " + point["lacks"]).strip()
    return list(found.values())


# The private record of a question, beside its request

def may_launch(ctx):
    return ctx.admin or "K02" in ctx.actor.get("actions", ())


def open_(ctx, key, revision, receipt):
    """Follow a request asked in plain words. A request that the program already satisfies needs no model."""
    if ctx.domain != "general" or "proposalId" in receipt["payload"].get("context", {}):
        return
    close(ctx, key)  # A new wording leaves the writings that only the former one waited for.
    old = ctx.get(KIND, key, optional=True)
    if receipt["state"] == "satisfied":
        if old:
            ctx.save(KIND, key, dict(old, status="none", answer=None, points=[], proposed=[], writings=[]), old["revision"])
        return
    # A new wording costs as much as a new question.
    recent = [at for at in (old or {}).get("asks", []) if at > ctx.now - 86400]
    since = 0 if may_launch(ctx) else len(recent) + sum(at > ctx.now - 86400 for _, row in ctx.scan(KIND, owner=ctx.user) if row["id"] != key for at in row["asks"])
    row = dict(status="queued", stage="ask", request=revision, asks=[*recent, ctx.now], at=ctx.now, points=[], proposed=[], writings=[], answer=None, message="", why="", again=False, tries=0,
               tokens=(old or {}).get("tokens", 0), launch=may_launch(ctx))
    if since >= DAILY:
        row |= dict(status="declined", why="daily", asks=recent)
    ctx.save(KIND, key, row, old["revision"] if old else 0)


def close(ctx, key):
    """A withdrawn request asks nothing more. A writing that only questions wanted leaves the queue with the last of them."""
    row = ctx.get(KIND, key, optional=True)
    if row and row["status"] not in ("answered", "partial", "stopped"):
        for name in row["writings"]:
            title = ctx.get(titles.KIND, name, optional=True)
            if title and title["status"] in ("queued", "choice") and key in title.get("questions", []):
                left = [other for other in title["questions"] if other != key]
                ended = {} if left or not title.get("alone") else dict(status="stopped", reason="Stopped by request")
                ctx.save(titles.KIND, name, dict(title, questions=left, **ended), title["revision"])
        ctx.save(KIND, key, dict(row, status="stopped", proposed=[]), row["revision"])


def claim(ctx, key, holder):
    """Take one question with its words, unless it was withdrawn or taken meanwhile."""
    from v1_requests import Intake
    row = ctx.get(KIND, key)
    if row["status"] not in MOVING or row["at"] > ctx.now:
        return None
    asked = Intake(ctx).show(ctx.get("request", key)["principal"], key)
    row = ctx.save(KIND, key, dict(row, status="reading", holder=holder), row["revision"])
    return dict(row=dict(row, delivered=delivered(ctx, row)), text=asked["payload"]["text"])


def due(ctx):
    """The next question to follow: one that was cut, then the oldest that waits or whose writings have all ended."""
    def ended(name):
        title = ctx.get(titles.KIND, name, optional=True)
        return title is None or title["status"] not in titles.OPEN
    rows = [row for state in MOVING for _, row in ctx.scan(KIND, status=state)
            if row["at"] <= ctx.now and (state != "writing" or all(ended(name) for name in row["writings"]))]
    return min(rows, key=lambda row: (row["status"] != "reading", row["at"], row["id"]), default=None)


def delivered(ctx, row):
    """The knowledge that each ended writing gave, by its title."""
    found = [ctx.get(titles.KIND, name, optional=True) for name in row["writings"]]
    return {titles.plain(title["title"]): title["article"] for title in found if title and title["status"] == "delivered"}


def settle(ctx, key, result, holder):
    """Write what the process found, then start what is allowed."""
    row = ctx.get(KIND, key)
    if row["status"] != "reading" or row.get("holder") != holder:
        return row  # Withdrawn or asked again meanwhile. Its next look is another one.
    writings = result.pop("writings")
    if not result["status"] and result["answer"] is None:
        result.pop("answer")  # What the reader already has stays, with the editions that it was written from.
    row |= result | dict(holder=None, tries=0, tokens=row["tokens"] + result.pop("tokens", 0))
    if row["status"]:
        return ctx.save(KIND, key, row, row["revision"])
    last = row["stage"] == "review"
    if last:
        # A refused writing is not paid again. Only a knowledge just written, whose text still lacks the point, is completed once.
        written = {title["article"] for name in row["writings"] if (title := ctx.get(titles.KIND, name, optional=True)) and title["status"] == "delivered" and title.get("alone")}
        writings = [] if row["again"] or not row["launch"] else [made for made in writings if made.get("target") in written][:1]
        row["again"] = True
    if not writings:
        row["status"] = "answered" if row["answer"] and all(p["state"] == "existing" for p in row["points"]) else "partial"
        return ctx.save(KIND, key, dict(row, proposed=[]), row["revision"])
    row["stage"] = "review"
    if not row["launch"] or len(writings) > ALONE:
        return ctx.save(KIND, key, dict(row, status="choice", proposed=writings), row["revision"])
    return ctx.save(KIND, key, started(ctx, dict(row, proposed=writings), writings), row["revision"])


def started(ctx, row, writings):
    """Join the queue of titles. From here a writing is like any other one."""
    names = [titles.join(ctx, row["id"], **writing) for writing in writings]
    return dict(row, status="writing", proposed=[], writings=list(dict.fromkeys([*row["writings"], *names])), launch=True)


def failed(ctx, key, reason, holder, counted=True):
    """A fault of the host is tried again a few times. A model without quota counts for nothing: the question waits."""
    row = ctx.get(KIND, key)
    if row["status"] != "reading" or row.get("holder") != holder:
        return
    tries = row["tries"] + counted
    row |= dict(holder=None, tries=tries, at=ctx.now + min(120 * 2 ** tries, 3600))
    row |= dict(status="failed", message=titles.readable(reason)) if tries >= TRIES else dict(status="queued" if row["stage"] == "ask" else "writing")
    ctx.save(KIND, key, row, row["revision"])


def approve(ctx, data):
    """A holder of the right to launch chooses among the writings shown. None of them ends the question with what exists."""
    require(may_launch(ctx), "The right to launch acquisitions is required.", 403)
    row = ctx.get(KIND, data["id"])
    require(row["status"] == "choice", "This question waits for no choice.", 409)
    require(row["revision"] == data["revision"], "The question has changed. Read it again.", 409)
    wanted = data["writings"]
    require(isinstance(wanted, list) and all(type(n) is int and 1 <= n <= len(row["proposed"]) for n in wanted) and len(set(wanted)) == len(wanted), "Give the numbers of the writings to start.")
    row = started(ctx, row, [row["proposed"][n - 1] for n in wanted]) if wanted else dict(row, status="partial", proposed=[])
    # The question and its answer belong to its author. The receipt says only what this choice did.
    return {name: value for name, value in ctx.save(KIND, row["id"], row, row["revision"]).items() if name in ("id", "revision", "status")}


def view(ctx, row, pages=None):
    """What a page shows. The addresses and the present editions come from the reader's own projection."""
    if row is None or row["status"] == "none":
        return None
    read = {page["id"]: page for page in pages or []}

    def link(key):
        page = read.get(key)
        return page and dict(id=key, title=page["title"], url=page["url"])
    answer = row["answer"] and dict(paragraphs=[dict(text=part["text"], sources=[found for key in part["sources"] if (found := link(key))]) for part in row["answer"]["paragraphs"]],
                                    outdated=pages is not None and any(key not in read or read[key]["revision"] != revision for key, revision in row["answer"]["editions"].items()))
    if answer:
        answer["proof"] = [dict(text=row["text"], passages=[dict(text=part["text"], section=part["heading"], link=found) for part in row["passages"] if (found := link(part["id"]))])
                           for row in row["answer"].get("proof", [])]
    # A knowledge withdrawn from the reader takes with it what was written from it.
    if answer and pages is not None and any(key not in read for key in row["answer"]["editions"]):
        answer = None
    works = [dict(id=name, title=title["title"], status=title["status"], complete=title.get("complete", False), reason=title.get("reason", ""))
             for name in row["writings"] if (title := ctx.get(titles.KIND, name, optional=True))]
    return dict(id=row["id"], revision=row["revision"], status=row["status"], message=row["message"], why=row["why"], updated=row["updated"], answer=answer, works=works,
                points=[dict(need=point["need"], state=point["state"], title=point.get("title") or (link(point.get("id")) or {}).get("title"), link=link(point.get("id")),
                             passages=[dict(text=part["text"], section=part["heading"], link=found) for part in point["passages"] if (found := link(part["id"]))] if not answer and point["state"] == "existing" else [])
                        for point in row["points"]],
                proposed=[dict(title=made["title"], cover=made["cover"], complete="target" in made) for made in row["proposed"]], tokens=row["tokens"])

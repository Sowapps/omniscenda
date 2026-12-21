"""A19–A24. Private receipts, current read permissions and a shared work index."""
from collections import Counter
from contextlib import contextmanager

from v1_catalogue import catalogue
from v1_core import Problem, canonical, digest, field, identifier, new_id, require
from requests_store import RequestStore, Conflict, NotFound
from requests_resolve import current_answers, resolve, valid_subject_choices
from requests_priority import default_policy, prioritize


class Intake(RequestStore):
    """Use one SQLite rollback journal transaction for the receipt and its associated work."""

    def __init__(self, ctx):
        self.shared = None
        super().__init__(ctx.home)
        self.shared = ctx.db
        ctx.db.execute("ATTACH DATABASE ? AS intake", (str(self.path),))

    @contextmanager
    def _transaction(self, *, write=False):
        if self.shared is None:
            with super()._transaction(write=write) as db:
                yield db
        else:
            require(self.shared.in_transaction, "Transaction required.", 503)
            yield self.shared


def articles(ctx, locale):
    if not ctx.public and not ctx.admin and "R02" not in ctx.actor["actions"]:
        return []
    return catalogue(ctx, locale)["articles"]


def access(pages):
    available = {item["id"]: item for item in pages}
    visible = current_answers(pages)

    def check(actor, answer):
        # Legacy receipts with only a textual reference cannot prove current access.
        references = answer.get("references")
        if not isinstance(references, list) or not references:
            return False
        for ref in references:
            if not isinstance(ref, dict) or not isinstance(ref.get("subjectId"), str) or "revision" not in ref:
                return False
            current = available.get(ref["subjectId"])
            if not current or str(current["revision"]) != str(ref["revision"]):
                return "withdrawn"
            if "sourceId" in ref and not any(s["id"] == ref["sourceId"] for s in current.get("sources", [])):
                return "withdrawn"
        return True if visible(answer) else "withdrawn"
    return check


def automatic_target(domain, body, gap, verification, *, provisional_identity=None):
    predicate = gap.get("predicate")
    identity = gap["subjectId"] or provisional_identity
    if not predicate or not identity:
        return None
    context = {key: value for key, value in body.get("context", {}).items()
               if key not in {"subjectId", "subjectType", "subjectChoices", "verification"}}
    qualifiers = {}
    if context:
        qualifiers["context"] = digest(context)
    if gap.get("measurementScope"):
        qualifiers["measurementScope"] = digest(gap["measurementScope"])
    if verification:
        qualifiers["verification"] = "independent_evidence"
    use = body.get("intendedUse")
    return {"identity": identity, "predicate": predicate, "qualifiers": qualifiers,
            "language": body.get("locale", "fr"), "period": None,
            "intendedUse": digest(use) if use is not None else None, "accessScope": domain}


def coverage(ctx, row, pages, *, positions=None):
    body = row["payload"]
    resolution = resolve(body, pages, part_positions=positions)
    require(resolution["status"] != "invalid", "Invalid request.")
    parts = []
    for answer in resolution["answers"]:
        require(answer["references"], "Missing answer reference.", 409)
        part = dict(answer, revision=str(answer["revision"]), reference=answer["subjectId"])
        parts.append({"id": "answer-" + str(len(parts)), "disposition": "answered", "answer": part})
    verification_parts = {gap["part"] for gap in resolution["gaps"] if gap["kind"] == "verification"}
    for gap in resolution["gaps"]:
        part = {"id": f"need-{gap['part']}-{gap['kind']}", "reason": gap["reason"], "query": gap["query"],
                "disposition": "clarification" if gap["kind"] == "clarification" else "gap"}
        provisional = None
        if gap["kind"] == "subject" and gap.get("predicate"):
            # A provisional identity belongs to this part of this private revision.
            provisional = "provisional:" + digest([row["id"], row["revision"], gap["part"]])
        target = automatic_target(ctx.domain, body, gap, gap["part"] in verification_parts,
                                  provisional_identity=provisional)
        if target is not None:
            part["target"] = target
        parts.append(part)
    if not parts:
        parts.append({"id": "need", "disposition": "clarification"})
    return parts, resolution


def unchanged_reviews(store, row, parts, origins):
    """Retain reviewed gaps only across a change of subject selections."""
    if len(row["revisions"]) < 2:
        return []
    old, new = row["revisions"][-2]["payload"], row["payload"]

    def without_choices(body):
        context = dict(body.get("context", {}))
        choices = context.pop("subjectChoices", {})
        return dict(body, context=context), choices

    before, previous = without_choices(old)
    after, selected = without_choices(new)
    if before != after or previous == selected:
        return []
    return matched_reviews(store, row, row["revision"] - 1, parts, origins)


def matched_reviews(store, row, revision, parts, origins):
    prior = next((event["assessment"] for event in reversed(row["history"])
                  if event["revision"] == revision and "assessment" in event), {})
    reviewed = [p for p in prior.get("parts", []) if p.get("reviewed") and "answerStatus" not in p]
    if not reviewed:
        return []
    original = prior.get("origins")
    if original is None:
        # Legacy receipts lack question positions. Recover a rejection only from a
        # unique original target, never from a global number in a different catalogue.
        original = {}
        initial = next((e["assessment"]["parts"] for e in row["history"]
                        if e["revision"] == revision and "assessment" in e), [])
        by_key = {p["id"]: p["targetId"] for p in initial if "targetId" in p}
        counts = Counter(by_key.values())
        for part in reviewed:
            target = by_key.get(part["id"])
            if not target or counts[target] != 1:
                continue
            dimensions = store.show_target(target)["dimensions"]
            matches = [p for p in parts if p.get("target") == dimensions and p.get("query") == part.get("query")]
            if len(matches) == 1:
                original[part["id"]] = origins[matches[0]["id"]]
    retained = {original[p["id"]]: p for p in reviewed if p["id"] in original}
    return [dict(retained[value], id=key) for key, value in origins.items() if value in retained]


def gap_origins(body, resolution, positions):
    """Private, server-derived identities independent of the catalogue's global part numbering."""
    selected = body.get("context", {}).get("subjectChoices", {})
    origins = {}
    for gap in resolution["gaps"]:
        question, index = positions[gap["part"]]
        key = f"need-{gap['part']}-{gap['kind']}"
        origins[key] = digest([question, index, selected.get(str(question)), gap["kind"],
                               gap["query"], gap["subjectId"], gap.get("predicate")])
    return origins


def automatic(ctx, store, principal, row, *, pages=None):
    if pages is None:
        pages = articles(ctx, row["payload"].get("locale", "fr"))
    positions = {}
    parts, resolution = coverage(ctx, row, pages, positions=positions)
    origins = gap_origins(row["payload"], resolution, positions)
    carried = unchanged_reviews(store, row, parts, origins)
    assessment = {"parts": parts, "guideRevision": "coverage-1", "reason": resolution["status"]}
    receipt = store.qualify("coverage", principal, row["id"], row["revision"], new_id("coverage"),
                            assessment, answer_access=access(pages), part_update="resolve",
                            carried=carried, origins=origins)
    if resolution["choices"]:
        receipt["choices"] = resolution["choices"]
    return receipt


def show(ctx, store, principal, key):
    raw = store.show(principal, key)
    pages = articles(ctx, raw["payload"].get("locale", "fr"))
    row = store.show(principal, key, answer_access=access(pages))
    if row["state"] in {"needs-clarification", "partially-satisfied"}:
        row["choices"] = resolve(row["payload"], pages)["choices"]
    return row


def replay(ctx, result):
    store = Intake(ctx)
    principal = canonical([ctx.domain, ctx.user])
    if ctx.op == "A23":
        principal = ctx.get("request", result["id"])["principal"]
    return show(ctx, store, principal, result["id"])


def check_subject_choices(ctx, store, principal, key, revision, payload):
    if not isinstance(payload, dict) or not isinstance(payload.get("context"), dict):
        return None
    context = payload["context"]
    selections = context.get("subjectChoices", {})
    require(valid_subject_choices(selections), "Invalid subject choices.")
    if not selections:
        return None
    current = store.show(principal, key)
    require(current["revision"] == revision, "Request revision has changed.", 409)
    old = current["payload"]
    previous = old.get("context", {}).get("subjectChoices", {}) if old["text"] == payload.get("text") else {}
    kept = {part: subject for part, subject in selections.items() if previous.get(part) == subject}
    if kept == selections:
        return None
    locale = payload.get("locale", "fr")
    require(isinstance(locale, str), "Invalid locale.")
    pages = articles(ctx, locale)
    baseline = dict(payload, context=dict(context, subjectChoices=kept))
    available = {(str(choice["question"]), choice["subjectId"]) for choice in resolve(baseline, pages)["choices"]}
    require(all((part, subject) in available for part, subject in selections.items() if part not in kept),
            "Select a current subject choice.", 409)
    return pages


def priority(ctx, store, data):
    key = identifier(data["id"])
    work = store.show_target(key)
    require(work["dimensions"]["accessScope"] == ctx.domain and work["active"], "Unavailable target.", 404)
    old = ctx.get("priority", key, optional=True)
    target = old or {"id": key, "revision": 1, "createdAt": ctx.now, "dueAt": ctx.now, "tier": "new",
                     "classes": ["requests"], "estimatedCost": None}
    scopes = ["target:prioritize"]
    if ctx.admin:
        scopes.append("target:override")
    assessment = dict(data, id=ctx.token)
    result = prioritize(target, assessment, default_policy(), now=ctx.now, actor=dict(ctx.actor, scopes=scopes))
    if not old:
        ctx.save("priority", key, target)
    result["target"] = ctx.save("priority", key, result["target"], target["revision"])
    return result


def dispatch(ctx, data):
    store = Intake(ctx)
    principal = canonical([ctx.domain, ctx.user])
    if ctx.op == "A19":
        key = new_id("need")
        row = store.create(principal, key, data)
        receipt = automatic(ctx, store, principal, row)
        ctx.save("request", key, {"principal": principal, "status": receipt["state"]})
        return receipt
    if ctx.op == "A20":
        if data.get("scope") == "review":
            require(ctx.admin or "A23" in ctx.actor["actions"], "Assessment grant required.", 403)
            page = ctx.page("request", data, status=data.get("state"))
            items = []
            readers = {}
            for row in page["items"]:
                principal = row["principal"]
                raw = store.show(principal, row["id"])
                locale = raw["payload"].get("locale", "fr")
                if locale not in readers:
                    readers[locale] = access(articles(ctx, locale))
                item = store.show(principal, row["id"], answer_access=readers[locale])
                latest = next((event for event in reversed(item["history"])
                               if event["revision"] == item["revision"] and "assessment" in event), None)
                for event in item["history"]:
                    for part in event.get("assessment", {}).get("parts", []):
                        if "targetId" in part:
                            ranked = ctx.get("priority", part["targetId"], optional=True)
                            part["targetRevision"] = ranked["revision"] if ranked else 1
                            if event is latest:
                                part["targetDimensions"] = store.show_target(part["targetId"])["dimensions"]
                items.append(item)
            page["items"] = items
            return page
        archived = {"true": True, "false": False, "all": None}[str(data.get("archived", "false")).lower()]
        return store.list_requests(principal, archived=archived, state=data.get("state"),
                                   cursor=data.get("cursor"), limit=int(data.get("limit", 30)))
    key = identifier(data["id"])
    if ctx.op == "A21":
        return show(ctx, store, principal, key)
    if ctx.op == "A24":
        return priority(ctx, store, data)
    index = ctx.get("request", key)
    revision = data["revision"]
    if ctx.op == "A22":
        action = data.get("action", "revise")
        reason = field(data, "reason")
        if action == "archive":
            receipt = store.archive(principal, key, revision, reason)
        else:
            payload = data.get("payload")
            pages = (check_subject_choices(ctx, store, principal, key, revision, payload)
                     if action in ("revise", "clarify") else None)
            receipt = store.revise(principal, key, revision, reason, action=action, payload=payload,
                                   include_origins=action != "withdraw")
            if action != "withdraw":
                receipt = automatic(ctx, store, principal, receipt, pages=pages)
    else:
        principal = index["principal"]
        assessment = data["assessment"]
        action = data.get("action")
        for part in assessment["parts"]:
            if "target" in part:
                part["target"]["accessScope"] = ctx.domain
            require("answer" not in part, "Answers must come from the current reading projection.")
        origins = carried = None
        if action == "resolve":
            current = store.show(principal, key, include_origins=True)
            require(ctx.public or ctx.admin or "R02" in ctx.actor["actions"],
                    "Reading access required.", 403)
            pages = articles(ctx, current["payload"].get("locale", "fr"))
            positions = {}
            assessment["parts"], result = coverage(ctx, current, pages, positions=positions)
            origins = gap_origins(current["payload"], result, positions)
            carried = matched_reviews(store, current, revision, assessment["parts"], origins)
        receipt = store.qualify(ctx.user, principal, key, revision, ctx.token, assessment,
                                previous_assessment_id=data.get("previousAssessmentId"), part_update=action,
                                origins=origins, carried=carried)
    ctx.save("request", key, dict(index, status=receipt["state"]), index["revision"])
    return show(ctx, store, principal, key)


def handle(ctx, data):
    try:
        return dispatch(ctx, data)
    except NotFound:
        raise Problem(404, "Request unavailable.") from None
    except Conflict as error:
        raise Problem(409, str(error)) from None

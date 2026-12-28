"""A19–A24. Private receipts, current read permissions and a shared work index."""
from collections import Counter
from contextlib import contextmanager
import json

from v1_catalogue import titles as catalogue
from v1_core import Problem, canonical, digest, field, identifier, new_id, require
from requests_store import RequestStore, Conflict, NotFound
from requests_resolve import _normalize, current_answers, resolve, valid_subject_choices
from requests_priority import default_policy, prioritize
from v1_submissions import require_submission
import v1_questions as questions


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


def can_read_catalogue(ctx):
    """The shared reader projection always belongs to general."""
    if getattr(ctx, "public", False) or ctx.admin:
        return True
    if ctx.domain == "general":
        return "R02" in ctx.actor.get("actions", ())
    from v1_accounts import authorize
    from v1_core import Context
    try:
        authorize(Context(ctx.db, ctx.home, ctx.actor, "R02", "general", ctx.now))
    except Problem as error:
        if error.status != 403:
            raise
        return False
    return True


def articles(ctx, locale):
    if not can_read_catalogue(ctx):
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


def provisional_identity(row, origin, name):
    # A preceding question may gain or lose parts when the catalogue changes.
    return "provisional:" + digest([row["id"], row["revision"], origin, name])


def coverage(ctx, row, pages, *, positions=None):
    body = row["payload"]
    missing = {}
    if positions is None:
        positions = {}
    resolution = resolve(body, pages, part_positions=positions, missing_names=missing)
    require(resolution["status"] != "invalid", "Invalid request.")
    origins = gap_origins(body, resolution, positions)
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
            provisional = provisional_identity(row, origins[part["id"]], missing[gap["part"]])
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
    row["question"] = questions.view(ctx, ctx.get(questions.KIND, key, optional=True), pages)
    return row


def trace_authority(ctx):
    require(ctx.admin or {"A23", "D09"}.issubset(ctx.actor["actions"]),
            "Assessment and decision-reading grants required.", 403)


def matches_subject(ctx, proposal, identity, *, applied_revision=None):
    kind = proposal["type"]
    pointer = proposal.get("target") or proposal.get("base")
    if identity.startswith("provisional:"):
        return kind == "new" and pointer is None
    if kind in ("correction", "relation", "withdrawal", "merge"):
        # A merge keeps the target and also changes the absorbed base.
        pointers = (proposal.get("target"), proposal.get("base")) if kind == "merge" else (pointer,)
        return all(isinstance(item, dict) and type(item.get("revision")) is int
                   and item["revision"] > 0 for item in pointers) and any(
            item.get("id") == identity for item in pointers)
    if kind not in ("new", "source", "split"):
        return False
    # New and source proposals publish under their own identity. A split
    # creates a child and preserves the article named by its target.
    binding = ctx.get("articleBinding", proposal["id"], optional=True)
    if binding is None or binding["article"] != identity:
        return False
    if applied_revision is None:
        return True
    # A later publication cannot make an earlier decision belong to an article
    # that the proposal had not yet bound.
    versions = ctx.db.execute(
        "SELECT content FROM history WHERE kind='article' AND id=? ORDER BY revision",
        (identity,),
    )
    for (content,) in versions:
        article = json.loads(content)
        if article["domain"] == ctx.domain and article["proposal"] == proposal["id"]:
            return article["proposalRevision"] <= applied_revision
    return False


def applied_decisions(ctx, link, *, accepts=None):
    from v1_decisions import controlling

    # D13 writes a proposal revision at application. The head alone may point at
    # a recorded successor, and the current proposal can have moved on.
    proposal = ctx.get("proposal", link["proposalId"], optional=True)
    if proposal is None:
        return []
    head = controlling(ctx, "proposal", proposal)
    rows = ctx.db.execute(
        """SELECT revision, content FROM history WHERE kind='proposal' AND id=?
           AND revision>=? AND operation='D13' ORDER BY revision""",
        (proposal["id"], link["proposalRevision"]),
    )
    decisions = []
    for applied_revision, content in rows:
        applied = json.loads(content)
        if applied["domain"] != ctx.domain or not applied.get("decisionId"):
            continue
        decision = ctx.get("decision", applied["decisionId"], optional=True)
        reviewed_revision = applied_revision - 1
        if not (decision and decision["kind"] == "proposal" and decision["subjectId"] == proposal["id"]
                and decision["status"] == "applied" and decision.get("appliedRevision") == applied_revision
                and decision["subjectRevision"] == reviewed_revision):
            continue
        reviewed = ctx.get("proposal", proposal["id"], reviewed_revision, optional=True)
        if not reviewed:
            continue
        if accepts is not None:
            if not accepts(reviewed, applied_revision):
                continue
        elif not matches_subject(ctx, reviewed, link["subjectIdentity"], applied_revision=applied_revision):
            continue
        if link.get("subjectIdentity", "").startswith("provisional:"):
            linked = ctx.get("proposal", proposal["id"], link["proposalRevision"], optional=True)
            if (not linked or not linked.get("title")
                    or _normalize(linked["title"]) != _normalize(reviewed.get("title", ""))):
                continue
        result = {key: decision[key] for key in ("id", "subjectRevision", "appliedRevision", "outcome", "appliedAt")}
        result.update(controlling=head == decision["id"], effective=proposal.get("decisionId") == decision["id"])
        for key in decision.get("effectIds", []):
            effect = ctx.get("notice", key, optional=True)
            if (effect and effect.get("decisionId") == decision["id"] and effect.get("target") == "wiki"
                    and effect.get("subjectKind") == "proposal" and effect.get("subjectId") == proposal["id"]
                    and effect.get("subjectRevision") == applied_revision):
                result["wikiStatus"] = effect["status"]
                break
        decisions.append(result)
    return decisions


def review_receipt(ctx, store, index):
    trace_authority(ctx)
    row = show(ctx, store, index["principal"], index["id"])
    fields = ("requestRevision", "assessmentId", "partId", "targetId", "proposalId",
              "proposalRevision", "reason", "linkedAt", "linkedBy")
    row["intakeOrigins"] = [
        {**{key: link[key] for key in fields},
         "appliedDecisions": applied_decisions(ctx, link)}
        for _, link in sorted(index.get("intakeOrigins", {}).items())
    ]
    return row


def link_fields(data):
    link = data.get("link")
    require(isinstance(link, dict) and link.keys() == {"partId", "targetId", "proposalId", "proposalRevision"},
            "Specify a part, target and proposal revision.")
    for name in ("partId", "targetId", "proposalId"):
        require(type(link[name]) is str, "Invalid identifier.")
        identifier(link[name])
    proposal_revision = link["proposalRevision"]
    require(type(proposal_revision) is int and 0 < proposal_revision < 2**63, "Invalid proposal revision.")
    assessment = data["assessment"]
    require(isinstance(assessment, dict) and assessment.keys() == {"reason"}
            and type(assessment["reason"]) is str, "Specify a link reason.")
    return link, field(assessment, "reason")


def link_proposal(ctx, store, index, data):
    trace_authority(ctx)
    link, reason = link_fields(data)
    part_id, target_id = link["partId"], link["targetId"]
    proposal_id, proposal_revision = link["proposalId"], link["proposalRevision"]
    row = store.show(index["principal"], index["id"])
    require(type(data["revision"]) is int and row["revision"] == data["revision"],
            "Request revision has changed.", 409)
    require(not row["archived"] and row["state"] not in {"withdrawn", "abandoned", "rejected", "satisfied"},
            "Request no longer accepts new links.", 409)
    prior = next((event["assessment"] for event in reversed(row["history"])
                  if event["revision"] == row["revision"] and "assessment" in event), None)
    require(prior is not None and prior["id"] == data.get("previousAssessmentId"),
            "Request assessment has changed.", 409)
    require(any(part["id"] == part_id and part.get("targetId") == target_id
                and part["disposition"] in {"gap", "unknown"} for part in prior["parts"]),
            "Select a current unresolved part and its target.", 409)
    target = store.show_target(target_id)["dimensions"]
    require(target["accessScope"] == ctx.domain, "Unavailable target.", 404)
    proposal = ctx.get("proposal", proposal_id)
    require(proposal["revision"] == proposal_revision, "Proposal revision has changed.", 409)
    require(proposal["status"] != "withdrawn", "Proposal is withdrawn.", 409)
    if target["identity"].startswith("provisional:"):
        # Recover the exact private part used for the provisional identity.
        # Neither the name nor the request text belongs in the shared index.
        missing, positions = {}, {}
        body = row["payload"]
        result = resolve(body, articles(ctx, body.get("locale", "fr")),
                         missing_names=missing, part_positions=positions)
        origins = gap_origins(body, result, positions)
        name = next((name for number, name in missing.items()
                     if provisional_identity(row, origins[f"need-{number}-subject"], name)
                     == target["identity"]), None)
        require(name and name == _normalize(proposal.get("title", "")),
                "Proposal title does not match the unresolved subject.", 409)
    require(matches_subject(ctx, proposal, target["identity"]), "Proposal subject does not match the target.", 409)
    coordinates = [row["revision"], part_id, target_id, proposal_id, proposal_revision]
    key = digest([prior["id"], *coordinates])
    origins = index.get("intakeOrigins", {})
    existing = origins.get(key)
    if existing is None:
        legacy = origins.get(digest(coordinates))
        if legacy and legacy["assessmentId"] == prior["id"]:
            existing = legacy
    if existing:
        require(existing["reason"] == reason, "This link already has a different rationale.", 409)
    else:
        origins[key] = {
            **link, "requestRevision": row["revision"], "assessmentId": prior["id"],
            "reason": reason, "subjectIdentity": target["identity"], "linkedAt": ctx.now, "linkedBy": ctx.user,
        }
        index = ctx.save("request", index["id"], dict(index, intakeOrigins=origins), index["revision"])
    return review_receipt(ctx, store, index)


def find_link_replay(ctx, key):
    # Match the transport token namespace across operations and domains.
    # Only the actor-scoped digest is looked up before checking the intent.
    path = "$.linkReplays." + key
    return ctx.db.execute(
        """SELECT id, json_extract(content, :path) AS binding FROM records
           WHERE kind='request' AND json_type(content, :path)='text' LIMIT 1""",
        {"path": path},
    ).fetchone()


def remember_link_replay(ctx, request_id, key, binding):
    index = ctx.get("request", request_id)
    replays = index.get("linkReplays", {})
    if key not in replays:
        replays[key] = binding
        ctx.save("request", request_id, dict(index, linkReplays=replays), index["revision"])


def replay(ctx, result):
    store = Intake(ctx)
    principal = canonical([ctx.domain, ctx.user])
    if ctx.op == "A23":
        index = ctx.get("request", result["id"])
        if "intakeOrigins" in result:
            return review_receipt(ctx, store, index)
        principal = index["principal"]
    return show(ctx, store, principal, result["id"])


def replay_link(ctx, data):
    # Transport decoding preserves decimal digits as string subclasses. Check
    # the nested types before returning an exact replay of a string-valued link.
    link_fields(data)
    return review_receipt(ctx, Intake(ctx), ctx.get("request", data["id"]))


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
    require_submission(ctx, data)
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
            readers, pages = {}, {}
            for row in page["items"]:
                principal = row["principal"]
                raw = store.show(principal, row["id"])
                locale = raw["payload"].get("locale", "fr")
                if locale not in readers:
                    pages[locale] = articles(ctx, locale)
                    readers[locale] = access(pages[locale])
                item = store.show(principal, row["id"], answer_access=readers[locale])
                item["question"] = questions.view(ctx, ctx.get(questions.KIND, row["id"], optional=True), pages[locale])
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
        listed = store.list_requests(principal, archived=archived, state=data.get("state"),
                                     cursor=data.get("cursor"), limit=int(data.get("limit", 30)))
        for item in listed["requests"]:
            item["questionStatus"] = (ctx.get(questions.KIND, item["id"], optional=True) or {}).get("status")
        return listed
    key = identifier(data["id"])
    if ctx.op == "A21":
        if "scope" in data:
            require(data["scope"] == "review", "Invalid request scope.")
            trace_authority(ctx)
            return review_receipt(ctx, store, ctx.get("request", key))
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
        if data.get("action") == "link":
            return link_proposal(ctx, store, index, data)
        require("link" not in data, "Use action link to link a proposal.")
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
            require(can_read_catalogue(ctx),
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


def followed(ctx, data):
    """A new or clarified request in plain words is followed by the service. Its record only holds what was found."""
    result = dispatch(ctx, data)
    if ctx.op == "A19" or ctx.op == "A22" and data.get("action", "revise") not in ("withdraw", "archive"):
        questions.open_(ctx, result["id"], result["revision"], result)
    elif ctx.op == "A22":
        questions.close(ctx, result["id"])
    if ctx.op in ("A19", "A22"):
        result["question"] = questions.view(ctx, ctx.get(questions.KIND, result["id"], optional=True), articles(ctx, result["payload"].get("locale", "fr")))
    return result


def handle(ctx, data):
    try:
        return followed(ctx, data)
    except NotFound:
        raise Problem(404, "Request unavailable.") from None
    except Conflict as error:
        raise Problem(409, str(error)) from None

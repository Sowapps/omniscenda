"""Private, author-led discovery on P03 drafts. Handlers use the API transaction."""

import re

import v1_requests
from v1_core import Context, Problem, digest, field, identifier, require
from v1_decisions import authorize, scoped_key
from v1_drafts import (
    assert_scope, controller, evidence_locator, evidence_support, proposal, require_editable, save_revision,
)

VERSION = "relations-1"
COMMON = {
    "classification": "Which types or classes describe the subject?",
    "parts": "What does this subject contain or form part of?",
    "context": "What people, places, works or other subjects give it context?",
    "unexpected": "Which other links emerged from the material?",
}
BY_TYPE = {
    "event": {
        "event.organizers": "Who organized the event?",
        "event.participants": "Who participated, and in what role?",
        "event.place": "Where did it take place?",
    },
    "person": {
        "person.roles": "Which roles and affiliations are supported?",
        "person.works": "What did the person create or contribute to?",
    },
    "organization": {
        "organization.members": "Who founded, governed or belonged to it?",
        "organization.activities": "What activities did the organization carry out?",
    },
    "place": {
        "place.location": "Which places contain it, and how has that changed?",
    },
    "work": {
        "work.creators": "Who created or performed the work?",
        "work.editions": "Which versions, editions or adaptations are related?",
    },
    "software": {
        "software.versions": "Which releases or variants are relevant?",
        "software.dependencies": "Which dependencies or supported platforms apply to this version?",
    },
}
CLASSIFICATION = ("is_a", "instance_of", "has_subtype", "has_instance")
REPRESENTATIONS = ("within-subject", "separate-record", "undecided")
ANSWER_STATES = ("findings", "no-evidence", "supported-absence", "inapplicable", "deferred")


def _fields(data, allowed):
    require(isinstance(data, dict) and data.keys() <= set(allowed.split()), "Unexpected discovery fields.")


def _text(data, key, maximum=1024):
    value = field(data, key, maximum)
    require("\x00" not in value, f"Invalid {key}.")
    return value


def _choice(data, key, options):
    value = data.get(key)
    require(isinstance(value, str) and value in options, f"Invalid {key}.")
    return value


def _types(value):
    if isinstance(value, str):
        value = value.split(",") if value else []
    require(isinstance(value, list) and len(value) <= len(BY_TYPE)
            and all(isinstance(item, str) and item in BY_TYPE for item in value), "Invalid subject types.")
    require(len(value) == len(set(value)), "Duplicate subject type.")
    return sorted(value)


def _questions(types):
    questions = dict(COMMON)
    for name in types:
        questions.update(BY_TYPE[name])
    return questions


def _draft(ctx, data, *, mutation=False):
    row = proposal(ctx, data, mutation=mutation)
    require(row["owner"] == ctx.user and "measurement" not in row, "Record unavailable.", 404)
    require_editable(row)
    return row


def _draft_binding(row):
    # Proposal revision changes in L02 itself. Bind the actual reviewed inputs instead.
    keys = ("type", "statement", "title", "locale", "time", "base", "target",
            "authorController", "claims", "sources", "evidence", "attachments")
    return digest([row.get(key) for key in keys])


def _evidence(ctx, row, raw, revisions, *, support=False):
    require(isinstance(raw, list) and len(raw) <= 20, "Invalid evidence references.")
    require(not support or raw, "Retained evidence is required.")
    references = []
    for item in raw:
        _fields(item, "id locator")
        key = identifier(item.get("id"))
        require(key in row["evidence"], "Evidence must be attached to this draft.")
        evidence = ctx.get("evidence", key)
        if support:
            require(evidence_support(ctx, row["authorController"], evidence),
                    "Independently authenticated retained evidence is required.", 409)
        revisions[key] = evidence["revision"]
        reference = {"id": key, "locator": evidence_locator(item)}
        require(reference not in references, "Duplicate evidence location.")
        references.append(reference)
    return references


def _assessment(raw):
    _fields(raw, "impact uncertainty cost granularity representation followUp rationale trigger")
    assessment = {key: _text(raw, key) for key in ("impact", "uncertainty", "cost", "granularity", "rationale")}
    assessment["representation"] = _choice(raw, "representation", REPRESENTATIONS)
    assessment["followUp"] = _choice(raw, "followUp", ("intake-only", "reassess", "investigate"))
    if assessment["followUp"] == "reassess":
        assessment["trigger"] = _text(raw, "trigger")
    else:
        require("trigger" not in raw, "A trigger belongs to reassessment.")
    return assessment


def _finding(raw):
    resolution = _choice(raw, "resolution", ("known", "ambiguous", "gap"))
    extra = {"known": "target", "ambiguous": "candidates", "gap": "qualification requestText"}
    _fields(raw, "id assertion kind label resolution identityReason evidence period version assessment " + extra[resolution])
    assertion = _choice(raw, "assertion", ("mention", "relation", "classification"))
    kind = _text(raw, "kind", 64)
    require(re.fullmatch(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*", kind), "Invalid relation kind.")
    require(assertion == "mention" or (assertion == "classification") == (kind in CLASSIFICATION),
            "Use a classification kind for a classification finding.")
    result = {"id": identifier(raw.get("id")), "assertion": assertion, "kind": kind,
              "label": _text(raw, "label", 160), "resolution": resolution,
              "identityReason": _text(raw, "identityReason")}
    for name in ("period", "version"):
        if name in raw:
            result[name] = _text(raw, name, 160)
    if "assessment" in raw or resolution == "gap":
        result["assessment"] = _assessment(raw.get("assessment"))
    if resolution == "known":
        result["target"] = identifier(raw.get("target"))
    elif resolution == "ambiguous":
        candidates = raw.get("candidates", [])
        require(isinstance(candidates, list) and len(candidates) <= 20, "Invalid identity candidates.")
        result["candidates"] = list(dict.fromkeys(identifier(item) for item in candidates))
    else:
        result["qualification"] = _choice(
            raw, "qualification", ("missing-from-projection", "unknown", "inaccessible", "disputed", "indeterminable"))
        result["requestText"] = _text(raw, "requestText", 2048)
    return result


def _answer(ctx, row, raw, evidence_revisions, findings):
    state = _choice(raw, "status", ANSWER_STATES)
    answer = {"status": state, "scopeChecked": _text(raw, "scopeChecked"),
              "reason": _text(raw, "reason")}
    if state == "findings":
        _fields(raw, "status scopeChecked reason findings")
        items = raw.get("findings")
        require(isinstance(items, list) and 0 < len(items) <= 20, "Expected one to twenty findings.")
        answer["findings"] = []
        for item in items:
            require(isinstance(item, dict), "Invalid finding.")
            finding = _finding(item)
            key = finding["id"]
            require(key not in findings, "Duplicate finding ID.")
            # A proposed edge to a known subject needs evidence of the asserted relation.
            support = finding["resolution"] == "known" and finding["assertion"] != "mention"
            finding["evidence"] = _evidence(ctx, row, item.get("evidence"), evidence_revisions, support=support)
            findings[key] = finding
            answer["findings"].append(finding)
    elif state in ("no-evidence", "supported-absence"):
        _fields(raw, "status scopeChecked reason evidence")
        answer["evidence"] = _evidence(ctx, row, raw.get("evidence", []), evidence_revisions,
                                       support=state == "supported-absence")
    else:
        _fields(raw, "status scopeChecked reason")
    return answer


def _known_targets(ctx, row, findings):
    requested = set()
    for item in findings.values():
        if item["resolution"] == "known":
            requested.add(item["target"])
        requested.update(item.get("candidates", []))
    if not requested:
        return {}
    revisions = {}
    for article in v1_requests.articles(ctx, row["locale"]):
        key = article["id"]
        if key in requested:
            require(key not in revisions and article.get("revision") is not None,
                    "Related subject identity is ambiguous in the reading projection.", 409)
            revisions[key] = article["revision"]
    require(requested == revisions.keys(), "Related subject unavailable in the reading projection.", 409)
    return revisions


def _review(ctx, row, types, raw_answers):
    require(isinstance(raw_answers, dict) and raw_answers.keys() <= _questions(types).keys(),
            "Answers must use current questionnaire questions.")
    evidence_revisions = {}
    findings = {}
    answers = {}
    for key in _questions(types):
        if key in raw_answers:
            raw = raw_answers[key]
            require(isinstance(raw, dict), "Invalid questionnaire answer.")
            answers[key] = _answer(ctx, row, raw, evidence_revisions, findings)
    targets = _known_targets(ctx, row, findings)
    return answers, findings, evidence_revisions, targets


def _base_relations(row):
    added = row.get("discovery", {}).get("addedRelations", [])
    return [edge for edge in row.get("relations", []) if edge not in added]


def _relation_changes(row, findings):
    existing = _base_relations(row)
    by_target = {(edge["kind"], edge["target"]): edge for edge in existing}
    proposed = {}
    for item in findings.values():
        if item["resolution"] != "known" or item["assertion"] == "mention":
            continue
        key = item["kind"], item["target"]
        edge = proposed.setdefault(key, {"kind": key[0], "target": key[1], "label": item["label"], "refs": []})
        require(edge["label"] == item["label"], "Use a consistent label for the same relation.")
        edge["refs"] = list(dict.fromkeys(edge["refs"] + [ref["id"] for ref in item["evidence"]]))
    added = []
    for key, edge in proposed.items():
        if key in by_target:
            require(by_target[key] == edge, "Relation conflicts with an existing draft relation.", 409)
        else:
            added.append(edge)
    return existing + added, added


def _current_review(ctx, row):
    saved = row.get("discovery")
    require(saved and saved.get("version") == VERSION and saved.get("binding") == _draft_binding(row),
            "Review the current questionnaire again.", 409)
    _, findings, evidence, targets = _review(ctx, row, saved["types"], saved["answers"])
    require((evidence, targets) == (saved["evidenceRevisions"], saved["targetRevisions"]),
            "Questionnaire dependencies changed. Review the current answers again.", 409)
    require(_relation_changes(row, findings)[0] == row.get("relations", []),
            "Draft relations changed. Review the current answers again.", 409)
    return saved, findings


def invalidate_for_revision(row):
    """Return fields to merge into the P06 replacement before save_revision."""
    saved = row.get("discovery")
    if saved is None:
        return {}
    return {"discovery": {"types": saved["types"], "invalidated": True},
            "relations": _base_relations(row)}


def validate_for_submission(ctx, row):
    """Raise Problem if an adopted questionnaire cannot accompany P08."""
    if "discovery" not in row:
        return
    saved, _ = _current_review(ctx, row)
    require(saved["answers"].keys() == _questions(saved["types"]).keys(),
            "Complete the questionnaire before submission.", 409)


def _view(row, types, *, dependencies_current=True):
    saved = row.get("discovery", {})
    valid = (saved.get("version") == VERSION and saved.get("binding") == _draft_binding(row)
             and saved.get("types") == types and dependencies_current)
    answers = saved["answers"] if valid else {}
    questions = _questions(types)
    return {"proposalId": row["id"], "revision": row["revision"], "questionnaireVersion": VERSION,
            "availableTypes": sorted(BY_TYPE), "types": types, "questions": questions, "answers": answers,
            "missing": sorted(questions.keys() - answers.keys()), "needsRecheck": bool(saved) and not valid}


def _show(ctx, data):
    _fields(data, "id types scope")
    row = _draft(ctx, data)
    saved = row.get("discovery", {})
    types = _types(data.get("types", saved.get("types", [])))
    if saved and saved.get("types") == types:
        try:
            _current_review(ctx, row)
        except Problem as error:
            if error.status not in (404, 409):
                raise
            return _view(row, types, dependencies_current=False)
    return _view(row, types)


def _save(ctx, data):
    _fields(data, "id revision questionnaireVersion types answers reason scope")
    row = _draft(ctx, data, mutation=True)
    require(data.get("questionnaireVersion") == VERSION, "Questionnaire version changed.", 409)
    reason = _text(data, "reason")
    row = dict(row, authorController=controller(ctx))
    types = _types(data.get("types", row.get("discovery", {}).get("types", [])))
    answers, findings, evidence, targets = _review(ctx, row, types, data.get("answers"))
    relations, added = _relation_changes(row, findings)
    original = [item for item in row["claims"] if not item.get("relationClaim")]
    assertions = [{"id":"edge-"+digest(edge)[:32], "relationClaim":True, "kind":"fact",
                   "text":f'{edge["kind"]} → {edge["label"]} ({edge["target"]})', "evidence":edge["refs"]}
                  for edge in added]
    proposed = dict(row,claims=original+assertions)
    require(len(proposed["claims"])<=1000 and len({c["id"] for c in proposed["claims"]})==len(proposed["claims"]),
            "Too many or conflicting relation assertions.",409)
    updated = save_revision(ctx, row, {
        "claims":proposed["claims"],
        "relations": relations,
        "discovery": {"version": VERSION, "types": types, "answers": answers, "reason": reason,
                      "binding": _draft_binding(proposed), "addedRelations": added,
                      "evidenceRevisions": evidence, "targetRevisions": targets},
    })
    return dict(_view(updated, types), relations=relations, invalidatedRevision=row["revision"])


def _convert(ctx, data):
    _fields(data, "id revision findingId reason scope")
    row = _draft(ctx, data, mutation=True)
    authorize(ctx, "A19")
    reason = _text(data, "reason")
    key = identifier(data.get("findingId"))
    _, findings = _current_review(ctx, row)
    gap = findings.get(key)
    require(gap and gap["resolution"] == "gap", "Select an identified gap.", 409)
    require(gap["assessment"]["followUp"] == "investigate", "The gap is not marked for investigation.", 409)

    # Deduplicate the same request intent even with a different API token or proposal revision.
    dimensions = {name: gap.get(name) for name in ("kind", "label", "requestText", "period", "version")}
    dimensions["granularity"] = gap["assessment"]["granularity"]
    conversion = scoped_key("discovery-need", ctx, ctx.user, row["id"], key, row["locale"], dimensions)
    previous = ctx.get("discovery_need", conversion, optional=True)
    if previous:
        return previous["result"]

    request_ctx = Context(ctx.db, ctx.home, ctx.actor, "A19", ctx.domain, ctx.now)
    request_ctx.public = ctx.public
    receipt = v1_requests.handle(request_ctx, {
        "text": gap["requestText"], "locale": row["locale"],
        "context": {"proposalId": row["id"], "findingId": key},
    })
    result = {"proposalId": row["id"], "findingId": key, "requestId": receipt["id"]}
    ctx.save("discovery_need", conversion, {"result": result, "proposalRevision": row["revision"], "reason": reason})
    return result


OPERATIONS = {"L01": _show, "L02": _save, "L03": _convert}


def handle(ctx, data):
    """Dispatch an authorized L01, L02 or L03 within the service transaction."""
    require(isinstance(data, dict), "Expected an object.")
    require(ctx.op in OPERATIONS, "Unknown discovery operation.", 404)
    assert_scope(ctx, data)
    if ctx.op != "L01":
        require(ctx.db.in_transaction, "Transaction required.", 503)
    return OPERATIONS[ctx.op](ctx, data)

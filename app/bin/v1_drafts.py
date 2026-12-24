"""Private proposal drafts, measurement receipts and evidence-use controls."""
from datetime import UTC, date, datetime
from decimal import Decimal
import json
import re

from v1_core import digest, field, identifier, new_id, require


RIGHTS = ("cite", "retain", "display", "translate", "redistribute")
TYPES = ("new", "correction", "relation", "source", "objection", "merge", "split", "withdrawal")
EDITABLE = ("draft", "changes")
NEXT_ACTION = {"draft": "check", "changes": "revise", "pending": "await_review",
               "hold": "await_reassessment"}


def revision(value, *, optional=False):
    if optional and value is None:
        return None
    require(type(value) is int and 0 < value < 2**63, "Invalid revision.")
    return value


def calendar_date(value):
    require(isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value),
            "Use YYYY-MM-DD.")
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        require(False, "Invalid date.")


def hex_digest(value, size=64):
    require(isinstance(value, str) and re.fullmatch(rf"[0-9a-f]{{{size}}}", value),
            "Invalid digest.")
    return value


def ids(value):
    require(isinstance(value, list) and len(value) <= 100, "Invalid identifier list.")
    return list(dict.fromkeys(identifier(item) for item in value))


def controller(ctx):
    return identifier(ctx.actor.get("controller"))


def require_author(ctx):
    if ctx.actor.get("kind") == "agent" and "editorialRole" in ctx.actor:
        require(ctx.actor["editorialRole"] == "author" and controller(ctx) == ctx.user,
                "The author mandate is required.", 403)


def assert_scope(ctx, data):
    require(data.get("scope", ctx.domain) == ctx.domain, "Unavailable scope.", 404)


def payload(row):
    return {key: value for key, value in row.items()
            if key not in ("id", "revision", "owner", "domain", "updated")}


def proposal(ctx, data, *, mutation=False):
    if mutation:
        require_author(ctx)
    current = ctx.get("proposal", identifier(data.get("id")))
    require(current["owner"] == ctx.user or (ctx.admin and not mutation), "Record unavailable.", 404)
    if mutation:
        require(current["revision"] == revision(data.get("revision")), "Revision conflict.", 409)
    return current


def require_editable(row):
    require(row["status"] in EDITABLE, "This proposal revision cannot be edited.", 409)


def checked_links(ctx, value):
    evidence = ids(value)
    for key in evidence:
        ctx.get("evidence", key)
    return evidence


def claim_fields(item):
    kind = item.get("kind", "fact")
    require(kind in ("fact", "attribution"), "Unknown assertion type.")
    fields = {"kind": kind} if "kind" in item else {}
    if "heading" in item:
        fields["heading"] = field(item, "heading", 120)
    return fields


def claims_from(ctx, data, statement):
    sources = checked_links(ctx, data.get("sources", data.get("evidence", [])))
    proposed = data.get("claims", [{"id": "claim-1", "text": statement, "evidence": sources}])
    require(isinstance(proposed, list) and 0 < len(proposed) <= 100, "Invalid claims.")
    claims = []
    seen = set()
    for claim in proposed:
        require(isinstance(claim, dict), "Invalid claim.")
        key = identifier(claim.get("id"))
        require(key not in seen, "Duplicate claim ID.")
        seen.add(key)
        claims.append({"id": key, "text": field(claim, "text"), **claim_fields(claim),
                       "evidence": checked_links(ctx, claim.get("evidence", sources))})
    return claims, sources


def pointer(value, label, *, bare=False):
    if value is None:
        return None
    if bare and isinstance(value, str):
        return identifier(value)
    require(isinstance(value, dict), f"Invalid {label}.")
    version = value.get("revision")
    version = identifier(version) if isinstance(version, str) else revision(version)
    return {"id": identifier(value.get("id")), "revision": version}


def edit_fields(ctx, data, kind, now, existing=None):
    statement = field(data, "statement")
    claims, sources = claims_from(ctx, data, statement)
    existing = existing or {}
    base = pointer(data.get("base", existing.get("base")), "base", bare=True)
    target = pointer(data.get("target", existing.get("target")), "target", bare=True)
    require(kind != "correction" or base is not None, "A correction requires a base.")
    require(kind != "new" or base is None, "A new item has no previous record.")
    time = data.get("time", now)
    time = calendar_date(time) if isinstance(time, str) else time
    require(isinstance(time, str) or type(time) is int and 0 <= time < 2**63, "Invalid time.")
    locale = data.get("locale", existing.get("locale", "fr"))
    require(locale in ("fr", "en"), "Unsupported article language.")
    title = field(data, "title", 160) if "title" in data else existing.get("title", statement[:160])
    content = {"statement": statement, "title": title, "locale": locale,
            "claims": claims, "sources": sources, "base": base,
            "target": target, "time": time,
            "evidence": list(dict.fromkeys(sources + [key for claim in claims for key in claim["evidence"]]))}
    from v1_fields import edit_fields as rich_fields
    return rich_fields(ctx, data, content, existing)


def duplicate_hints(ctx, row):
    statement = " ".join(row["statement"].split()).casefold()
    hints = []
    for _, other in ctx.scan("proposal", owner=row["owner"]):
        if other["id"] == row["id"] or other["status"] in ("withdrawn", "declined", "excluded"):
            continue
        if other["type"] == row["type"] and " ".join(other["statement"].split()).casefold() == statement:
            if other.get("target") == row.get("target") and other.get("base") == row.get("base"):
                hints.append(other["id"])
                if len(hints) == 20:
                    break
    return hints


def save_draft(ctx, data, **extra):
    require_author(ctx)
    kind = data.get("type", "new")
    require(kind in TYPES, "Invalid proposal type.")
    content = edit_fields(ctx, data, kind, ctx.now)
    content.update(extra, type=kind, status="draft", authorController=controller(ctx))
    key = new_id("proposal")
    hints = duplicate_hints(ctx, dict(content, id=key, owner=ctx.user))
    return dict(ctx.save("proposal", key, content), duplicateHints=hints)


def create_proposal(ctx, data):
    """Create a draft for the authorized contributor, including calls from A13."""
    require(isinstance(data, dict), "Expected an object.")
    assert_scope(ctx, data)
    result = getattr(ctx, "campaign_result", None)
    extra = {"campaignResult": result} if result else {}
    target = getattr(ctx, "enrichment_target", None)
    if target is not None:
        require(data.get("type") == "correction" and data.get("base") == target
                and "target" not in data, "Invalid campaign correction.", 409)
        if result and ctx.op == "P03" and getattr(ctx, "extend_intro", False) is True:
            extra["extendIntro"] = True
        return save_draft(ctx, data, enrichment=True, **extra)
    return save_draft(ctx, data, **extra)


def evidence_right(row, operation, now):
    if not row or row.get("authenticated") is not True:
        return False
    expires = row.get("expires", {}).get(operation)
    return row.get("rights", {}).get(operation) is True and (expires is None or now < expires)


def evidence_support(ctx, author, row):
    if (row is None or row.get("custody") != "retained" or not row.get("authenticatedByController")
            or row["authenticatedByController"] == author):
        return False
    row = protected_evidence(ctx, row)
    return evidence_right(row, "retain", ctx.now) and evidence_right(row, "cite", ctx.now)


def eligible(ctx, row):
    """Check current source-use eligibility per claim, inside the caller's transaction."""
    if row.get("domain") != ctx.domain or not row.get("authorController") or not row.get("claims"):
        return False
    for claim in row["claims"]:
        candidates = (ctx.get("evidence", key, optional=True) for key in claim.get("evidence", []))
        if not any(evidence_support(ctx, row["authorController"], item) for item in candidates):
            return False
    return True


def exact_measurement(value):
    # Decimal is supplied by the transport for unquoted JSON decimal tokens.
    require(type(value) in (str, int, Decimal), "Provide an exact decimal token.")
    literal = str(value)
    match = re.fullmatch(r"-?([0-9]+)(?:\.([0-9]+))?(?:[eE]([+-]?[0-9]+))?", literal)
    require(match is not None and len(literal) <= 96, "Invalid measurement value.")
    integer, fraction, exponent = match.groups()
    scale = int(exponent or "0") - len(fraction or "")
    coefficient = (integer + (fraction or "")).lstrip("0") or "0"
    require(-10000 <= scale <= 10000 and len(coefficient) <= 63, "Measurement is out of bounds.")
    require(len(integer) == 1 or integer[0] != "0", "Invalid decimal token.")
    return literal


def measurement_sources(ctx, raw):
    require(isinstance(raw, list) and 0 < len(raw) <= 4, "Expected one to four sources.")
    supplied = []
    linked = []
    indispensable = []
    for entry in raw:
        if isinstance(entry, str):
            item = ctx.get("evidence", identifier(entry))
            supplied.append({"evidenceId": item["id"]})
            linked.append(item["id"])
            indispensable.append(item["id"])
            continue
        require(isinstance(entry, dict), "Invalid measurement source.")
        role = entry.get("role")
        retention = entry.get("retention")
        require(role in ("indispensable", "supplementary") and retention in ("retain", "reference_only"),
                "Invalid source role or retention.")
        source = identifier(entry.get("source_id"))
        edition = identifier(entry.get("revision"))
        fingerprint = hex_digest(entry.get("sha256"))
        reference = {"source_id": source, "revision": edition, "sha256": fingerprint,
                     "role": role, "retention": retention}
        supplied.append(reference)
        matches = [item["id"] for _, item in ctx.scan("evidence")
                   if (item["source"], item["edition"], item["digest"]) == (source, edition, fingerprint)]
        if len(matches) == 1:
            linked.append(matches[0])
            if role == "indispensable" and retention == "retain":
                indispensable.append(matches[0])
    identities = [item.get("evidenceId") or (item["source_id"], item["revision"]) for item in supplied]
    require(len(identities) == len(set(identities)), "Duplicate measurement source.")
    return supplied, list(dict.fromkeys(linked)), list(dict.fromkeys(indispensable))


def receipt_key(ctx, external_id):
    return digest([ctx.domain, ctx.user, external_id])


def measure(ctx, data):
    require_author(ctx)
    assert_scope(ctx, data)
    external_id = identifier(data.get("proposal_id", data.get("id")))
    if "contract" in data or "operation" in data or "proposal_schema" in data:
        require((data.get("contract"), data.get("operation"), data.get("proposal_schema")) ==
                ("os-service/1", "submit_proposal", "os-proposal/1")
                and re.fullmatch(r"P-[a-f0-9]{32}", external_id), "Invalid measurement envelope.")
    base = hex_digest(data.get("base"), 40)
    require(isinstance(data.get("target"), dict), "Expected a measurement target and revision.")
    target = pointer(data["target"], "target")
    change = data.get("change")
    require(isinstance(change, dict) and change.get("kind") == "replace_measurement"
            and change.get("unit") in ("mm", "ms"), "Invalid measurement change.")
    fact_id = identifier(change["factId"]) if "factId" in change else None
    change = {"kind": "replace_measurement", "value": exact_measurement(change.get("value")),
              "unit": change["unit"]}
    if fact_id:
        change["factId"] = fact_id
    sources, links, indispensable = measurement_sources(ctx, data.get("sources"))
    binding = digest({"base": base, "target": target, "change": change, "sources": sources})
    key = receipt_key(ctx, external_id)
    previous = ctx.get("measurement_receipt", key, optional=True)
    if previous:
        require(previous["binding"] == binding, "Measurement receipt conflict.", 409)
        return previous["result"]
    support = any(evidence_support(ctx, controller(ctx), ctx.get("evidence", item))
                  for item in indispensable)
    status = "needs_qualification" if support else "hold"
    text = (fact_id + " · " if fact_id else "") + f"{change['value']} {change['unit']}"
    row = save_draft(ctx, {"type": "correction", "base": base, "target": target,
                           "statement": f"Replace the measurement with {text}.", "sources": links,
                           "claims": [{"id": "measurement", "text": text, "evidence": indispensable}]},
                     measurement=change)
    result = {"proposalId": row["id"], "revision": row["revision"], "proposal_id": external_id,
              "proposal_schema": "os-proposal/1", "disposition": status,
              "recorded_at": datetime.fromtimestamp(ctx.now, UTC).isoformat().replace("+00:00", "Z"),
              "qualification": "not_assessed" if support else "abstain", "change": change}
    ctx.save("measurement_receipt", key, {"binding": binding, "result": result})
    return result


def receipt(ctx, data):
    key = receipt_key(ctx, identifier(data.get("id", data.get("proposal_id"))))
    return ctx.get("measurement_receipt", key)["result"]


def list_proposals(ctx, data):
    assert_scope(ctx, data)
    owner = data.get("owner", None if ctx.admin else ctx.user)
    if owner is not None:
        identifier(owner)
    require(ctx.admin or owner == ctx.user, "Queue unavailable.", 404)
    kind, stage = data.get("type"), data.get("stage")
    if kind is not None:
        require(kind in TYPES, "Invalid proposal type.")
    if stage is not None:
        identifier(stage)
    day = calendar_date(data["date"]) if "date" in data else None
    if day:
        days = (date.fromisoformat(day) - date(1970, 1, 1)).days
        start = days * 86400

    def visible(item):
        observed = item["time"]
        return ((kind is None or item["type"] == kind)
                and (day is None or observed == day or type(observed) is int
                     and start <= observed < start + 86400))

    for name in ("limit", "cursor"):
        if name in data:
            value = data[name]
            require(type(value) is int or isinstance(value, str) and re.fullmatch(r"[0-9]{1,19}", value),
                    "Invalid page.")
    page = ctx.page("proposal", data, visible=visible, owner=owner, status=stage)
    page["items"] = [{"id": row["id"], "revision": row["revision"], "owner": row["owner"],
                      "type": row["type"], "stage": row["status"], "time": row["time"],
                      "reason": row.get("reason"),
                      "nextAction": NEXT_ACTION.get(row["status"])} for row in page["items"]]
    return page


def show(ctx, data):
    current = proposal(ctx, data)
    selected = revision(data.get("revision"), optional=True)
    row = ctx.get("proposal", current["id"], selected) if selected else current
    prior = ctx.get("proposal", row["id"], row["revision"] - 1) if row["revision"] > 1 else {}
    diff = {key: {"before": prior.get(key), "after": row.get(key)}
            for key in ("statement", "claims", "base", "target", "evidence", "measurement",
                        "articleFields", "composition", "discovery", "relations")
            if prior.get(key) != row.get(key)}
    decision = ctx.get("decision",row["decisionId"],optional=True) if row.get("decisionId") else None
    return {"proposal": row, "diff": diff, "currentRevision": current["revision"],
            "decisionReason": decision["reason"] if decision else None,
            "nextAction": NEXT_ACTION.get(current["status"]), "decisionId": current.get("decisionId")}


def save_revision(ctx, row, changes):
    require_author(ctx)
    content = payload(row)
    if row.get("decisionId"):
        content["previousDecisionId"] = content.pop("decisionId")
    content.pop("checkId", None)
    content.pop("evidenceRevisions", None)
    content.update(changes, status="draft", authorController=controller(ctx),
                   invalidatedRevision=row["revision"])
    return ctx.save("proposal", row["id"], content, row["revision"])


def revise(ctx, data):
    row = proposal(ctx, data, mutation=True)
    require_editable(row)
    reason = field(data, "reason")
    replacement = data.get("replacement", data)
    require(isinstance(replacement, dict), "Invalid replacement.")
    assert_scope(ctx, replacement)
    require("type" not in replacement or replacement["type"] == row["type"],
            "Use a new proposal to change its type.")
    require(not row.get("campaignResult") and not row.get("enrichment"),
            "Recommission campaign material before revising it.", 409)
    require("measurement" not in row, "Create a new measurement receipt for a replacement.", 409)
    content = edit_fields(ctx, replacement, row["type"], row["time"], row)
    content.update(reason=reason, response=field(data, "response") if "response" in data else reason,
                   attachments=[])
    if "discovery" in row:
        from v1_discovery import invalidate_for_revision
        content.update(invalidate_for_revision(row))
    updated = save_revision(ctx, row, content)
    return {"proposal": updated, "invalidatedRevision": row["revision"]}


def check_findings(ctx, row):
    if "discovery" in row:
        from v1_discovery import validate_for_submission
        validate_for_submission(ctx, row)
    if row["type"] in ("merge","split"):
        from v1_identity import pointers
        pointers(row)
    if row.get("composition"):
        from v1_pages import check as check_page
        check_page(ctx,row)
    proofs = {key: ctx.get("evidence", key, optional=True) for key in row["evidence"]}
    blockers = []
    for claim in row["claims"]:
        if not any(evidence_support(ctx, row["authorController"], proofs.get(key))
                   for key in claim["evidence"]):
            blockers.append({"claimId": claim["id"], "reason": "Requires authenticated retained support."})
    contradictions = [link for link in row.get("attachments", []) if link["role"] == "contradiction"]
    if "measurement" in row:
        for _, other in ctx.scan("proposal", owner=row["owner"]):
            change = other.get("measurement")
            if (change and other["id"] != row["id"] and other["status"] not in ("declined", "withdrawn", "excluded")
                    and other["base"] == row["base"] and other["target"] == row["target"]
                    and change["unit"] == row["measurement"]["unit"]
                    and Decimal(change["value"]) != Decimal(row["measurement"]["value"])):
                contradictions.append({"proposalId": other["id"], "reason": "Different exact measurement."})
                if len(contradictions) >= 20:
                    break
    return {"eligible": not blockers, "blockers": blockers, "duplicates": duplicate_hints(ctx, row),
            "contradictions": contradictions,
            "evidence": {key: item["revision"] if item else None for key, item in proofs.items()}}


def check(ctx, data):
    row = proposal(ctx, data, mutation=True)
    require_editable(row)
    findings = check_findings(ctx, row)
    saved = ctx.save("proposal_check", new_id("check"),
                     dict(findings, proposalId=row["id"], proposalRevision=row["revision"]))
    return {"checkId": saved["id"], "proposalId": row["id"], "revision": row["revision"], **findings}


def submit(ctx, data):
    row = proposal(ctx, data, mutation=True)
    require_editable(row)
    saved = ctx.get("proposal_check", identifier(data.get("checkId")))
    require(saved["owner"] == ctx.user and saved["proposalId"] == row["id"]
            and saved["proposalRevision"] == row["revision"], "Check does not match this revision.", 409)
    findings = check_findings(ctx, row)
    if not saved["eligible"] or not findings["eligible"] or findings["evidence"] != saved["evidence"]:
        return {"proposalId": row["id"], "revision": row["revision"], "status": row["status"],
                "submitted": False, "reason": "Run a new check with current eligible evidence.",
                "blockers": findings["blockers"]}
    from v1_decisions import open_review

    proposed = ctx.save("proposal", row["id"], dict(payload(row), status="pending", checkId=saved["id"],
                                                  evidenceRevisions=findings["evidence"]), row["revision"])
    review = open_review(ctx, "proposal", proposed)
    return {"proposalId": row["id"], "revision": proposed["revision"], "status": "pending",
            "submitted": True, "reviewId": review["id"]}


def withdraw(ctx, data):
    from v1_decisions import controlling
    require_author(ctx)
    row = proposal(ctx, data)
    require(row["owner"] == ctx.user, "Record unavailable.", 404)
    expected = revision(data.get("revision"))
    head = controlling(ctx,"proposal",row)
    if head and head != row.get("previousDecisionId"):
        previous = ctx.get("proposal", row["id"], expected)
        require(expected == row["revision"] or previous["status"] == "pending", "Revision conflict.", 409)
        return {"proposalId": row["id"], "revision": row["revision"], "status": row["status"],
                "decisionId": head}
    require(row["revision"] == expected, "Revision conflict.", 409)
    require(row["status"] == "pending", "Only a pending submission can be withdrawn.", 409)
    closed = ctx.save("proposal", row["id"], dict(payload(row), status="withdrawn",
                                                 reason=field(data, "reason")), row["revision"])
    return {"proposalId": row["id"], "revision": closed["revision"], "status": "withdrawn"}


def rights_input(value, *, complete=False):
    require(isinstance(value, dict) and value and set(value) <= set(RIGHTS)
            and all(type(flag) is bool for flag in value.values()), "Invalid evidence rights.")
    require(not complete or set(value) == set(RIGHTS), "Provide all evidence rights.")
    return value


def effective_rights(row, now):
    return {operation: evidence_right(row, operation, now) for operation in RIGHTS}


def human_right_limits(ctx, row):
    if "humanRights" in row:
        return row["humanRights"]
    if not row.get("authenticated"):
        return {}
    # Legacy events identify the uses actually reviewed. Full evidence snapshots
    # also contain values carried over from other actors and other uses.
    events = ctx.db.execute("""
        SELECT json_extract(content, '$.evidenceRevision') AS previous_revision,
               json_extract(content, '$.operations')
        FROM records
        WHERE kind = 'evidence_access' AND domain = ?
          AND json_extract(content, '$.evidenceId') = ?
          AND json_extract(content, '$.type') = 'restoration'
          AND json_extract(content, '$.editorialRole') IS NULL
          AND json_extract(content, '$.evidenceRevision') < ?
        ORDER BY previous_revision DESC
    """, (row["domain"], row["id"], row["revision"]))
    limits = {}
    for previous, operations in events:
        reviewed = set(json.loads(operations)) - limits.keys()
        if reviewed:
            snapshot = ctx.get("evidence", row["id"], previous + 1)
            for operation in reviewed:
                limits[operation] = {"allowed": snapshot["declaredRights"][operation],
                                     "validUntil": snapshot["expires"].get(operation)}
            if len(limits) == len(RIGHTS):
                break
    return limits


def limit_rights(rights, expires, limits):
    rights, expires = dict(rights), dict(expires)
    for operation, ruling in limits.items():
        if not ruling["allowed"]:
            rights[operation] = False
        limit = ruling["validUntil"]
        end = expires.get(operation)
        if limit is not None and (end is None or end > limit):
            expires[operation] = limit
    return rights, expires


def protected_evidence(ctx, row):
    # Existing rows may already carry a renewal that exceeded a human ruling.
    if "humanRights" in row or not row.get("authenticated"):
        return row
    limits = human_right_limits(ctx, row)
    rights, expires = limit_rights(row.get("rights", {}), row.get("expires", {}), limits)
    return dict(row, rights=rights, expires=expires, humanRights=limits)


def evidence_locator(data):
    value = field(data, "locator", maximum=1024)
    require(not re.match(r"\s*(?:file:|/|\\|[a-z]:[\\/]|\.\.?[/\\])", value, re.IGNORECASE)
            and not any(ord(character) < 32 for character in value), "Expected a citation locator.")
    return value


def access_event(ctx, row, kind, operations, **details):
    if ctx.actor.get("kind") == "agent" and ctx.actor.get("editorialRole") == "verifier":
        details["editorialRole"] = "verifier"
    return ctx.save("evidence_access", new_id(kind),
                    dict(details, evidenceId=row["id"], evidenceRevision=row["revision"],
                         type=kind, operations=list(operations), founder=ctx.admin, actor=ctx.user))


def register(ctx, data):
    assert_scope(ctx, data)
    custody = data.get("custody")
    require(custody in ("retained", "external"), "Invalid custody.")
    declared = rights_input(data.get("rights"), complete=True)
    require(custody != "external" or not declared["retain"], "External evidence has no retained copy.")
    upstream = checked_links(ctx, data.get("upstream", []))
    row = ctx.save("evidence", new_id("evidence"),
                   {"source": field(data, "source", maximum=512), "edition": field(data, "edition", maximum=512),
                    "digest": hex_digest(data.get("digest")), "locator": evidence_locator(data),
                    "custody": custody, "upstream": upstream, "origin": field(data, "origin", maximum=512),
                    "registeredByController": controller(ctx), "authenticated": False,
                    "declaredRights": declared, "rights": dict.fromkeys(RIGHTS, False),
                    "humanRights": {}, "restrictions": [], "expires": {}, "status": "unverified"})
    event = access_event(ctx, row, "verification", RIGHTS, reason="Independent verification required.")
    return {"evidenceId": row["id"], "revision": row["revision"], "authenticated": False,
            "verificationId": event["id"], "rights": row["rights"]}


def inspect_evidence(ctx, data):
    row = ctx.get("evidence", identifier(data.get("id")))
    purpose = data.get("purpose", "cite")
    require(purpose in RIGHTS, "Invalid evidence-use purpose.")
    rights = effective_rights(row, ctx.now)
    result = {"evidenceId": row["id"], "revision": row["revision"], "source": row["source"],
              "edition": row["edition"], "digest": row["digest"], "custody": row["custody"],
              "origin": row["origin"], "upstream": row["upstream"], "authenticated": row["authenticated"],
              "purpose": purpose, "allowed": rights[purpose], "rights": rights}
    if rights["cite"]:
        result["locator"] = row["locator"]
    if not row["authenticated"]:
        result["omissionReason"] = "Independent verification required."
    elif not rights[purpose]:
        result["omissionReason"] = "This use is restricted or its grant has expired."
    else:
        result["omissionReason"] = "The evidence record contains citation metadata."
    return result


def attach(ctx, data):
    row = proposal(ctx, data, mutation=True)
    require_editable(row)
    key = identifier(data.get("evidenceId"))
    item = ctx.get("evidence", key)
    role = data.get("role")
    require(role in ("support", "contradiction", "context"), "Invalid evidence role.")
    claims = row["claims"]
    claim_id = data.get("claimId", claims[0]["id"] if len(claims) == 1 else None)
    if claim_id is not None:
        require(any(claim["id"] == claim_id for claim in claims), "Unknown claim.")
    require(role != "support" or claim_id is not None, "Select a claim to support.")
    link = {"evidenceId": key, "claimId": claim_id, "role": role,
            "upstream": item["upstream"], "origin": item["origin"]}
    attachments = row.get("attachments", [])
    require(not any(previous["evidenceId"] == key and previous["claimId"] == claim_id
                    for previous in attachments), "Evidence is already attached to this claim.", 409)
    require(role == "support" or not any(claim["id"] == claim_id and key in claim["evidence"]
                                        for claim in claims), "Evidence already supports this claim.", 409)
    if role == "support":
        claims = [dict(claim, evidence=list(dict.fromkeys(claim["evidence"] + [key])))
                  if claim["id"] == claim_id else claim for claim in claims]
    updated = save_revision(ctx, row, {"claims": claims, "attachments": attachments + [link],
                                      "evidence": list(dict.fromkeys(row["evidence"] + [key]))})
    return {"proposal": updated, "attachment": link, "invalidatedRevision": row["revision"]}


def current_evidence(ctx, data):
    assert_scope(ctx, data)
    if ctx.actor.get("kind") != "human":
        require(ctx.actor.get("kind") == "agent" and ctx.actor.get("editorialRole") == "verifier"
                and controller(ctx) == ctx.user and ctx.op in ctx.actor.get("actions", ()),
                "A human operator or a granted verifier mandate is required.", 403)
    row = ctx.get("evidence", identifier(data.get("id")))
    require(row["revision"] == revision(data.get("revision")), "Revision conflict.", 409)
    return row


def changed_rights(ctx, row, content):
    events = [ctx.get("evidence_access", key) for key in content["restrictions"]]
    restricted = {operation for event in events for operation in event["operations"]}
    if "humanRights" not in content:
        content["humanRights"] = human_right_limits(ctx, row)
    content["declaredRights"], content["expires"] = limit_rights(
        content["declaredRights"], content["expires"], content["humanRights"])
    content["rights"] = {operation: content["authenticated"] and operation not in restricted
                        and content["declaredRights"][operation] for operation in RIGHTS}
    return ctx.save("evidence", row["id"], content, row["revision"])


def impact(ctx, evidence_id):
    # Expose candidate impacts to the authorized operator. A decision or projection
    # reconciler owns durable disposition and publication effects.
    descendants = {}
    for _, item in ctx.scan("evidence"):
        for parent in item["upstream"]:
            descendants.setdefault(parent, []).append(item["id"])
    affected = {evidence_id}
    queue = [evidence_id]
    while queue:
        for dependent in descendants.get(queue.pop(), []):
            if dependent not in affected:
                queue.append(dependent)
                affected.add(dependent)
    proposals = []
    for _, row in ctx.scan("proposal"):
        relevant = affected.intersection(row.get("evidence", []))
        if not relevant or row["status"] in ("withdrawn", "declined", "excluded"):
            continue
        claims = [{"id": claim["id"],
                   "retainedSupport": any(evidence_support(ctx, row["authorController"],
                                                          ctx.get("evidence", key, optional=True))
                                          for key in claim["evidence"])}
                  for claim in row["claims"] if affected.intersection(claim["evidence"])]
        proposals.append({"id": row["id"], "revision": row["revision"], "status": row["status"],
                          "evidence": sorted(relevant), "claims": claims,
                          "nextAction": "hold" if any(not claim["retainedSupport"] for claim in claims)
                          else "recheck"})
    return {"dependentEvidence": sorted(affected - {evidence_id}), "proposals": proposals}


def restrict(ctx, data):
    row = current_evidence(ctx, data)
    operation = data.get("operation")
    require(operation in RIGHTS, "Invalid evidence-use operation.")
    reason = field(data, "reason")
    basis = field(data, "basis") if "basis" in data else reason
    review_date = calendar_date(data.get("reviewDate"))
    event = access_event(ctx, row, "restriction", [operation], basis=basis, reason=reason,
                         reviewDate=review_date)
    updated = changed_rights(ctx, row, dict(payload(row), restrictions=row["restrictions"] + [event["id"]]))
    return {"evidenceId": row["id"], "revision": updated["revision"], "restrictionId": event["id"],
            "rights": effective_rights(updated, ctx.now), "impact": impact(ctx, row["id"])}


def restore(ctx, data):
    row = current_evidence(ctx, data)
    operator = controller(ctx)
    require(operator != row["registeredByController"] and ctx.user != row["owner"],
            "Evidence verification requires an independent controller.", 403)
    event = ctx.get("evidence_access", identifier(data.get("restrictionId")))
    require(event["evidenceId"] == row["id"], "Record unavailable.", 404)
    initial = event["type"] == "verification"
    active = row["restrictions"]
    require((initial and not row["authenticated"]) or event["id"] in active,
            "This restriction has already been resolved.", 409)
    require(initial or row["authenticated"], "Verify the evidence before restoring other rights.", 409)
    require(ctx.admin or not event["founder"] or initial, "Founder protection applies.", 403)
    require(initial or ctx.actor.get("kind") == "human" or event.get("editorialRole") == "verifier",
            "Human evidence restrictions require human restoration.", 403)
    renewed = rights_input(data.get("rights"), complete=initial)
    require(set(renewed) <= set(event["operations"]), "Renew only the rights covered by this event.")
    require(row["custody"] != "external" or not renewed.get("retain"), "External evidence has no retained copy.")
    reason = field(data, "reason")
    verification = field(data, "verification")
    until = data.get("validUntil")
    require(until is None or type(until) is int and ctx.now < until < 2**63, "Invalid rights expiry.")
    limits = human_right_limits(ctx, row)
    if ctx.actor.get("kind") == "human":
        limits = dict(limits, **{operation: {"allowed": allowed, "validUntil": until}
                                for operation, allowed in renewed.items()})
    refreshed = access_event(ctx, row, "restoration", renewed, restrictionId=event["id"],
                             reason=reason, verification=verification, validUntil=until)
    updated = changed_rights(ctx, row, dict(payload(row), authenticated=True, status="verified",
                                          authenticatedByController=operator if initial
                                          else row["authenticatedByController"],
                                          humanRights=limits,
                                          declaredRights=dict(row["declaredRights"], **renewed),
                                          expires=dict(row["expires"], **dict.fromkeys(renewed, until)),
                                          restrictions=[key for key in active if key != event["id"]]))
    rights = effective_rights(updated, ctx.now)
    return {"evidenceId": row["id"], "revision": updated["revision"], "restorationId": refreshed["id"],
            "rights": rights, "unresolved": [name for name, allowed in rights.items() if not allowed],
            "impact": impact(ctx, row["id"])}


OPERATIONS = {
    "P01": measure, "P02": receipt, "P03": create_proposal, "P04": list_proposals,
    "P05": show, "P06": revise, "P07": check, "P08": submit, "P09": withdraw,
    "P10": register, "P11": inspect_evidence, "P12": attach, "P13": restrict, "P14": restore,
}


def handle(ctx, data):
    """Dispatch an authorized P01–P14 operation within the service transaction."""
    require(isinstance(data, dict), "Expected an object.")
    require(ctx.op in OPERATIONS, "Unknown contribution operation.", 404)
    assert_scope(ctx, data)
    # Decoder images use draft helpers without the web intake policy.
    from v1_submissions import require_submission
    require_submission(ctx, data)
    return OPERATIONS[ctx.op](ctx, data)

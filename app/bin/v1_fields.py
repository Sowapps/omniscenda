"""Optional proposal fields and their reviewed PHP catalogue representation."""

from collections import Counter
from decimal import Decimal
from hashlib import sha256
import re

from v1_core import Problem, canonical, digest, field, require
from v1_drafts import calendar_date, checked_links, exact_measurement


INPUTS = {"facts", "sections", "variants", "category", "date", "granularity"}
STATUSES = {"documented": "documented", "unknown": "unknown",
            "uncertain": "estimated", "contested": "disputed"}
LOCALE = re.compile(
    r"[a-z]{2,8}(?:-[a-z]{4})?(?:-[a-z]{2}|-[0-9]{3})?"
    r"(?:-(?:[a-z0-9]{5,8}|[0-9][a-z0-9]{3}))*", re.IGNORECASE | re.ASCII)
CHILD_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
INVALID_TEXT = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]")
SCALAR_LITERAL = re.compile(r"[+-]?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?|[0-9]{4}-[0-9]{2}-[0-9]{2}")
PREFIX = "article-field-"
LABELS = {"en": {"date": "Date", "granularity": "Granularity"},
          "fr": {"date": "Date", "granularity": "Granularité"}}


def text(data, name, maximum=4096):
    value = field(data, name, maximum)
    require(not INVALID_TEXT.search(value), f"Invalid {name}.")
    return value


def items(value, maximum, name):
    require(isinstance(value, list) and len(value) <= maximum, f"Invalid {name} list.")
    return value


def provided(data, fields):
    require(isinstance(data, dict) and data.keys() <= fields, "Unexpected article field properties.")


def child_id(item):
    key = item.get("id")
    require(isinstance(key, str) and CHILD_ID.fullmatch(key), "Invalid article field identifier.")
    return key


def fact_value(value):
    if isinstance(value, Decimal):
        return exact_measurement(value)
    if type(value) is str:
        value = text({"value": value}, "value")
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            return calendar_date(value)
        return value
    require(type(value) is bool or type(value) is int and -(2**63) <= value < 2**63,
            "Expected a supported scalar fact value.")
    return value


def fact(ctx, item):
    provided(item, {"id", "label", "value", "status", "reason", "evidence"})
    status = item.get("status")
    require(isinstance(status, str) and status in STATUSES and "value" in item, "Invalid fact status or value.")
    value = item["value"]
    require((status == "unknown") == (value is None), "Only an unknown fact has a null value.")
    reason = text(item, "reason") if "reason" in item or status != "documented" else ""
    return {"id": child_id(item), "label": text(item, "label", 120), "value": fact_value(value)
            if value is not None else None, "status": status, "reason": reason,
            "evidence": checked_links(ctx, item.get("evidence"))}


def section(ctx, item):
    provided(item, {"id", "heading", "text", "evidence"})
    return {"id": child_id(item), "heading": text(item, "heading", 120), "text": text(item, "text"),
            "evidence": checked_links(ctx, item.get("evidence"))}


def rows(ctx, data, name, parse):
    result = [parse(ctx, item) for item in items(data, 100, name)]
    require(len({item["id"] for item in result}) == len(result), f"Duplicate {name} identifier.")
    return result


def sources(content):
    # Rich article titles and introductions share the explicit proposal sources.
    # Older draft conventions also permit sourcing the original through ordinary claims.
    return list(dict.fromkeys(content["sources"] or [
        ref for claim in content["claims"] if not claim["id"].startswith(PREFIX) and not claim.get("relationClaim")
        for ref in claim["evidence"]
    ]))


def originals(row, fields):
    refs = fields["originalEvidence"]
    result = {"title": (row["title"], refs), "lead": (row["statement"], refs)}
    result.update({name: (fields[name], refs) for name in ("type", "date", "granularity") if name in fields})
    for group in ("facts", "sections"):
        for part in fields.get(group, []):
            key = f"{group[:-1]}.{part['id']}"
            result[key] = ({name: value for name, value in part.items() if name not in ("id", "evidence")},
                           part["evidence"])
    return result


def translatable(original):
    result = {key: pair for key, pair in original.items() if key in ("title", "lead", "type", "granularity")}
    for path, (value, refs) in original.items():
        if isinstance(value, dict):
            result.update({f"{path}.{key}": (item, refs) for key, item in value.items()
                           if key != "status" and isinstance(item, str) and item
                           and (key != "value" or not SCALAR_LITERAL.fullmatch(item))})
    return result


def variant(ctx, item, targets, original_lang):
    provided(item, {"field", "lang", "text", "evidence"})
    path = text(item, "field", 100)
    lang = text(item, "lang", 100)
    require(path in targets, "Unknown or non-text variant field.")
    require(LOCALE.fullmatch(lang) and lang.lower() != original_lang, "Invalid variant language.")
    refs = checked_links(ctx, item["evidence"]) if "evidence" in item else []
    return {"field": path, "lang": lang, "text": text(item, "text"), "evidence": refs}


def claim_id(path):
    return PREFIX + digest(path)[:32]


def assertions(row):
    """Compile the exact reviewed text and evidence for each rich field."""
    fields = row["articleFields"]
    original = originals(row, fields)
    targets = translatable(original)
    extra = {}
    for link in row.get("attachments", ()):
        if link["role"] == "support":
            extra.setdefault(link["claimId"], []).append(link["evidenceId"])
    for path, (value, refs) in original.items():
        key = claim_id(path)
        yield path, {"id": key, "text": canonical({
            "field": path, "originalLang": row["locale"], "value": value}),
            "evidence": list(dict.fromkeys(refs + extra.get(key, [])))}
    for item in fields["variants"]:
        path = item["field"]
        original_value, original_refs = targets[path]
        path_key = f"{path}@{item['lang'].lower()}"
        key = claim_id(path_key)
        yield path_key, {"id": key, "text": canonical({
            "field": path, "originalLang": row["locale"], "original": original_value,
            "lang": item["lang"], "value": item["text"]}),
            "evidence": list(dict.fromkeys(original_refs + item["evidence"] + extra.get(key, [])))}


def edit_fields(ctx, data, content, existing=None):
    """Extend the result of v1_drafts.edit_fields before P03/P06 saves it."""
    previous = (existing or {}).get("articleFields")
    if previous is None and INPUTS.isdisjoint(data):
        return content

    require(all(not claim["id"].startswith(PREFIX) for claim in content["claims"]),
            "Reserved article field assertion identifier.")
    fields = dict(previous or {})
    for name, parse in (("facts", fact), ("sections", section)):
        if name in data:
            fields[name] = rows(ctx, data[name], name, parse)
    for name, key in (("category", "type"), ("date", "date"), ("granularity", "granularity")):
        if name in data:
            if data[name] is None:
                fields.pop(key, None)
            else:
                fields[key] = calendar_date(data[name]) if name == "date" else text(data, name, 160)
    text(content, "title", 160)
    text(content, "statement")
    fields["originalEvidence"] = sources(content)
    targets = translatable(originals(content, fields))
    if "variants" in data:
        variants = [variant(ctx, item, targets, content["locale"])
                    for item in items(data["variants"], 100, "variants")]
    elif previous and content["locale"] == existing["locale"]:
        old_targets = translatable(originals(existing, previous))
        variants = [item for item in previous["variants"]
                    if targets.get(item["field"]) == old_targets[item["field"]]]
    else:
        variants = []
    require(len({(item["field"], item["lang"].lower()) for item in variants}) == len(variants),
            "Duplicate variant locale for this field.")
    fields["variants"] = variants
    updated = dict(content, articleFields=fields)
    claims = [claim for _, claim in assertions(updated)]
    require(all(claim["evidence"] for claim in claims), "Every article field requires proposal evidence.")
    evidence = list(dict.fromkeys(content["evidence"] + [ref for claim in claims for ref in claim["evidence"]]))
    require(len(evidence) <= 1000, "Too many sources for article field review.")
    return dict(updated, claims=content["claims"] + claims, evidence=evidence)


def material(row):
    generated = dict(assertions(row))
    stored = {claim["id"]: claim for claim in row["claims"] if claim["id"].startswith(PREFIX)}
    require(len(stored) == len(generated) and all(stored.get(claim["id"]) == claim
            for claim in generated.values()), "Article fields do not match their review assertions.", 409)
    return generated


def approved_claim(ctx, row, claim, assessment, *, original=None):
    from v1_lineage import available, current_profile, now_utc, requests_evidence

    refs = set(claim["evidence"])
    key = claim["id"]
    finding = assessment["findings"].get(key, {})
    frozen = assessment["evidence"]
    inspected = set(assessment["evidenceInspected"])
    support = set(finding.get("evidence", ()))
    contrary = {link["evidenceId"] for link in row.get("attachments", ())
                if link["claimId"] == key and link["role"] == "contradiction"}
    if (finding.get("verdict") != "supported" or not support or not refs
            or sorted(refs) != frozen["claims"].get(key) or not support <= refs <= inspected
            or not contrary <= inspected):
        return False

    scope = {"domain": ctx.domain, "kind": "proposal", "subjectId": row["id"], "claimId": key}
    # A P12 support link can be added to the original after variant creation.
    # It joins the translation rights check without changing the saved variant assertion.
    pending = list(support if original is None else refs.union(original["evidence"]))
    visited = set()
    while pending:
        evidence_id = pending.pop()
        if evidence_id in visited:
            continue
        visited.add(evidence_id)
        item = ctx.get("evidence", evidence_id, optional=True)
        reviewed = frozen["items"].get(evidence_id)
        if not item or not reviewed:
            return False
        if any(item.get(name) != reviewed.get(name) for name in ("source", "edition", "digest", "origin",
                                                               "locator", "custody")):
            return False
        upstream = item["upstream"]
        if sorted(upstream) != reviewed["upstream"]:
            return False
        if original is not None and (item["revision"] != reviewed["revision"] or evidence_id not in inspected):
            return False
        rights = ("cite", "display") + (("retain",) if item["custody"] == "retained" else ())
        if original is not None:
            rights += ("translate",)
        if not all(available(item, right, ctx) for right in rights):
            return False
        profile = current_profile(ctx, item["source"], item["edition"])
        if profile:
            uses = ("read", "reference") + (("store",) if item["custody"] == "retained" else ())
            if any(requests_evidence.source_use(item, profile, use, scope, now=now_utc(ctx))["verdict"]
                   != "allowed" for use in uses):
                return False
        pending.extend(upstream)
    return True


def check_review(ctx, row, assessment):
    """Require coverage of rich fields alongside the normal lineage approval checks."""
    if "articleFields" in row:
        claims = material(row)
        for path, claim in claims.items():
            original = translation_original(claims, path.split("@")[0]) if "@" in path else None
            require(approved_claim(ctx, row, claim, assessment, original=original),
                    f"Article field {path} lacks inspected evidence or current rights.", 409)


def translation_original(claims, field):
    return claims[field.rsplit(".", 1)[0] if "." in field else field]


def reviewed_material(ctx, article, row):
    from v1_decisions import independent

    key = article.get("decision")
    require(key and key == row.get("decisionId"), "Missing article field decision.", 409)
    decision = ctx.get("decision", key)
    require(decision.get("status") == "applied" and decision.get("outcome") == "approve"
            and decision.get("kind") == "proposal" and decision.get("subjectId") == row["id"]
            and decision.get("appliedRevision") == row["revision"], "Article approval does not match.", 409)
    case = ctx.get("review", decision["reviewId"], decision["reviewRevision"])
    reviewed = ctx.get("proposal", row["id"], decision["subjectRevision"])
    assessment = case["assessment"]
    reviewer, validator = assessment["actor"], decision["authority"]
    require(case["kind"] == "proposal" and case["subjectId"] == row["id"]
            and case["subjectRevision"] == reviewed["revision"] and case["status"] == "assessed"
            and independent(reviewer, reviewed) and independent(validator, reviewed)
            and reviewer["id"] != validator["id"] and reviewer["controller"] != validator["controller"],
            "Article fields require an independent review and decision.", 409)
    generated = material(row)
    require("articleFields" in reviewed and generated == material(reviewed),
            "Article fields changed after the assessment.", 409)
    return generated, assessment


def section_key(part):
    # Visitor::sectionKey addresses the original heading and text.
    return sha256((part["heading"] + "\0" + part["text"]).encode()).hexdigest()


def public_variants(ctx, row, claims, assessment, revision, sections):
    hashes = {part["id"]: section_key(part) for part in sections if "id" in part}
    counts = Counter(section_key(part) for part in sections)
    variants = {}
    for item in row["articleFields"]["variants"]:
        path = item["field"]
        claim = claims[f"{path}@{item['lang'].lower()}"]
        if not approved_claim(ctx, row, claim, assessment, original=translation_original(claims, path)):
            continue
        if path.startswith("section."):
            _, key, name = path.split(".")
            found = hashes.get(key)
            if counts[found] != 1:
                continue
            path = f"{found}.{name}"
        variants.setdefault(path, []).append({"lang": item["lang"], "text": item["text"],
                                              "revision": revision, "reviewed": True})
    return variants


def project(ctx, article, row, public, public_ids, *, allowed=None):
    """After v1_public has enforced its base gates, project reviewed rich fields."""
    if public is None:
        return None
    if "articleFields" not in row:
        return dict(public, relations=[])
    if (article["status"] != "visible" or row["status"] != "approved"
            or article["proposal"] != row["id"] or article["proposalRevision"] != row["revision"]
            or public["id"] != article["id"] or public["revision"] != article["revision"]):
        return None

    try:
        claims, assessment = reviewed_material(ctx, article, row)
    except Problem:
        return None
    originals_only = {path: claim for path, claim in claims.items() if "@" not in path}
    if not all(approved_claim(ctx, row, claim, assessment) for claim in originals_only.values()):
        return None

    available_ids = {source["id"] for source in public["sources"]}

    def public_refs(claim):
        return [public_ids[ref] for ref in claim["evidence"] if public_ids.get(ref) in available_ids
                and (allowed is None or ref in allowed[claim["id"]])]

    # Rebuild citation references using server-generated catalogue IDs.
    if any(not public_refs(claim) for claim in originals_only.values()):
        return None
    fields = row["articleFields"]
    if "sections" in fields:
        sections = [{"id": item["id"], "heading": item["heading"], "text": item["text"],
                     "refs": public_refs(claims[f"section.{item['id']}"])} for item in fields["sections"]]
    else:
        sections = [{"heading": claim.get("heading") or claim["text"][:75], "text": claim["text"],
                     "refs": public_refs(claim)} for claim in row["claims"] if not claim["id"].startswith(PREFIX) and not claim.get("relationClaim")]
    facts = [{**{key: item[key] for key in ("id", "label", "value", "reason")},
              "status": STATUSES[item["status"]], "refs": public_refs(claims[f"fact.{item['id']}"])}
             for item in fields.get("facts", ())]
    facts.extend({"id": f"article.{key}", "label": LABELS[row["locale"]][key], "value": fields[key],
                  "status": "documented", "reason": "", "refs": public_refs(claims[key])}
                 for key in ("date", "granularity") if key in fields)
    result = dict(public, title=row["title"], lead=row["statement"], lang=row["locale"],
                  type=fields.get("type", "Article"), leadRefs=public_refs(claims["lead"]),
                  facts=facts, sections=sections, relations=[])
    result["variants"] = public_variants(ctx, row, claims, assessment, public["revision"], sections)
    return result

"""Adapt stored V1 evidence, source profiles and reviews to the evidence engine."""

from datetime import datetime, timezone
import re

import requests_evidence
import v1_drafts
from v1_core import Problem, digest, field, new_id, require
from v1_decisions import SUBJECTS, evidence_snapshot, ids, independent, number, scoped_key


PROFILE = "source_profile"
CLASSIFICATIONS = ("unknown", "doubtful", "identified")
USES = ("read", "reference", "store", "model")
UNAVAILABLE = {"unverified", "hold", "held", "withdrawn", "restricted", "declined", "excluded", "revoked"}
LINEAGE_ISSUES = {"missing_lineage", "cyclic_lineage"}
SCOPE_FIELDS = {"domain", "kind", "subjectId", "claimId"}


def profile_key(ctx, source, edition):
    return scoped_key("profile", ctx, source, edition)


def current_profile(ctx, source, edition):
    return ctx.get(PROFILE, profile_key(ctx, source, edition), optional=True)


def profile_rules(profile):
    return {key: profile[key] for key in
            ("source", "edition", "revision", "previous", "decisionId", "reason", "grants", "restrictions")}


def now_utc(ctx):
    return datetime.fromtimestamp(ctx.now, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def passage_ref(row):
    return {"evidence": row["id"], **{key: row[key] for key in ("edition", "digest", "locator")}}


def reachable(seeds, edges):
    seen = set()
    pending = list(seeds)
    while pending:
        key = pending.pop()
        if key not in seen:
            seen.add(key)
            pending.extend(edges.get(key, ()))
    return seen


def evidence_edges(items):
    return {key: row.get("upstream", []) for key, row in items.items()}


def available(row, right, ctx):
    return (row.get("status") not in UNAVAILABLE and row.get("revoked") is not True
            and row.get("held") is not True and v1_drafts.evidence_right(row, right, ctx.now))


def default_profile(source, edition):
    # The per-passage gate supplies all rights for editions without a profile.
    return {"source": source, "edition": edition, "revision": 1, "previous": None,
            "decisionId": "verified-evidence-rights", "reason": "Use current verified evidence rights.",
            "grants": [{"use": use} for use in USES], "restrictions": []}


def reviewed_passages(ctx, snapshot):
    rows = {key: ctx.get("evidence", key) for key in snapshot["items"]}
    policies = {}
    passages = {}
    for key, row in rows.items():
        identity = (row.get("source"), row.get("edition"))
        if (not all(isinstance(value, str) and value.strip() for value in (*identity, row.get("locator")))
                or not re.fullmatch(r"[0-9a-f]{64}", row.get("digest") or "")):
            continue
        if identity not in policies:
            explicit = current_profile(ctx, *identity)
            policies[identity] = explicit if explicit else default_profile(*identity)
        passages[key] = {
            "id": key, "source": identity[0], "edition": identity[1], "digest": row["digest"],
            "locator": row["locator"], "upstream": snapshot["items"][key]["upstream"],
            "origin": row.get("origin"), "authenticated": row.get("authenticated") is True,
            "held": not available(row, "cite", ctx),
            "custody": "retained" if row.get("custody") == "retained" and available(row, "retain", ctx)
            else "external",
        }
    return passages, policies


def scoped_passages(seeds, passages, edges, policies, scope, timestamp, claim_kind):
    selected = {}
    for key in sorted(reachable(seeds, edges) & passages.keys()):
        row = passages[key]
        policy = policies[row["source"], row["edition"]]
        blocked = row["held"]
        if claim_kind == "fact":
            blocked = blocked or policy.get("classification") in ("unknown", "doubtful")
            blocked = blocked or any(
                requests_evidence.source_use(row, policy, use, scope, now=timestamp)["verdict"] != "allowed"
                for use in ("read", "reference"))
        selected[key] = dict(row, held=blocked)
    return selected


def make_link(key, role, claim_kind, inspected, passages, edges, scope):
    row = passages[key]
    # Only independently inspected terminal passages can establish an origin.
    # The engine checks completeness and coalesces shared origins and mirrors.
    origins = []
    if claim_kind == "fact":
        upstream = reachable([key], edges)
        roots = sorted(upstream & inspected & passages.keys())
        origins = [passage_ref(passages[root]) for root in roots if not edges[root]]
    return {**passage_ref(row), "role": role, "scope": scope, "inspectedOrigins": origins,
            "basis": "attribution" if claim_kind == "attribution" else "observation"}


def check_claim(ctx, kind, row, claim, finding, assessment, evidence, timestamp):
    key = claim["id"]
    claim_kind = claim.get("kind", "fact")
    require(claim_kind in ("fact", "attribution"), "Unknown stored assertion kind.", 409)
    require(finding.get("verdict") == "supported", "Every approved assertion needs support.", 409)
    inspected = set(assessment["evidenceInspected"])
    passages, edges, policies = evidence
    refs = set(ids(finding, "evidence"))
    require(refs and refs <= inspected.intersection(claim["evidence"], passages),
            "Assertion support must cite inspected, current passages attached to that assertion.", 409)
    contrary = {link["evidenceId"] for link in row.get("attachments", [])
                if link["claimId"] == key and link["role"] == "contradiction"
                and link["evidenceId"] in inspected and link["evidenceId"] in passages}
    scope = {"domain": ctx.domain, "kind": kind, "subjectId": row["id"], "claimId": key}
    scoped = scoped_passages(refs | contrary, passages, edges, policies, scope, timestamp, claim_kind)
    links = [make_link(ref, role, claim_kind, inspected, scoped, edges, scope)
             for role, keys in (("support", refs), ("contradict", contrary)) for ref in sorted(keys)]
    binding = {"subject": row["id"], "revision": row["revision"], "claim": claim["text"], "scope": scope}
    assertion = {"id": key, "target": key, "kind": claim_kind, "binding": binding,
                 "protected": row.get("protected") is True, "relatedProtected": row.get("relatedProtected"),
                 "assessment": {"binding": binding, "kind": claim_kind, "independence": "verified",
                                "author": row["authorController"], "reviewer": assessment["actor"]["controller"],
                                "verdict": finding["verdict"], "reason": finding["reason"], "links": links,
                                "uncertainty": assessment.get("uncertainty")}}
    receipt = requests_evidence.assess_request(
        {"text": claim["text"], "locale": row.get("locale") or "und"},
        {"requestId": row["id"], "requestRevision": row["revision"], "assessmentId": key,
         "guideRevision": "v1-decision-lineage", "facts": [assertion]},
        list(scoped.values()),
        [policies[identity] for identity in sorted({(item["source"], item["edition"]) for item in scoped.values()})],
        now=timestamp)
    part = receipt["parts"][0]
    issues = {issue["reason"] for link in part["links"] if link["role"] == "support" for issue in link["issues"]}
    blocking = issues - LINEAGE_ISSUES if claim_kind == "attribution" else issues
    if part["verdict"] != "supported" or blocking:
        reasons = ", ".join(sorted(blocking or {part["verdict"]}))
        raise Problem(409, f"Assertion {key} lacks admissible lineage ({reasons}).")
    return part


def check_subject_evidence(ctx, kind, row, assessment, snapshot, evidence, timestamp):
    require(assessment["recommendation"] == "approve", "An affirmative assessment is required.", 409)
    if not snapshot["roots"]:
        return
    passages, edges, policies = evidence
    scope = {"domain": ctx.domain, "kind": kind, "subjectId": row["id"]}
    scoped = scoped_passages(snapshot["roots"], passages, edges, policies, scope, timestamp, "fact")
    require(not snapshot["missing"] and not snapshot["cycles"]
            and scoped.keys() == snapshot["items"].keys()
            and all(not item["held"] for item in scoped.values()), "Subject evidence use is restricted.", 409)
    require(any(key in assessment["evidenceInspected"] and item["custody"] == "retained"
                and requests_evidence.source_use(item, policies[item["source"], item["edition"]],
                                                 "store", scope, now=timestamp)["verdict"] == "allowed"
                for key, item in scoped.items()), "Subject evidence needs permitted retained support.", 409)


def check(ctx, kind, row, assessment):
    """Check the stored subject and its independent assessment in the caller's transaction."""
    require(kind in SUBJECTS, "Unknown decision subject kind.")
    row = ctx.get(kind, row["id"], row["revision"])
    snapshot = evidence_snapshot(ctx, row)
    require(snapshot == assessment["evidence"], "Reviewed evidence changed.", 409)
    require(assessment["recommendation"] != "abstain" and independent(assessment["actor"], row),
            "An independent assessment is required.", 409)
    findings = assessment["findings"]
    require(findings.keys() == snapshot["claims"].keys(), "A finding is required for every assertion.", 409)
    passages, policies = reviewed_passages(ctx, snapshot)
    evidence = (passages, evidence_edges(passages), policies)
    timestamp = now_utc(ctx)
    try:
        parts = [check_claim(ctx, kind, row, claim, findings[claim["id"]], assessment, evidence, timestamp)
                 for claim in row.get("claims", [])]
        if not findings:
            check_subject_evidence(ctx, kind, row, assessment, snapshot, evidence, timestamp)
    except ValueError as exc:
        raise Problem(409, str(exc)) from exc
    if kind == "proposal":
        require(v1_drafts.eligible(ctx, row), "Proposal fails the current eligibility gate.", 409)
    return {"kind": kind, "subjectId": row["id"], "subjectRevision": row["revision"], "parts": parts}


def references(row):
    return set(row.get("evidence", ())) | set(row.get("sources", ())) | {
        key for claim in row.get("claims", ()) for key in claim["evidence"]}


def edition_ids(items, source, edition):
    return {key for key, item in items.items() if (item.get("source"), item.get("edition")) == (source, edition)}


def impact(ctx, source, edition):
    items = {item["id"]: item for _, item in ctx.scan("evidence")}
    direct = edition_ids(items, source, edition)
    dependents = {}
    for key, upstream in evidence_edges(items).items():
        for parent in upstream:
            dependents.setdefault(parent, []).append(key)
    affected = reachable(direct, dependents)
    subjects = []
    for kind in SUBJECTS:
        for _, row in ctx.scan(kind):
            triggers = references(row) & affected
            if triggers:
                subjects.append({"kind": kind, "id": row["id"], "revision": row["revision"],
                                 "status": row["status"], "evidence": sorted(triggers),
                                 "claims": sorted(claim["id"] for claim in row.get("claims", ())
                                                  if affected.intersection(claim["evidence"]))})
    decisions = []
    unresolved = []
    for _, decision in ctx.scan("decision"):
        if decision["status"] not in ("applied", "recorded"):
            continue
        review = ctx.get("review", decision["reviewId"], decision["reviewRevision"], optional=True)
        snapshot = ((review or {}).get("assessment") or {}).get("evidence")
        if snapshot is None:
            unresolved.append(decision["id"])
            continue
        frozen = snapshot["items"]
        changed = edition_ids(frozen, source, edition) | direct
        frozen_edges = evidence_edges(frozen)
        claims = sorted(key for key, refs in snapshot["claims"].items()
                        if reachable(refs, frozen_edges) & changed or affected.intersection(refs))
        historical = reachable(snapshot["roots"], frozen_edges) & changed
        triggers = historical | affected.intersection(snapshot["roots"])
        if triggers:
            authority = decision.get("authority") or {}
            decisions.append({"decisionId": decision["id"], "kind": decision["kind"],
                              "subjectId": decision["subjectId"], "subjectRevision": decision["subjectRevision"],
                              "status": decision["status"], "claims": claims, "evidence": sorted(triggers),
                              "protected": bool(decision.get("protected") or authority.get("kind") == "human"),
                              "nextAction": "recheck"})
    return {"source": source, "edition": edition, "editionEvidence": sorted(direct),
            "dependentEvidence": sorted(affected - direct), "subjects": subjects, "decisions": decisions,
            "unresolvedDecisions": sorted(unresolved)}


def rules(data, key):
    entries = data.get(key)
    require(isinstance(entries, list) and len(entries) <= 100, f"Invalid {key}.")
    for entry in entries:
        require(isinstance(entry, dict) and entry.get("use") in USES
                and entry.keys() <= {"use", "scope", "startsAt", "expires", "reviewAt"}, "Invalid use rule.")
        scope = entry.get("scope", {})
        require(isinstance(scope, dict) and scope.keys() <= SCOPE_FIELDS
                and all(isinstance(value, str) and value.strip() for value in scope.values()),
                "Invalid use rule scope.")
    return entries


def handle(ctx, data):
    """Read or revise an exact source edition after the transport authorizes the operation."""
    require(ctx.op in ("S01", "S02", "S03"), "Unknown source profile operation.", 404)
    require(isinstance(data, dict), "A JSON object is required.")
    source = field(data, "id", 512)
    edition = field(data, "edition", 512)
    profile = current_profile(ctx, source, edition)
    if ctx.op == "S01":
        return {"source": source, "edition": edition, "profile": profile}
    if ctx.op == "S03":
        return {"profileRevision": profile["revision"] if profile else 0, **impact(ctx, source, edition)}

    if ctx.actor.get("editorialRole") == "verifier":
        require(not profile or profile.get("editorialRole") == "verifier",
                "A human source decision is protected.", 403)
    expected = number(data, "revision", 0)
    require(expected == (profile["revision"] if profile else 0), "Source profile revision conflict.", 409)
    classification = data.get("classification")
    require(classification in CLASSIFICATIONS, "Invalid source classification.")
    key = profile_key(ctx, source, edition)
    revision = {"source": source, "edition": edition, "revision": expected + 1,
                "previous": expected or None, "decisionId": new_id("source-decision"),
                "reason": field(data, "reason"), "grants": rules(data, "grants"),
                "restrictions": rules(data, "restrictions")}
    history = [profile_rules(ctx.get(PROFILE, key, seq)) for seq in range(1, expected + 1)]
    try:
        requests_evidence.revise_source_profile(history, revision, expected_revision=expected or None)
    except ValueError as exc:
        raise Problem(400, str(exc)) from exc
    if ctx.actor.get("editorialRole") == "verifier":
        revision["editorialRole"] = "verifier"
    saved = ctx.save(PROFILE, key, dict(revision, classification=classification, actor=ctx.user), expected)
    return {"profile": saved, "impact": impact(ctx, source, edition)}

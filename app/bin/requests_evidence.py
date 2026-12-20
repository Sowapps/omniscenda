"""Pure evidence and reassessment logic for private knowledge requests."""

import json
import re
from collections import deque
from copy import deepcopy
from datetime import datetime


_DIGEST = re.compile(r"[0-9a-f]{64}")
_UTC = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:Z|\+00:00)", re.ASCII)


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _positive(value):
    return type(value) is int and value > 0


def _texts(row, *fields):
    return isinstance(row, dict) and all(_text(row.get(field)) for field in fields)


def _key(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False)


def _utc(value):
    _require(isinstance(value, str) and _UTC.fullmatch(value), "Expected a UTC timestamp.")
    return datetime.fromisoformat(value)


def _profile(profile):
    _require(_texts(profile, "source", "edition", "decisionId", "reason")
             and _positive(profile.get("revision")) and "previous" in profile,
             "A versioned source profile and decision ID are required.")
    for field in ("grants", "restrictions"):
        rules = profile.get(field)
        _require(isinstance(rules, list), f"Expected a {field} list.")
        for rule in rules:
            _require(_texts(rule, "use") and isinstance(rule.get("scope", {}), dict),
                     "Source-use rules require a use and an optional scope object.")
            if "startsAt" in rule or "expires" in rule:
                _require(field == "grants", "Restrictions persist until a recorded revision.")
                start = _utc(rule["startsAt"]) if "startsAt" in rule else None
                end = _utc(rule["expires"]) if "expires" in rule else None
                _require(start is None or end is None or start < end, "Invalid source grant window.")
            if "reviewAt" in rule:
                _utc(rule["reviewAt"])


def revise_source_profile(history, profile, *, expected_revision):
    """Build a successor history from an authorized source decision receipt."""
    _require(isinstance(history, list), "Expected source profile history.")
    _profile(profile)
    previous = None
    decisions = set()
    for entry in history:
        _profile(entry)
        _require((entry["source"], entry["edition"]) == (profile["source"], profile["edition"])
                 and _key(entry["previous"]) == _key(previous)
                 and entry["revision"] == (previous or 0) + 1
                 and entry["decisionId"] not in decisions,
                 "Source profile history contains a broken or duplicate revision.")
        decisions.add(entry["decisionId"])
        previous = entry["revision"]
    _require(_key(expected_revision) == _key(previous)
             and _key(profile["previous"]) == _key(previous)
             and profile["revision"] == (previous or 0) + 1,
             "Source profile predecessor is stale.")
    _require(profile["decisionId"] not in decisions, "The decision is already recorded.")
    return deepcopy([*history, profile])


def _matches(conditions, scope):
    return all(key in scope and _key(scope[key]) == _key(value)
               for key, value in conditions.items())


def source_use(evidence, profile, use, scope, *, now):
    """Decide one operation using the current source edition and scope."""
    _require(_texts(evidence, "source", "edition") and _text(use) and isinstance(scope, dict),
             "Expected evidence identity, source use and scope.")
    if profile is not None:
        _profile(profile)
    return _source_use(evidence, profile, use, scope, _utc(now))


def _source_use(evidence, profile, use, scope, now):
    revision = None
    verdict = "held"
    if evidence.get("held", False) is not False or evidence.get("revoked", False) is not False:
        reason = "evidence_unavailable"
    elif profile is None or (profile["source"], profile["edition"]) != (
            evidence["source"], evidence["edition"]):
        reason = "missing_exact_profile"
    else:
        revision = profile["revision"]
        if any(rule["use"] == use and _matches(rule.get("scope", {}), scope)
               for rule in profile["restrictions"]):
            verdict, reason = "denied", "restricted_use"
        elif any(rule["use"] == use and _matches(rule.get("scope", {}), scope)
                 and ("startsAt" not in rule or _utc(rule["startsAt"]) <= now)
                 and ("expires" not in rule or now < _utc(rule["expires"]))
                 for rule in profile["grants"]):
            verdict, reason = "allowed", "current_grant"
        else:
            reason = "no_current_grant"
    return {"use": use, "verdict": verdict, "reason": reason, "profileRevision": revision}


def _ids(values):
    return isinstance(values, list) and all(_text(value) for value in values)


def _evidence_index(rows):
    _require(isinstance(rows, list), "Expected an evidence list.")
    evidence = {}
    for row in rows:
        _require(_texts(row, "id", "source", "edition", "digest", "locator")
                 and _DIGEST.fullmatch(row["digest"]) and _ids(row.get("upstream"))
                 and row.get("custody") in ("retained", "external")
                 and row["id"] not in evidence,
                 "Evidence requires a unique ID, passage identity, custody and upstream list.")
        _require(all(flag not in row or type(row[flag]) is bool
                     for flag in ("authenticated", "held", "revoked")),
                 "Evidence flags must be booleans.")
        evidence[row["id"]] = row
    return evidence


def _lineage(seeds, evidence):
    """Walk the reachable graph once and detect cycles without recursion."""
    edges = {}
    missing = set()
    pending = deque(seeds)
    while pending:
        node = pending.popleft()
        if node in edges or node in missing:
            continue
        if node not in evidence:
            missing.add(node)
            continue
        edges[node] = set(evidence[node]["upstream"])
        pending.extend(edges[node])

    incoming = dict.fromkeys(edges, 0)
    for parents in edges.values():
        for parent in parents:
            if parent in incoming:
                incoming[parent] += 1
    pending = deque(node for node, count in incoming.items() if count == 0)
    visited = 0
    while pending:
        node = pending.popleft()
        visited += 1
        for parent in edges[node]:
            if parent not in incoming:
                continue
            incoming[parent] -= 1
            if incoming[parent] == 0:
                pending.append(parent)
    issues = []
    if missing:
        issues.append({"reason": "missing_lineage", "evidence": sorted(missing)})
    if visited != len(edges):
        issues.append({"reason": "cyclic_lineage"})
    roots = [evidence[node] for node, parents in sorted(edges.items()) if not parents]
    return set(edges) | missing, roots, issues


def _same_passage(ref, row):
    return (_texts(ref, "evidence", "edition", "digest", "locator") and row is not None
            and ref["evidence"] == row["id"]
            and all(ref[field] == row[field] for field in ("edition", "digest", "locator")))


def _uses(evidence, uses, scope, profiles, now):
    profile = profiles.get((evidence["source"], evidence["edition"]))
    return [_source_use(evidence, profile, use, scope, now) for use in dict.fromkeys(uses)]


def _allowed(verdicts):
    return all(result["verdict"] == "allowed" for result in verdicts)


def _assess_link(link, kind, scope, use, evidence, profiles, now):
    _require(_texts(link, "evidence", "edition", "digest", "locator")
             and link.get("role") in ("support", "contradict", "context")
             and link.get("basis") in ("observation", "analysis", "attribution")
             and isinstance(link.get("scope"), dict), "Invalid assertion evidence link.")
    result = {field: link[field] for field in ("evidence", "edition", "digest", "locator", "role", "basis")}
    result.update(uses=[], origins=[], issues=[])
    passage = evidence.get(link["evidence"])
    if not _same_passage(link, passage):
        result["issues"].append({"reason": "stale_or_missing_passage"})
        return result, []
    if _key(link["scope"]) != _key(scope):
        result["issues"].append({"reason": "scope_mismatch"})
        return result, []

    result["uses"] = _uses(passage, ("read", "reference", use), scope, profiles, now)
    if not _allowed(result["uses"]):
        result["issues"].append({"reason": "passage_use_unavailable"})
        return result, []

    reached, roots, issues = _lineage([link["evidence"]], evidence)
    result["issues"].extend(issues)
    if kind == "attribution" and link["basis"] == "attribution":
        # The authenticated edition attests to its own statement even if its sources form a loop.
        inspected = {passage["id"]: link}
        roots = [passage]
    elif kind == "fact" and link["basis"] in ("observation", "analysis") and not issues:
        refs = link.get("inspectedOrigins", [])
        _require(isinstance(refs, list) and all(_texts(ref, "evidence", "edition", "digest", "locator")
                                               for ref in refs), "Invalid inspected origins.")
        inspected = {ref["evidence"]: ref for ref in refs}
        root_ids = {row["id"] for row in roots}
        if len(inspected) != len(refs) or not inspected.keys() <= root_ids:
            result["issues"].append({"reason": "invalid_inspected_origins"})
            return result, []
        unavailable = sorted(node for node in reached if evidence[node].get("held") is True
                             or evidence[node].get("revoked") is True)
        if unavailable:
            result["issues"].append({"reason": "unavailable_lineage", "evidence": unavailable})
            return result, []
    else:
        return result, []

    verified = []
    for root in roots:
        if not _same_passage(inspected.get(root["id"]), root):
            result["issues"].append({"reason": "origin_not_inspected", "evidence": root["id"]})
            continue
        identity = root["id"] if kind == "attribution" else root.get("origin")
        verdicts = _uses(root, ("store", "read", "reference", use), scope, profiles, now)
        result["origins"].append({"evidence": root["id"], "edition": root["edition"],
                                  "digest": root["digest"], "locator": root["locator"],
                                  "origin": identity if _text(identity) else None, "uses": verdicts})
        if (root["custody"] == "retained" and root.get("authenticated") is True
                and _text(identity) and _allowed(verdicts)):
            verified.append((identity, root["digest"]))
        else:
            result["issues"].append({"reason": "unverified_or_unavailable_origin",
                                     "evidence": root["id"]})
    # A derivative can rely on several passages. A partial inspection does not verify its basis.
    return result, verified if len(verified) == len(roots) else []


def _origin_groups(origins):
    """Count underlying observations, coalescing shared identities and mirrored bytes."""
    related = {}
    for identity, digest in origins:
        source = ("origin", identity)
        mirror = ("digest", digest)
        related.setdefault(source, set()).add(mirror)
        related.setdefault(mirror, set()).add(source)
    seen = set()
    groups = []
    for node in sorted(related):
        if node in seen:
            continue
        names = []
        pending = [node]
        while pending:
            current = pending.pop()
            if current in seen:
                continue
            seen.add(current)
            if current[0] == "origin":
                names.append(current[1])
            pending.extend(related[current] - seen)
        groups.append(sorted(names))
    return sorted(groups)


def _protection(row):
    if row.get("protected") is True or row.get("relatedProtected") is True:
        return "protected_human_decision"
    if row.get("protected") is not False or row.get("relatedProtected") is not False:
        return "unknown_human_protection"
    return "unprotected"


def _assess_fact(fact, use, evidence, profiles, now):
    _require(_texts(fact, "id", "target") and _texts(fact.get("binding"), "subject", "claim")
             and _positive(fact["binding"].get("revision"))
             and isinstance(fact["binding"].get("scope"), dict), "Invalid assertion binding.")
    kind = fact.get("kind", "fact")
    _require(kind in ("fact", "attribution"), "Unknown assertion kind.")
    binding = fact["binding"]
    assessment = fact.get("assessment")
    status = "missing"
    reviewed_verdict = None
    rows = []
    origins = {"support": [], "contradict": [], "analysis": []}
    if assessment is not None:
        _require(isinstance(assessment, dict), "Expected an assessment object.")
        if (_key(assessment.get("binding")) != _key(binding)
                or assessment.get("kind", "fact") != kind):
            status = "stale_binding"
        elif assessment.get("independence") == "recused":
            status = "recused"
        elif (assessment.get("independence") != "verified"
              or not _texts(assessment, "author", "reviewer", "reason")
              or assessment["author"] == assessment["reviewer"]):
            status = "independence_unverified"
        else:
            links = assessment.get("links")
            reviewed_verdict = assessment.get("verdict")
            _require(reviewed_verdict in ("supported", "contradicted", "insufficient", "ambiguous")
                     and isinstance(links, list), "Expected a structured finding and evidence list.")
            status = "current"
            for link in links:
                row, verified = _assess_link(link, kind, binding["scope"], use,
                                             evidence, profiles, now)
                rows.append(row)
                if row["role"] != "context":
                    key = "analysis" if row["basis"] == "analysis" else row["role"]
                    origins[key].extend(verified)

    groups = {role: _origin_groups(values) for role, values in origins.items()}
    supports = groups["support"]
    contradicts = groups["contradict"]
    if reviewed_verdict == "ambiguous" or (supports and contradicts):
        verdict = "ambiguous"
    elif reviewed_verdict == "contradicted" and contradicts:
        verdict = "contradicted"
    elif reviewed_verdict == "supported" and supports and not contradicts:
        verdict = "supported"
    else:
        verdict = "insufficient"
    protection = _protection(fact)
    return {"id": fact["id"], "target": fact["target"], "binding": deepcopy(binding), "kind": kind,
            "verdict": verdict, "assessmentStatus": status,
            "reviewedVerdict": reviewed_verdict,
            "reason": assessment["reason"] if status == "current" else status,
            "uncertainty": deepcopy(assessment.get("uncertainty")) if status == "current" else None,
            "links": rows, "originGroups": groups, "protection": protection,
            "delegatedReviewReady": verdict == "supported" and protection == "unprotected"}


def assess_request(body, qualification, evidence, profiles, *, now):
    """Return a per-assertion comparison receipt without recording a decision."""
    _require(_texts(body, "text", "locale") and isinstance(body.get("context", {}), dict)
             and _text(body.get("intendedUse", "reference")), "Invalid knowledge request body.")
    _require(_texts(qualification, "requestId", "assessmentId", "guideRevision")
             and _positive(qualification.get("requestRevision"))
             and isinstance(qualification.get("facts"), list), "Invalid qualification snapshot.")
    now = _utc(now)
    evidence = _evidence_index(evidence)
    _require(isinstance(profiles, list), "Expected the current source profiles list.")
    current_profiles = {}
    for profile in profiles:
        _profile(profile)
        key = (profile["source"], profile["edition"])
        _require(key not in current_profiles, "Provide one current profile per source edition.")
        current_profiles[key] = profile
    parts = []
    part_ids = set()
    for fact in qualification["facts"]:
        part = _assess_fact(fact, body.get("intendedUse", "reference"), evidence, current_profiles, now)
        _require(part["id"] not in part_ids, "Assertion IDs must be unique.")
        part_ids.add(part["id"])
        parts.append(part)
    return {
        **{key: qualification[key] for key in ("requestId", "requestRevision", "assessmentId", "guideRevision")},
        "request": deepcopy({key: body[key] for key in ("text", "locale", "context", "intendedUse") if key in body}),
        "parts": parts,
        "gaps": [{"id": part["id"], "target": part["target"], "reason": part["verdict"]}
                 for part in parts if part["verdict"] != "supported"],
    }


def review_links(links, changes, evidence):
    """Return affected decision/claim revisions for comparison in the existing workflow."""
    _require(isinstance(links, list) and _ids(changes), "Expected decision links and changed evidence IDs.")
    evidence = _evidence_index(evidence)
    changes = set(changes)
    candidates = {}
    for link in links:
        _require(_texts(link, "decisionId", "factId") and _positive(link.get("revision"))
                 and _ids(link.get("evidence")), "Invalid decision link.")
        key = (link["decisionId"], link["factId"], link["revision"])
        if key in candidates:
            entry, seeds = candidates[key]
            _require(entry["protection"] == _protection(link), "Conflicting decision protection metadata.")
            seeds.update(link["evidence"])
        else:
            candidates[key] = ({**{field: link[field] for field in ("decisionId", "factId", "revision")},
                                "protection": _protection(link)}, set(link["evidence"]))
    affected = []
    for entry, seeds in candidates.values():
        reached, _, issues = _lineage(seeds, evidence)
        triggers = reached & changes
        if triggers:
            affected.append({**entry, "evidence": sorted(seeds), "triggers": sorted(triggers),
                             "dependencyIssues": issues})
    return affected

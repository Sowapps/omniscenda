"""Preview the impact of replacing a dependency in a founder research list."""

import re


_DIGEST = re.compile(r"(?:sha256:)?([a-f0-9]{64})", re.IGNORECASE | re.ASCII)
_ROLES = ("author", "reviewer", "validator")
_RECHECKABLE = ("applied", "duplicate", "deferred", "compared")
_PENDING = ("queued", "running", "blocked", "paused")


def _digest(value):
    match = _DIGEST.fullmatch(value) if isinstance(value, str) else None
    return match[1].lower() if match else None


def _object(value):
    # PHP serializes an empty associative array as [].
    return value if isinstance(value, dict) else {}


def _chain_roots(runs):
    """Resolve each predecessor once, retaining a group for invalid histories."""
    roots = {}
    for run_id in runs:
        path = {}
        current = run_id
        while current in runs and current not in roots and current not in path:
            path[current] = len(path)
            parent = runs[current].get("previous")
            if parent is None:
                roots[current] = (current, None)
                break
            if not isinstance(parent, str) or not parent:
                roots[current] = (current, "invalid_predecessor")
                break
            current = parent

        if current in roots:
            result = roots[current]
        elif current in path:
            result = (min(node for node in path if path[node] >= path[current]),
                      "cyclic_history")
        else:
            result = (current, "missing_predecessor")
        roots.update(dict.fromkeys(path, result))
    return roots


def _decisions(run, role):
    """Identify recorded decisions by case and scope in the absence of decision IDs."""
    reports = _object(run.get("reports"))
    source = _object(reports.get("source_decision")).get("verdict")
    content = _object(reports.get("content_decision")).get("verdict")
    status = run.get("status")
    decisions = []
    if role in (None, "validator") and source in ("allow", "hold"):
        decisions.append({"scope": "source", "outcome": source, "effect": "source_use"})
    if status in ("applied", "duplicate"):
        effect = "no_projected_change"
        if status == "applied":
            reference = _object(run.get("reference"))
            held = any(row.get("held") is True for row in (run, reference))
            effect = "held_projection" if held or reference.get("revoked") is True else "projected_change"
        decisions.append({"scope": "content", "outcome": "approve", "effect": effect})
    elif content in ("changes", "reject", "hold"):
        decisions.append({"scope": "content", "outcome": content, "effect": "no_projected_change"})
    return decisions


def _has_assessment(run):
    reports = _object(run.get("reports"))
    return (run.get("status") == "compared" or bool(run.get("assessment_id"))
            or bool(_object(reports.get("assess")))
            or _object(reports.get("content_decision")).get("verdict") == "approve")


def _revision(run):
    value = run.get("revision")
    return value if type(value) is int and value > 0 else None


def _work(chain, matched, role, blocked):
    if blocked:
        return 0, "excluded"
    if role in ("author", "validator"):
        return None, "comparison_does_not_repeat_this_role"
    scoped = [run for run in matched if run.get("status") in _RECHECKABLE
              and _revision(run) is not None
              and _digest(_object(run.get("reference")).get("edition"))]
    if not scoped:
        return None, "missing_reassessable_revision_or_edition"
    if all(run.get("mode") == "fixture" for run in chain):
        return 0, "fixture_comparison"
    if all(run.get("mode") == "live" for run in chain):
        return 1, "one_reviewer_call_for_one_comparison"
    return None, "unknown_or_inconsistent_run_mode"


def preview(data, *, edition=None, role=None, guide=None):
    """Return a JSON object for one old edition or one role and old guide digest.

    The founder's research view supplies runs, linked by previous. Each run's
    guideRevisions maps roles to their frozen digests. Match recorded values
    only. Missing dependency metadata is reported as unknown. Decisions are
    identified by originating run and scope. Estimates count a single
    comparison per chain, conditional on current rights, scope and capacity.
    Replacing evidence also requires qualification of the replacement.
    The aggregate estimate sums known counts. Exclusion counters at the top
    level count input runs. Case exclusions give reasons for omitting work.
    """
    edition_query = edition is not None and role is None and guide is None
    guide_query = edition is None and role in _ROLES and guide is not None
    selected = _digest(edition if edition_query else guide)
    if not (edition_query or guide_query) or selected is None:
        raise ValueError("Provide one SHA-256 edition or a role and SHA-256 guide.")
    if not isinstance(data, dict) or not isinstance(data.get("runs"), list):
        raise ValueError("Expected a research object with a runs list.")

    runs = {}
    for run in data["runs"]:
        run_id = _object(run).get("id")
        if not isinstance(run_id, str) or not run_id or run_id in runs:
            raise ValueError("Run IDs must be unique nonempty strings.")
        runs[run_id] = run

    chains = {}
    matches = {}
    exclusions = {"differentDependency": 0, "unknownDependency": 0, "roleNotUsed": 0}
    for run_id, key in _chain_roots(runs).items():
        chains.setdefault(key, []).append(run_id)
        run = runs[run_id]
        if role in ("author", "validator") and run.get("previous") is not None:
            # Linked rechecks only execute the reviewer step.
            exclusions["roleNotUsed"] += 1
            continue
        observed = (_object(run.get("reference")).get("edition") if edition_query
                    else _object(run.get("guideRevisions")).get(role))
        observed = _digest(observed)
        if observed == selected:
            matches.setdefault(key, []).append(run_id)
        else:
            exclusions["unknownDependency" if observed is None else "differentDependency"] += 1

    cases = []
    decisions = []
    estimate = unknown = 0
    for (root_id, history_error), matched_ids in sorted(
        matches.items(), key=lambda item: (item[0][0], item[0][1] or "")
    ):
        chain = [runs[run_id] for run_id in chains[(root_id, history_error)]]
        matched_ids.sort()
        matched = [runs[run_id] for run_id in matched_ids]
        protections = []
        blocked = [history_error] if history_error else []
        for run in sorted(chain, key=lambda row: row["id"]):
            reference = _object(run.get("reference"))
            if run.get("protected") is True:
                protections.append({"runId": run["id"], "reason": "protected_human_decision"})
            elif run.get("protected") is not False:
                protections.append({"runId": run["id"], "reason": "unknown_human_protection"})
            if run.get("held") is True:
                protections.append({"runId": run["id"], "reason": "held_case"})
            if reference.get("held") is True or reference.get("revoked") is True:
                protections.append({"runId": run["id"], "reason": "held_or_revoked_reference"})
            reports = _object(run.get("reports"))
            if _object(reports.get("source_decision")).get("verdict") == "hold":
                protections.append({"runId": run["id"], "reason": "source_use_held"})
        if any(item["reason"] in ("held_case", "held_or_revoked_reference", "source_use_held")
               for item in protections):
            blocked.append("held_case_or_reference")
        for run in matched:
            uses = _object(run.get("reference")).get("uses")
            if isinstance(uses, list) and any(use not in uses for use in ("read", "reference", "model", "store")):
                blocked.append("source_use_not_permitted")
                break
        if any(run.get("status") in _PENDING for run in chain):
            blocked.append("outstanding_work_in_chain")

        # A newer comparison retains its predecessor's decision and effect.
        original_matches = root_id in matched_ids and history_error is None
        affected = _decisions(runs[root_id], role) if original_matches else []
        for decision in affected:
            decision.update({"runId": root_id, "revision": _revision(runs[root_id])})
        decisions.extend(affected)

        advisory_ids = [run["id"] for run in matched if _has_assessment(run)
                        and (run.get("previous") is not None
                             or not any(row["scope"] == "content" for row in affected))]
        if any(row["effect"] == "projected_change" for row in affected):
            outcome = "projected_change"
        elif affected:
            outcome = "recorded_decision"
        elif advisory_ids:
            outcome = "advisory_only"
        else:
            outcome = "no_decision"

        calls, basis = _work(chain, matched, role, blocked)
        if calls is None:
            unknown += 1
        else:
            estimate += calls
        cases.append({
            "caseId": root_id if history_error is None else None,
            "outcome": outcome,
            "matches": [{"runId": run["id"], "revision": _revision(run)} for run in matched],
            "reason": "recorded_source_edition" if edition_query else "frozen_role_guide",
            "advisoryRunIds": advisory_ids,
            "protections": protections,
            "exclusions": blocked,
            "calls": {"estimated": calls, "basis": basis},
        })

    selection = {"edition": selected} if edition_query else {"role": role, "guide": selected}
    return {
        "selection": selection,
        "cases": cases,
        "decisions": decisions,
        "calls": {"estimated": estimate, "unknownCases": unknown, "made": 0},
        "exclusions": exclusions,
    }

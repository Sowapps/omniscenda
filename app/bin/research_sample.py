"""Build a read-only quality sample from the founder's research list."""

import hashlib
import json
import re
from collections import Counter
from itertools import islice, zip_longest


_RUN_ID = re.compile(r"Q[1-9][0-9]*")
_STRATA = ("refusal", "deferred", "admission", "unknown")
_STATUSES = ("applied", "duplicate", "deferred", "compared", "blocked",
             "cancelled", "queued", "running", "paused")
_IDENTITY_RESULTS = ("matched", "ambiguous", "unmatched")
_CLAIM_RESULTS = ("add", "duplicate", "refinement", "conflict", "uncertain")
_VERDICTS = {
    "source_decision": ("allow", "hold"),
    "assess": ("supported", "contradicted", "insufficient", "ambiguous"),
    "content_decision": ("approve", "changes", "reject", "hold"),
}
_RULES = (
    "Use one case per research run ID. Exclude invalid IDs and every row sharing a repeated ID.",
    "Admission includes applied and duplicate outcomes. Only applied records a new effect.",
    "A deferred case with an explicit source hold or content rejection is a refusal.",
    "Other deferred cases and comparison-only runs are deferred. Other statuses go to unknown.",
    "Rank each stratum by SHA-256 of the JSON pair [seed, run ID], then by run ID.",
    "Take one per populated stratum per round. Smaller known strata go first, "
    "with ties ordered refusal, deferred, admission. Unknown goes last in each round.",
)
_LIMITS = (
    "The sample covers the supplied founder list. Rare strata are oversampled, "
    "so sample counts cannot estimate population rates.",
    "Opinion counts describe selected runs and their saved reports. Author drafts "
    "and audit events do not supply verdicts.",
    "Missing means no saved verdict. Unknown means a verdict outside the known vocabulary.",
    "A reviewer disagreement counts only comparable reassessments with two known verdicts. "
    "Reviewer and content validator divergence compares their directions, not their reasons. "
    "Source rights verdicts answer a separate question.",
    "Independent review completion and effective decision reversal rates are unavailable "
    "from these observations.",
)


def _object(value):
    return value if isinstance(value, dict) else {}


def _run_id(value):
    if isinstance(value, str) and _RUN_ID.fullmatch(value):
        return value
    return None


def _observation(value, allowed):
    if value is None:
        return "missing"
    return value if value in allowed else "unknown"


def _stratum(status, opinions):
    if status in ("applied", "duplicate"):
        return "admission"
    if status == "deferred" and (
        opinions["source_decision"] == "hold" or opinions["content_decision"] == "reject"
    ):
        return "refusal"
    if status in ("deferred", "compared"):
        return "deferred"
    return "unknown"


def _comparison(run):
    comparison = _object(run.get("comparison"))
    previous = _run_id(run.get("previous"))
    if not comparison and previous is None and run.get("status") != "compared":
        return None
    old = _observation(comparison.get("oldVerdict"), _VERDICTS["assess"])
    new = _observation(comparison.get("newVerdict"), _VERDICTS["assess"])
    result = "unknown"
    if (previous is not None and comparison.get("previous") == previous
            and comparison.get("comparable") is True
            and old in _VERDICTS["assess"] and new in _VERDICTS["assess"]):
        result = "agreement" if old == new else "disagreement"
    return {"previous_id": previous, "old_verdict": old, "new_verdict": new, "result": result}


def _content_alignment(opinions):
    reviewer = opinions["assess"]
    validator = opinions["content_decision"]
    if reviewer not in _VERDICTS["assess"] or validator not in _VERDICTS["content_decision"]:
        return "unknown"
    return "aligned" if (reviewer == "supported") == (validator == "approve") else "divergent"


def _selection_row(case_id, run):
    status = run.get("status")
    if status not in _STATUSES:
        status = "unknown"
    reports = _object(run.get("reports"))
    opinions = {
        step: _observation(_object(reports.get(step)).get("verdict"), allowed)
        for step, allowed in _VERDICTS.items()
    }
    return {
        "id": case_id,
        "stratum": _stratum(status, opinions),
        "status": status,
        "opinions": opinions,
        "identity_result": _observation(_object(run.get("identity")).get("status"), _IDENTITY_RESULTS),
        "claim_comparison": _observation(_object(run.get("difference")).get("status"), _CLAIM_RESULTS),
        "comparison": _comparison(run),
        "reviewer_content_validator": _content_alignment(opinions),
    }


def _counts(values, categories):
    counts = Counter(values)
    return {category: counts[category] for category in categories}


def sample(data, *, seed, limit):
    """Return a JSON-ready selection and coverage counts for a decoded research object.

    The seed is an integer or string. The limit is a non-negative integer.
    Save the returned selection to reopen the same run IDs after the list changes.
    """
    if not isinstance(data, dict) or not isinstance(data.get("runs"), list):
        raise ValueError("Expected a research object with a runs list.")
    if type(seed) not in (int, str):
        raise ValueError("The seed must be an integer or string.")
    if type(limit) is not int or limit < 0:
        raise ValueError("The limit must be a non-negative integer.")

    def rank(row):
        payload = json.dumps([seed, row["id"]], separators=(",", ":"), ensure_ascii=True)
        return hashlib.sha256(payload.encode("ascii")).digest(), row["id"]

    runs = [_object(run) for run in data["runs"]]
    ids = [_run_id(run.get("id")) for run in runs]
    occurrences = Counter(ids)
    groups = {stratum: [] for stratum in _STRATA}
    for case_id, run in zip(ids, runs):
        if case_id is not None and occurrences[case_id] == 1:
            row = _selection_row(case_id, run)
            groups[row["stratum"]].append(row)

    population = {stratum: len(rows) for stratum, rows in groups.items()}
    known = sorted(_STRATA[:-1], key=lambda stratum: population[stratum])
    ordered = [sorted(groups[stratum], key=rank) for stratum in (*known, "unknown")]
    rounds = (row for layer in zip_longest(*ordered) for row in layer if row is not None)
    selection = list(islice(rounds, min(limit, sum(population.values()))))
    selected_counts = _counts((row["stratum"] for row in selection), _STRATA)
    return {
        "rules": list(_RULES),
        "seed": seed,
        "limit": limit,
        "population": population,
        "excluded": {
            "invalid_id_rows": occurrences[None],
            "duplicate_id_rows": sum(count for key, count in occurrences.items()
                                     if key is not None and count > 1),
        },
        "selection": selection,
        "selected_counts": selected_counts,
        "opinions": {
            step: _counts((row["opinions"][step] for row in selection), (*allowed, "missing", "unknown"))
            for step, allowed in _VERDICTS.items()
        },
        "disagreements": {
            "reviewer_reassessment": _counts(
                (row["comparison"]["result"] if row["comparison"] else "not_compared"
                 for row in selection),
                ("agreement", "disagreement", "unknown", "not_compared"),
            ),
            "reviewer_content_validator": _counts(
                (row["reviewer_content_validator"] for row in selection),
                ("aligned", "divergent", "unknown"),
            ),
        },
        "limits": list(_LIMITS),
    }

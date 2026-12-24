"""Subject-specific completeness. A supported claim alone cannot expose an omission."""
from v1_core import Problem, field, require


MAX_QUESTIONS = 24
QUESTION_LIMIT = 1024
STATES = ("covered", "essential", "optional", "uncertain", "excluded")
GUIDE = (
    " Independently assess the adequacy of the article for the subject, including significant omissions. "
    "Consider meaning, location or context, conditions of measurements, causes and useful connections "
    "where relevant. Never reward length, repetition or unsupported speculation. "
    "In coverage address each required question verbatim once and add significant unasked questions. "
    "Use covered only with the IDs of claims that answer the question. Use essential for a material "
    "omission, uncertain for an unresolved point, optional for useful further work and excluded for "
    "a justified exclusion beyond scope. A required question must be covered. Use empty claimIds for "
    "unanswered questions. Explain each finding concisely in French, without quoting the passages."
)


def key(text):
    return " ".join(text.split()).casefold()


def questions(value):
    require(isinstance(value, list) and 1 <= len(value) <= MAX_QUESTIONS, "Invalid coverage question count.")
    items = [field({"question": text}, "question", QUESTION_LIMIT).strip() for text in value]
    require(len({key(q) for q in items}) == len(items), "Duplicate coverage question.")
    return items


def required(plan):
    return plan.get("questions") or ["Le texte explique-t-il les aspects essentiels du sujet dans le périmètre prévu ?"]


def schema():
    props = dict(question={"type": "string"}, status={"type": "string", "enum": list(STATES)},
                 claimIds={"type": "array", "items": {"type": "string"}}, reason={"type": "string"})
    return {"type": "array", "items": {"type": "object", "properties": props,
            "required": list(props), "additionalProperties": False}}


def findings(rows, plan, claims):
    require(isinstance(rows, list) and 1 <= len(rows) <= 2 * MAX_QUESTIONS, "Missing or excessive coverage findings.")
    known = {claim["id"] for claim in claims}
    seen = set()
    for row in rows:
        require(isinstance(row, dict) and row.keys() == {"question", "status", "claimIds", "reason"},
                "Invalid coverage fields.")
        question = key(field(row, "question", QUESTION_LIMIT))
        require(question not in seen and row["status"] in STATES, "Invalid or duplicate coverage finding.")
        seen.add(question)
        field(row, "reason", 500)
        ids = row["claimIds"]
        require(isinstance(ids, list) and len(ids) <= len(known)
                and all(isinstance(item, str) and item in known for item in ids)
                and len(set(ids)) == len(ids) and bool(ids) == (row["status"] == "covered"),
                "Only covered questions must point to supported claims.")
    require(all(key(q) in seen for q in required(plan)), "A required question was skipped.")
    return rows


def assessment(plan, claims, gaps, submission):
    """Collapse repeat questions conservatively, keeping the original independent findings."""
    from v1_programmes import CAMPAIGN_ROLES

    require(isinstance(submission, dict) and submission.keys() == {"reports", "approvals"},
            "Campaign reports and independent approvals are required.")
    reports, approvals = submission["reports"], submission["approvals"]
    complete = len(claims) >= 2 and not gaps
    expected = set(CAMPAIGN_ROLES if complete else ("author",))
    require(isinstance(reports, dict) and reports.keys() == expected, "Missing coverage assessment.")
    require(isinstance(approvals, dict) and approvals.keys() == expected - {"author"}
            and all(type(value) is bool for value in approvals.values()), "Missing evaluator verdict.")
    refusals = sorted(role for role, approved in approvals.items() if not approved)
    mandatory = {key(q) for q in required(plan)}
    issues = {}
    for role, rows in reports.items():
        for row in findings(rows, plan, claims):
            name = key(row["question"])
            issue = issues.setdefault(name, dict(question=row["question"], required=name in mandatory,
                                                 findings=[], blocking=False))
            state = row["status"]
            issue["findings"].append(dict(role=role, **row))
            if state == "essential" or (name in mandatory and state != "covered"):
                issue["blocking"] = True
    for issue in issues.values():
        states = {r["status"] for r in issue["findings"]}
        issue["status"] = ("essential" if issue["blocking"] else
                           next(s for s in ("uncertain", "optional", "covered", "excluded") if s in states))
    return dict(counts={s: sum(q["status"] == s for q in issues.values()) for s in STATES},
                refusals=refusals, blocked=bool(refusals) or not complete or any(i["blocking"] for i in issues.values()),
                questions=list(issues.values()))


def summary(ctx, job):
    """Show the latest submitted assessment for this exact plan, without exposing restricted text."""
    from v1_programmes import check_result_evidence

    if job is None:
        return None
    result = ctx.get("result", job["result"]["resultId"])
    report = result.get("coverage")
    if not report:
        return None
    try:
        check_result_evidence(ctx, result)
    except Problem as error:
        if error.status not in (403, 404, 409):
            raise
        return {"available": False}
    from v1_supervision import is_supervisor
    out = dict(available=True, refused=bool(report["refusals"]), blocked=report["blocked"], updated=result["updated"], counts=report["counts"])
    if ctx.admin or ("A11" in ctx.actor.get("actions", ()) and not is_supervisor(ctx.actor)):
        out.update(questions=report["questions"], refusals=report["refusals"], resultId=result["id"])
    return out

def check_approval(ctx, kind, subject, assessment, validator):
    """Apply the same safeguards to initial approvals resumed outside the worker."""
    from v1_programmes import approved, campaign_plan, check_result_evidence

    if kind == "proposal" and subject.get("campaignResult"):
        result = ctx.get("result", subject["campaignResult"])
        require(result["status"] == "approved" and result["claims"] == subject["claims"],
                "The campaign result changed.", 409)
    elif kind == "result" and subject.get("jobId"):
        result = subject
    else:
        return
    job = ctx.get("job", result["jobId"])
    plan = ctx.get("plan", job["planId"])
    if not campaign_plan(plan):
        return
    require(result.get("coverage", {}).get("blocked") is False,
            "An evaluator refused or essential coverage is missing.", 409)
    require(plan["revision"] == job["planRevision"], "Stale programme.", 409)
    approved(ctx, plan, at=ctx.now)
    check_result_evidence(ctx, result)
    actors = job["roleRun"]["attempts"][result["attemptId"]]["actors"]
    for role, actor in (("reviewer", assessment["actor"]), ("validator", validator)):
        require(all(actors[role][key] == actor[key] for key in ("id", "controller")),
                "Use the commissioned evaluators for the initial approval.", 403)

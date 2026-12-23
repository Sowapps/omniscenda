"""Transactional reviews, decisions, appeals and effect receipts."""
from collections import Counter, defaultdict
import random

from v1_core import Problem, digest, field, identifier, new_id, require
from v1_operations import job_accepts_review, visible as job_visible

SUBJECTS = ("proposal", "plan", "result")
OUTCOMES = {
    "approve": "approved", "decline": "declined", "request-changes": "changes",
    "hold": "hold", "exclude": "excluded",
}
VERDICTS = ("supported", "contradicted", "insufficient", "ambiguous")
DAY = 86400
EDITORIAL_MANDATES = {
    **dict.fromkeys(("D02", "D04", "D05"), ("reviewer",)),
    **dict.fromkeys(("D06", "D07", "D12", "D13", "D15", "D18", "D19"), ("validator",)),
    "D11": ("reviewer", "validator"),
}


def number(data, key, low=1, high=2**63 - 1):
    value = data.get(key)
    require(type(value) is int and low <= value <= high, f"Invalid {key}.")
    return value


def choice(data, key, options):
    value = data.get(key)
    require(isinstance(value, str) and value in options, f"Invalid {key}.")
    return value


def object_list(data, key, maximum):
    values = data.get(key, [])
    require(isinstance(values, list) and len(values) <= maximum
            and all(isinstance(value, dict) for value in values), f"Invalid {key}.")
    return values


def ids(data, key, maximum=1000):
    values = data.get(key, [])
    require(isinstance(values, list) and len(values) <= maximum, f"Invalid {key}.")
    result = [identifier(value) for value in values]
    require(len(set(result)) == len(result), f"Duplicate {key}.")
    return result


def text_or_empty(data, key):
    return field(data, key) if key in data and data[key] != "" else ""


def payload(row):
    return {key: value for key, value in row.items()
            if key not in ("id", "revision", "owner", "domain", "updated")}


def save_update(ctx, kind, row, **changes):
    return ctx.save(kind, row["id"], dict(payload(row), **changes), row["revision"])


def revision(row, data, key="revision"):
    require(row["revision"] == number(data, key), "Revision conflict.", 409)


def allowed(ctx, op):
    mandates = EDITORIAL_MANDATES.get(op)
    if mandates and ctx.actor.get("kind") == "agent" and "editorialRole" in ctx.actor:
        return (ctx.actor["editorialRole"] in mandates and ctx.actor.get("controller") == ctx.user
                and op in ctx.actor.get("actions", ()))
    return ctx.admin or op in ctx.actor.get("actions", [])


def authorize(ctx, op):
    require(allowed(ctx, op), "Action not granted.", 403)


def principal(ctx):
    return {
        "id": identifier(ctx.user),
        "controller": identifier(ctx.actor.get("controller")),
        "kind": choice(ctx.actor, "kind", ("human", "agent", "service")),
        "founder": ctx.admin,
        **({"editorialRole": ctx.actor["editorialRole"]}
           if ctx.actor.get("kind") == "agent" and "editorialRole" in ctx.actor else {}),
        **{key: ctx.actor[key] for key in ("grantId", "grantRevision", "model", "provider")
           if key in ctx.actor and type(ctx.actor[key]) in (str, int)},
    }


def independent(actor, row):
    controller = row.get("authorController")
    return bool(isinstance(controller, str) and controller
                and actor["controller"] != controller and actor["id"] != row["owner"])


def separate(first, second):
    return first["id"] != second["id"] and first["controller"] != second["controller"]


def subject(ctx, kind, key):
    require(isinstance(kind, str) and kind in SUBJECTS, "Invalid subject kind.")
    return ctx.get(kind, key)


def subject_ref(kind, row):
    return {"kind": kind, "subjectId": row["id"], "subjectRevision": row["revision"]}


def scoped_key(prefix, ctx, *parts):
    return prefix + "-" + digest([ctx.domain, *parts])


def evidence_snapshot(ctx, row):
    """Freeze attached evidence and its transitive upstream revisions."""
    claims = object_list(row, "claims", 1000)
    by_claim = {}
    roots = set(ids(row, "evidence"))
    for claim in claims:
        key = identifier(claim.get("id"))
        require(key not in by_claim, "Duplicate claim.", 409)
        by_claim[key] = sorted(ids(claim, "evidence"))
        roots.update(by_claim[key])
    evidence = {}
    active = set()
    cycles = set()
    missing = set()
    stack = [(key, False) for key in sorted(roots, reverse=True)]
    while stack:
        key, leaving = stack.pop()
        if leaving:
            active.remove(key)
            continue
        if key in active:
            cycles.add(key)
            continue
        if key in evidence or key in missing:
            continue
        require(len(evidence) + len(missing) < 4000, "Evidence scope exceeds review limit.", 409)
        item = ctx.get("evidence", key, optional=True)
        if item is None:
            missing.add(key)
            continue
        rights = item.get("rights")
        rights = rights if isinstance(rights, dict) else {}
        upstream = sorted(ids(item, "upstream"))
        evidence[key] = {
            "revision": item["revision"],
            "digest": item.get("digest"),
            "origin": item.get("origin"),
            "source": item.get("source"),
            "edition": item.get("edition"),
            "locator": item.get("locator"),
            "status": item.get("status"),
            "custody": item.get("custody"),
            "authenticated": item.get("authenticated") is True,
            "cite": rights.get("cite") is True,
            "retain": rights.get("retain") is True,
            "upstream": upstream,
        }
        active.add(key)
        stack.append((key, True))
        stack.extend((parent, False) for parent in reversed(upstream))
    return {"items": evidence, "claims": by_claim, "roots": sorted(roots),
            "missing": sorted(missing), "cycles": sorted(cycles)}


def open_review(ctx, kind, row):
    """Open or return the review for an exact pending subject revision."""
    current = subject(ctx, kind, row["id"])
    require(current["revision"] == row["revision"] and current["status"] == "pending",
            "The exact pending subject is required.", 409)
    identifier(current.get("authorController"))
    key = scoped_key("review", ctx, kind, current["id"], current["revision"])
    predecessor = current.get("previousDecisionId")
    if predecessor:
        require(controlling(ctx,kind,current)==predecessor, "A later decision controls this revision.",409)
    return ctx.get("review", key, optional=True) or ctx.save("review", key, {
        **({"scope":"replacement","predecessorId":predecessor} if predecessor else {}),
        **subject_ref(kind, current), "status": "queued", "openedAt": ctx.now,
        "risk": current.get("risk"), "priority": current.get("priority"), "settings": configuration(ctx),
    })


def current_review_subject(ctx, case):
    row = subject(ctx, case["kind"], case["subjectId"])
    require(row["revision"] == case["subjectRevision"]
            and (row["status"] == "pending" or (case.get("predecessorId")
                 and row["status"] in OUTCOMES.values())), "Review subject is stale.", 409)
    if case.get("predecessorId"):
        require(controlling(ctx, case["kind"], row) == case["predecessorId"],
                "Review predecessor has changed.", 409)
    return row


def valid_assignment(ctx, case):
    assignment = case.get("assignment")
    return bool(assignment and assignment["expiresAt"] > ctx.now)


def abstained(case):
    return (case.get("assessment") or {}).get("recommendation") == "abstain"


def review_job(ctx, case):
    return ctx.get("job", case["jobId"], optional=True) if case.get("jobId") else None


def check_reassessment(ctx, case, row, actor):
    if not case.get("jobId") or not (case.get("openedBy") or actor.get("editorialRole")):
        return
    predecessor = ctx.get("decision", case["predecessorId"])
    if actor.get("editorialRole"):
        check_protection(ctx, actor, case["kind"], row, predecessor["id"])
    earlier = ctx.get("review", predecessor["reviewId"], predecessor["reviewRevision"])
    require(separate(actor, predecessor["authority"]) and separate(actor, earlier["assessment"]["actor"]),
            "Reassessment requires independence from the preceding reviewer and validator.", 403)


def review_conflicts(ctx, case, actor):
    try:
        row = current_review_subject(ctx, case)
    except Problem as exc:
        if exc.status not in (404, 409):
            raise
        return ["stale-subject"]
    if not independent(actor, row):
        return ["shared-author-controller"]
    try:
        check_reassessment(ctx, case, row, actor)
    except Problem as exc:
        if exc.status != 403:
            raise
        return ["reassessment-authority"]
    if (case["status"] in ("claimed", "assessed") and valid_assignment(ctx, case)
            and not abstained(case)):
        if case["status"] == "claimed" and case.get("jobId") and not job_accepts_review(
                review_job(ctx, case), submitting=True):
            return ["case-closed"]
        return ["active-assignment" if case["status"] == "claimed" else "assessment-current"]
    if (case["status"] not in ("queued", "claimed", "assessed")
            or case.get("jobId") and not job_accepts_review(review_job(ctx, case))):
        return ["case-closed"]
    return []


def review_list(ctx, data):
    actor = principal(ctx)
    settings = {key: data[key] for key in ("kind", "risk", "priority", "actor") if key in data}
    conflict = data.get("conflict")
    require(conflict is None or type(conflict) is bool, "Invalid conflict filter.")

    def visible(case):
        if any(case.get(key) != value for key, value in settings.items() if key != "actor"):
            return False
        if "actor" in settings and (case.get("assignment") or {}).get("actor", {}).get("id") != settings["actor"]:
            return False
        return conflict is None or bool(review_conflicts(ctx, case, actor)) == conflict

    page = page_records(ctx, "review", data, visible)
    page["items"] = [{"review": {key: value for key, value in case.items() if key != "assessment"},
                      "conflicts": review_conflicts(ctx, case, actor)}
                     for case in page["items"]]
    return page


def review_show(ctx, data):
    case = ctx.get("review", data.get("id"))
    row = ctx.get(case["kind"], case["subjectId"], case["subjectRevision"])
    current = subject(ctx, case["kind"], case["subjectId"])
    snapshot = evidence_snapshot(ctx, row)
    assessment = case.get("assessment")
    job = review_job(ctx, case)
    output = {"review": dict(case, assessment=visible_assessment(ctx, case)),
            "canTrackJob": bool(job and allowed(ctx, "O15") and job_visible(ctx, job)),
            "reviewActive": not case.get("jobId") or job_accepts_review(job),
            "subject": row,
            "currentSubjectRevision": current["revision"],
            "changedFields": sorted(key for key in payload(row).keys() | payload(current).keys()
                                    if row.get(key) != current.get(key)),
            "evidence": visible_snapshot(ctx, snapshot),
            "controllingDecisionId": controlling(ctx, case["kind"], current),
            "effectiveDecisionId": current.get("decisionId"),
            "currentSettings": configuration(ctx),
            "canReopen": can_reopen(ctx, case["kind"], current),
            "assessmentCurrent": bool(assessment and not abstained(case) and valid_assignment(ctx, case)
                                      and snapshot == assessment["evidence"]
                                      and row["revision"] == current["revision"])}
    if "dependency" in data:
        require(isinstance(data["dependency"], dict), "Invalid dependency.")
        analysis = dependency_index(ctx, data["dependency"])
        output.update(dependencyAnalysis=analysis, dependencyDigest=digest(analysis))
    if assessment and case.get("predecessorId"):
        previous = ctx.get("decision", case["predecessorId"])
        earlier_case = ctx.get("review", previous["reviewId"], previous["reviewRevision"], optional=True)
        earlier = visible_assessment(ctx, earlier_case)
        old_findings = earlier["findings"] if earlier else {}
        output["comparison"] = {
            "previousOutcome": previous["outcome"], "recommendation": assessment["recommendation"],
            "previousAssessment": earlier, "previousSettings": earlier_case.get("settings") if earlier_case else None,
            "changedClaimIds": sorted(key for key in old_findings.keys() | assessment["findings"].keys()
                                      if old_findings.get(key) != assessment["findings"].get(key)),
            "changedEvidence": bool(not earlier_case or not earlier_case.get("assessment")
                                    or earlier_case["assessment"]["evidence"] != assessment["evidence"]),
        }
    return output


def visible_snapshot(ctx, snapshot):
    from v1_drafts import evidence_right
    items = {}
    for key, entry in snapshot["items"].items():
        current = ctx.get("evidence", key, optional=True)
        if (evidence_right(current, "cite", ctx.now)
                and current.get("status") not in ("withdrawn", "restricted", "declined", "excluded", "revoked")):
            items[key] = entry
        else:
            items[key] = {"revision": entry["revision"], "unavailable": True}
    return dict(snapshot, items=items)


def visible_assessment(ctx, case):
    if case and case.get("assessment"):
        assessment = case["assessment"]
        return dict(assessment, evidence=visible_snapshot(ctx, assessment["evidence"]))
    return None


def review_claim(ctx, data):
    case = ctx.get("review", data.get("id"))
    revision(case, data)
    actor = principal(ctx)
    conflicts = review_conflicts(ctx, case, actor)
    require(not conflicts, ", ".join(conflicts),
            403 if set(conflicts) & {"shared-author-controller", "reassessment-authority"} else 409)
    duration = number(data, "duration", 1, DAY)
    row = current_review_subject(ctx, case)
    assignment = {"id": new_id("assignment"), "actor": actor,
                  "claimedAt": ctx.now, "expiresAt": ctx.now + duration,
                  "evidenceDigest": digest(evidence_snapshot(ctx, row))}
    settings = case["settings"] if case.get("predecessorId") else configuration(ctx)
    if case.get("jobId"):
        from v1_roles import claim_role_run
        job = ctx.get("job", case["jobId"])
        run = job.get("roleRun")
        if run and (ctx.admin or "G04" in ctx.actor.get("actions", ())):
            run = claim_role_run(ctx, job, assignment["id"], {"reviewer":ctx.actor})
        save_update(ctx, "job", job, status="running", roleRun=run, attempts=job["attempts"]+1,
                    worker=ctx.user, windowEnd=assignment["expiresAt"])
    return save_update(ctx, "review", case, status="claimed", assignment=assignment,
                       assessment=None, release=None, settings=settings)


def assigned_actor(ctx, case, data):
    revision(case, data)
    require(case["status"] == "claimed" and valid_assignment(ctx, case),
            "An unexpired assignment is required.", 409)
    assignment = case["assignment"]
    require(identifier(data.get("assignmentId")) == assignment["id"], "Assignment changed.", 409)
    actor = principal(ctx)
    require(actor == assignment["actor"], "Current assignee required.", 403)
    return actor


def review_assess(ctx, data):
    case = ctx.get("review", data.get("id"))
    actor = assigned_actor(ctx, case, data)
    row = current_review_subject(ctx, case)
    require(independent(actor, row), "Independent reviewer required.", 403)
    check_reassessment(ctx, case, row, actor)
    job = review_job(ctx, case)
    require(not case.get("jobId") or job_accepts_review(job, submitting=True),
            "Reassessment is no longer active.", 409)
    snapshot = evidence_snapshot(ctx, row)
    require(digest(snapshot) == case["assignment"]["evidenceDigest"],
            "Evidence changed during the assignment. A fresh review is required.", 409)
    recommendation = choice(data, "recommendation", (*OUTCOMES, "abstain"))
    if recommendation == "approve" and row.get("composition"):
        from v1_pages import check as check_page
        check_page(ctx,row)
    findings = {}
    inspected = sorted(ids(data, "evidenceInspected"))
    require(set(inspected) <= snapshot["items"].keys(), "Evidence outside the frozen scope.")
    for item in object_list(data, "findings", 1000):
        claim_id = identifier(item.get("claimId"))
        require(claim_id in snapshot["claims"] and claim_id not in findings, "Invalid or duplicate claim.")
        evidence = sorted(ids(item, "evidence"))
        require(set(evidence) <= set(inspected).intersection(snapshot["claims"][claim_id]),
                "Finding cites evidence outside the reviewed claim scope.")
        verdict = choice(item, "verdict", VERDICTS)
        require(verdict != "supported" or evidence, "A supported finding requires evidence.")
        findings[claim_id] = {"verdict": verdict, "evidence": evidence, "reason": field(item, "reason")}
    require(set(findings) == snapshot["claims"].keys() or recommendation == "abstain",
            "A verdict is required for every claim.")
    assessment = {
        "actor": actor, "at": ctx.now, "evidence": snapshot, "evidenceInspected": inspected,
        "findings": findings, "recommendation": recommendation, "reason": field(data, "reason"),
        "dissent": text_or_empty(data, "dissent"), "uncertainty": text_or_empty(data, "uncertainty"),
    }
    if recommendation == "abstain":
        updated = save_update(ctx, "review", case, status="queued", assessment=assessment, assignment=None)
    else:
        updated = save_update(ctx, "review", case, status="assessed", assessment=assessment)
    if case.get("sampleId") and recommendation in OUTCOMES:
        ctx.save("audit_observation", new_id("observation"), {
            "sampleId": case["sampleId"], "decisionId": case["predecessorId"],
            "reviewId": updated["id"], "reviewRevision": updated["revision"],
            "at": ctx.now, "recommendation": recommendation, "actorKind": actor["kind"],
        })
    if job:
        result = {"reviewId": updated["id"], "reviewRevision": updated["revision"],
                  "recommendation": recommendation}
        if recommendation == "abstain":
            save_update(ctx, "job", job, status="queued", worker=None, windowEnd=None, result=result)
        else:
            save_update(ctx, "job", job, status="completed", result=result)
    return updated


def review_release(ctx, data):
    case = ctx.get("review", data.get("id"))
    assigned_actor(ctx, case, data)
    disposition = choice(data, "disposition", ("release", "recusal")) if "disposition" in data else "release"
    return save_update(ctx, "review", case, status="queued", assignment=None, assessment=None,
                       release={"assignmentId": data["assignmentId"], "at": ctx.now,
                                "reason": field(data, "reason"), "disposition": disposition})


def controlling(ctx, kind, row):
    head = ctx.get("decision_head", scoped_key("head", ctx, kind, row["id"]), optional=True)
    return head["decisionId"] if head else row.get("decisionId")


def check_protection(ctx, actor, kind, row, predecessor):
    for key in {key for key in (predecessor, row.get("decisionId")) if key}:
        earlier = ctx.get("decision", key)
        require(earlier.get("kind") == kind and earlier.get("subjectId") == row["id"],
                "Invalid decision lineage.", 409)
        authority = earlier.get("authority") or {}
        protected = earlier.get("protected") or authority.get("kind") not in ("agent", "service")
        require(not protected or actor["kind"] == "human", "Protected human decision.", 403)
        require(not authority.get("founder") or actor["founder"], "Founder decision is protected.", 403)
    require(not row.get("protected") or actor["kind"] == "human", "Protected subject.", 403)


def check_support(ctx, kind, row, assessment):
    if kind == "result":
        if row.get("jobId"):
            from v1_programmes import campaign_plan
            job = ctx.get("job", row["jobId"])
            if campaign_plan(ctx.get("plan", job["planId"], job["planRevision"])):
                require(row.get("coverage", {}).get("blocked") is False,
                        "Campaign coverage required for a new approval.", 409)
        require(not row.get("coverage", {}).get("blocked"), "Resolve essential omissions before approval.", 409)
    from v1_lineage import check
    result = check(ctx, kind, row, assessment)
    if kind == "proposal":
        from v1_fields import check_review
        check_review(ctx, row, assessment)
        if row.get("composition"):
            from v1_pages import check as check_page
            check_page(ctx,row)
    return result


def check_article_target(ctx, actor, row):
    if row.get("type") in ("merge","split"):
        from v1_identity import validate
        validate(ctx,row,actor)
        return
    if row.get("type") not in ("correction", "relation", "withdrawal"):
        return
    from v1_legacy import resolve_target
    legacy = resolve_target(ctx, actor, row)
    if legacy is not None:
        require("measurement" not in row,"Select a structured measurement on a native article.",409)
        return legacy
    pointer = row.get("target") or row.get("base")
    require(isinstance(pointer, dict), "A target revision is required.", 409)
    article = ctx.get("article", identifier(pointer.get("id")))
    require(article["revision"] == pointer.get("revision") or article["proposal"] == row["id"],
            "Target revision changed.", 409)
    prior = ctx.get("proposal", article["proposal"])
    check_protection(ctx, actor, "proposal", prior, controlling(ctx, "proposal", prior))
    if row.get("measurement"):
        from v1_public import project, measurement_field
        base = ctx.get("article",article["id"],pointer["revision"])
        require(measurement_field(project(ctx,base),row["measurement"]) is not None,
                "Choose one measurement by unit and fact ID on a readable revision.",409)


def check_review_independence(ctx, actor, row, reviewer):
    if reviewer["kind"] == "agent":
        from v1_accounts import authorize as authorize_actor
        from v1_core import Context
        active = authorize_actor(Context(ctx.db, ctx.home, reviewer, "D04", ctx.domain, ctx.now))
        require(active["kind"] == "agent" and active["controller"] == reviewer["controller"]
                and active.get("editorialRole") == reviewer.get("editorialRole")
                and active.get("editorialRole") in (None, "reviewer"),
                "Review authority changed.", 403)
    require(independent(actor, row) and independent(reviewer, row) and separate(actor, reviewer),
            "Separate author, reviewer and validator controllers are required.", 403)


def review_for_decision(ctx, actor, kind, row, spec, predecessor, *, applying=False):
    require(row["revision"] == spec["subjectRevision"] and spec["kind"] == kind
            and row["id"] == spec["subjectId"], "Subject revision changed.", 409)
    require(row["status"] == "pending" or (predecessor and row["status"] in OUTCOMES.values()),
            "Subject cannot be adjudicated in its current state.", 409)
    expected_head = spec["id"] if applying else predecessor
    require(controlling(ctx, kind, row) == expected_head, "Controlling decision changed.", 409)
    check_protection(ctx, actor, kind, row, predecessor)
    case = ctx.get("review", spec["reviewId"])
    require(case["kind"] == kind and case["subjectId"] == row["id"]
            and case["subjectRevision"] == row["revision"] and case["revision"] == spec["reviewRevision"],
            "Assessment does not match the subject revision.", 409)
    assessment = case.get("assessment")
    require(case["status"] == "assessed" and assessment and valid_assignment(ctx, case)
            and assessment["recommendation"] != "abstain", "An unexpired assessment is required.", 409)
    require(case["settings"]["revision"] == configuration(ctx)["revision"],
            "Assessment configuration changed.", 409)
    if predecessor:
        require(case.get("predecessorId") == predecessor and case.get("scope") == "replacement",
                "Fresh replacement assessment for the exact predecessor is required.", 409)
        require(ctx.get("decision", predecessor)["recordedAt"] <= case["openedAt"],
                "Assessment predates the predecessor.", 409)
    check_review_independence(ctx, actor, row, assessment["actor"])
    require(evidence_snapshot(ctx, row) == assessment["evidence"], "Reviewed evidence changed.", 409)
    if kind == "proposal":
        from v1_legacy import has_binding, bind_review_target
        if spec["outcome"] == "approve" or has_binding(ctx, row) or (
                row.get("type") in ("merge","split") and ctx.get("articleBinding",row["id"],optional=True)):
            target = check_article_target(ctx, actor, row)
            bind_review_target(spec, target, preview="authority" not in spec)
    if spec["outcome"] == "approve":
        check_support(ctx, kind, row, assessment)
    if spec["outcome"] == "exclude":
        require(actor["kind"] == "human", "Permanent exclusions require human authority.", 403)
    return case


def preview_spec(data):
    return {
        "kind": choice(data, "kind", SUBJECTS), "subjectId": identifier(data.get("subjectId")),
        "subjectRevision": number(data, "revision"), "reviewId": identifier(data.get("reviewId")),
        "reviewRevision": number(data, "reviewRevision"), "outcome": choice(data, "outcome", OUTCOMES),
    }


def impact(kind, row, outcome):
    if kind == "proposal" and row.get("type") in ("merge","split"):
        from v1_identity import impact as identity_impact
        return {"subjectStatus":OUTCOMES[outcome],"replacesAppliedDecisionId":row.get("decisionId"),
                "targets":["subject","wiki"],"identity":identity_impact(row)}
    return {"subjectStatus": OUTCOMES[outcome], "replacesAppliedDecisionId": row.get("decisionId"),
            "targets": ["subject", "wiki"] if kind == "proposal" else ["subject"]}


def preview(ctx, data):
    spec = preview_spec(data)
    kind = spec["kind"]
    row = subject(ctx, kind, spec["subjectId"])
    predecessor = controlling(ctx, kind, row)
    actor = principal(ctx)
    action = "D12" if predecessor else "D07"
    try:
        authorize(ctx, action)
        case = review_for_decision(ctx, actor, kind, row, spec, predecessor)
    except Problem as exc:
        if exc.status not in (403, 404, 409):
            raise
        return {"status": "blocked", "controllingDecisionId": predecessor, "reason": str(exc)}
    return ctx.save("decision_preview", new_id("preview"), {
        **spec, "status": "ready", "predecessorId": predecessor, "authority": actor, "action": action,
        "expiresAt": case["assignment"]["expiresAt"], "impact": impact(kind, row, spec["outcome"]),
    })


def record(ctx, data, *, frozen=None):
    item = frozen or ctx.get("decision_preview", data.get("previewId"))
    actor = principal(ctx)
    require(item["authority"] == actor, "Preview authority changed.", 403)
    require(ctx.now < item["expiresAt"], "Preview expired.", 409)
    predecessor = item["predecessorId"]
    action = "D12" if predecessor else "D07"
    authorize(ctx, action)
    if not frozen:
        require(ctx.op == action and (not predecessor or data.get("id") == predecessor),
                "Use the action for this exact predecessor.", 409)
    if "outcome" in data:
        require(data["outcome"] == item["outcome"], "Outcome differs from preview.", 409)
    if "revision" in data:
        require(number(data, "revision") == item["subjectRevision"], "Revision differs from preview.", 409)
    kind = item["kind"]
    row = subject(ctx, kind, item["subjectId"])
    case = review_for_decision(ctx, actor, kind, row, item, predecessor)
    effective_at = number(data, "effectiveAt", 0) if "effectiveAt" in data else ctx.now
    decision = ctx.save("decision", new_id("decision"), {
        **subject_ref(kind, row), "status": "recorded", "outcome": item["outcome"],
        "reviewId": case["id"], "reviewRevision": case["revision"], "recordedAt": ctx.now,
        "predecessorId": predecessor, "effectiveAt": effective_at, "reason": field(data, "reason"),
        "authority": actor, "protected": actor["kind"] == "human", "impact": impact(kind, row, item["outcome"]),
        "recordAction": action, "batch": bool(frozen),
        **({"legacyTarget": item["legacyTarget"]} if "legacyTarget" in item else {}),
    })
    key = scoped_key("head", ctx, kind, row["id"])
    head = ctx.get("decision_head", key, optional=True)
    ctx.save("decision_head", key, {"decisionId": decision["id"]}, head["revision"] if head else 0)
    if predecessor:
        previous = ctx.get("decision", predecessor)
        save_update(ctx, "decision", previous, successorId=decision["id"])
        for key in previous.get("effectIds", []):
            effect = ctx.get("notice", key)
            if effect["status"] in ("queued", "failed"):
                save_update(ctx, "notice", effect, status="superseded", successorId=decision["id"])
    return decision


def page_records(ctx, kind, data, visible):
    params = {}
    for key, default, low, high in (("limit", 30, 1, 100), ("cursor", 0, 0, 2**63 - 1)):
        value = data.get(key, default)
        if isinstance(value, str) and value.isascii() and value.isdecimal() and len(value) <= 19:
            value = int(value)
        params[key] = number({key: value}, key, low, high)
    return ctx.page(kind, params, visible=visible)


def decision_list(ctx, data):
    filters = {key: data[key] for key in ("kind", "subjectId", "status", "outcome") if key in data}
    authority = {key: data[key] for key in ("actorKind", "model", "grantId") if key in data}
    start = number(data, "from", 0) if "from" in data else 0
    end = number(data, "to", start) if "to" in data else 2**63 - 1

    def visible(item):
        actor = item.get("authority") or {}
        return (all(item.get(key) == value for key, value in filters.items())
                and all(actor.get("kind" if key == "actorKind" else key) == value
                        for key, value in authority.items())
                and start <= item.get("recordedAt", 0) < end)

    return page_records(ctx, "decision", data, visible)


def produced_article(ctx, decision, article):
    if (not article or article.get("decision") != decision["id"]
            or article.get("proposal") != decision["subjectId"]
            or article.get("proposalRevision") != decision.get("appliedRevision")):
        return False
    # Reversing a merge can copy an earlier producer's fields onto a new revision.
    earlier = ctx.db.execute(
        """SELECT 1 FROM history WHERE kind='article' AND id=? AND revision<?
           AND json_extract(content, '$.decision')=? LIMIT 1""",
        (article["id"], article["revision"], decision["id"]),
    ).fetchone()
    return earlier is None


def enriched_display(head):
    """Only the live producer of an additive edition can claim it, never a reversal."""
    display = head.get("display") if head else None
    if (display and display.get("enrichment") is True and head["status"] == "corrected"
            and display["decision"] == head["decision"] and display["proposal"] == head["proposal"]
            and display["id"] == head["id"]
            and display["revision"] == head["origin"]["revision"] + head["revision"]):
        return display
    return None


def decision_show(ctx, data):
    decision = ctx.get("decision", data.get("id"))
    row = subject(ctx, decision["kind"], decision["subjectId"])
    head = controlling(ctx, decision["kind"], row)
    prior = ctx.get("decision", decision["predecessorId"]) if decision.get("predecessorId") else None
    review = ctx.get("review", decision["reviewId"], decision["reviewRevision"], optional=True)
    earlier = ctx.get("review", prior["reviewId"], prior["reviewRevision"], optional=True) if prior else None
    binding = ctx.get("articleBinding", row["id"], optional=True) if decision["kind"] == "proposal" else None
    article = ctx.get("article", binding["article"], optional=True) if binding else None
    if binding and binding.get("legacy") and row.get("enrichment"):
        from v1_legacy import KIND
        article = enriched_display(ctx.get(KIND, binding["article"], optional=True))
    return {"decision": decision, "controllingDecisionId": head, "effectiveDecisionId": row.get("decisionId"),
            "currentSubjectRevision": row["revision"],
            "producedCurrentArticle": produced_article(ctx, decision, article),
            "article": {"id":article["id"], "revision":article["revision"]} if article else None,
            "appliedRevision": decision.get("appliedRevision"), "effects": decision_effects(ctx, data)["items"],
            "assessment": visible_assessment(ctx, review),
            "previousAssessment": visible_assessment(ctx, earlier)}


def challenge(ctx, data):
    decision = ctx.get("decision", data.get("id"))
    evidence = sorted(ids(data, "evidence"))
    for key in evidence:
        ctx.get("evidence", key)
    notice = ctx.save("notice", new_id("challenge"), {
        "kind": "decision-challenge", "status": "queued", "decisionId": decision["id"],
        "ground": field(data, "reason"), "evidence": evidence,
        "requestedReview": text_or_empty(data, "requestedReview"), "queue": "adjudication",
        "actor": principal(ctx),
    })
    return notice


def configuration(ctx):
    settings = ctx.get("adjudication_settings", "current", optional=True, global_scope=True)
    if settings is None:
        return {"revision": 0}
    return {"revision": settings["revision"], **{
        key: settings[key] for key in ("roleSettingsId", "guideId", "policyId", "model", "provider")
        if key in settings
    }}


def dependency_index(ctx, dependency):
    kind = choice(dependency, "kind", ("evidence", "edition", "assertion", "guide", "policy", "model"))
    value = field(dependency, "value", 256)
    affected = []
    uncertain = []
    for _, decision in ctx.scan("decision"):
        review = ctx.get("review", decision["reviewId"], decision["reviewRevision"], optional=True)
        assessment = review.get("assessment") if review else None
        if not assessment:
            uncertain.append(decision["id"])
            continue
        evidence = assessment["evidence"]
        items = evidence["items"]
        settings = review.get("settings", {})
        matches = {
            "evidence": value in items,
            "edition": any(item["edition"] == value for item in items.values()),
            "assertion": value in assessment["findings"],
            "guide": settings.get("guideId") == value,
            "policy": settings.get("policyId") == value,
            "model": assessment["actor"].get("model") == value,
        }
        if matches[kind]:
            affected.append({"decisionId": decision["id"], "subjectId": decision["subjectId"],
                             "subjectRevision": decision["subjectRevision"],
                             "evidenceDigest": digest(evidence), "missing": evidence["missing"],
                             "cycles": evidence["cycles"]})
        elif (kind in ("evidence", "edition") and evidence["missing"]
              or kind == "guide" and "guideId" not in settings
              or kind == "policy" and "policyId" not in settings
              or kind == "model" and "model" not in assessment["actor"]):
            uncertain.append(decision["id"])
    return {"dependency": {"kind": kind, "value": value}, "eligible": affected,
            "uncertain": uncertain, "estimatedCost": None}


def check_reopening(ctx, actor, kind, row, decision_id):
    if actor["kind"] == "human":
        return
    require(independent(actor, row), "Reopening requires independence from the author.", 403)
    check_protection(ctx, actor, kind, row, decision_id)


def can_reopen(ctx, kind, row):
    if not allowed(ctx, "D11"):
        return False
    if ctx.actor.get("kind") == "human":
        return True
    if ctx.actor.get("kind") != "agent" or "editorialRole" not in ctx.actor:
        return False
    decision_id = controlling(ctx, kind, row)
    if not decision_id or row["status"] not in ("pending", *OUTCOMES.values()):
        return False
    try:
        check_reopening(ctx, principal(ctx), kind, row, decision_id)
    except Problem as exc:
        if exc.status != 403:
            raise
        return False
    return True


def reopen(ctx, data):
    actor = principal(ctx)
    require(actor["kind"] == "human" or actor.get("editorialRole") in EDITORIAL_MANDATES["D11"],
            "A human operator or a granted reviewer or validator mandate is required.", 403)
    decision = ctx.get("decision", data.get("id"))
    kind = decision["kind"]
    row = subject(ctx, kind, decision["subjectId"])
    check_reopening(ctx, actor, kind, row, decision["id"])
    key = scoped_key("reopen", ctx, ctx.user, identifier(data.get("requestId")))
    binding = digest(data)
    existing = ctx.get("review", key, optional=True)
    if existing:
        require(existing["requestBinding"] == binding, "Request ID already used.", 409)
        return {"review": existing, "job": ctx.get("job", existing["jobId"]),
                "effectiveDecisionId": existing["effectiveDecisionIdAtOpen"]}
    revision(row, data)
    require(controlling(ctx, kind, row) == decision["id"], "Controlling decision changed.", 409)
    require(row["status"] in ("pending", *OUTCOMES.values()), "Subject cannot be reopened.", 409)
    settings = configuration(ctx)
    require(number(data, "configurationRevision", 0) == settings["revision"],
            "Configuration revision changed.", 409)
    reason = field(data, "reason")
    scope = choice(data, "scope", ("comparison", "replacement")) if "scope" in data else "comparison"
    trigger = None
    if "challengeId" in data:
        trigger = ctx.get("notice", data["challengeId"])
        require(trigger.get("kind") == "decision-challenge" and trigger["decisionId"] == decision["id"],
                "Challenge belongs to another decision.", 409)
    sample_id = None
    if "sampleId" in data:
        sample = ctx.get("audit_sample", data["sampleId"])
        require(decision["id"] in sample["selectedIds"], "Decision is outside the sample.", 409)
        sample_id = sample["id"]
    dependency = data.get("dependency")
    analysis = None
    if "dependency" in data:
        require(isinstance(dependency, dict), "Invalid dependency.")
        analysis = dependency_index(ctx, dependency)
        require(data.get("dependencyDigest") == digest(analysis), "Dependency preview changed.", 409)
        require(any(item["decisionId"] == decision["id"] for item in analysis["eligible"]),
                "Selected decision is outside the dependency preview.", 409)
    from v1_roles import freeze_role_run, reassess_role_run
    previous_case = ctx.get("review", decision["reviewId"], decision["reviewRevision"])
    previous_job = ctx.get("job", previous_case["jobId"]) if previous_case.get("jobId") else None
    job = ctx.save("job", new_id("job"), {
        "roleRun": reassess_role_run(ctx, previous_job) if previous_job else freeze_role_run(ctx),
        "kind": "decision-reassessment", "status": "queued", "checkpoint": {"reviewId": key},
        "result": None, "attempts": 0, "decisionId": decision["id"], "settings": settings,
    })
    review = ctx.save("review", key, {
        **subject_ref(kind, row), "status": "queued", "openedAt": ctx.now,
        "risk": row.get("risk"), "priority": row.get("priority"), "requestBinding": binding,
        "predecessorId": decision["id"], "jobId": job["id"], "settings": settings,
        "scope": scope, "reason": reason, "sampleId": sample_id,
        "challengeId": trigger["id"] if trigger else None, "dependencyAnalysis": analysis,
        "effectiveDecisionIdAtOpen": row.get("decisionId"),
        **({"openedBy": actor} if actor.get("editorialRole") else {}),
    })
    return {"review": review, "job": job, "effectiveDecisionId": row.get("decisionId")}


def apply_decision(ctx, data):
    decision = ctx.get("decision", data.get("id"))
    require(identifier(data.get("decisionId")) == decision["id"], "Expected decision does not match.", 409)
    expected = number(data, "revision")
    actor = principal(ctx)
    require(actor == decision["authority"], "Current decision validator required.", 403)
    authorize(ctx, decision["recordAction"])
    if decision.get("batch"):
        authorize(ctx, "D19")
    kind = decision["kind"]
    row = subject(ctx, kind, decision["subjectId"])
    require(controlling(ctx, kind, row) == decision["id"], "Decision is superseded.", 409)
    if decision["status"] == "applied":
        require(decision["subjectRevision"] == expected and row.get("decisionId") == decision["id"]
                and row["revision"] == decision["appliedRevision"], "Application receipt is stale.", 409)
        return {"decision": decision, "subject": row, "effects": decision_effects(ctx, data)["items"]}
    require(decision["status"] == "recorded" and decision["effectiveAt"] <= ctx.now,
            "Decision is not ready to apply.", 409)
    revision(row, data)
    case = review_for_decision(ctx, actor, kind, row, decision, decision.get("predecessorId"), applying=True)
    changes = {"status":OUTCOMES[decision["outcome"]], "decisionId":decision["id"]}
    if kind == "result" and decision["outcome"] == "approve":
        frozen = case["assessment"]["evidence"]["items"]
        changes["evidenceRevisions"] = {key:item["revision"] for key,item in frozen.items()}
    updated = save_update(ctx, kind, row, **changes)
    effects = []
    for target in decision["impact"]["targets"]:
        effects.append(ctx.save("notice", new_id("effect"), {
            "kind": "decision-effect", "status": "completed" if target == "subject" else "queued",
            "target": target, "decisionId": decision["id"], "subjectKind": kind,
            "subjectId": row["id"], "subjectRevision": updated["revision"], "attempts": 0,
            "previousEffectiveDecisionId": row.get("decisionId"),
        }))
    updated_decision = save_update(ctx, "decision", decision, status="applied", appliedAt=ctx.now,
                                   appliedRevision=updated["revision"], effectIds=[item["id"] for item in effects])
    return {"decision": updated_decision, "subject": updated, "effects": effects}


def decision_effects(ctx, data):
    decision = ctx.get("decision", data.get("id"))
    target = data.get("target", data.get("view"))
    effects = [ctx.get("notice", key) for key in decision.get("effectIds", [])]
    return {"items": [item for item in effects if target is None or item["target"] == target]}


def publication_input(ctx, receipt_id):
    """Trusted wiki adapter entry point. Call in the current write transaction."""
    receipt = ctx.get("notice", receipt_id)
    require(receipt.get("kind") == "decision-effect" and receipt["target"] == "wiki"
            and receipt["status"] == "queued", "No pending wiki effect.", 409)
    decision = ctx.get("decision", receipt["decisionId"])
    row = subject(ctx, receipt["subjectKind"], receipt["subjectId"])
    require(row["revision"] == receipt["subjectRevision"] and row.get("decisionId") == decision["id"]
            and controlling(ctx, receipt["subjectKind"], row) == decision["id"], "Wiki effect is stale.", 409)
    if decision["outcome"] == "approve":
        case = ctx.get("review", decision["reviewId"], decision["reviewRevision"])
        assessment = case["assessment"]
        require(evidence_snapshot(ctx, row) == assessment["evidence"], "Reviewed evidence changed.", 409)
        reviewed = ctx.get(receipt["subjectKind"], row["id"], decision["subjectRevision"])
        check_support(ctx, receipt["subjectKind"], reviewed, assessment)
    return {"receipt": receipt, "decision": decision, "subject": row}


def complete_publication(ctx, receipt_id, revision, error=None, *, reader_visible=None):
    """Acknowledge an operational wiki result from the trusted local adapter."""
    receipt = ctx.get("notice", receipt_id)
    require(receipt.get("kind") == "decision-effect" and receipt["target"] == "wiki",
            "Not a wiki effect.", 409)
    require(type(revision) is int and revision == receipt["revision"]
            and receipt["status"] == "queued", "Effect receipt changed.", 409)
    if error is None:
        publication_input(ctx, receipt_id)
    else:
        error = field({"error": error}, "error", 512)
    if reader_visible is not None and error is None:
        receipt = dict(receipt, readerVisibleAtApply=bool(reader_visible))
    return save_update(ctx, "notice", receipt, status="completed" if error is None else "failed",
                       attempts=receipt["attempts"] + 1, error=error)


def reconcile(ctx, data):
    decision = ctx.get("decision", data.get("id"))
    effect = ctx.get("notice", data.get("receiptId"))
    revision(effect, data)
    require(effect.get("kind") == "decision-effect" and effect["decisionId"] == decision["id"]
            and effect["target"] == "wiki" and effect["status"] == "failed",
            "Only the failed effect for this decision can be replayed.", 409)
    row = subject(ctx, decision["kind"], decision["subjectId"])
    require(row["revision"] == effect["subjectRevision"] and row.get("decisionId") == decision["id"]
            and controlling(ctx, decision["kind"], row) == decision["id"], "Effect has been superseded.", 409)
    if ctx.actor.get("kind") == "agent" and "editorialRole" in ctx.actor:
        check_protection(ctx, principal(ctx), decision["kind"], row, decision["id"])
    return save_update(ctx, "notice", effect, status="queued", reconciliationReason=field(data, "reason"))


def audit_sample(ctx, data):
    start, end = number(data, "from", 0), number(data, "to", 0)
    require(start < end, "Invalid sampling interval.")
    size = number(data, "size", 1, 200)
    seed = field(data, "seed", 128)
    kind = choice(data, "kind", SUBJECTS) if "kind" in data else None
    selection_rule = "rare-outcome-round-robin-v1"
    population = defaultdict(list)
    unknown = []
    explicit = ids(data, "decisionIds") if "decisionIds" in data else None
    require(explicit is None or explicit, "An explicit sampling population cannot be empty.")
    if explicit is None:
        decisions = (decision for _, decision in ctx.scan("decision"))
    else:
        decisions = (ctx.get("decision", key) for key in explicit)
    for decision in decisions:
        if (kind and kind != decision.get("kind")) or not start <= decision.get("recordedAt", 0) < end:
            continue
        outcome = decision.get("outcome")
        if outcome in OUTCOMES:
            population[outcome].append(decision["id"])
        else:
            unknown.append(decision["id"])
    require(unknown or population, "No decisions in the sampling interval.", 409)
    order = sorted(population, key=lambda outcome: (len(population[outcome]), outcome))
    generator = random.Random(digest([seed, ctx.domain, start, end, kind, selection_rule]))
    queues = {key: generator.sample(sorted(population[key]), len(population[key])) for key in order}
    selected = []
    for index in range(size):
        for key in order:
            if len(selected) == size:
                break
            if index < len(queues[key]):
                selected.append({"id": queues[key][index], "stratum": key,
                                 "reason": "Seeded selection with rare outcomes first."})
        if len(selected) == size or not any(index + 1 < len(queue) for queue in queues.values()):
            break
    return ctx.save("audit_sample", new_id("sample"), {
        "status": "frozen", "from": start, "to": end, "kind": kind, "seed": seed,
        "rule": selection_rule, "size": size, "stratumOrder": order,
        "population": {key: sorted(population[key]) for key in order},
        "unclassifiable": sorted(unknown), "selection": selected,
        "selectedIds": [item["id"] for item in selected], "createdAt": ctx.now,
    })


def audit_show(ctx, data):
    sample = ctx.get("audit_sample", data.get("id"))
    reviews = defaultdict(list)
    corrections = set()
    for _, observation in ctx.scan("audit_observation"):
        if observation["sampleId"] == sample["id"]:
            reviews[observation["decisionId"]].append(observation)
    for _, successor in ctx.scan("decision", status="applied"):
        predecessor = successor.get("predecessorId")
        if predecessor not in reviews:
            continue
        prior = ctx.get("decision", predecessor)
        if successor["outcome"] != prior["outcome"] and any(
                item["reviewId"] == successor["reviewId"] and item["reviewRevision"] == successor["reviewRevision"]
                for item in reviews[predecessor]):
            corrections.add(predecessor)
    counts, disagreements, corrections_by_stratum = Counter(), Counter(), Counter()
    by_role = Counter()
    gaps = []
    for item in sample["selection"]:
        key, stratum = item["id"], item["stratum"]
        if not reviews[key]:
            gaps.append(key)
            continue
        counts[stratum] += 1
        corrections_by_stratum[stratum] += key in corrections
        first = min(reviews[key], key=lambda item: (item["at"], item["reviewId"], item["reviewRevision"]))
        if first["recommendation"] != stratum:
            disagreements[stratum] += 1
            by_role[first["actorKind"]] += 1
    population = sample["population"]
    completed = sum(counts.values())
    rate = None
    if population and all(counts[key] for key in population) and not sample["unclassifiable"]:
        rate = (sum(len(ids_) * corrections_by_stratum[key] / counts[key] for key, ids_ in population.items())
                / sum(map(len, population.values())))
    return {"sample": sample, "coverage": dict(Counter(item["stratum"] for item in sample["selection"])),
            "completed": completed, "completedByStratum": dict(counts),
            "disagreementsByStratum": dict(disagreements), "disagreementsByActorKind": dict(by_role),
            "corrections": len(corrections), "unresolved": gaps,
            "correctionRate": len(corrections) / completed if completed else None,
            "populationCorrectionRate": rate, "elapsedSeconds": ctx.now - sample["createdAt"]}


def batch_preview(ctx, data):
    actor = principal(ctx)
    authorize(ctx, "D19")
    candidates = object_list(data, "items", 50)
    require(candidates, "At least one explicit decision item is required.")
    rule = choice(data, "rule", ("independent-items-v1",))
    limit = number(data, "limit", 1, 50)
    require(len(candidates) <= limit, "Batch exceeds the requested limit.")
    seen = set()
    eligible, excluded = [], []
    for candidate in candidates:
        spec = preview_spec(candidate)
        kind, key = spec["kind"], spec["subjectId"]
        require((kind, key) not in seen, "Duplicate batch subject.")
        seen.add((kind, key))
        try:
            row = subject(ctx, kind, key)
            predecessor = controlling(ctx, kind, row)
            authorize(ctx, "D12" if predecessor else "D07")
            case = review_for_decision(ctx, actor, kind, row, spec, predecessor)
        except Problem as exc:
            if exc.status not in (403, 404, 409):
                raise
            excluded.append({**spec, "reason": str(exc)})
            continue
        eligible.append({**spec, "authority": actor, "predecessorId": predecessor,
                         "expiresAt": case["assignment"]["expiresAt"]})
    frozen = {"authority": actor, "rule": rule, "limit": limit, "eligible": eligible, "excluded": excluded,
              "createdAt": ctx.now}
    key = scoped_key("batch", ctx, digest(frozen))
    return ctx.get("decision_batch", key, optional=True) or ctx.save(
        "decision_batch", key, {**frozen, "digest": digest(frozen), "status": "previewed"})


def batch_record(ctx, data):
    batch = ctx.get("decision_batch", data.get("batchId"))
    require(batch["authority"] == principal(ctx), "Batch preview authority changed.", 403)
    require(batch["digest"] == data.get("digest"), "Batch digest changed.", 409)
    selected = object_list(data, "items", batch["limit"])
    require(selected, "At least one decision item must be selected.")
    frozen = {(item["kind"], item["subjectId"]): item for item in batch["eligible"]}
    requests = {}
    for item in selected:
        key = (choice(item, "kind", SUBJECTS), identifier(item.get("subjectId")))
        require(key in frozen and key not in requests, "Batch item is duplicate or outside the preview.")
        requests[key] = {"reason": field(item, "reason")}
    binding = digest([[*key, value] for key, value in sorted(requests.items())])
    if batch["status"] == "recorded":
        require(binding == batch["requestBinding"], "Batch has already been recorded.", 409)
        return ctx.get("job", batch["jobId"])
    receipts = []
    for key, request in requests.items():
        ctx.db.execute("SAVEPOINT adjudication_item")
        try:
            decision = record(ctx, request, frozen=frozen[key])
        except Problem as exc:
            ctx.db.execute("ROLLBACK TO adjudication_item")
            ctx.db.execute("RELEASE adjudication_item")
            if exc.status not in (403, 404, 409):
                raise
            receipts.append({"kind": key[0], "subjectId": key[1],
                             "status": "refused", "reason": str(exc)})
        else:
            ctx.db.execute("RELEASE adjudication_item")
            receipts.append({"kind": key[0], "subjectId": key[1],
                             "status": "recorded", "decisionId": decision["id"]})
    job = ctx.save("job", new_id("job"), {
        "kind": "decision-batch", "status": "completed", "checkpoint": {"batchId": batch["id"]},
        "attempts": 1, "result": {"items": receipts},
    })
    save_update(ctx, "decision_batch", batch, status="recorded", requestBinding=binding, jobId=job["id"])
    return job


ACTIONS = {
    "D01": review_list, "D02": review_claim, "D03": review_show, "D04": review_assess,
    "D05": review_release, "D06": preview, "D07": record, "D08": decision_list,
    "D09": decision_show, "D10": challenge, "D11": reopen, "D12": record,
    "D13": apply_decision, "D14": decision_effects, "D15": reconcile, "D16": audit_sample,
    "D17": audit_show, "D18": batch_preview, "D19": batch_record,
}


def handle(ctx, data):
    require(ctx.op in ACTIONS, "Unknown decision operation.", 404)
    require(isinstance(data, dict), "A JSON object is required.")
    authorize(ctx, ctx.op)
    return ACTIONS[ctx.op](ctx, data)

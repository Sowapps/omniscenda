"""Private acquisition provenance over the authoritative intake records."""
import json

from v1_core import Problem, identifier, require
from v1_drafts import proposal, require_author, require_editable, revision
from v1_programmes import check_result_evidence, result_proposal_key
from v1_requests import applied_decisions


LINK_FIELDS = ("proposalId", "proposalRevision", "resultId", "resultRevision", "claimId")


def permits(ctx, *actions):
    return ctx.admin or set(actions).issubset(ctx.actor["actions"])


def result_access(ctx, result_id):
    require(permits(ctx, "A11", "A13"), "Result reading and proposal grants required.", 403)
    result = ctx.get("result", result_id)
    check_result_evidence(ctx, result)
    return result


def link_result(ctx, data):
    draft = proposal(ctx, data, mutation=True)
    require_editable(draft)
    result = result_access(ctx, data["resultId"])
    require(result["revision"] == revision(data["resultRevision"]), "Result revision conflict.", 409)
    require(result["status"] == "approved" and result.get("decisionId"),
            "A current approved result is required.", 409)
    claim_id = identifier(data["claimId"])
    claim = next((claim for claim in result["claims"] if claim["id"] == claim_id), None)
    require(claim is not None and claim in draft["claims"], "The draft must contain the selected finding.", 409)
    key = result_proposal_key(result, claim)
    binding = dict(proposalId=draft["id"], proposalRevision=draft["revision"],
                   resultId=result["id"], resultRevision=result["revision"], claimId=claim_id)
    prior = ctx.get("resultProposal", key, optional=True)
    if prior:
        require(all(prior.get(name, 2 if name == "proposalRevision" else None) == value
                    for name, value in binding.items()),
                "This finding already has a proposal binding.", 409)
    else:
        ctx.save("resultProposal", key, binding)
    return binding


def remember(ctx, key, binding, result):
    if ctx.op == "P03":
        # Reconstruct the original response from history without retaining an extra draft copy.
        reference = {"proposalId": result["id"], "proposalRevision": result["revision"],
                     "duplicateHints": result["duplicateHints"]}
    else:
        reference = result
    ctx.save("originReplay", key, {"binding": binding, "reference": reference})


def replay(ctx, receipt, data):
    reference = receipt["reference"]
    if ctx.op == "P03":
        require_author(ctx)
        proposal(ctx, {"id": reference["proposalId"]})
        draft = ctx.get("proposal", reference["proposalId"], reference["proposalRevision"])
        return dict(draft, duplicateHints=reference["duplicateHints"])
    require_author(ctx)
    proposal(ctx, data)
    result_access(ctx, reference["resultId"])
    check_result_evidence(ctx, ctx.get("result", reference["resultId"], reference["resultRevision"]))
    return reference


def result_origin(ctx, draft, link):
    result = ctx.get("result", link["resultId"], optional=True)
    recorded = ctx.get("result", link["resultId"], link["resultRevision"], optional=True)
    if not result or not recorded:
        return None
    try:
        check_result_evidence(ctx, result)
        if recorded["revision"] != result["revision"]:
            check_result_evidence(ctx, recorded)
    except Problem as error:
        if error.status in (404, 409):
            return None
        raise
    # A13 originally wrote the acquisition field as revision two, with no revision on the link.
    bound = link.get("proposalRevision", 2)
    original = ctx.get("proposal", draft["id"], bound, optional=True)
    if not original or ("proposalRevision" not in link and original.get("acquisition") != result["id"]):
        return None
    claim = next((item for item in recorded["claims"] if item["id"] == link["claimId"]), None)
    if claim is None or claim not in original["claims"]:
        return None
    origin = {**{name: link[name] for name in LINK_FIELDS if name != "proposalRevision"},
              "proposalRevision": bound, "resultDecisionId": recorded.get("decisionId")}
    if recorded.get("jobId"):
        origin.update(channel="programme", jobId=recorded["jobId"], attemptId=recorded["attemptId"])
        if permits(ctx, "A09"):
            job = ctx.get("job", recorded["jobId"], optional=True)
            if job and job.get("kind") == "acquisition":
                origin.update(planId=job["planId"], planRevision=job["planRevision"])
    elif recorded.get("importId"):
        origin.update(channel="import", stageId=recorded["importId"], itemKey=recorded["itemKey"])
        if permits(ctx, "A15"):
            stage = ctx.get("job", recorded["importId"], optional=True)
            if stage and stage.get("kind") == "import":
                origin.update(packageId=stage["binding"]["packageId"],
                              packageRevision=stage["binding"]["packageRevision"])
    else:
        origin.update(channel="incidental-result")
    origin["appliedDecisions"] = applied_decisions(
        ctx, origin, accepts=lambda row, _: claim in row["claims"])
    return origin


def request_origins(ctx, draft):
    if not permits(ctx, "A21", "A23"):
        return
    discoveries = {}
    if permits(ctx, "L01"):
        for _, conversion in ctx.scan("discovery_need", owner=None if ctx.admin else ctx.user):
            result = conversion["result"]
            source = ctx.get("proposal", result["proposalId"], optional=True)
            if source and (ctx.admin or source["owner"] == ctx.user):
                discoveries[result["requestId"]] = {
                    "sourceProposalId": source["id"], "sourceProposalRevision": conversion["proposalRevision"],
                    "findingId": result["findingId"],
                }
    for _, request in ctx.scan("request"):
        for _, link in sorted(request.get("intakeOrigins", {}).items()):
            if link["proposalId"] != draft["id"]:
                continue
            origin = {name: link[name] for name in (
                "proposalId", "proposalRevision", "requestRevision", "assessmentId", "partId", "targetId")}
            origin.update(channel="request", requestId=request["id"], appliedDecisions=applied_decisions(ctx, link))
            yield origin
            discovery = discoveries.get(request["id"])
            # L03 creates revision one. A22 can replace the whole need under the same ID.
            if discovery and link["requestRevision"] == 1:
                yield dict(origin, **discovery, channel="discovery")


def article_corrections(ctx, draft):
    binding = ctx.get("articleBinding", draft["id"], optional=True)
    if not binding:
        return []
    history = ctx.db.execute(
        "SELECT content FROM history WHERE kind='article' AND id=? ORDER BY revision",
        (binding["article"],),
    )
    corrections = []
    published = False
    for (content,) in history:
        row = json.loads(content)
        if row["domain"] != ctx.domain:
            continue
        if row["proposal"] == draft["id"]:
            published = True
            continue
        if not published:
            continue
        proposal_row = ctx.get("proposal", row["proposal"], row["proposalRevision"], optional=True)
        if not proposal_row or proposal_row["type"] != "correction":
            continue
        link = {"proposalId": row["proposal"], "proposalRevision": row["proposalRevision"] - 1}
        decisions = applied_decisions(ctx, link, accepts=lambda _, applied: applied == row["proposalRevision"])
        if decisions and decisions[0]["id"] == row["decision"]:
            corrections.append(dict(articleId=row["id"], articleRevision=row["revision"],
                                    proposalId=row["proposal"], decision=decisions[0]))
    return corrections


def show(ctx, data):
    require(permits(ctx, "P05", "D09"), "Proposal and decision-reading grants required.", 403)
    draft = proposal(ctx, data)
    require(draft["revision"] == revision(data["revision"]), "Proposal revision conflict.", 409)
    ref = {"proposalId": draft["id"], "proposalRevision": 1}
    decisions = applied_decisions(ctx, ref, accepts=lambda *_: True)
    operations = ctx.db.execute(
        "SELECT operation FROM history WHERE kind='proposal' AND id=? AND revision=1", (draft["id"],)
    ).fetchone()
    origins = []
    if operations and operations[0] in ("P01", "P03"):
        origins.append(dict(ref, channel="contribution", operation=operations[0], appliedDecisions=decisions))
    if permits(ctx, "A11"):
        for _, link in ctx.scan("resultProposal"):
            if link["proposalId"] == draft["id"]:
                origin = result_origin(ctx, draft, link)
                if origin:
                    origins.append(origin)
    origins.extend(request_origins(ctx, draft))
    return {"proposalId": draft["id"], "proposalRevision": draft["revision"], "origins": origins,
            "appliedDecisions": decisions, "articleCorrections": article_corrections(ctx, draft)}

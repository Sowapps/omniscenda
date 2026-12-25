"""One local, scoped acquisition attempt. Never store source bytes in the application journal."""
import hashlib
import os
import re
import stat
from datetime import datetime

from v1_runner import MAX_SOURCES
from v1_accounts import _effective_grants
from storage_path import storage_path
from v1_core import digest, identifier, require
from v1_drafts import evidence_right
from v1_lineage import current_profile, now_utc, requests_evidence
from v1_roles import check_retirement
from v1_programmes import CAMPAIGN_ROLES, campaign_plan
import v1_workers as workers

# Every cited fragment of one work together. An author can cite up to 60,000 bytes of it.
PASSAGE_BYTES = 65536


def passage(ctx, item):
    folder = storage_path(ctx.home / "passages")
    require(folder.is_dir() and folder.stat().st_uid == os.geteuid()
            and not folder.stat().st_mode & 0o077, "Private passage store unavailable.", 409)
    key = item["digest"]
    require(re.fullmatch(r"[a-f0-9]{64}", key), "Invalid passage reference.")
    try:
        fd = os.open(folder / key, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(fd)
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == os.geteuid()
                    and not info.st_mode & 0o077 and 0 < info.st_size <= PASSAGE_BYTES, "Invalid passage.", 409)
            raw = stream.read(PASSAGE_BYTES + 1)
            require(hashlib.sha256(raw).hexdigest() == key, "Passage digest changed.", 409)
            return raw.decode("utf-8")
    except (OSError, UnicodeError):
        require(False, "Passage unavailable.", 409)


def commissioning(ctx, job):
    require(ctx.actor["kind"] == "service" and job["kind"] == "acquisition", "Worker service required.", 403)
    required = {"A08","A10","A27","W06","W07","W08","W09","W10"}
    actions = set(ctx.actor["actions"])
    require(required <= actions, "Runner grants unavailable.", 403)
    plan = workers.checked_plan(ctx, job)
    mode = plan.get("execution")
    require(mode in ("synthetic","fixture","codex"), "No runner commissioned.", 409)
    attempt = job["attempts"][-1]
    if campaign_plan(plan) and job["status"] == "running":
        assigned = job["roleRun"]["attempts"].get(attempt["id"], {}).get("actors", {})
        require(all(role in assigned for role in CAMPAIGN_ROLES), "Incomplete role assignment.", 403)
    lease = workers.worker_access(ctx, job, ctx.actor, attempt.get("hostId", "local"))
    expiry = lease["leaseExpiresAt"]
    hold = workers.reservation_for(ctx, job, attempt)
    expiry = min(expiry, hold["expiresAt"], ctx.actor.get("expires") or expiry,
                 attempt.get("leaseExpiresAt") or expiry)
    unit = ctx.get("capacity", job["provider"], global_scope=True)["unit"]
    chosen = job["roleRun"]["roles"]["author"]
    for role, frozen in job["roleRun"]["roles"].items():
        check_retirement(ctx, role, frozen)
    settings = chosen["settings"]
    if mode == "codex":
        require(job["provider"] == settings["provider"] and unit == "requests" and "A18" in actions
                and "G04" in actions and settings["token_budget"] is None and plan.get("sourcePolicy")
                and chosen["revision"] > 0, "Live execution requires a metered provider and explicit policy.", 403)
    else:
        require(job["provider"] == "synthetic" and unit == "requests", "Synthetic provider required.", 403)
    grants = list(_effective_grants(ctx, ctx.user))
    for action in required | ({"A18", "G04"} if mode == "codex" else set()):
        limit = max((min(rule["expires"], rule.get("revokedAt") or rule["expires"])
                     for rule in grants if action in rule["actions"]), default=0)
        expiry = min(expiry, limit)
    require(expiry > ctx.now, "Worker authority expired.", 403)
    sources = []
    for key in plan["sources"]:
        item = ctx.get("evidence", key)
        require(item["custody"] == "retained" and all(evidence_right(item, use, ctx.now)
                for use in ("cite","retain")), "Evidence unavailable.", 403)
        for use in ("cite","retain"):
            expiry = min(expiry, item.get("expires",{}).get(use) or expiry)
        upstream = item["upstream"]
        require(len(upstream) <= 1, "Select a single upstream edition per commissioned passage.", 409)
        ref = {"evidenceId":key,"edition":item["edition"],"revision":item["revision"],
               "upstreamId":upstream[0] if upstream else key}
        profile = current_profile(ctx, item["source"], item["edition"])
        if profile or mode == "codex":
            scope = {"domain":ctx.domain,"kind":"plan","subjectId":plan["id"]}
            for use in ("read","reference","store") + (("model",) if mode == "codex" else ()):
                at = now_utc(ctx)
                require(profile and requests_evidence.source_use(item,profile,use,scope,now=at)["verdict"]=="allowed",
                        "Edition use unavailable.", 403)
                # Never join two grants across a later gap in authorization.
                ends = [int(datetime.fromisoformat(rule["expires"]).timestamp()) if "expires" in rule else expiry
                        for rule in profile["grants"] if rule["use"] == use
                        and requests_evidence.source_use(item, dict(profile, grants=[rule]), use, scope,
                                                         now=at)["verdict"] == "allowed"]
                expiry = min(expiry, max(ends))
        sources.append(ref)
    require(1 <= len(sources) <= MAX_SOURCES, "Passage batch outside allowed size.")
    return {"job":job, "topic":plan["topic"], "scope":plan["scope"], "mode":mode, "worker":ctx.user,
            "reservation":dict(hold, unit=unit, expiresAt=expiry), "actions":sorted(actions & (required|{"A18","G04"})),
            "settings":{"roleRevisions":job.get("roleRevisions"), "model":settings["model"],
                        "effort":settings["effort"], "seconds":min(285 if plan.get("sourcePolicy") == "study" else 120,
                                                               settings["dispatch_seconds"]),
                        "instructions":chosen["guide"]["instructions"]},
            "sources":sources,"accessBasis":sources[0]["evidenceId"],"edition":sources[0]["edition"]}


def authorized(ctx, job, mandate, ref):
    require(ref in mandate["sources"], "Source revision is outside the mandate.", 403)
    item = ctx.get("evidence", ref["evidenceId"])
    policy = current_profile(ctx,item["source"],item["edition"])
    if mandate["mode"] == "codex":
        attempt = job["attempts"][-1]
        workers.check_retrieval(workers.scoped(ctx,"A27"), {
            "id":job["id"], "revision":job["revision"], "attemptId":attempt["id"],
            "hostId":attempt["hostId"],"evidenceId":item["id"],"evidenceRevision":ref["revision"],
            "edition":ref["edition"],"upstreamId":ref["upstreamId"]},
            lambda _ctx, binding: bool(policy and binding["evidenceId"] == ref["evidenceId"]
                                       and "W07" in ctx.actor["actions"]))
    return dict(ref, grantId="grant-"+digest([ref,policy and policy["revision"],job["id"]]))


def verify_submission(ctx, job, data):
    mandate = commissioning(ctx, job)
    refs = [authorized(ctx,job,mandate,ref) for ref in mandate["sources"]]
    state = ctx.get("runner_gate", job["attempts"][-1]["id"])
    require(state["revisionAtCheck"] == job["revision"] and state["references"] == refs
            and data["edition"] == mandate["edition"] and data["accessBasis"] == mandate["accessBasis"]
            and state["until"] > ctx.now, "Source or lease changed before submission.", 409)
    require(all(set(claim["evidence"]) <= {ref["evidenceId"] for ref in refs}
                for claim in data.get("claims", [])), "Uncommissioned evidence.", 403)
    return refs


def handle(ctx, data):
    job = ctx.get("job",data.get("id"))
    require(ctx.actor["kind"] == "service" and job.get("kind") == "acquisition", "Worker required.", 403)
    attempt = job["attempts"][-1]
    if ctx.op == "W06":
        require(job["status"] == "queued", "Job is not queued.", 409)
        return commissioning(ctx, job)
    binding = {key:data[key] for key in ("id","revision","attemptId","generation")}
    generation = identifier(binding["generation"])
    require(attempt["id"] == data["attemptId"] and attempt.get("hostId") == generation
            and attempt.get("worker") == ctx.user and attempt.get("controller") == ctx.actor["controller"],
            "Wrong execution.", 403)
    if ctx.op == "W10":
        report = data["report"]
        result_id = (job.get("result") or {}).get("resultId")
        require(report.get("generation") == generation and report.get("attemptId") == attempt["id"]
                and report.get("jobId") == job["id"]
                and (report.get("resultId") == result_id
                     or report.get("status") == "reconcile" and "resultId" not in report),
                "Report does not match the attempt.",409)
        allowed = {"status","phase","settlement","code","actual","overrun","resultId"}
        values = {key:report[key] for key in allowed if key in report}
        require(all(value is None or type(value) is int or isinstance(value,str) and len(value)<=128
                    for value in values.values()), "Invalid outcome.")
        ctx.save("runner_report", attempt["id"], dict(
            values, jobId=job["id"], jobStatus=job["status"], worker=ctx.user,
            authorReport="G04" in ctx.actor["actions"]))
        return dict(binding,accepted=True)
    require(job["revision"] == data["revision"], "Stale job revision.",409)
    workers.active_lease(ctx,job,attempt,generation)
    mandate = commissioning(ctx, job)
    until = min(attempt["leaseExpiresAt"],mandate["reservation"]["expiresAt"])
    if ctx.op=="W09":
        pulse = ctx.get("runner_pulse",attempt["id"],optional=True)
        require(data["phase"] in ("retrieving","executing","reporting"), "Invalid phase.")
        ctx.save("runner_pulse",attempt["id"],{"phase":data["phase"],"jobId":job["id"]},
                 pulse["revision"] if pulse else 0)
        return dict(binding,accepted=True,observation=identifier(data["observation"]))
    if ctx.op=="W07":
        uses = ["retrieve","cite"] + (["model"] if mandate["mode"]=="codex" else [])
        require(uses == data["uses"], "Unexpected source use.",403)
        ref = authorized(ctx,job,mandate,data["source"])
        item = ctx.get("evidence",ref["evidenceId"])
        return dict(binding,authorized=True,validUntil=until,uses=uses,grantId=ref["grantId"],
                    source=dict(data["source"],text=passage(ctx,item)))
    refs = [authorized(ctx,job,mandate,ref) for ref in mandate["sources"]]
    require(refs == data["sources"] and data["phase"] in ("execute","report"), "Stale source set.",409)
    if data["phase"]=="report":
        ctx.save("runner_gate",attempt["id"],{"references":refs,"revisionAtCheck":job["revision"],"until":until})
    return dict(binding,authorized=True,phase=data["phase"],sources=refs,validUntil=until)

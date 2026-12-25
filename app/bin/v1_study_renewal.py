"""Extend the original grants of an owner-approved dedicated study."""
from contextlib import closing
import json
import os
import sqlite3
import time

from storage_path import instance_path, storage_path
import v1_accounts as accounts
from v1_api import fingerprint, identity
from v1_campaign import LocalAPI, REQUIRED, check_actors, check_subject
from v1_core import Context, Problem, canonical, connect, digest, identifier, require
from v1_investigation import Investigation, ceiling, read_private, study_path
from v1_workers import effect_state, reservation_for


GRANT_EXTRAS = dict(author={"A01", "A02", "A11", "A13", "P10"}, reviewer={"D01", "D03", "P11"},
                    validator=set(), verifier={"P14", "S02", "P11", "S01"}, worker=set())
MAX_EXTENSION = 6 * 3600
RENEWAL_NOTICE = 3600
HEAD = "study-renewal-head"
OPERATION = "study:renew"


def receipt(ctx, token, binding):
    row = ctx.db.execute("SELECT binding,result FROM receipts WHERE actor='founder' AND token=?",
                         (token,)).fetchone()
    if row is None:
        return None
    require(row["binding"] == binding, "Conflicting study receipt.", 409)
    return json.loads(row["result"])


def preparation_receipt(ctx, op, **data):
    """Prove an original preparation write from its exact transport receipt."""
    token = "campaign-" + digest([op, dict(data, domain="general")])
    result = receipt(ctx, token, digest([op, "general", data]))
    require(isinstance(result, dict), "Original study preparation receipt unavailable.", 409)
    return result


def history(ctx, kind, row, op):
    entry = ctx.db.execute(
        "SELECT actor,operation,changed,content FROM history WHERE kind=? AND id=? AND revision=?",
        (kind, row["id"], row["revision"]),
    ).fetchone()
    require(entry is not None and tuple(entry) == ("founder", op, row["updated"], canonical(row)),
            "Original study history disagrees with its receipt.", 409)


def preparation(ctx, marker):
    actors, credentials, grants = {}, {}, {}
    for role, extra in GRANT_EXTRAS.items():
        key = LocalAPI(ctx.home, ctx.home / "keys" / (role + ".key")).key
        proof = fingerprint(key)
        options = (dict(kind="agent", editorialRole=role) if role != "worker" else
                   dict(kind="service", controller=actors["author"]["id"]))
        ref = "study-" + role
        registered = preparation_receipt(ctx, "O03", identityRef=ref, fingerprint=proof, **options)
        principal = registered["id"]
        row = ctx.get("actor", principal, global_scope=True)
        details = dict(kind=options["kind"], identityRef=ref, controller=options.get("controller", principal),
                       expires=None, suspensions={})
        details.update({"programmeWorker": True} if role == "worker" else {"editorialRole": role})
        require(row == dict(details, id=principal, revision=1, domain="general", owner="founder",
                            updated=row["updated"])
                and registered == accounts._public_actor(ctx, row, "general"),
                "Original study account was changed.", 409)
        history(ctx, "actor", row, "O03")
        credential = ctx.get("accountKey", proof, global_scope=True)
        require(credential == dict(id=proof, revision=1, domain="general", owner="founder",
                                   updated=row["updated"], principal=principal),
                "Original study credential was changed.", 409)
        history(ctx, "accountKey", credential, "O03")
        actions = sorted(REQUIRED.get(role, set()) | extra)
        require(set(actions) <= accounts._delegable_operations(row),
                "Original study actions are no longer delegable.", 409)
        grant = preparation_receipt(ctx, "O07", principal=principal, actions=actions,
                                    ceiling=100, expires=marker["expires"]).copy()
        issued = grant.get("issuedAt")
        require(type(issued) is int and marker["expires"] - MAX_EXTENSION <= issued < marker["expires"]
                and issued <= ctx.now and grant == dict(
                    id=grant["id"], revision=1, domain="general", owner="founder", updated=issued,
                    authority="founder", principal=principal, actions=actions, ceiling=100,
                    expires=marker["expires"], issuedAt=issued, status="active"),
                "Original delegation disagrees with its receipt.", 409)
        del grant["status"]
        history(ctx, "grant", grant, "O07")
        actors[role], credentials[role], grants[role] = row, credential, grant

    for kind, original in (("actor", actors), ("accountKey", credentials), ("grant", grants)):
        live = {row["id"] for _, row in ctx.scan(kind, global_scope=True)}
        require(live == {row["id"] for row in original.values()} and len(live) == len(GRANT_EXTRAS),
                "Study installation has different accounts or grants.", 409)

    policy = preparation_receipt(ctx, "O11", id="study", revision=0, reason="One approved research commission",
                                 rules=[dict(id="acquire", match={"kind": "acquisition"}, outcome="allow")])
    live = ctx.get("policy", "study")
    require(live == policy["policy"] and live["revision"] == 1, "Study policy was changed.", 409)
    history(ctx, "policy", live, "O11")
    for role in ("author", "reviewer", "validator"):
        row = ctx.get("role_settings", role, global_scope=True)
        require(marker["roles"].get(role) == row["revision"] == 1, "Study role settings were changed.", 409)
        result = preparation_receipt(ctx, "G03", id=role, revision=0, comparisonDigest=row["comparisonDigest"],
                                     reason="Pinned research role")
        require(result["role"] == row, "Study role settings disagree with their receipt.", 409)
        history(ctx, "role_settings", row, "G03")
    return actors, grants


def renewal_head(ctx, marker):
    head = receipt(ctx, HEAD, digest(marker))
    if head is not None:
        require(isinstance(head, dict) and isinstance(head.get("grants"), dict)
                and len(head["grants"]) == len(GRANT_EXTRAS), "Incomplete renewal receipt.", 409)
        for key, proof in head["grants"].items():
            row = ctx.get("grant", key)
            require(digest(row) == proof and row["expires"] == head["expires"]
                    and "revokedAt" not in row, "Renewed delegation was changed or revoked.", 409)
            history(ctx, "grant", row, OPERATION)
    return head


def grant_expiry(ctx, marker):
    head = renewal_head(ctx, marker)
    return marker["expires"] if head is None else head["expires"]


def check_settled(ctx, study):
    total = ceiling(study.state)
    require(type(total) is int and study.identity["limit"] <= total <= 1000
            and len(study.state["turns"]) <= total, "Study limits disagree with its recorded work.", 409)
    state = study.state
    ledger = state.get("editorial", {})
    audit = state["phase"] == "published"
    if audit:
        from v1_agent_research import verified
        from v1_editorial import approvals, manuscript, signature
        require(total == 1 and not study.identity["target"]["revision"]
                and ledger.get("existing") and ledger.get("status") in ("pending", "in-progress", "approved")
                and ledger.get("base") == state.get("outcome") and state.get("agentReceipt")
                and verified(study) and ledger["initial"] == signature(state),
                "Only a pending audit of the original creation can resume.", 409)
        if ledger["status"] == "approved":
            approvals(state, manuscript(state))
    require(all(t["status"] == "done" or (step.get("sent") is False
                and not t.get("usage", {}).get("requests"))
                for step in ledger.get("steps", []) for t in step["turns"]),
            "Reconcile interrupted editorial work first.", 409)
    require((audit or state["phase"] in ("research", "review", "held", "routed"))
            and all(turn["status"] in ("done", "failed") for turn in study.state["turns"]),
            "Finish or reconcile the original study work first.", 409)
    seen = set()
    for _, job in ctx.scan("job", global_scope=True):
        require(job.get("kind") == "acquisition" and job["domain"] == "general" and job.get("attempts")
                and job["status"] not in ("queued", "running"), "Unsettled study job.", 409)
        for attempt in job["attempts"]:
            charge = reservation_for(ctx, job, attempt)
            require(charge["status"] == "settled" and type(charge["actual"]) is int
                    and 0 <= charge["actual"] <= charge["amount"]
                    and effect_state(attempt) in ("applied", "none"), "Unsettled study usage or effect.", 409)
            seen.add(charge["id"])
    require(seen == {row["id"] for _, row in ctx.scan("capacityReservation", global_scope=True)},
            "Unbound study reservation.", 409)


def check_subject_authority(ctx, actors, commission, study):
    def role_context(role):
        return Context(ctx.db, ctx.home, accounts._identity(actors[role]), "O01", now=ctx.now)

    team = check_actors({role: accounts.authorize(role_context(role)) for role in REQUIRED})
    author = role_context("author")
    author.actor = team["author"]
    author.public = os.getenv("OS_READER_MODE", "public") == "public"
    if study.state["phase"] == "published":
        from v1_editorial import verify_article
        return verify_article(author, study.state, renewing=True)
    target = commission["target"]
    check_subject(author, dict(topic=commission["title"], enrich=target if target["revision"] else None))


def decision_for(home, commission, reference):
    folder = storage_path(home / "renewals")
    path = storage_path(folder / (reference + ".json"))
    require(path.is_file() and folder.stat().st_uid == os.geteuid()
            and not folder.stat().st_mode & 0o077, "Private owner renewal decision required.", 403)
    decision = read_private(path)
    require(isinstance(decision, dict)
            and decision.keys() == {"home", "commission", "approvedAt", "previousExpires", "expires"}
            and decision["home"] == str(home) and canonical(decision["commission"]) == canonical(commission)
            and all(type(decision[key]) is int for key in ("approvedAt", "previousExpires", "expires")),
            "Renewal decision does not match this installation and commission.", 409)
    return decision


def apply_renewal(ctx, study, commission, marker, reference, decision):
    actors, originals = preparation(ctx, marker)
    head = renewal_head(ctx, marker)
    current = {row["id"]: ctx.get("grant", row["id"]) for row in originals.values()}
    if head is None:
        require(current == {row["id"]: row for row in originals.values()},
                "Original delegation was changed or revoked.", 409)
    else:
        require(set(head["grants"]) == set(current), "Renewal grant identities differ.", 409)

    token = "study-renewal-" + digest(reference)
    binding = digest(decision)
    previous = receipt(ctx, token, binding)
    if previous is not None:
        require(previous == head and previous["reference"] == reference,
                "This study renewal was superseded.", 409)
        return previous

    expires = decision["expires"]
    approved = decision["approvedAt"]
    prior = marker["expires"] if head is None else head["expires"]
    require(decision["previousExpires"] == prior, "Stale study renewal decision.", 409)
    require(prior - RENEWAL_NOTICE <= approved <= ctx.now and max(prior, ctx.now) < expires <= approved + MAX_EXTENSION,
            "Renewal requires a near or expired deadline and a bounded future expiry.", 409)
    check_settled(ctx, study)
    grants = {}
    for key, row in current.items():
        # A gap between grants stays expired. A continuous renewal keeps its original start.
        issued = ctx.now if prior < ctx.now else row["issuedAt"]
        updated = ctx.save("grant", key, dict(row, issuedAt=issued, expires=expires), row["revision"])
        grants[key] = digest(updated)
    check_subject_authority(ctx, actors, commission, study)
    require(int(time.time()) < expires, "Renewal decision expired during verification.", 409)
    result = dict(reference=reference, authority=ctx.user, approvedAt=approved, previousExpires=prior,
                  expires=expires, recordedAt=ctx.now, grants=grants)
    ctx.db.execute("INSERT INTO receipts VALUES(?,?,?,?)", (ctx.user, token, binding, canonical(result)))
    ctx.db.execute("INSERT OR REPLACE INTO receipts VALUES(?,?,?,?)",
                   (ctx.user, HEAD, digest(marker), canonical(result)))
    return result


def renew(home, commission, reference):
    """Apply one private, absolute owner decision. Return a local receipt summary."""
    home = instance_path(home)
    reference = identifier(reference)
    decision = decision_for(home, commission, reference)
    marker = read_private(home / "commission.json")
    require(isinstance(marker, dict) and canonical(marker.get("commission")) == canonical(commission)
            and type(marker.get("expires")) is int and isinstance(marker.get("roles"), dict),
            "Original commission record differs.", 409)
    require(study_path(home, "general", commission["target"]).is_file(), "Completed study preparation required.", 409)
    founder = LocalAPI(home, home / "keys" / "founder.key")
    try:
        # Match the dispatch lock order. SQLite serializes revocations and commits every grant
        # and both receipts together, including when a successful reply is lost.
        with Investigation(home, **commission) as study, closing(connect(home, initialize=False)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            now = int(time.time())
            actor, _ = identity(db, {"home": str(home), "key": founder.key}, now)
            require(actor.get("founder") is True and actor["id"] == "founder", "Study owner required.", 403)
            require(decision_for(home, commission, reference) == decision,
                    "Renewal decision changed while waiting.", 409)
            ctx = Context(db, home, actor, OPERATION, now=now)
            result = apply_renewal(ctx, study, commission, marker, reference, decision)
    except BlockingIOError as error:
        raise Problem(409, "Study dispatch is busy.") from error
    except sqlite3.Error as error:
        raise Problem(503, "Study renewal store unavailable. Retry with the same decision.") from error
    except (KeyError, TypeError) as error:
        raise Problem(409, "Incomplete study renewal evidence.") from error
    return {key: result[key] for key in ("reference", "authority", "previousExpires", "expires", "recordedAt")}

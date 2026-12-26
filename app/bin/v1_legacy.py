"""Bind editorial effects to a released PHP article without writing the PHP store."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess

from v1_core import Problem, canonical, digest, identifier, installed_reading, require


KIND = "legacyArticle"
TYPES = ("correction", "withdrawal")
MAX_REVISION = 2**63 - 1
ENRICHMENT_OVERLAY = "Enrichment requires an article without an existing legacy overlay."


def read_origin(ctx, key):
    """Use the legacy-only reader projection. The subprocess never enters SQLite."""
    def read(seconds):
        output = subprocess.run(
            ["php", str(Path(__file__).with_name("legacy.php"))],
            input=canonical({"id": key}), text=True, capture_output=True,
            env={"OS_PRIVATE_HOME": str(ctx.home), "PATH": os.environ.get("PATH", "/usr/bin:/bin")},
            timeout=seconds, check=True,
        )
        envelope = json.loads(output.stdout)
        if envelope.get("status") == 503:
            raise ValueError("Unavailable reading.")
        return envelope
    try:
        envelope = installed_reading(read)
        origin = envelope.get("origin")
        if (envelope.get("status") == 200 and isinstance(origin, dict) and origin.get("id") == key
                and "protectedReason" in origin
                and (origin["protectedReason"] is None or isinstance(origin["protectedReason"], str))):
            return origin
        if envelope.get("status") in (404, 409):
            raise Problem(envelope["status"], "Legacy article unavailable.")
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError):
        pass
    raise Problem(503, "Legacy catalogue unavailable.")


def binding(ctx, row):
    record = ctx.get("articleBinding", row["id"], optional=True) if row.get("id") else None
    return record if record and record.get("legacy") is True else None


def has_binding(ctx, row):
    return binding(ctx, row) is not None


def check_enrichment(ctx, pointer):
    """Return the pinned base language or refuse before commissioning work."""
    from v1_decisions import check_protection, controlling, principal
    from v1_public import project as project_article

    require(isinstance(pointer, dict) and type(pointer.get("revision")) is int
            and 0 < pointer["revision"] < MAX_REVISION, "An exact target revision is required.", 409)
    key = identifier(pointer.get("id"))
    native = ctx.get("article", key, optional=True, global_scope=True)
    head = ctx.get(KIND, key, optional=True, global_scope=True)
    require(native is None or head is None, "Ambiguous article identity.", 409)
    if native is None:
        target = resolve_target(ctx, principal(ctx), {"type": "correction", "enrichment": True, "base": pointer},
                                preflight=True)
        return target["origin"]["lang"]
    require(native["domain"] == ctx.domain, "Article unavailable.", 404)
    require(native["revision"] == pointer["revision"], "Target revision changed.", 409)
    prior = ctx.get("proposal", native["proposal"])
    check_protection(ctx, principal(ctx), "proposal", prior, controlling(ctx, "proposal", prior))
    article = project_article(ctx, native)
    require(article is not None, "Article unavailable.", 404)
    require("_composition" not in article, "A reviewed page composition requires separate review.", 409)
    return article["lang"]


def project(ctx, display):
    from v1_public import project as project_article, project_content
    if display.get("enrichment") is True:
        return project_content(ctx, display)
    if "decision" not in display:
        # Older overlays stored only the pinned proposal, even on reinstatement.
        original = ctx.get("proposal", display["proposal"], display["proposalRevision"])
        display = dict(display, decision=original.get("decisionId"))
    return project_article(ctx, display)


def resolve_target(ctx, actor, row, *, preflight=False):
    """Return the live legacy origin and overlay head, or None for the native target path."""
    from v1_decisions import check_protection, controlling

    if row.get("type") not in TYPES:
        return None
    if row.get("enrichment") is True:
        require(row["type"] == "correction" and row.get("target") is None and isinstance(row.get("base"), dict),
                "Enrichment requires only a pinned correction base.", 409)
    pointer = row.get("target") or row.get("base")
    require(isinstance(pointer, dict), "A target revision is required.", 409)
    key = identifier(pointer.get("id"))
    bound = binding(ctx, row)
    head = ctx.get(KIND, key, optional=True, global_scope=True)
    native = ctx.get("article", key, optional=True, global_scope=True)
    if native is not None:
        require(head is None and bound is None, "Ambiguous article identity.", 409)
        return None

    require(ctx.domain == "general" and re.fullmatch(r"[A-Za-z0-9-]{1,64}", key),
            "Article unavailable.", 404)
    require(type(pointer.get("revision")) is int and 0 < pointer["revision"] < MAX_REVISION,
            "An exact target revision is required.", 409)
    origin = read_origin(ctx, key)
    # Live authority is separate from the persisted origin and its existing review digest.
    reason = origin.pop("protectedReason")
    enrichment_block = origin.pop("enrichmentBlock", None)
    illustration = origin.pop("enrichmentIllustration", None)
    require(reason is None or (actor["kind"] == "human" and actor["founder"]), reason, 403)
    if row.get("enrichment") is True:
        require(head is None or bound is not None, ENRICHMENT_OVERLAY, 409)
        require(enrichment_block is None, enrichment_block, 409)
        if illustration is not None:
            origin["enrichmentIllustration"] = illustration
    if head is not None:
        prior = ctx.get("proposal", head["proposal"])
        check_protection(ctx, actor, "proposal", prior, head["decision"])
        current_decision = controlling(ctx, "proposal", prior)
        # A recorded intervention can precede its wiki effect. The current proposal
        # has already had its own decision lineage checked by the decision workflow.
        if current_decision != head["decision"] and prior["id"] != row["id"]:
            check_protection(ctx, actor, "proposal", prior, current_decision)
        baseline = head["origin"]
        require(all(origin[field] == baseline[field] for field in ("revision", "fingerprint"))
                and set(baseline["references"]).issubset(origin["references"]),
                "Legacy article or its current rights changed.", 409)
        require(origin["paths"] == baseline["paths"], "Legacy article canonical paths changed.", 409)
        origin = baseline
    expected = origin["revision"] + (head["revision"] if head else 0)
    require(expected < MAX_REVISION, "Article revision limit reached.", 409)
    if bound:
        require(head is not None and bound["article"] == key and head["proposal"] == row["id"],
                "A later correction controls this legacy article.", 409)
        require(pointer["revision"] == bound["targetRevision"], "Legacy target changed.", 409)
    else:
        require(pointer["revision"] == expected, "Target revision changed.", 409)
        require(head is None or head["status"] == "origin" or (
            head["status"] == "corrected" and project(ctx, head["display"]) is not None),
            "Article unavailable.", 404)
    require(preflight or row["type"] != "correction" or row.get("locale") == origin["lang"],
            "The correction must use the legacy article language.", 409)
    return {"origin": origin, "head": head, "targetRevision": pointer["revision"]}


def bind_review_target(spec, target, *, preview):
    """Freeze the incumbent during preview and require it at each later decision step."""
    frozen = None
    if target is not None:
        head = target["head"]
        frozen = digest([target["origin"], head["revision"] if head else 0, target["targetRevision"]])
    if preview and frozen is not None:
        spec["legacyTarget"] = frozen
    else:
        require(spec.get("legacyTarget") == frozen, "Reviewed legacy target changed.", 409)


def apply_effect(ctx, info):
    """Consume trusted publication_input inside v1_public's SQLite savepoint."""
    from v1_decisions import authorize, check_review_independence, complete_publication, principal

    row, decision, receipt = info["subject"], info["decision"], info["receipt"]
    if row.get("type") not in TYPES:
        return None
    bound = binding(ctx, row)
    if not bound and row["status"] != "approved":
        return None
    if not bound:
        pointer = row.get("target") or row.get("base")
        if isinstance(pointer, dict) and ctx.get("article", identifier(pointer.get("id")), optional=True):
            require(decision.get("legacyTarget") is None, "Reviewed legacy target changed.", 409)
            return None
    actor = principal(ctx)
    require(actor == decision["authority"], "Current decision validator required.", 403)
    if bound:
        latest = ctx.get(KIND, bound["article"])
        if latest["proposal"] != row["id"]:
            # A queued or replayed effect for an older proposal cannot undo its successor.
            return complete_publication(ctx, receipt["id"], receipt["revision"])
    target = resolve_target(ctx, actor, row)
    if target is None:
        return None
    bind_review_target(decision, target, preview=False)
    if ctx.op == "D15":
        authorize(ctx, decision["recordAction"])
        if decision.get("batch"):
            authorize(ctx, "D19")
        case = ctx.get("review", decision["reviewId"], decision["reviewRevision"])
        check_review_independence(ctx, actor, row, case["assessment"]["actor"])
    origin, head = target["origin"], target["head"]
    previous = head["priorRevision"] if bound else (head["revision"] if head else 0)
    display = None
    status = "hidden"
    if row["status"] == "approved" and row["type"] == "correction":
        status = "corrected"
        display = {"id": origin["id"], "revision": origin["revision"] + (head["revision"] if head else 0) + 1,
                   "status": "visible", "proposal": row["id"], "proposalRevision": row["revision"],
                   "decision": decision["id"]}
        if row.get("enrichment") is True:
            display["enrichment"] = True
        require(project(ctx, display) is not None, "Correction lacks currently readable evidence.", 409)
    elif row["status"] == "declined":
        predecessor = ctx.get(KIND, origin["id"], previous) if previous else None
        status = predecessor["status"] if predecessor else "origin"
        display = predecessor["display"] if predecessor else None

    ctx.save(KIND, origin["id"], {
        "origin": origin, "proposal": row["id"], "decision": decision["id"],
        "priorRevision": previous, "status": status, "display": display,
    }, head["revision"] if head else 0)
    if not bound:
        ctx.save("articleBinding", row["id"], {"article": origin["id"], "legacy": True,
                                              "targetRevision": target["targetRevision"]})
    if status == "corrected" and row.get("enrichment") is True:
        from v1_public import reserve
        reserve(ctx, origin["id"])
        return complete_publication(ctx, receipt["id"], receipt["revision"], reader_visible=True)
    return complete_publication(ctx, receipt["id"], receipt["revision"])


def presentation(ctx, entry):
    revision = entry["origin"]["revision"] + entry["revision"]
    mode, article = entry["status"], None
    enrichment = (entry["display"] or {}).get("enrichment") is True
    if mode == "corrected":
        try:
            article = project(ctx, dict(entry["display"], revision=revision))
        except Problem as error:
            if error.status != 404:
                raise
        if article is None:
            mode = "hidden"
    authority = ctx.get("decision", entry["decision"])["authority"]
    return {"revision": revision, "mode": mode, "article": article,
            "founder": authority["kind"] == "human" and authority["founder"],
            "at": datetime.fromtimestamp(entry["updated"], timezone.utc).isoformat(),
            **({"enrichment": True} if enrichment else {}),
            **({"extendIntro": True} if enrichment and article and article["lead"] else {})}


def snapshot(ctx):
    """Keep the suppression marker even when there is no currently readable edition."""
    overlays = {}
    for _, head in ctx.scan(KIND):
        key = head["id"]
        current = presentation(ctx, head)
        versions = []
        if current["mode"] != "hidden":
            for version in range(1, head["revision"]):
                earlier = presentation(ctx, ctx.get(KIND, key, version))
                if earlier["mode"] != "hidden":
                    versions.append(earlier)
        overlays[key] = {"origin": head["origin"], "current": current, "versions": versions}
    return overlays

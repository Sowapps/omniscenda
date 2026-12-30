"""Named credentials and current, domain-scoped authority for the V1 application."""
import hashlib
import json
import os
import re
from functools import lru_cache
from pathlib import Path

from v1_core import Context, field, identifier, new_id, require
from v1_supervision import CONTROL_ACTIONS, READ_ACTIONS, is_supervisor

KINDS = {"human", "agent", "service"}
SELF_READS = {"O01", "O06"}
SELF_ACTIONS = SELF_READS | {"O27"}  # What a person does on their own account, without any grant.
TEMPORARY = 600  # Seconds of a key that only serves to make the real one.
# Policy revisions require separate approved authority. Account controls stay with the founder.
FOUNDER_ONLY = {"O02", "O03", "O04", "O05", "O07", "O08", "O11", "A25", "G02", "G03"}
AUTHOR_IMPORTS = {"A26", "A29"}
# Shared reads still require explicit grants and the handler's object checks.
EDITORIAL_READS = {
    "A02", "A03", "A09", "A11", "A12", "A15", "A16", "A20", "A21", "A28", "A30",
    "C01", "C04", "D08", "D09", "D14", "D17", "G01", "G05", "L01",
    "O14", "O15", "O18", "P02", "P04", "P05", "P11",
    "R01", "R02", "R03", "R04", "R06", "R07", "R08", "R09", "R10", "R11", "R13",
    "S01", "S03", "T01", "W11",
}
EDITORIAL_ACTIONS = {
    "author": {
        "A01", "A04", "A05", "A06", "A07", "A08", "A10", "A13", "A14",
        "A17", "A18", "A19", "A22", "A23", "A24", "A31", "C02",
        "L02", "L03", "P01", "P03", "P06", "P07", "P08", "P09", "P10", "P12",
        "T02", "W01", "W12",
    } | AUTHOR_IMPORTS,
    "verifier": {"P13", "P14", "S02"},
    "reviewer": {"D01", "D02", "D03", "D04", "D05"},
    "validator": {"D06", "D07", "D12", "D13", "D15", "D18", "D19"},
}
MAX_INTEGER = (1 << 63) - 1
HEX_32 = re.compile(r"[0-9a-f]{64}")
ACTOR_FIELDS = ("kind", "identityRef", "controller", "editorialRole", "supervisor",
                "programmeWorker", "expires", "suspensions", "lastRestoration")


@lru_cache(maxsize=1)
def _actor_operations():
    catalogue = Path(__file__).resolve().parents[1] / "config" / "operations.json"
    operations = json.loads(catalogue.read_text(encoding="utf-8"))
    operations.update(json.loads(catalogue.with_name("extensions.json").read_text()))
    return frozenset(
        op for op, definition in operations.items()
        if definition["access"] == "actor" or (os.getenv("OS_READER_MODE") == "restricted"
                                                and op.startswith("R") and definition["access"] == "public")
    )


def _hex_32(value):
    return isinstance(value, str) and HEX_32.fullmatch(value) is not None


def _integer(value, name, minimum=0, maximum=MAX_INTEGER):
    require(type(value) is int and minimum <= value <= maximum, f"Invalid {name}.")
    return value


def _suspended(row, domain):
    suspensions = row["suspensions"]
    return "*" in suspensions or domain in suspensions


def _programme_author(row):
    return (row is not None and row["kind"] == "agent" and row.get("editorialRole") == "author"
            and row["controller"] == row["id"])


def _controller(ctx, row, status=403):
    controller = row["controller"]
    if row.get("supervisor") is True:
        require(is_supervisor(row) and not row.get("programmeWorker"),
                "Supervisor identity unavailable.", status)
    if "editorialRole" in row:
        role = row["editorialRole"]
        require(row["kind"] == "agent" and controller == row["id"]
                and isinstance(role, str) and role in EDITORIAL_ACTIONS,
                "Editorial identity unavailable.", status)
    if controller == row["id"]:
        return None
    # The preauthenticated founder owns registered identities and has no account row.
    if controller == row["owner"]:
        return None
    parent = ctx.get("actor", controller, optional=True, global_scope=True)
    if row.get("programmeWorker"):
        require(row["kind"] == "service" and _programme_author(parent), "Controller unavailable.", status)
    else:
        require(parent is not None and parent["kind"] == "human"
                and parent["controller"] == controller, "Controller unavailable.", status)
    return parent


def _active(ctx, row, domain, status):
    require(row is not None, "Actor unavailable.", status)
    expires = row["expires"]
    require(expires is None or ctx.now < expires, "Actor unavailable.", status)
    require(not _suspended(row, domain), "Actor unavailable.", status)
    parent = _controller(ctx, row, status)
    require(parent is None or not _suspended(parent, domain), "Actor unavailable.", status)
    if row.get("programmeWorker"):
        require(parent is not None and (parent["expires"] is None or ctx.now < parent["expires"]),
                "Programme author unavailable.", status)


def programme_worker(ctx):
    """Resolve the dedicated service flag from the stored account."""
    if not ctx.admin and ctx.actor.get("kind") == "service":
        row = ctx.get("actor", ctx.user, optional=True, global_scope=True)
        if row and row.get("programmeWorker"):
            return row
    return None


def execution_account_expiry(ctx):
    """Return the account deadline after live authorization of a worker."""
    expires = ctx.actor.get("expires")
    worker = programme_worker(ctx)
    if worker:
        author_expires = _controller(ctx, worker)["expires"]
        if author_expires is not None:
            expires = author_expires if expires is None else min(expires, author_expires)
    return expires


def _identity(row):
    identity = {
        "id": row["id"], "kind": row["kind"], "controller": row["controller"],
        "founder": False, "expires": row["expires"],
    }
    if "editorialRole" in row:
        identity["editorialRole"] = row["editorialRole"]
    if is_supervisor(row):
        identity["supervisor"] = True
    return identity


def _live(credential, now):
    """A key without an end, or whose end is ahead."""
    return credential.get("expires") is None or credential["expires"] > now


def bind_recovered_key(ctx, principal, identity_ref, fingerprint, expires=None):
    """Provision one key during reconciliation or a later founder identity check."""
    require(ctx.admin and ctx.op in {"backup:reconcile", "O03"} and ctx.db.in_transaction,
            "Recovery transaction required.", 403)
    row = ctx.get("actor", identifier(principal), global_scope=True)
    require(row["identityRef"] == identifier(identity_ref), "Recovery identity differs.", 409)
    _active(ctx, row, "*", 409)
    require(_hex_32(fingerprint), "Invalid fingerprint.")
    require(not any(key["principal"] == principal and _live(key, ctx.now) for _, key in ctx.scan("accountKey", global_scope=True)),
            "Identity already has a key.", 409)
    ctx.save("accountKey", fingerprint, _credential(principal, expires), global_scope=True)


def _credential(principal, expires=None):
    return {"principal": principal} | ({"expires": expires} if expires else {})


def _renew_key(ctx, data, actor):
    """A person replaces their own key. The browser makes it and only its digest arrives. Every former key ends at once, with its sessions."""
    _known_fields(data, "fingerprint")
    require(not ctx.admin, "The founder key is a file of the instance.", 403)
    row = ctx.get("actor", ctx.user, global_scope=True)
    require(row["kind"] == "human", "Only a person renews a key.", 403)
    fingerprint = data.get("fingerprint")
    require(_hex_32(fingerprint), "Invalid fingerprint.")
    require(ctx.get("accountKey", fingerprint, optional=True, global_scope=True) is None, "Credential already registered.", 409)
    for digest, key in list(ctx.scan("accountKey", global_scope=True)):
        if key["principal"] == row["id"] and _live(key, ctx.now):
            ctx.save("accountKey", key["id"], _credential(row["id"], ctx.now), key["revision"], global_scope=True)
    ctx.save("accountKey", fingerprint, _credential(row["id"]), global_scope=True)
    return _public_actor(ctx, row, ctx.domain)


def authenticate(db, key, now):
    """Authenticate a named actor using the digest of its canonical client key."""
    require(_hex_32(key), "Invalid credential.", 401)
    fingerprint = hashlib.sha256(key.encode("ascii")).hexdigest()
    return _resume(db, fingerprint, now)


def resume(db, principal, fingerprint, now):
    """Resolve a checked named session against the live credential and account."""
    require(isinstance(principal, str) and principal and _hex_32(fingerprint),
            "Invalid credential.", 401)
    return _resume(db, fingerprint, now, principal)


def _resume(db, fingerprint, now, principal=None):
    ctx = Context(db, ".", {}, "O01", now=now)
    credential = ctx.get("accountKey", fingerprint, optional=True, global_scope=True)
    require(credential is not None and _live(credential, now) and (principal is None or credential["principal"] == principal),
            "Invalid credential.", 401)
    row = ctx.get("actor", credential["principal"], optional=True, global_scope=True)
    _active(ctx, row, "*", 401)
    # The session of a temporary key knows it, so that it can only make the real one.
    return _identity(row) | ({"temporary": True} if credential.get("expires") else {})


def _grant_status(grant, at):
    if grant["issuedAt"] > at:
        return "scheduled"
    revoked = grant.get("revokedAt")
    if revoked is not None and revoked <= at:
        return "revoked"
    if grant["expires"] <= at:
        return "expired"
    return "active"


def _effective_grants(ctx, principal):
    for _, grant in ctx.scan("grant"):
        if grant["principal"] == principal and _grant_status(grant, ctx.now) == "active":
            yield grant


def _delegable_operations(row):
    allowed = _actor_operations() - FOUNDER_ONLY - SELF_ACTIONS
    if is_supervisor(row):
        return allowed & (READ_ACTIONS | CONTROL_ACTIONS)
    if row["kind"] != "service":
        allowed -= {"H01"}
    allowed = {op for op in allowed if not op.startswith("H") or op == "H01"}
    if row.get("programmeWorker"):
        return allowed & {"A08", "A09", "A10", "A18", "A27", "R02", "W05", "W06", "W07", "W08",
                          "W09", "W10", "W11", "G04"}
    if "editorialRole" not in row:
        return allowed - AUTHOR_IMPORTS
    if row["editorialRole"] in ("reviewer", "validator"):
        allowed_for_role = EDITORIAL_ACTIONS[row["editorialRole"]] | {"D11"}
    else:
        allowed_for_role = EDITORIAL_ACTIONS[row["editorialRole"]]
    return allowed & (EDITORIAL_READS | allowed_for_role)


def _ceilings(ctx, row):
    allowed = _delegable_operations(row)
    ceilings = {}
    for grant in _effective_grants(ctx, ctx.user):
        for op in allowed.intersection(grant["actions"]):
            ceilings[op] = max(ceilings.get(op, 0), grant["ceiling"])
    return ceilings


def authorize(ctx):
    """Return a live, secret-free actor with authority for the current operation."""
    operations = _actor_operations()
    require(ctx.op in operations, "Operation unavailable.", 403)
    if ctx.admin:
        actor = {
            "id": identifier(ctx.user), "kind": "human",
            "controller": identifier(ctx.actor.get("controller", ctx.user)),
            "founder": True, "expires": None,
        }
        actor.update(actions=sorted(operations), ceiling=_integer(ctx.actor.get("ceiling", MAX_INTEGER), "ceiling"))
        return actor

    require(ctx.op not in FOUNDER_ONLY, "Founder authority required.", 403)
    row = ctx.get("actor", ctx.user, optional=True, global_scope=True)
    _active(ctx, row, ctx.domain, 403)
    ceilings = _ceilings(ctx, row)
    own = SELF_ACTIONS if row["kind"] == "human" else SELF_READS
    temporary = ctx.actor.get("temporary") is True
    if temporary:
        ceilings, own = {}, {"O01", "O27"}
    require(ctx.op in own or ctx.op in ceilings, "No active grant for this operation and domain.", 403)
    actor = dict(_identity(row), actions=sorted(own | ceilings.keys()), ceiling=ceilings.get(ctx.op, 0),
                 **({"temporary": True} if temporary else {}))  # A second check of the same request must know it too.
    if ctx.op == "O01":
        actor["ceilings"] = ceilings
    return actor


def _known_fields(data, *allowed):
    require(isinstance(data, dict) and data.keys() <= set(allowed), "Unexpected account input fields.")


def _scope(ctx, data):
    scope = data.get("scope", ctx.domain)
    require(scope == "*" or scope == ctx.domain, "Suspension scope must match the request domain or be global.", 403)
    return scope


def _activity(ctx, row, domain):
    parent = _controller(ctx, row)
    if _suspended(row, domain) or (parent is not None and _suspended(parent, domain)):
        return "suspended"
    if row.get("programmeWorker") and parent and parent["expires"] is not None and parent["expires"] <= ctx.now:
        return "expired"
    return "expired" if row["expires"] is not None and row["expires"] <= ctx.now else "active"


def _public_actor(ctx, row, domain):
    return dict(_identity(row), identityRef=row["identityRef"], domain=row["domain"],
                revision=row["revision"], status=_activity(ctx, row, domain))


def _page_params(data):
    params = {}
    for name, default, minimum, maximum in (
        ("limit", 30, 1, 100), ("cursor", 0, 0, MAX_INTEGER),
    ):
        value = data.get(name, default)
        if isinstance(value, str) and re.fullmatch(r"[0-9]{1,19}", value):
            value = int(value)
        params[name] = _integer(value, name, minimum, maximum)
    return params


def _whoami(ctx, data, actor):
    _known_fields(data)
    return dict(actor, domain=ctx.domain, ceilings=actor.get("ceilings", {}))


def account_status(ctx, reference):
    """Only for the configured supervisor, after checking the lookup grant."""
    for _, row in ctx.scan("actor", global_scope=True):
        if row["identityRef"] == reference:
            if not is_supervisor(row):
                return {"status": "identity-conflict"}
            keyed = any(key["principal"] == row["id"] and _live(key, ctx.now)
                        for _, key in ctx.scan("accountKey", global_scope=True))
            return {"status": _activity(ctx, row, ctx.domain), "actorId": row["id"],
                    "expires": row["expires"], "keyRequired": not keyed}
    return {"status": "absent"}


def _list_actors(ctx, data, actor):
    _known_fields(data, "kind", "scope", "status", "limit", "cursor")
    kind = data.get("kind")
    status = data.get("status")
    if "kind" in data:
        require(isinstance(kind, str) and kind in KINDS, "Invalid kind.")
    if "status" in data:
        require(status in ("active", "suspended", "expired"), "Invalid status.")
    scope = identifier(data["scope"]) if "scope" in data else None

    def visible(row):
        return ((kind is None or row["kind"] == kind)
                and (scope is None or row["domain"] == scope)
                and (status is None or _activity(ctx, row, scope or ctx.domain) == status))

    page = ctx.page("actor", _page_params(data), visible=visible, global_scope=True)
    page["items"] = [_public_actor(ctx, row, scope or ctx.domain) for row in page["items"]]
    keyed = {key["principal"] for _, key in ctx.scan("accountKey", global_scope=True) if _live(key, ctx.now)}
    for row in page["items"]:
        if row["id"] not in keyed:
            row["keyRequired"] = True
    return page


def _register(ctx, data, actor):
    _known_fields(data, "kind", "identityRef", "controller", "editorialRole",
                  "supervisor", "fingerprint", "expires", "recoverActor", "revision", "temporary")
    kind = data.get("kind")
    require(isinstance(kind, str) and kind in KINDS, "Invalid kind.")
    identity_ref = identifier(data.get("identityRef"))
    require(not _hex_32(identity_ref.lower()), "Use an opaque identity reference, not a credential.")
    fingerprint = data.get("fingerprint")
    require(_hex_32(fingerprint), "Invalid fingerprint.")
    expires = _integer(data["expires"], "expires", ctx.now + 1) if "expires" in data else None
    temporary = data.get("temporary", False)
    require(type(temporary) is bool and (not temporary or kind == "human"), "Only a person starts with a temporary key.")
    until = ctx.now + TEMPORARY if temporary else None

    require(ctx.get("accountKey", fingerprint, optional=True, global_scope=True) is None,
            "Credential already registered.", 409)
    if "recoverActor" in data:
        require(not {"controller", "editorialRole", "supervisor", "expires"} & data.keys(),
                "Recovery cannot change the account.")
        row = ctx.get("actor", identifier(data["recoverActor"]), global_scope=True)
        require(row["kind"] == kind and row["revision"] == _integer(data.get("revision"), "revision", 1),
                "The recovery account has changed.", 409)
        _active(ctx, row, ctx.domain, 409)
        bind_recovered_key(ctx, row["id"], identity_ref, fingerprint, until)
        return _public_actor(ctx, row, ctx.domain)
    require("revision" not in data, "An account revision requires recoverActor.")
    supervisor = data.get("supervisor", False)
    require(type(supervisor) is bool, "Invalid supervisor flag.")
    if supervisor:
        require(kind == "agent" and not {"editorialRole", "controller"} & data.keys(),
                "A supervisor must be a named agent without an editorial role or controller override.")
    if "editorialRole" in data:
        role = data["editorialRole"]
        require(kind == "agent" and isinstance(role, str) and role in EDITORIAL_ACTIONS,
                "Invalid editorial role for this actor.")
        require("controller" not in data, "Editorial agents cannot specify a controller.")
    require(all(row["identityRef"] != identity_ref for _, row in ctx.scan("actor", global_scope=True)),
            "Identity already registered.", 409)
    principal = new_id("actor")
    worker = False
    if "controller" in data:
        controller = identifier(data["controller"])
        if controller != ctx.user:
            parent = ctx.get("actor", controller, optional=True, global_scope=True)
            worker = kind == "service" and _programme_author(parent)
            require(worker or (parent is not None and parent["kind"] == "human"
                               and parent["controller"] == controller), "Invalid controlling actor.", 403)
            _active(ctx, parent, ctx.domain, 403)
    else:
        require(kind == "human" or "editorialRole" in data or supervisor, "A controller is required.")
        controller = principal

    payload = {
        "kind": kind, "identityRef": identity_ref, "controller": controller,
        "expires": expires, "suspensions": {},
    }
    if "editorialRole" in data:
        payload["editorialRole"] = role
    if supervisor:
        payload["supervisor"] = True
    if worker:
        payload["programmeWorker"] = True
    row = ctx.save("actor", principal, payload, global_scope=True)
    ctx.save("accountKey", fingerprint, _credential(principal, until), global_scope=True)
    return _public_actor(ctx, row, ctx.domain)


def _affected_principals(ctx, row):
    principal = row["id"]
    return {principal} | {
        item["id"] for _, item in ctx.scan("actor", global_scope=True) if item["controller"] == principal
    }


def _assignment_rechecks(ctx, principals, scope):
    # Collect bounded candidates. The owning modules determine assignment eligibility.
    items = []
    for kind, states in (("job", {"queued", "running", "stopped", "failed"}),
                         ("review", {"pending", "assigned", "claimed", "open", "in_progress"})):
        for _, row in ctx.scan(kind, global_scope=True):
            if (scope != "*" and row["domain"] != scope) or row.get("status") not in states:
                continue
            assignment = row.get("assignment")
            assignee = assignment.get("principal") if isinstance(assignment, dict) else None
            if any(isinstance(value, str) and value in principals
                   for value in (assignee, row.get("assignee"), row["owner"])):
                if len(items) == 100:
                    return {"items": items, "truncated": True}
                items.append({"kind": kind, "id": row["id"], "domain": row["domain"]})
    return {"items": items, "truncated": False}


def _suspend(ctx, data, actor):
    _known_fields(data, "id", "revision", "scope", "reason")
    row = ctx.get("actor", data.get("id"), global_scope=True)
    revision = _integer(data.get("revision"), "revision", 1)
    scope = _scope(ctx, data)
    reason = field(data, "reason")
    require(scope not in row["suspensions"], "Scope already suspended.", 409)
    event = {"id": new_id("suspension"), "reason": reason, "authority": ctx.user, "at": ctx.now}
    payload = {name: row[name] for name in ACTOR_FIELDS if name in row}
    payload["suspensions"] = dict(row["suspensions"], **{scope: event})
    updated = ctx.save("actor", row["id"], payload, revision, global_scope=True)
    principals = _affected_principals(ctx, row)
    return dict(_public_actor(ctx, updated, scope), scope=scope, suspensionId=event["id"],
                invalidateSessionsFor=sorted(principals) if scope == "*" else [],
                affectedAssignments=_assignment_rechecks(ctx, principals, scope))


def _restore(ctx, data, actor):
    _known_fields(data, "id", "revision", "scope", "suspensionId", "reviewRef", "reason")
    row = ctx.get("actor", data.get("id"), global_scope=True)
    revision = _integer(data.get("revision"), "revision", 1)
    scope = _scope(ctx, data)
    suspension_id = identifier(data.get("suspensionId"))
    review_ref = identifier(data.get("reviewRef"))
    reason = field(data, "reason")
    suspension = row["suspensions"].get(scope)
    require(suspension is not None and suspension["id"] == suspension_id, "Current suspension required.", 409)

    payload = {name: row[name] for name in ACTOR_FIELDS if name in row}
    payload["suspensions"] = {key: event for key, event in row["suspensions"].items() if key != scope}
    payload["lastRestoration"] = {
        "suspensionId": suspension_id, "reviewRef": review_ref, "scope": scope,
        "authority": ctx.user, "reason": reason, "at": ctx.now,
    }
    updated = ctx.save("actor", row["id"], payload, revision, global_scope=True)
    expired = 0
    revoked = 0
    principals = _affected_principals(ctx, row)
    for _, grant in ctx.scan("grant", global_scope=scope == "*"):
        if grant["principal"] in principals:
            status = _grant_status(grant, ctx.now)
            expired += status == "expired"
            revoked += status == "revoked"
    return dict(_public_actor(ctx, updated, scope), scope=scope, suspensionId=suspension_id,
                expiredGrantCount=expired, revokedGrantCount=revoked)


def _query_time(value, name):
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,19}", value):
        value = int(value)
    return _integer(value, name)


def _list_grants(ctx, data, actor):
    _known_fields(data, "principal", "domain", "operation", "from", "until", "limit", "cursor")
    principal = identifier(data["principal"]) if "principal" in data else None
    domain = identifier(data.get("domain", ctx.domain))
    require(domain == ctx.domain, "Grant domain must match the request domain.", 403)
    if not ctx.admin:
        require(principal in (None, ctx.user), "Only your own grants are visible.", 403)
        principal = ctx.user
    operation = identifier(data["operation"]) if "operation" in data else None
    start = _query_time(data["from"], "from") if "from" in data else None
    until = _query_time(data["until"], "until") if "until" in data else None
    require(start is None or until is None or start < until, "Invalid period.")

    def visible(grant):
        end = min(grant["expires"], grant.get("revokedAt", MAX_INTEGER))
        return ((principal is None or grant["principal"] == principal)
                and (operation is None or operation in grant["actions"])
                and (start is None or end > start)
                and (until is None or grant["issuedAt"] < until)
                and ((start is None and until is None) or grant["issuedAt"] < end))

    page = ctx.page("grant", _page_params(data), visible=visible)
    page["items"] = [dict(grant, status=_grant_status(grant, ctx.now)) for grant in page["items"]]
    return page


def _issue_grant(ctx, data, actor):
    _known_fields(data, "principal", "actions", "scope", "ceiling", "expires")
    principal = identifier(data.get("principal"))
    require(principal != ctx.user, "An actor cannot grant its own authority.", 403)
    require(data.get("scope", ctx.domain) == ctx.domain, "Grant scope must match the request domain.", 403)
    row = ctx.get("actor", principal, global_scope=True)
    _active(ctx, row, ctx.domain, 403)
    actions = data.get("actions")
    require(isinstance(actions, list) and 0 < len(actions) <= len(_actor_operations())
            and all(isinstance(op, str) for op in actions), "Invalid actions.")
    require(set(actions) <= _delegable_operations(row), "An operation cannot be delegated.", 403)
    require(len(set(actions)) == len(actions), "Duplicate action.")
    ceiling = _integer(data.get("ceiling"), "ceiling")
    expires = _integer(data.get("expires"), "expires", ctx.now + 1)
    require(ceiling <= actor["ceiling"], "Delegation exceeds the authority ceiling.", 403)
    require(row["expires"] is None or expires <= row["expires"],
            "Delegation outlasts the named credential.", 403)
    grant = ctx.save("grant", new_id("grant"), {
        "principal": principal, "actions": sorted(actions), "ceiling": ceiling,
        "expires": expires, "issuedAt": ctx.now, "authority": ctx.user,
    })
    return dict(grant, status="active")


def _revoke_grant(ctx, data, actor):
    _known_fields(data, "id", "revision", "reason", "effectiveAt")
    grant = ctx.get("grant", data.get("id"))
    revision = _integer(data.get("revision"), "revision", 1)
    reason = field(data, "reason")
    effective = _integer(data.get("effectiveAt", ctx.now), "effectiveAt", ctx.now)
    require("revokedAt" not in grant and ctx.now < grant["expires"], "Grant is no longer revocable.", 409)
    require(effective < grant["expires"], "Revocation must precede expiry.")
    payload = {name: grant[name] for name in ("principal", "actions", "ceiling", "expires", "issuedAt", "authority")}
    payload.update(revokedAt=effective, revocationReason=reason, revokedBy=ctx.user)
    saved = ctx.save("grant", grant["id"], payload, revision)
    return dict(saved, status=_grant_status(saved, ctx.now), pendingEffects={
        "principal": grant["principal"], "domain": ctx.domain, "actions": grant["actions"],
        "grantId": grant["id"], "effectiveAt": effective,
        "assignments": _assignment_rechecks(ctx, {grant["principal"]}, ctx.domain),
    })


_HANDLERS = {
    "O01": _whoami, "O02": _list_actors, "O03": _register, "O04": _suspend,
    "O05": _restore, "O06": _list_grants, "O07": _issue_grant, "O08": _revoke_grant, "O27": _renew_key,
}


def handle(ctx, data):
    """Dispatch an account operation under the transport's write transaction."""
    handler = _HANDLERS.get(ctx.op)
    require(handler is not None, "Account operation unavailable.", 404)
    return handler(ctx, data, authorize(ctx))

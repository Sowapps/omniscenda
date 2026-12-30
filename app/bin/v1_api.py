"""Local request adapter. Transport metadata is supplied by the PHP entry point only."""
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from storage_path import instance_path, sqlite_path, storage_path
from v1_core import Context, Problem, canonical, connect, digest, identifier, require
from v1_contracts import DecimalText, TransportValidation
from v1_supervision import CONTROL_ACTIONS, INSPECTION_READS, READ_ACTIONS, is_supervisor
from v1_submissions import blocked_actions, require_submission

ROOT = Path(__file__).resolve().parents[1]
OPERATIONS = json.loads((ROOT / "config/operations.json").read_text())
OPERATIONS.update(json.loads((ROOT / "config/extensions.json").read_text()))
CONTRACTS = TransportValidation(ROOT / "config/parameters.json", OPERATIONS)
FOUNDER = {"id": "founder", "kind": "human", "controller": "founder", "founder": True,
           "actions": list(OPERATIONS), "ceiling": 2**31 - 1}
INSPECTION_PREFIX = "inspection-"
INSPECTION_SECONDS = 15 * 60
INSPECTION_OPERATIONS = INSPECTION_READS | {"O01", "O06"}


def fingerprint(key):
    return hashlib.sha256(key.encode()).hexdigest()


def identity(db, message, now):
    home = Path(message["home"])
    key = message.get("key")
    cookie = message.get("session")
    founder = storage_path(home / "keys" / "founder.key")
    root = None
    if not founder.is_symlink() and founder.is_file():
        stat = founder.stat()
        if stat.st_nlink == 1 and not stat.st_mode & 0o077 and stat.st_uid == os.geteuid():
            value = founder.read_text("ascii")
            if re.fullmatch("[0-9a-f]{64}", value):
                root = fingerprint(value)
    if key:
        proof = fingerprint(key)
        if root and hmac.compare_digest(root, proof):
            return FOUNDER, proof
        from v1_accounts import authenticate
        return authenticate(db, key, now), proof
    if cookie:
        row = db.execute("SELECT principal,fingerprint FROM sessions WHERE token=? AND expires>?",
                         (fingerprint(cookie), now)).fetchone()
        require(row, "Session expired.", 401)
        principal, proof = row
        if principal == "founder":
            require(root and hmac.compare_digest(root, proof), "Session expired.", 401)
            return FOUNDER, proof
        from v1_accounts import resume
        return resume(db, principal, proof, now), proof
    raise Problem(401, "Authentication required.")


def handle(ctx, data):
    if ctx.op.startswith("H"):
        from v1_administration import handle as administer
        return administer(ctx, data)
    if ctx.op in {"A30", "A31"}:
        from v1_origins import link_result, show
        return (show if ctx.op == "A30" else link_result)(ctx, data)
    if ctx.op.startswith("K"):
        from v1_titles import handle as by_title
        return by_title(ctx, data)
    if ctx.op.startswith("T"):
        from v1_allocation import handle as allocate
        return allocate(ctx, data)
    if ctx.op.startswith("L"):
        from v1_discovery import handle as discover
        return discover(ctx, data)
    if ctx.op == "C05":
        from v1_assets import handle as custody
        return custody(ctx,data,cli=True)
    if ctx.op in {"C06","C07"}:
        from v1_pages import configure
        return configure(ctx,data)
    if ctx.op.startswith("C"):
        from v1_composition import handle as compose
        return compose(ctx, data)
    if ctx.op in {"W06","W07","W08","W09","W10"}:
        from v1_broker import handle as broker
        return broker(ctx,data)
    if ctx.op in {"W11","W12"}:
        from v1_occurrences import handle as occurrences
        return occurrences(ctx,data)
    if ctx.op.startswith("W"):
        from v1_workers import handle as work
        return work(ctx, data)
    if ctx.op == "A10" and "jobId" in data:
        from v1_workers import report
        return report(ctx, data)
    if ctx.op in {"O16","O17"} and ctx.get("job", data.get("id")).get("kind") == "acquisition":
        from v1_workers import stop, retry
        return (stop if ctx.op == "O16" else retry)(ctx, data)
    if ctx.op == "O01" and ctx.admin:
        return dict(ctx.actor)
    if ctx.op in {"A19", "A20", "A21", "A22", "A23", "A24"}:
        import v1_requests as module
    elif ctx.op in {"A25","A26","A27","A28","A29"}:
        import v1_intake as module
    elif ctx.op.startswith("A"):
        import v1_programmes as module
    elif ctx.op.startswith("D"):
        import v1_decisions as module
    elif ctx.op.startswith("P"):
        import v1_drafts as module
    elif ctx.op.startswith("G"):
        import v1_roles as module
    elif ctx.op.startswith("S"):
        import v1_lineage as module
        if ctx.op == "S02":
            require(ctx.actor["kind"] == "human" or (ctx.actor["kind"] == "agent"
                    and ctx.actor.get("editorialRole") == "verifier" and ctx.actor["controller"] == ctx.user),
                    "A human operator or delegated source verifier is required.", 403)
    elif ctx.op.startswith("R"):
        import v1_reader as module
    elif ctx.op <= "O08" or ctx.op == "O27":
        import v1_accounts as module
    elif ctx.op <= "O20":
        import v1_operations as module
    else:
        import v1_maintenance as module
    return module.handle(ctx, data)


def pairs(items):
    result = {}
    for key, value in items:
        require(key not in result, "Duplicate input field.")
        result[key] = value
    return result


def decode(message):
    data = json.loads(message.get("body") or "{}", object_pairs_hook=pairs,
                      parse_float=float if message["op"] in ("R12", "C02", "C06") else DecimalText,
                      parse_constant=lambda _: require(False, "Invalid number."))
    require(isinstance(data, dict), "Send a JSON object.")
    contract = dict(message, op="login") if message["op"] == "inspection-login" else message
    data = CONTRACTS.check_and_bind(contract,data)
    route = OPERATIONS.get(message["op"], {}).get("route") or ""
    if route.startswith("GET ") and message["op"] != "G01":
        for key in ("limit", "revision", "priority", "offset", "depth", "bound", "maxDepth"):
            if isinstance(data.get(key), str) and data[key].isascii() and data[key].isdecimal():
                data[key] = int(data[key])
    if message["op"] == "D03" and ("dependencyKind" in data or "dependencyValue" in data):
        require("dependency" not in data, "Conflicting dependency.")
        data["dependency"] = {"kind":data.pop("dependencyKind", None), "value":data.pop("dependencyValue", None)}
    if message["op"] in ("D01", "D08"):
        for key in ("from", "to"):
            if isinstance(data.get(key), str) and data[key].isascii() and data[key].isdecimal():
                data[key] = int(data[key])
        if data.get("conflict") in ("true", "false"):
            data["conflict"] = data["conflict"] == "true"
    return data


def run(message, *, precondition=None):
    op = message["op"]
    session = op in ("login", "inspection-login", "logout")
    entry = OPERATIONS["O01" if session else op]
    local = entry["access"] == "local"
    public = entry["access"] == "public" and message["public"]
    cookie = message.get("session") or ""
    # The prefix travels in the cookie and is part of the stored token digest.
    inspection = cookie.startswith(INSPECTION_PREFIX)
    if inspection:
        require(not message.get("key"), "Use one authentication method.", 403)
        require(op == "logout" or (op in INSPECTION_OPERATIONS and (entry["route"] or "").startswith("GET ")),
                "Operation unavailable in inspection mode.", 403)
    if op == "inspection-login":
        require(not cookie, "End the current session first.", 403)
    require((not local and entry["route"]) or message.get("cli"), "Offline command.", 403)
    data = decode(message)
    if op == "R12":
        from types import SimpleNamespace
        from v1_reader import handle as read
        return read(SimpleNamespace(op=op), data)
    domain = identifier(data.pop("domain", "general"))
    start = time.monotonic()
    now = int(time.time())
    preparation = data.get("action") if op == "O23" else None
    if preparation in ("install", "migrate"):
        try:
            home = instance_path(message["home"])
            storage_path(home / "data")
            sqlite_path(home / "requests/requests.sqlite3")
        except (OSError, ValueError) as error:
            raise Problem(503, "Private instance required. Check the configured storage paths.") from error
    db = connect(message["home"], migrate=preparation == "migrate",
                 initialize=preparation in ("install", "migrate"))
    actor = {"id": "anonymous", "kind": "visitor"}
    target = data.get("id", "")
    if not isinstance(target, str) or not re.fullmatch("[a-zA-Z0-9_.:-]{1,128}", target):
        target = ""

    def audit(code):
        if not public and op != "W11" and db.execute("PRAGMA user_version").fetchone()[0] == 1:
            db.execute("INSERT INTO audit(at,actor,operation,domain,target,result,duration_ms) VALUES(?,?,?,?,?,?,?)",
                       (now, actor["id"], op, domain, target, code, int((time.monotonic()-start)*1000)))

    try:
        if not local:
            db.execute("BEGIN" if public or op == "W11" else "BEGIN IMMEDIATE")
            now = int(time.time())  # The writer lock may outlive a short grant.
        if local:
            actor = {"id": "local", "kind": "operator"}
        elif not public and not (inspection and op == "logout"):
            actor, proof = identity(db, message, now)
            if inspection:
                require(is_supervisor(actor), "Session expired.", 401)
            elif cookie and not message.get("key"):
                require(actor["kind"] == "human", "Session expired.", 401)
        ctx = Context(db, message["home"], actor, op, domain, now)
        ctx.public = message["public"]
        if op.startswith("R") and not public and not local:
            ctx.authorized_read = True
        if session:
            session_digest = fingerprint(cookie)
            if inspection:
                row = db.execute("SELECT principal FROM sessions WHERE token=?", (session_digest,)).fetchone()
                require(row, "Session expired.", 401)
                actor = {"id": row["principal"]}
            db.execute("DELETE FROM sessions WHERE expires<=? OR token=?", (now, session_digest))
            result = {"id": actor["id"]}
            if op != "logout":
                if op == "inspection-login":
                    require(message.get("key") and is_supervisor(actor), "Supervisor key required.", 403)
                    from v1_accounts import authorize
                    authorize(Context(db, message["home"], actor, "O01", domain, now))
                else:
                    require(message.get("key") and actor["kind"] == "human", "Personal key required.", 403)
                token = secrets.token_hex(32)
                expires = now + 3600
                if op == "inspection-login":
                    token = INSPECTION_PREFIX + token
                    expires = now + INSPECTION_SECONDS
                    if actor.get("expires") is not None:
                        expires = min(expires, actor["expires"])
                result["session"] = token
                result["sessionExpires"] = expires
                db.execute("INSERT INTO sessions VALUES(?,?,?,?)", (fingerprint(token), ctx.user, proof, expires))
        else:
            if not (public or local or ctx.admin):
                from v1_accounts import authorize
                ctx.actor = authorize(ctx)
            require_submission(ctx, data)
            mutating = entry["access"] == "actor" and ((entry["route"] or "").startswith("POST ")
                                                      or op in {"A31","C05","W08","W09","W10"})
            expected = message.get("expectedInstance")
            # The trusted HTTP adapter always supplies this field, even when
            # the request omitted its header. Local fixtures may be unbound.
            remote_write = mutating and "expectedInstance" in message
            bound = is_supervisor(ctx.actor) and (remote_write or (ctx.home / "administration.json").exists())
            designated = bound and op in READ_ACTIONS | CONTROL_ACTIONS
            check_instance = expected is not None or (bound and mutating and message.get("key") and not message.get("cli"))
            if check_instance or designated:
                from v1_administration import binding as installation
                config = installation(ctx.home)
                if check_instance:
                    require(expected == config["instance"] and domain == config["domain"],
                            "Unexpected installation.", 409)
                if designated:
                    actor = ctx.get("actor", ctx.user, global_scope=True)
                    require(domain == config["domain"] and actor["identityRef"] == config["identityRef"],
                            "Unexpected supervisor.", 403)
            cached = None
            durable = None
            origin_replay = None
            linking = op == "A23" and data.get("action") == "link"
            if linking:
                from v1_requests import trace_authority
                trace_authority(ctx)
            if mutating:
                body_token = data.pop("requestId", None) if op == "A31" else None
                token = identifier(message.get("token") or body_token or data.pop("requestId", None))
                ctx.token = token
                if op == "D11":
                    data.setdefault("requestId", token)
                binding = digest([op, domain, data])
                replay_id = digest([ctx.user, token])
                cached = db.execute("SELECT binding,result FROM receipts WHERE actor=? AND token=?",
                                    (ctx.user, token)).fetchone()
                if cached is None:
                    # The instance backup omits transport receipts. Keep scoped
                    # administration results without the token or request body.
                    cached = ctx.get("adminReplay", replay_id, optional=True, global_scope=True)
                    if cached:
                        from v1_administration import binding as installation
                        require(cached["instance"] == installation(ctx.home)["instance"],
                                "Unexpected installation.", 409)
                if cached is None:
                    origin_replay = ctx.get("originReplay", replay_id, optional=True, global_scope=True)
                    if origin_replay is None:
                        from v1_requests import find_link_replay
                        durable = find_link_replay(ctx, replay_id)
            if origin_replay:
                require(origin_replay["binding"] == binding, "Idempotency key already used.", 409)
                from v1_origins import replay
                result = replay(ctx, origin_replay, data)
            elif durable:
                require(durable["id"] == data.get("id") and durable["binding"] == binding,
                        "Idempotency key already used.", 409)
                from v1_requests import replay_link
                result = replay_link(ctx, data)
            elif cached:
                require(cached["binding"] == binding, "Idempotency key already used.", 409)
                require(op != "W08", "Obtain a fresh execution check.", 409)
                result = json.loads(cached["result"])
                if op == "A27":
                    from v1_workers import replay_claim
                    result = replay_claim(ctx, data, result)
                elif op == "W12":
                    from v1_occurrences import replay
                    result = replay(ctx, result)
                elif op == "A13":
                    from v1_programmes import check_result_evidence
                    check_result_evidence(ctx, ctx.get("result", data["id"]))
                    check_result_evidence(ctx, ctx.get("result", data["id"], data["revision"]))
                if linking:
                    from v1_requests import replay_link
                    result = replay_link(ctx, data)
                elif op in ("A19", "A22", "A23"):
                    from v1_requests import replay
                    result = replay(ctx, result)
            else:
                if precondition is not None:
                    precondition(ctx)
                result = handle(ctx, data)
                if op == "O01":
                    result = dict(result, closedSubmissionActions=sorted(blocked_actions(ctx)))
                if op in ("D13", "D15"):
                    from v1_public import process
                    result = process(ctx, result)
                    if op == "D13" and result["decision"]["kind"] == "proposal" and not ctx.get(
                            "notice", "notice-" + result["decision"]["id"], optional=True):
                        row = result["subject"]
                        ctx.save("notice", "notice-" + result["decision"]["id"], {
                            "recipient": row["owner"], "kind":"proposal-outcome", "subjectId":row["id"],
                            "proposalId":row["id"], "decisionId":result["decision"]["id"],
                            "reason":result["decision"]["reason"],"outcome":row["status"], "status":"pending"})
                if op == "A23" and data.get("action") != "link":
                    key = result["id"]
                    ctx.save("notice", "notice-" + digest([ctx.user,ctx.token]), {
                        "recipient":ctx.get("request", key)["owner"], "kind":"request-outcome",
                        "subjectId": key, "outcome":result["state"], "status":"pending"})
                if op == "O04":
                    db.executemany("DELETE FROM sessions WHERE principal=?",
                                   [(user,) for user in result["invalidateSessionsFor"]])
                if op in {"A31", "P03"}:
                    from v1_origins import remember
                    remember(ctx, replay_id, binding, result)
                if op in {"H04", "H05", "H07"}:
                    ctx.save("adminReplay", replay_id, dict(instance=data["instance"], binding=binding,
                             result=canonical(result)), global_scope=True)
                if mutating and op not in {"A31", "P03"}:
                    db.execute("INSERT INTO receipts VALUES(?,?,?,?)", (ctx.user, token, binding, canonical(result)))
            if linking and durable is None:
                # The instance backup excludes transport receipts. Keep only the
                # actor-scoped token digest and intent fingerprint on the request.
                from v1_requests import remember_link_replay
                remember_link_replay(ctx, result["id"], replay_id, binding)
            if inspection and op == "W11":
                for item in result["items"]:
                    if "canSubmit" in item:
                        item["canSubmit"] = False
            if inspection and op == "O01":
                result = {
                    "id": ctx.user, "kind": "agent", "controller": result["controller"],
                    "founder": False, "domain": domain, "ceiling": result["ceiling"],
                    "sessionMode": "inspection", "supervisor": True,
                    "actions": sorted(INSPECTION_OPERATIONS.intersection(result["actions"])),
                    "ceilings": {key: value for key, value in result["ceilings"].items()
                                 if key in INSPECTION_OPERATIONS},
                }
        if op == "O03":
            target = result["id"]
        audit(200)
        db.commit()
        return result
    except Exception as error:
        db.rollback()
        audit(error.status if isinstance(error, Problem) else 400 if isinstance(error, (KeyError, ValueError, TypeError)) else 503)
        raise
    finally:
        db.close()


if __name__ == "__main__":
    os.umask(0o077)
    try:
        result = run(json.load(sys.stdin))
        print("200")
        if hasattr(result, "write"):  # A whole export stands on the disk.
            sys.stdout.flush()
            result.write(sys.stdout.buffer)
        else:
            print(canonical(result))
    except Problem as error:
        print(error.status)
        print(canonical({"error": str(error)}))
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
        print('400\n{"error":"Invalid input."}')

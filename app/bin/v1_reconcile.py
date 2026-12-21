"""Reconcile a verified O26 preview into a fresh private instance, offline."""

import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import secrets
import sqlite3
import sys
from tempfile import TemporaryDirectory
from zipfile import BadZipFile

from recovery import RecoveryError, confirm_publication, new_path, pause_open_missions, php
from recovery import publish_instance, sync_directory
from v1_accounts import bind_recovered_key
from v1_core import Context, Problem, canonical, connect, field, identifier, require
from v1_maintenance import APPLICATION, LEGACY, REQUESTS, SCHEMAS, describe_file, endpoint
from v1_maintenance import expected_hash, legacy_state, private, reference, repository
from v1_maintenance import staged_backup, write_private
from v1_programmes import LIVE_JOBS, pause_plan, replacement
from v1_workers import stop_attempt


FORMAT = "os-v1-reconciliation/1"
FIELDS = {"format", "authority", "source", "preview", "backup", "backupSha256",
          "currentBackup", "currentSha256", "target", "actors"}
OP = "backup:reconcile"
FOUNDER = {"id": "founder", "kind": "human", "founder": True}
REASON = "Recovery: review restored work and outstanding usage before resuming."


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate recovery input field.")
        result[key] = value
    return result


def distinct(*paths):
    require(all(not left.is_relative_to(right) and not right.is_relative_to(left)
                for index, left in enumerate(paths) for right in paths[index + 1:]),
            "Use separate source, preview, approval and destination paths.")


def read_approval(path, sha256):
    require(path.is_absolute() and path.resolve() == path, "Use a canonical approval path.")
    private(path.parent, directory=True)
    private(path)
    with path.open("rb") as stream:
        raw = stream.read(1024 * 1024 + 1)
    require(len(raw) <= 1024 * 1024 and hashlib.sha256(raw).hexdigest() == sha256,
            "Approval digest differs or approval is too large.", 409)
    plan = json.loads(raw, object_pairs_hook=unique_fields)
    require(isinstance(plan, dict) and plan.keys() == FIELDS and plan["format"] == FORMAT,
            "Unsupported reconciliation approval.")
    field(plan, "authority", 512)
    actors = plan["actors"]
    require(isinstance(actors, list), "Provide an explicit actor list.")
    principals = set()
    for actor in actors:
        require(isinstance(actor, dict) and actor.keys() == {"id", "identityRef"}, "Invalid recovery actor.")
        principal = identifier(actor["id"])
        identifier(actor["identityRef"])
        require(principal not in principals, "Duplicate recovery actor.")
        principals.add(principal)
    return plan


def verify_preview(preview, sha256, manifest):
    private(preview, directory=True)
    receipt = preview / "RECONCILIATION.json"
    private(receipt)
    with receipt.open("rb") as stream:
        result = json.loads(stream.read(1024 * 1024 + 1), object_pairs_hook=unique_fields)
    require(isinstance(result, dict) and result.get("status") == "restricted"
            and result.get("scope") == "instance" and result.get("mode") == "restore"
            and result.get("sha256") == sha256 and result.get("manifest") == manifest,
            "Preview does not match the independently verified restore backup.", 409)
    for name in SCHEMAS:
        path = preview / (name + ".snapshot")
        private(path)
        require(describe_file(path) == manifest["members"][name], "Preview member differs.", 409)
    return field(result, "authority", 512)


def verify_import_lineage(db):
    # Page receipts and item bindings are immutable. Shared request bindings can change.
    for table in ("import_pages", "import_items"):
        missing = db.execute(f"""
            SELECT * FROM main.{table} EXCEPT SELECT * FROM checkpoint.{table} LIMIT 1
        """).fetchone()
        require(missing is None, "Current checkpoint lacks recovery backup import pages or bindings.", 409)
    missing = db.execute("""
        SELECT id, dimensions FROM main.targets AS target
        WHERE EXISTS (SELECT 1 FROM main.import_items WHERE target_id = target.id)
        EXCEPT SELECT id, dimensions FROM checkpoint.targets LIMIT 1
    """).fetchone()
    require(missing is None, "Current checkpoint lacks recovery backup import targets.", 409)

    # Cursors are opaque. An import can advance only along preserved pages from
    # the initial JSON null cursor to an unused cursor or a terminal JSON null.
    for schema in ("main", "checkpoint"):
        for programme, revision, next_cursor, done in db.execute(
                f"SELECT programme, revision, next_cursor, done FROM {schema}.imports"):
            scope = (programme, revision)
            pages = {cursor: (following, items, receipt) for cursor, following, items, receipt in db.execute(f"""
                SELECT cursor, next_cursor, page_input, receipt FROM {schema}.import_pages
                WHERE programme=? AND revision=?
            """, scope)}
            bindings = dict(db.execute(f"""
                SELECT item_key, dimensions FROM {schema}.import_items
                JOIN {schema}.targets ON targets.id = import_items.target_id
                WHERE programme=? AND revision=?
            """, scope))
            cursor, completed, seen = "null", False, set()
            imported = set()
            while cursor in pages and cursor not in seen:
                seen.add(cursor)
                cursor, page_input, receipt = pages[cursor]
                completed = cursor == "null"
                items = json.loads(page_input)
                previous_count = len(imported)
                for key, dimensions in items:
                    require(key in bindings and bindings[key] == dimensions,
                            "Import page does not match its item bindings and targets.", 409)
                    imported.add(key)
                added = len(imported) - previous_count
                expected = {"nextCursor": json.loads(cursor), "done": completed,
                            "added": added, "skipped": len(items) - added}
                # Match the request store's JSON encoding, including numeric and boolean types.
                require(receipt == json.dumps(expected, ensure_ascii=True, sort_keys=True, separators=(",", ":")),
                        "Import page receipt does not match the ordered import.", 409)
                if completed:
                    break
            require(seen and len(seen) == len(pages) and (completed or cursor not in seen)
                    and (cursor, int(completed)) == (next_cursor, done),
                    "Invalid import page continuity or checkpoint cursor.", 409)
            require(imported == bindings.keys(), "Import bindings lack a committed page.", 409)


def verify_lineage(base, current):
    # Current records can supersede earlier decisions. Immutable history must still belong to this store.
    for name, tables in ((APPLICATION, ("history",)), (REQUESTS, ("revisions", "events"))):
        with closing(sqlite3.connect((base / name).as_uri() + "?mode=ro", uri=True)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("ATTACH DATABASE ? AS checkpoint", ((current / name).as_uri() + "?mode=ro",))
            for table in tables:
                missing = db.execute(f"SELECT * FROM main.{table} EXCEPT SELECT * FROM checkpoint.{table} LIMIT 1")
                require(missing.fetchone() is None, "Current checkpoint lacks recovery backup history.", 409)
            if name == REQUESTS:
                verify_import_lineage(db)
    old = legacy_state((base / LEGACY).read_bytes()) or {}
    new = legacy_state((current / LEGACY).read_bytes()) or {}
    history = old.get("history", [])
    require(new.get("version", 0) >= old.get("version", 0)
            and new.get("history", [])[:len(history)] == history,
            "Current checkpoint lacks legacy recovery history.", 409)


def hold_work(ctx):
    stopped = paused = 0
    for _, job in list(ctx.scan("job", global_scope=True)):
        if job["status"] not in LIVE_JOBS:
            continue
        scoped = Context(ctx.db, ctx.home, FOUNDER, "O16", job["domain"], now=ctx.now)
        if job.get("kind") == "acquisition":
            stop_attempt(scoped, job, job["attempts"][-1], REASON)
        else:
            replacement(scoped, "job", job, status="stopped", stopReason=REASON, retryAllowed=False)
        stopped += 1
    for _, plan in list(ctx.scan("plan", status="approved", global_scope=True)):
        scoped = Context(ctx.db, ctx.home, FOUNDER, "A06", plan["domain"], now=ctx.now)
        previous = scoped.get("planPause", plan["programmeId"], optional=True)
        if not previous or previous["status"] != "paused" or not previous["founder"]:
            # Replace non-founder holds with a founder hold using the same pause payload.
            if previous and previous["status"] == "paused":
                replacement(scoped, "planPause", previous, until=None, protected=True,
                            actorId=ctx.user, founder=True)
            else:
                pause_plan(scoped, {"id": plan["id"], "revision": plan["revision"], "reason": REASON})
            paused += 1
    return stopped, paused


def write_synced(path, raw):
    with write_private(path) as output:
        output.write(raw)
        output.flush()
        os.fsync(output.fileno())


def prepare(stage, checkpoint, actors):
    php(stage, "init")
    php(stage, "restore", checkpoint / LEGACY)
    legacy_paused = pause_open_missions(stage)
    requests = stage / "requests"
    requests.mkdir(mode=0o700)
    for filename, destination in ((APPLICATION, stage / APPLICATION), (REQUESTS, requests / REQUESTS)):
        (checkpoint / filename).rename(destination)

    keys = stage / "keys" / "recovered"
    keys.mkdir(mode=0o700)
    with closing(connect(stage)) as db:
        ctx = Context(db, stage, FOUNDER, OP)
        db.execute("BEGIN IMMEDIATE")
        stopped, paused = hold_work(ctx)
        issued = {}
        for actor in actors:
            principal = actor["id"]
            key = secrets.token_hex(32).encode("ascii")
            bind_recovered_key(ctx, principal, actor["identityRef"], hashlib.sha256(key).hexdigest())
            key_file = keys / (principal + ".key")
            write_synced(key_file, key)
            issued[principal] = key_file.relative_to(stage).as_posix()
        db.commit()
        check = repository(Context(db, stage, {"id": "local", "kind": "operator"}, "O23"), {})
    return {"keys": issued, "legacyMissionsPaused": legacy_paused, "jobsStopped": stopped,
            "programmesPaused": paused, "repositoryRevision": check["revision"]}


def reconcile(approval, approval_sha):
    plan = read_approval(approval, expected_hash(approval_sha))
    source = Path(field(plan, "source"))
    require(source.is_absolute() and source.name and source.resolve() == source, "Use a canonical source path.")
    home = os.environ.get("OS_PRIVATE_HOME")
    require(home is None or home == str(source), "OS_PRIVATE_HOME differs from the approved source.")
    preview = endpoint(plan, "preview", source)
    target = endpoint(plan, "target", source)
    base_archive = endpoint(plan, "backup", source)
    current_archive = endpoint(plan, "currentBackup", source)
    for path in (approval, base_archive, current_archive):
        distinct(source, preview, target, path)
    new_path(target)
    base_sha = expected_hash(plan["backupSha256"])
    current_sha = expected_hash(plan["currentSha256"])
    with reference(target.parent) as schemas, TemporaryDirectory(prefix=".reconcile-", dir=target.parent) as tmp:
        work = Path(tmp)
        stage = work / "instance"
        base = work / "base"
        current = work / "current"
        base.mkdir(mode=0o700)
        current.mkdir(mode=0o700)
        with staged_backup(base_archive, base_sha, base, schemas) as manifest:
            preview_authority = verify_preview(preview, base_sha, manifest)
        with staged_backup(current_archive, current_sha, current, schemas):
            verify_lineage(base, current)
            result = prepare(stage, current, plan["actors"])
        result.update(format=FORMAT, status="offline", authority=plan["authority"],
                      previewAuthority=preview_authority, approvalSha256=approval_sha,
                      backupSha256=base_sha, currentSha256=current_sha)
        write_synced(stage / "RECOVERY.json", (canonical(result) + "\n").encode())
        for path in stage.rglob("*"):
            if path.is_file():
                with path.open("rb") as stream:
                    os.fsync(stream.fileno())
        for directory in (stage / "keys/recovered", stage / "keys", stage / "requests", stage / "data", stage):
            sync_directory(directory)
        publish_instance(stage, target)
        confirm_publication(target.parent)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approval", required=True, type=Path)
    parser.add_argument("--sha256", required=True, help="Independently recorded SHA-256 of the approved JSON.")
    args = parser.parse_args()
    os.umask(0o077)
    try:
        result = reconcile(args.approval, args.sha256)
    except (Problem, RecoveryError) as error:
        print(f"Reconciliation failed: {error}", file=sys.stderr)
        return 1
    except (OSError, sqlite3.Error, BadZipFile, ValueError, RecursionError, KeyError, TypeError):
        print("Reconciliation failed: invalid or unavailable recovery data or destination.", file=sys.stderr)
        return 1
    print(canonical(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())

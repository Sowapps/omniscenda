"""Preserve private composition media alongside an O24/O26 recovery pair."""

import argparse
from contextlib import closing, contextmanager
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from zipfile import BadZipFile, ZIP_STORED, ZipFile, ZipInfo

from recovery import RecoveryError, confirm_publication, new_path, publish_instance, sync_directory
from v1_assets import KIND, MAX_BYTES, opened, read_blob
from v1_composition import walk
from v1_core import Problem, canonical, field, require
from v1_maintenance import APPLICATION, SCHEMAS, describe_file, endpoint, expected_hash
from v1_maintenance import file_digest, private, reference, staged_backup, write_private


FORMAT = "os-v1-media-backup/1"
INVENTORY = "media-inventory.json"
RECEIPT_LIMIT = 1024 * 1024
ZIP_MODE = stat.S_IFREG | 0o600


def reference_key(domain, pointer, id_field="id"):
    key, revision = pointer[id_field], pointer["revision"]
    require(isinstance(key, str) and key and type(revision) is int and revision > 0,
            "Invalid media reference.", 409)
    return domain, key, revision


def inventory(path):
    uri = path.as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        rows = list(db.execute("""
            SELECT kind, id, revision, content FROM history
            WHERE kind IN (?, 'media_edition', 'proposal') ORDER BY kind, id, revision
        """, (KIND,)))

    custody, editions, proposals, objects = {}, {}, [], {}
    for kind, key, revision, raw in rows:
        row = json.loads(raw)
        ref = reference_key(row["domain"], row)
        require(ref[1:] == (key, revision), "Media history metadata differs.", 409)
        if kind == KIND:
            sha = expected_hash(row["sha256"])
            size = row["size"]
            require(type(size) is int and 0 < size <= MAX_BYTES
                    and row["status"] in ("authorized", "restricted"), "Invalid custody metadata.", 409)
            entry = objects.setdefault(sha, {"bytes": size, "sources": []})
            require(entry["bytes"] == size, "Conflicting custody sizes for one digest.", 409)
            entry["sources"].append({"domain": ref[0], "id": key, "revision": revision})
            custody[ref] = row
        elif kind == "media_edition":
            renditions = row["renditions"]
            require(isinstance(renditions, dict) and renditions, "Missing media renditions.", 409)
            editions[ref] = renditions
        elif row.get("composition") is not None:
            proposals.append((ref[0], row["composition"]))

    for (domain, _, _), source in custody.items():
        parent = source.get("derivedFrom")
        if parent is not None:
            require(reference_key(domain, parent) in custody, "Missing parent custody revision.", 409)

    for (domain, _, _), renditions in editions.items():
        for rendition in renditions.values():
            source = custody.get(reference_key(domain, rendition["source"]))
            require(source is not None and source["status"] == "authorized"
                    and all(rendition[key] == source[key]
                            for key in ("size", "sha256", "mime", "dimensions", "evidence", "license")),
                    "Media rendition lacks matching custody.", 409)
            parent = rendition["derivedFrom"]
            if parent is None:
                require(source.get("derivedFrom") is None, "Missing parent rendition.", 409)
            else:
                upstream = editions.get(reference_key(domain, parent), {}).get(parent["rendition"])
                require(upstream is not None and upstream["source"] == source.get("derivedFrom"),
                        "Parent rendition lacks matching custody.", 409)

    for domain, attachment in proposals:
        figures = {node["key"]: node for node in walk(attachment["document"]["body"])
                   if node["kind"] == "figure"}
        bindings = attachment["media"]
        require(figures.keys() == bindings.keys(), "Composition lacks exact media bindings.", 409)
        for key, pin in bindings.items():
            node = figures[key]
            rendition = editions.get(reference_key(domain, pin, "assetId"), {}).get(pin["rendition"])
            require(rendition is not None and pin["assetId"] == node["source"]["asset_id"]
                    and pin["rendition"] == node["select"]["rendition"]
                    and pin["sha256"] == rendition["sha256"] and pin["evidence"] == rendition["evidence"],
                    "Composition pin lacks a matching rendition.", 409)
    return objects


@contextmanager
def private_input(path):
    # Check the inode before opening it for reading, including FIFOs and device nodes.
    with opened(path, os.O_PATH | os.O_NOFOLLOW) as fd:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid()
                and not info.st_mode & 0o077 and info.st_nlink == 1,
                "Owner-only recovery file required.", 409)
        with open(f"/proc/self/fd/{fd}", "rb") as stream:
            yield stream


def preview_binding(preview, backup_sha, manifest):
    private(preview, directory=True)
    with private_input(preview / "RECONCILIATION.json") as receipt:
        raw = receipt.read(RECEIPT_LIMIT + 1)
    require(len(raw) <= RECEIPT_LIMIT, "Restore receipt is too large.", 409)
    result = json.loads(raw)
    require(raw == canonical(result).encode() + b"\n"
            and result["status"] == "restricted" and result["scope"] == "instance"
            and result["mode"] in ("restore", "rollback") and result["sha256"] == backup_sha
            and result["manifest"] == manifest, "Restore receipt differs from the verified backup.", 409)
    field(result, "authority", 512)
    for name in SCHEMAS:
        with private_input(preview / (name + ".snapshot")) as stream:
            actual = {"bytes": os.fstat(stream.fileno()).st_size, "sha256": file_digest(stream)}
        require(actual == manifest["members"][name], "Restore snapshot differs from the verified backup.", 409)
    return hashlib.sha256(raw).hexdigest()


def write_synced(path, data):
    with write_private(path) as output:
        output.write(data)
        output.flush()
        os.fsync(output.fileno())


def add_member(package, name, data):
    member = ZipInfo(name)
    member.create_system = 3
    member.external_attr = ZIP_MODE << 16
    package.writestr(member, data)


def create(source, target, manifest, work):
    pending = work / "media.zip"
    with write_private(pending) as stream:
        with ZipFile(stream, "w", compression=ZIP_STORED) as package:
            add_member(package, INVENTORY, canonical(manifest).encode())
            for sha, entry in sorted(manifest["objects"].items()):
                data = read_blob(SimpleNamespace(home=source), sha)
                require(len(data) == entry["bytes"], "Custody byte count differs.", 409)
                add_member(package, "objects/" + sha, data)
        stream.flush()
        os.fsync(stream.fileno())
    receipt = describe_file(pending)
    os.link(pending, target)
    pending.unlink()
    confirm_publication(target.parent)
    return receipt


def restore(package_path, package_sha, target, manifest, work):
    stage = work / "snapshot"
    stage.mkdir(mode=0o700)
    objects = stage / "objects"
    objects.mkdir(mode=0o700)
    raw = canonical(manifest).encode()
    sizes = {INVENTORY: len(raw)}
    sizes.update({"objects/" + sha: entry["bytes"] for sha, entry in manifest["objects"].items()})
    with private_input(package_path) as stream:
        require(file_digest(stream) == package_sha, "Media backup digest differs.", 409)
        stream.seek(0)
        with ZipFile(stream) as package:
            members = package.infolist()
            require(sorted(item.filename for item in members) == sorted(sizes),
                    "Missing, duplicate or unexpected media members.", 409)
            require(all(item.file_size == sizes[item.filename]
                        and item.compress_type == ZIP_STORED and item.compress_size == item.file_size
                        and not item.flag_bits & 1 and item.external_attr == ZIP_MODE << 16
                        for item in members), "Invalid media member type, length or encoding.", 409)
            require(package.read(INVENTORY) == raw, "Media inventory differs from the backup or receipt.", 409)
            for sha in sorted(manifest["objects"]):
                data = package.read("objects/" + sha)
                require(len(data) == manifest["objects"][sha]["bytes"]
                        and hashlib.sha256(data).hexdigest() == sha, "Media bytes differ.", 409)
                write_synced(objects / sha, data)
        stream.seek(0)
        require(file_digest(stream) == package_sha, "Media backup changed during verification.", 409)
    write_synced(stage / INVENTORY, raw + b"\n")
    sync_directory(objects)
    sync_directory(stage)
    publish_instance(stage, target)
    confirm_publication(target.parent)
    return {"sha256": package_sha, "status": "restricted"}


def run(args):
    # Use the preview as the common exclusion root. It must remain an inert copy.
    preview = Path(args.preview)
    require(preview.is_absolute() and preview.resolve() == preview, "Use a canonical preview path.")
    paths = {name: endpoint(vars(args), name, preview) for name in ("backup", "target")}
    extra = "source" if args.action == "create" else "media_backup"
    paths[extra] = endpoint(vars(args), extra, preview)
    endpoints = list(paths.values())
    require(all(not left.is_relative_to(right) and not right.is_relative_to(left)
                for i, left in enumerate(endpoints) for right in endpoints[i + 1:]),
            "Use separate source, archive and destination paths.")
    if args.action == "create":
        private(paths["source"], directory=True)
    target = paths["target"]
    new_path(target)
    backup_sha = expected_hash(args.backup_sha256)
    with reference(target.parent) as schemas, TemporaryDirectory(prefix=".media-backup-", dir=target.parent) as tmp:
        work = Path(tmp)
        # Reuse the O25 checks against a pinned copy of the explicitly provided archive.
        backup_copy = work / "backup.zip"
        with private_input(paths["backup"]) as source, write_private(backup_copy) as output:
            while chunk := source.read(1024 * 1024):
                output.write(chunk)
        with staged_backup(backup_copy, backup_sha, work, schemas) as backup_manifest:
            manifest = {"format": FORMAT, "backupSha256": backup_sha,
                        "restoreReceiptSha256": preview_binding(preview, backup_sha, backup_manifest),
                        "objects": inventory(work / APPLICATION)}
        if args.action == "create":
            result = create(paths["source"], target, manifest, work)
        else:
            result = restore(paths["media_backup"], expected_hash(args.media_sha256), target, manifest, work)
    return dict(result, backupSha256=backup_sha, restoreReceiptSha256=manifest["restoreReceiptSha256"],
                objects=len(manifest["objects"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("create", "restore"):
        command = commands.add_parser(action)
        for option in ("backup", "backup-sha256", "preview", "target"):
            command.add_argument("--" + option, required=True)
        if action == "create":
            command.add_argument("--source", required=True, help="Quiescent private copy containing media/")
        else:
            command.add_argument("--media-backup", required=True)
            command.add_argument("--media-sha256", required=True)
    os.umask(0o077)
    try:
        result = run(parser.parse_args())
    except (Problem, RecoveryError) as error:
        print(f"Media recovery failed: {error}", file=sys.stderr)
        return 1
    except (OSError, sqlite3.Error, BadZipFile, ValueError, RecursionError, KeyError, TypeError, AttributeError):
        print("Media recovery failed: invalid or unavailable recovery data or destination.", file=sys.stderr)
        return 1
    print(canonical(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())

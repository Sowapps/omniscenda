"""Preserve route reservations for a strictly paired offline catalogue copy."""

import argparse
from itertools import chain
import os
from pathlib import Path
import re
import runpy
import stat
import tempfile
import unicodedata

delivery = runpy.run_path(str(Path(__file__).with_name("catalogue-delivery.py")))
Conflict = delivery["Conflict"]
require = delivery["require"]
encode = delivery["encode"]
decode = delivery["decode"]
sha = delivery["sha"]
matches = delivery["matches"]

LOCALES = {"fr", "en"}
PAGE_ID = re.compile(r"[A-Za-z0-9-]{1,64}")
FIELDS = {"byId", "bySlug", "aliases", "groups"}


def registry_map(value):
    # PHP serializes empty maps and consecutive integer keys as lists.
    require(isinstance(value, (dict, list)), "Invalid reservation map.")
    return {str(index): item for index, item in enumerate(value)} if isinstance(value, list) else value


def slug(value):
    if not isinstance(value, str) or not value:
        return False
    if unicodedata.normalize("NFC", value.lower()) != value:
        return False
    return all(token and all(unicodedata.category(char)[0] in "LMN" for char in token)
               for token in value.split("-"))


def legacy_group_id(value):
    return isinstance(value, str) and value.startswith("group-") and slug(value)


def validate_registry(paths, local_ids, visible_ids):
    require(paths.keys() == LOCALES or not paths and not visible_ids, "Incomplete or unknown reservation locales.")
    for locale, registry in paths.items():
        require(isinstance(registry, dict) and registry.keys() == FIELDS,
                f"Invalid reservation fields ({locale}).")
        by_id, by_slug, aliases, groups = (registry_map(registry[key]) for key in
                                            ("byId", "bySlug", "aliases", "groups"))
        require(visible_ids <= by_id.keys(), f"Missing visible route reservation ({locale}).")
        replacements = {}
        for identity, group in groups.items():
            require(legacy_group_id(identity) or matches(PAGE_ID, identity), "Invalid group identity.")
            require(identity not in local_ids and isinstance(group, dict)
                    and {"title", "slug", "members"} <= group.keys()
                    <= {"title", "slug", "members", "replaces"}, "Invalid or colliding group.")
            members = group["members"]
            require(isinstance(group["title"], str) and group["title"].strip()
                    and slug(group["slug"]) and by_id.get(identity) == group["slug"]
                    and isinstance(members, list) and all(matches(PAGE_ID, item) for item in members)
                    and len(set(members)) == len(members) >= 2 and not set(members) & groups.keys(),
                    "Invalid group reservation.")
            if "replaces" in group:
                old = group["replaces"]
                require(matches(PAGE_ID, identity) and legacy_group_id(old)
                        and not matches(PAGE_ID, old) and old not in local_ids and old not in replacements,
                        "Conflicting legacy group replacement.")
                replacements[old] = identity

        claims = {}
        canonical = ((path, identity) for identity, path in by_id.items())
        for path, identity in chain(canonical, aliases.items()):
            require(slug(path) and (matches(PAGE_ID, identity)
                    or isinstance(identity, str) and identity in groups), "Invalid path claim.")
            owner = replacements.get(identity, identity)
            require(claims.setdefault(path, owner) == owner, f"Conflicting path claims ({locale}).")
        for path, identity in by_slug.items():
            require(isinstance(identity, str) and path in claims
                    and claims[path] == replacements.get(identity, identity),
                    f"Inconsistent reverse path claim ({locale}).")


def read_private(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        require(stat.S_ISREG(before.st_mode) and before.st_uid == os.geteuid()
                and before.st_mode & 0o077 == 0, "Expected an owner-only regular private input.")
        raw = stream.read()
        after = os.fstat(stream.fileno())
        require((before.st_ctime_ns, before.st_size) == (after.st_ctime_ns, after.st_size),
                "Private input changed during read.")
        return raw


def paired(args):
    manifest, _, entries = delivery["load_inventory"](args.catalogue)
    require(sha(manifest) == args.inventory_sha256, "Inventory pin mismatch.")
    raw = read_private(args.snapshot)
    require(sha(raw) == args.snapshot_sha256, "Snapshot pin mismatch.")
    snapshot = decode(raw)
    events = delivery["projection"](snapshot)
    local_ids = snapshot["localArticleIds"]
    require(all(matches(delivery["ARTICLE_ID"], identity) for identity in local_ids)
            and len(set(local_ids)) == len(local_ids), "Invalid local article identities.")
    require(not snapshot["legacyOverlays"], "Legacy overlays need separate reconciliation.")
    require(entries.keys() == snapshot["catalog"].keys(), "Catalogue and snapshot identities differ.")
    for identity, (_, entry) in entries.items():
        projected = {"article": snapshot["catalog"][identity],
                     "versions": snapshot["catalogVersions"][identity],
                     "history": events.get(identity, [])}
        require(encode(entry) == encode(projected), "Catalogue and snapshot records differ.")
    paths = snapshot["reservedPaths"]
    validate_registry(paths, set(local_ids), entries.keys())
    sidecar = {"version": 1, "inventorySha256": args.inventory_sha256,
               "snapshotSha256": args.snapshot_sha256, "reservedPaths": paths}
    replay = {**snapshot,
              "catalog": {identity: entry["article"] for identity, (_, entry) in entries.items()},
              "catalogVersions": {identity: entry["versions"] for identity, (_, entry) in entries.items()}}
    return encode(sidecar), replay


def write_once(path, data, args):
    parent = path.parent.resolve(strict=True)
    require(not parent.is_relative_to(args.catalogue.resolve()),
            "Choose a private output outside the distribution.")
    require(path.resolve() != args.snapshot.resolve(), "Output would overlap the snapshot.")
    path = parent / path.name
    info = parent.stat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid() and info.st_mode & 0o077 == 0,
            "Expected an owner-only output directory.")

    with tempfile.NamedTemporaryFile(dir=parent, prefix=".catalogue-routes-") as pending:
        pending.write(data)
        pending.flush()
        os.fsync(pending.fileno())
        try:
            os.link(pending.name, path)
        except FileExistsError:
            require(read_private(path) == data, "Output already has different contents.")

    fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("capture", "verify", "restore"))
    parser.add_argument("--catalogue", type=Path, required=True)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--inventory-sha256", required=True)
    parser.add_argument("--snapshot-sha256", required=True)
    parser.add_argument("--sidecar", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if (args.action == "restore") != (args.output is not None):
        parser.error("--output is required for restore and exclusive to that action")
    try:
        sidecar, replay = paired(args)
        require(not args.sidecar.resolve().is_relative_to(args.catalogue.resolve())
                and args.sidecar.resolve() != args.snapshot.resolve(),
                "Keep the sidecar separate from the distribution and snapshot.")
        if args.action == "capture":
            write_once(args.sidecar, sidecar, args)
        else:
            saved = read_private(args.sidecar)
            require(saved == sidecar, "Sidecar is corrupt or does not match the pinned inputs.")
            if args.action == "restore":
                require(args.output.resolve() != args.sidecar.resolve(),
                        "Output would overlap the sidecar.")
                replay["reservedPaths"] = decode(saved)["reservedPaths"]
                write_once(args.output, encode(replay), args)
        print(encode({"action": args.action, "sidecarSha256": sha(sidecar)}).decode(), end="")
    except Conflict as exc:
        parser.exit(2, f"Catalogue routes conflict: {exc}\n")
    except (OSError, ValueError, RecursionError):
        parser.exit(2, "Catalogue routes failed while reading or writing local files.\n")


if __name__ == "__main__":
    main()

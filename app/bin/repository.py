r"""Build and read a private, versioned repository of page packages offline.

Keep this script beside the trusted page-package.py from the platform. Use
Python 3 on a POSIX local filesystem. Copy the closed repository directory and
both scripts to read it elsewhere. Run these commands from the platform root.

  python3 -B bin/repository.py add COPY edition.json extract.json
  python3 -B bin/repository.py verify COPY --expected-index INDEX_SHA256
  python3 -B bin/repository.py impact COPY --source-url URL --expected-index INDEX_SHA256
  python3 -B bin/repository.py impact COPY --asset-id ID --expected-index INDEX_SHA256
  python3 -B bin/repository.py restore COPY PACKAGE_SHA256 recovered.json
  python3 -B bin/repository.py compare COPY PACKAGE_SHA256 --file original.json
  python3 -B bin/repository.py compare COPY OLD_SHA256 --digest NEW_SHA256
  python3 -B bin/repository.py notice COPY OLD_SHA256 obsolete \
      --at 2026-12-19T20:00:00Z --reason "Corrected export" \
      --reference "Operator receipt 12" --replacement NEW_SHA256

Use SHA-256 values from the JSON receipts. Record the current index SHA-256
through a trusted channel after each change. Check it on readback to detect
replacement or rollback of the whole index. Each restore verifies the store
and creates a fresh file. The result preserves package contents and ordering,
with normalized JSON formatting. Use page-package.py to render or extract
media from the recovered package. Exit 0 on success, 1 on refusal, and 2 for
invalid command syntax. A successful comparison can report differences.

Feed only authorized v1/v2/v3 page exports to a trusted local directory with
cooperating writers. The edition scope covers the producer's supplied
exportable inventory. This tool cannot derive a selection that was never
supplied, check source originals, prove current rights, or authorize release.
Comparisons report observed absences separately from operator notices. A
notice applies to an exact package digest. Record it for every affected
package. Notices block subsequent restore of those digests. Retained blobs
and earlier copies remain in private custody. Indexes contain export metadata.
Keep the directory private and outside any distribution or Git staging scope.
Verification reads all indexed versions in memory. An interrupted write can
leave unreferenced blobs or temporary files. Retry with the same inputs.
"""

import argparse
import base64
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import stat
import sys
import tempfile
from types import SimpleNamespace


HEADER = ("schema_version", "lang", "edition", "selection")
PAGE_METADATA = ("id", "subject_id", "title", "lang", "revision")
STATUSES = ("obsolete", "withdrawn")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def digest(value):
    require(isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value),
            "expected a lowercase SHA-256 digest")
    return value


def encode(value):
    return (json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                       separators=(",", ":")) + "\n").encode("utf-8")


def decode(verifier, data):
    return json.loads(data.decode("utf-8"), object_pairs_hook=verifier.unique_object,
                      parse_constant=verifier.invalid_number)


def read_regular(path):
    flags = os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW
    with os.fdopen(os.open(path, flags), "rb") as handle:
        before = os.fstat(handle.fileno())
        require(stat.S_ISREG(before.st_mode), "expected a regular file")
        data = handle.read()
        after = os.fstat(handle.fileno())
    require((before.st_size, before.st_mtime_ns, before.st_ctime_ns) ==
            (after.st_size, after.st_mtime_ns, after.st_ctime_ns),
            "file changed during read")
    return data


def sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic_write(path, data, *, replace=False):
    fd, temporary = tempfile.mkstemp(prefix=".repository-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if replace:
            os.replace(temporary, path)
        else:
            os.link(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)
    sync_directory(path.parent)


def write_index(root, state, *, replace):
    seal = sha256(encode(state))
    atomic_write(root / "repository.json", encode({**state, "index_sha256": seal}),
                 replace=replace)
    return seal


@contextmanager
def locked_repository(root, *, write=False, create=False):
    if create:
        root.mkdir(mode=0o700, exist_ok=True)
        sync_directory(root.parent)
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX if write else fcntl.LOCK_SH)
        objects = root / "objects"
        index = root / "repository.json"
        if create and not index.exists() and not index.is_symlink():
            objects.mkdir(mode=0o700, exist_ok=True)
            require(not objects.is_symlink() and not any(objects.iterdir()),
                    "missing index for a nonempty object store")
            os.fsync(fd)
            write_index(root, {"repository_version": 1, "packages": {}, "notices": {}},
                        replace=False)
        require(stat.S_ISDIR(objects.lstat().st_mode), "expected an objects directory")
        yield
        if write:
            os.fsync(fd)
    finally:
        os.close(fd)


def read_object(root, key):
    data = read_regular(root / "objects" / digest(key))
    require(sha256(data) == key, "object checksum mismatch")
    return data


def install_objects(root, objects):
    for key, data in objects.items():
        path = root / "objects" / key
        try:
            require(read_object(root, key) == data, "object bytes disagree")
        except FileNotFoundError:
            atomic_write(path, data)
    # A previous attempt may have linked a blob before syncing the directory.
    sync_directory(root / "objects")


def item_index(item):
    return {key: item[key] for key in ("lang", "context_lang", "refs") if key in item}


def page_index(verifier, page, ancestors, key):
    nodes = []
    for path, node in verifier.walk_nodes(page["body"], ancestors):
        nodes.append({
            "node_path": list(path),
            "kind": node["kind"],
            "lang": node.get("lang"),
            "source_ids": node.get("refs", []),
            "items": [item_index(item) for item in node.get("items", [])],
            "media_url": node.get("media", {}).get("url"),
        })
    return {
        **{field: page[field] for field in PAGE_METADATA},
        "object_sha256": key,
        "content_sha256": verifier.checksum({key: value for key, value in page.items() if key != "edition"}),
        "source_ids": [source["id"] for source in page["sources"]],
        "nodes": nodes,
    }


def package_entry(verifier, package):
    ancestors = tuple(package["selection"]["node_path"][:-1])
    pages, media, objects = [], [], {}
    for page in package["pages"]:
        data = encode(page)
        key = sha256(data)
        objects[key] = data
        pages.append(page_index(verifier, page, ancestors, key))
    for rendition in package["media"]:
        objects[rendition["sha256"]] = base64.b64decode(rendition["base64"])
        media.append({key: value for key, value in rendition.items() if key != "base64"})
    return {
        **{key: package[key] for key in HEADER},
        "pages": pages,
        "media": media,
        "omissions": package["omissions"],
    }, objects


def reconstruct(verifier, root, entry, key):
    verifier.object_fields(entry, (*HEADER, "pages", "media", "omissions"))
    pages = [decode(verifier, read_object(root, row["object_sha256"])) for row in entry["pages"]]
    media = [
        {**row, "base64": base64.b64encode(read_object(root, row["sha256"])).decode("ascii")}
        for row in entry["media"]
    ]
    package = {
        **{field: entry[field] for field in HEADER},
        "pages": pages,
        "media": media,
        "omissions": entry["omissions"],
        "manifest": {
            "pages": [{field: row[field] for field in ("id", "revision", "source_ids")}
                      for row in entry["pages"]],
            "media": [{field: row[field] for field in ("url", "size", "sha256")} for row in media],
            "sha256": key,
        },
    }
    verifier.verify(package, expected_digest=key)
    rebuilt, _ = package_entry(verifier, package)
    require(encode(rebuilt) == encode(entry), "index disagrees with package")
    return package


def selection_key(record):
    selection = record["selection"]
    return record["lang"], selection["scope"], selection["page_id"], tuple(selection["node_path"])


def agree(index, key, value, message):
    require(index.setdefault(key, value) == value, message)


def check_page_views(verifier, views):
    headers, paths, observations, sources = {}, {}, {}, {}
    complete = None
    extracts = []
    for page, selected, omissions in views:
        header = {field: page[field] for field in PAGE_METADATA}
        agree(headers, page["id"], encode(header), "overlapping page metadata disagree")
        if not selected:
            require(complete is None or verifier.checksum(complete) == verifier.checksum(page),
                    "overlapping full pages disagree")
            complete = page
        else:
            extracts.append(page["sources"])

        for source in page["sources"]:
            agree(sources, source["id"], encode(source), "overlapping source descriptors disagree")
        for path, node in verifier.walk_nodes(page["body"], selected[:-1]):
            children = tuple(child["key"] for child in node.get("children", []))
            projected = {key: value for key, value in node.items() if key != "children"}
            if "children" in node:
                projected["children"] = list(children)
            signature = verifier.checksum([projected, node["key"] in omissions])
            agree(observations, path, (signature, children), "overlapping nodes disagree")
            for end, segment in enumerate(path, 1):
                agree(paths, segment, path[:end], "overlapping node paths disagree")

    for path in paths.values():
        parent = observations.get(path[:-1])
        require(parent is None or path[-1] in parent[1], "extract contradicts a parent node")
    if complete is not None:
        full_paths = {path for path, _ in verifier.walk_nodes(complete["body"])}
        require(observations.keys() <= full_paths, "extract lies outside the complete page")
        for selected_sources in extracts:
            ids = {row["id"] for row in selected_sources}
            require(selected_sources == [row for row in complete["sources"] if row["id"] in ids],
                    "extract sources disagree with the complete page")


def check_coherence(verifier, packages):
    groups = defaultdict(list)
    for package in packages.values():
        groups[package["schema_version"], package["edition"], package["lang"]].append(package)
    for group in groups.values():
        edition_pages = None
        selections, renditions, views = set(), {}, defaultdict(list)
        for package in group:
            slot = selection_key(package)
            require(slot not in selections, "conflicting packages for the same edition and selection")
            selections.add(slot)
            if slot[1] == "edition":
                edition_pages = {page["id"] for page in package["pages"]}
            for row in package["media"]:
                agree(renditions, row["url"], encode(row), "overlapping media renditions disagree")
            omissions = defaultdict(set)
            for row in package["omissions"]:
                omissions[row["page_id"]].add(row["node_key"])
            for page in package["pages"]:
                views[page["id"]].append((page, slot[3], omissions[page["id"]]))
        require(edition_pages is None or views.keys() <= edition_pages,
                "selected page is outside the complete edition")
        for page_views in views.values():
            check_page_views(verifier, page_views)


def check_notices(verifier, state):
    packages, notices = state["packages"], state["notices"]
    successors = {}
    for key, history in notices.items():
        require(key in packages and isinstance(history, list) and 1 <= len(history) <= 2,
                "invalid notice history")
        previous = None
        for row in history:
            verifier.object_fields(row, ("status", "at", "reason", "reference", "replacement"))
            require(row["status"] in STATUSES, "invalid notice status")
            for field in ("at", "reason", "reference"):
                require(isinstance(row[field], str) and row[field].strip(), "missing notice details")
            require(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", row["at"]),
                    "notice time must be UTC, as YYYY-MM-DDTHH:MM:SSZ")
            datetime.fromisoformat(row["at"][:-1] + "+00:00")
            if previous is not None:
                require(previous["status"] == "obsolete" and row["status"] == "withdrawn"
                        and previous["at"] <= row["at"], "invalid notice transition")
            replacement = row["replacement"]
            if replacement is not None:
                require(row["status"] == "obsolete" and replacement != key and replacement in packages
                        and selection_key(packages[key]) == selection_key(packages[replacement]),
                        "replacement must be another package for the same selection and language")
                successors[key] = replacement
            previous = row
    for start in successors:
        seen = set()
        key = start
        while key in successors:
            require(key not in seen, "cyclic replacement notices")
            seen.add(key)
            key = successors[key]


def load_repository(verifier, root, expected_index):
    stored = decode(verifier, read_regular(root / "repository.json"))
    verifier.object_fields(stored, ("repository_version", "packages", "notices", "index_sha256"))
    seal = digest(stored.pop("index_sha256"))
    require(sha256(encode(stored)) == seal, "index checksum mismatch")
    require(expected_index is None or seal == digest(expected_index), "unexpected index checksum")
    require(type(stored["repository_version"]) is int and stored["repository_version"] == 1,
            "unsupported repository version")
    require(all(isinstance(stored[key], dict) for key in ("packages", "notices")), "invalid repository index")
    packages = {key: reconstruct(verifier, root, entry, digest(key))
                for key, entry in stored["packages"].items()}
    check_coherence(verifier, packages)
    check_notices(verifier, stored)
    return stored, packages, seal


def read_package(verifier, path):
    package = decode(verifier, read_regular(path))
    verifier.verify(package)
    return package


def add_packages(verifier, root, state, packages, incoming, seal):
    objects, added = {}, []
    for package in incoming:
        key = package["manifest"]["sha256"]
        if key in packages:
            continue
        entry, pending = package_entry(verifier, package)
        state["packages"][key] = entry
        packages[key] = package
        objects.update(pending)
        added.append(key)
    if added:
        check_coherence(verifier, packages)
        install_objects(root, objects)
        seal = write_index(root, state, replace=True)
    return {"index_sha256": seal, "added": added,
            "packages": list(dict.fromkeys(package["manifest"]["sha256"] for package in incoming))}


def changes(before, after):
    """Compare indexed page IDs, node paths, sources and media within a selection."""
    old_pages = {row["id"]: row for row in before["pages"]}
    new_pages = {row["id"]: row for row in after["pages"]}
    result = []
    for field in ("edition", "schema_version"):
        if before[field] != after[field]:
            result.append({"code": f"{field}_changed"})
    if list(old_pages) != list(new_pages):
        result.append({"code": "page_inventory_changed"})
    for key in sorted(old_pages.keys() - new_pages.keys()):
        result.append({"code": "page_absent", "page_id": key})
    for key in sorted(new_pages.keys() - old_pages.keys()):
        result.append({"code": "page_added", "page_id": key})
    for key in sorted(old_pages.keys() & new_pages.keys()):
        old, new = old_pages[key], new_pages[key]
        old_nodes = {tuple(node["node_path"]) for node in old["nodes"]}
        new_nodes = {tuple(node["node_path"]) for node in new["nodes"]}
        missing_sources = sorted(set(old["source_ids"]) - set(new["source_ids"]))
        if old["content_sha256"] != new["content_sha256"]:
            result.append({"code": "page_changed", "page_id": key,
                           "previous_revision": old["revision"], "current_revision": new["revision"]})
        if missing_sources:
            result.append({"code": "sources_absent", "page_id": key, "source_ids": missing_sources})
        if old_nodes - new_nodes:
            result.append({"code": "nodes_absent", "page_id": key,
                           "node_paths": [list(path) for path in sorted(old_nodes - new_nodes)]})
    new_media = {(row["url"], row["sha256"]) for row in after["media"]}
    for row in before["media"]:
        if (row["url"], row["sha256"]) not in new_media:
            result.append({"code": "rendition_absent", "url": row["url"], "sha256": row["sha256"]})
    for row in after["omissions"]:
        if row not in before["omissions"]:
            result.append({"code": "new_omission", **row})
    return result


def compare(verifier, state, before_key, args):
    history = state["notices"]
    before = state["packages"][before_key]
    if args.file is not None:
        package = read_package(verifier, args.file)
        after_key = package["manifest"]["sha256"]
        after, _ = package_entry(verifier, package)
    else:
        after_key = digest(args.digest)
        require(after_key in state["packages"], "unknown comparison package")
        after = state["packages"][after_key]
    compatible = selection_key(before) == selection_key(after)
    return {
        "previous": before_key, "current": after_key,
        "previous_notices": history.get(before_key, []), "current_notices": history.get(after_key, []),
        "status": "identical" if before_key == after_key else "changed" if compatible else "incompatible_selection",
        "changes": changes(before, after) if compatible and before_key != after_key else [],
    }


def apply_notice(verifier, root, state, key, args, seal):
    history = state["notices"].setdefault(key, [])
    row = {field: getattr(args, field) for field in ("status", "at", "reason", "reference", "replacement")}
    if row not in history:
        history.append(row)
        check_notices(verifier, state)
        seal = write_index(root, state, replace=True)
    return {"package_sha256": key, "index_sha256": seal, "notices": history}


def impact(packages, notices, args):
    """Find exact original URLs across pages or one asset across all its renditions."""
    found = []
    for key, package in packages.items():
        sources = [{"page_id": page["id"], "source_id": ref["id"]}
                   for page in package["pages"] for ref in page["sources"]
                   if ref["url"] == args.source_url]
        assets = [{"asset_id": row["asset_id"], "sha256": row["sha256"]}
                  for row in package["media"] if row["asset_id"] == args.asset_id]
        if sources or assets:
            found.append({"package_sha256": key, "sources": sources, "renditions": assets,
                          "status": notices[key][-1]["status"] if key in notices else "no_notice"})
    return found


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("add", "verify", "restore", "compare", "notice", "impact"):
        action = sub.add_parser(command)
        action.add_argument("repository", type=Path)
        action.add_argument("--expected-index", metavar="SHA256")
        if command in ("restore", "compare", "notice"):
            action.add_argument("package_sha256")
        if command == "impact":
            target = action.add_mutually_exclusive_group(required=True)
            target.add_argument("--source-url")
            target.add_argument("--asset-id")
        elif command == "add":
            action.add_argument("files", nargs="+", type=Path)
        elif command == "restore":
            action.add_argument("destination", type=Path)
        elif command == "compare":
            target = action.add_mutually_exclusive_group(required=True)
            target.add_argument("--file", type=Path)
            target.add_argument("--digest", metavar="SHA256")
        elif command == "notice":
            action.add_argument("status", choices=STATUSES)
            action.add_argument("--at", required=True)
            action.add_argument("--reason", required=True)
            action.add_argument("--reference", required=True)
            action.add_argument("--replacement", metavar="SHA256")
    return parser.parse_args()


def run(verifier, args):
    root = args.repository
    adding = args.command == "add"
    incoming = [read_package(verifier, path) for path in args.files] if adding else []
    create = adding and args.expected_index is None
    with locked_repository(root, write=adding or args.command == "notice", create=create):
        state, packages, seal = load_repository(verifier, root, args.expected_index)
        if args.command == "impact":
            require(bool((args.source_url or args.asset_id or "").strip()), "empty dependency")
            return {"index_sha256": seal, "matches": impact(packages, state["notices"], args)}
        if args.command == "verify":
            return {"index_sha256": seal, "verified_packages": list(packages),
                    "notices": state["notices"]}
        if adding:
            return add_packages(verifier, root, state, packages, incoming, seal)
        key = digest(args.package_sha256)
        require(key in packages, "unknown package")
        if args.command == "compare":
            return {"index_sha256": seal, **compare(verifier, state, key, args)}
        if args.command == "notice":
            return apply_notice(verifier, root, state, key, args, seal)
        require(key not in state["notices"], "restore refused by recorded notice")
        atomic_write(args.destination, encode(packages[key]))
        return {"index_sha256": seal, "restored": key}


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from storage_path import storage_path

    args = parse_args()
    try:
        args.repository = storage_path(args.repository, relative=True)
        if args.command == "add":
            args.files = [storage_path(path, relative=True) for path in args.files]
        if args.command == "restore":
            args.destination = storage_path(args.destination, relative=True)
        if args.command == "compare" and args.file is not None:
            args.file = storage_path(args.file, relative=True)
        verifier = SimpleNamespace(**runpy.run_path(str(Path(__file__).with_name("page-package.py"))))
        result = run(verifier, args)
        print(json.dumps(result, indent=2))
    except (OSError, ValueError, RecursionError, KeyError, TypeError) as error:
        print(f"Repository error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Compare verified page packages and optionally refresh a local copy offline.

Exit 0 after a completed comparison or refresh, 1 on error, and 2 for
incompatible selections. An interrupted refresh can be replayed.
"""

import argparse
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import signal
import stat
import sys


LIMITS = (
    "Only the supplied packages were checked. Their order and export coverage are supplied by the operator.",
    "A package digest checks integrity. Establish provenance and current reuse rights separately.",
    "An absence can result from a correction, export coverage, or a withdrawal. The packages carry no rights notices.",
    "If reuse rights are lost, stop using the affected copies. This tool does not delete copies.",
    "Keep the previous export separately to repeat the comparison after a refresh.",
    "Use a local destination directory and coordinate other writers with its advisory lock.",
)
PUBLIC_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}")
HEX_DIGEST = re.compile(r"[0-9a-fA-F]{64}")


class CommandLine(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError("invalid_arguments")


class RefreshError(Exception):
    pass


def load_verifier():
    location = Path(__file__).with_name("page-package.py")
    spec = importlib.util.spec_from_file_location("page_package", location)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_package(verifier, path, *, directory=None):
    flags = os.O_RDONLY | os.O_NONBLOCK
    if directory is not None:
        flags |= os.O_NOFOLLOW
    with os.fdopen(os.open(path, flags, dir_fd=directory), "rb") as handle:
        metadata = os.fstat(handle.fileno())
        if not stat.S_ISREG(metadata.st_mode):
            raise ValueError("package must be a regular file")
        data = handle.read()
        if file_stamp(metadata) != file_stamp(os.fstat(handle.fileno())):
            raise ValueError("package changed during read")
    package = json.loads(
        data.decode("utf-8"),
        object_pairs_hook=verifier.unique_object,
        parse_constant=verifier.invalid_number,
    )
    verifier.verify(package)
    return package, data


def package_index(package):
    pages = {page["id"]: page for page in package["pages"]}
    media = {
        row["url"]: {key: value for key, value in row.items() if key != "base64"}
        for row in package["media"]
    }
    omissions = {page_id: set() for page_id in pages}
    for row in package["omissions"]:
        omissions[row["page_id"]].add(row["node_key"])
    return pages, media, omissions


def walk_body(nodes, parent=()):
    for node in nodes:
        path = (*parent, node["key"])
        yield path, node
        yield from walk_body(node.get("children", ()), path)


def page_dependencies(page, media):
    sources = {row["id"]: row for row in page["sources"]}
    renditions = {}
    links = set()
    for path, node in walk_body(page["body"]):
        key = path[-1]
        if "media" in node:
            renditions[key] = media[node["media"]["url"]]
        for row in (node, *node.get("items", ())):
            links.update((key, "source", ref) for ref in row.get("refs", ()))
            if row.get("target"):
                links.add((key, "target", row["target"]))
    links.update((None, parent["id"], parent["anchor"]) for parent in page.get("parents", ()))
    return sources, renditions, links


def rendition_keys(assets):
    return {(row["asset_id"], row["url"], row["sha256"]) for row in assets.values()}


def notice(code, page_id=None):
    entry = {"code": code}
    if page_id is not None and PUBLIC_ID.fullmatch(page_id):
        entry["page_id"] = page_id
    return entry


def absences(old, new, old_media, new_media):
    """Keep the original page-level notice and identify cleared dependencies."""
    before, assets, _ = page_dependencies(old, old_media)
    after, current, _ = page_dependencies(new, new_media)
    missing = []
    for key in sorted(before.keys() - after.keys()):
        # A composed citation is scoped to its host, revision and local source.
        if re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9:_.~-]{0,255}", key):
            missing.append({"source_id": key})
    for key, row in sorted(assets.items()):
        replacement = current.get(key)
        if (replacement is not None and
                (row["asset_id"], row["sha256"], row["url"]) ==
                (replacement["asset_id"], replacement["sha256"], replacement["url"])):
            continue
        if PUBLIC_ID.fullmatch(row["asset_id"]):
            missing.append({"asset_id": row["asset_id"], "sha256": row["sha256"]})
    return missing


def check_selection(previous, current, current_pages):
    if previous["lang"] != current["lang"]:
        return "language_mismatch"
    old = previous["selection"]
    new = current["selection"]
    if old == new:
        return None
    if old["scope"] != "edition" and new["scope"] == "edition":
        page = current_pages.get(old["page_id"])
        if page is None:
            return "selected_page_absent"
        if old["scope"] == "node":
            selected = tuple(old["node_path"])
            for path, _ in walk_body(page["body"]):
                if path[-1] == selected[-1]:
                    return "selected_node_moved" if path != selected else "selection_mismatch"
            return "selected_node_absent"
    return "selection_mismatch"


def page_changes(verifier, old, new, old_media, new_media, old_omissions, new_omissions):
    changes = []
    if old["revision"] != new["revision"]:
        changes.append("revision_changed")
    excluded = {"edition", "revision", "sources", "credits"}
    old_content = {key: value for key, value in old.items() if key not in excluded}
    new_content = {key: value for key, value in new.items() if key not in excluded}
    if verifier.checksum(old_content) != verifier.checksum(new_content):
        changes.append("content_changed")

    old_sources, old_assets, old_links = page_dependencies(old, old_media)
    new_sources, new_assets, new_links = page_dependencies(new, new_media)
    if (old_sources, old_assets, old_links, old_omissions, old["credits"]) != (
        new_sources, new_assets, new_links, new_omissions, new["credits"]
    ):
        changes.append("dependencies_changed")
    if (old_assets.keys() - new_assets.keys() or rendition_keys(old_assets) - rendition_keys(new_assets)
            or old_sources.keys() - new_sources.keys() or old_links - new_links):
        changes.append("dependency_absent")
    if new_omissions - old_omissions:
        changes.append("media_newly_unavailable")
    old_nodes = {path[-1] for path, _ in walk_body(old["body"])}
    new_nodes = {path[-1] for path, _ in walk_body(new["body"])}
    if old_nodes - new_nodes:
        changes.append("content_node_absent")
    return changes


def compare(verifier, previous, current, report):
    new_pages, new_media, new_omissions = package_index(current)
    mismatch = check_selection(previous, current, new_pages)
    if mismatch:
        report["code"] = "incompatible_selection"
        report["changes"].append(notice(mismatch))
        report["possible_withdrawal"] = mismatch in {"selected_page_absent", "selected_node_absent"}
        return False

    before = previous["manifest"]["sha256"]
    after = current["manifest"]["sha256"]
    report["code"] = "unchanged" if before == after else "changed"
    changes = report["changes"]
    if current["omissions"]:
        changes.append(notice("media_omissions_present"))
    if before == after:
        return True

    for field in ("edition", "schema_version"):
        if previous[field] != current[field]:
            changes.append(notice(f"{field}_changed"))

    old_pages, old_media, old_omissions = package_index(previous)
    for page_id in sorted(old_pages.keys() - new_pages.keys()):
        changes.append(notice("page_absent", page_id))
    for page_id, page in new_pages.items():
        if page_id not in old_pages:
            changes.append(notice("page_added", page_id))
            continue
        codes = page_changes(
            verifier, old_pages[page_id], page,
            old_media, new_media, old_omissions[page_id], new_omissions[page_id],
        )
        for code in codes:
            row = notice(code, page_id)
            if code == "dependency_absent":
                missing = absences(old_pages[page_id], page, old_media, new_media)
                if missing:
                    row["dependencies"] = missing
            changes.append(row)
    report["possible_withdrawal"] = any(
        item["code"] in {"page_absent", "content_node_absent", "dependency_absent", "media_newly_unavailable"}
        for item in changes
    )
    return True


def file_stamp(metadata):
    return metadata.st_dev, metadata.st_ino, metadata.st_size, metadata.st_mtime_ns, metadata.st_ctime_ns


def destination_stamp(directory, name):
    try:
        metadata = os.stat(name, dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(metadata.st_mode):
        raise RefreshError("foreign_destination")
    return file_stamp(metadata)


def install_package(directory, name, data, expected_stamp):
    temporary = f".page-refresh-{secrets.token_hex(16)}.tmp"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    fd = os.open(temporary, flags, 0o600, dir_fd=directory)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if expected_stamp is None:
            try:
                os.link(temporary, name, src_dir_fd=directory, dst_dir_fd=directory)
            except FileExistsError:
                raise RefreshError("destination_changed") from None
        else:
            if destination_stamp(directory, name) != expected_stamp:
                raise RefreshError("destination_changed")
            os.replace(temporary, name, src_dir_fd=directory, dst_dir_fd=directory)
    finally:
        try:
            os.unlink(temporary, dir_fd=directory)
        except FileNotFoundError:
            pass
    try:
        os.fsync(directory)
    except OSError:
        raise RefreshError("refresh_durability_unknown") from None
    return "refreshed"


def refresh(verifier, destination, before, after, data):
    directory = os.open(destination.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        # Serialize refreshes from this client. Other writers must respect the lock.
        fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
        name = destination.name
        stamp = destination_stamp(directory, name)
        if stamp is not None:
            try:
                previous, _ = load_package(verifier, name, directory=directory)
            except (OSError, ValueError, RecursionError):
                raise RefreshError("foreign_destination") from None
            if destination_stamp(directory, name) != stamp:
                raise RefreshError("destination_changed")
            digest = previous["manifest"]["sha256"]
            if digest == after:
                os.fsync(directory)
                return "already_current"
            if digest != before:
                raise RefreshError("foreign_destination")
        return install_package(directory, name, data, stamp)
    finally:
        os.close(directory)


def run(report):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from storage_path import storage_path

    parser = CommandLine(description=__doc__.splitlines()[0])
    parser.add_argument("previous", type=Path, help="previous UTF-8 package")
    parser.add_argument("current", type=Path, help="current UTF-8 package")
    parser.add_argument("--refresh", type=Path, metavar="DEST.json",
                        help="atomically install current into a new path or replace the verified previous copy")
    parser.add_argument("--expected-digest", metavar="HEX", help="expected manifest SHA-256 of current")
    try:
        args = parser.parse_args()
        args.previous = storage_path(args.previous, relative=True)
        args.current = storage_path(args.current, relative=True)
        if args.refresh is not None:
            args.refresh = storage_path(args.refresh, relative=True)
    except (OSError, ValueError):
        report["code"] = "invalid_arguments"
        return 2
    if args.expected_digest is not None and not HEX_DIGEST.fullmatch(args.expected_digest):
        report["code"] = "invalid_expected_digest"
        return 2
    try:
        verifier = load_verifier()
    except (OSError, ImportError, SyntaxError):
        report["code"] = "verifier_unavailable"
        return 1
    try:
        previous, _ = load_package(verifier, args.previous)
    except (OSError, ValueError, RecursionError):
        report["code"] = "invalid_previous"
        return 1
    try:
        current, current_data = load_package(verifier, args.current)
    except (OSError, ValueError, RecursionError):
        report["code"] = "invalid_current"
        return 1
    before = previous["manifest"]["sha256"]
    after = current["manifest"]["sha256"]
    if args.expected_digest is not None and args.expected_digest.lower() != after:
        report["code"] = "digest_mismatch"
        return 1
    if not compare(verifier, previous, current, report):
        if args.refresh is not None:
            report["refresh"] = "refused"
        return 2
    if args.refresh is not None:
        try:
            report["refresh"] = refresh(verifier, args.refresh, before, after, current_data)
        except RefreshError as error:
            report["refresh"] = str(error)
            return 1
        except BlockingIOError:
            report["refresh"] = "refresh_busy"
            return 1
        except OSError:
            report["refresh"] = "refresh_io_error"
            return 1
    return 0


def interrupt(_signal, _frame):
    raise KeyboardInterrupt


def main():
    report = {"code": "interrupted", "changes": [], "possible_withdrawal": False, "limits": LIMITS}
    signal.signal(signal.SIGTERM, interrupt)
    try:
        status = run(report)
    except KeyboardInterrupt:
        report["code"] = "interrupted"
        status = 130
    print(json.dumps(report))
    return status


if __name__ == "__main__":
    sys.exit(main())

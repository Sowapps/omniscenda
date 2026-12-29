"""Verify and read versions 1 through 3 of page packages offline."""

import argparse
import base64
import binascii
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import struct
import sys
import tempfile


KINDS = {"paragraph", "section", "layout", "separator", "figure", "list", "include_page", "facts", "timeline"}
MEDIA_FIELDS = ("asset_id", "revision", "url", "mime")
PHP_TRIM = " \t\n\r\0\x0b"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def object_fields(value, required, optional=()):
    require(
        isinstance(value, dict) and set(required) <= value.keys()
        and value.keys() <= set(required) | set(optional),
        "unexpected object fields",
    )


def text_fields(value, fields):
    require(all(isinstance(value[key], str) for key in fields if key in value), "invalid text field")


def listed(value):
    """A list, or the members of an array that stay in their file (`large_json.Members`)."""
    return isinstance(value, list) or type(value).__name__ == "Members"


def sequence(value):
    require(listed(value), "expected an array")
    return value


def strings(value):
    require(all(isinstance(item, str) for item in sequence(value)), "expected an array of strings")
    return value


def revision(value):
    require(type(value) is int or (isinstance(value, str) and value != ""), "invalid revision")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON member")
        result[key] = value
    return result


def invalid_number(_token):
    raise ValueError("invalid JSON number")


def hash_value(digest, value):
    if value is None:
        digest.update(b"n")
    elif isinstance(value, bool):
        digest.update(b"t" if value else b"f")
    elif isinstance(value, int):
        require(-(2**63) <= value < 2**63, "integer outside signed 64-bit range")
        digest.update(f"i{value}:".encode("ascii"))
    elif isinstance(value, float):
        require(math.isfinite(value), "invalid JSON number")
        if value.is_integer() and -(2**63) <= value < 2**63:
            hash_value(digest, int(value))
        else:
            digest.update(b"d" + struct.pack(">d", value))
    elif isinstance(value, str):
        encoded = value.encode("utf-8")
        digest.update(f"s{len(encoded)}:".encode("ascii"))
        digest.update(encoded)
    elif listed(value):
        digest.update(f"l{len(value)}:".encode("ascii"))
        for item in value:
            hash_value(digest, item)
    elif isinstance(value, dict):
        digest.update(f"m{len(value)}:".encode("ascii"))
        for key in sorted(value):
            hash_value(digest, key)
            hash_value(digest, value[key])


def checksum(payload):
    digest = hashlib.sha256()
    hash_value(digest, payload)
    return digest.hexdigest()


def index_media(entries):
    media = {}
    for entry in sequence(entries):
        object_fields(entry, (*MEDIA_FIELDS, "size", "sha256", "base64"))
        text_fields(entry, ("asset_id", "url", "mime", "sha256", "base64"))
        revision(entry["revision"])
        url = entry["url"]
        require(url and url not in media, "invalid or duplicate media URL")
        require(entry["asset_id"] and entry["mime"], "missing media identity")
        try:
            content = base64.b64decode(entry["base64"], validate=True)
        except (ValueError, binascii.Error) as error:
            raise ValueError("invalid media encoding") from error
        require(base64.b64encode(content).decode("ascii") == entry["base64"], "noncanonical base64")
        require(type(entry["size"]) is int and len(content) == entry["size"], "wrong media size")
        require(hashlib.sha256(content).hexdigest() == entry["sha256"], "wrong media checksum")
        media[url] = {key: value for key, value in entry.items() if key != "base64"}  # Its bytes are proved and never used again.
    return media


def check_body(nodes, indexed, refs, credits, media, used_media, version):
    for node in sequence(nodes):
        text = ("heading", "text", "lang", "target")
        optional = (*text, "refs", "items", "media", "children")
        object_fields(node, ("key", "kind"), optional + (("author_credits",) if version >= 2 else ()))
        for author in strings(node.get("author_credits", [])):
            require(author.strip(PHP_TRIM), "empty author credit")
            credits.append(author)
        text_fields(node, ("key", "kind", *text))
        key = node["key"]
        require(key and "/" not in key and key not in indexed, "invalid or duplicate node key")
        require(node["kind"] in KINDS, "unknown node kind")
        indexed[key] = node
        refs.update(strings(node.get("refs", [])))
        for item in sequence(node.get("items", [])):
            fields = ("target", "context", "date", "status", "reason", "lang", "context_lang")
            if version == 3:
                fields += ("reason_lang",)
                require("reason_lang" not in item or "reason" in item, "missing reason for language")
            object_fields(item, ("title",), (*fields, "refs", "value"))
            text_fields(item, ("title", *fields))
            value = item.get("value")
            require(value is None or type(value) in (str, bool, int, float), "invalid item value")
            refs.update(strings(item.get("refs", [])))
        if "media" in node:
            placement = node["media"]
            fields = ("alt", "caption", "credit")
            required = (*MEDIA_FIELDS, *fields)
            object_fields(placement, required + (("languages",) if version >= 2 else ()), ("transcript",))
            text_fields(placement, ("asset_id", "url", "mime", *fields, "transcript"))
            if version >= 2:
                localized = (*fields, "transcript") if "transcript" in placement else fields
                object_fields(placement["languages"], localized)
                for field in localized:
                    language = placement["languages"][field]
                    require(language in ("fr", "en") if placement[field] else language is None,
                            "invalid media field language")
            revision(placement["revision"])
            entry = media.get(placement["url"])
            require(entry is not None, "placement has no media bytes")
            require(
                all(placement[field] == entry[field] for field in MEDIA_FIELDS)
                and type(placement["revision"]) is type(entry["revision"]),
                "placement and media descriptor disagree",
            )
            require(placement["credit"].strip(PHP_TRIM), "placement has no credit")
            credits.append(placement["credit"])
            used_media.add(placement["url"])
        check_body(node.get("children", []), indexed, refs, credits, media, used_media, version)


def verify(package, *, expected_digest=None):
    """Validate the package and optionally match an independently supplied SHA-256."""
    if expected_digest is not None:
        require(
            isinstance(expected_digest, str) and re.fullmatch(r"[0-9a-fA-F]{64}", expected_digest),
            "expected digest must be 64 hexadecimal characters",
        )
    payload_fields = ("schema_version", "lang", "edition", "selection", "pages", "media", "omissions")
    object_fields(package, (*payload_fields, "manifest"))
    version = package["schema_version"]
    require(type(version) is int and version in (1, 2, 3), "unsupported version")
    locale = package["lang"]
    require(locale in ("fr", "en") or (version >= 2 and isinstance(locale, str)
            and re.fullmatch(r"(?:fr|en)-(?:[a-z]{2}|[0-9]{3})", locale)), "unsupported language")
    require(isinstance(package["edition"], str) and package["edition"], "missing edition")
    selection = package["selection"]
    object_fields(selection, ("scope", "page_id", "node_path"))
    scope = selection["scope"]
    require(scope in ("edition", "page", "node"), "unknown scope")
    extract = scope == "node"
    path = strings(selection["node_path"])
    require(all(segment and "/" not in segment for segment in path), "invalid node path")
    require(bool(path) == extract, "selection and node path disagree")
    pages = sequence(package["pages"])
    if scope == "edition":
        require(selection["page_id"] is None, "edition includes a page selector")
    else:
        require(len(pages) == 1 and isinstance(selection["page_id"], str), "selection requires one page")

    media = index_media(package["media"])
    # Only the pages without one of their media are looked at again. The others are held one at a time.
    looked = {entry["page_id"] for entry in sequence(package["omissions"]) if isinstance(entry, dict) and isinstance(entry.get("page_id"), str)}
    indexed_pages = {}
    used_media = set()
    page_manifest = []
    for page in pages:
        required = ("id", "title", "lang", "subject_id", "revision", "body", "sources", "credits", "edition")
        object_fields(page, required if extract else (*required, "parents", "technical"))
        text_fields(page, ("id", "title", "lang", "edition"))
        require(page["subject_id"] is None or isinstance(page["subject_id"], str), "invalid subject ID")
        revision(page["revision"])
        page_id = page["id"]
        require(page_id and page_id not in indexed_pages, "invalid or duplicate page ID")
        require(page["edition"] == package["edition"], "mixed editions")
        require(scope == "edition" or page_id == selection["page_id"], "wrong page selected")
        if extract:
            require(len(sequence(page["body"])) == 1, "extract contains additional roots")
        else:
            for parent in sequence(page["parents"]):
                fields = ("id", "title", "anchor")
                object_fields(parent, fields)
                text_fields(parent, fields)
            require(page["technical"] is None or isinstance(page["technical"], (dict, list)), "invalid technical view")

        page_credits = strings(page["credits"])
        indexed = {}
        refs = set()
        content_credits = []
        check_body(page["body"], indexed, refs, content_credits, media, used_media, version)
        if version >= 2:
            require(set(content_credits) <= set(page_credits), "missing content credit")
        indexed_pages[page_id] = {key: "media" in node for key, node in indexed.items()} if page_id in looked else ()
        if extract:
            require(page["body"][0]["key"] == path[-1], "wrong node selected")
            require(not (set(path[:-1]) & indexed.keys()) and len(set(path)) == len(path), "invalid ancestry")

        sources = {}
        for source in sequence(page["sources"]):
            fields = ("id", "title", "url", "locator", "attribution")
            object_fields(source, fields)
            text_fields(source, fields)
            source_id = source["id"]
            require(source_id and source_id not in sources, "invalid or duplicate source ID")
            if source_id in refs:
                require(
                    source["title"].strip(PHP_TRIM) and source["attribution"].strip(PHP_TRIM)
                    and (source["url"].strip(PHP_TRIM) or source["locator"].strip(PHP_TRIM)),
                    "missing source location, title or credit",
                )
            sources[source_id] = source["attribution"]
        require(refs <= sources.keys(), "missing source")
        if extract:
            require(refs == sources.keys(), "extract includes unreferenced sources")
            expected_credits = list(dict.fromkeys(filter(None, (*sources.values(), *content_credits))))
            require(page_credits == expected_credits, "extract credits disagree with its dependencies")
        page_manifest.append({"id": page_id, "revision": page["revision"], "source_ids": list(sources)})

    require(used_media == media.keys(), "unreferenced media bytes")
    omitted = set()
    for entry in sequence(package["omissions"]):
        object_fields(entry, ("page_id", "node_key", "reason"))
        text_fields(entry, ("page_id", "node_key", "reason"))
        pair = (entry["page_id"], entry["node_key"])
        placed = (indexed_pages.get(pair[0]) or {}).get(pair[1])
        require(
            placed is False and pair not in omitted
            and entry["reason"] == "media_unavailable",
            "invalid media omission",
        )
        omitted.add(pair)

    manifest = package["manifest"]
    object_fields(manifest, ("pages", "media", "sha256"))
    media_manifest = [{key: entry[key] for key in ("url", "size", "sha256")} for entry in media.values()]
    require(checksum(manifest["pages"]) == checksum(page_manifest), "wrong page inventory")
    require(checksum(manifest["media"]) == checksum(media_manifest), "wrong media inventory")
    digest = checksum({key: package[key] for key in payload_fields})
    require(manifest["sha256"] == digest, "wrong package checksum")
    if expected_digest is not None:
        require(digest == expected_digest.lower(), "package checksum does not match expected digest")


def walk_nodes(nodes, parent_path=()):
    for node in nodes:
        path = (*parent_path, node["key"])
        yield path, node
        yield from walk_nodes(node.get("children", []), path)


def body_dependencies(nodes, target_coverage, ancestors):
    for path, node in walk_nodes(nodes, ancestors):
        dependency = {}
        inclusion = node["kind"] == "include_page"
        if inclusion:
            # The payload may carry resolved content with its original link hidden.
            dependency["target"] = node.get("target")
            dependency["resolved_children_present"] = bool(node.get("children"))
        elif node.get("target"):
            dependency["target"] = node["target"]
        if "target" in dependency:
            dependency["target_coverage"] = target_coverage(dependency["target"])
        if node.get("refs"):
            dependency["source_ids"] = list(node["refs"])
        if "media" in node:
            dependency["media_url"] = node["media"]["url"]
        if dependency:
            yield {"kind": "inclusion" if inclusion else "node", "node_path": list(path), **dependency}
        for index, item in enumerate(node.get("items", [])):
            dependency = {}
            if item.get("target"):
                dependency["target"] = item["target"]
                dependency["target_coverage"] = target_coverage(item["target"])
            if item.get("refs"):
                dependency["source_ids"] = list(item["refs"])
            if dependency:
                yield {"kind": "item", "node_path": list(path), "item_index": index, **dependency}


def inventory(package, *, expected_digest=None, pages=None):
    """Return a versioned JSON-compatible report for a verified package.

    Source IDs are scoped to a page. Media URLs key the included renditions.
    Dependency paths are relative to the original page root and item indexes
    are zero-based. Target coverage refers to pages in this package, and says
    nothing about anchors, availability or provenance in the original edition.
    `pages` receives the page rows of a large package one by one, instead of a list.
    """
    verify(package, expected_digest=expected_digest)
    selection = package["selection"]
    scope = selection["scope"]
    extract = scope == "node"
    ancestors = tuple(selection["node_path"][:-1])
    page_ids = {page["id"] for page in package["pages"]}

    def target_coverage(target):
        if target is None or target == "":
            return "unspecified"
        if target not in page_ids:
            return "absent"
        return "extract" if extract else "full_page"

    pages = [] if pages is None else pages
    for page in package["pages"]:
        dependencies = list(body_dependencies(page["body"], target_coverage, ancestors))
        dependencies.extend(
            {"kind": "parent", "target": parent["id"], "anchor": parent["anchor"],
             "target_coverage": target_coverage(parent["id"])}
            for parent in page.get("parents", [])
        )
        pages.append({
            **{key: page[key] for key in ("id", "subject_id", "title", "lang", "revision")},
            "sources": [dict(source) for source in page["sources"]],
            "credits": list(page["credits"]),
            "technical_view_included": page.get("technical") is not None,
            "dependencies": dependencies,
        })

    limits = {
        "edition_coverage": "The package covers the producer's exportable selection.",
        "evidence": "Sources provide citations and attribution. Original source documents and their revisions are not carried.",
        "dependency_scope": "The inventory covers explicit body references, placements, targets and parent links.",
        "revision_history": "Page and media revisions describe the supplied snapshot. Claim and inclusion revisions, "
                            "predecessors and change history are unavailable.",
        "current_status": "Current rights, corrections and withdrawals require information from the producer.",
    }
    if scope == "page":
        limits["selection"] = "Only the selected page is included as a full page."
    if extract:
        limits["selection"] = (
            "The extract contains the selected subtree and ancestor keys. "
            "Siblings, parent links and the technical view are outside the extract."
        )
    if package["schema_version"] == 1:
        limits["legacy_attribution"] = "Version 1 lacks node author credits and media field languages."
    if package["omissions"]:
        limits["omitted_media"] = "Reported unavailable media cannot be reconstructed."

    return {
        "inventory_version": 1,
        "schema_version": package["schema_version"],
        "lang": package["lang"],
        "edition": package["edition"],
        "selection": {**selection, "node_path": list(selection["node_path"])},
        "manifest_sha256": package["manifest"]["sha256"],
        "pages": pages,
        "media": [
            {key: entry[key] for key in (*MEDIA_FIELDS, "size", "sha256")}
            for entry in package["media"]
        ],
        "omissions": [dict(entry) for entry in package["omissions"]],
        "reconstruction_limits": limits,
    }


class Written:
    """The rows of an inventory, written one after the other in a file of the disk, as they stand in the report."""

    def __init__(self):
        self.file, self.count = tempfile.TemporaryFile("w+", encoding="utf-8"), 0

    def append(self, row):
        self.file.write(("," if self.count else "") + "\n    " + json.dumps(row, indent=2).replace("\n", "\n    "))
        self.count += 1


def asset_filename(index):
    return f"asset-{index:04d}.bin"


def citation_text(row):
    return " ".join(f"[{source}]" for source in row.get("refs", []))


def render_body(nodes, omitted, assets, depth=0):
    indent = "  " * depth
    for node in nodes:
        yield f"{indent}{node.get('heading') or node['kind']} [#{node['key']}]"
        if node.get("lang"):
            yield f"{indent}  Language: {node['lang']}"
        if node.get("text"):
            for line in node["text"].split("\n"):
                yield f"{indent}  {line}"
        if node.get("target"):
            yield f"{indent}  Related page: {node['target']}"
        if node.get("refs"):
            yield f"{indent}  Sources: {citation_text(node)}"
        for item in node.get("items", []):
            language = f" [{item['lang']}]" if item.get('lang') else ""
            yield f"{indent}  - {item['title']}{language} {citation_text(item)}".rstrip()
            for field in ("target", "context", "date", "value", "status", "reason"):
                if field in item:
                    value = item[field]
                    shown = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
                    language = item.get(field + "_lang")
                    tag = f" [{language}]" if language else ""
                    yield f"{indent}    {field.capitalize()}{tag}: {shown}"
        if node["key"] in omitted:
            yield f"{indent}  Media unavailable."
        if "media" in node:
            placement = node["media"]
            yield f"{indent}  Media: {assets[placement['url']]} ({placement['mime']})"
            for field in ("alt", "caption", "credit", "transcript"):
                if placement.get(field):
                    language = placement.get("languages", {}).get(field)
                    suffix = f" [{language}]" if language else ""
                    yield f"{indent}  {field.capitalize()}{suffix}: {placement[field]}"
        yield from render_body(node.get("children", []), omitted, assets, depth + 1)


def render(package):
    selection = package["selection"]
    yield f"Edition: {package['edition']} [{package['lang']}]"
    yield f"Scope: {selection['scope']}"
    if selection["node_path"]:
        yield f"Selection: {'/'.join(selection['node_path'])}"
    assets = {entry["url"]: asset_filename(index) for index, entry in enumerate(package["media"], 1)}
    for page in package["pages"]:
        yield f"\n{page['title']} ({page['id']}, revision {page['revision']}, {page['lang']})"
        if page["subject_id"] is not None:
            yield f"Subject: {page['subject_id']}"
        omitted = {entry["node_key"] for entry in package["omissions"] if entry["page_id"] == page["id"]}
        yield from render_body(page["body"], omitted, assets)
        for source in page["sources"]:
            details = " | ".join(source[key] for key in ("title", "locator", "url", "attribution") if source[key])
            yield f"[{source['id']}] {details}"
        for credit in page["credits"]:
            yield f"Credit: {credit}"
        for parent in page.get("parents", []):
            yield f"Context: {parent['title']} ({parent['id']}#{parent['anchor']})"
        if page.get("technical") is not None:
            yield "Technical view"
            yield json.dumps(page["technical"], ensure_ascii=False, indent=2)


def printable(text):
    return "".join(char if char.isprintable() or char in "\n\t" else f"\\u{ord(char):04x}" for char in text)


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from storage_path import storage_path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path, help="UTF-8 package JSON")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--render", action="store_true", help="write the reconstructed text to stdout")
    output.add_argument("--inventory", action="store_true", help="write a verified JSON inventory to stdout")
    parser.add_argument("--expected-digest", metavar="HEX", help="require this SHA-256 package digest")
    parser.add_argument("--extract-media", type=Path, metavar="NEW_DIR", help="write verified bytes into a new directory")
    args = parser.parse_args()
    try:
        package_file = storage_path(args.package, relative=True)
        media = storage_path(args.extract_media, relative=True) if args.extract_media is not None else None
        from large_json import Reader
        package = Reader(package_file.open("rb")).document(arrays=("pages", "media"))  # One page at a time, whatever the size.
        if args.inventory:
            rows = Written()
            report = inventory(package, expected_digest=args.expected_digest, pages=rows)
        else:
            verify(package, expected_digest=args.expected_digest)
        if media is not None:
            media.mkdir()
            for index, entry in enumerate(package["media"], 1):
                with (media / asset_filename(index)).open("xb") as handle:
                    handle.write(base64.b64decode(entry["base64"]))
        if args.inventory:
            head, tail = json.dumps(dict(report, pages=None), indent=2).split('"pages": null')
            sys.stdout.write(head + '"pages": [')
            rows.file.seek(0)
            shutil.copyfileobj(rows.file, sys.stdout)
            print(("\n  ]" if rows.count else "]") + tail)
        elif args.render:
            for line in render(package):
                print(printable(line))
        else:
            print(f"Verified {len(package['pages'])} page(s), {len(package['media'])} rendition(s).")
    except (OSError, ValueError, RecursionError) as error:
        print(f"Page package error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

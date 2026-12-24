"""Verify and reconstruct an ordered inventory of a local OS page package.

Python 3 standard library. Read UTF-8 JSON package version 1, 2 or 3 from a path.
Supported scopes are edition, page and node. Write one JSON inventory (version 1)
to stdout. No application, credentials, network or filesystem writes.

The inventory includes inventory_version, schema_version, lang, edition, selection,
manifest_sha256, pages, media, omissions and reconstruction_limits. It preserves
payload page and body order, adds each node's path from the original page root and
each item's zero-based index within that node, and annotates omitted nodes with
omission_reason. Page sources are ordered and their IDs are scoped to that page.
Top-level media descriptors omit base64. URLs are data. Optional fields retain
their presence or absence, including legacy credits and languages.

--expect accepts an independent UTF-8 JSON object with a pages array. Each
expected page needs its id. Specify any inventory fields to check. An object
checks only its named fields. An array checks length, order and each element.
JSON numbers compare by value. Booleans are distinct. With --expect, comparison
contains matched and differences with JSON Pointer paths. Differences give the
kind and, for length, type and value changes, the expected and actual data.

Exit 0 for a valid inventory with all requested checks matched, 1 for invalid
inputs or digest, 2 for CLI usage errors, and 3 for expectation differences.
Exit 3 still writes the verified inventory. Exit 1 reports an error to stderr.

Example
  python3 -B bin/page-inspect.py package.json --expect expected.json
  expected.json: {"pages":[{"id":"artist","revision":4,"body":[{"path":["career"],
                  "items":[{"index":0,"title":"First release","lang":"en"}]}]}]}
"""

import argparse
import base64
import binascii
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import sys


# Package validation from page-package.py at 2a5dc638, inlined for offline inspection.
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


def sequence(value):
    require(isinstance(value, list), "expected an array")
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
    elif isinstance(value, list):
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
        media[url] = entry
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
    require(package["lang"] in ("fr", "en"), "unsupported language")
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
        indexed_pages[page_id] = indexed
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
        node = indexed_pages.get(pair[0], {}).get(pair[1])
        require(
            node is not None and "media" not in node and pair not in omitted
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


def inventory_nodes(nodes, parent_path, omissions):
    result = []
    for node in nodes:
        path = [*parent_path, node["key"]]
        entry = dict(node, path=path)
        if "items" in node:
            entry["items"] = [dict(item, index=index) for index, item in enumerate(node["items"])]
        if "children" in node:
            entry["children"] = inventory_nodes(node["children"], path, omissions)
        if node["key"] in omissions:
            entry["omission_reason"] = omissions[node["key"]]
        result.append(entry)
    return result


def inventory(package):
    selection = package["selection"]
    ancestors = selection["node_path"][:-1]
    omissions = {}
    for entry in package["omissions"]:
        omissions.setdefault(entry["page_id"], {})[entry["node_key"]] = entry["reason"]
    pages = [
        dict(page, body=inventory_nodes(page["body"], ancestors, omissions.get(page["id"], {})))
        for page in package["pages"]
    ]
    limits = [
        "Coverage is the producer's supplied selection. Citations link to page-local source records.",
        "History, original evidence and dependencies outside the selection require separate records.",
        "Current rights, corrections and withdrawals require separate authorized evidence.",
    ]
    if selection["scope"] == "node":
        limits.append("Ancestor keys identify location. Only the selected subtree is present.")
    if package["schema_version"] == 1:
        limits.append("Package version 1 lacks node author credits and media field languages.")
    if omissions:
        limits.append("Omitted renditions have no bytes in this package.")
    return {
        "inventory_version": 1,
        "schema_version": package["schema_version"],
        "lang": package["lang"],
        "edition": package["edition"],
        "selection": selection,
        "manifest_sha256": package["manifest"]["sha256"],
        "pages": pages,
        "media": [
            {key: entry[key] for key in (*MEDIA_FIELDS, "size", "sha256")}
            for entry in package["media"]
        ],
        "omissions": package["omissions"],
        "reconstruction_limits": limits,
    }


def pointer(path, key):
    return path + "/" + str(key).replace("~", "~0").replace("/", "~1")


def differences(expected, actual, path=""):
    both_numbers = type(expected) in (int, float) and type(actual) in (int, float)
    if type(expected) is not type(actual) and not both_numbers:
        yield {"path": path, "kind": "type", "expected": type(expected).__name__,
               "actual": type(actual).__name__}
    elif isinstance(expected, dict):
        for key in sorted(expected):
            child = pointer(path, key)
            if key in actual:
                yield from differences(expected[key], actual[key], child)
            else:
                yield {"path": child, "kind": "missing_field"}
    elif isinstance(expected, list):
        if len(expected) != len(actual):
            yield {"path": path, "kind": "length", "expected": len(expected), "actual": len(actual)}
        for index, (expected_item, actual_item) in enumerate(zip(expected, actual)):
            yield from differences(expected_item, actual_item, pointer(path, index))
    elif expected != actual:
        yield {"path": path, "kind": "value", "expected": expected, "actual": actual}


def finite_number(token):
    number = float(token)
    require(math.isfinite(number), "invalid JSON number")
    return number


def load_json(path, label):
    try:
        with path.open(encoding="utf-8") as handle:
            return json.load(handle, object_pairs_hook=unique_object, parse_constant=invalid_number,
                             parse_float=finite_number)
    except (OSError, ValueError, RecursionError) as error:
        raise ValueError(f"{label}: {error}") from error


def load_expectations(path):
    expected = load_json(path, "expectations")
    require(isinstance(expected, dict) and isinstance(expected.get("pages"), list),
            "expectations must be an object with a pages array")
    ids = set()
    for page in expected["pages"]:
        require(isinstance(page, dict) and isinstance(page.get("id"), str) and page["id"],
                "each expected page requires a nonempty id")
        require(page["id"] not in ids, "duplicate expected page id")
        ids.add(page["id"])
    return expected


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from storage_path import storage_path

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("package", type=Path, help="local UTF-8 page package JSON")
    parser.add_argument("--expected-digest", metavar="HEX", help="require an independently retained package SHA-256")
    parser.add_argument("--expect", type=Path, metavar="FILE", help="compare against an independent JSON inventory")
    args = parser.parse_args()
    try:
        package = load_json(storage_path(args.package, relative=True), "package")
        verify(package, expected_digest=args.expected_digest)
        report = inventory(package)
        mismatches = []
        if args.expect is not None:
            expected = load_expectations(storage_path(args.expect, relative=True))
            mismatches = list(differences(expected, report))
            report["comparison"] = {"matched": not mismatches, "differences": mismatches}
        print(json.dumps(report, indent=2, allow_nan=False))
    except (OSError, ValueError, RecursionError) as error:
        print(f"Page inspection error: {error}", file=sys.stderr)
        return 1
    return 3 if mismatches else 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Read a Private V1 record export and optionally verify its local quotation."""

import argparse
from contextlib import contextmanager
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import unicodedata


TEXT_FIELDS = (
    "id", "title", "description", "claim", "date", "source",
    "edition", "locator", "quote", "relation",
)
MULTILINE_FIELDS = {"title", "description", "claim", "quote"}
RECORD_ID = re.compile(r"R[1-9][0-9]{0,18}")
EDITION = re.compile(r"sha256:([0-9a-f]{64})")
LOCATOR = re.compile(r"L([1-9][0-9]{0,18})-L([1-9][0-9]{0,18})")
MAX_RECORD_BYTES = 1024 * 1024
MAX_SOURCE_BYTES = 8 * 1024 * 1024


class InvalidInput(ValueError):
    pass


@contextmanager
def open_directory(path):
    if ".." in path.parts:
        raise InvalidInput("Paths must not contain parent traversal.")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    directory = os.open(path.anchor or ".", flags)
    try:
        for component in path.parts[int(path.is_absolute()):]:
            next_directory = os.open(component, flags, dir_fd=directory)
            os.close(directory)
            directory = next_directory
        yield directory
    finally:
        os.close(directory)


def read_regular(directory, name, limit, label):
    if not name:
        raise InvalidInput(f"{label} must name a file.")
    before_open = os.stat(name, dir_fd=directory, follow_symlinks=False)
    if not stat.S_ISREG(before_open.st_mode) or before_open.st_nlink != 1:
        raise InvalidInput(f"{label} must be a regular file without links.")

    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY
    descriptor = os.open(name, flags, dir_fd=directory)
    with os.fdopen(descriptor, "rb") as stream:
        before_read = os.fstat(stream.fileno())
        if (not stat.S_ISREG(before_read.st_mode) or before_read.st_nlink != 1
                or not os.path.samestat(before_open, before_read)):
            raise InvalidInput(f"{label} changed while opening.")
        if before_read.st_size > limit:
            raise InvalidInput(f"{label} exceeds the size limit.")
        data = stream.read(limit + 1)
        after_read = os.fstat(stream.fileno())
    if len(data) > limit:
        raise InvalidInput(f"{label} exceeds the size limit.")
    if (after_read.st_nlink != 1 or before_read.st_size != after_read.st_size
            or before_read.st_mtime_ns != after_read.st_mtime_ns
            or before_read.st_ctime_ns != after_read.st_ctime_ns):
        raise InvalidInput(f"{label} changed while reading.")
    return data


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InvalidInput("Duplicate JSON member.")
        result[key] = value
    return result


def read_record(path):
    with open_directory(path.parent) as directory:
        data = read_regular(directory, path.name, MAX_RECORD_BYTES, "Record")
    try:
        record = json.loads(data.decode("utf-8"), object_pairs_hook=unique_object)
    except InvalidInput:
        raise
    except (ValueError, RecursionError):
        raise InvalidInput("Record must contain valid UTF-8 JSON.") from None
    if not isinstance(record, dict) or record.keys() != {*TEXT_FIELDS, "revision"}:
        raise InvalidInput("Expected exactly the eleven fields of a single record export.")

    for field in TEXT_FIELDS:
        value = record[field]
        if not isinstance(value, str):
            raise InvalidInput(f"Invalid text field: {field}.")
        if any(
            unicodedata.category(char) in {"Cc", "Cf", "Cs", "Zl", "Zp"}
            and char not in "\r\n\t" for char in value
        ):
            raise InvalidInput(f"Invalid control character in {field}.")
        max_bytes = 100000 if field == "description" else 5000
        if len(value.encode("utf-8")) > max_bytes:
            raise InvalidInput(f"Text field exceeds size limit: {field}.")
        if field != "relation" and not value.strip():
            raise InvalidInput(f"Missing text in {field}.")
        if value != value.strip(" \t\r\n"):
            raise InvalidInput(f"Unexpected surrounding whitespace in {field}.")
        value = value.replace("\r\n", "\n")
        if "\r" in value or (field not in MULTILINE_FIELDS and ("\n" in value or "\t" in value)):
            raise InvalidInput(f"Invalid line break or tab in {field}.")
        record[field] = value

    if not RECORD_ID.fullmatch(record["id"]):
        raise InvalidInput("Invalid record ID.")
    relation = record["relation"]
    if relation and (not RECORD_ID.fullmatch(relation) or relation == record["id"]):
        raise InvalidInput("Invalid related record ID.")
    revision = record["revision"]
    if type(revision) is not int or not 1 <= revision <= 2**63 - 1:
        raise InvalidInput("Revision must be a positive integer in the PHP 64-bit range.")
    try:
        if date.fromisoformat(record["date"]).isoformat() != record["date"]:
            raise ValueError
    except ValueError:
        raise InvalidInput("Date must be a valid calendar date in YYYY-MM-DD format.") from None
    return record


def collection_citation(record):
    name = record["source"]
    if not name.endswith(".txt") or len(name) == 4 or any(char in name for char in "/\\:"):
        raise InvalidInput("Collection source must be a single .txt filename.")
    edition = EDITION.fullmatch(record["edition"])
    if edition is None:
        raise InvalidInput("Collection edition must be sha256: followed by 64 lowercase hex digits.")
    locator = LOCATOR.fullmatch(record["locator"])
    if locator is None:
        raise InvalidInput("Collection locator must use Lx-Ly with positive line numbers.")
    first, last = map(int, locator.groups())
    if first > last:
        raise InvalidInput("Collection locator range is reversed.")
    return name, edition[1], first, last


def verify_quote(collection, citation, quote):
    name, digest, first, last = citation
    with open_directory(collection) as directory:
        raw = read_regular(directory, name, MAX_SOURCE_BYTES, "Collection source")
    if hashlib.sha256(raw).hexdigest() != digest:
        raise InvalidInput("Collection source SHA-256 does not match the edition.")
    try:
        source = raw.decode("utf-8").replace("\r\n", "\n")
    except UnicodeDecodeError:
        raise InvalidInput("Collection source is not valid UTF-8.") from None
    if "\r" in source:
        raise InvalidInput("Collection source contains a bare carriage return.")
    # A trailing terminator closes the last line without creating a new one.
    lines = source.removesuffix("\n").split("\n") if source else []
    if last > len(lines):
        raise InvalidInput("Collection locator exceeds the source line count.")
    passage = "\n".join(lines[first - 1:last])
    if quote not in passage:
        raise InvalidInput("Exported quotation was not found verbatim in the cited lines.")


def render(record, verified):
    lines = [f"Record {record['id']} (revision {record['revision']})"]
    for label, field in (
        ("Title", "title"), ("Description", "description"), ("Claim", "claim"),
        ("Date", "date"), ("Source attribution", "source"), ("Edition", "edition"),
        ("Locator", "locator"), ("Quotation", "quote"), ("Related record link", "relation"),
    ):
        lines.append(label)
        value = record[field] or "(none)"
        lines.extend(f"  {line}" for line in value.expandtabs(4).split("\n"))
    lines.append("")
    lines.append(
        "Quotation found in the cited lines of the matching local edition."
        if verified else "Record structure checked. Quotation bytes were not checked."
    )
    lines.append("Offline: authenticity, current permissions and revocation status are unverified.")
    return "\n".join(lines) + "\n"


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from storage_path import storage_path

    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("record", type=Path, metavar="RECORD.json")
    parser.add_argument("--collection", type=Path, metavar="DIR", help="authorized local .txt collection")
    args = parser.parse_args()
    try:
        record = read_record(storage_path(args.record, relative=True))
        if args.collection is not None or record["edition"].casefold().startswith("sha256:"):
            citation = collection_citation(record)
            if args.collection is not None:
                verify_quote(storage_path(args.collection, relative=True), citation, record["quote"])
    except InvalidInput as exc:
        print(f"reuse: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError):
        print("reuse: Could not read the record or collection within the selected paths.", file=sys.stderr)
        return 1
    sys.stdout.buffer.write(render(record, args.collection is not None).encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

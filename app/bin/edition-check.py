#!/usr/bin/env python3
"""Verify retained edition bytes against references in a sealed import or correction batch."""

import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys


SCOPE = "local_sample_reference"
JSON_LIMIT = 16 * 1024 * 1024
SHA256 = re.compile(r"(?:sha256:)?([0-9a-f]{64})", re.IGNORECASE | re.ASCII)
ARTICLE_FILE = re.compile(r"[A-Za-z0-9_-]+\.json")
EDITION_FILE = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*")


class InputError(Exception):
    """A fixed diagnostic code safe to print in the report."""


def digest(value):
    match = SHA256.fullmatch(value) if isinstance(value, str) else None
    return match[1].lower() if match else None


def identifier(value):
    return isinstance(value, str) and bool(value) and value == value.strip()


@contextmanager
def directory(path, parent=None):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
    try:
        yield fd
    finally:
        os.close(fd)


@contextmanager
def regular_file(parent, name):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    fd = os.open(name, flags, dir_fd=parent)
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise InputError("not_regular_file")
        yield stream


def unique_keys(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise InputError("duplicate_json_key")
    return result


def invalid_constant(_value):
    raise InputError("invalid_json")


def read_json(parent, name, expected=None):
    with regular_file(parent, name) as stream:
        raw = stream.read(JSON_LIMIT + 1)
    if len(raw) > JSON_LIMIT:
        raise InputError("json_too_large")
    if expected is not None and hashlib.sha256(raw).hexdigest() != expected:
        raise InputError("batch_digest_mismatch")
    document = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_keys,
                          parse_constant=invalid_constant)
    if not isinstance(document, dict):
        raise InputError("invalid_json_object")
    return document


def custody_index(parent):
    entries = defaultdict(list)
    if parent is None:
        return entries
    manifest = read_json(parent, "editions.json")
    rows = manifest.get("editions")
    if type(manifest.get("version")) is not int or manifest["version"] != 1 or not isinstance(rows, list):
        raise InputError("invalid_custody_manifest")
    for row in rows:
        if not isinstance(row, dict):
            raise InputError("invalid_custody_entry")
        url, edition, name = (row.get(key) for key in ("url", "edition", "file"))
        if not (identifier(url) and identifier(edition) and isinstance(name, str)
                and EDITION_FILE.fullmatch(name) and name != "editions.json"):
            raise InputError("invalid_custody_entry")
        entries[url, edition].append(name)
    return entries


def check_bytes(parent, name, expected):
    try:
        with regular_file(parent, name) as stream:
            before = os.fstat(stream.fileno())
            checksum = hashlib.sha256()
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                checksum.update(block)
            after = os.fstat(stream.fileno())
    except FileNotFoundError:
        return "edition_file_missing"
    except (OSError, InputError):
        return "edition_file_unreadable"
    if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
            after.st_size, after.st_mtime_ns, after.st_ctime_ns):
        return "edition_file_changed_during_read"
    return "matched" if checksum.hexdigest() == expected else "edition_digest_mismatch"


def reference_status(row, subject, register, counts, custody, entries):
    if not isinstance(row, dict):
        return "reference_missing"
    source_id, url, locator = (row.get(key) for key in ("id", "url", "locator"))
    if not all(map(identifier, (source_id, url, locator))):
        return "reference_missing"
    if counts[source_id] != 1:
        return "reference_ambiguous"
    registration = register.get(url)
    subjects = registration.get("appliesTo") if isinstance(registration, dict) else None
    if not isinstance(subjects, list) or subject not in subjects:
        return "reference_unregistered"
    edition, expected = row.get("edition"), digest(row.get("digest"))
    if not identifier(edition) or expected is None:
        return "expected_edition_missing_or_invalid"
    if custody is None:
        return "custody_not_supplied"
    matches = entries.get((url, edition), [])
    if not matches:
        return "edition_unlisted"
    if len(matches) != 1:
        return "edition_ambiguous"
    return check_bytes(custody, matches[0], expected)


def audit(batch, seal, custody):
    plan = read_json(batch, "plan.json", seal)
    members, register_seal = plan.get("articles"), digest(plan.get("sources"))
    if plan.get("scope") != SCOPE or not isinstance(members, dict) or not members or not register_seal:
        raise InputError("invalid_import_plan")
    register = read_json(batch, "sources.json", register_seal)
    entries = custody_index(custody)
    findings = []
    with directory("articles", batch) as articles:
        for article_number, (subject, member) in enumerate(sorted(members.items()), 1):
            if not isinstance(member, dict):
                raise InputError("invalid_plan_article")
            name, expected = member.get("file"), digest(member.get("sha256"))
            if not isinstance(name, str) or not ARTICLE_FILE.fullmatch(name) or expected is None:
                raise InputError("invalid_plan_article")
            article = read_json(articles, name, expected)
            revision = article.get("revision")
            if article.get("id") != subject or type(revision) is not int or revision < 1:
                raise InputError("invalid_article_identity")
            if revision > 1 and (len(members) != 1 or not digest(plan.get("previous"))
                                 or type(plan.get("version")) is not int or plan["version"] < 1
                                 or not isinstance(plan.get("reason"), str) or not plan["reason"].strip()):
                raise InputError("invalid_correction_plan")
            references = article.get("sources")
            if not isinstance(references, list):
                raise InputError("invalid_article_references")
            counts = Counter(row["id"] for row in references
                             if isinstance(row, dict) and identifier(row.get("id")))
            if not references:
                findings.append({"article": article_number, "reference": None, "status": "reference_missing"})
            for number, row in enumerate(references, 1):
                status = reference_status(row, subject, register, counts, custody, entries)
                findings.append({"article": article_number, "reference": number, "status": status})
    return {
        "version": 1,
        "articles": len(members),
        "summary": dict(sorted(Counter(row["status"] for row in findings).items())),
        "findings": findings,
    }


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from storage_path import storage_path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", help="retained import, append or correction batch directory")
    parser.add_argument("--plan-sha256", required=True, help="previously recorded plan SHA-256")
    parser.add_argument("--custody", help="directory with editions.json and the retained originals")
    args = parser.parse_args()
    try:
        seal = digest(args.plan_sha256)
        if seal is None:
            raise InputError("invalid_plan_digest")
        with directory(storage_path(args.batch, relative=True)) as batch:
            if args.custody is None:
                report = audit(batch, seal, None)
            else:
                with directory(storage_path(args.custody, relative=True)) as custody:
                    report = audit(batch, seal, custody)
    except InputError as error:
        print(json.dumps({"error": str(error)}))
        return 1
    except (OSError, ValueError, RecursionError):
        print(json.dumps({"error": "input_unreadable_or_invalid_json"}))
        return 1
    print(json.dumps(report))
    return 0 if set(report["summary"]) == {"matched"} else 2


if __name__ == "__main__":
    sys.exit(main())

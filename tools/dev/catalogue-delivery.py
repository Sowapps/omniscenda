"""Plan an offline delivery and optionally write a complete repository inventory ZIP."""

import argparse
from datetime import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import tempfile
from zipfile import ZipFile, ZipInfo


ID_DIGITS = 24
ARTICLE_ID = re.compile(rf"article-([0-9a-f]{{{ID_DIGITS}}})")
HASH = re.compile(r"[0-9a-f]{64}")
FILENAME = re.compile(r"[a-z0-9][a-z0-9-]*\.json")
MANIFEST = "knowledges.sha256"
ARTICLE_FIELDS = set("id slug title revision lead lang kind type published allowed sections facts "
                     "relations sources policy leadRefs variants".split())
POLICY_FIELDS = set("read reference quote export attribution revoked".split())
ARRAY_FIELDS = {
    "sections": set("id heading text refs".split()),
    "facts": set("id label value reason status refs".split()),
    "relations": set("kind target label refs".split()),
    "sources": set("id title url locator edition policy".split()),
}


class Conflict(ValueError):
    """The input or observed repository state prevents delivery."""


def require(condition, message):
    if not condition:
        raise Conflict(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(value, *, sort_keys=True):
    """Sort delivery payloads by default. Reference imports must preserve their original field order."""
    return (json.dumps(value, ensure_ascii=False, sort_keys=sort_keys, indent=2, allow_nan=False) + "\n").encode()


def unique_object(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Duplicate JSON key.")
    return result


def decode(raw):
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise Conflict("Invalid JSON input.") from None


def read_regular(path):
    # Reject symlinks and avoid blocking on a FIFO substituted for an input file.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        require(stat.S_ISREG(before.st_mode), "Expected a regular file.")
        raw = stream.read()
        after = os.fstat(stream.fileno())
        require((before.st_mtime_ns, before.st_ctime_ns, before.st_size)
                == (after.st_mtime_ns, after.st_ctime_ns, after.st_size), "Input changed during read.")
        return raw


def matches(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def strings(value):
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def public_policy(row):
    return (isinstance(row, dict) and row.keys() == POLICY_FIELDS and row["read"] is True
            and row["revoked"] is False and isinstance(row["attribution"], str)
            and all(type(row[key]) is bool for key in ("reference", "quote", "export")))


def public_fact_value(value, status):
    if status == "unknown":
        return value is None
    return type(value) in (str, bool, int) or type(value) is float and math.isfinite(value)


def public_article(article, identity):
    require(isinstance(article, dict) and article.keys() <= ARTICLE_FIELDS
            and ARTICLE_FIELDS - {"leadRefs", "variants"} <= article.keys(),
            "Unsupported public article fields (including composed pages).")
    require(article["id"] == identity and type(article["revision"]) is int and article["revision"] > 0
            and article["kind"] == "subject" and article["published"] is True and article["allowed"] is True
            and all(isinstance(article[key], str) and article[key].strip()
                    for key in ("slug", "title", "lead", "lang", "type"))
            and public_policy(article["policy"]), "Invalid or withheld public article.")
    require(article["sections"] and article["sources"], "An article needs sections and sources.")
    source_ids = set()
    for field, fields in ARRAY_FIELDS.items():
        required = fields - {"id"} if field == "sections" else fields
        non_text = {"refs", "policy"} | ({"value"} if field == "facts" else set())
        require(isinstance(article[field], list), "Invalid public article list.")
        for item in article[field]:
            require(isinstance(item, dict) and required <= item.keys() <= fields
                    and all(isinstance(item[key], str) for key in item.keys() - non_text),
                    "Unsupported public article item.")
            if field == "facts":
                require(public_fact_value(item["value"], item["status"]), "Invalid public fact value.")
            if field == "sources":
                require(public_policy(item["policy"]) and item["id"] and item["id"] not in source_ids,
                        "Invalid or duplicate public source.")
                source_ids.add(item["id"])
    refs = [article.get("leadRefs", [])]
    for field in ("sections", "facts", "relations"):
        refs.extend(item["refs"] for item in article[field])
    require(all(strings(row) and set(row) <= source_ids for row in refs), "Unresolved public citation.")
    variants = article.get("variants", {})
    require(isinstance(variants, dict), "Invalid public variants.")
    for path, group in variants.items():
        require(re.fullmatch(r"[a-zA-Z0-9_.-]+", path) and isinstance(group, list),
                "Invalid public variant field.")
        for variant in group:
            require(isinstance(variant, dict) and variant.keys() == {"lang", "text", "revision", "reviewed"}
                    and variant["reviewed"] is True and type(variant["revision"]) is int
                    and variant["revision"] == article["revision"]
                    and isinstance(variant["lang"], str) and isinstance(variant["text"], str),
                    "Invalid public variant.")


def entry_revisions(entry, identity):
    require(isinstance(entry, dict) and entry.keys() == {"article", "versions", "history"}
            and isinstance(entry["versions"], list) and isinstance(entry["history"], list),
            "Invalid repository entry.")
    rows = {}
    articles = [*entry["versions"], entry["article"]]
    require(len(articles) == len(entry["history"]), "Incomplete public history.")
    previous = 0
    for article, event in zip(articles, entry["history"]):
        public_article(article, identity)
        revision = article["revision"]
        require(revision > previous and isinstance(event, dict)
                and event.keys() == {"id", "revision", "op", "at"} and event["id"] == identity
                and type(event["revision"]) is int and event["revision"] == revision
                and event["op"] in ("publish", "correct") and isinstance(event["at"], str),
                "Inconsistent public history.")
        try:
            require(datetime.fromisoformat(event["at"]).utcoffset() is not None, "Undated public history.")
        except ValueError:
            raise Conflict("Invalid public history date.") from None
        rows[revision] = article, event
        previous = revision
    return rows


def inventory(files):
    return inventory_from_digests({name: sha(data) for name, data in files.items()})


def inventory_from_digests(digests):
    return "".join(f"{digest}  {name}\n" for name, digest in sorted(digests.items())).encode("ascii")


def load_inventory(root):
    directory = root / "knowledges"
    require(root.is_dir() and not root.is_symlink() and directory.is_dir() and not directory.is_symlink(),
            "Expected a catalogue directory with a real knowledges directory.")
    manifest = read_regular(root / MANIFEST)
    files = {}
    identities = {}
    for path in sorted(directory.iterdir()):
        require(matches(FILENAME, path.name), "Invalid repository filename.")
        data = read_regular(path)
        entry = decode(data)
        article = entry.get("article") if isinstance(entry, dict) else None
        identity = article.get("id") if isinstance(article, dict) else None
        require(matches(ARTICLE_ID, identity) and identity not in identities,
                "Invalid or duplicate repository identity.")
        entry_revisions(entry, identity)
        files[path.name] = data
        identities[identity] = (path.name, entry)
    require(files and inventory(files) == manifest, "Repository inventory mismatch.")
    return manifest, files, identities


def projection(snapshot):
    require(isinstance(snapshot, dict)
            and snapshot.keys() == {"catalog", "catalogVersions", "history", "localArticleIds",
                                    "legacyOverlays", "reservedPaths"}
            and all(isinstance(snapshot[key], dict)
                    for key in ("catalog", "catalogVersions", "legacyOverlays", "reservedPaths"))
            and isinstance(snapshot["history"], list) and strings(snapshot["localArticleIds"]),
            "Expected v1_public.snapshot output.")
    require(snapshot["catalog"].keys() == snapshot["catalogVersions"].keys()
            and snapshot["catalog"].keys() <= set(snapshot["localArticleIds"]), "Inconsistent public projection.")
    events = {}
    for event in snapshot["history"]:
        require(isinstance(event, dict) and isinstance(event.get("id"), str)
                and event["id"] in snapshot["catalog"], "Unexpected public history event.")
        events.setdefault(event["id"], []).append(event)
    return events


def authorization(scope):
    require(isinstance(scope, dict) and scope, "An explicit identity list is required.")
    for identity, item in scope.items():
        require(matches(ARTICLE_ID, identity) and isinstance(item, dict)
                and item.keys() == {"action", "expected"}
                and item["action"] in ("upsert", "withdraw", "restore")
                and (item["expected"] is None or matches(HASH, item["expected"]))
                and (item["action"] != "restore" or item["expected"] is None)
                and (item["action"] != "withdraw" or item["expected"] is not None),
                "Invalid identity authorization.")


def check_revision_advance(old_versions, new_versions):
    require(max(new_versions) > max(old_versions), "Stale or divergent revision.")
    for revision in old_versions.keys() & new_versions.keys():
        old_article, old_event = old_versions[revision]
        new_article, new_event = new_versions[revision]
        require(encode(old_article) == encode(new_article), "Divergent historical revision.")
        require(old_event == new_event, "Divergent historical event.")
    return sorted(old_versions.keys() - new_versions.keys())


def check_targets(current):
    present = {row["id"] for row in current} | {"omniscenda"}
    for row in current:
        for relation in row["relations"]:
            require(isinstance(relation["target"], str) and relation["target"] in present,
                    "Missing current relation target in " + row["id"] + ". Include its reviewed revision.")


def projected_entry(snapshot, events, identity):
    return {"article": snapshot["catalog"][identity],
            "versions": snapshot["catalogVersions"][identity],
            "history": events.get(identity, [])}


def plan(snapshot, scope, files, identities, *, restored=None):
    events = projection(snapshot)
    authorization(scope)
    result = files.copy()
    changes = []
    for identity, item in sorted(scope.items()):
        action = item["action"]
        omitted = []
        old_name, old_entry = identities.get(identity, (None, None))
        name = old_name or f"{identity}.json"
        if restored and identity in restored:
            name = restored[identity]["filename"]
            require(action == "restore" and not old_name and matches(FILENAME, name)
                    and name not in result, "Invalid or occupied historical filename.")
        before = files.get(old_name)
        actual = sha(before) if before is not None else None
        try:
            require(identity not in snapshot["legacyOverlays"], "Legacy overlay needs reconciliation.")
            require(identity in snapshot["localArticleIds"], "Identity is absent from the source instance.")
            if action == "withdraw":
                require(identity not in snapshot["catalog"], "Identity is still public.")
                after = None
                operation = "withdraw"
            else:
                require(identity in snapshot["catalog"], "Identity has no current public projection.")
                entry = projected_entry(snapshot, events, identity)
                new_versions = entry_revisions(entry, identity)
                # JSON distinguishes booleans from numbers, which Python equality equates.
                after = encode(entry)
                if old_entry and after == encode(old_entry):
                    after = before
                operation = "revise" if old_entry else "restore" if action == "restore" else "add"
                if old_entry and after != before:
                    require(action == "upsert", "Restoration would replace an existing identity.")
                    omitted = check_revision_advance(entry_revisions(old_entry, identity), new_versions)
                require(old_name is not None or name not in files, "Repository filename collision.")
            if before == after:
                operation = "unchanged"
            else:
                require(actual == item["expected"], "Baseline file hash differs.")
                if after is None:
                    del result[name]
                else:
                    result[name] = after
        except Conflict as exc:
            raise Conflict(f"{identity}: {exc}") from None
        changes.append({"id": identity, "operation": operation, "file": name,
                        "before": actual, "after": sha(after) if after is not None else None})
        if omitted:
            changes[-1]["omittedRevisions"] = omitted
    require(result, "The repository loader requires a nonempty inventory.")
    current = [decode(data)["article"] for data in result.values()]
    check_targets(current)
    return result, changes


def write_candidate(output, root, baseline, files):
    # Only the inventory and the approved articles belong in the candidate.
    require(not output.resolve().is_relative_to(root.resolve()),
            "Choose a candidate outside the source catalogue.")
    # Use a named sibling for an atomic no-clobber installation of the complete ZIP.
    with tempfile.NamedTemporaryFile(dir=output.parent, prefix=".catalogue-") as pending:
        # ZipInfo's default timestamp makes identical inputs produce identical bytes.
        with ZipFile(pending, "w") as archive:
            for name, data in sorted(files.items()):
                archive.writestr(ZipInfo(f"knowledges/{name}"), data)
            archive.writestr(ZipInfo(MANIFEST), inventory(files))
        pending.flush()
        os.fsync(pending.fileno())
        require(load_inventory(root)[0] == baseline, "Repository inventory changed during delivery.")
        try:
            os.link(pending.name, output)
        except FileExistsError:
            pending.seek(0)
            require(read_regular(output) == pending.read(), "Candidate output already has different contents.")
    fd = os.open(output.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--allow", type=Path, required=True)
    parser.add_argument("--catalogue", type=Path, default=Path("app/catalogue"))
    parser.add_argument("--output", type=Path, help="Write a candidate ZIP. Default is preview.")
    args = parser.parse_args(argv)
    try:
        snapshot = decode(read_regular(args.snapshot))
        scope = decode(read_regular(args.allow))
        baseline, files, identities = load_inventory(args.catalogue)
        result, changes = plan(snapshot, scope, files, identities)
        if args.output is not None:
            write_candidate(args.output, args.catalogue, baseline, result)
        print(encode({"mode": "candidate" if args.output is not None else "preview",
                      "baseline": sha(baseline), "inventory": sha(inventory(result)),
                      "changes": changes}).decode(), end="")
    except Conflict as exc:
        parser.exit(2, f"Catalogue conflict: {exc}\n")
    except (OSError, UnicodeError, RecursionError):
        parser.exit(2, "Catalogue delivery failed while reading or writing local files.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

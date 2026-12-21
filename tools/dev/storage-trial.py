"""Offline storage rehearsal for the pinned public catalogue on Linux."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile


CATALOGUE = Path(__file__).absolute().parents[2] / "app/catalogue"
BASELINE = "3a20d244aba5abf2a5e5c5896112e42ef632efab48d54a214e5dc2abceb7ea26"
TEMP = Path("/tmp")
PREFIX = "omniscenda-storage-trial-"
MANIFEST = Path("manifest.json")
INVENTORY = Path("knowledges.sha256")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()


def read_file(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        require(stat.S_ISREG(os.fstat(stream.fileno()).st_mode), f"Invalid file: {path}")
        return stream.read()


def baseline():
    for directory in (CATALOGUE.parent, CATALOGUE, CATALOGUE / "knowledges"):
        require(stat.S_ISDIR(directory.lstat().st_mode), f"Invalid source directory: {directory}")
    inventory = read_file(CATALOGUE / INVENTORY)
    require(digest(inventory) == BASELINE, "Source inventory differs from the pinned baseline")
    entries = {}
    for line in inventory.decode("ascii").splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  ([a-z0-9-]+\.json)", line)
        require(match is not None, "Invalid source inventory line")
        checksum, name = match.groups()
        require(name not in entries, f"Duplicate source file: {name}")
        entries[name] = checksum
    directory = CATALOGUE / "knowledges"
    require(len(entries) == 104 and {path.name for path in directory.iterdir()} == entries.keys(),
            "Source file membership differs from the pinned 104")
    originals = {INVENTORY: inventory}
    records = {}
    for name, checksum in entries.items():
        relative = Path("knowledges") / name
        raw = read_file(CATALOGUE / relative)
        require(digest(raw) == checksum, f"Source fingerprint mismatch: {relative}")
        record = json.loads(raw)
        require(encode(record) == raw, f"Unsupported source JSON formatting: {relative}")
        identity = record["article"]["id"]
        require(re.fullmatch(r"article-[0-9a-f]{24}", identity) and identity not in records,
                f"Invalid or duplicate identity: {identity}")
        originals[relative] = raw
        records[identity] = (name, record)
    return originals, records


def markdown(article):
    def plain(value):
        return re.sub(r"([\\`*_{}\[\]<>#!|~&.+()-])", r"\\\1", value)

    lines = ["# " + plain(article["title"]), "", plain(article["lead"])]
    for section in article["sections"]:
        lines += ["", "## " + plain(section["heading"]), "", plain(section["text"])]
    return ("\n".join(lines) + "\n").encode()


def projection(originals, records):
    files = {Path("reference") / INVENTORY: originals[INVENTORY]}
    counts = dict(articles=len(records), revisions=0, historyEvents=0,
                  currentCitations=0, currentRelations=0,
                  historicalRevisionsWithMissingCurrentCitationIds=0,
                  relationsWithoutBundledTarget=0, mediaReferences=0)
    for identity, (name, record) in records.items():
        root = Path("knowledge") / identity
        current = record["article"]
        versions = record["versions"]
        files[root / "metadata.json"] = encode({
            "id": identity, "sourceFile": name, "sourceKeyOrder": list(record),
            "currentRevision": current["revision"],
            "previousRevisions": [article["revision"] for article in versions],
        })
        files[root / "history.json"] = encode(record["history"])
        files[root / "assets/index.json"] = encode({
            "mediaReferences": [], "status": "no_media_fields_in_pinned_public_record",
            "localAssets": [],
        })
        counts["historyEvents"] += len(record["history"])
        counts["currentCitations"] += len(current["sources"])
        counts["currentRelations"] += len(current["relations"])
        current_ids = {source["id"] for source in current["sources"]}
        for article in [current, *versions]:
            number = article["revision"]
            require(article["id"] == identity and type(number) is int and number > 0,
                    f"Invalid revision for {identity}")
            revision = root / "revisions" / str(number)
            require(revision / "record.json" not in files, f"Duplicate revision: {revision}")
            files[revision / "record.json"] = encode(article)
            files[revision / "content.md"] = markdown(article)
            counts["revisions"] += 1
            citations = article["sources"]
            missing = sorted({source["id"] for source in citations} - current_ids)
            counts["historicalRevisionsWithMissingCurrentCitationIds"] += bool(missing)
            files[revision / "citations.json"] = encode({
                "publicReferences": citations, "missingFromCurrentCitationIds": missing,
                "evidenceCopies": [], "evidenceStatus": "outside_public_catalogue",
            })
            relations = [{"reference": relation, "targetStatus":
                          "bundled" if relation["target"] in records else "outside_pinned_catalogue"}
                         for relation in article["relations"]]
            counts["relationsWithoutBundledTarget"] += sum(
                row["targetStatus"] == "outside_pinned_catalogue" for row in relations
            )
            files[revision / "relations.json"] = encode(relations)
    files[MANIFEST] = encode({
        "format": 1, "sourceInventorySha256": BASELINE, "counts": counts,
        "files": {path.as_posix(): digest(files[path]) for path in sorted(files)},
    })
    return files, counts


def reconstruct(root, records):
    restored = {INVENTORY: read_file(root / "reference" / INVENTORY)}
    for identity in records:
        unit = root / "knowledge" / identity
        metadata = json.loads(read_file(unit / "metadata.json"))
        revisions = unit / "revisions"
        current = metadata["currentRevision"]
        previous = metadata["previousRevisions"]
        members = {
            "article": json.loads(read_file(revisions / str(current) / "record.json")),
            "versions": [json.loads(read_file(revisions / str(number) / "record.json"))
                         for number in previous],
            "history": json.loads(read_file(unit / "history.json")),
        }
        original = {key: members[key] for key in metadata["sourceKeyOrder"]}
        restored[Path("knowledges") / metadata["sourceFile"]] = encode(original)
    return restored


def inspect(root, expected, partial=False):
    directories = {parent for path in expected for parent in path.parents}
    present = set()

    def visit(directory):
        for path in (root / directory).iterdir():
            relative = path.relative_to(root)
            mode = path.lstat().st_mode
            if stat.S_ISDIR(mode) and relative in directories:
                visit(relative)
            elif stat.S_ISREG(mode) and relative in expected:
                require(read_file(path) == expected[relative], f"Conflicting file: {relative}")
                present.add(relative)
            else:
                raise ValueError(f"Unexpected entry: {relative}")

    visit(Path("."))
    if not partial or MANIFEST in present:
        missing = expected.keys() - present
        require(not missing, f"Missing file: {min(missing) if missing else ''}")
    return present


def publish_file(root, relative, data):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    # Both names are on /tmp. A process kill can leave only an external scratch directory.
    with tempfile.TemporaryDirectory(dir=TEMP, prefix=PREFIX + "scratch-") as scratch:
        staged = Path(scratch) / "file"
        with staged.open("xb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(staged, path)


def populate(root, expected):
    present = inspect(root, expected, partial=True)
    # The caller inserts the completion manifest (or restored inventory) last.
    for path, data in expected.items():
        if path not in present:
            publish_file(root, path, data)
    inspect(root, expected)


def new_root():
    return Path(tempfile.mkdtemp(dir=TEMP, prefix=PREFIX))


def trial_root(value):
    path = Path(value)
    require(str(path) == value and path.parent == TEMP and
            re.fullmatch(PREFIX + r"[a-z0-9_]{8}", path.name),
            "Use the temporary directory printed by start")
    return path


def run(action, destination):
    originals, records = baseline()
    expected, counts = projection(originals, records)
    root = new_root() if action == "start" else trial_root(destination)
    if action == "start":
        print(root, flush=True)
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        require(info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o700,
                "Trial directory must be owned by the caller with mode 0700")
        fcntl.flock(fd, fcntl.LOCK_EX)
        if action in {"start", "resume"}:
            populate(root, expected)
        else:
            inspect(root, expected)
        restored = reconstruct(root, records)
        require(restored == originals, "Restored files differ from the pinned source bytes")
        if action == "restore":
            output = new_root()
            print(output, flush=True)
            inventory = restored.pop(INVENTORY)
            restored[INVENTORY] = inventory
            populate(output, restored)
    finally:
        os.close(fd)
    print(json.dumps({"counts": counts, "manifestSha256": digest(expected[MANIFEST]),
                      "exactSourceFiles": len(originals)}, sort_keys=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("start", "resume", "verify", "restore"))
    parser.add_argument("destination", nargs="?")
    args = parser.parse_args()
    if (args.action == "start") != (args.destination is None):
        parser.error("start takes no destination; the other commands require the printed path")
    try:
        run(args.action, args.destination)
    except (OSError, ValueError) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    main()

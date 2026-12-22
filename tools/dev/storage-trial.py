"""Offline storage rehearsal for the pinned public catalogue on Linux."""
import argparse
from contextlib import contextmanager, ExitStack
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
MANIFEST_SHA256 = "cb0664a12a7c204900c0ef99f8c6bc11fe6e3ae8267daa6f3fe8d9012f5e4b82"
DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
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


def read_file(path, directory=None):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    with os.fdopen(fd, "rb") as stream:
        require(stat.S_ISREG(os.fstat(stream.fileno()).st_mode), f"Invalid file: {path}")
        return stream.read()


def inventory_entries(inventory):
    require(digest(inventory) == BASELINE, "Source inventory differs from the pinned baseline")
    entries = {}
    for line in inventory.decode("ascii").splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  ([a-z0-9-]+\.json)", line)
        require(match is not None, "Invalid source inventory line")
        checksum, name = match.groups()
        require(name not in entries, f"Duplicate source file: {name}")
        entries[name] = checksum
    return entries


def baseline():
    for directory in (CATALOGUE.parent, CATALOGUE, CATALOGUE / "knowledges"):
        require(stat.S_ISDIR(directory.lstat().st_mode), f"Invalid source directory: {directory}")
    inventory = read_file(CATALOGUE / INVENTORY)
    entries = inventory_entries(inventory)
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
    return files


def reconstruct(files):
    inventory = files[Path("reference") / INVENTORY]
    entries = inventory_entries(inventory)
    restored = {INVENTORY: inventory}
    for path in files:
        if len(path.parts) != 3 or path.name != "metadata.json":
            continue
        unit = path.parent
        metadata = json.loads(files[path])
        current = metadata["currentRevision"]
        previous = metadata["previousRevisions"]
        revisions = unit / "revisions"
        members = {
            "article": json.loads(files[revisions / str(current) / "record.json"]),
            "versions": [json.loads(files[revisions / str(number) / "record.json"])
                         for number in previous],
            "history": json.loads(files[unit / "history.json"]),
        }
        name = metadata["sourceFile"]
        relative = Path("knowledges") / name
        require(name in entries and relative not in restored, f"Unexpected source file: {name}")
        raw = encode({key: members[key] for key in metadata["sourceKeyOrder"]})
        require(digest(raw) == entries[name], f"Restored fingerprint mismatch: {relative}")
        restored[relative] = raw
    require(len(restored) == len(entries) + 1, "Restored file membership differs from inventory")
    return restored


@contextmanager
def open_directory(path, parent=None):
    fd = os.open(path, DIRECTORY_FLAGS, dir_fd=parent)
    try:
        yield fd
    finally:
        os.close(fd)


@contextmanager
def locked_root(path):
    with open_directory(path) as fd:
        info = os.fstat(fd)
        require(info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o700,
                "Trial directory must be owned by the caller with mode 0700")
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield fd


def inspect(root, expected, partial=False):
    directories = {parent for path in expected for parent in path.parents}
    present = {}

    def visit(fd, directory):
        for name in os.listdir(fd):
            relative = directory / name
            mode = os.stat(name, dir_fd=fd, follow_symlinks=False).st_mode
            if stat.S_ISDIR(mode) and relative in directories:
                with open_directory(name, fd) as child:
                    visit(child, relative)
            elif stat.S_ISREG(mode) and relative in expected:
                present[relative] = read_file(name, fd)
            else:
                raise ValueError(f"Unexpected entry: {relative}")

    visit(root, Path("."))
    if not partial or MANIFEST in present:
        missing = expected.keys() - present.keys()
        require(not missing, f"Missing file: {min(missing) if missing else ''}")
    return present


def verify_bundle(root):
    manifest_bytes = read_file(MANIFEST, root)
    require(digest(manifest_bytes) == MANIFEST_SHA256, "Manifest differs from the pinned baseline")
    manifest = json.loads(manifest_bytes)
    # The pinned manifest authenticates the paths and hashes before they are used.
    expected = {Path(path): checksum for path, checksum in manifest["files"].items()}
    expected[MANIFEST] = MANIFEST_SHA256
    files = inspect(root, expected)
    for path, raw in files.items():
        require(digest(raw) == expected[path], f"Conflicting file: {path}")
    return reconstruct(files), manifest["counts"]


def publish_file(root, relative, data):
    # Stage outside the destination so an interruption leaves only complete output files.
    with tempfile.TemporaryDirectory(dir=TEMP, prefix=PREFIX + "scratch-") as scratch:
        staged = Path(scratch) / "file"
        with staged.open("xb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        with ExitStack() as stack:
            directory = root
            for name in relative.parts[:-1]:
                try:
                    os.mkdir(name, dir_fd=directory)
                except FileExistsError:
                    pass
                directory = stack.enter_context(open_directory(name, directory))
            os.link(staged, relative.name, dst_dir_fd=directory)


def require_matching(present, expected):
    for path, raw in present.items():
        require(raw == expected[path], f"Conflicting file: {path}")


def populate(root, expected):
    present = inspect(root, expected, partial=True)
    require_matching(present, expected)
    # The caller inserts the completion manifest (or restored inventory) last.
    for path, data in expected.items():
        if path not in present:
            publish_file(root, path, data)
    require_matching(inspect(root, expected), expected)


def new_root():
    return Path(tempfile.mkdtemp(dir=TEMP, prefix=PREFIX))


def trial_root(value):
    path = Path(value)
    require(str(path) == value and path.parent == TEMP and
            re.fullmatch(PREFIX + r"[a-z0-9_]{8}", path.name),
            "Use a temporary directory printed by start or restore")
    return path


def run(action, destination, output=None):
    root = new_root() if action == "start" else trial_root(destination)
    if output is not None:
        output = trial_root(output)
        require(output != root, "Restore output must differ from the trial directory")
    if action == "start":
        print(root, flush=True)
    with locked_root(root) as fd:
        if action in {"start", "resume"}:
            originals, records = baseline()
            expected = projection(originals, records)
            require(digest(expected[MANIFEST]) == MANIFEST_SHA256,
                    "Generated manifest differs from the pinned baseline")
            populate(fd, expected)
        restored, counts = verify_bundle(fd)
    if action == "restore":
        if output is None:
            output = new_root()
        with locked_root(output) as fd:
            print(output, flush=True)
            inventory = restored.pop(INVENTORY)
            restored[INVENTORY] = inventory
            populate(fd, restored)
    print(json.dumps({"counts": counts, "manifestSha256": MANIFEST_SHA256,
                      "exactSourceFiles": len(restored)}, sort_keys=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("start", "resume", "verify", "restore"))
    parser.add_argument("destination", nargs="?")
    parser.add_argument("output", nargs="?", help="existing output directory for restore")
    args = parser.parse_args()
    if (args.action == "start") != (args.destination is None):
        parser.error("start takes no destination; the other commands require the printed path")
    if args.output is not None and args.action != "restore":
        parser.error("only restore accepts an output directory")
    try:
        run(args.action, args.destination, args.output)
    except (OSError, ValueError) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    main()

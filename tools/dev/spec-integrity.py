"""Check the recovered specification baselines without changing any files."""

import argparse
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
SPECIFICATIONS = "docs/specifications"
MANIFEST = "baseline.sha256"
REQUIRED = (
    "README.md",
    "current/README.md",
    "current/access.md",
    "current/acquisition.md",
    "current/application.md",
    "current/composition.md",
    "current/contributions.md",
    "current/decisions.md",
    "current/operations.md",
    "current/publication.md",
    "current/reader.md",
    "current/web.md",
    "target/README.md",
    "target/acquisition.md",
    "target/composition.md",
    "target/decisions.md",
    "target/publication.md",
    "target/qualification.md",
    "target/reader.md",
)
START = b"<!-- baseline:start -->"
END = b"<!-- baseline:end -->"
FENCE = re.compile(rb" {0,3}(`{3,}|~{3,})(.*)")
CHECKSUM_LINE = re.compile(rb"([0-9a-f]{64}) [ *](.+)")
REGULAR_MODES = (b"100644", b"100755")


def lf_lines(data, name):
    if b"\r" in data or not data.endswith(b"\n"):
        raise ValueError(f"{name}: expected LF line endings and a final newline")
    return data[:-1].split(b"\n")


def parse_manifest(data):
    digests = {}
    allowed = {name.encode(): name for name in REQUIRED}
    for number, line in enumerate(lf_lines(data, MANIFEST), 1):
        match = CHECKSUM_LINE.fullmatch(line)
        if not match:
            raise ValueError(f"{MANIFEST}:{number}: invalid sha256sum record")
        digest, raw_name = match.groups()
        if raw_name not in allowed:
            raise ValueError(f"{MANIFEST}:{number}: unexpected path {raw_name!r}")
        name = allowed[raw_name]
        if name in digests:
            raise ValueError(f"{MANIFEST}:{number}: duplicate path {name}")
        digests[name] = digest.decode("ascii")
    missing = [name for name in REQUIRED if name not in digests]
    if missing:
        raise ValueError(f"{MANIFEST}: missing paths: {', '.join(missing)}")
    return digests


def fence_opener(line):
    match = FENCE.fullmatch(line)
    if match:
        marker, info = match.groups()
        if marker.startswith(b"~") or b"`" not in info:
            return marker
    return None


def closes_fence(line, marker):
    match = FENCE.fullmatch(line)
    if not match:
        return False
    candidate, rest = match.groups()
    return candidate.startswith(marker) and not rest.strip(b" \t")


def check_active(lines, name):
    has_text = False
    in_comment = False
    open_fence = None
    for line in lines:
        if open_fence:
            if closes_fence(line, open_fence):
                open_fence = None
            else:
                has_text |= bool(line.strip())
            continue
        if not in_comment:
            open_fence = fence_opener(line)
            if open_fence:
                continue
        while line:
            if in_comment:
                _, end, line = line.partition(b"-->")
                in_comment = not end
            else:
                text, start, line = line.partition(b"<!--")
                has_text |= bool(text.strip())
                in_comment = bool(start)
    if open_fence:
        raise ValueError(f"{name}: baseline fence overlaps another code block")
    if not has_text or in_comment:
        raise ValueError(f"{name}: expected active text and closed comments before the baseline")


def baseline(data, name):
    lines = lf_lines(data, name)
    if lines.count(START) != 1 or lines.count(END) != 1:
        raise ValueError(f"{name}: expected exactly one start and one end marker")
    start, end = lines.index(START), lines.index(END)
    if start < 1 or end <= start + 1 or end != len(lines) - 2:
        raise ValueError(f"{name}: expected a nonempty terminal baseline block")

    opener = lines[start - 1]
    marker = fence_opener(opener)
    if marker is None or not opener.startswith(marker) or not closes_fence(lines[-1], marker):
        raise ValueError(f"{name}: baseline markers must be inside a top-level fenced code block")

    active = lines[:start - 1]
    # The provenance heading and disclaimer alone are not an active contract.
    marker_line = "## Historical source · e914c31".encode()
    if marker_line in active:
        active = active[:active.index(marker_line)]
    check_active(active, name)
    if any(closes_fence(line, marker) for line in lines[start + 1:end]):
        raise ValueError(f"{name}: baseline fence overlaps another code block")

    return b"\n".join(lines[start + 1:end]) + b"\n"


def read_worktree(root, name):
    path = root
    parts = Path(SPECIFICATIONS, name).parts
    for part in parts[:-1]:
        path /= part
        if not stat.S_ISDIR(path.lstat().st_mode):
            raise ValueError(f"{name}: expected a directory at {path.relative_to(root)}")
    path /= parts[-1]
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError(f"{name}: expected a regular file")
    return path.read_bytes()


def git(root, *args, missing_head=False):
    result = subprocess.run(
        ["git", "--no-optional-locks", "--no-replace-objects", "--literal-pathspecs", *args],
        cwd=root,
        env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
        stdout=subprocess.PIPE,
        check=False,
    )
    if missing_head and result.returncode == 1:
        return None
    result.check_returncode()
    return result.stdout


def staged_reader(root):
    if git(root, "rev-parse", "--show-prefix") != b"\n":
        raise ValueError("--staged requires the repository root")
    paths = {f"{SPECIFICATIONS}/{name}": name for name in (MANIFEST, *REQUIRED)}
    manifest_path = f"{SPECIFICATIONS}/{MANIFEST}"
    entries = {}
    for record in git(root, "ls-files", "--stage", "-z", "--", *paths).split(b"\0"):
        if not record:
            continue
        metadata, raw_path = record.split(b"\t", 1)
        path = raw_path.decode()
        if path not in paths:
            continue
        mode, oid, stage = metadata.split()
        name = paths[path]
        if stage != b"0":
            raise ValueError(f"{name}: unmerged index entry")
        entries[name] = (mode, oid)

    head = git(root, "rev-parse", "--verify", "--quiet", "HEAD", missing_head=True)
    if head is not None:
        record = git(root, "ls-tree", "-z", head.strip().decode("ascii"), "--", manifest_path)
        if record:
            metadata, _ = record.split(b"\t", 1)
            mode, _, oid = metadata.split()
            if entries.get(MANIFEST) != (mode, oid):
                raise ValueError(f"{MANIFEST}: index must preserve the manifest from HEAD")

    def read(name):
        if name not in entries:
            raise ValueError(f"{name}: missing from the index")
        mode, oid = entries[name]
        if mode not in REGULAR_MODES:
            raise ValueError(f"{name}: expected a regular file in the index")
        return git(root, "cat-file", "blob", oid.decode("ascii"))

    return read


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staged", action="store_true", help="Check the Git index and protect the HEAD manifest.")
    args = parser.parse_args()
    try:
        read = staged_reader(ROOT) if args.staged else lambda name: read_worktree(ROOT, name)
        expected = parse_manifest(read(MANIFEST))
        for name in REQUIRED:
            digest = hashlib.sha256(baseline(read(name), name)).hexdigest()
            if digest != expected[name]:
                raise ValueError(f"{name}: baseline SHA-256 mismatch")
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"Specification integrity check failed: {error}", file=sys.stderr)
        return 1
    print(f"Verified {len(REQUIRED)} specification baselines.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

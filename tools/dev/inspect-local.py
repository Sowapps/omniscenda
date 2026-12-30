"""Report drift in the private inventory. Read-only."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--baseline", type=Path, help="Compare against a saved delivery inventory")
parser.add_argument("--transfer", action="store_true", help="Verify every transferred file, excluding state and supervisor")
args = parser.parse_args()
root = Path(__file__).resolve().parents[2]
local = root / "local"
manifest = args.baseline or local / "MANIFEST.json"
if (args.baseline or args.transfer) and not manifest.is_file():
    sys.exit("Missing comparison inventory.")
if local.is_symlink() or manifest.is_symlink():
    sys.exit("Linked installation. Review manually.")
baseline = json.loads(manifest.read_text()) if manifest.is_file() else {}
# Only look at former program and documentation paths. State stays private.
retired = ("docs", "AGENTS.md", "CLAUDE.md")
changed = [f"Retired private instructions path: {name}" for name in retired
           if (local / name).exists() or (local / name).is_symlink()]
roots = ("adp.sh", "probe.py", "AGENTS.md", "README.md", "tools", "hooks", "launch", "docs", "CLAUDE.md", "work", "notes")
if args.transfer:
    roots = tuple(entry.name for entry in local.iterdir() if entry.name not in ("state", "supervisor", "MANIFEST.json"))
actual = set()
total = 0
for name in roots:
    top = local / name
    if top.is_symlink():
        sys.exit("Linked installation. Review manually.")
    if not top.exists():
        continue
    for item in ([top] if not top.is_dir() else top.rglob("*")):
        path = item.relative_to(local).as_posix()
        if item.is_symlink():
            sys.exit("Linked file. Review manually.")
        if (not args.transfer and item.suffix == ".pyc") or item.is_dir():
            continue
        if not item.is_file():
            sys.exit("Unexpected private file type. Review manually.")
        actual.add(path)
        data = item.read_bytes()
        total += len(data)
        expected = baseline.get(path, {})
        if hashlib.sha256(data).hexdigest() != expected.get("sha256") or (args.transfer and len(data) != expected.get("bytes")):
            changed.append(path)
if args.transfer:
    changed.extend(name for name in set(baseline) - actual if name.split('/')[0] not in ('state', 'supervisor'))
for name in (() if args.transfer else baseline):
    if (name in roots or name.startswith(("tools/", "hooks/", "launch/", "docs/", "work/", "notes/"))) and ".." not in Path(name).parts:
        if not (local / name).is_file():
            changed.append(name)
if (local / "adp.sh").exists():
    changed.append("adp.sh is a private launcher. Use scripts/dev/adp.sh")
for name in sorted(set(changed)):
    print("Review private change", name)
if changed:
    sys.exit(2)
if args.transfer:
    print("Checked", len(actual), "files,", total, "bytes excluding manifest")
    print("Manifest SHA-256", hashlib.sha256(manifest.read_bytes()).hexdigest())
elif baseline:
    print("Private files checked against", manifest)
    if not args.baseline:
        print("For migration, also compare the original delivery with --baseline FILE.")
else:
    print("No previous private tools detected.")

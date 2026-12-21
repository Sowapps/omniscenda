"""Report tool drift. Optionally install a shortcut after preserving a verified predecessor."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
mode = parser.add_mutually_exclusive_group()
mode.add_argument("--install-shortcut", action="store_true")
mode.add_argument("--baseline", type=Path, help="Compare against a saved delivery inventory without installing")
args = parser.parse_args()
root = Path(__file__).resolve().parents[2]
local = root / "local"
manifest = args.baseline or local / "MANIFEST.json"
if args.baseline and not manifest.is_file():
    sys.exit("Missing comparison inventory.")
shortcut = local / "adp.sh"
wrapper = b'#!/usr/bin/env bash\nset -eu\nexec bash "$(dirname -- "$0")/../tools/dev/adp.sh" "$@"\n'
if local.is_symlink() or manifest.is_symlink() or shortcut.is_symlink():
    sys.exit("Linked installation. Review manually.")
installed = shortcut.is_file() and shortcut.read_bytes() == wrapper
baseline = json.loads(manifest.read_text()) if manifest.is_file() else {}
# Only look at former program and documentation paths. State stays private.
changed = []
roots = ("adp.sh", "probe.py", "AGENTS.md", "README.md", "tools", "hooks", "launch", "docs")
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
        if item == shortcut and installed:
            if args.baseline:
                print("Versioned shortcut in use. Compare the previous launcher separately.")
            continue
        if item.suffix == ".pyc" or item.is_dir():
            continue
        if not item.is_file():
            sys.exit("Unexpected private file type. Review manually.")
        if hashlib.sha256(item.read_bytes()).hexdigest() != baseline.get(path, {}).get("sha256"):
            changed.append(path)
for name in baseline:
    if (name in roots or name.startswith(("tools/", "hooks/", "launch/", "docs/"))) and ".." not in Path(name).parts:
        if not (local / name).is_file():
            changed.append(name)
for name in sorted(changed):
    print("Review private change", name)
if changed:
    sys.exit(2)
if baseline:
    print("Private files checked against", manifest)
    if not args.baseline:
        print("For migration, also compare the original delivery with --baseline FILE.")
else:
    print("No previous private tools detected.")
if installed:
    if not shortcut.stat().st_mode & 0o100:
        if not args.install_shortcut:
            sys.exit("Shortcut lacks owner execute permission.")
        if shortcut.stat().st_nlink != 1:
            sys.exit("Review linked shortcut before restoring owner execute permission.")
        shortcut.chmod(0o700)
    print("Versioned shortcut already installed.")
elif args.install_shortcut:
    os.umask(0o077)
    local.mkdir(exist_ok=True)
    if not (root / "tools/dev/adp.sh").is_file():
        sys.exit("Missing versioned launcher.")
    with tempfile.TemporaryDirectory(dir=local) as work:
        staged = Path(work) / "adp.sh"
        staged.write_bytes(wrapper)
        staged.chmod(0o700)
        if "adp.sh" in baseline:
            backup = local / "adp.sh.previous"
            if not backup.exists() and not backup.is_symlink():
                os.link(shortcut, backup, follow_symlinks=False)
            if (backup.is_symlink() or shortcut.is_symlink() or not backup.samefile(shortcut)
                    or hashlib.sha256(backup.read_bytes()).hexdigest() != baseline["adp.sh"]["sha256"]):
                sys.exit("Preserve and review the previous launcher.")
            os.replace(staged, shortcut)
        else:
            os.link(staged, shortcut)
    print("Installed local/adp.sh. Verify the binding with ./local/adp.sh --status.")

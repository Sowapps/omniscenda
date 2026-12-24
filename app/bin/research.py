"""Preview work and inspect decision quality on one private founder snapshot."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from exchange import directory
from research_impact import preview
from research_sample import sample
from research_simulation import simulate
from storage_path import instance_path


def snapshot(home):
    home = directory(instance_path(home))
    keys = directory(home / "keys")
    key = keys / "founder.key"
    if key.is_symlink() or not key.is_file() or key.stat().st_mode & 0o077:
        raise ValueError("An owner-only founder key is required.")
    response = subprocess.run(
        ["php", "bin/private.php", "call", "list", str(key)], input=b"{}", capture_output=True,
        env={**os.environ, "OS_PRIVATE_HOME": str(home)}, cwd=Path(__file__).resolve().parents[1], timeout=12,
    )
    if response.returncode:
        raise ValueError("Could not read the private founder snapshot.")
    view = json.loads(response.stdout)
    return view["version"], view["research"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=os.environ.get("OS_PRIVATE_HOME"))
    commands = parser.add_subparsers(dest="action", required=True)
    impact = commands.add_parser("preview", help="Find dependencies before changing an edition or guide.")
    group = impact.add_mutually_exclusive_group(required=True)
    group.add_argument("--edition", help="Old source edition SHA-256.")
    group.add_argument("--role", choices=["author","reviewer","validator"])
    impact.add_argument("--guide", help="Old guide SHA-256 for the selected role.")
    quality = commands.add_parser("sample", help="Select reproducible cases for independent review.")
    quality.add_argument("--seed", required=True)
    quality.add_argument("--limit", type=int, required=True)
    queue = commands.add_parser("simulate", help="Inspect the next queue step without reserving it.")
    queue.add_argument("--slots", type=int, choices=range(5), help="Available slots after quota and host checks. Omit if unknown.")
    args = parser.parse_args()
    if args.home is None:
        parser.error("Provide --home or OS_PRIVATE_HOME.")
    if args.action == "preview" and bool(args.role) != bool(args.guide):
        parser.error("Provide --role and --guide together.")
    version, data = snapshot(args.home)
    if args.action == "preview":
        result = preview(data, edition=args.edition, role=args.role, guide=args.guide)
    elif args.action == "sample":
        result = sample(data, seed=args.seed, limit=args.limit)
    else:
        result = simulate(data, now=int(time.time()), slots=args.slots)
    print(json.dumps({"version":version, "action":args.action, "result":result}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as error:
        print(str(error) if isinstance(error, ValueError) else "Cannot read research data.", file=sys.stderr)
        sys.exit(1)

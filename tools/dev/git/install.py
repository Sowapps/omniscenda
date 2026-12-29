"""Preview local Git events or register them without replacing another hook."""
import argparse
import os
from pathlib import Path
import subprocess as sp
import sys

root = Path(__file__).resolve().parents[3]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--install", action="store_true")
args = parser.parse_args()
custom = sp.run(["git", "config", "--get", "core.hooksPath"], cwd=root, capture_output=True)
if custom.returncode != 1:
    sys.exit("Review the existing hooks path before installing.")
hooks = Path(sp.check_output(["git", "rev-parse", "--path-format=absolute", "--git-path", "hooks"],
                             cwd=root, text=True).strip())
if hooks.is_symlink() or not hooks.is_dir():
    sys.exit("Expected a local Git hooks directory.")
pending = {}
for event in ("pre-commit", "commit-msg", "pre-push"):
    path = hooks / event
    # Git runs these events at the worktree root, including in linked worktrees.
    script = '#!/bin/sh\nexec python3 -IB tools/dev/git/' + event + '.py "$@"\n'
    if event == "pre-push":  # An older branch does not hold it yet.
        script = script.replace("exec", "[ -f tools/dev/git/pre-push.py ] || exit 0\nexec")
    if path.is_symlink() or (path.exists() and
            (path.read_text() != script or not path.stat().st_mode & 0o100)):
        sys.exit(f"Preserve and review existing {event} hook.")
    if not path.exists():
        pending[path] = script
if args.install:
    for path, script in pending.items():
        # Whole and executable before it takes its name, so that a cut leaves nothing half made.
        ready = path.with_name(f".{path.name}.{os.getpid()}")
        ready.write_text(script)
        ready.chmod(0o755)
        try:
            os.link(ready, path)
        finally:
            ready.unlink()
print("Git hooks ready" if not pending or args.install else "Preview only. Would add " +
      ", ".join(p.name for p in pending))

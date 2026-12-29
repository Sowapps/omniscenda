"""Check again every commit that leaves: a hook of the commit can be absent on the computer that made it."""
from pathlib import Path
import subprocess as sp
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import specifications as specs

NONE = "0" * 40
failed = False
for line in sys.stdin:
    local, tip, remote, known = line.split()
    if tip == NONE:  # A branch that is removed.
        continue
    # A forced update knows the former tip. What another branch of the remote already holds was checked there.
    excluded = [known] if known != NONE and specs.git("cat-file", "-e", known).returncode == 0 else []
    listed = sp.run(["git", "rev-list", "--no-merges", tip, "--not", "--remotes", *excluded], cwd=specs.ROOT, capture_output=True, text=True, check=True).stdout.split()
    for revision in listed:
        if found := specs.committed(revision):
            print(revision[:10], specs.advice(found), file=sys.stderr)
            failed = True
sys.exit(1 if failed else 0)

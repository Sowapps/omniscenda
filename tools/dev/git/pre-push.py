"""Check again every commit that leaves: a hook of the commit can be absent on the computer that made it."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import specifications as specs

NONE = "0" * 40
failed = False
# Only what this very remote already holds was checked there. Another one says nothing of it.
remote, address = (sys.argv[1:3] + ["", ""])[:2]
known_as = [name for name in specs.git("remote").stdout.split() if name == remote or address in specs.git("remote", "get-url", "--push", "--all", name).stdout.split()]
held = [f"--remotes={name}" for name in known_as]
for line in sys.stdin:
    _, tip, _, known = line.split()
    if tip == NONE:  # A branch that is removed.
        continue
    # A forced update knows the former tip. What another branch of the remote already holds was checked there.
    excluded = [known] if known != NONE and specs.git("cat-file", "-e", known, check=False).returncode == 0 else []
    for revision in specs.git("rev-list", tip, "--not", *held, *excluded).stdout.split():
        if found := specs.committed(revision):
            print(revision[:10], specs.advice(found), file=sys.stderr)
            failed = True
sys.exit(1 if failed else 0)

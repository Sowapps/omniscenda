"""The version common to all the components, and when each component last changed.

python3 -IB tools/dev/versions.py [REVISION] [--json]
python3 -IB tools/dev/versions.py next [major|minor|patch|candidate|stable]   write the next number in app/config/version.json

An incompatibility raises the major number, a feature the minor one, a correction the patch one: each starts again at -r1. A candidate raises rN only.
A stable version drops the suffix, and only the operator decides it. This tells what the sources hold and never what is installed somewhere.
"""
import hashlib
import json
from pathlib import Path
import re
import subprocess as sp
import sys

ROOT = Path(__file__).resolve().parents[2]
FILE = "app/config/version.json"
VERSION = re.compile(r"v(\d+)\.(\d+)\.(\d+)(?:-r([1-9]\d*))?")
# The first component whose place matches owns a file. Together they hold every source of the product.
COMPONENTS = (
    ("échange", ("app/bin/knowledge_exchange.py", "app/bin/knowledge_edition.py", "app/bin/catalogue_tree.py", "app/bin/catalogue_navigation.py", "app/bin/catalogue_delivery.py",
                 "app/bin/check-edition.php", "app/bin/edition-check.py", "app/bin/v1_links.py", "app/bin/knowledge_links.py", "app/bin/knowledge_losses.py")),
    ("site", ("app/src/", "app/public/", "app/web/", "app/packages/", "app/bootstrap.php", "app/composer.json", "app/composer.lock", "app/bin/console")),
    ("écriture", ("app/bin/", "app/skills/", "app/config/", "app/requirements/", "app/requirements.txt")),
    ("conteneur", ("docker/",)),
    ("outils", ("scripts/", "tools/")),
)
# No source of the product: its texts, its trials, its knowledges and its version itself. The skills are texts that an agent follows.
OUTSIDE = ("app/tests/", "app/manual/", "app/catalogue/", "docs/", "knowledges/", "corpus/", "notes/", "share/", "toolkit/")


def git(*args):
    return sp.run(["git", "--no-replace-objects", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def owner(path):
    if path == FILE or "/" not in path or path.startswith(OUTSIDE) or path.endswith(".gitignore") or path.endswith(".md") and not path.startswith("app/skills/"):
        return None
    if path.startswith(("app/bin/",)) and path.endswith(".php"):
        return "échange" if path in COMPONENTS[0][1] else "site"
    for name, places in COMPONENTS:
        if any(path.startswith(place) if place.endswith("/") else path == place for place in places):
            return name
    return "sans composant"


def version_at(revision):
    """The number that a commit carries. Before the file existed, the first tag that holds it."""
    found = sp.run(["git", "show", f"{revision}:{FILE}"], cwd=ROOT, capture_output=True, text=True)
    if found.returncode == 0:
        return json.loads(found.stdout)["version"]
    tags = git("tag", "--contains", revision, "--sort=creatordate", "--list", "v*").split()
    return tags[0] if tags else "v1.6.0-r1"


def components(revision):
    """For each component: a digest of its sources, then the last commit that changed them, its day and the version at that time."""
    held = {}
    for row in git("ls-tree", "-r", "-z", "--full-tree", revision).split("\0"):
        if row:
            meta, path = row.split("\t", 1)
            if name := owner(path):
                held.setdefault(name, []).append((path, meta))
    waiting, last = set(held), {}
    # Of a merge, only the files that differ from all its parents are named: what its resolution itself changed.
    for block in git("log", "--diff-merges=combined", "--name-only", "--no-renames", "-z", "--format=%x01%H %cs", revision).split("\x01")[1:]:
        head, *names = block.replace("\n", "\0").split("\0")
        for name in {owner(path) for path in names if path} & waiting:
            commit, day = head.split()
            last[name] = dict(commit=commit[:8], day=day, version=version_at(commit))
            waiting.discard(name)
        if not waiting:
            break
    return {name: dict(digest=hashlib.sha256(repr(sorted(rows)).encode()).hexdigest()[:16], **last.get(name, {})) for name, rows in sorted(held.items())}


def following(version, kind):
    major, minor, patch, candidate = (int(n or 0) for n in VERSION.fullmatch(version).groups())
    if kind == "candidate" and candidate:
        return f"v{major}.{minor}.{patch}-r{candidate + 1}"
    if kind == "stable" and candidate:
        return f"v{major}.{minor}.{patch}"
    raised = {"major": (major + 1, 0, 0), "minor": (major, minor + 1, 0), "patch": (major, minor, patch + 1)}
    if kind not in raised:
        raise ValueError(f"{version} is stable already: raise its major, minor or patch number")
    return "v{}.{}.{}-r1".format(*raised[kind])


def main():
    args = [a for a in sys.argv[1:] if a != "--json"]
    if args[:1] == ["next"]:
        path = ROOT / FILE
        now = json.loads(path.read_bytes())["version"]
        new = following(now, args[1] if len(args) > 1 else "candidate")
        path.write_text(json.dumps(dict(version=new)) + "\n")
        print(now, "->", new)
        return
    revision = git("rev-parse", "--verify", "--end-of-options", (args or ["HEAD"])[0] + "^{commit}").strip()
    result = dict(version=version_at(revision), revision=revision, components=components(revision))
    if "--json" in sys.argv:
        print(json.dumps(result, ensure_ascii=False, indent=1))
        return
    print("Version", result["version"], "·", revision[:8])
    for name, row in result["components"].items():
        print(f"  {name:12} modifié en {row.get('version', '?'):10} le {row.get('day', '?')} · {row.get('commit', '?')}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, sp.CalledProcessError) as error:
        sys.exit(str(error))

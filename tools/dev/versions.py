"""The version common to all the components, and when each component last changed.

python3 -IB tools/dev/versions.py [REVISION] [--json]
python3 -IB tools/dev/versions.py next [major|minor|patch|candidate|stable]   write the next number in app/config/version.json

An incompatibility raises the major number, a feature the minor one, a correction the patch one: each starts again at -r1. A candidate raises rN only.
A stable version drops the suffix, and only the operator decides it. This tells what the sources hold and never what is installed somewhere.
"""
import hashlib
import json
import os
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
    ("site", ("app/src/", "app/public/", "app/web/", "app/packages/", "app/bootstrap.php", "app/composer.json", "app/composer.lock", "app/bin/console",
              "app/config/views.json", "app/config/operations.json", "app/config/extensions.json", "app/config/parameters.json",
              "app/bin/v1_api.py", "app/bin/v1_reader.py")),
    ("écriture", ("app/bin/acquire.php", "app/bin/", "app/skills/", "app/config/", "app/requirements/", "app/requirements.txt")),
    ("conteneur", ("docker/",)),
    ("outils", ("scripts/", "tools/")),
)
# No source of the product: its texts, its trials, its knowledges and its version itself. The skills are texts that an agent follows.
OUTSIDE = ("app/tests/", "app/manual/", "app/catalogue/", "docs/", "knowledges/", "corpus/", "notes/", "share/", "toolkit/")


def git(*args):
    """From this repository alone: a partial copy asks nothing from its remote."""
    done = sp.run(["git", "--no-replace-objects", *args], cwd=ROOT, capture_output=True, text=True, env={**os.environ, "GIT_NO_LAZY_FETCH": "1"})
    if done.returncode:
        raise ValueError(f"git {args[0]} failed: " + (done.stderr.strip().splitlines() or ["no reason"])[-1][:200])
    return done.stdout


def owner(path):
    if path == FILE or "/" not in path or path.startswith(OUTSIDE) or path.endswith(".gitignore") or path.endswith(".md") and not path.startswith(("app/skills/", "app/config/")):
        return None
    if path.startswith("app/bin/") and path.endswith(".php") and path != "app/bin/acquire.php":
        return "échange" if path in COMPONENTS[0][1] else "site"
    for name, places in COMPONENTS:
        if any(path.startswith(place) if place.endswith("/") else path == place for place in places):
            return name
    return "sans composant"


def version_at(revision):
    """The number that a commit carries. Before the file existed, the first tag that has this commit in its past, or nothing when no tag tells it."""
    if git("ls-tree", "--name-only", "--full-tree", revision, "--", FILE):
        return json.loads(git("show", f"{revision}:{FILE}"))["version"]
    tags = git("tag", "--contains", revision, "--sort=creatordate", "--list", "v*").split()
    return tags[0] if tags else None


def places(name, revision="HEAD"):
    """Where the sources of a component stand, for Git. It follows the same rule as `owner`."""
    own = dict(COMPONENTS)[name]
    exchange, texts = dict(COMPONENTS)["échange"], [f":(exclude,glob){part}**/*.md" for part in own if part.endswith("/") and part not in ("app/skills/", "app/config/")]
    texts += [f":(exclude,glob){part}**/.gitignore" for part in own if part.endswith("/")]
    if name == "échange":
        return list(own)
    taken = [f":(exclude){path}" for path in (*exchange, FILE)]
    if name == "site":
        return [*own, ":(glob)app/bin/**/*.php", ":(exclude)app/bin/acquire.php", *taken, *texts]
    if name == "écriture":
        return [*own, *taken, ":(exclude)app/bin/console", *[f":(exclude){path}" for path in dict(COMPONENTS)["site"] if path.startswith(("app/config/", "app/bin/v1_"))], *[f":(exclude){path}" for path in git("ls-tree", "-r", "--name-only", "--full-tree", revision, "--", "app/bin/").split() if path.endswith(".php") and path != "app/bin/acquire.php"], *texts]
    return [*own, *texts]


def components(revision):
    """For each component: a digest of its sources, then the last commit that changed them, its day and the version at that time."""
    held = {}
    for row in git("ls-tree", "-r", "-z", "--full-tree", revision).split("\0"):
        if row:
            meta, path = row.split("\t", 1)
            if name := owner(path):
                held.setdefault(name, []).append((path, meta))
    last = {}
    for name in held:
        # Git follows the side of a merge that these sources come from. A merge counts only when its resolution itself changed them.
        if name != "sans composant" and (found := git("log", "-1", "--format=%H %cs", revision, "--", *places(name, revision)).split()):
            last[name] = dict(commit=found[0][:8], day=found[1], version=version_at(found[0]))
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
        if len(args) > 2 or "--json" in sys.argv:
            sys.exit(__doc__)
        path = ROOT / FILE
        now = json.loads(path.read_bytes())["version"]
        new = following(now, args[1] if len(args) > 1 else "candidate")
        pending = path.with_suffix(f".{os.getpid()}")
        pending.write_text(json.dumps(dict(version=new)) + "\n")
        os.replace(pending, path)
        print(now, "->", new)
        return
    if len(args) > 1:
        sys.exit(__doc__)
    revision = git("rev-parse", "--verify", "--end-of-options", (args or ["HEAD"])[0] + "^{commit}").strip()
    result = dict(version=version_at(revision), revision=revision, components=components(revision))
    if "--json" in sys.argv:
        print(json.dumps(result, ensure_ascii=False, indent=1))
        return
    print("Version", result["version"] or "inconnue", "·", revision[:8])
    for name, row in result["components"].items():
        print(f"  {name:12} modifié en {row.get('version') or '?':10} le {row.get('day', '?')} · {row.get('commit', '?')}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as error:
        sys.exit(str(error))

"""A change of the product brings its specifications up to date: its chapters, and the lists of what is done and still to do.

The only way out is a line « Specs: up to date - REASON » in the message of the commit, for one that catches up or that is a part of an item still open.
"""
from pathlib import Path
import re
import runpy
import subprocess as sp

ROOT = Path(__file__).resolve().parents[3]
TOOL = ROOT / "tools/dev/progress.py"
SAID = re.compile(r"^Specs: up to date - (\S.{9,})$", re.M)
KNOWLEDGES = ("knowledge/", "knowledges/", "corpus/", "app/catalogue/")


def product(names):
    """Sources of the application and of its engineering agents. Documents and trials are none."""
    return [p for p in names if p != "app/config/version.json" and p.startswith(("app/", "scripts/dev/agents/")) and not p.startswith(("app/tests/", "app/manual/", *KNOWLEDGES))
            and not (p.endswith(".md") and not p.startswith("app/skills/"))]


def chapters(names):
    """The chapters that a change of the product or of its knowledges leaves behind. The two lists are no chapter: they have their own rule."""
    stock = any(p.startswith(("knowledge/", "knowledges/", "corpus/", "app/catalogue/knowledges/", "app/catalogue/markdown/")) for p in names)
    if not product(names) and not stock:
        return []
    return [area for area in ("target", "current") if not any(p.startswith(f"docs/specifications/{area}/") and p.endswith(".md") and not p.endswith("/progress.md") for p in names)]


def moved(before, after):
    """The items that a change brings, moves or rewrites. Each argument holds the text of both lists."""
    rows = runpy.run_path(str(TOOL))["rows"]
    seen = [{(name, *row.items()) for name in ("todo", "done") for row in rows(texts.get(name) or "", name)} for texts in (before, after)]
    return {dict(row[1:])["id"] for row in seen[0] ^ seen[1]}


def problems(names, message, before, after):
    """What keeps a commit out, in the words of its author. `before` holds no list when the repository had none yet."""
    if SAID.search(message):
        return []
    found = []
    if missing := chapters(names):
        found.append("the chapters of " + " and ".join(missing) + " did not change")
    if product(names) and any(before.values()) and not moved(before, after):
        found.append("no item moved in docs/specifications/current/progress.md or target/progress.md")
    return found


def git(*args):
    return sp.run(["git", "--no-replace-objects", *args], cwd=ROOT, capture_output=True, text=True)


def texts(revision):
    lists = runpy.run_path(str(TOOL))["LISTS"]
    return {name: git("show", f"{revision}:{path}").stdout for name, path in lists.items()}


def names(*range_):
    return [p for p in git("diff", "--name-only", "--no-renames", "-z", *range_, "--").stdout.split("\0") if p]


def staged(message):
    """A commit about to be made. A merge brings nothing of its own."""
    if git("rev-parse", "-q", "--verify", "MERGE_HEAD").returncode == 0:
        return []
    return problems(names("--cached"), message, texts("HEAD"), texts(""))


def committed(revision):
    return problems(names(revision + "^", revision), git("log", "-1", "--format=%B", revision).stdout, texts(revision + "^"), texts(revision))


def advice(found):
    return ("Specifications not up to date: " + ", and ".join(found) + ". Move the item with tools/dev/progress.py and change its chapters, "
            "or write « Specs: up to date - REASON » in the message when nothing is delivered here.")

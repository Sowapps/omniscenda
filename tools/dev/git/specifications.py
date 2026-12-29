"""A change of the product brings its specifications up to date: its chapters, and the lists of what is done and still to do.

The only way out is a line « Specs: up to date - REASON » in the message of the commit, for one that catches up or that is a part of an item still open.
"""
from pathlib import Path
import os
import re
import runpy
import subprocess as sp

ROOT = Path(__file__).resolve().parents[3]
TOOL = ROOT / "tools/dev/progress.py"
SAID = re.compile(r"^Specs: up to date - (.*)$", re.M)
KNOWLEDGES = ("knowledge/", "knowledges/", "corpus/", "app/catalogue/")
SPECS = "docs/specifications/"


def reason(message):
    """Why nothing is delivered here, in a few words, or nothing."""
    return next((said.strip() for said in SAID.findall(message) if len(said.strip()) >= 8), "")


def product(names):
    """Sources of the application and of its engineering agents. Documents and trials are none."""
    return [p for p in names if p != "app/config/version.json" and p.startswith(("app/", "scripts/dev/agents/")) and not p.startswith(("app/tests/", "app/manual/", *KNOWLEDGES))
            and not (p.endswith(".md") and not p.startswith("app/skills/"))]


def chapters(names):
    """The chapters that a change of the product or of its knowledges leaves behind. The two lists are no chapter: they have their own rule."""
    if not product(names) and not any(p.startswith(KNOWLEDGES) for p in names):
        return []
    return [area for area in ("target", "current") if not any(p.startswith(f"{SPECS}{area}/") and p.endswith(".md") and not p.endswith("/progress.md") for p in names)]


def items(texts):
    """The items of both lists, each one with its list."""
    rows = runpy.run_path(str(TOOL))["rows"]
    return [(name, row) for name in ("todo", "done") for row in rows(texts.get(name) or "", name)]


def moved(before, after):
    """The items that a change brings, moves or rewrites. Each argument holds the text of both lists."""
    seen = [{(name, *row.items()) for name, row in items(texts)} for texts in (before, after)]
    return {dict(row[1:])["id"] for row in seen[0] ^ seen[1]}


def broken(before, after):
    """The items that a change loses, then those that it writes twice."""
    kept = [row["id"] for _, row in items(after)]
    return sorted({row["id"] for _, row in items(before)} - set(kept)), sorted({name for name in kept if kept.count(name) > 1})


def unproved(before, after, there):
    """The items that a change writes with a file that the repository does not hold."""
    former = [row for _, row in items(before)]
    return sorted(row["id"] for _, row in items(after) if row not in former and not there(row["source"]))


def problems(names, message, before, after, there=lambda path: True):
    """What keeps a commit out, in the words of its author. `before` holds no list when the repository had none yet."""
    lost, twice = broken(before, after)
    found = ["an item is written twice: " + ", ".join(twice)] if twice else []  # No reason makes that right.
    if missing := unproved(before, after, there):
        found.append("the repository does not hold the file that these items name: " + ", ".join(missing))
    # A reason names each item that the project gives up.
    if lost := [name for name in lost if not re.search(rf"\b{name}\b", reason(message))]:
        found.append("an item disappeared from both lists: " + ", ".join(lost))
    if reason(message):
        return found
    if missing := chapters(names):
        found.append("the chapters of " + " and ".join(missing) + " did not change")
    if product(names) and any(before.values()) and not moved(before, after):
        found.append("no item moved in docs/specifications/current/progress.md or target/progress.md")
    return found


def git(*args, check=True):
    """Git, from this repository alone: a partial copy asks nothing from its remote."""
    done = sp.run(["git", "--no-replace-objects", *args], cwd=ROOT, capture_output=True, text=True, env={**os.environ, "GIT_NO_LAZY_FETCH": "1"})
    if check and done.returncode:
        raise ValueError(f"git {args[0]} failed: " + (done.stderr.strip().splitlines() or ["no reason"])[-1][:200])
    return done


def texts(revision):
    """Both lists at this revision, or in the index without one. A list that is not there is empty."""
    lists = runpy.run_path(str(TOOL))["LISTS"]
    there = git("ls-files", "--", *lists.values()) if not revision else git("ls-tree", "-r", "--name-only", "--full-tree", revision, "--", *lists.values())
    return {name: git("show", f"{revision}:{path}").stdout if path in there.stdout.splitlines() else "" for name, path in lists.items()}


def names(*range_):
    """The changed files. A chapter that is removed, or whose words did not change, brings no specification up to date."""
    rows, found = git("diff", "--raw", "--no-abbrev", "--no-renames", "-z", *range_, "--").stdout.split("\0"), []
    for meta, path in zip(rows[::2], rows[1::2]):
        _, _, before, after, status = meta.split()
        if not path.startswith(SPECS) or before != after and status != "D":
            found.append(path)
    return found


def resolved(message, sides, after, there):
    """A merge. What comes from one side was checked there, so only what differs from every side belongs to it."""
    found = []
    own = set.intersection(*(set(one) for one, _ in sides))
    for _, before in sides:
        found += [text for text in problems([], message, before, after, there) if text not in found]
    # Two sides can give one number to two requests. Both stay, or the message names the one that leaves.
    titles = {}
    for _, before in sides:
        for _, row in items(before):
            titles.setdefault(row["id"], set()).add(row["title"])
    kept = {row["title"] for _, row in items(after)}
    if mixed := sorted(name for name, said in titles.items() if len(said) > 1 and said - kept and not re.search(rf"\b{name}\b", reason(message))):
        found.append("two requests bear one number and only one is kept: " + ", ".join(mixed))
    if not reason(message):
        if missing := chapters(own):
            found.append("the chapters of " + " and ".join(missing) + " did not change")
        if product(own) and any(any(before.values()) for _, before in sides) and not set.intersection(*(moved(before, after) for _, before in sides)):
            found.append("no item moved in docs/specifications/current/progress.md or target/progress.md")
    return found


def holds(revision):
    """Whether a revision, or the index without one, holds a file."""
    return lambda path: git("cat-file", "-e", f"{revision}:{path}", check=False).returncode == 0


def staged(message):
    """A commit about to be made."""
    if git("rev-parse", "-q", "--verify", "HEAD", check=False).returncode:
        return []  # The first commit of a repository.
    merging = Path(git("rev-parse", "--path-format=absolute", "--git-path", "MERGE_HEAD").stdout.strip())
    if merging.is_file():
        sides = ["HEAD", *merging.read_text().split()]
        return resolved(message, [(names("--cached", side), texts(side)) for side in sides], texts(""), holds(""))
    mine = names("--cached")
    # Nothing is staged: only the message of the last commit changes, and what that commit holds still needs its reason. Git does not tell this hook that
    # an amendment also adds a file, so the push looks at every commit again.
    return problems(mine, message, texts("HEAD"), texts(""), holds("")) if mine else committed("HEAD", message)


def committed(revision, message=None):
    message = git("log", "-1", "--format=%B", revision).stdout if message is None else message
    parents = git("rev-list", "--parents", "-n", "1", revision).stdout.split()[1:]
    if len(parents) > 1:
        return resolved(message, [(names(side, revision), texts(side)) for side in parents], texts(revision), holds(revision))
    start = parents[0] if parents else git("hash-object", "-t", "tree", "/dev/null").stdout.strip()
    return problems(names(start, revision), message, texts(parents[0]) if parents else {}, texts(revision), holds(revision))


def followed(revision):
    """Whether this commit was made after the lists: the rule does not judge what is older."""
    parents = git("rev-list", "--parents", "-n", "1", revision).stdout.split()[1:]
    return any(any(texts(side).values()) for side in parents)


def advice(found):
    return ("Specifications not up to date: " + ", and ".join(found) + ". Move the item with tools/dev/progress.py and change its chapters, "
            "or write « Specs: up to date - REASON » in the message when nothing is delivered here.")

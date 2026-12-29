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
AGENTS = ("app/skills/", "app/config/", "scripts/dev/agents/")  # Texts that an agent follows are sources, not documents.
GUIDES = ("scripts/dev/agents/README.md", "scripts/dev/agents/usage.md")  # These two are for people.
SOURCES = ("app/", "docker/", "scripts/dev/")


def reason(message):
    """Why nothing is delivered here, in a few words, or nothing."""
    return "\n".join(said.strip() for said in SAID.findall(message) if len(said.strip()) >= 8)


def product(names):
    """Sources of the application, of its container, of its launcher and of its engineering agents. Documents and trials are none."""
    return [p for p in names if p != "app/config/version.json" and p.startswith(SOURCES) and not p.startswith(("app/tests/", "scripts/dev/tests/", "app/manual/", *KNOWLEDGES))
            and not (p.endswith(".md") and (p in GUIDES or not p.startswith(AGENTS)))]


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


def unproved(before, after, there, was):
    """The items that a change writes without their file, and those whose file it takes away."""
    former = [row for _, row in items(before)]
    return sorted(row["id"] for _, row in items(after) if not there(row["source"]) and (row not in former or was(row["source"])))


def problems(names, message, before, after, there=lambda path: True, was=lambda path: True):
    """What keeps a commit out, in the words of its author. `before` holds no list when the repository had none yet."""
    lost, twice = broken(before, after)
    found = ["an item is written twice: " + ", ".join(twice)] if twice else []  # No reason makes that right.
    if missing := unproved(before, after, there, was):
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


def resolved(message, sides, after, there, base, own):
    """A merge. What comes from its sides was checked there. `own` names what its resolution itself wrote."""
    found, held = [], [{row["id"] for _, row in items(before)} for _, before, _ in sides]
    # An item that one side gave up was judged there, so its loss is not asked again.
    given_up = {row["id"] for _, row in items(base)} - set.intersection(*held)
    for _, before, was in sides:
        left = {name: "\n".join(line for line in text.splitlines() if not any(line.startswith(f"| {key} |") for key in given_up)) for name, text in before.items()}
        found += [text for text in problems([], message, left, after, there, was) if text not in found]
    # Two sides can give one new number to two requests. Both stay, or the message names the one that leaves.
    what, old, given = lambda row: (row["domain"], row["title"], row["source"]), {row["id"] for _, row in items(base)}, {}
    for _, before, _ in sides:
        for _, row in items(before):
            if row["id"] not in old:
                given.setdefault(row["id"], set()).add(what(row))
    kept = {what(row) for _, row in items(after)}
    if mixed := sorted(name for name, said in given.items() if len(said) > 1 and said - kept and not re.search(rf"\b{name}\b", reason(message))):
        found.append("two requests bear one number and only one is kept: " + ", ".join(mixed))
    if not reason(message):
        if missing := chapters(own):
            found.append("the chapters of " + " and ".join(missing) + " did not change")
        if product(own) and any(any(before.values()) for _, before, _ in sides) and not set.intersection(*(moved(before, after) for _, before, _ in sides)):
            found.append("no item moved in docs/specifications/current/progress.md or target/progress.md")
    return found


def holds(revision):
    """Whether a revision, or the index without one, holds a file."""
    listed = git("ls-tree", "-r", "-z", "--name-only", "--full-tree", revision) if revision else git("ls-files", "-z")
    return set(listed.stdout.split("\0")).__contains__


def shared(sides, *result):
    """The lists as they were before the sides of a merge parted, then the files that its resolution wrote: Git alone would not have made them so."""
    base = git("merge-base", *sides, check=False).stdout.strip()
    own = set.intersection(*(set(names(*(["--cached", side] if result == ("--cached",) else [side, *result]))) for side in sides))
    if len(sides) == 2:
        made = git("merge-tree", "--write-tree", "--no-messages", *sides, check=False).stdout.split("\n", 1)[0].strip()
        if re.fullmatch(r"[0-9a-f]{40,64}", made):
            own &= set(names(*(["--cached", made] if result == ("--cached",) else [made, *result])))
    return texts(base) if base else {}, own


def amending():
    """Whether the commit that called this hook rewrites the last one. Git does not say it, its command does."""
    process = os.getppid()
    for _ in range(8):
        try:
            words = Path(f"/proc/{process}/cmdline").read_bytes().split(b"\0")
            if any(Path(os.fsdecode(word)).name == "git" for word in words[:1]) and b"commit" in words:
                return b"--amend" in words
            process = int(Path(f"/proc/{process}/stat").read_text().rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            return False
    return False


def staged(message):
    """A commit about to be made."""
    if git("rev-parse", "-q", "--verify", "HEAD", check=False).returncode:
        return []  # The first commit of a repository.
    merging = Path(git("rev-parse", "--path-format=absolute", "--git-path", "MERGE_HEAD").stdout.strip())
    if merging.is_file():
        sides = ["HEAD", *merging.read_text().split()]
    else:
        # An amendment answers for all that the rewritten commit holds.
        sides = git("rev-list", "--parents", "-n", "1", "HEAD").stdout.split()[1:] if amending() else ["HEAD"]
    if len(sides) > 1:
        return resolved(message, [(names("--cached", side), texts(side), holds(side)) for side in sides], texts(""), holds(""), *shared(sides, "--cached"))
    return problems(names("--cached", *sides), message, texts(sides[0]) if sides else {}, texts(""), holds(""), holds(sides[0]) if sides else holds(""))


def committed(revision):
    message = git("log", "-1", "--format=%B", revision).stdout
    parents = git("rev-list", "--parents", "-n", "1", revision).stdout.split()[1:]
    if len(parents) > 1:
        return resolved(message, [(names(side, revision), texts(side), holds(side)) for side in parents], texts(revision), holds(revision), *shared(parents, revision))
    start = parents[0] if parents else git("hash-object", "-t", "tree", "/dev/null").stdout.strip()
    return problems(names(start, revision), message, texts(parents[0]) if parents else {}, texts(revision), holds(revision), holds(start))


def followed(revision):
    """Whether this commit was made after the lists: the rule does not judge what is older."""
    parents = git("rev-list", "--parents", "-n", "1", revision).stdout.split()[1:]
    return any(any(texts(side).values()) for side in parents)


def advice(found):
    return ("Specifications not up to date: " + ", and ".join(found) + ". Move the item with tools/dev/progress.py and change its chapters, "
            "or write « Specs: up to date - REASON » in the message when nothing is delivered here.")

"""How far the development is, from two lists whose sum is the whole project, for everything and for one version.

python3 -IB tools/dev/progress.py [VERSION] [--all] [--preview]   the whole project, then the version in progress or the given one. --all names what is done
python3 -IB tools/dev/progress.py done ID PROOF       move one item, once its proof exists in the repository
python3 -IB tools/dev/progress.py add DOMAIN TITLE SOURCE [VERSION]   add something to do
python3 -IB tools/dev/progress.py plan VERSION ID ... put items in a version. « none » takes them out

What is to do stands in docs/specifications/target/progress.md, what is done in docs/specifications/current/progress.md. Each item counts the same.
Development only: no deployment, no acquisition. Set the working version with next VERSION in the target list.
"""
from collections import Counter
from contextlib import contextmanager, nullcontext
import fcntl
import os
import tempfile
from pathlib import Path
import re
import subprocess as sp
import sys
from urllib.parse import quote, unquote

ROOT = Path(__file__).resolve().parents[2]
LISTS = {"todo": "docs/specifications/target/progress.md", "done": "docs/specifications/current/progress.md"}
ROW = re.compile(r"\| ([DT]\d+) \| ([^|]+) \| ([^|]+) \| ((?:\d+\.\d+\.\d+)?) ?\| \[[^\]]+\]\(([^)]+)\) \|")
NUMBER = re.compile(r"\d+\.\d+\.\d+")


def rows(text, name):
    """The items of one list, from its text."""
    found, table = [], False
    for line in text.splitlines():
        if re.fullmatch(r"\|[ :-]+\|[ :|-]*", line):
            table = True
        elif table and line.strip() or ROW.fullmatch(line):  # The list ends its file. Each of its lines is read or refused, never skipped.
            row = ROW.fullmatch(line)
            if row is None:
                raise ValueError(f"unreadable line in {LISTS[name]}: {line[:80]}")
            if name == "done" and not row[4]:
                raise ValueError(f"no version in {LISTS[name]}: {line[:80]}")
            source = os.path.normpath(os.path.join(os.path.dirname(LISTS[name]), unquote(row[5])))
            if any(c in source for c in ("\n", "\r", "\0")) or os.path.isabs(source):
                raise ValueError("Invalid proof path")
            if Path(source).parts[:1] in (("..",), ("local",), (".git",)):
                raise ValueError(f"Outside the public repository: {row[1]}")
            found.append(dict(id=row[1], domain=row[2].strip(), title=row[3].strip(), version=row[4], source=source))
    if not table:
        raise ValueError(f"Missing table in {LISTS[name]}")
    return found


def read(name):
    return rows((ROOT / LISTS[name]).read_text(encoding="utf-8"), name)


@contextmanager
def alone(changes):
    """One change of the lists at a time in this folder: what one reads is still there when it writes, and nobody reads one half of a move."""
    folder = os.open((ROOT / LISTS["todo"]).parent, os.O_RDONLY)
    try:
        fcntl.flock(folder, fcntl.LOCK_EX if changes else fcntl.LOCK_SH)
        yield
    finally:
        os.close(folder)


def place_of(path):
    """A file of the repository, whatever way it is given, as the lists name it."""
    real = (ROOT / path).resolve()
    if not real.is_relative_to(ROOT) or real.relative_to(ROOT).parts[:1] in (("local",), (".git",)) or not real.is_file():
        sys.exit(f"Not a file of the repository: {path}")
    name = real.relative_to(ROOT).as_posix()
    tracked = sp.run(["git", "--literal-pathspecs", "ls-files", "--error-unmatch", "--", name], cwd=ROOT, capture_output=True)
    if tracked.returncode or (ROOT / path).is_symlink():
        sys.exit(f"Untracked proof: {name}")
    return name


def replace(path, text):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf-8") as out:
        tmp = Path(out.name)
        try:
            out.write(text)
            out.flush()
            os.fsync(out.fileno())
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def line(text):
    text = " ".join(text.split())
    if not text or "|" in text:
        sys.exit("Give a domain and a title, without a bar.")
    return text


def write(name, items):
    path = ROOT / LISTS[name]
    text = path.read_text(encoding="utf-8")
    head = text[:re.search(r"^\|[ :-]+\|[ :|-]*\n", text, re.M).end()]
    place = os.path.dirname(LISTS[name])
    label = lambda source: re.sub(r"[\[\]|]", " ", os.path.basename(source))
    body = "".join(f"| {r['id']} | {r['domain']} | {r['title']} | {r['version'] + ' ' if r['version'] else ''}| [{label(r['source'])}]({quote(os.path.relpath(r['source'], place))}) |\n" for r in items)
    if rows(head + body, name) != [dict(r) for r in items]:
        sys.exit("This would not be read again as it is written. Nothing changed.")
    replace(path, head + body)


def numbered(text):
    text = text.removeprefix("v")
    if not NUMBER.fullmatch(text):
        sys.exit(f"Give a version such as 1.6.0, not {text}")
    return text


def share(done, todo):
    total = len(done) + len(todo)
    return f"{100 * len(done) // total} % · {len(done)} faits + {len(todo)} à faire = {total}" if total else "aucun point défini"


def change(args, todo, done, version):
    ids = {row["id"]: row for row in todo}
    if args[0] == "done" and len(args) == 3:
        row = ids.get(args[1])
        if row is None:
            sys.exit("Give an item still to do and a file that proves it.")
        # The done list first: a cut leaves the item in both, which the next run names, and never in none.
        write("done", [*done, dict(row, source=place_of(args[2]), version=version)])
        write("todo", [other for other in todo if other is not row])
    elif args[0] == "add" and len(args) in (4, 5):
        domain, title, source = line(args[1]), line(args[2]), place_of(args[3])
        for entry in [*todo, *done]:
            if (entry["domain"], entry["title"]) == (domain, title):
                if entry in todo and entry["source"] == source and entry["version"] == (numbered(args[4]) if len(args) == 5 else ""):
                    return
                sys.exit("Item already exists with different scope or status")
        number = 1 + max([0, *(int(row["id"][1:]) for row in [*todo, *done] if row["id"].startswith("T"))])
        write("todo", [*todo, dict(id=f"T{number:02}", domain=domain, title=title, source=source, version=numbered(args[4]) if len(args) == 5 else "")])
    elif args[0] == "plan" and len(args) > 2:
        wanted = "" if args[1] == "none" else numbered(args[1])
        if set(args[2:]) - ids.keys():
            sys.exit("Not in the list to do: " + ", ".join(sorted(set(args[2:]) - ids.keys())))
        write("todo", [dict(row, version=wanted) if row["id"] in args[2:] else row for row in todo])
    else:
        sys.exit(__doc__)


def checked(recovering=None):
    """Both lists, when nothing is lost, written twice or without its proof."""
    todo, done = read("todo"), read("done")
    ids = Counter(row["id"] for row in [*todo, *done])
    if twice := sorted(name for name, count in ids.items() if count > 1 and not (count == 2 and name == recovering)):
        sys.exit("in both lists or written twice: " + ", ".join(twice))
    if lost := [row["id"] for row in [*todo, *done] if not (ROOT / row["source"]).is_file() or (ROOT / row["source"]).resolve() != ROOT / row["source"]]:
        sys.exit("no proof any more for: " + ", ".join(lost))
    return todo, done


def finished(args):
    """Retry a completed move or finish a single interrupted move with matching evidence."""
    if len(args) != 3 or args[0] != "done":
        return False
    key, proof = args[1], place_of(args[2])
    todo, done = read("todo"), read("done")
    made = [row for row in done if row["id"] == key]
    if len(made) != 1 or made[0]["source"] != proof:
        return False
    pending = [row for row in todo if row["id"] == key]
    if not pending:
        return True
    if len(pending) != 1 or any(pending[0][field] != made[0][field] for field in ("domain", "title")):
        return False
    former = sp.run(["git", "show", "HEAD:" + LISTS["done"]], cwd=ROOT, capture_output=True, text=True)
    merging = sp.run(["git", "rev-parse", "-q", "--verify", "MERGE_HEAD"], cwd=ROOT, capture_output=True).returncode == 0
    if merging or former.returncode or any(row["id"] == key for row in rows(former.stdout, "done")):
        return False
    checked(recovering=key)
    write("todo", [row for row in todo if row["id"] != key])
    return True


def delivered():
    """Only a fetched main revision can supply delivered counts."""
    revision = sp.run(["git", "rev-parse", "--verify", "refs/remotes/origin/main^{commit}"],
                      cwd=ROOT, text=True, capture_output=True)
    if revision.returncode:
        sys.exit("No origin/main. Fetch the delivery or use --preview for working lists.")
    sha = revision.stdout.strip()
    data = {}
    for key, name in LISTS.items():
        result = sp.run(["git", "show", f"{sha}:{name}"], cwd=ROOT, text=True, capture_output=True)
        if result.returncode:
            sys.exit("Lists absent from origin/main. Use --preview for working lists.")
        data[key] = result.stdout
    todo, done = (rows(data[key], key) for key in ("todo", "done"))
    names = [row["source"] for row in todo + done]
    paths = sorted(set(names))
    if paths:
        check = sp.run(["git", "--literal-pathspecs", "ls-tree", "-z", sha, "--", *paths],
                       cwd=ROOT, capture_output=True, text=True, check=True)
        files = {entry.split("\t", 1)[1] for entry in check.stdout.split("\0")
                 if entry.startswith(("100644 blob ", "100755 blob "))}
        if set(paths) != files:
            sys.exit("Missing or indirect proof on origin/main")
    if len({r["id"] for r in todo + done}) != len(names):
        sys.exit("Duplicate item on origin/main")
    print("Référence origin/main", sha[:12])
    return todo, done, data["todo"]


def main():
    changes = next((a for a in sys.argv[1:] if a not in ("--all", "--preview")), "") in ("done", "add", "plan", "next")
    with (alone(changes) if changes or "--preview" in sys.argv[1:] else nullcontext()):
        tell(changes)


def version_of(text):
    current, = re.findall(r"^Version in progress: (.+)$", text, re.M)
    return numbered(current)


def tell(changes):
    path = ROOT / LISTS["todo"]
    if changes or "--preview" in sys.argv[1:]:
        print("Aperçu de travail, hors bilan livré")
        text = path.read_text()
        following = version_of(text)
        if changes and finished([a for a in sys.argv[1:] if a not in ("--all", "--preview")]):
            sys.argv[1:] = []
        todo, done = checked()
    else:
        todo, done, text = delivered()
        following = version_of(text)
    args = [a for a in sys.argv[1:] if a not in ("--all", "--preview")]
    if len(args) == 2 and args[0] == "next":
        following = numbered(args[1])
        replace(path, re.sub(r"^Version in progress: .+$", "Version in progress: " + following, text, count=1, flags=re.M))
        args = []
    if args and args[0] in ("done", "add", "plan", "next"):
        change(args, todo, done, following)
        (todo, done), args = checked(), []
    if len(args) > 1:
        sys.exit(__doc__)
    version = numbered(args[0]) if args else following
    print("Global :", share(done, todo))
    made, left = Counter(row["domain"] for row in done), Counter(row["domain"] for row in todo)
    for domain in dict.fromkeys(row["domain"] for row in [*done, *todo]):
        print(f"  {domain:10} {100 * made[domain] // (made[domain] + left[domain]):3} %  {made[domain]} faits, {left[domain]} à faire")
    mine, rest = ([row for row in items if row["version"] == version] for items in (done, todo))
    print(f"\nVersion {version}{' (en cours)' if version == following else ''} :", share(mine, rest))
    for word, items in (("fait", mine), ("à faire", rest)):
        for row in items:
            print(f"  {word:8} {row['id']} {row['domain']:10} {row['title']}")
    print("\nÀ faire, sans version")
    for row in todo:
        if not row["version"]:
            print(f"  {row['id']} {row['domain']:10} {row['title']}")
    if "--all" in sys.argv:
        print("\nFait")
        for row in done:
            print(f"  {row['id']} {row['version']} {row['domain']:10} {row['title']}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        sys.exit(str(error))

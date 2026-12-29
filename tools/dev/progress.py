"""How far the development is, from two lists whose sum is the whole project, for everything and for one version.

python3 -IB tools/dev/progress.py [VERSION] [--all]   the whole project, then the version in progress or the given one. --all names what is done
python3 -IB tools/dev/progress.py done ID PROOF       move one item, once its proof exists in the repository
python3 -IB tools/dev/progress.py add DOMAIN TITLE SOURCE [VERSION]   add something to do
python3 -IB tools/dev/progress.py plan VERSION ID ... put items in a version. « none » takes them out

What is to do stands in docs/specifications/target/progress.md, what is done in docs/specifications/current/progress.md. Each item counts the same.
Development only: no deployment, no acquisition. The version in progress is the one of app/config/version.json.
"""
from collections import Counter
from contextlib import contextmanager
import fcntl
import json
import os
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
            found.append(dict(id=row[1], domain=row[2].strip(), title=row[3].strip(), version=row[4], source=source))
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
    real = os.path.relpath(ROOT / path, ROOT)
    if real.startswith("..") or not (ROOT / real).is_file():
        sys.exit(f"Not a file of the repository: {path}")
    return real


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
    if rows(body, name) != [dict(r) for r in items]:
        sys.exit("This would not be read again as it is written. Nothing changed.")
    new = path.with_suffix(".new")
    new.write_text(head + body, encoding="utf-8")
    os.replace(new, path)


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
        number = 1 + max([0, *(int(row["id"][1:]) for row in [*todo, *done] if row["id"].startswith("T"))])
        write("todo", [*todo, dict(id=f"T{number:02}", domain=domain, title=title, source=source, version=numbered(args[4]) if len(args) == 5 else "")])
    elif args[0] == "plan" and len(args) > 2:
        wanted = "" if args[1] == "none" else numbered(args[1])
        if set(args[2:]) - ids.keys():
            sys.exit("Not in the list to do: " + ", ".join(sorted(set(args[2:]) - ids.keys())))
        write("todo", [dict(row, version=wanted) if row["id"] in args[2:] else row for row in todo])
    else:
        sys.exit(__doc__)


def checked():
    """Both lists, when nothing is lost, written twice or without its proof."""
    todo, done = read("todo"), read("done")
    ids = Counter(row["id"] for row in [*todo, *done])
    if twice := sorted(name for name, count in ids.items() if count > 1):
        sys.exit("in both lists or written twice: " + ", ".join(twice))
    if lost := [row["id"] for row in [*todo, *done] if not (ROOT / row["source"]).is_file()]:
        sys.exit("no proof any more for: " + ", ".join(lost))
    return todo, done


def finished(args):
    """A cut between the two lists left the item in both. The same command only ends its move."""
    if len(args) == 3 and args[0] == "done":
        todo, done, proof = read("todo"), read("done"), os.path.relpath(ROOT / args[2], ROOT)
        # The very same item stands in both. Another one that bears its number is a collision, which the next check names.
        # Once committed, two items with one number are a collision, whatever they say.
        former = sp.run(["git", "show", "HEAD:" + LISTS["done"]], cwd=ROOT, capture_output=True, text=True).stdout
        merging = sp.run(["git", "rev-parse", "-q", "--verify", "MERGE_HEAD"], cwd=ROOT, capture_output=True).returncode == 0
        if merging or any(row["id"] == args[1] for row in rows(former, "done")):
            pass
        elif any((row["id"], row["domain"], row["title"]) == (args[1], made["domain"], made["title"]) for row in todo for made in done if made["id"] == args[1] and os.path.normpath(made["source"]) == proof):
            write("todo", [row for row in todo if row["id"] != args[1]])
            return True
        # The same command again, after a move that ended without its answer.
        return any(row["id"] == args[1] and row["source"] == proof for row in done)
    return False


def main():
    changes = next((a for a in sys.argv[1:] if a != "--all"), "") in ("done", "add", "plan")
    with alone(changes):
        tell(changes)


def tell(changes):
    if changes and finished([a for a in sys.argv[1:] if a != "--all"]):
        sys.argv[1:] = []
    todo, done = checked()
    product = json.loads((ROOT / "app/config/version.json").read_bytes())["version"]
    following = numbered(product.split("-")[0])
    args = [a for a in sys.argv[1:] if a != "--all"]
    if args and args[0] in ("done", "add", "plan"):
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
    print(f"\nVersion {version}{f' (en cours, {product})' if version == following else ''} :", share(mine, rest))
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

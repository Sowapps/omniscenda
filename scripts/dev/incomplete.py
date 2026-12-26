"""Mark published knowledges that remain to be completed. A mark starts no writing and changes no text.

python3 -IB scripts/dev/incomplete.py                     List them
python3 -IB scripts/dev/incomplete.py --mark "Title" ...  Mark the current edition of each one
python3 -IB scripts/dev/incomplete.py --clear "Title" ... Remove the mark
The mark names one revision: the next edition of the knowledge clears it. Exit 1 names an unknown title and writes nothing.
"""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from planned import plain

REASONS = ("short",)


def current(root):
    """The published records and the marks that still name their revision."""
    records = {r["id"]: r for r in (json.loads(p.read_bytes()) for p in (root / "knowledges").glob("**/article-*/record.json"))}
    path = root / "app/catalogue/to-complete.json"
    marks = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return records, {k: m for k, m in marks.items() if k in records and m["revision"] == records[k]["revision"]}


def main(root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--mark", nargs="+", metavar="TITLE")
    action.add_argument("--clear", nargs="+", metavar="TITLE")
    parser.add_argument("--reason", choices=REASONS, default=REASONS[0])
    args = parser.parse_args()
    records, marks = current(root)
    titles = {plain(r["title"]): r for r in records.values()}
    asked = args.mark or args.clear or []
    unknown = [t for t in asked if plain(t) not in titles]
    if unknown:
        sys.exit("Not published: " + ", ".join(unknown))
    for record in (titles[plain(t)] for t in asked):
        if args.mark:
            marks[record["id"]] = dict(revision=record["revision"], reason=args.reason)
        else:
            marks.pop(record["id"], None)
    if asked:
        path = root / "app/catalogue/to-complete.json"
        pending = path.with_suffix(".pending")
        pending.write_text(json.dumps(marks, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(pending, path)
    print(f"{len(marks)} to complete")
    for key, mark in sorted(marks.items(), key=lambda row: plain(records[row[0]]["title"])):
        words = sum(len(text.split()) for text in [records[key]["lead"], *(s["text"] for s in records[key]["sections"])])
        print(f'{records[key]["title"]}, revision {mark["revision"]}, {mark["reason"]}, {words} words')


if __name__ == "__main__":
    main()

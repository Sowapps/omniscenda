"""Compare the catalogue with an earlier state and name everything a reader would lose.

python3 -IB scripts/dev/losses.py --since v1.2.0 [--only article-ID]
Measures, links, sources, addresses, figures of the text, illustrations and whole subjects. A loss is never normal: it is
restored, or the delivery stops. Exit 1 names each loss.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess as sp
import sys

ROOT = Path(__file__).resolve().parents[2]
RECORD = re.compile(r"(article-[0-9a-f]{24})/record\.json$")
LINK = re.compile(r"\]\((article-[0-9a-f]{24})\)")
NUMBER = re.compile(r"\d+(?:[ \u00a0\u202f]\d{3}(?!\d))*(?:,\d+)?")


def git(root, *args, data=None):
    return sp.run(["git", *args], cwd=root, input=data, capture_output=True, check=True).stdout


def earlier(root, reference, folder, wanted):
    """The files of an earlier state, read at once."""
    names = [n for n in git(root, "ls-tree", "-r", "-z", "--name-only", reference, "--", folder).decode().split("\0") if n and wanted(n)]
    raw, at, files = git(root, "cat-file", "--batch", data="".join(f"{reference}:{n}\n" for n in names).encode()), 0, {}
    for name in names:
        end = raw.index(b"\n", at)
        size = int(raw[at:end].split()[2])
        files[name] = raw[end + 1:end + 1 + size]
        at = end + 2 + size
    return files


def text(record):
    """One passage a line, so that no figure runs into the next one."""
    return "\n".join([record["lead"], *(s["heading"] + "\n" + s["text"] for s in record["sections"]), *(str(f["value"]) for f in record["facts"])])


def numbers(record):
    """How many times each figure is given. One that leaves a passage is missed even when another passage repeats it."""
    return Counter(re.sub(r"\s", " ", n) for n in NUMBER.findall(LINK.sub("]", text(record))))


def links(record):
    return {edge["target"] for edge in record["relations"]} | set(LINK.findall(text(record)))


def sources(record):
    return {s["url"] or s["locator"].split(" — ")[0] for s in record["sources"]}


def compare(old, new):
    """What one subject loses between two editions."""
    measures = [{(f["label"], json.dumps(f["value"], ensure_ascii=False)) for f in r["facts"]} for r in (old, new)]
    lost = [f"measure {label} {value}" for label, value in sorted(measures[0] - measures[1])]
    for name, read in (("link to", links), ("source", sources), ("figure", numbers)):
        lost += [f"{name} {value}" for value in sorted(read(old) - read(new))]  # A set or a count: what the new one lacks.
    return lost + [f"{field} {old[field]}" for field in ("slug", "title") if old.get(field) and old[field] != new.get(field)]


def forgotten(folder):
    """Statements of the earlier editions of one subject whose figures no longer appear anywhere in the current one."""
    earlier = sorted(folder.glob("revisions/*/record.json"), key=lambda p: int(p.parent.name))
    known, rows = set(numbers(json.loads((folder / "record.json").read_text(encoding="utf-8")))) if earlier else set(), {}
    for path in earlier:
        record = json.loads(path.read_text(encoding="utf-8"))
        address = {s["id"]: s["url"] or s["locator"].split(" — ")[0] for s in record["sources"]}
        for part in [dict(text=record["lead"], refs=record.get("leadRefs", [])), *record["sections"]]:
            for sentence in re.split(r"(?<=[.!?…])\s+", LINK.sub("]", part["text"]).replace("[", "").replace("]", "")):
                if {re.sub(r"\s", " ", n) for n in NUMBER.findall(sentence)} - known and sentence not in rows:
                    rows[sentence] = dict(statement=sentence[:1500], revision=record["revision"], addresses=[a for a in dict.fromkeys(address.get(r, "") for r in part["refs"]) if a.startswith("https://")][:10])
    return list(rows.values())


def illustrated(files):
    """Subjects whose illustration a reader sees. An installed one always matches its exact edition."""
    return {Path(name).stem for name in files if name.endswith(".json")}


def losses(root, reference, only=None):
    old = {RECORD.search(n)[1]: json.loads(raw) for n, raw in earlier(root, reference, "knowledges", lambda n: RECORD.search(n) and (only is None or only in n)).items()}
    new = {}
    for path in (root / "knowledges").glob("**/article-*/record.json"):
        if only is None or path.parent.name == only:
            new[path.parent.name] = json.loads(path.read_text(encoding="utf-8"))
    before = illustrated(earlier(root, reference, "app/catalogue/illustrations", lambda n: only is None or only in n))
    after = illustrated(str(p) for p in (root / "app/catalogue/illustrations").glob("*.json"))
    found = {}
    for key, record in sorted(old.items(), key=lambda row: row[1]["title"]):
        rows = ["the whole subject"] if key not in new else compare(record, new[key]) if new[key]["revision"] != record["revision"] else []
        rows += ["illustration"] if key in before - after else []
        if rows:
            found[record["title"]] = rows
    return found, len(old)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--since", required=True, help="Earlier commit, branch or release tag")
    parser.add_argument("--only", help="One article ID")
    args = parser.parse_args()
    found, count = losses(ROOT, args.since, args.only)
    for title, rows in found.items():
        print(f"LOST {title}: " + ", ".join(rows[:12]) + (f" and {len(rows) - 12} more" if len(rows) > 12 else ""))
    print(f"{count} subjects compared with {args.since}, {len(found)} would lose something")
    if found:
        sys.exit(1)


if __name__ == "__main__":
    main()

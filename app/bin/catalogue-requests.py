"""Preview proposed requests or print a single console input. No workspace access."""
import argparse
import csv
import json
from pathlib import Path
import re
import sys
import unicodedata

DATA = Path(__file__).resolve().parents[1] / "catalogue"


def table(name, fields):
    with (DATA / name).open(encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream, delimiter="\t", strict=True)
        if next(reader, None) != fields.split():
            raise ValueError(f"{name}: unexpected columns")
        for row in reader:
            if len(row) != len(fields.split()) or any(not v or v.strip() != v for v in row):
                raise ValueError(f"{name}:{reader.line_num}: malformed row")
            yield row


def requests():
    questions = {}
    seen = set()
    rows = {}
    for group, question in table("questions.tsv", "group question_fr"):
        if group in questions or not re.fullmatch(r"[a-z]+\.[a-z]+", group):
            raise ValueError(f"Invalid or duplicate group {group}")
        questions[group] = question
    for key, group, batch, subject in table("subjects.tsv", "key group batch subject_fr"):
        label = " ".join(unicodedata.normalize("NFKC", subject).casefold().split())
        if group not in questions or key in rows or label in seen or not re.fullmatch(r"[a-z0-9.]+", key):
            raise ValueError(f"Check key, group or duplicate subject at {key}")
        if int(batch) < 1 or any(c in subject for c in ":;?!\n"):
            raise ValueError(f"Check batch or subject at {key}")
        rows[key] = dict(key=key, group=group, batch=int(batch),
                         body={"locale": "fr", "text": f"{subject} : {questions[group]}",
                               "context": {"atomicQuestion": True}})
        seen.add(label)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--batch", type=int, help="preview a single priority batch")
    mode.add_argument("--key", help="print one request:create body by stable item key")
    args = parser.parse_args()
    rows = requests()
    if args.key is not None:
        if args.key not in rows:
            parser.error("Unknown item key")
        print(json.dumps(rows[args.key]["body"], ensure_ascii=False))
        return
    selected = [r for r in rows.values() if args.batch in (None, r["batch"])]
    if not selected:
        parser.error("No requests in this batch")
    for row in sorted(selected, key=lambda r: (r["batch"], r["key"])):
        print(json.dumps(row, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, csv.Error) as error:
        sys.exit(str(error))

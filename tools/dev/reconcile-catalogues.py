"""Check public catalogue parity on two offline copies."""

import argparse
from decimal import Decimal
import json
from pathlib import Path
import runpy


DELIVERY = runpy.run_path(str(Path(__file__).with_name("catalogue-delivery.py")))
Conflict = DELIVERY["Conflict"]


def load_catalogue(root):
    _, files, identities = DELIVERY["load_inventory"](root)
    lines = {name: line for line, name in enumerate(sorted(files), 1)}
    # Delivery validates the public schema. Decode again without rounding facts
    # to binary floats, which can hide differences between stored JSON numbers.
    return {
        identity: (lines[name], name, json.loads(files[name], parse_float=Decimal))
        for identity, (name, _) in identities.items()
    }


def load_withdrawals(path):
    if path is None:
        return set()
    rows = DELIVERY["decode"](DELIVERY["read_regular"](path))
    if not isinstance(rows, list) or not all(
        DELIVERY["matches"](DELIVERY["ARTICLE_ID"], identity) for identity in rows
    ) or len(rows) != len(set(rows)):
        raise Conflict("Expected a list of distinct article identities.")
    return set(rows)


def same_json(before, after):
    if type(before) is not type(after):
        return False
    if isinstance(before, dict):
        return before.keys() == after.keys() and all(
            same_json(value, after[key]) for key, value in before.items()
        )
    if isinstance(before, list):
        return len(before) == len(after) and all(
            same_json(old, new) for old, new in zip(before, after)
        )
    return before == after


def revisions(entry):
    return {
        article["revision"]: (article, event)
        for article, event in zip([*entry["versions"], entry["article"]], entry["history"])
    }


def address_inputs(article):
    return [article[key] for key in ("slug", "title", "lang", "type")] + [
        [(row["lang"], row["text"]) for row in article.get("variants", {}).get("title", [])]
    ]


def relation_keys(article):
    return {(row["kind"], row["target"]) for row in article["relations"]}


def compare_entry(old, new, withdrawn, issues):
    before_line, old_name, old_entry = old
    after_line, new_name, new_entry = new
    location = dict(before_line=before_line, after_line=after_line)
    old_revisions = revisions(old_entry)
    new_revisions = revisions(new_entry)
    for revision, (article, event) in old_revisions.items():
        if revision not in new_revisions:
            issues.append(dict(code="missing_revision", revision=revision, **location))
            continue
        new_article, new_event = new_revisions[revision]
        if not same_json(article, new_article):
            issues.append(dict(code="changed_revision", revision=revision, **location))
        if event != new_event:
            issues.append(dict(code="changed_event", revision=revision, **location))
    if old_name != new_name:
        issues.append(dict(code="file_renamed", **location))
    old_head, new_head = old_entry["article"], new_entry["article"]
    if address_inputs(old_head) != address_inputs(new_head):
        issues.append(dict(code="address_review", **location))
    removed = relation_keys(old_head) - relation_keys(new_head)
    count = sum(target not in withdrawn for _, target in removed)
    if count:
        issues.append(dict(code="removed_current_relations", count=count, **location))


def check_destination(after, withdrawn, issues):
    slugs = {}
    for line, _, entry in after.values():
        head = entry["article"]
        slugs.setdefault(head["slug"], []).append(line)
        for revision, (article, _) in revisions(entry).items():
            for position, relation in enumerate(article["relations"], 1):
                target = relation["target"]
                if target not in after:
                    code = "relation_to_withdrawal" if target in withdrawn else "missing_relation_target"
                    issues.append(dict(code=code, after_line=line, revision=revision,
                                       relation=position, current=revision == head["revision"]))
    for lines in slugs.values():
        if len(lines) > 1:
            issues.append(dict(code="slug_collision", after_lines=lines))


def compare(before, after, declared):
    issues = []
    withdrawn = declared & (before.keys() - after.keys())
    if unknown := len(declared - before.keys()):
        issues.append(dict(code="unknown_withdrawals", count=unknown))
    for identity, old in before.items():
        if identity in withdrawn:
            continue
        if identity not in after:
            issues.append(dict(code="missing_file", before_line=old[0]))
            continue
        new = after[identity]
        if identity in declared:
            issues.append(dict(code="withdrawal_still_present", before_line=old[0], after_line=new[0]))
        compare_entry(old, new, withdrawn, issues)
    check_destination(after, withdrawn, issues)
    return dict(
        before_totals=totals(before),
        after_totals=totals(after),
        added=len(after.keys() - before.keys()),
        withdrawn=len(withdrawn),
        issues=issues,
    )


def totals(catalogue):
    articles = [article for _, _, entry in catalogue.values()
                for article in [*entry["versions"], entry["article"]]]
    return dict(articles=len(catalogue), revisions=len(articles),
                events=len(articles), relations=sum(len(article["relations"]) for article in articles))


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid command line. See --help.\n")


def main(argv=None):
    parser = ArgumentParser(prog="reconcile-catalogues.py", description=__doc__, allow_abbrev=False)
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--after", type=Path, required=True)
    parser.add_argument("--withdrawals", type=Path, help="JSON array of explicitly withdrawn article IDs")
    args = parser.parse_args(argv)
    inputs = {}
    for label, loader, path in (
        ("before", load_catalogue, args.before),
        ("after", load_catalogue, args.after),
        ("withdrawals", load_withdrawals, args.withdrawals),
    ):
        try:
            inputs[label] = loader(path)
        except Conflict as error:
            if str(error) == "Repository inventory mismatch.":
                parser.exit(2, f"Inventory mismatch in {label} input.\n")
            parser.exit(2, f"Invalid or unreadable {label} input.\n")
        except (OSError, ValueError, RecursionError, ArithmeticError):
            parser.exit(2, f"Invalid or unreadable {label} input.\n")

    result = compare(inputs["before"], inputs["after"], inputs["withdrawals"])
    print(json.dumps(result, indent=2, sort_keys=True))
    return int(bool(result["issues"]))


if __name__ == "__main__":
    raise SystemExit(main())

"""Reconcile the validated repository tree against selected offline editorial receipts."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import runpy

knowledge = runpy.run_path(str(Path(__file__).with_name("knowledge.py")))
ROOT = knowledge["ROOT"]
LIMITS = re.compile(r"""(?ix)
    \b\d+\s*(?:(?:à|to|[-–])\s*\d+\s*)?(?:mots?|words?|paragraphs?|paragraphes?|sentences?|phrases?|sections?|characters?|caractères?)\b
    |\b(?:max(?:imum)?|limit|len)\w*\s*\(?(?:[_a-z]*?(?:lead|passage|source|question|section|claim|word|paragraph|finding|text|heading))s?\b
    |\b(?:une seule affirmation|une phrase|concise|briefly|brièvement|court[e]?|succinct|short)\b
""")


def receipt(path):
    if not path.is_file() or path.is_symlink():
        return {}
    return knowledge["decode"](knowledge["read"](path))


def prose(title, lead, sections):
    return title, lead, tuple((s["heading"], s["text"]) for s in sections)


def applied(ledgers):
    matches = defaultdict(list)
    for ledger in ledgers:
        for path in sorted(ledger.glob("*.article.apply.json")):
            prefix = path.name.removesuffix(".article.apply.json")
            data = receipt(path)["answer"]
            decision, subject = data["decision"], data["subject"]
            if (decision["status"], decision["outcome"], decision["subjectId"]) != (
                    "applied", "approve", subject["id"]):
                continue
            plan = receipt(ledger / (prefix + ".plan.json")).get("answer", {}).get("plan", {})
            origins = receipt(ledger / (prefix + ".origins.json"))
            result = receipt(ledger / (prefix + ".result.apply.json")).get("answer", {}).get("subject", {})
            confirmed = origins.get("proposalId") == subject["id"] and any(
                d["id"] == decision["id"] and d["effective"] for d in origins.get("appliedDecisions", []))
            job = receipt(ledger / (prefix + ".run.json")).get("answer", {}).get("job", {})
            staged = receipt(ledger / (prefix + ".stage.json")).get("answer", {}).get("job", {})
            linked = bool(result and result["id"] == subject.get("acquisition"))
            path_mode = ("direct-" + subject["type"] if not subject.get("acquisition")
                         else "import" if linked and staged and result.get("importId") == staged["id"]
                         else plan.get("execution") if linked and job and result.get("jobId") == job["id"]
                         and plan and job.get("planId") == plan["id"] else None)
            key = prose(subject["title"], subject["statement"], subject["articleFields"]["sections"])
            matches[key].append(dict(batch=ledger.parent.name, item=prefix, base=subject["base"],
                decision=decision["id"], proposal=subject["id"], origin=confirmed,
                resultLinked=linked, pathMode=path_mode,
                plan=plan.get("id"), recordedMode=plan.get("execution"), provider=plan.get("provider")))
    return matches


def audit(entries, matches):
    for identity, (_, row) in sorted(entries.items()):
        for a in [*row["versions"], row["article"]]:
            _, lead, parts = key = prose(a["title"], a["lead"], a["sections"])
            rev = a["revision"]
            base = None if rev == 1 else dict(id=identity, revision=rev-1)
            candidates = {m["decision"]: m for m in matches.get(key, []) if m["base"] == base}
            item = list(candidates.values())[0] if len(candidates) == 1 else {}
            yield dict(id=identity, revision=rev, current=a is row["article"], title=a["title"],
                       leadWords=len(lead.split()), proseWords=len(lead.split()) +
                       sum(len(body.split()) for _, body in parts), sections=len(parts),
                       facts=len(a["facts"]), relations=len(a["relations"]), candidates=len(candidates),
                       receipt=item, discovery="unproven",
                       mode=item.get("pathMode") or "unresolved")


def restrictions():
    for path in sorted([*(ROOT / "app/bin").glob("*.py"), *(ROOT / "app/manual").glob("*.md"),
                        *(ROOT / "app/tests").glob("*.py"), *(ROOT / "app/config").rglob("*.json"), *(ROOT / "app/config/guides").glob("*.md"),
                        *(ROOT / "tools/dev").glob("*.py")]):
        if path.is_symlink() or path == Path(__file__).resolve():
            continue
        for line, text in enumerate(path.read_text().splitlines(), 1):
            if match := LIMITS.search(text):
                yield dict(path=str(path.relative_to(ROOT)), line=line, match=match[0])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, action="append", default=[])
    args = parser.parse_args()
    entries = knowledge["reference"](knowledge["scan"](ROOT / "knowledges"))[0]
    rows = list(audit(entries, applied(args.ledger)))
    print(json.dumps(dict(subjects=len(entries), revisions=len(rows), modes=Counter(r["mode"] for r in rows),
                          records=rows, inspect=list(restrictions())), ensure_ascii=False))


if __name__ == "__main__":
    main()

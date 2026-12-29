"""Correct a contested sentence of a published knowledge, or keep the text and say why.

python3 -IB bin/knowledge_correction.py --home INSTANCE --folder FOLDER --target article-ID --revision N
FOLDER/asked.json holds what the person contests. The answer of the writer is kept there, so that a cut never pays it twice. The published text stays readable
until the corrected edition is complete, and it stays for good when no work proves the error.
"""
import argparse
import json
import os
from pathlib import Path
import signal
import sys
import time
from types import SimpleNamespace

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
from knowledge_exchange import Catalogue, Exchange, Later, Refused, need, pack  # noqa: E402
import v1_correction as correction  # noqa: E402
from study_run import DEFAULTS, Stop, private  # noqa: E402
from v1_core import Problem  # noqa: E402
from v1_withdrawn import joined as decisions_joined, MOST, statement  # noqa: E402

TRIES = 2        # Answers of the writer. The second one receives what the reader refused.
MINUTES = 45


def opened(desk):
    """Every passage of the works that were opened, with its work."""
    passages, pages, works = {}, {}, {}
    for ref, (key, index) in desk.sent.items():
        page = desk.documents[key]
        passages[ref] = page["paragraphs"][index][1]
        pages[ref] = (page, key)
        works[ref] = dict(work=page["title"], address=page["url"], consulted=page["accessed"][:10], text=passages[ref])
    return passages, pages, works


def desk_for(record, clinical):
    from v1_agent_research import Library, ResearchDesk
    return ResearchDesk(SimpleNamespace(identity=dict(title=record["title"]), library=Library(), save=lambda **fields: None)).grade(dict(clinical=clinical))


def settle(record, number, why, folder, invoke, clinical, spent, say, desk=None):
    """The verdict on one sentence and the accepted changes. Both agents must agree, else the text stays."""
    refused = said = None
    for turn in range(1, TRIES + 1):
        path = folder / f"answer-{turn}.json"
        desk = desk or desk_for(record, clinical)
        if path.exists():
            row = json.loads(path.read_bytes())
            for address in row["addresses"]:  # The works are opened again. Their words are never kept on the disk.
                desk.dispatch("os_read", dict(document=address, focus=record["title"]), room=60000)
            reply = row["reply"]
        else:
            say(f"the writer opens the works, turn {turn}")
            usage = {}
            reply = correction.ask(record, number, why, invoke, desk, usage, refused, clinical=clinical)
            spent.append(usage.get("total_tokens") or 0)
        passages, pages, works = opened(desk)
        try:
            changes = correction.checked(record, number, reply, passages)
            if clinical and changes:
                from v1_clinical import recognized
                need(any(recognized(works[ref]["address"]) for row in changes for ref in row["references"]), "A clinical statement changes only with a health authority, a learned society or a reviewed work.")
        except (Problem, Refused) as error:
            refused = str(error)
            say(f"answer {turn} refused by the program: {refused}")
            path.unlink(missing_ok=True)
            continue
        if not path.exists():
            private(path, dict(reply=reply, addresses=sorted({work["address"] for work in works.values()}), tokens=spent[-1]))
        evidence = sorted({works[ref]["address"] for ref in [*reply["evidence"], *(ref for row in changes for ref in row["references"])]})
        answer = dict(verdict=reply["verdict"], reason=" ".join(reply["reason"].split()), addresses=evidence)
        if not changes:
            return answer, [], pages
        say(f"an independent reader checks {len(changes)} sentences")
        usage = {}
        refused = said = correction.judge(record, why, changes, works, invoke, usage)
        spent.append(usage.get("total_tokens") or 0)
        if refused is None:
            return answer, changes, pages
        say(f"answer {turn} refused by the reader: {refused[:200]}")
    return dict(verdict="unproven", reason=("La correction proposée n’a pas pu être prouvée. " + (said or "")[:500]).strip(), addresses=[]), [], {}


def same_layout(base, made, article):
    """Only a changed passage takes a new layout. The others keep the one that readers know."""
    from v1_layout import digest, texts
    former, present = {digest(text) for text in texts(base.entry["article"])}, {digest(text) for text in texts(article)}
    rows = {name: row for name, row in (json.loads(made)["texts"] if made else {}).items() if name not in former}
    rows |= {name: row for name, row in (json.loads(base.layout)["texts"] if base.layout else {}).items() if name in present}
    return (json.dumps(dict(id=article["id"], revision=article["revision"], texts=rows), ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n").encode() if rows else None


def correct(exchange, folder, target, revision, invoke, say=print, desk=None):
    from title_acquisition import illustrated, layout_once
    started = time.time()
    asked = json.loads((folder / "asked.json").read_bytes())
    text, why = asked["sentence"], asked["why"]
    base = Catalogue(exchange.current(), exchange.origin).dossiers(only=target).get(target)
    need(base and not base.withdrawn, "This knowledge is no longer published.")
    record, done = base.entry["article"], folder / "done.json"
    if done.exists() and any(row["sentence"] == statement(text)["sentence"] for row in base.decisions.get("withdrawn", ())):
        return dict(json.loads(done.read_bytes()), revision=base.revision)  # Its receipt was lost after the new edition became readable.
    need(record["lang"] == "fr", "Only a French edition can be corrected by this service.")
    number = correction.find(record, text, asked.get("number") if base.revision == revision else None)
    need(number, "The contested sentence is no longer in the text.")
    # Said before anything is paid.
    need(len(base.decisions.get("withdrawn", ())) + correction.CHANGES <= MOST, "This knowledge was corrected too many times. It must be written again.")
    spent = [json.loads(path.read_bytes())["tokens"] for path in folder.glob("answer-*.json")]
    clinical = base.meta.get("clinical", base.meta["group"].startswith("medecine/"))
    answer, changes, pages = settle(record, number, why, folder, invoke, clinical, spent, say, desk)
    if not changes:
        return dict(article=target, revision=base.revision, kept=True, answer=answer, seconds=int(time.time() - started), tokens=sum(spent))
    try:
        entry = correction.corrected(base.entry, changes, pages)
    except Problem as error:
        raise Refused(str(error)) from None
    assets, tokens = illustrated(folder, base, entry, invoke, started + MINUTES * 60)
    layout = layout_once(folder, entry["article"], invoke, say)
    laid = same_layout(base, layout["layout"], entry["article"])
    ruled = decisions_joined(base.decisions, dict(withdrawn=[statement(row["before"], row["after"]) for row in changes]))
    extra = {name: base.meta[name] for name in ("clinical", "meaning") if name in base.meta}
    dossier = pack(target, entry, group=base.meta["group"], alias=base.meta["alias"], filename=base.meta["filename"], origin=exchange.origin, assets=assets,
                   layout=laid, mark=base.meta.get("reason"), extra=extra, ruled=ruled,
                   links=correction.followed(record, entry["article"], base.links, changes))
    result = dict(article=target, revision=dossier.revision, answer=dict(answer, changes=[dict(before=row["before"], after=row["after"]) for row in changes]), seconds=int(time.time() - started),
                  tokens=sum(spent) + tokens + layout["tokens"])
    private(done, result)
    exchange.accept(dossier, base=base)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--home", type=Path, help="Private instance. Default OS_PRIVATE_HOME")
    parser.add_argument("--folder", type=Path, required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--revision", type=int, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    for name, value in DEFAULTS.items():
        os.environ.setdefault(name, value)
    try:
        from model_adapter import invoke
        exchange = Exchange(Path(args.home or os.environ["OS_PRIVATE_HOME"]), say=lambda text: print(text, flush=True))
        done = correct(exchange, args.folder, args.target, args.revision, invoke, lambda text: print(text, flush=True))
        print("ACQUIRED " + json.dumps(done, ensure_ascii=False))
    except Later as reason:
        sys.exit(f"LATER {args.target}: {reason}")
    except (Stop, Refused) as reason:
        sys.exit(f"NOT ACQUIRED {args.target}: {reason}")
    except Exception as reason:  # The host, the client or this code failed. That says nothing about the sentence.
        sys.exit(f"LATER {args.target}: {type(reason).__name__} {reason}")


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit("stopped"))
    main()

"""End a conflict between two texts of a knowledge, as a person decided. Nothing chooses in their place, and the text that is not kept stays in the folder of the decisions.

python3 -IB bin/knowledge_conflicts.py --home INSTANCE --conflict NAME --keep shown|aside|both [--title TEXT]
shown keeps the text that readers see. aside puts the other one in its place, as an edition above both. both publishes the other one under its own title.
"""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import signal
import sys
import time

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
from knowledge_exchange import Catalogue, continues, decided, Exchange, Later, LOCAL, need, pack, refusal, Refused, unpack, withdraw, write  # noqa: E402
from knowledge_illustration import place as place_image  # noqa: E402
import catalogue_tree as tree  # noqa: E402
import v1_correction as correction  # noqa: E402

NAME = re.compile(r"article-[0-9a-f]{24}-r[0-9]+-[0-9a-f]{12}")
CARRIED = ("clinical", "meaning")


def sides(exchange, name):
    """The note of a conflict, the text put aside and the one that readers see."""
    need(NAME.fullmatch(name), "Unknown conflict.")
    folder = exchange.folder / "conflicts" / name
    need((folder / "conflict.json").is_file(), "This conflict is already settled.")
    row = json.loads((folder / "conflict.json").read_bytes())
    aside = unpack(row["id"], tree.scan(folder / "files"))
    catalogue = Catalogue(exchange.current(), exchange.origin)
    return row, aside, catalogue.dossiers(only=row["shown"]).get(row["shown"]) or catalogue.withdrawn.get(row["shown"])


def choices(aside, shown):
    """What a person can decide here."""
    if shown is None:
        return []
    if aside.withdrawn:
        return ["shown", "aside"]
    if shown.withdrawn:
        return ["shown", *(["aside"] if continues(shown, aside) else []), "both"]
    return ["shown", "aside", "both"]


def compared(aside, shown):
    """Both texts by sentence. A sentence that the other one does not have is marked."""
    texts = [[] if d is None or d.withdrawn else correction.shown(d.entry["article"]) for d in (shown, aside)]
    known = [{row["text"] for row in text} for text in texts]
    return [[dict(row, alone=row["text"] not in known[1 - side]) for row in text] for side, text in enumerate(texts)]


def illustrated(assets, article, entry):
    """The image goes with its own text, so its caption stays whole."""
    if "diagram.json" not in assets:
        return assets
    placement = tree.decode(assets["diagram.json"])
    return place_image(assets, placement, article, tree.DELIVERY["sha"](tree.encode(entry)), placement["caption"])


def packed(source, identity, entry, base, **fields):
    extra = {name: source.meta[name] for name in CARRIED if name in source.meta}
    return pack(identity, entry, group=base.meta["group"], assets=illustrated(source.assets, entry["article"], entry), layout=source.layout, links=source.links, stated=source.details,
                ruled=source.decisions, mark=source.meta.get("reason"), extra=extra, **fields)


def numbered(article, identity, number):
    """The same words under this identity and this number."""
    variants = {path: [dict(row, revision=number) for row in rows] for path, rows in article.get("variants", {}).items()}
    return dict(deepcopy(article), id=identity, revision=number, **(dict(variants=variants) if "variants" in article else {}))


def event(identity, number, op):
    return dict(id=identity, revision=number, op=op, at=datetime.now(timezone.utc).isoformat(timespec="seconds"))


def above(aside, shown):
    """The text put aside as the next edition of the knowledge that readers see. Every edition that they could read stays in its history."""
    base = aside if shown.withdrawn else shown
    number = max(aside.revision, shown.revision) + 1
    former = base.entry["article"]
    article = dict(numbered(aside.entry["article"], base.identity, number), slug=former["slug"])
    entry = {name: dict(article=article, versions=[*base.entry["versions"], former], history=[*base.entry["history"], event(base.identity, number, "correct")])[name] for name in base.entry}
    return packed(aside, base.identity, entry, base, alias=base.meta["alias"], filename=base.meta["filename"], origin=base.meta["origin"])


def beside(aside, shown, title, used):
    """The text put aside as another knowledge, under its own title."""
    from knowledge_subjects import retitled
    if aside.identity != shown.identity:
        return retitled(aside, title, aside.meta["group"])
    identity = "article-" + tree.DELIVERY["sha"](f"{aside.identity}\n{aside.stamp}".encode())[:24]
    former = aside.entry["article"]
    article = dict(numbered(former, identity, 1), slug=identity, title=title)
    if article["policy"]["attribution"] == former["title"]:
        article["policy"]["attribution"] = title
    # A translated title goes with the title that it translates.
    if "variants" in article:
        article["variants"] = {path: rows for path, rows in article["variants"].items() if path != "title"}
    entry = {name: dict(article=article, versions=[], history=[event(identity, 1, "publish")])[name] for name in aside.entry}
    return packed(aside, identity, entry, aside, alias=tree.folder(title, identity, used), filename=identity + ".json", origin=aside.meta["origin"])


def words(dossier):
    """All that readers see of a text, its sources included. Its number and its place do not count."""
    article = {name: value for name, value in dossier.entry["article"].items() if name not in ("id", "slug", "revision")}
    return article | {"variants": {path: [{name: value for name, value in row.items() if name != "revision"} for row in rows] for path, rows in article.get("variants", {}).items()}}


def settled(exchange, name, decision):
    """The conflict is over. Its text and the decision stay in the folder, out of the way of the next exchange."""
    target = exchange.folder / "settled" / name
    target.parent.mkdir(mode=0o700, exist_ok=True)
    source = exchange.folder / "conflicts" / name
    write(source / "decision.json", tree.encode(decision))
    source.rename(target)
    exchange.status(conflicts=exchange.conflicts())


def settle(exchange, name, keep, title=None):
    if NAME.fullmatch(name) and (exchange.folder / "settled" / name / "decision.json").is_file():
        return json.loads((exchange.folder / "settled" / name / "decision.json").read_bytes())  # Its receipt was lost.
    row, aside, shown = sides(exchange, name)
    need(keep in choices(aside, shown), "This conflict cannot be settled that way.")
    result = dict(article=shown.identity, revision=shown.revision, keep=keep)
    if keep == "aside":
        if aside.withdrawn:
            made = withdraw(shown)
        elif not shown.withdrawn and words(aside) == words(shown) and aside.assets == shown.assets:
            made = None  # A cut after the new edition: readers already see this text.
        else:
            made = above(aside, shown)
        if made is not None:
            exchange.accept(decided(made, dict(shown.decisions, settled=[*shown.decisions.get("settled", ()), refusal(aside), refusal(shown)])), base=None if shown.withdrawn or aside.withdrawn else shown)
            result["revision"] = made.revision
    elif keep == "both":
        from v1_titles import named, published, reject_published
        catalogue = Catalogue(exchange.current(), exchange.origin)
        title = " ".join((title or "").split())
        need(0 < len(title) <= 200 and title.isprintable(), "Give the second text its own title.")
        dossiers = catalogue.dossiers()
        made = beside(aside, shown, title, {d.meta["alias"] for d in dossiers.values()} | {"omniscenda"})
        if made.identity not in dossiers or named(dossiers[made.identity].title or "") != named(title):
            reject_published(published(catalogue), title, need)
            exchange.accept(made)
        result.update(article=made.identity, revision=made.revision)
    if keep != "aside" or made is None:
        # The text that stays remembers the decision, so that another instance that still holds the other one asks nothing again.
        present = exchange.knowledges(exchange.tip(LOCAL))[0].get(shown.identity)
        if present is not None and refusal(aside) not in present.decisions.get("settled", ()):
            exchange.accept(decided(present, dict(aside.decisions, settled=[*aside.decisions.get("settled", ()), refusal(aside)])))  # What was corrected there stays known too.
    settled(exchange, name, dict(result, at=int(time.time())))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--home", type=Path, help="Private instance. Default OS_PRIVATE_HOME")
    parser.add_argument("--conflict", required=True)
    parser.add_argument("--keep", required=True, choices=("shown", "aside", "both"))
    parser.add_argument("--title")
    args = parser.parse_args()
    os.umask(0o077)
    started = time.time()
    try:
        exchange = Exchange(Path(args.home or os.environ["OS_PRIVATE_HOME"]), say=lambda text: print(text, flush=True))
        done = settle(exchange, args.conflict, args.keep, args.title)
        print("ACQUIRED " + json.dumps(dict(article=done["article"], revision=done["revision"], seconds=int(time.time() - started), tokens=0)))
    except Later as reason:
        sys.exit(f"LATER {args.conflict}: {reason}")
    except Refused as reason:
        sys.exit(f"NOT ACQUIRED {args.conflict}: {reason}")
    except Exception as reason:  # The host or this code failed. That says nothing about the decision.
        sys.exit(f"LATER {args.conflict}: {type(reason).__name__} {reason}")


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit("stopped"))
    main()

"""Check once that each published text treats the subject of its title, and give a text its right title when someone decides it.

python3 -IB bin/knowledge_subjects.py [--home INSTANCE] [--most QUESTIONS]
python3 -IB bin/knowledge_subjects.py [--home INSTANCE] --move ARTICLE --revision N --title TITLE --group GROUP [--meaning TEXT]
The check changes nothing: it reports. A correction is a new edition with the same text and sources. Every earlier edition stays.
"""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import signal
import sys
import time

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import catalogue_tree as tree  # noqa: E402
from knowledge_exchange import Catalogue, Exchange, Later, Refused, need, pack  # noqa: E402
from knowledge_illustration import place as place_image  # noqa: E402
import v1_subjects as subjects  # noqa: E402
from v1_titles import published, reject_published  # noqa: E402

MOST = 8  # Questions in one run. The next run goes on.


def checked(home):
    path = Path(home) / subjects.CHECKED
    return json.loads(path.read_bytes()) if path.exists() else {}


def unchecked(catalogue, done):
    """A knowledge that states its subject was checked before its publication. A completion never changes the subject."""
    stated = json.loads(catalogue.optional("meanings.json") or b"{}")
    return sorted(row["id"] for row in published(catalogue) if row["lang"] == "fr" and row["id"] not in done and row["id"] not in stated)


def named(group):
    """The place of a knowledge as readers see it. The programme does not list every place in use."""
    domain, topic = map(tree.NAVIGATION["_group_label"], group.split("/"))
    return dict(domain_fr=domain, topic_fr=topic)


def check(catalogue, done, rows, invoke, most, say=print):
    """Ask about the knowledges that nobody checked yet. A doubt is confirmed by a second opinion on the whole text."""
    waiting, dossiers = unchecked(catalogue, done), catalogue.dossiers()
    asked, tokens, seen, doubts = 0, 0, {}, []
    while waiting and asked < most:
        batch, waiting = waiting[:subjects.BATCH], waiting[subjects.BATCH:]
        known = [(key, dossiers[key].entry["article"], named(dossiers[key].meta["group"])) for key in batch]
        usage = {}
        found = subjects.survey(known, invoke, usage)
        asked, tokens = asked + 1, tokens + (usage.get("total_tokens") or 0)
        for key, record, place in known:
            if key in found:
                usage = {}
                right = subjects.misplaced(record, place, rows, invoke, usage)
                asked, tokens = asked + 1, tokens + (usage.get("total_tokens") or 0)
                if right:
                    doubts.append(dict(id=key, revision=record["revision"], title=record["title"], **{"right": right}))
        seen |= {key: dossiers[key].revision for key in batch}
        say(f"{asked} questions, {len(waiting)} knowledges left")
    return dict(asked=asked, tokens=tokens, left=len(waiting), seen=seen, doubts=doubts)


def retitled(dossier, title, group, meaning=None, at=None):
    """The same text and sources under another title and in another place, as a new edition. The former one becomes a version."""
    entry = deepcopy(dossier.entry)
    former = entry["article"]
    policy = dict(former["policy"], attribution=title if former["policy"]["attribution"] == former["title"] else former["policy"]["attribution"])
    number = former["revision"] + 1
    variants = {path: [dict(row, revision=number) for row in rows] for path, rows in former.get("variants", {}).items() if path != "title"}
    article = dict(former, title=title, revision=number, policy=policy, **(dict(variants=variants) if "variants" in former else {}))
    event = dict(id=dossier.identity, revision=number, op="correct", at=at or datetime.now(timezone.utc).isoformat(timespec="seconds"))
    entry = {name: dict(article=article, versions=[*entry["versions"], former], history=[*entry["history"], event])[name] for name in entry}
    assets = dossier.assets
    if "diagram.json" in assets:
        placement = tree.decode(assets["diagram.json"])
        # The text beside the image is the same, so its caption stays whole.
        assets = place_image(assets, placement, article, tree.DELIVERY["sha"](tree.encode(entry)), placement["caption"])
    # Readers still look for it under its former title, which is one of its names.
    forms = list(dict.fromkeys([former["title"], *dossier.links.get("names", {}).get("forms", [])]))
    links = dossier.links if title == former["title"] else dict(dossier.links, names=dict(title=title, forms=forms))
    extra = {name: dossier.meta[name] for name in ("clinical", "meaning") if name in dossier.meta} | ({"meaning": meaning} if meaning else {})
    return pack(dossier.identity, entry, group=group, alias=dossier.meta["alias"], filename=dossier.meta["filename"], origin=dossier.meta["origin"], assets=assets,
                layout=dossier.layout, links=links, mark=dossier.meta.get("reason"), extra=extra)


def move(exchange, identity, revision, title, group, meaning=None):
    catalogue = Catalogue(exchange.current(), exchange.origin)
    base = catalogue.dossiers(only=identity).get(identity)
    need(base, "This knowledge is no longer published.")
    if base.title == title and base.meta["group"] == group:
        return base  # Its receipt was lost after the new edition became readable.
    need(base.revision == revision, "The published edition changed. Ask again from the current edition.")
    if title != base.title:
        reject_published(published(catalogue), title, need)
    new = retitled(base, title, group, meaning)
    exchange.accept(new, base=base)
    return new


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--home", type=Path, help="Private instance. Default OS_PRIVATE_HOME")
    parser.add_argument("--most", type=int, default=MOST)
    parser.add_argument("--move")
    parser.add_argument("--revision", type=int)
    parser.add_argument("--title")
    parser.add_argument("--group")
    parser.add_argument("--meaning")
    args = parser.parse_args()
    os.umask(0o077)
    started, name = time.time(), args.title or "subjects"
    try:
        home = Path(args.home or os.environ["OS_PRIVATE_HOME"])
        exchange = Exchange(home, say=lambda text: print(text, flush=True))
        if args.move:
            done = move(exchange, args.move, args.revision, args.title, args.group, args.meaning)
            print("ACQUIRED " + json.dumps(dict(article=done.identity, revision=done.revision, seconds=int(time.time() - started), tokens=0)))
            return
        from study_run import DEFAULTS
        for key, value in DEFAULTS.items():
            os.environ.setdefault(key, value)
        from model_adapter import invoke
        from title_acquisition import table
        found = check(Catalogue(exchange.current(), exchange.origin), checked(home), table(exchange.release, "placements.tsv"), invoke, args.most, lambda text: print(text, flush=True))
        print("SUBJECTS " + json.dumps(found, ensure_ascii=False))
    except Later as reason:
        sys.exit(f"LATER {name}: {reason}")
    except Refused as reason:
        sys.exit(f"NOT ACQUIRED {name}: {reason}")
    except Exception as reason:  # The host or this code failed. That says nothing about a knowledge.
        sys.exit(f"LATER {name}: {type(reason).__name__} {reason}")


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit("stopped"))
    main()

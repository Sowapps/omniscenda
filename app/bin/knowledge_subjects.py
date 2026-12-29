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
from knowledge_exchange import Catalogue, Exchange, Later, Refused, need, pack, write  # noqa: E402
from knowledge_illustration import place as place_image  # noqa: E402
import v1_subjects as subjects  # noqa: E402
from v1_titles import published, shared, taken  # noqa: E402

MOST = 8  # Questions in one run. The next run goes on.
WHOLE = "2026-12-28"  # Every text written until this day is compared once with the whole plan, and not only with its domain.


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


def topics(rows, dossiers):
    """The topics of the plan, then those that published knowledges already use without being in it."""
    planned = {row["placement"] for row in rows}
    used = sorted({d.meta["group"] for d in dossiers.values() if not d.withdrawn} - planned - {"catalogue/non-classe"})
    return [*rows, *(dict(named(group), group="", placement=group, since="") for group in used)]


def sort(exchange, catalogue, placed, rows, invoke, most, say=print, save=lambda placed: None, whole=WHOLE):
    """Look once at the knowledges written before a topic was added to their domain, then at the older ones across the plan. The text stays the same.

    Inside a domain only an added topic can take a text. Another domain takes one only when a second reader agrees.

    A decision is saved before its move, with the edition that was read. After a cut the move is finished as it was decided, and nothing is asked again.
    Only the edition that was read can move. When another one came in between the decision falls and the text is looked at again. A text that stays is
    compared once, and its later editions need no other look.
    """
    placed, moved = dict(placed), []

    def done(base, row):
        """This very move: the next edition, in the chosen place, with everything that was read. Only the numbers of the edition differ."""
        def content(article):
            variants = {path: [{**value, "revision": 0} for value in values] for path, values in article.get("variants", {}).items()}
            return tree.encode({**article, "revision": 0, "variants": variants})  # As written: 1 and true are two values.
        former = (base.entry["versions"] or [None])[-1]
        return bool(former) and base.meta["group"] == row["to"] and former["revision"] == row.get("revision") and content(base.entry["article"]) == content(former)

    def finish():
        """The moves decided and not done. Returns how many fell because another edition came in between."""
        fallen = 0
        for key, row in list(placed.items()):
            if isinstance(row, dict):
                base = Catalogue(exchange.current(), exchange.origin).dossiers(only=key).get(key)
                if base and not base.withdrawn:
                    begun = base.revision == row.get("revision")
                    if begun:
                        base = move(exchange, key, base.revision, base.title, row["to"])
                    # The result decides, whatever came before the move or during it.
                    if not done(base, row):
                        del placed[key]
                        save(placed)
                        fallen += 1
                        continue
                    if begun:
                        moved.append(base.title)
                        say(f"{base.title} goes to {named(row['to'])['topic_fr']}")
                placed[key] = row["since"]
                save(placed)
        return fallen
    if finish() or moved:
        catalogue = Catalogue(exchange.current(), exchange.origin)  # What is read next is what stands now.
    dossiers = catalogue.dossiers()
    every, last = topics(rows, dossiers), {}
    for row in rows:
        domain = row["placement"].split("/")[0]
        last[domain] = max(last.get(domain, ""), row.get("since") or "")
    written = {key: dossier.since[:10] for key, dossier in dossiers.items()}
    seen_whole = lambda key: placed.get(key, "") >= whole or written[key] > whole

    def new(key, since):
        """A topic added since the last look, and not before the text was written: that one was already offered to it."""
        return (since or "") > placed.get(key, "") and written[key] <= since
    waiting = {}
    for row in published(catalogue):
        domain = dossiers[row["id"]].meta["group"].split("/")[0]
        if row["lang"] == "fr" and not seen_whole(row["id"]):
            waiting.setdefault("", []).append(row["id"])  # The whole plan holds the added topics of its domain too.
        elif row["lang"] == "fr" and new(row["id"], last.get(domain)):
            waiting.setdefault(domain, []).append(row["id"])
    asked, tokens, seen = 0, 0, 0
    for domain, keys in sorted(waiting.items()):
        mine = [row for row in every if not domain or row["placement"].split("/")[0] == domain]
        for start in range(0, len(keys), subjects.BATCH):
            if asked >= most:
                break
            batch, usage = sorted(keys)[start:start + subjects.BATCH], {}
            found = subjects.sort([(key, dossiers[key].entry["article"], named(dossiers[key].meta["group"])) for key in batch], mine, invoke, usage, across=not domain)
            asked, tokens = asked + 1, tokens + (usage.get("total_tokens") or 0)
            for key in batch:
                topic, group = found.get(key), dossiers[key].meta["group"]
                home = group.split("/")[0]
                looked = max(whole, last.get(home, "")) if not domain else last[domain]
                wanted = topic and topic["placement"] != group and new(key, topic.get("since"))
                if topic and topic["placement"].split("/")[0] != home:
                    usage = {}
                    wanted = subjects.between(dossiers[key].entry["article"], named(group), topic, invoke, usage)
                    asked, tokens = asked + 1, tokens + (usage.get("total_tokens") or 0)
                placed[key] = dict(to=topic["placement"], since=looked, revision=dossiers[key].revision) if wanted else looked
            save(placed)
            seen += len(batch) - finish()  # A text whose decision fell is still to be looked at.
    return dict(asked=asked, tokens=tokens, left=sum(map(len, waiting.values())) - seen, moved=moved)


def retitled(dossier, title, group, meaning=None, at=None):
    """The same text and sources under another title and in another place, as a new edition. The former one becomes a version."""
    entry = deepcopy(dossier.entry)
    former = entry["article"]
    policy = dict(former["policy"], attribution=title if former["policy"]["attribution"] == former["title"] else former["policy"]["attribution"])
    number = former["revision"] + 1
    # A translated title goes with the title that it translates. Another place alone changes neither.
    variants = {path: [dict(row, revision=number) for row in rows] for path, rows in former.get("variants", {}).items() if path != "title" or title == former["title"]}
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
        known = catalogue.dossiers()
        other = taken(known, identity, title)[0] or shared(known, identity)
        need(other is None, f"This title already leads to « {(other or {}).get('title')} ».")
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
        rows, say = table(exchange.release, "placements.tsv"), lambda text: print(text, flush=True)
        catalogue = Catalogue(exchange.current(), exchange.origin)
        found = check(catalogue, checked(home), topics(rows, catalogue.dossiers()), invoke, args.most, say)
        path = home / subjects.PLACED
        found["places"] = sort(exchange, catalogue, json.loads(path.read_bytes()) if path.exists() else {}, rows, invoke, args.most, say,
                               lambda placed: write(path, json.dumps(placed).encode()))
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

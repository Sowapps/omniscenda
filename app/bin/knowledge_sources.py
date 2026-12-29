"""Open the cited pages again, a few at a time, and note those that disappeared or whose text changed.

python3 -IB bin/knowledge_sources.py [--home INSTANCE] [--most PAGES]
No model works here and no text changes. Two visits a day apart tell what is stable on a page: its paragraphs, which one follows which, and what stands around each figure that the texts take from it.
A date of the day or a list of news is not stable, so it never counts. A later visit that misses something stable, or finds no page, is confirmed by another one a day later
before anyone sees it. Only digests are kept, never the words of a page.
"""
import argparse
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import signal
import sqlite3
import sys
import time
from urllib.parse import urlsplit

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
from knowledge_exchange import Catalogue, Exchange, Later  # noqa: E402
import v1_correction as correction  # noqa: E402
from v1_withdrawn import FIGURE, figures, flat  # noqa: E402

MOST = 24              # Pages of one run, each one on its own site.
EVERY = 30 * 86400     # Seconds between two visits of a page.
AGAIN = 86400          # Seconds before what one visit saw is confirmed.
EDGE = "-" * 10         # The start and the end of a page, beside the digests of its paragraphs.
OUTSIDE = re.compile(r"©|\bcopyright\b|\bcookies?\b|tous droits reserves|all rights reserved")  # No part of what a page says.
PARAGRAPHS = 600       # Paragraphs noted for one page.
GONE = {"http-404", "http-410"}
FIELDS = "address, checked, state, told, held, lost, cited"
TABLE = "CREATE TABLE IF NOT EXISTS page (address TEXT PRIMARY KEY, checked INTEGER NOT NULL, state TEXT NOT NULL, told INTEGER NOT NULL, held TEXT NOT NULL, lost TEXT NOT NULL, cited TEXT NOT NULL)"


def notes(home):
    """What the visits found, beside the private instance."""
    folder = Path(home).parent / "studies"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(folder / "sources.sqlite", timeout=30)
    db.execute(TABLE)
    return db


def telling(text):
    """The figures long enough to be recognized in another page."""
    return {n for n in figures(text) if len(n.replace(".", "")) > 1}


def parts(record):
    """Each passage of a text with the works that it cites."""
    yield record["lead"], record.get("leadRefs", [])
    for section in record["sections"]:
        yield section["text"], section["refs"]
    for fact in record["facts"]:
        yield str(fact["value"]), fact["refs"]


def cited(dossiers):
    """The web pages that the published texts cite, with the knowledges that cite each one and the figures of the passages that rest on it."""
    pages = {}
    for key, dossier in dossiers.items():
        if dossier.withdrawn:
            continue
        record = dossier.entry["article"]
        names = {source["id"]: correction.address(source) for source in record["sources"] if source["edition"].startswith("web-")}
        for text, refs in parts(record):
            for ref in refs:
                if names.get(ref, "").startswith("https://"):
                    found = pages.setdefault(names[ref], (set(), set()))
                    found[0].add(key)
                    found[1].update(telling(text))
    return pages


def opened(address):
    """The paragraphs of a page, or why there is none. Its site is asked once and politely."""
    from discovery import _Refusal
    from v1_agent_research import refusing
    from v1_library import load_host, public_address
    try:
        host, url = public_address(address)
        if host in refusing():
            return None, {"refusing"}
        pages, errors, _ = load_host((host, [url], ""), public=True)
    except (_Refusal, OSError) as error:
        return None, {str(error) or "transport"}
    return ([text for _, text in pages[0]["paragraphs"]] if pages else None), set(errors)


def short(text):
    return sha256(text.encode()).hexdigest()[:10]


def seen(paragraphs, wanted):
    """What a visit sees: the digest of each paragraph, each one with the one after it, and for each wanted figure the digests of the words around it, wherever it stands."""
    whole, around = [], {}
    for text in paragraphs:
        plain = " ".join(flat(text).split())
        if plain and not OUTSIDE.search(plain):
            whole.append(short(plain))
        for found in FIGURE.finditer(plain):
            before, after = re.findall(r"\w+", plain[max(0, found.start() - 60):found.start()])[-2:], re.findall(r"\w+", plain[found.end():found.end() + 60])[:2]
            for n in telling(found.group()) & wanted:
                around.setdefault(n, set()).add(short(" ".join([*before, "#", *after])))
    row = [EDGE, *whole[:PARAGRAPHS], *([EDGE] if len(whole) <= PARAGRAPHS else [])]
    return dict(text=sorted(set(whole[:PARAGRAPHS])), pairs=sorted({one + other for one, other in zip(row, row[1:])}), figures={n: sorted(rows) for n, rows in sorted(around.items())})


def stable(one, other):
    """What two visits have in common. A figure whose words moved between them stays known, with nothing to compare."""
    return dict(text=sorted(set(one["text"]) & set(other["text"])), pairs=sorted(set(one["pairs"]) & set(other["pairs"])),
                figures={n: sorted(set(one["figures"].get(n, ())) & set(other["figures"].get(n, ()))) for n in sorted(one["figures"].keys() | other["figures"].keys())})


def missing(held, present, wanted):
    """What was stable and that a visit does not find: paragraphs, neighbours that something new separates, and figures that lost their words. A figure that no text takes any more says nothing."""
    return (set(held["text"]) - set(present["text"]), set(held["pairs"]) - set(present["pairs"]),
            {n for n, rows in held["figures"].items() if n in wanted and set(rows) - set(present["figures"].get(n, ()))})


def separated(pairs, held, one, other):
    """The neighbours that two visits separate in the same way. What each visit alone puts between them is no part of the page."""
    size = len(EDGE)
    new = (set(one["pairs"]) & set(other["pairs"])) - set(held["pairs"])
    return {pair for pair in pairs if any(row[:size] == pair[:size] or row[size:] == pair[size:] for row in new)}


def visited(row, wanted, paragraphs, errors, now):
    """What one visit changes in the note of a page. `told` is when a change was confirmed, and 0 when there is nothing to tell."""
    row = row or dict(state="", told=0, held=None, lost=[])
    if paragraphs is None and not errors & GONE:
        return dict(row, checked=now, state=row["state"] or "unseen")  # The site did not answer. That says nothing.
    state, held = row["state"], row["held"]
    if paragraphs is None:
        if state == "doubt-gone":
            return dict(row, checked=now, state="gone", told=now, lost=sorted((held or {}).get("figures", {})))
        return dict(row, checked=now, state="gone" if state == "gone" else "doubt-gone")
    present = seen(paragraphs, wanted)
    if held is None:
        return dict(checked=now, state="new", told=0, held=present, lost=[])
    if state == "new":
        return dict(checked=now, state="ok", told=0, held=stable(held, present), lost=[])
    if state == "gone":
        row = dict(row, told=0, lost=[])  # The page is back.
    text, pairs, lost = missing(held, present, wanted)
    if "doubt" in held:  # Only what two visits in a row miss has changed.
        before = missing(held, held["doubt"], wanted)
        text, pairs, lost = text & before[0], separated(pairs & before[1], held, held["doubt"], present), lost & before[2]
    if text or pairs or lost:
        if "doubt" in held:
            return dict(checked=now, state="changed", told=now, held=stable(held["doubt"], present), lost=sorted(lost))  # The next visits compare with the new text.
        return dict(row, checked=now, state="doubt-changed", held=dict(held, doubt=present))
    # A figure that a text takes since the last visit is compared once two visits saw it.
    once, fresh = held.get("once", {}), {n: rows for n, rows in present["figures"].items() if n not in held["figures"]}
    figures = {n: rows for n, rows in held["figures"].items() if n in wanted} | {n: sorted(set(rows) & set(once[n])) for n, rows in fresh.items() if n in once}
    held = dict(text=held["text"], pairs=held["pairs"], figures=figures, once={n: rows for n, rows in fresh.items() if n not in once})
    # A page told as changed keeps its place in the list until someone decides, on what it says now.
    return dict(row, checked=now, state="changed" if row["told"] else "ok", held=held)


def due(rows, pages, now, most):
    """The doubts first, then the pages never seen, then the oldest visits. One page for each site. `rows` gives when each one was seen and its state."""
    def early(state):
        return state == "new" or state.startswith("doubt")
    waiting = [address for address in pages if address not in rows or now - rows[address][0] >= (AGAIN if early(rows[address][1]) else EVERY)]
    waiting.sort(key=lambda address: (address not in rows or not rows[address][1].startswith("doubt"), rows[address][0] if address in rows else 0, address))
    chosen, hosts = [], set()
    for address in waiting:
        host = urlsplit(address).hostname
        if host not in hosts:
            hosts.add(host)
            chosen.append(address)
    return chosen[:most], len(waiting)


def read(db, where="", values=()):
    return {address: dict(checked=checked, state=state, told=told, held=json.loads(held), lost=json.loads(lost), cited=json.loads(by))
            for address, checked, state, told, held, lost, by in db.execute(f"SELECT {FIELDS} FROM page {where}", values)}


def watch(home, dossiers, most=MOST, visit=opened, now=None):
    pages, now = cited(dossiers), int(now or time.time())
    with closing(notes(home)) as db:
        # The digests of thousands of pages are never held together: only when each one was seen, and by whom it is cited.
        rows = {address: (checked, state, by) for address, checked, state, by in db.execute("SELECT address, checked, state, cited FROM page")}
        by = {address: json.dumps(sorted(found[0])) for address, found in pages.items()}
        with db:
            db.executemany("DELETE FROM page WHERE address = ?", [(address,) for address in rows if address not in pages])
            db.executemany("UPDATE page SET cited = ? WHERE address = ?", [(by[address], address) for address, row in rows.items() if address in pages and row[2] != by[address]])
        chosen, waiting = due(rows, pages, now, most)
        told = 0
        for address in chosen:
            made = visited(read(db, "WHERE address = ?", (address,)).get(address), pages[address][1], *visit(address), now)
            told += made["state"] in ("gone", "changed")
            with db:
                db.execute(f"INSERT OR REPLACE INTO page ({FIELDS}) VALUES (?, ?, ?, ?, ?, ?, ?)", (address, made["checked"], made["state"], made["told"], json.dumps(made["held"]), json.dumps(made["lost"]), by[address]))
    return dict(visited=len(chosen), told=told, left=waiting - len(chosen), pages=len(pages))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--home", type=Path, help="Private instance. Default OS_PRIVATE_HOME")
    parser.add_argument("--most", type=int, default=MOST)
    args = parser.parse_args()
    os.umask(0o077)
    home = Path(args.home or os.environ["OS_PRIVATE_HOME"])
    exchange = Exchange(home, say=lambda text: print(text, flush=True))
    try:
        print("SOURCES " + json.dumps(watch(home, Catalogue(exchange.current(), exchange.origin).dossiers(), args.most)))
    except (Later, OSError, ValueError, KeyError, sqlite3.Error) as reason:
        sys.exit(f"LATER: {reason}")


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit("stopped"))
    main()

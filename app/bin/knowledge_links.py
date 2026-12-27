"""Link the published knowledges that name each other. No text changes, and a passage already judged is never paid again.

python3 -IB bin/knowledge_links.py [--home INSTANCE] [--most QUESTIONS] [--propose FILE | --publish FILE]
It goes on where it stopped. --propose writes the links in a private file without showing them, --publish shows those of such a file.
"""
import argparse
import json
import os
from pathlib import Path
import signal
import sys

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
from knowledge_exchange import Catalogue, Exchange, Later, Refused, write  # noqa: E402
import v1_links as links  # noqa: E402

MOST = 40    # Questions in one run. The next run goes on.
GROUP = 10   # Questions whose answers are shown together, so that the site does not change at each one.


class Linker:
    def __init__(self, dossiers, invoke, say=print):
        self.dossiers = {key: d for key, d in sorted(dossiers.items()) if not d.withdrawn}
        self.invoke, self.say = invoke, say
        self.found = {key: d.links for key, d in self.dossiers.items()}
        self.changed, self.asked, self.tokens = set(), 0, 0

    def paid(self, usage):
        self.asked += 1
        self.tokens += usage.get("total_tokens") or 0

    def record(self, key):
        return self.dossiers[key].entry["article"]

    def layout(self, key):
        raw = self.dossiers[key].layout
        return json.loads(raw) if raw else None

    def unnamed(self):
        """A title without its kind was only placed. Its names are asked once more, and those already known stay."""
        return [key for key, d in self.dossiers.items() if self.found[key].get("names", {}).get("title") != d.title or "proper" not in self.found[key]["names"]]

    def learn(self, most):
        """The names of each title, once."""
        waiting = self.unnamed()
        while waiting and self.asked < most:
            keys, usage = waiting[:links.TITLES], {}
            answers = links.ask_names([(k, self.dossiers[k].title, self.record(k)["lead"]) for k in keys], self.invoke, usage)
            self.paid(usage)
            for key, row in answers.items():
                earlier = self.found[key].get("names", {})
                forms = [*row["forms"], *(earlier.get("forms", []) if earlier.get("title") == row["title"] else [])]
                self.found[key] = dict(self.found[key], names=dict(row, forms=list(dict.fromkeys(forms))))
                self.changed.add(key)
            waiting = waiting[links.TITLES:]
        return not waiting

    def waiting(self):
        """Passages still to judge, knowledge by knowledge. Only a program reads the texts here."""
        names = links.Names({key: row["names"] for key, row in self.found.items() if "proper" in row.get("names", {})})
        return [row for key in self.dossiers for row in links.pending(key, self.record(key), names, self.found[key], self.layout(key))]

    def run(self, most, shown=None):
        """Ask until nothing is left or `most` questions were asked. `shown` receives the answers by group."""
        if self.learn(most):
            rows = self.waiting()
            about = {key: (d.title, self.record(key)["lead"]) for key, d in self.dossiers.items()}
            while rows and self.asked < most:
                batch, usage = self.whole(rows), {}
                good = links.judge(batch, about, self.invoke, usage)
                self.paid(usage)
                for key in {row["source"] for row in batch}:
                    mine = [n for n, row in enumerate(batch) if row["source"] == key]
                    self.found[key] = dict(self.found[key], **links.settled(self.found[key], [batch[n] for n in mine], {i for i, n in enumerate(mine) if n in good}))
                    self.changed.add(key)
                rows = rows[len(batch):]
                self.say(f"{self.asked} questions, {len(rows)} passages left")
                if shown and self.asked % GROUP == 0:
                    self.hand(shown)
        if shown:
            self.hand(shown)
        return dict(asked=self.asked, tokens=self.tokens, left=len(self.unnamed()) + len(self.waiting()), links=sum(len(r) for f in self.found.values() for r in f.get("texts", {}).values()))

    @staticmethod
    def whole(rows):
        """The passages of one target in one knowledge stay in the same question, since the first good one wins."""
        end = min(links.BATCH, len(rows))
        while end < len(rows) and (rows[end]["source"]) == rows[end - 1]["source"] and end < 2 * links.BATCH:
            end += 1
        return rows[:end]

    def hand(self, shown):
        if self.changed:
            shown({key: self.found[key] for key in sorted(self.changed)})
            self.changed = set()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--home", type=Path, help="Private instance. Default OS_PRIVATE_HOME")
    parser.add_argument("--most", type=int, default=MOST)
    parser.add_argument("--propose", type=Path)
    parser.add_argument("--publish", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    exchange = Exchange(args.home, say=lambda text: print(text, flush=True))
    try:
        if args.publish:
            print(f"LINKED {exchange.link(json.loads(args.publish.read_bytes()))} knowledges")
            return
        from study_run import DEFAULTS
        for name, value in DEFAULTS.items():
            os.environ.setdefault(name, value)
        from model_adapter import invoke
        linker = Linker(Catalogue(exchange.current(), exchange.origin).dossiers(), invoke, lambda text: print(text, flush=True))
        kept = {}
        if args.propose and args.propose.exists():
            kept = json.loads(args.propose.read_bytes())
            linker.found |= {key: row for key, row in kept.items() if key in linker.found}

        def propose(rows):
            kept.update(rows)
            write(args.propose, json.dumps(kept, ensure_ascii=False).encode())

        print("LINKS " + json.dumps(linker.run(args.most, propose if args.propose else exchange.link)))
    except (Later, RuntimeError, OSError) as reason:
        sys.exit(f"LATER: {reason}")
    except (Refused, ValueError, KeyError) as reason:
        sys.exit(f"NOT LINKED: {reason}")


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit("stopped"))
    main()

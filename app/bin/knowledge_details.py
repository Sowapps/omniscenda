"""Give the published knowledges their nature, their figures and dates, and their relations. No text changes, and a passage already read is never paid again.

python3 -IB bin/knowledge_details.py [--home INSTANCE] [--most KNOWLEDGES]
It goes on where it stopped. The newest knowledges come first, so that a text just written has its facts soon.
"""
import argparse
import json
import os
from pathlib import Path
import signal
import sys

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
from knowledge_exchange import Catalogue, Exchange, Later, Refused  # noqa: E402
import v1_details as details  # noqa: E402

MOST = 5     # Knowledges read in one run. The queue is looked at before the next one.
GROUP = 5    # Knowledges shown together, so that the site does not change at each one.
ABOUT = 40   # Other subjects that one text can be bound to.
TRIES = 2    # Answers without use after which a run stops: the model or its quota is at fault, not the texts.


class Reader:
    def __init__(self, dossiers, invoke, say=print):
        self.dossiers = {key: d for key, d in dossiers.items() if not d.withdrawn}
        self.invoke, self.say = invoke, say
        self.found, self.read, self.tokens, self.wrong = {}, 0, 0, 0

    def waiting(self):
        """The knowledges with a passage that was never read, the last published first."""
        keys = [key for key, d in self.dossiers.items() if details.waiting(d.entry["article"], d.details)]
        return sorted(keys, key=lambda key: (self.dossiers[key].since, key), reverse=True)

    def about(self, key):
        """The subjects that this text already opens. Only a published one can be the end of a relation."""
        links = self.dossiers[key].links.get("texts", {})
        targets = dict.fromkeys(row[2] for found in links.values() for row in found if row[2] in self.dossiers)
        return {t: (self.dossiers[t].title, self.dossiers[t].entry["article"]["lead"]) for t in list(targets)[:ABOUT]}

    def run(self, most, shown):
        waiting = self.waiting()
        for key in waiting[:most]:
            usage = {}
            try:
                stated = details.described(self.dossiers[key].entry["article"], self.about(key), self.invoke, usage)
            except (KeyError, TypeError, ValueError) as error:
                self.wrong += 1
                self.say(f"{self.dossiers[key].title}: an answer without use, {type(error).__name__}")
                if self.wrong >= TRIES:
                    break
                continue
            self.read += 1
            self.tokens += usage.get("total_tokens") or 0
            self.found[key] = stated
            if len(self.found) >= GROUP:
                self.hand(shown)
        self.hand(shown)
        return dict(read=self.read, tokens=self.tokens, left=len(waiting) - self.read)

    def hand(self, shown):
        if self.found:
            shown(self.found)
            self.found = {}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--home", type=Path, help="Private instance. Default OS_PRIVATE_HOME")
    parser.add_argument("--most", type=int, default=MOST)
    args = parser.parse_args()
    os.umask(0o077)
    exchange = Exchange(args.home, say=lambda text: print(text, flush=True))
    try:
        from study_run import DEFAULTS
        for name, value in DEFAULTS.items():
            os.environ.setdefault(name, value)
        from model_adapter import invoke
        reader = Reader(Catalogue(exchange.current(), exchange.origin).dossiers(), invoke, lambda text: print(text, flush=True))
        try:
            print("DETAILS " + json.dumps(reader.run(args.most, exchange.detail)))
        except RuntimeError:  # The quota or the client. What was found is paid, so it is shown first.
            reader.hand(exchange.detail)
            raise
    except (Later, RuntimeError, OSError) as reason:
        sys.exit(f"LATER: {reason}")
    except (Refused, ValueError, KeyError) as reason:
        sys.exit(f"NOT KEPT: {reason}")


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit("stopped"))
    main()

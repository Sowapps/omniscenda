"""One step of a question asked in plain words, in its own process. The service gives the private folder that holds the question.

python3 -IB bin/knowledge_questions.py --home INSTANCE --folder PRIVATE-FOLDER
It publishes nothing and starts no writing. Its answer is one line, QUESTION and a JSON object.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import sys

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
from knowledge_exchange import Catalogue, Exchange, Later, Refused  # noqa: E402
from knowledge_edition import Shelf  # noqa: E402
from study_run import DEFAULTS, private  # noqa: E402
from v1_core import canonical, Problem  # noqa: E402
import v1_questions as questions  # noqa: E402
from v1_titles import published  # noqa: E402


def kept(folder, invoke, spent):
    """A reply already paid is read again after a cut. The same call on the same texts gives the same answer."""
    def call(prompt, schema, model, effort, seconds, **options):
        path = folder / (hashlib.sha256(canonical([prompt, schema]).encode()).hexdigest()[:32] + ".json")
        if path.exists():
            return json.loads(path.read_bytes())["reply"]
        usage = {}
        reply = invoke(prompt, schema, model, effort, seconds, **(options | dict(usage=usage)))
        spent.append(usage.get("total_tokens") or 0)
        private(path, dict(reply=reply))
        return reply
    return call


def library(exchange):
    catalogue = Catalogue(exchange.current(), exchange.origin)
    dossiers = catalogue.dossiers()
    names = {row["id"]: [row["title"], *dossiers[row["id"]].links.get("names", {}).get("forms", [])] for row in published(catalogue) if row["lang"] == "fr"}
    return questions.Library(Shelf(names, lambda key: dossiers[key].entry["article"]), names)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--home", type=Path, required=True)
    parser.add_argument("--folder", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        for name, value in DEFAULTS.items():
            os.environ.setdefault(name, value)
        from model_adapter import invoke
        asked, spent = json.loads((args.folder / "asked.json").read_bytes()), []
        found = questions.step(asked["row"], asked["text"], library(Exchange(args.home, say=lambda text: None)), kept(args.folder, invoke, spent), {})
        print("QUESTION " + json.dumps(dict(found, tokens=sum(spent)), ensure_ascii=False))
    except (Later, Refused, Problem, RuntimeError, OSError, ValueError, KeyError) as reason:
        sys.exit(f"LATER: {type(reason).__name__} {reason}")


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit("stopped"))
    main()

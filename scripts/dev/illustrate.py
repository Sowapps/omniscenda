"""Place reviewed illustrations in a reference checkout."""
from pathlib import Path
import signal
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app/bin"))
from knowledge_illustration import ROOT, main, opinion, place, schema, sentences, tree, waiting  # noqa: E402,F401

KNOWLEDGE = vars(tree)

if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit("stopped"))
    main()

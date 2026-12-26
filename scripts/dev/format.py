"""Lay out one published knowledge for reading. No word, figure or source changes, so nothing is validated again.

python3 -IB scripts/dev/format.py "Title" [--write | --output FILE]
OS chooses where paragraphs and lists start. A program proves that every word is still there, once and in order.
Without --write the result is only shown. Exit 1 means nothing was written, with the reason.
"""
import argparse
import json
import os
from pathlib import Path
import signal
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app/bin"))


def main(invoke=None):
    from v1_core import Problem
    from v1_layout import lay_out, longest, texts, verified
    from revise import Stop, find
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("title")
    parser.add_argument("--write", action="store_true", help="Store the layout in app/catalogue/layouts of this checkout")
    parser.add_argument("--output", type=Path, help="Store it in this file instead, outside the checkout")
    args = parser.parse_args()
    for name, value in dict(OS_MODEL_PROVIDER="claude", OS_MODEL_LOGIN="native", OS_MODEL_NAME="opus", OS_MODEL_STOP_PERCENT="80").items():
        os.environ.setdefault(name, value)
    if invoke is None:
        from model_adapter import invoke
    records = [json.loads(path.read_text(encoding="utf-8")) for path in (ROOT / "knowledges").glob("*/*/*/*/article-*/record.json")]
    usage = {}
    try:
        record = find(args.title, records)
        layout = verified(record, lay_out(record, invoke, usage=usage))
    except (Problem, Stop) as error:
        sys.exit(f"NOT LAID OUT {args.title}: {error}")
    import v1_layout
    before = max(longest(text) for text in texts(record) if text.strip())
    after = max(longest(text, layout["texts"].get(v1_layout.digest(text), ())) for text in texts(record) if text.strip())
    kinds = [kind for breaks in layout["texts"].values() for _, kind in breaks]
    print(f'{record["title"]}: {kinds.count("p")} new paragraphs, {kinds.count("li")} list items. '
          f'Longest block {before} words before, {after} after. Same words, figures and sources. Tokens {usage.get("total_tokens", "not measured")}')
    if args.write or args.output:
        path = args.output or ROOT / "app/catalogue/layouts" / (record["id"] + ".json")
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(layout, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n", encoding="utf-8")
        print("Written", path)


if __name__ == "__main__":
    # A stop from the caller also closes the model client, which runs in its own session.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit("stopped"))
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    main()

"""Put the knowledges that OS published on the forge into the next release, with their links, layouts, images and marks.

python3 -IB tools/dev/release-knowledges.py KNOWLEDGE_FOLDER [--write]
An instance without the exchange reads only the catalogue of its release. Without --write nothing changes and the differences are shown.
It refuses a knowledge that would disappear or lose an accepted revision, a source or a figure. Nothing is downloaded.
"""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app/bin"))
import catalogue_tree as tree  # noqa: E402
import knowledge_exchange as exchange  # noqa: E402
from knowledge_losses import compare  # noqa: E402

CATALOGUE, REFERENCE = ROOT / "app/catalogue", ROOT / "knowledges"
FOLDERS = ("knowledges", "markdown", "layouts", "links", "illustrations")
MARKS = ("knowledges.sha256", "illustrations.sha256", "omniscenda.json", "to-complete.json", "clinical.json", "meanings.json", "withdrawn.json")


def lost(before, after):
    """Why a reader of the former release would lose something."""
    for key, old in sorted(before.items()):
        new = after.get(key)
        if new is None:
            yield f"{old.title} disappears"
        elif not new.withdrawn:
            if not exchange.continues(old, new):
                yield f"{old.title}: an accepted revision changes"
            # A knowledge under its right title keeps the former one in its earlier edition.
            yield from (f"{old.title}: {row}" for row in compare(dict(old.entry["article"], title=new.title), new.entry["article"]))


def present():
    """The files of the catalogue that come from the knowledges. The programme and the notes of the release are not among them."""
    files = {name: (CATALOGUE / name).read_bytes() for name in MARKS if (CATALOGUE / name).is_file()}
    for folder in FOLDERS:
        files |= tree.optional_directory(CATALOGUE, folder)
    return files


def replace(root, before, after):
    for name in before.keys() - after.keys():
        (root / name).unlink()
    for name, raw in after.items():
        if before.get(name) != raw:
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_bytes(raw)
    for folder in sorted((p for p in root.rglob("*") if p.is_dir()), reverse=True):
        if not any(folder.iterdir()):
            folder.rmdir()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path, help="Knowledge folder of the instance that published them")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    trade = exchange.Exchange(folder=args.folder.resolve(), origin="forge")
    if trade.current() == trade.release:
        sys.exit("This folder holds no edition")
    source = exchange.Catalogue(trade.current(), "forge")
    after = source.dossiers() | source.withdrawn
    before = exchange.Catalogue(CATALOGUE, "forge").dossiers()
    reasons = list(lost(before, after))
    if reasons:
        sys.exit("REFUSED\n" + "\n".join(reasons[:20]))
    files, reference = exchange.assemble(after, tree.read(CATALOGUE / tree.PROJECT))
    # The reference is read back and must give the same catalogue.
    built = tree.application_files(reference)
    tree.compare(built, {name: raw for name, raw in files.items() if name in built or name.split("/")[0] in ("knowledges", "markdown", "illustrations")})
    old, former = present(), tree.scan(REFERENCE)
    shown = [d for d in after.values() if not d.withdrawn]
    print(f"{len(before)} knowledges before, {len(shown)} after, {sum(k in before and d.revision > before[k].revision for k, d in after.items())} completed or corrected, "
          f"{sum(len(rows) for d in shown for rows in d.links.get('texts', {}).values())} links")
    print(f"{sum(old.get(n) != raw for n, raw in files.items())} catalogue files and {sum(former.get(n) != raw for n, raw in reference.items())} reference files change")
    if args.write:
        replace(CATALOGUE, old, files)
        replace(REFERENCE, former, reference)
        tree.compare(files, present())
        tree.compare(reference, tree.scan(REFERENCE))
        print("WRITTEN")


if __name__ == "__main__":
    try:
        main()
    except (exchange.Refused, ValueError) as reason:
        sys.exit(f"REFUSED: {reason}")

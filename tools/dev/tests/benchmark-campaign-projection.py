"""Compare projection modes on disposable catalogues. Use --installed for the checked-in edition."""

import argparse
import hashlib
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch


FIXTURES = runpy.run_path(str(Path(__file__).with_name("campaign-projection.py")))
K, D, ROOT = (FIXTURES[key] for key in ("K", "D", "ROOT"))


def synthetic(count):
    entries, groups, identities = {}, {}, []
    for number in range(count):
        identity = "article-" + hashlib.sha256(str(number).encode()).hexdigest()[:24]
        row = FIXTURES["entry"](identity)
        row["article"]["title"] = f"Benchmark subject {number}"
        if number in (1, 2):
            row["article"]["relations"] = [FIXTURES["relation"](identities[0])]
        if number == 2:
            row = FIXTURES["advance"](row, relations=[])
        entries[identity] = identity + ".json", row
        groups[identity] = f"domain-{number % 8}/topic-{number % 64}"
        identities.append(identity)
    project = (ROOT / "app/catalogue/omniscenda.json").read_bytes()
    source = K["render"](entries, project, depth=4, groups=groups)
    return source, K["application_files"](source), identities[0]


def measure(root, args, mode):
    bytes_read = 0

    def count_bytes(reader):
        def measured(path):
            nonlocal bytes_read
            files = reader(path)
            bytes_read += sum(map(len, files.values()))
            return files
        return measured

    start = perf_counter()
    with patch.dict(K, scan=count_bytes(K["scan"]), installed_files=count_bytes(K["installed_files"])):
        delta = FIXTURES["project"](root, *args, mode=mode)
    return delta, {"projection_seconds": round(perf_counter() - start, 6), "bytes_read": bytes_read}


def apply(root, changes):
    written = 0
    for name, raw in changes.items():
        file = root / name
        if raw is None:
            file.unlink()
        else:
            file.parent.mkdir(parents=True, exist_ok=True)
            written += file.write_bytes(raw)
    return written


def benchmark(source, installed, identity, fixture):
    entries, *_ = K["reference"](source)
    filename, row = entries[identity]
    corrected = FIXTURES["advance"](row, title=row["article"]["title"] + " (benchmark)")
    args = (FIXTURES["snapshot"](corrected), {identity: {
        "action": "upsert", "expected": D["sha"](installed["knowledges/" + filename])}}, {}, {})
    baseline = {"knowledges/" + key: raw for key, raw in source.items()}
    baseline.update({"app/catalogue/" + key: raw for key, raw in installed.items()})

    with TemporaryDirectory(prefix="campaign-projection-") as directory:
        root = Path(directory)
        apply(root, baseline)
        expected, full = measure(root, args, "full")
        observed, targeted = measure(root, args, "targeted")
        if observed != expected:
            raise ValueError("Targeted and full projections differ byte for byte.")
        final = baseline.copy()
        for key, raw in expected.items():
            if raw is None:
                del final[key]
            else:
                final[key] = raw
        for delta, metrics in ((expected, full), (observed, targeted)):
            start = perf_counter()
            metrics["bytes_rewritten"] = apply(root, delta)
            metrics["write_seconds"] = round(perf_counter() - start, 6)
            metrics["files_removed"] = sum(raw is None for raw in delta.values())
            K["compare"](final, K["scan"](root))
            apply(root, {key: baseline.get(key) for key in delta})

    return {"fixture": fixture, "subjects": len(entries), "byte_equal": True,
            "full": full, "targeted": targeted}


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog=(
        "Read bytes count catalogue inputs during projection. Rewritten bytes count actual delta writes. "
        "Fixture creation, equality checks and resetting the fixture are outside the timings."))
    parser.add_argument("counts", type=int, nargs="*", help="Synthetic catalogue sizes (default: 12)")
    parser.add_argument("--installed", action="store_true", help="Also test the checked-in edition")
    args = parser.parse_args()
    if any(count < 1 for count in args.counts):
        parser.error("Choose positive subject counts.")
    if args.installed:
        source = K["scan"](ROOT / "knowledges")
        installed = K["installed_files"](ROOT / "app/catalogue")
        entries, *_ = K["reference"](source)
        identity = next(key for key, (_, row) in entries.items() if not row["article"].get("variants"))
        print(json.dumps(benchmark(source, installed, identity, "installed")), flush=True)
    for count in args.counts or ([] if args.installed else [12]):
        print(json.dumps(benchmark(*synthetic(count), "synthetic")), flush=True)


if __name__ == "__main__":
    main()

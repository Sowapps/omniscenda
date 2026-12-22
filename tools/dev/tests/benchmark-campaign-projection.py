"""Compare projection modes on disposable catalogues. Use --installed for the checked-in edition."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import tarfile
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch


FIXTURES = runpy.run_path(str(Path(__file__).with_name("campaign-projection.py")))
K, D, ROOT = (FIXTURES[key] for key in ("K", "D", "ROOT"))
project_commit = FIXTURES["PROJECTION"]["project_commit"]
INDEXES = {"knowledges/index.json", "app/catalogue/markdown/index.json",
           "app/catalogue/" + K["MANIFEST"],
           *("app/catalogue/" + name for name in K["reading_indexes"]({}))}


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


def measure(root, base, args, mode):
    metrics = dict(git_stdout_bytes=0, filesystem_bytes_read=0,
                   scratch_bytes_written=0, scratch_index_bytes_written=0)
    check_output, read_regular, makefile = subprocess.check_output, D["read_regular"], tarfile.TarFile.makefile

    def measured_git(*args, **kwargs):
        raw = check_output(*args, **kwargs)
        metrics["git_stdout_bytes"] += len(raw)
        return raw

    def measured_read(path):
        raw = read_regular(path)
        metrics["filesystem_bytes_read"] += len(raw)
        return raw

    def measured_extract(tar, member, path):
        makefile(tar, member, path)
        size = Path(path).stat().st_size
        metrics["scratch_bytes_written"] += size
        if member.name in INDEXES:
            metrics["scratch_index_bytes_written"] += size

    start = perf_counter()
    with (patch.object(subprocess, "check_output", measured_git),
          patch.object(tarfile.TarFile, "makefile", measured_extract),
          patch.dict(K["scan"].__globals__, read=measured_read),
          patch.dict(D["load_inventory"].__globals__, read_regular=measured_read)):
        delta = project_commit(root, base, *args, mode=mode)
    metrics["projection_seconds"] = round(perf_counter() - start, 6)
    metrics["bytes_read"] = metrics["git_stdout_bytes"] + metrics["filesystem_bytes_read"]
    return delta, metrics


def apply(root, changes):
    written = index_written = 0
    for name, raw in changes.items():
        file = root / name
        if raw is None:
            file.unlink()
        else:
            file.parent.mkdir(parents=True, exist_ok=True)
            size = file.write_bytes(raw)
            written += size
            if name in INDEXES:
                index_written += size
    return written, index_written


def benchmark(source, installed, identity, fixture):
    entries, *_ = K["reference"](source)
    filename, row = entries[identity]
    corrected = FIXTURES["advance"](row, title=row["article"]["title"] + " (benchmark)")
    args = (FIXTURES["snapshot"](corrected), {identity: {
        "action": "upsert", "expected": D["sha"](installed["knowledges/" + filename])}}, {}, {})
    baseline = {"knowledges/" + key: raw for key, raw in source.items()}
    baseline.update({"app/catalogue/" + key: raw for key, raw in installed.items()})

    def git(root, *args):
        return subprocess.check_output(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                                        *args], cwd=root)

    rounds = []
    environment = {"PATH": os.environ["PATH"], "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    with TemporaryDirectory(prefix="campaign-projection-") as directory, patch.dict(os.environ, environment, clear=True):
        root = Path(directory)
        apply(root, baseline)
        git(root, "init", "--quiet", "--template=", "--initial-branch=benchmark")
        git(root, "add", "--", "knowledges", "app/catalogue")
        git(root, "commit", "--quiet", "-m", "Disposable projection baseline")
        base = git(root, "rev-parse", "HEAD").decode().strip()
        for label, order in (("first", ("full", "targeted")), ("repeat", ("targeted", "full"))):
            expected = None
            results = {"run": label}
            for mode in order:
                delta, metrics = measure(root, base, args, mode)
                if expected is None:
                    expected = delta
                elif delta != expected:
                    raise ValueError("Targeted and full projections differ byte for byte.")
                start = perf_counter()
                written, indexes = apply(root, delta)
                metrics["write_seconds"] = round(perf_counter() - start, 6)
                metrics["delta_bytes_written"] = written
                metrics["delta_index_bytes_written"] = indexes
                metrics["bytes_rewritten"] = written + metrics["scratch_bytes_written"]
                metrics["files_removed"] = sum(raw is None for raw in delta.values())
                final = {key: raw for key, raw in (baseline | delta).items() if raw is not None}
                actual = {prefix + name: raw for prefix in ("knowledges/", "app/catalogue/")
                          for name, raw in K["scan"](root / prefix).items()}
                K["compare"](final, actual)
                apply(root, {key: baseline.get(key) for key in delta})
                results[mode] = metrics
            rounds.append(results)

    return {"fixture": fixture, "subjects": len(entries), "byte_equal": True, "runs": rounds}


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog=(
        "Reads count Git stdout and file contents read during projection. Writes count archive extraction "
        "and actual delta writes. Git storage I/O and OS caches are not measured. Fixture creation, "
        "equality checks and resetting the fixture are outside the timings."))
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

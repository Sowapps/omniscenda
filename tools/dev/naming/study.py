"""Read the comparison offline by default. Only an explicit stage can use the native OS client."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from protocol import cost, cases, request, METHODS, ROOT, HERE
import model_adapter
import host_room


def batches(stage):
    selected = [c for c in cases() if c.stage == stage]
    # Keep same-family contrasts in separate batches where possible, without passing family labels.
    count = (len(selected) + 4) // 5
    groups = [[] for _ in range(count)]
    for case in selected:
        possible = [g for g in groups if len(g) < 5]
        group = min(possible, key=lambda g: (any(x.family == case.family != "-" or
                                                  x.identity == case.identity for x in g), len(g)))
        group.append(case)
    for repeat in range(2 if stage <= 2 else 1):
        for i, group in enumerate(groups):
            variants = list(METHODS[:3])
            if not repeat and stage <= 2:
                variants.append("open")
            shift = (stage - 1 + i + repeat) % len(variants)
            for method in variants[shift:] + variants[:shift]:
                yield f"s{stage}-{i}-{repeat}-{method}", group


def fingerprint():
    return hashlib.sha256(b"\0".join((HERE / file).read_bytes() for file in
                                     ("cases.tsv", "protocol.py", "study.py"))).hexdigest()


def save(file, value):
    with file.open("x", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False)
        handle.flush()
        os.fsync(handle.fileno())


def upgrade(directory, revision):
    """Verify an earlier controller without executing it or dispatching work."""
    if not re.fullmatch("[a-f0-9]{7,40}", revision):
        raise ValueError("Supply the previous controller commit")
    previous = subprocess.check_output(["git", "show", revision + ":tools/dev/naming/study.py"], cwd=ROOT)
    lock = directory / "protocol.json"
    prior = json.loads(lock.read_bytes())
    target = dict(fingerprint=fingerprint())
    if prior == target:
        return
    expected = hashlib.sha256(b"\0".join([(HERE / f).read_bytes() for f in ("cases.tsv", "protocol.py")]
                                        + [previous])).hexdigest()
    if expected != prior["fingerprint"]:
        raise ValueError("Previous protocol or study inputs do not match")
    def section(source, name):
        return source.split(b"\ndef " + name + b"(", 1)[1].split(b"\ndef ", 1)[0].strip()
    for name in (b"batches", b"record"):
        if section(previous, name) != section(Path(__file__).read_bytes(), name):
            raise ValueError("Changed grouping or model invocation")
    rows = read(directory)
    receipt = dict(previous=prior, revision=revision, current=target,
                   retained=sorted(rows), excluded=sorted(exclusions(directory)))
    proof = directory / ("upgrade-" + expected + ".json")
    if not proof.exists():
        save(proof, receipt)
    if json.loads(proof.read_bytes()) != receipt:
        raise ValueError("Conflicting upgrade receipt")
    pending = lock.with_suffix(".pending")
    if not pending.exists():
        save(pending, target)
    if json.loads(pending.read_bytes()) != target:
        raise ValueError("Conflicting pending protocol")
    pending.replace(lock)


def covered(directory, label):
    """Only reconcile a lost primary when two independent arms cover its group."""
    for stage_number in range(1, 6):
        groups = dict(batches(stage_number))
        if label not in groups:
            continue
        if label.split("-")[2] == "1":
            return True
        expected = [c.id for c in groups[label]]
        complete = 0
        for other, group in groups.items():
            path = directory / (other + ".json")
            if other == label or group != groups[label] or not path.is_file():
                continue
            row = json.loads(path.read_bytes())
            if (other.split("-")[2] == "0" and row.get("run") == other and not row.get("error")
                    and row.get("ids") == expected and len(row.get("answers", [])) == len(expected)):
                complete += 1
        return complete >= 2
    return False


# Missing work is never retried or counted as measured spend.
def loss(directory, label):
    path = directory / (label + ".excluded")
    if not path.exists():
        return False
    marker = directory / (label + ".started")
    row = json.loads(path.read_bytes())
    if (not covered(directory, label) or not row.get("reason")
            or row.get("started") != json.loads(marker.read_bytes())
            or (directory / (label + ".json")).exists()):
        raise ValueError("Invalid missing observation receipt")
    return True


def exclude(directory, label, reason):
    if (not covered(directory, label) or not reason.strip() or (directory / (label + ".json")).exists()
            or not (directory / (label + ".started")).is_file()):
        raise ValueError("Expected a lost repeat or a primary covered by two other methods")
    started = json.loads((directory / (label + ".started")).read_bytes())
    if time.time() - started["time"] < 120:
        raise ValueError("Wait for the dispatch deadline")
    if not loss(directory, label):
        save(directory / (label + ".excluded"), dict(started=started, reason=reason))


def exclusions(directory):
    return {f.stem for f in directory.glob("*.excluded") if loss(directory, f.stem)}


def read(directory, *, reporting=False):
    rows = {}
    for file in sorted(directory.glob("s*-*-*-*.json")):
        data = json.loads(file.read_text())
        if data.get("run") != file.stem:
            raise ValueError("Inspect label " + file.stem)
        if data.get("error"):
            if reporting:
                continue
            raise ValueError("Inspect incomplete run " + file.stem)
        rows[file.stem] = data
    if reporting:
        return rows
    for marker in directory.glob("*.started"):
        if marker.stem not in rows and not loss(directory, marker.stem):
            raise ValueError("Unconfirmed dispatch " + marker.stem)
    return rows


def review_cost(issues):
    if not issues:
        return 0
    import runpy
    usage = runpy.run_path(str(ROOT / "scripts/dev/agents/usage.py"))
    spent = 0
    for issue in issues:
        attempts = usage["summarize"](usage["STATE"], issue=issue)["attempts"]
        if not attempts or any(a["state"] != "exited" for a in attempts):
            raise ValueError("No final review usage for " + str(issue))
        spent += sum(cost(a["usage"]) for a in attempts)
    return spent


def record(directory, label, group, invoke):
    method = label.split("-")[-1]
    prompt, schema = request(method, [c.title for c in group])
    usage, telemetry, quota = {}, {}, {}
    row = dict(run=label, ids=[c.id for c in group], usage=usage, quota=quota)
    marker = directory / (label + ".started")
    save(marker, dict(time=time.time()))
    start = time.monotonic()
    try:
        answer = invoke(prompt, schema, "gpt-6.2-sol", "low", 100, usage=usage,
                        telemetry=telemetry, quota=quota)
        row["answers"] = answer["rows"]
        if len(row["answers"]) != len(group):
            raise ValueError("Wrong number of answers")
        cost(usage)
    except Exception as exc:
        # Keep a definitive pre-dispatch refusal separate from uncertain spend.
        row["error"] = str(exc) if isinstance(exc, (ValueError, RuntimeError)) else type(exc).__name__
        raise
    finally:
        row["seconds"] = round(time.monotonic() - start, 3)
        row["compactions"] = telemetry.get("compaction_events")
        save(directory / (label + ".json"), row)


def cpu_sample():
    # A Linux load average includes blocked I/O. Use actual CPU time for the
    # secondary test while the host is below saturation but above half load.
    values = list(map(int, Path("/proc/stat").read_text().splitlines()[0].split()[1:9]))
    return sum(values), values[3] + values[4]


def room():
    def safe():
        disk = host_room.waiting()
        return (not host_room.refusal(0) and host_room.memory() >= host_room.MEMORY
                and disk is not None and disk <= host_room.WAITS)

    if not safe():
        return False
    if not host_room.refusal(1):
        return True
    total, idle = cpu_sample()
    time.sleep(2)
    end, rest = cpu_sample()
    return (end > total and (rest - idle) / (end - total) >= 1 - host_room.SHARE
            and safe())


def stage(directory, args):
    os.environ.update(OS_MODEL_PROVIDER="codex", OS_MODEL_LOGIN="native")
    config = dict(fingerprint=fingerprint())
    lock = directory / "protocol.json"
    if not lock.exists():
        save(lock, config)
    if json.loads(lock.read_bytes()) != config:
        raise ValueError("Protocol changed")
    rows = read(directory)
    prior = {label for n in range(1, args.stage) for label, _ in batches(n)}
    lost = exclusions(directory)
    if not prior <= (rows.keys() | lost):
        raise ValueError("Previous stage incomplete")
    ledger = directory / "reviews.json"
    past = set(json.loads(ledger.read_bytes())) if ledger.exists() else set()
    reviews = past.union(args.review)
    if past != reviews:
        pending = ledger.with_suffix(".pending")
        save(pending, sorted(reviews))
        pending.replace(ledger)
    spent = sum(cost(row["usage"]) for row in rows.values()) + review_cost(reviews)
    if lost:
        print("Unmetered batches", len(lost), "excluded from measured consumption", flush=True)
    for label, group in batches(args.stage):
        if label in rows or label in lost:
            continue
        if args.wait:
            stop = time.monotonic() + args.wait
            while not room():
                if time.monotonic() >= stop:
                    raise ValueError("Waiting for host capacity. No new dispatch")
                time.sleep(5)
        print(label, "starting", spent, flush=True)
        record(directory, label, group, model_adapter.invoke)
        row = read(directory)[label]
        spent += cost(row["usage"])

        print(label, "spent", spent, "weekly", row["quota"].get("10080", {}).get("used"), flush=True)
    print("Stage complete", args.stage, "spent including declared reviews", spent)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upgrade-from", metavar="COMMIT")
    parser.add_argument("--exclude-repeat", nargs=2, metavar=("LABEL", "REASON"))
    parser.add_argument("--exclude-covered", nargs=2, metavar=("LABEL", "REASON"))
    parser.add_argument("--wait", type=int, default=300)
    parser.add_argument("--stage", type=int, choices=range(1, 6))
    parser.add_argument("--review", type=int, action="append", default=[])
    if not sys.argv[1:]:
        parser.print_help()
        return
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    directory = args.folder.resolve()
    if not directory.is_relative_to(ROOT / "local/state") or directory == ROOT / "local/state":
        parser.error("Use a dedicated private directory under local/state")
    if args.upgrade_from:
        if args.stage or args.exclude_covered or args.exclude_repeat or not directory.is_dir():
            parser.error("Upgrade separately in the existing study")
        os.umask(0o077)
        with (directory / "exclusive").open("a") as holder:
            fcntl.flock(holder, fcntl.LOCK_EX | fcntl.LOCK_NB)
            upgrade(directory, args.upgrade_from)
        return
    if args.exclude_repeat or args.exclude_covered:
        if args.stage or not directory.is_dir() or (args.exclude_repeat and args.exclude_covered):
            parser.error("Reconcile separately in the existing study")
        label, reason = args.exclude_repeat or args.exclude_covered
        if label.split("-")[2:3] != (["1"] if args.exclude_repeat else ["0"]):
            parser.error("Select the matching recovery type")
        os.umask(0o077)
        with (directory / "exclusive").open("a") as holder:
            fcntl.flock(holder, fcntl.LOCK_EX | fcntl.LOCK_NB)
            exclude(directory, label, reason)
        return
    if args.stage is None:
        if not directory.is_dir():
            parser.error("No results directory")
        from results import report
        rows = read(directory, reporting=True)
        lost = exclusions(directory)
        unknown = {p.stem for p in directory.glob("*.started")} - rows.keys() - lost
        print(json.dumps(dict(report(rows), missing_repeats=sorted(x for x in lost if x.split("-")[2] == "1"),
                              missing_primary=sorted(x for x in lost if x.split("-")[2] == "0"), incomplete=sorted(unknown)),
                         ensure_ascii=False, indent=2))
        return
    if not 1 <= args.wait <= 900:
        parser.error("Use a wait between 1 and 900 seconds")
    os.umask(0o077)
    directory.mkdir(exist_ok=True, parents=True)
    with (directory / "exclusive").open("a") as holder:
        fcntl.flock(holder, fcntl.LOCK_EX | fcntl.LOCK_NB)
        stage(directory, args)


if __name__ == "__main__":
    main()

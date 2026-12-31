"""Read the comparison offline by default. Only an explicit stage can use the native OS client."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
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


# Missing work is never retried. A reconciled optional repeat can be excluded
# from comparisons with a separate conservative allowance, not synthetic usage.
LOST_ALLOWANCE = 8000


def loss(directory, label):
    path = directory / (label + ".excluded")
    if not path.exists():
        return False
    marker = directory / (label + ".started")
    row = json.loads(path.read_bytes())
    if (label.split("-")[2] != "1" or not row.get("reason")
            or row.get("started") != json.loads(marker.read_bytes())
            or (directory / (label + ".json")).exists()):
        raise ValueError("Invalid missing repetition receipt")
    return True


def exclude(directory, label, reason):
    optional = {name for n in (1, 2) for name, _ in batches(n) if name.split("-")[2] == "1"}
    if (label not in optional or not reason.strip() or (directory / (label + ".json")).exists()
            or not (directory / (label + ".started")).is_file()):
        raise ValueError("Only a lost optional repeat can be reconciled")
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
    if not (0 < args.weekly_limit <= 100 and 0 < args.budget <= 250000):
        raise ValueError("Bound both limits")
    os.environ.update(OS_MODEL_PROVIDER="codex", OS_MODEL_LOGIN="native",
                      OS_MODEL_STOP_PERCENT=str(args.weekly_limit))
    config = dict(fingerprint=fingerprint(), weekly=args.weekly_limit, budget=args.budget)
    lock = directory / "protocol.json"
    if not lock.exists():
        save(lock, config)
    if json.loads(lock.read_bytes()) != config:
        raise ValueError("Protocol or budget changed")
    rows = read(directory)
    floor = directory / "reserve.json"
    if floor.exists() and args.reserve != json.loads(floor.read_bytes()):
        raise ValueError("Review reserve changed")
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
    spent = sum(cost(row["usage"]) for row in rows.values()) + review_cost(reviews) + len(lost) * LOST_ALLOWANCE
    expected = max([8000] + [cost(row["usage"]) for row in rows.values()])
    for label, group in batches(args.stage):
        if label in rows or label in lost:
            continue
        if spent + expected + args.reserve > args.budget:
            raise ValueError("Stop before exceeding the forecast budget")
        if args.wait:
            stop = time.monotonic() + args.wait
            while not room():
                if time.monotonic() >= stop:
                    raise ValueError("Waiting for host capacity. No new dispatch")
                time.sleep(5)
        if not floor.exists():
            save(floor, args.reserve)
        print(label, "starting", spent, flush=True)
        record(directory, label, group, model_adapter.invoke)
        row = read(directory)[label]
        spent += cost(row["usage"])
        expected = max(expected, cost(row["usage"]))
        print(label, "spent", spent, "weekly", row["quota"].get("10080", {}).get("used"), flush=True)
    print("Stage complete", args.stage, "spent including declared reviews", spent)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exclude-repeat", nargs=2, metavar=("LABEL", "REASON"))
    parser.add_argument("--wait", type=int, default=300)
    parser.add_argument("--stage", type=int, choices=range(1, 6))
    parser.add_argument("--weekly-limit", type=int)
    parser.add_argument("--budget", type=int)
    parser.add_argument("--reserve", type=int, default=40000)
    parser.add_argument("--review", type=int, action="append", default=[])
    if not sys.argv[1:]:
        parser.print_help()
        return
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    directory = args.folder.resolve()
    if not directory.is_relative_to(ROOT / "local/state") or directory == ROOT / "local/state":
        parser.error("Use a dedicated private directory under local/state")
    if args.exclude_repeat:
        if args.stage or not directory.is_dir():
            parser.error("Reconcile separately in the existing study")
        os.umask(0o077)
        with (directory / "exclusive").open("a") as holder:
            fcntl.flock(holder, fcntl.LOCK_EX | fcntl.LOCK_NB)
            exclude(directory, *args.exclude_repeat)
        return
    if args.stage is None:
        if not directory.is_dir():
            parser.error("No results directory")
        from results import report
        rows = read(directory, reporting=True)
        lost = exclusions(directory)
        unknown = {p.stem for p in directory.glob("*.started")} - rows.keys() - lost
        print(json.dumps(dict(report(rows), missing_repeats=sorted(lost), incomplete=sorted(unknown)),
                         ensure_ascii=False, indent=2))
        return
    if not args.budget or not args.weekly_limit or args.reserve < 0 or not 1 <= args.wait <= 900:
        parser.error("Supply --budget and --weekly-limit with a nonnegative reserve")
    os.umask(0o077)
    directory.mkdir(exist_ok=True, parents=True)
    with (directory / "exclusive").open("a") as holder:
        fcntl.flock(holder, fcntl.LOCK_EX | fcntl.LOCK_NB)
        stage(directory, args)


if __name__ == "__main__":
    main()

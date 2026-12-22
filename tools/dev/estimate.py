"""Forecast dependent rounds from comparable delivery receipts. All durations in seconds."""
import argparse
import json
import math
from pathlib import Path
from statistics import median


def number(value, *, count=False):
    types = (int,) if count else (float, int)
    if type(value) not in types or not math.isfinite(value) or value < 0:
        raise ValueError("Expected a non-negative finite measure")
    return value


def sample(record, agents):
    """The selection of comparable roles is explicit. Never bill parallel work twice."""
    rows = {a["name"]: number(a["duration"]) for a in agents}
    initial, cycle = record["parallel"], record["review"]
    if (len(rows) != len(agents) or not initial or not cycle
            or len(set(initial + cycle)) != len(initial + cycle)):
        raise ValueError("Select distinct assignments and a review cycle")
    dev = max(rows[name] for name in initial)
    review = sum(rows[name] for name in cycle)
    other = number(number(record["elapsed"]) - dev - review)
    return dict(round=dev, review=review, delivery=other)


def forecast(plan, samples):
    if not samples or not plan["groups"]:
        raise ValueError("Describe the work and supply comparable receipts")
    capacity = number(plan["slots"], count=True)
    if not capacity:
        raise ValueError("No available slot")
    work = [name for group in plan["groups"] for name in group]
    if (not all(plan["groups"]) or len(set(work)) != len(work)
            or not all(isinstance(name, str) and name.strip() for name in work)):
        raise ValueError("List distinct work items in dependency order")
    counts = dict(round=sum(math.ceil(len(group) / capacity) for group in plan["groups"]),
                  review=number(plan["reviews"], count=True),
                  delivery=number(plan["deliveries"], count=True))
    allowance = sum(number(v) for v in plan["allowances"].values())
    volumes = {name: number(n, count=True) for name, n in plan["volumes"].items()}
    output = dict(samples=len(samples), items=len(work), counts=counts, volumes=volumes,
                  allowances=plan["allowances"])
    for label, fn in (("median", median), ("maximum", max)):
        unit = {k: fn(s[k] for s in samples) for k in counts}
        total = sum(unit[k] * counts[k] for k in counts)
        output[label] = dict(unit=unit, measured_model_seconds=round(total, 3),
                             minutes=5 * math.ceil((total + allowance) / 300))
    return output


def load(path):
    return json.loads(path.read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    path = parser.parse_args().plan
    plan = load(path)
    samples = [sample(row, load(path.parent / row["receipt"])["agents"])
               for row in plan["history"]]
    print(json.dumps(forecast(plan, samples), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()

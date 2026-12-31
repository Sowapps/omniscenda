"""Offline observations. Never include a reserved answer in a model prompt."""
import json
from itertools import combinations
import subprocess
from collections import Counter
from protocol import HERE, cases, assess, conflicts, cost


def control(selected):
    titles = {"case-" + str(c.id): c.title for c in selected}
    return json.loads(subprocess.check_output(["php", str(HERE / "control.php")],
                                               input=json.dumps(titles), text=True, timeout=10))


def details(records):
    by_id = {c.id: c for c in cases()}
    for label, row in records.items():
        _, _, repeat, method = label.split("-")
        for key, answer in zip(row["ids"], row["answers"], strict=True):
            yield dict(assess(by_id[key], method, answer), repeat=int(repeat))


def score(rows):
    return dict(n=len(rows), **{field: sum(row[field] for row in rows)
                for field in ("passed", "sense", "grounded", "noun", "role_match", "syntax")})


def replay(rows, selected):
    """Simulate admission on copies. Never infer a real parent from a level."""
    cases_by_id = {c.id: c for c in selected}
    identities = {c.id: c.identity for c in selected}
    ordered = sorted(rows, key=lambda x: (x["level"], x["id"]))
    neighbors = sorted(rows, key=lambda x: (x["slug"], cases_by_id[x["id"]].family))

    def resolve(sequence):
        paths, owners, pending = {}, {}, set()
        for row in sequence:
            key, value = identities[row["id"]], row["slug"]
            if not row["syntax"] or not value or row["role"] in ("ambigu", "inconnu"):
                pending.add(row["id"])
                continue
            if (value in owners and owners[value] != key) or (key in paths and paths[key] != value):
                pending.add(row["id"])
                continue
            paths[key] = value
            owners[value] = key
        return paths, sorted(pending)

    # Count departures from the result when admitting each suggestion alone.
    alone = {r["id"]: resolve([r])[0].get(identities[r["id"]]) for r in rows}
    out = {}
    for mode, sequence in (("general_first", ordered), ("specific_first", reversed(ordered)),
                           ("neighbors_first", neighbors)):
        mapping, pending = resolve(sequence)
        changed = [key for key, value in alone.items() if value and mapping.get(identities[key]) != value]
        out[mode] = dict(changed=changed, pending=pending)
    return out


def contrasts(rows):
    """Compare only shared cases, without treating repetitions as additional evidence."""
    matched = {}
    for row in rows:
        if not row["repeat"]:
            matched.setdefault(row["method"], {})[row["id"]] = row["passed"]
    out = {}
    for a, b in combinations(sorted(matched), 2):
        left, right = matched[a], matched[b]
        shared = sorted(left.keys() & right.keys())
        out[a + "/" + b] = dict(n=len(shared),
                                 left_only=[i for i in shared if left[i] and not right[i]],
                                 right_only=[i for i in shared if right[i] and not left[i]])
    return out


def report(records):
    all_rows = list(details(records))
    expected = {c.id: c.identity for c in cases()}
    selected = [c for c in cases() if any(r["id"] == c.id for r in all_rows)]
    reference = control(selected)
    baseline = [dict(id=c.id, slug=reference["titles"]["case-" + str(c.id)]) for c in selected]
    primary = {c.id: c.roles.split("|")[0] for c in selected}
    result = dict(paired=contrasts(all_rows), control=dict(former=reference["former"], titles=len(reference["titles"]), conflicts=conflicts(baseline, expected),
                               over64=sum(len(s) > 64 for s in reference["titles"].values()),
                               order=reference["order"]))
    for method in sorted({r["method"] for r in all_rows}):
        rows = [r for r in all_rows if r["method"] == method and not r["repeat"]]
        trials = [r for r in all_rows if r["method"] == method and r["repeat"]]
        first = {r["id"]: r for r in rows}
        same = {field: sum(r[field] == first[r["id"]][field] for r in trials if r["id"] in first)
                for field in ("slug", "role")}
        used = [r for name, r in records.items() if name.endswith("-" + method)]
        result[method] = dict(score(rows), levels=[score([r for r in rows if r["level"] == level])
                                for level in range(1, 5)],
                              roles={role: score([r for r in rows if primary[r["id"]] == role])
                                     for role in sorted({primary[r["id"]] for r in rows})},
                              holdout=score([r for r in rows if r["id"] > 45]),
                              repeats=dict(n=len(trials), **same),
                              conflicts=conflicts(rows, expected), replay=replay(rows, selected),
                              flags={str(r["id"]): [k for k in ("sense", "noun", "grounded", "role_match", "syntax")
                                      if not r[k]] for r in rows if not r["passed"]},
                              failed=[r["id"] for r in rows if not r["passed"]],
                              over64=sum(len(r["slug"]) > 64 for r in rows),
                              seconds=round(sum(r["seconds"] for r in used), 2),
                              uncached=sum(cost(r["usage"]) for r in used),
                              tokens=dict(sum((Counter(r["usage"]) for r in used), Counter())))
    return result

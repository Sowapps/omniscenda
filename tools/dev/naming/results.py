"""Offline observations. Never include a reserved answer in a model prompt."""
import json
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


def report(records):
    all_rows = list(details(records))
    expected = {c.id: c.identity for c in cases()}
    selected = [c for c in cases() if any(r["id"] == c.id for r in all_rows)]
    reference = control(selected)
    baseline = [dict(id=c.id, slug=reference["titles"]["case-" + str(c.id)]) for c in selected]
    result = dict(control=dict(titles=len(reference["titles"]), conflicts=conflicts(baseline, expected),
                               over64=sum(len(s) > 64 for s in reference["titles"].values()),
                               order=reference["order"]))
    for method in sorted({r["method"] for r in all_rows}):
        rows = [r for r in all_rows if r["method"] == method and not r["repeat"]]
        trials = [r for r in all_rows if r["method"] == method and r["repeat"]]
        first = {r["id"]: r for r in rows}
        same = {field: sum(r[field] == first[r["id"]][field] for r in trials)
                for field in ("slug", "role")}
        used = [r for name, r in records.items() if name.endswith("-" + method)]
        result[method] = dict(score(rows), levels=[score([r for r in rows if r["level"] == level])
                                for level in range(1, 5)],
                              holdout=score([r for r in rows if r["id"] > 45]),
                              repeats=dict(n=len(trials), **same),
                              conflicts=conflicts(rows, expected),
                              failed=[r["id"] for r in rows if not r["passed"]],
                              over64=sum(len(r["slug"]) > 64 for r in rows),
                              seconds=round(sum(r["seconds"] for r in used), 2),
                              uncached=sum(cost(r["usage"]) for r in used),
                              tokens=dict(sum((Counter(r["usage"]) for r in used), Counter())))
    return result

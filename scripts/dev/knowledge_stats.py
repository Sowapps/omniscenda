"""Private, read-only throughput for OS title creations on the FORGE."""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime
import json
import math
from pathlib import Path
import statistics
import sys
import time
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import knowledge_watch as watch
from acquisition_report import explain, observation
from knowledge_service import Service, PULSE
import admissions
import knowledges as forge
import v1_titles as titles

ZONE = ZoneInfo("Europe/Paris")
HOUR = 3600
MIN_ACTIVE = 45 * 60


def local(timestamp):
    return datetime.fromtimestamp(timestamp, ZONE)


def average(values):
    actual = [v for v in values if type(v) in (float, int) and math.isfinite(v)]
    return round(statistics.mean(actual), 2) if actual else None


def coverage(spans):
    """Union, so three simultaneous writers still cover at most one hour."""
    boundary = total = 0
    for start, end in sorted(spans):
        total += max(0, end - max(boundary, start))
        boundary = max(end, boundary)
    return total


def read_samples(path, start, now):
    samples, rejected = [], 0
    if not path.exists():
        return samples, rejected
    with path.open() as stream:
        for record in stream:
            try:
                sample = json.loads(record)
                at = sample["at"]
                if type(at) is not int:
                    raise ValueError()
                if start <= at <= now:
                    samples.append(sample)
            except (ValueError, KeyError, TypeError):
                rejected += 1
    return samples, rejected


def partial_cost(row):
    return row.get("missingTurns", 0) != 0 or row.get("unavailableAttempts", 0) != 0 or bool(row.get("partialStages"))


def metrics(events, samples):
    count = Counter(r["status"] for r in events)
    delivered = [r for r in events if r["status"] == "delivered"]
    reasons = Counter(explain(r, {}, r["updated"])["cause"] or "unclassified"
                      for r in events if r["status"] in ("interrupted", "refused"))
    disk = [s["disk"] for s in samples if type(s.get("disk")) in (float, int)
            and 0 <= s["disk"] <= 100]
    tokens = [r["tokens"] for r in delivered if type(r.get("tokens")) is int and r["tokens"] > 0
              and not partial_cost(r)]
    activity = [s["active"] for s in samples if s.get("writer") is True
                and type(s.get("active")) is int and s["active"] >= 0]
    return dict(delivered=len(delivered), interrupted=count["interrupted"], refused=count["refused"],
                choices=count["choice"], stopped=count["stopped"], causes=dict(reasons),
                secondsMean=average(r.get("seconds") for r in delivered),
                tokensMean=average(tokens), tokensTotal=sum(tokens) if tokens else None, tokenRecords=len(tokens),
                diskWaitMean=average(disk), diskWaitPeak=max(disk, default=None), diskSamples=len(disk),
                loadMean=average(s.get("load") for s in samples),
                sampledParallelMean=average(activity), parallelSamples=len(activity),
                idleSamples=activity.count(0),
                unknownSamples=sum(s.get("writer") is True and s.get("active") is None for s in samples),
                writerAbsentSamples=sum(s.get("writer") is False for s in samples),
                recoveries=sum(s.get("result") == "OS started" for s in samples))


def analyze(rows, samples, now, start, live):
    spans, outcomes, observations = defaultdict(list), defaultdict(list), defaultdict(list)
    delivered = set()
    times = []
    duplicates = 0
    for s in samples:
        observations[s["at"] // HOUR].append(s)
    for r in sorted(rows, key=lambda row: row["updated"]):
        if r.get("complete") or r.get("move"):
            continue
        state = r["status"]
        if state == "running" and not live:
            continue
        end = now if state == "running" else r["updated"]
        if not start <= end <= now:
            continue
        if state == "delivered":
            identity = r.get("article") or r["id"]
            if identity in delivered:
                duplicates += 1
                continue
            delivered.add(identity)
            times.append(end)
        began = r.get("started")
        if began and began < end and state != "queued":
            for k in range(max(start, began) // HOUR, end // HOUR + 1):
                a, b = max(k * HOUR, began, start), min((k + 1) * HOUR, end)
                if a < b:
                    spans[k].append((a, b))
        if state in ("queued", "running"):
            continue
        outcomes[end // HOUR].append(r)

    records = []
    comparable = defaultdict(list)
    for k in sorted(spans.keys() | outcomes.keys() | observations.keys()):
        seconds = coverage(spans[k])
        writers = sum(b - a for a, b in spans[k])
        eligible = k < now // HOUR and seconds >= MIN_ACTIVE
        if eligible:
            comparable[local(k * HOUR).hour].append(k)
        records.append(dict(hour=local(k * HOUR).isoformat(), activeSeconds=seconds or None,
                            writerSeconds=writers or None, comparable=eligible, **metrics(outcomes[k], observations[k])))

    def combine(keys):
        data = metrics([r for k in keys for r in outcomes[k]], [s for k in keys for s in observations[k]])
        return dict(hours=len(keys), perHour=average(len([r for r in outcomes[k] if r["status"] == "delivered"])
                                                    for k in keys),
                    parallelMean=average(sum(b - a for a, b in spans[k]) / HOUR for k in keys), **data)

    groups = [dict(hour=h, **combine(comparable[h])) for h in range(24)]
    left = 0
    peak = dict(count=0, ending=None)
    for right, t in enumerate(times):
        while times[left] <= t - HOUR:
            left += 1
        if right + 1 - left > peak["count"]:
            peak = dict(count=right + 1 - left, ending=local(t).isoformat())
    return dict(since=local(start).isoformat(), asOf=local(now).isoformat(), minActiveSeconds=MIN_ACTIVE,
                rollingHour=peak, lastHour=sum(t > now - HOUR for t in times),
                duplicateReceipts=duplicates, allOutcomes=metrics([r for v in outcomes.values() for r in v], samples),
                comparable=combine([k for keys in comparable.values() for k in keys]),
                byHour=groups, timeline=records)


def campaign_measures(report, home, now):
    """Keep OS outcomes, acknowledged deliveries and the shared observation window distinct."""
    start = report["started"]
    rows = report["rows"]
    recoveries = set(report["recoveries"])
    settled = (report["status"] != "active" and not any(r["status"] in ("running","queued") for r in rows))
    end = max([start] + [r["updated"] for r in rows]) if settled else now
    events = list(admissions.records(home))
    interval = admissions.intervals(events, start, end, 3, PULSE)
    interval.pop("last")
    samples = [dict(at=e["at"], load=e["host"].get("load"), disk=e["host"].get("disk"))
               for e in events if isinstance(e,dict) and type(e.get("at")) is int
               and start <= e["at"] <= end and isinstance(e.get("host"),dict)]
    seen = set()
    confirmed = []
    for row in sorted(rows, key=lambda r:r["updated"]):
        if row.get("verified") and row["article"] not in seen:
            confirmed.append(row)
            seen.add(row["article"])
    data = analyze(confirmed, samples, end, start, False)

    def cohort(selected):
        costs = {}
        for field in ("cpuSeconds", "read_bytes", "write_bytes"):
            values = [(r.get("deliveryAttempt") or {}).get(field) for r in selected]
            costs[field] = dict(mean=average(values), records=sum(type(v) in (float,int) for v in values))
        totals = metrics(selected, [])
        partial = [r["tokens"] for r in selected if type(r.get("tokens")) is int and r["tokens"] > 0
                   and partial_cost(r)]
        return dict({name:totals[name] for name in ("delivered","tokensMean","tokenRecords","tokensTotal")},
                    partialTokenRecords=len(partial), partialObservedTokens=sum(partial) if partial else None,
                    missingTokenRecords=len(selected) - totals["tokenRecords"] - len(partial),
                    acquisitionMean=average(r.get("acquisitionSeconds") for r in selected),
                    deliveryMean=average(r.get("deliverySeconds") for r in selected),
                    writerMean=average(r.get("seconds") for r in selected), finalAttempt=costs)

    return dict(name=report["name"], status=report["status"], authorized=report["authorized"],
                assigned=len(rows), excluded=report["excluded"], remainingWaves=report["remainingWaves"],
                queueCounts=report["queueCounts"], observedRemoteTip=report["observedRemoteTip"],
                confirmed=cohort(confirmed), recovered=cohort([r for r in confirmed if r["id"] in recoveries]),
                new=cohort([r for r in confirmed if r["id"] not in recoveries]),
                elapsed=end-start, settled=settled,
                confirmedPerHour=round(len(confirmed)*HOUR/(end-start),2) if end>start else None,
                rollingHour=data["rollingHour"], timeline=data["timeline"], admissions=interval,
                sharedLoadMean=average(s["load"] for s in samples), sharedDiskWaitMean=average(s["disk"] for s in samples),
                sharedSamples=len(samples))


def projection(data, now, remaining):
    """Illustrative completion time at historical delivery rates, never schedules work."""
    fallback = data["comparable"]["perHour"]
    if not fallback or not remaining:
        return None
    cursor, substituted, low = now, set(), set()
    # A missing clock hour falls back to the full comparable sample. Keep real zeroes.
    for _ in range(24 * 7):
        h = local(cursor).hour
        group = data["byHour"][h]
        rate = group["perHour"]
        if rate is None:
            substituted.add(h)
            rate = fallback
        elif group["hours"] < 3:
            low.add(h)
        end = (cursor // HOUR + 1) * HOUR
        capacity = rate * (end - cursor) / HOUR
        if rate and remaining <= capacity:
            return dict(until=local(cursor + math.ceil(remaining * HOUR / rate)).isoformat(),
                        fallbackHours=sorted(substituted), sparseHours=sorted(low))
        remaining -= capacity
        cursor = end
    return None


def slot_report(rows, observed, now, minutes, pulse=None):
    log = admissions.intervals(admissions.records(forge.HOME), now - minutes * 60, now, 3, PULSE)
    latest = log["last"]
    live = {r["id"]: r for r in rows if r["status"] == "running"}
    confirmed = observed["active"] is not None
    reported = bool(not confirmed and observed.get("writer") and pulse and not pulse.get("stopped")
                    and 0 <= now - pulse.get("seen", 0) < titles.SILENT)
    owner = pulse.get("service") if reported else observed.get("service")
    count = pulse.get("writing") if reported else observed["active"]
    _, eligible, future, revisions = titles.queue_state(rows, now, live)
    if not (latest and (confirmed or reported) and latest["service"] == owner
            and len(live) == count and set(latest.get("positions", {})) == set(live)
            and all(type(i) is int and 0 <= i < min(3, len(latest["slots"])) and latest["slots"][i] == "working"
                    for i in latest.get("positions", {}).values())
            and (latest.get("eligible"), latest.get("future"), latest.get("queue")) == (eligible, future, revisions)
            and all(row.get("holder") == latest["service"] for row in live.values())):
        latest = log["last"] = None
    idle = "unknown" if observed.get("writer", True) else ("paused" if forge.RESTS.exists() else "service-off")
    slots = [dict(slot=i + 1, state=idle) for i in range(3)]
    if latest:
        for item, reason in zip(slots, admissions.places(latest, len(slots))):
            item["state"] = reason
        for key, index in latest["positions"].items():
            row = live[key]
            try:
                steps = observation(forge.PLACE, row).get("attempts", [])
                stage = steps[-1].get("stage") if steps else None
            except (OSError, ValueError, KeyError, TypeError, IndexError):
                stage = None
            slots[index].update(title=row["title"], stage=stage, since=local(row["started"]).isoformat(),
                                seconds=now-row["started"])
    if reported and latest:
        log["last"] = None
        return dict(**log, slots=[dict(slot=i+1,state="unknown") for i in range(3)],
                    reportedSlots=slots, reportedAt=latest["at"], ownership="unconfirmed")
    return dict(**log, slots=slots)


def snapshot(days, minutes=60):
    now = int(time.time())
    start = (now // HOUR - days * 24) * HOUR
    service = Service(forge.HOME)
    rows = service.store(lambda ctx: [r for _, r in ctx.scan(titles.KIND)
                                     if r["updated"] >= start or r["status"] in titles.OPEN], readonly=True)
    observed = watch.observe(now)
    samples, invalid = read_samples(watch.STATE / "samples.jsonl", start, now)
    live = observed["active"] is not None
    waiting = Counter(r["status"] for r in rows if r["status"] in titles.OPEN)
    running = sorted((r["started"], r["title"]) for r in rows if r["status"] == "running")
    threads = observed["active"]
    confirmed = live and len(running) == threads
    observed["active"] = threads if confirmed else None
    data = analyze(rows, samples, now, start, confirmed)
    data.update(invalidSamples=invalid, current=dict(**observed, writingThreads=threads, queued=waiting["queued"],
                unresolved=waiting["choice"], unconfirmed=0 if confirmed else len(running),
                running=[dict(title=t, since=local(a).isoformat(), seconds=now-a)
                         for a, t in running] if confirmed else []))
    remaining = sum(r["status"] in ("running", "queued") and not r.get("complete") and not r.get("move")
                    for r in rows)
    data["projection"] = projection(data, now, remaining) if confirmed else None
    data["admissions"] = slot_report(rows, observed, now, minutes, titles.last_sign(forge.HOME))
    return data


def main(args):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=14, choices=range(1, 367), metavar="1..366")
    parser.add_argument("--csv", action="store_true", help="Aggregate by local clock hour, without titles")
    parser.add_argument("--slots", type=int, metavar="MINUTES", choices=range(1, 1441),
                        help="Show three places and time by reason over the selected interval only")
    opts = parser.parse_args(args)
    data = snapshot(opts.days, opts.slots or 60)
    if opts.slots:
        print(json.dumps({key:data[key] for key in ("current", "admissions", "lastHour", "rollingHour")},
                         ensure_ascii=False, allow_nan=False))
        return
    if opts.csv:
        fields = [k for k in data["byHour"][0] if k != "causes"]
        writer = csv.DictWriter(sys.stdout, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(data["byHour"])
    else:
        print(json.dumps(data, ensure_ascii=False, allow_nan=False))

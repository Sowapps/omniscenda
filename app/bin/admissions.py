"""Private rolling journal of scheduler observations, without titles or client data."""
from collections import Counter
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path

NAME = "writer-admission.jsonl"
MAX_BYTES = 4 << 20


@contextmanager
def control(place, *, wait=True):
    """Serialize FORGE intake and its controller without waiting during shutdown."""
    path = Path(place) / "service-control.lock"
    with os.fdopen(os.open(path, os.O_APPEND | os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600), "ab") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError:
            if wait:
                raise
            yield False
        else:
            yield True


def append(home, record):
    """The write service owns the only producer. A report failure must not stop work."""
    path = Path(home) / NAME
    data = (json.dumps(record, separators=(",", ":"), allow_nan=False) + "\n").encode()
    if path.exists() and path.stat().st_size + len(data) > MAX_BYTES:
        path.replace(path.with_suffix(".old"))
    with os.fdopen(os.open(path, os.O_APPEND | os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600), "ab") as out:
        out.write(data)


def records(home):
    path = Path(home) / NAME
    for source in (path.with_suffix(".old"), path):
        try:
            with source.open("rb") as stream:
                for line in stream:
                    try:
                        yield json.loads(line)
                    except (ValueError, RecursionError):
                        yield None
        except FileNotFoundError:
            continue


def places(event, size):
    states = event["slots"][:size]
    bound = event.get("limit")
    if type(bound) is int and bound > 0 and len(states) == bound:
        states.extend(["disabled"] * (size - bound))
    return states


def intervals(events, start, end, slots, pulse):
    """Per-place seconds between observations. Never bridge two services or a missed pulse."""
    totals = [Counter() for _ in range(slots)]
    previous = None
    cursor = start
    lost = 0
    earlier = []
    for event in events:
        if (not isinstance(event, dict) or type(event.get("at")) is not int
                or not isinstance(event.get("service"), str) or not isinstance(event.get("slots"), list)
                or not all(isinstance(s, str) for s in event["slots"])):
            previous = None
            lost += 1
            continue
        t = event["at"]
        if t > end:
            break
        if t >= start and event.get("primary") == "started" and event.get("fixedWait"):
            earlier.append(event["fixedWait"])
        if previous and t < previous["at"]:
            previous = None
            lost += 1
            continue
        if previous and previous["service"] == event["service"] and t - previous["at"] <= 2 * pulse:
            duration = t - max(cursor, previous["at"])
            if duration > 0:
                for counter, state in zip(totals, places(previous, slots)):
                    counter[state] += duration
        previous = event
        cursor = max(t, cursor)
    last = previous if previous and end - previous["at"] <= 2 * pulse else None
    for total in totals:
        total["unknown"] += end - start - sum(total.values())
    return dict(last=last, invalid=lost, slotSeconds=totals, start=start, end=end,
                earlierAdmissions=len(earlier), avoidedFixedWaitSeconds=sum(earlier))

"""Private, read-only supervision of application attempts and quota observations."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sqlite3
import sys


ROOT = Path(__file__).resolve().parents[2]
CHANNELS = ("programme", "request", "discovery", "contribution", "import", "shared")
COUNTERS = ("input_tokens", "output_tokens", "total_tokens", "cached_input_tokens",
            "context_window_tokens", "last_input_tokens", "last_total_tokens", "compaction_events")
STATES = ("blocked", "reconcile", "completed", "reported")
MAX = 2**53 - 1


def identity(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,127}", value):
        raise ValueError("Invalid identifier.")
    return value


def private_db():
    path = ROOT / "local" / "state" / "corpus-usage"
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    file = path / "observations.sqlite"
    for item in (path, file):
        if item.is_symlink() or (item.exists() and
                (item.stat().st_uid != os.geteuid() or item.stat().st_mode & 0o077)):
            raise ValueError("Owner-only storage required.")
    db = sqlite3.connect(file, timeout=10)
    db.execute("""CREATE TABLE IF NOT EXISTS observation (
        stamp TEXT NOT NULL, scope TEXT NOT NULL, channel TEXT NOT NULL, item TEXT NOT NULL,
        phase TEXT NOT NULL, attempt TEXT, payload TEXT NOT NULL, UNIQUE(scope,attempt))""")
    return db


def counts(values):
    if not isinstance(values, dict):
        raise ValueError("Invalid telemetry.")
    return {k: v if type(v) is int and 0 <= v <= MAX else None
            for k in COUNTERS for v in [values.get(k)]}


def save(db, scope, channel, item, phase, payload, attempt=None):
    if channel not in CHANNELS:
        raise ValueError("Invalid channel.")
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    row = (stamp, identity(scope), channel, identity(item), phase, attempt,
           json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False))
    with db:
        try:
            db.execute("INSERT INTO observation VALUES (?,?,?,?,?,?,?)", row)
        except sqlite3.IntegrityError:
            old = db.execute("SELECT * FROM observation WHERE scope=? AND attempt=?", (scope, attempt)).fetchone()
            if old is None or old[1:] != row[1:]:
                raise ValueError("Attempt conflict. Reconcile before any retry.") from None
            return {"recorded": old[0], "replayed": True}
    return {"recorded": stamp, "replayed": False}


def ingest(db, scope, channel, item, data):
    if not isinstance(data, dict) or data.get("status") not in STATES or data.get("jobId") != item:
        raise ValueError("A runner diagnostic for the selected job is required.")
    attempt = identity(data.get("attemptId"))
    payload = counts(data.get("providerTelemetry", {}))
    for field in ("reservationId", "resultId"):
        if field in data:
            payload[field] = identity(data[field])
    payload["status"] = data["status"]
    payload["settlement"] = data.get("settlement") if data.get("settlement") in ("settled", "pending") else None
    return save(db, scope, channel, item, "attempt", payload, attempt)


def snapshot(source):
    try:
        if source == "supervisor":
            sys.path.insert(0, str(ROOT / "scripts/dev/agents"))
            from quota import observe
            return observe("codex", "checkpoint", 0)["windows"] or None
        sys.path.insert(0, str(ROOT / "app/bin"))
        from model_adapter import capacity
        return [{"minutes": int(k), "used_percent": v["used"], "renewal": v["renews"]}
                for k, v in capacity(observation=True).items()] or None
    except Exception:
        return None


def report(db, scope, item=None):
    records = []
    summaries = {}
    for stamp, channel, key, phase, attempt, payload in db.execute(
            "SELECT stamp,channel,item,phase,attempt,payload FROM observation WHERE scope=? ORDER BY rowid",
            (identity(scope),)):
        if item is not None and key != item:
            continue
        data = json.loads(payload)
        records.append(dict(stamp=stamp, channel=channel, item=key, phase=phase, attempt=attempt, **data))
        if phase != "attempt":
            continue
        part = summaries.setdefault(channel, dict(attempts=0, measured=0, observedTokens=None, reconcile=0))
        part["attempts"] += 1
        part["reconcile"] += data["status"] == "reconcile"
        if data["total_tokens"] is not None:
            part["measured"] += 1
            part["observedTokens"] = (part["observedTokens"] or 0) + data["total_tokens"]
    return dict(scope=scope, byChannel=summaries, observations=records)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scope", type=identity, help="Stable local instance label")
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("sample", "record", "show"):
        sub = commands.add_parser(action)
        sub.add_argument("--item", required=action != "show", type=identity)
        if action != "show":
            sub.add_argument("--channel", choices=CHANNELS, required=True)
        if action == "sample":
            sub.add_argument("--source", choices=("application", "supervisor"), required=True)
            sub.add_argument("--phase", choices=("before", "checkpoint", "after"), required=True)
    args = parser.parse_args()
    db = private_db()
    try:
        if args.action == "sample":
            windows = snapshot(args.source)
            data = dict(source=args.source, windows=windows)
            saved = save(db, args.scope, args.channel, args.item, args.phase, data)
            print(json.dumps({**saved, **data}))
            return 0 if windows else 2
        if args.action == "record":
            raw = sys.stdin.buffer.read(65537)
            if len(raw) > 65536:
                raise ValueError("Oversized observation.")
            result = ingest(db, args.scope, args.channel, args.item, json.loads(raw))
        else:
            result = report(db, args.scope, args.item)
        print(json.dumps(result, indent=2))
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, RecursionError, OSError, sqlite3.Error):
        raise SystemExit("Observation unavailable or conflicting. Check existing records before retrying.")

"""Finite supervisor for an already commissioned FORGE queue. Never creates or retries a request."""
import argparse
from datetime import datetime
import fcntl
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import knowledges as forge
import host_room
from knowledge_service import Service
import v1_titles as titles

STATE = forge.ROOT / "local/state/acquisition-watch"
INTERVAL = 30


def scope(ctx):
    return {r["id"]: r["title"] for r in titles.active(ctx, ("queued", "running"))}


def queue(service):
    return service.store(scope, readonly=True)


def decision(initial, current, paused, deadline, now, running):
    if paused:
        return "paused"
    if now >= deadline:
        return "expired"
    if not current:
        return "drained"
    if not current.items() <= initial.items():
        return "changed"
    return "watch" if running else "recover"


def observe(now):
    sign = titles.last_sign(forge.HOME)
    locked = forge.runs()
    fresh = (locked and not sign.get("stopped") and 0 <= now - sign.get("seen", 0) < titles.SILENT
             and type(sign.get("pid")) is int and forge.holds_roles(sign["pid"]))
    return dict(at=now, service=sign.get("service") if fresh else None,
                disk=host_room.waiting(), load=round(os.getloadavg()[0], 2),
                writer=locked, active=sign.get("writing") if fresh else None,
                seen=sign.get("seen"))


def record(sample):
    with (STATE / "samples.jsonl").open("a") as log:
        print(json.dumps(sample, separators=(",", ":")), file=log)


def recover(service, initial, deadline):
    def checked(launch):
        def guarded(ctx):
            action = decision(initial, scope(ctx), forge.RESTS.exists(), deadline, time.time(), forge.runs())
            return launch() if action == "recover" else action
        # BEGIN IMMEDIATE excludes incoming queue writes until the new service owns both locks.
        return service.store(guarded)

    return forge.start(automatic=True, recovery=checked)


def follow(service, initial, deadline):
    delay = INTERVAL
    retry_at = 0
    while True:
        now = int(time.time())
        sample = observe(now)
        try:
            current = queue(service)
            action = decision(initial, current, forge.RESTS.exists(), deadline, now, sample["writer"])
            sample.update(action=action, pending=len(current))
            if action not in ("watch", "recover"):
                record(sample)
                return
            if action == "recover" and now >= retry_at:
                retry_at = now + delay
                delay = min(delay * 2, 300)
                # The launcher's transition lock also checks a concurrent manual stop.
                sample["result"] = recover(service, initial, deadline)
            elif action == "watch":
                delay = INTERVAL
        except (OSError, sqlite3.Error, subprocess.SubprocessError, SystemExit) as exc:
            sample["error"] = type(exc).__name__
        record(sample)
        if time.time() >= deadline or forge.RESTS.exists():
            return
        time.sleep(INTERVAL)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--until", type=datetime.fromisoformat, required=True)
    parser.add_argument("--codex-model", required=True)
    parser.add_argument("lists", nargs="+", type=Path, help="Authorized title lists, one title per line")
    args = parser.parse_args()
    if not args.until.tzinfo or args.until.timestamp() <= time.time():
        parser.error("Use a future timestamp with a UTC offset")
    if Path("/proc/1/comm").read_text().strip() == "codex":
        parser.error("This command owns a temporary PID namespace. Use the approved FORGE host context for the watch.")
    os.umask(0o077)
    expected = {title for path in args.lists for title in path.read_text().splitlines() if title}
    os.environ.update(OS_MODEL_PROVIDER="codex", OS_MODEL_LOGIN="native", OS_MODEL_NAME=args.codex_model)
    STATE.mkdir(parents=True, mode=0o700, exist_ok=True)
    with (STATE / "watch.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("A watch already exists")
        if forge.RESTS.exists() or not forge.HOME.exists():
            raise SystemExit("No active mandate")
        service = Service(forge.HOME)
        initial = queue(service)
        if not initial or not set(initial.values()) <= expected:
            raise SystemExit("Queue outside the supplied scope or empty")
        pid = os.fork()
        if pid:
            print("Watching", len(initial), "pending titles until", args.until.isoformat(), "pid", pid)
            return
        os.setsid()
        with open(os.devnull, "rb") as source, (STATE / "watch.log").open("ab") as log:
            os.dup2(source.fileno(), 0)
            for fd in (1, 2):
                os.dup2(log.fileno(), fd)
        follow(service, initial, args.until.timestamp())


if __name__ == "__main__":
    main()

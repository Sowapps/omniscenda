"""Private, restart-safe accounting for an authorized topic and its independent turns."""
from collections import Counter
import fcntl
import json
import os
from pathlib import Path
from repository import atomic_write, encode, read_regular
import time
from uuid import uuid4

from storage_path import instance_path, storage_path
from v1_core import canonical, digest, identifier, require


def private_json(path, value):
    """Replace one owner-only record after flushing. Keep every other edition intact."""
    storage_path(path)
    atomic_write(path, encode(value), replace=True)


def read_private(path):
    info = storage_path(path).stat()
    require(path.is_file() and not info.st_mode & 0o077 and info.st_uid == os.geteuid()
            and info.st_nlink == 1, "Private study required.", 403)
    return json.loads(read_regular(path))


def folder(home):
    return storage_path(instance_path(home) / "research")


def public_status(state):
    calls = state["turns"]
    signals = Counter((turn["category"], turn["severity"]) for turn in calls if turn.get("category"))
    return dict(phase=state["phase"], limit=state["limit"], calls=len(calls),
                sources=len(state.get("notes", [])), origins=len({n["origin"] for n in state.get("notes", [])}),
                questions=len(state.get("questions", [])), completed=state.get("completed", 0),
                signals=[dict(category=k, severity=s, count=n) for (k, s), n in sorted(signals.items())])


def study_status(ctx, plan):
    path = folder(ctx.home) / (identifier(plan["id"]) + ".json")
    if not path.exists():
        return None
    data = read_private(path)
    if data["domain"] == ctx.domain and data["revision"] == plan["revision"]:
        return data["summary"]


def live_status(home, commission=None):
    """Observe the latest atomic checkpoint without taking the dispatch lock or provisioning files."""
    marker = storage_path(instance_path(home) / "commission.json")
    if not marker.is_file():
        return None
    assigned = read_private(marker)["commission"]
    require(commission is None or commission == assigned, "Different research mandate.", 409)
    path = study_path(home, "general", assigned["target"])
    if not path.exists():
        return None
    state = read_private(path)
    require(all(state.get(k) == v for k, v in assigned.items()) and state["domain"] == "general",
            "Inconsistent commission.", 409)
    return public_status(state)


def study_path(home, domain, target):
    key = digest([domain, identifier(target["id"]), target["revision"]])
    return storage_path(folder(home) / ("study-" + key + ".json"))


class Investigation:
    """Hold the lock across external calls. A missing terminal receipt consumes a slot."""

    def __init__(self, home, *, target, title, limit, domain="general"):
        self.home = instance_path(home)
        self.folder = folder(home)
        self.folder.mkdir(mode=0o700, exist_ok=True)
        st = self.folder.stat()
        require(st.st_uid == os.geteuid() and not st.st_mode & 0o077, "Owner-only research directory required.")
        require(type(limit) is int and 1 <= limit <= 1000 and type(target["revision"]) is int
                and target["revision"] > 0, "Invalid research budget or revision.")
        self.identity = dict(target=target, domain=identifier(domain), title=title, limit=limit)
        self.path = study_path(home, domain, target)

    def __enter__(self):
        lock = storage_path(self.folder / "dispatch.lock")
        self.lock = os.open(lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if self.path.exists():
                self.state = read_private(self.path)
                require(all(self.state[k] == v for k, v in self.identity.items()), "Different commission.", 409)
            else:
                self.state = dict(**self.identity, phase="research", turns=[], started=int(time.time()))
                self.save()
        except BaseException:
            os.close(self.lock)
            raise
        return self

    def __exit__(self, *_):
        os.close(self.lock)

    def save(self, **fields):
        self.state.update(fields)
        private_json(self.path, self.state)
        if plan := self.state.get("plan"):
            private_json(self.folder / (identifier(plan["id"]) + ".json"),
                         dict(domain=self.identity["domain"], revision=plan["revision"],
                              summary=public_status(self.state)))

    def remaining(self):
        return self.state["limit"] - len(self.state["turns"])

    def turn(self, stage, role, prompt, schema, *, web=False, seconds=180, model="provider-default",
             effort="medium", usage=None, telemetry=None, invoke=None, documents=()):
        from v1_feedback import record
        if invoke is None:
            from model_adapter import invoke
        turns = self.state["turns"]
        fingerprint = digest([stage, role, web, prompt, schema, model, effort])
        if hasattr(self, "authorize"):
            self.authorize()
        require(not any(t["status"] == "running" for t in turns), "Unsettled turn. Reconcile first.", 409)
        prior = next((t for t in turns if t["stage"] == stage and t["status"] == "done"), None)
        if prior:
            require(prior["fingerprint"] == fingerprint and stage.startswith("study-"),
                    "Do not replay an editorial turn.", 409)
            return prior["reply"], prior["events"]
        require(self.remaining() > 0, "Research budget exhausted.", 409)
        events = list(documents)
        usage = {} if usage is None else usage
        telemetry = {} if telemetry is None else telemetry
        turn = dict(stage=stage, role=role, fingerprint=fingerprint, status="running", events=events,
                    started=int(time.time()), attempt="attempt-" + uuid4().hex[:24])
        turns.append(turn)
        self.save()
        start = time.monotonic()
        try:
            options = dict(usage=usage, telemetry=telemetry)
            if web:
                options.update(web=True, searches=events)
            reply = invoke(prompt, schema, model, effort, seconds, **options)
            require(usage.get("requests") == 1, "Unknown turn charge.", 409)
            signal = reply.get("signal", "none")
            if signal != "none":
                turn.update(category=signal, severity="warning")
            turn.update(status="done", reply=reply)
            return reply, events
        except BaseException:
            turn.update(status="failed", category="provider", severity="error")
            raise
        finally:
            turn.update(elapsedMs=round((time.monotonic()-start)*1000), usage=usage, telemetry=telemetry)
            self.save()
            ok = turn["status"] == "done"
            limited = ok and "category" in turn
            category = {"coverage": "coverage-gap", "tools": "tool-limit", "rights": "access-limit",
                        "instructions": "instruction-limit"}.get(turn.get("category"), "insufficient-research")
            record(self.home, attempt=turn["attempt"], role=role, outcome=("limited" if limited else "success") if ok else "failed",
                   category=(category if limited else "completion") if ok else "tool-limit",
                   severity=("medium" if limited else "info") if ok else "high")

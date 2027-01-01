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


def measurements(state):
    """Report only numeric observations and local role labels. Missing is not zero."""
    rows = []
    ledger = state.get("editorial", {})
    editorial = ledger.get("retired", []) + ledger.get("steps", [])
    for index, turn in enumerate(state["turns"] + [t for step in editorial for t in step["turns"]], 1):
        usage = turn.get("usage", {})
        counters = turn.get("telemetry", {})
        rows.append(dict(number=index, role=turn["role"], status=turn["status"],
                         stage=turn["stage"].split("-")[1] if "-" in turn["stage"] else "probe",
                         elapsedMs=turn.get("elapsedMs"), requests=usage.get("requests"),
                         input=usage.get("input_tokens"), cached=usage.get("cached_input_tokens"),
                         output=usage.get("output_tokens"), total=usage.get("total_tokens"),
                         window=counters.get("context_window_tokens"), last=counters.get("last_total_tokens"),
                         compactions=counters.get("compaction_events"), resets=None,
                         quotaBefore=turn.get("quotaBefore") or None, documents=len(turn.get("events", []))))
    totals = {}
    for key in ("elapsedMs", "requests", "total", "compactions", "resets"):
        values = [row[key] for row in rows if type(row[key]) is int]
        totals[key] = dict(observed=sum(values) if values else None, missing=len(rows)-len(values))
    return dict(observations=rows, totals=totals)


def ceiling(state):
    changes = state.get("budgetAmendments", [])
    if state.get("brief") and not changes:
        return state.get("batchAllocation", state["limit"])
    return changes[-1]["authorizedTotal"] if changes else state["limit"]


def public_status(state, *, local=False):
    calls = state["turns"]
    signals = Counter((turn["category"], turn["severity"]) for turn in calls if turn.get("category"))
    blockers = []
    phase = state["phase"]
    if calls and calls[-1].get("status") == "running":
        phase = "review" if calls[-1]["stage"].startswith("editorial-") else "research"
    # Historical readiness reports describe a single optional service.
    if (calls and calls[0].get("transport") == "agent-tools"
            and calls[0]["status"] != "running" and not state.get("agentDocuments")):
        blockers.append("no-verified-documents")
    if phase == "held":
        report = state.get("assessment", {})
        for key in ("complete", "originalsChecked", "conflictsResolved"):
            if report.get(key) is False:
                blockers.append(key)
        if state.get("overflow"):
            blockers.append("overflow")
        if state.get("blocked") in ("unchanged", "changed", "wording", "empty", "further-research"):
            blockers.append(state["blocked"])
        minimum = 3 if state.get("awaitingEditorial") else 5
        if ceiling(state) - len(calls) < minimum and not state.get("plan"):
            blockers.append("capacity")
        elif state.get("awaitingEditorial"):
            blockers.append("resume-review")
        elif state.get("blocked") == "capacity" and not state.get("plan"):
            blockers.append("capacity")
    summary = dict(phase=phase, blockers=blockers, pending=len(state.get("pending", [])), limit=ceiling(state), calls=len(calls),
                sources=len(state.get("notes", [])), origins=len({n["origin"] for n in state.get("notes", [])}),
                questions=len(state.get("questions", [])), completed=state.get("completed", 0),
                signals=[dict(category=k, severity=s, count=n) for (k, s), n in sorted(signals.items())])
    from v1_study_diagnostics import coverage_counts, references
    # Keep the legacy field for existing API clients. It has never meant approved.
    summary["questionsWithBasis"] = references(state)
    summary["editorialCoverage"] = coverage_counts(state)
    if state.get("agentActions"):
        from v1_study_diagnostics import live_summary
        summary["liveResearch"] = live_summary(state)
    if state.get("compositionPolicy"):
        checks = state.get("compositionChecks", {})
        summary["composition"] = dict(method=state["compositionPolicy"]["method"],
                                      openResearch=len(checks.get("openResearch", [])),
                                      audit=checks.get("audit", "unchecked"))
        if state.get("agentReceipt"):
            summary["composition"]["openResearch"] = summary["liveResearch"]["limits"]
            if local and phase == "published":
                summary["articleRevision"] = state["outcome"]["articleRevision"]
        else:
            summary["editorialCoverage"]["published"] = False
    if state.get("target", {}).get("revision") == 0:
        summary["mode"] = "creation"
        if local and state["phase"] == "published":
            summary["outcome"] = {key: state["outcome"][key] for key in ("article", "articleRevision", "decisionId")}
            if state.get("export"):
                summary["handoff"] = state["export"]["status"]
    if state.get("editorial"):
        from v1_editorial import REPLACEABLE, summary as editorial_summary
        summary["editorial"] = editorial_summary(state)
        if local and state["editorial"]["steps"]:
            latest = state["editorial"]["steps"][-1]
            if latest["turns"] and (latest["turns"][0]["status"] != "done"
                    or state["editorial"].get("reason") in REPLACEABLE):
                summary["editorial"]["attempt"] = latest["turns"][0]["attempt"]
        if "composition" in summary:
            summary["composition"]["audit"] = summary["editorial"]["status"]
    return summary


def study_status(ctx, plan):
    path = folder(ctx.home) / (identifier(plan["id"]) + ".json")
    if not path.exists():
        return None
    data = read_private(path)
    if data["domain"] == ctx.domain and data["revision"] == plan["revision"]:
        return data["summary"]


def live_status(home, commission=None, *, metrics=False, diagnose=False):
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
    if diagnose:
        from v1_study_diagnostics import diagnose as diagnostic
        return diagnostic(state)
    return measurements(state) if metrics else public_status(state, local=True)  # includes the separate review ledger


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
                and target["revision"] >= 0, "Invalid research budget or revision.")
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
        return ceiling(self.state) - len(self.state["turns"])

    def amend(self, reference, total):
        """One explicit, absolute owner amendment. Preserve the subject, base and every charge."""
        reference = identifier(reference)
        prior = self.state.get("budgetAmendments", [])
        for entry in prior:
            if entry["reference"] == reference:
                require(entry["authorizedTotal"] == total, "Authorization already used.", 409)
                return
        require(not self.state.get("brief"), "Use the parent batch reservation.", 409)
        require(type(total) is int and ceiling(self.state) < total <= 1000 and not self.state.get("plan")
                and self.state["phase"] == "held" and all(t["status"] in ("done", "failed")
                for t in self.state["turns"]), "Cannot amend this commission.", 409)
        self.authorize()
        self.save(blocked=None if self.state.get("blocked") == "capacity" else self.state.get("blocked"),
                  budgetAmendments=prior+[dict(reference=reference, authorizedTotal=total,
                    prior=ceiling(self.state), consumed=len(self.state["turns"]), recordedAt=int(time.time()))])

    def permits_research(self, stage, role):
        return (not self.state["turns"] and self.remaining() == 1
                and stage == "editorial-live-research" and role == "author")

    def turn(self, stage, role, prompt, schema, *, web=False, seconds=180, model="provider-default",
             effort="medium", usage=None, telemetry=None, invoke=None, documents=(), research=None):
        from v1_feedback import record
        native = invoke is None
        if native:
            from model_adapter import invoke
        turns = self.state["turns"]
        fingerprint = digest([stage, role, web, prompt, schema, model, effort])
        if hasattr(self, "authorize"):
            self.authorize()
        owner = getattr(self, "parent", self)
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
                    transport="live-search" if web else "collector" if events else "supplied",
                    started=int(time.time()), attempt="attempt-" + uuid4().hex[:24])
        if research is not None:
            require(not web and not documents and self.permits_research(stage, role),
                    "Dedicated research assignment required.", 409)
            from v1_agent_research import budgeted
            seconds = budgeted(owner, seconds)
            turn["transport"] = "agent-tools"
            if native:
                before_dispatch = getattr(research, "before_dispatch", None)

                def sent():
                    turn["sent"] = True
                    if before_dispatch is None:
                        self.save()
                    else:
                        before_dispatch()

                research.before_dispatch = sent
        turns.append(turn)
        self.save()
        start = time.monotonic()
        try:
            options = dict(usage=usage, telemetry=telemetry)
            if native:
                options["quota"] = turn.setdefault("quotaBefore", {})
            if web:
                options.update(web=True, searches=events)
            if research is not None:
                options.update(research=research)
            # Material opened live by OS for this turn. Its receipts are in the ledger, its prose is never stored.
            context = getattr(research, "supplement", "")
            guide = getattr(owner, "guide", "")
            if guide or (research is not None and getattr(owner, "deadline", None) is not None):
                context += f"\n{guide} This assignment has at most {seconds} seconds. Reuse opened evidence."
            reply = invoke(prompt + context, schema, model, effort, seconds, **options)
            require(usage.get("requests") == 1, "Unknown turn charge.", 409)
            if hasattr(research, "complete"):
                reply = research.complete(reply)
            signal = reply.get("signal", "none")
            if signal != "none":
                turn.update(category=signal, severity="warning")
            turn.update(status="done", reply=reply)
            if research is not None:
                turn["answerDigest"] = digest([reply, self.state.get("agentActions"), self.state.get("agentReads")])
            return reply, events
        except BaseException as error:
            from v1_study_diagnostics import failure
            turn.update(status="failed", category="provider", severity="error", failure=failure(error))
            if telemetry.get("dispatch_confirmed") is True:
                usage.setdefault("requests", 1)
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

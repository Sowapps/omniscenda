"""Route private acquisition work between three commissioned roles and the PHP service."""
import argparse
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid

from exchange import directory, encode, folders, publish, read, require
from storage_path import instance_path, storage_path

BIN = Path(__file__).resolve().parent
STEPS = {"submit": "author", "allow": "validator", "assess": "reviewer", "approve": "validator"}
SOURCE = {"source", "edition", "date", "locator", "text"}
RECORD = (SOURCE - {"text"}) | {"id", "relation", "title", "claim", "description", "quote"}


def strings(obj, fields):
    require(isinstance(obj, dict) and set(obj) == fields
            and all(isinstance(value, str) for value in obj.values()), "Invalid fields.")
    require(all(obj[key].strip() for key in fields - {"id", "relation"}), "Missing content.")


def catalogue(path):
    sources = read(path, 80000)
    require(isinstance(sources, list) and 1 <= len(sources) <= 32, "Select 1 to 32 sources.")
    seen = set()
    for source in sources:
        strings(source, SOURCE)
        require(datetime.date.fromisoformat(source["date"]).isoformat() == source["date"], "Invalid date.")
        identity = tuple(source[x] for x in ("source", "edition", "locator"))
        require(identity not in seen, "Ambiguous source locator.")
        seen.add(identity)
    return sources


def evidence(record, sources, offered=(), current=()):
    require(record["id"] == "", "Only new records are automated.")
    if record["relation"]:
        require(offered, "No related record was offered.")
        from links import check_link
        check_link(record, offered, current)
    require(any(all(record[k] == s[k] for k in SOURCE - {"text"})
                and record["quote"] in s["text"] for s in sources), "Evidence outside authorized sources.")


def check_answer(job, answer, current=()):
    require(isinstance(answer, dict) and answer.get("job") == job["job"], "Mismatched reply.")
    op = answer.get("op")
    if op == "decline":
        strings(answer, {"job", "op", "reason"})
        raise ValueError("Agent declined. Review the reply before any further work.")
    step = job["step"]
    require(op == step, "Operation outside assigned step.")
    if step == "submit":
        require(set(answer) == {"op", "job", "record"}, "Unexpected submission fields.")
        record = answer["record"]
        strings(record, RECORD)
        evidence(record, job["sources"], job.get("targets", []), current)
        return op, {"mission": job["mission"]["id"], "record": record}
    fields = {"job", "op", "reason"}
    if step == "assess":
        fields.add("verdict")
    strings(answer, fields)
    if step == "assess":
        require(answer["verdict"] in {"supported", "contradicted", "insufficient", "ambiguous"},
                "Unknown assessment verdict.")
    return op, {"id": job["proposal"]["id"], **{k: answer[k] for k in fields - {"job", "op"}}}


def status(value, step="", reason=""):
    return {"status": value, "step": step, "reason": reason}


def digest(value):
    return hashlib.sha256(encode(value)).hexdigest()


class Dispatch:
    def __init__(self, home, roster, sources, limit, collection=None):
        self.home = directory(instance_path(home))
        directory(home/"keys")
        directory(home/"data")
        self.root = directory(home/"dispatch", True)
        self.sources = sources
        self.collection = collection
        self.limit = limit
        require(set(roster) == set(STEPS.values()), "Three distinct roles required.")
        self.clients = {role: directory(Path(path)) for role, path in roster.items()}
        for role, path in self.clients.items():
            for other in [home, *(p for k, p in self.clients.items() if k != role)]:
                require(not path.is_relative_to(other) and not other.is_relative_to(path),
                        "Non-overlapping workspaces required.")
        self.mail = {role: folders(path) for role, path in self.clients.items()}

    def call(self, role, op="list", fields=None):
        key = self.home/"keys"/(role + ".key")
        result = subprocess.run(["php", str(BIN/"private.php"), "call", op, str(key)],
                                input=encode(fields or {}), capture_output=True, timeout=8,
                                env={**os.environ, "OS_PRIVATE_HOME": str(self.home)})
        require(result.returncode == 0, "Service refused the request. Check grants, evidence and version.")
        response = json.loads(result.stdout)
        if op == "list":
            require(response["actor"] == {"role": role, "id": role}, "Role mismatch.")
        return response

    def bindings(self):
        # Keep grant fingerprints private. Rotation retires all outstanding job identifiers.
        ids = {}
        for role, path in self.clients.items():
            key = self.home/"keys"/(role + ".key")
            require(key.is_file() and not key.is_symlink() and key.stat().st_size == 64,
                    "Missing delegated credential.")
            ids[role] = [str(path), hashlib.sha256(key.read_bytes()).hexdigest()]
        return digest(ids)

    def retire(self, state):
        if "job" not in state:
            return
        job = state["job"]
        for inbox, _ in self.mail.values():
            if (inbox/(job + ".json")).is_file():
                publish(inbox/(".retired-" + job), {"job": job})

    def readiness(self, active):
        # A terminal or a pending job alone does not establish recent activity.
        report = {"dispatcher": active}
        for role, (_, outbox) in self.mail.items():
            path = directory(outbox) / ".activity"
            report[role] = (active and not path.is_symlink() and path.is_file()
                            and 0 <= time.time() - path.stat().st_mtime < 45)
        publish(self.root / "readiness.json", report, replace=True)

    def stopped(self, reason):
        file = self.root/"status.json"
        report = read(file) if file.exists() else {}
        for mid, row in report.items():
            if row["status"] in ("waiting", "running"):
                report[mid] = status("blocked", row["step"], reason)
        # A first-start failure can occur before any grant can list the missions.
        report["_stop"] = status("blocked", reason=reason)
        publish(file, report, replace=True)
        for path in self.root.glob("M*.json"):
            state = read(path)
            if "sending" not in state and "epoch" in state:
                self.retire(state)
                del state["epoch"]
                publish(path, state, replace=True)

    def advance(self, view, mission, binding):
        mid = mission["id"]
        require(re.fullmatch(r"M[1-9][0-9]*", mid), "Invalid mission identifier.")
        file = self.root/(mid + ".json")
        if mission["status"] != "open":
            if file.exists():
                self.retire(read(file))
            return status("paused" if mission["status"] == "paused" else "closed")
        rows = [p for p in view["queue"] if p["mission"] == mid]
        proposal = rows[0] if rows else None
        if not file.exists():
            if rows:
                return status("closed", reason="Existing proposals remain under manual control.")
            if len(list(self.root.glob("M*.json"))) >= self.limit:
                return status("blocked", reason="Instance mission budget reached.")
            initial = {"receipts": [], "topic": mission["topic"], "catalogue": digest(self.sources)}
            if self.collection:
                from links import targets
                initial["targets"] = targets(view["records"])
            publish(file, initial)
        state = read(file)
        require(state["topic"] == mission["topic"] and state["catalogue"] == digest(self.sources),
                "Mission or authorized sources changed.")
        if "blocked" in state:
            return status("blocked", reason=state["blocked"])

        # A committed effect and a missing local receipt are reconciled via the same request ID.
        if "sending" in state:
            return self.send(file, state, binding)
        sources = self.sources
        if self.collection:
            from sources import select_sources
            sources = select_sources(mission["topic"], self.sources)
            require(sources, "No matching passage in the authorized collection.")
            require("targets" in state, "This mission used another source mode.")
        else:
            require("targets" not in state, "This mission requires the approved collection.")
        receipts = state["receipts"]
        if receipts:
            pid = receipts[0]["id"]
            require(proposal and proposal["id"] == pid, "Original proposal unavailable.")
            if len(rows) != 1 or proposal["status"] != "pending":
                self.retire(state)
                if len(rows) == 1 and proposal["status"] == "approved":
                    return status("complete")
                return status("closed", reason="Review the decision history.")
            events = [e for e in view["history"] if e["id"] == pid]
            require([e["version"] for e in events] == [r["version"] for r in receipts],
                    "An external decision requires manual review.")
            record = {**proposal["record"], "id": ""}
            evidence(record, sources, state.get("targets", []), view["records"])
        else:
            require(not rows, "An external submission exists.")
        require(len(receipts) < len(STEPS), "Review incomplete.")
        step = list(STEPS)[len(receipts)]
        if step == "approve" and (proposal.get("assessment") or {}).get("verdict") != "supported":
            return status("blocked", "assess", "A supported assessment is required. Review the evidence.")
        role = STEPS[step]
        controls = [e["version"] for e in view["history"] if e["id"] == mid]
        epoch = digest([controls, binding, step, proposal])
        if state.get("epoch") != epoch:
            self.retire(state)
            state.update(epoch=epoch, job=str(uuid.uuid4()))
            publish(file, state, replace=True)
        job = {"job": state["job"], "role": role, "step": step,
               "mission": {"id": mid, "topic": mission["topic"]},
               "sources": sources, "proposal": proposal}
        if self.collection:
            job["targets"] = state["targets"]
        inbox, outbox = self.mail[role]
        directory(outbox)
        name = job["job"] + ".json"
        publish(inbox/name, job)
        if not (outbox/name).exists():
            return status("waiting", step)
        try:
            op, fields = check_answer(job, read(outbox/name, 150000), view["records"])
        except (ValueError, KeyError, TypeError, RecursionError):
            state["blocked"] = "Invalid or declined reply. Review the original evidence."
            publish(file, state, replace=True)
            return status("blocked", step, state["blocked"])
        fields.update(version=view["version"], requestId=str(uuid.uuid4()))
        state["sending"] = {"role": role, "binding": binding, "op": op, "fields": fields}
        publish(file, state, replace=True)
        return self.send(file, state, binding)

    def send(self, file, state, binding):
        request = state["sending"]
        require(request["binding"] == binding == self.bindings(), "Grants changed during dispatch.")
        result = self.call(request["role"], request["op"], request["fields"])
        state["receipts"].append(result)
        del state["sending"]
        publish(file, state, replace=True)
        if result["status"] == "approved":
            return status("complete")
        return status("running", request["op"])

    def tick(self):
        # Validate all identities before exposing even a request to an agent.
        if self.collection:
            from sources import load_collection
            require(load_collection(self.collection) == self.sources, "Collection changed during dispatch.")
        for role in ("author", "reviewer"):
            self.call(role)
        snapshot = self.call("validator")
        binding = self.bindings()
        report = {}
        for mission in snapshot["missions"]:
            try:
                view = self.call("author")
                current = next(m for m in view["missions"] if m["id"] == mission["id"])
                result = self.advance(view, current, binding)
            except ValueError as exc:
                path = self.root/(mission["id"] + ".json")
                if path.exists():
                    self.retire(read(path))
                result = status("blocked", reason=str(exc))
            report[mission["id"]] = result
        publish(self.root/"status.json", report, replace=True)
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--roster", type=Path, required=True)
    material = parser.add_mutually_exclusive_group(required=True)
    material.add_argument("--sources", type=Path)
    material.add_argument("--collection", type=Path)
    parser.add_argument("--limit", type=int, default=1, help="Total automated missions in this instance")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--once", action="store_true")
    mode.add_argument("--seconds", type=int)
    args = parser.parse_args()
    require(1 <= args.limit <= 20, "Mission limit must be between 1 and 20.")
    require(args.once or 1 <= args.seconds <= 3600, "Use a bounded time window.")
    os.umask(0o077)
    home = instance_path(os.environ.get("OS_PRIVATE_HOME"))
    if args.collection:
        from sources import load_collection
        sources = load_collection(storage_path(args.collection, relative=True))
        pinned = home / "team/catalogue.json"
        if pinned.exists():
            require(read(pinned) == sources, "Changed collection. Review the original sources.")
    else:
        sources = catalogue(args.sources)
    runner = Dispatch(home, read(args.roster), sources, args.limit, args.collection)
    lock = os.open(runner.root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        deadline = time.monotonic() + (args.seconds or 0)
        previous = None
        try:
            while True:
                report = runner.tick()
                if args.seconds:
                    runner.readiness(True)
                if report != previous:
                    print(encode(report).decode(), flush=True)
                    previous = report
                if args.once:
                    return
                if time.monotonic() >= deadline:
                    runner.stopped("Dispatch window ended.")
                    return
                time.sleep(min(2, max(0, deadline - time.monotonic())))
        except (KeyboardInterrupt, OSError, ValueError, TypeError, KeyError, RecursionError, subprocess.TimeoutExpired):
            runner.stopped("Dispatch stopped. Check role grants and service availability.")
            raise
    finally:
        if args.seconds:
            runner.readiness(False)
        os.close(lock)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError, RecursionError, subprocess.TimeoutExpired) as error:
        print("Dispatch stopped:", str(error) if type(error) is ValueError else type(error).__name__,
              file=sys.stderr)
        sys.exit(1)

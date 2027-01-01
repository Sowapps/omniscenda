"""Read the service's authorized queue projection and local study receipts. No writes or model dispatch."""
from collections import Counter
import os
from pathlib import Path
import time

import host_room
from study_run import REASONS, interrupted_check
from v1_titles import VERIFY_CATALOGUE, existing_title, duplicate_reason
from title_acquisition import MINUTES, TOKENS, plain, sense_path, study_of, title_id
from v1_core import Problem, identifier
from v1_investigation import measurements, read_private, study_path
from v1_study_diagnostics import failure_code, live_summary


def partial_stages(folder):
    """A later measured retry does not remove a prior unmeasured dispatch."""
    missing = []
    for name in ("outline", "outline-review", "delivery-usage"):
        path = folder / (name + ".json")
        if path.is_file():
            saved = read_private(path)
            if saved.get("unmeasured") or saved.get("counted", 0) > saved.get("tokens", 0):
                missing.append(name)
    return missing


def observation(place, row, *, verify=False):
    root = place / "studies"
    subject = title_id(row["title"])
    folder = root / subject
    selection = sense_path(folder, row.get("meaning"))
    placement = 0
    revision = 0
    if row.get("complete"):
        subject = "complete-" + identifier(row["id"])
        folder = root / subject
    elif selection.exists() and not (folder / "place").exists():
        sense = read_private(selection)
        placement = sense.get("tokens", 0)
        subject = study_of(sense)
        folder = root / subject
    if not (folder / "state.json").exists():
        return {}
    stored = read_private(folder / "state.json")
    outline = folder / "outline.json"
    spent = placement + (read_private(outline).get("tokens", 0) if outline.exists() else 0)
    attempts = []
    missing = absent = 0
    verified = {}
    for path in stored["homes"]:
        home = Path(path)
        if home.resolve().parent != (folder if row.get("complete") else place).resolve() or not home.name.startswith("revise-"):
            raise ValueError("unrecognized study location")
        if row.get("complete"):
            revision = int(home.name.rsplit("-", 2)[1][1:])
        study_file = study_path(home, "general", dict(id=subject, revision=revision))
        if not study_file.is_file():
            attempts.append(dict(stage="preparing"))
            absent += 1
            continue
        state = read_private(study_file)
        ledger = state.get("editorial", {})
        if verify:
            samples = measurements(state)["observations"]
            missing += sum(type(item["total"]) is not int or item["total"] <= 0 for item in samples)
            if not (row.get("status") == "delivered" and ledger.get("status") == "completed"
                    and ledger.get("article") == row.get("article")):
                continue
            from v1_editorial import approvals, manuscript
            decisions = approvals(state, manuscript(state))
            verified = dict(revision=ledger["approvedRevision"], reviewer=decisions["reviewer"]["approve"],
                        validator=decisions["validator"]["approve"], deliveryAttempt=stored.get("deliveryAttempt") or None,
                        acquisitionSeconds=stored.get("acquisitionSeconds"), deliverySeconds=stored.get("deliverySeconds"))
            continue
        turns = state["turns"] + [t for group in ("retired", "steps") for step in ledger.get(group, []) for t in step["turns"]]
        last = max(turns, key=lambda t:t.get("started", 0), default={})
        completed = sorted((t for t in turns if t.get("status") == "done"), key=lambda t:t.get("started", 0))
        observed = measurements(state)
        account = observed["totals"]["total"]
        spent += account["observed"] or 0
        live = live_summary(state) if state["turns"] else {}
        cause = failure_code(last.get("failure"))
        attempts.append(dict(stage=state.get("phase"), completed=completed[-1]["role"] if completed else None,
                             role=last.get("role"), status=last.get("status"), failure=cause if last.get("status") == "failed" else None,
                             draft=bool(state["turns"] and state["turns"][0]["status"] == "done"),
                             actions=live.get("toolCalls"), opened=live.get("opened"),
                             warning=state.get("allowanceWarning"),
                             metrics=observed["totals"], stop={key:value for key, value in state.get("allowanceStop", {}).items()
                                                                 if key in ("remaining", "estimated", "roles", "minimum") and type(value) is int}))
    if verify:
        return dict(verified, missingTurns=missing, unavailableAttempts=absent,
                    partialStages=partial_stages(folder)) if verified else {}
    return dict(attempts=attempts, observedStudyTokens=spent, delivered=bool(stored.get("delivered")),
                acquisitionSeconds=stored.get("acquisitionSeconds"), deliverySeconds=stored.get("deliverySeconds"))


def explain(row, details, now):
    status = row["status"]
    started = row.get("started")
    end = now if status == "running" else row.get("updated")
    elapsed = max(0, end - started) if started and end else row.get("seconds")
    reason = row.get("reason") or ""
    cause = next((key for key, value in REASONS.items() if reason == value or
                  key in ("time-limit", "token-limit") and reason.startswith((value + " before ", value + " during "))), None)
    check, code = interrupted_check(reason)
    if check:
        cause = code if code != "unclassified" else "check-interrupted"
    if reason in ("publication receipt unresolved", "study mandate renewal required"):
        cause = "publication-uncertain" if reason.startswith("publication") else "renewal-required"
    prefix, end_mark = "the first draft was interrupted (", ")"
    if reason == "the first draft was interrupted (rate limit)":
        cause = "rate-limit"
    elif reason.startswith(prefix) and reason.endswith(end_mark + ". Inspect the receipt before resuming"):
        cause = failure_code(reason[len(prefix):reason.index(end_mark)])
    elif reason.startswith(prefix) and reason.endswith(end_mark):
        cause = failure_code(reason[len(prefix):-1])
    duplicate = duplicate_reason(row) if status in ("refused", "queued", "running") else None
    existing = existing_title(duplicate) if duplicate else None
    if existing:
        cause, action = "already-published", "read-existing-knowledge"
    elif duplicate == VERIFY_CATALOGUE:
        cause, action = "possible-duplicate", "check-catalogue"
    elif duplicate:
        cause, action = "already-published", "check-catalogue"
    elif status == "stopped":
        cause, action = "operator-stop", "do-not-restart"
    elif status == "delivered":
        cause, action = None, "verify-transfer"
    elif status in ("running", "choice") or status == "queued" and not row.get("reason"):
        cause = None
        action = {"running":"monitor", "queued":"wait", "choice":"resolve-sense"}[status]
    elif status == "queued":
        cause = cause or "unclassified"
        action = "wait-for-scheduled-retry"
    elif cause in ("publication-uncertain", "renewal-required"):
        action = "inspect-interruption"
    elif cause in ("time-limit", "token-limit", "insufficient-headroom"):
        action = "resume-preserved-work-within-authority"
    elif cause in ("no-progress", "validation-refused"):
        action = "return-objections-to-author"
    else:
        cause = cause or "unclassified"
        action = "inspect-interruption" if cause == "unclassified" else "check-provider-before-resuming"
    return dict(id=row["id"], title=row["title"], status=status, cause=cause, check=check, existing=existing, next=action, started=started,
                elapsed=elapsed, tokens=row.get("tokens"), **details)


def report(place, data, selection=(), now=None):
    rows = data["items"]
    now = int(time.time()) if now is None else now
    wanted = {plain(name) for name in selection}
    found, result, visited = set(), [], set()
    for row in sorted(rows, key=lambda x:x.get("started") or x["at"], reverse=True):
        title = plain(row["title"])
        keys = {title, plain(row["id"])}
        earlier = title in visited
        visited.add(title)
        if earlier and plain(row["id"]) not in wanted:
            continue
        if wanted and not keys & wanted or not wanted and row["status"] in ("delivered", "queued") and not row.get("reason"):
            continue
        found.update(keys & wanted)
        try:
            inspect = row["status"] != "choice" and (row["status"] != "queued" or row.get("reason"))
            details = observation(place, row) if not earlier and inspect else {}
            if details:
                details["receiptScope"] = "subject-history"
        except (Problem, OSError, ValueError, TypeError, KeyError, IndexError):
            details = dict(receipt="unavailable")
        result.append(explain(row, details, now))
    count = Counter(row["status"] for row in rows)
    return dict(window=count, missing=sorted(wanted-found), rows=result,
                diskWait10=host_room.waiting(), load1=os.getloadavg()[0],
                admission=host_room.refusal(count["running"]), service=data["service"]["running"],
                defaults=dict(acquisitionSeconds=MINUTES*60, tokens=TOKENS))

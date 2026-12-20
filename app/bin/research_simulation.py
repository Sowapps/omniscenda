"""Preview the next local worker pass from a founder research snapshot."""

from math import isfinite


def _is_timestamp(value):
    return type(value) is int or (type(value) is float and isfinite(value))


def _queue_order(run):
    order = run.get("queueOrder")
    return (0, order) if type(order) is int else (1, 0)


def _duplicate_key(run):
    # Research::start compares the exact topic and the prior run ID.
    return run["topic"], run.get("previous")


def _exclusion(run, now, mode, held_ids):
    if run.get("protected") is True and not run.get("previous"):
        return "human_protected"
    if run.get("held") is True or run.get("previous") in held_ids:
        return "held"
    if run["status"] == "paused":
        return "operator_paused"
    if run["status"] == "blocked":
        return "operator_reconciliation_required"
    if run["status"] != "queued":
        return "not_queued"
    deadline = run.get("deadline")
    if not _is_timestamp(deadline):
        return "deadline_unknown"
    if deadline <= now:
        return "deadline_expired"
    if mode and run.get("mode") and run["mode"] != mode:
        return "worker_mode_mismatch"
    return None


def simulate(data, *, now, slots):
    """Return JSON-ready dispositions for the runs visible in ``data``.

    ``now`` and deadlines use Unix seconds. ``slots`` is the caller's slot
    allowance (0–4 or None). It carries no estimate of provider usage or cost.
    An absent worker grant is unknown. A running row occupies the sole local
    worker because the snapshot omits leases. Only one new step can be eligible.

    Explicit lower queue orders come first. Ties and unnumbered runs follow the
    reverse of the founder list, which approximates insertion order when the
    actual job position is missing. The preview cannot verify live permissions.
    """
    if not _is_timestamp(now):
        raise ValueError("now must be a finite Unix timestamp")
    if slots is not None and (type(slots) is not int or not 0 <= slots <= 4):
        raise ValueError("slots must be an integer from 0 to 4 or None")

    runs = sorted(reversed(data["runs"]), key=_queue_order)
    grant = data.get("grantAvailable")
    if type(grant) is not bool:
        grant = None
    mode = (data.get("config") or {}).get("mode")
    state = {"eligible": [], "waiting": [], "excluded": [], "duplicates": []}
    active_ids = [run["id"] for run in runs if run["status"] == "running"]
    held_ids = {run["id"] for run in runs if run.get("held") is True}

    # A running, blocked or protected outstanding case takes precedence over
    # queued copies. A copy must not bypass a protection or a manual retry.
    owners = {}
    for run in runs:
        status = run["status"]
        if status in {"running", "blocked", "paused"} or (
            status == "queued" and (run.get("protected") is True or run.get("held") is True)
        ):
            owners.setdefault(_duplicate_key(run), run["id"])

    quota_status = {None: "unknown", 0: "insufficient"}.get(slots, "available")
    for run in runs:
        run_id = run["id"]
        status = run["status"]
        order = run.get("queueOrder")
        deadline = run.get("deadline")
        row = {
            "id": run_id,
            "status": status,
            "step": run.get("step"),
            "queueOrder": order if type(order) is int else None,
            "deadline": deadline if _is_timestamp(deadline) else None,
        }
        if status == "running":
            state["waiting"].append(dict(row, reasons=["already_running"]))
            continue
        if status == "duplicate":
            state["duplicates"].append(dict(row, reasons=["recorded_duplicate"]))
            continue
        exclusion = _exclusion(run, now, mode, held_ids)
        if exclusion:
            state["excluded"].append(dict(row, reasons=[exclusion]))
            continue

        owner = owners.setdefault(_duplicate_key(run), run_id)
        if owner != run_id:
            state["duplicates"].append(dict(row, reasons=["duplicate_outstanding_run"], duplicateOf=owner))
            continue
        step_grant = run.get("grantAvailable", grant)
        if grant is False or step_grant is False:
            state["excluded"].append(dict(row, reasons=["worker_grant_unavailable"]))
            continue
        reasons = []
        if step_grant is not True:
            reasons.append("worker_grant_unknown")
        if quota_status != "available":
            reasons.append("quota_" + quota_status)
        if active_ids:
            reasons.append("worker_busy")
        elif state["eligible"]:
            reasons.append("single_worker_limit")
        if reasons:
            state["waiting"].append(dict(row, reasons=reasons))
        else:
            state["eligible"].append(dict(row, reasons=["next_worker_step"]))

    return {
        "now": now,
        "worker": {"limit": 1, "running": active_ids, "grantAvailable": grant},
        "quota": {"status": quota_status, "availableSlots": slots},
        **state,
    }

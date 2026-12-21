"""Pure V1 research priority, capacity and recovery decisions over JSON records."""

from copy import deepcopy


_TIERS = ("rights_review", "recheck", "new")
_OPEN = {"pending", "running", "reconcile"}


def default_policy():
    """Return independent, versioned scoring and allocation defaults."""
    return {
        "version": "v1-priority/1",
        "weights": {"benefit": 1, "completeness": 1, "demand": 1, "preservation": 1},
        "shares": {
            "benefit": 30, "completeness": 25, "requests": 15,
            "preservation": 10, "corrections": 10, "exploration": 10,
        },
        "recheckAfter": 86400,
    }


def _integer(value, name, minimum=0, maximum=None):
    if (type(value) is not int or value < minimum
            or (maximum is not None and value > maximum)):
        raise ValueError(f"Invalid {name}.")
    return value


def _text(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing or invalid {name}.")
    return value


def _policy(policy):
    _text(policy["version"], "policy version")
    _integer(policy["recheckAfter"], "recheck interval", 1)
    weights = policy["weights"]
    shares = policy["shares"]
    for row, name in ((weights, "weight"), (shares, "share")):
        for key, value in row.items():
            _text(key, f"{name} name")
            _integer(value, name)
    if not any(weights.values()) or sum(shares.values()) != 100:
        raise ValueError("A policy needs positive total weight and shares totaling 100.")


def _constraints(record, now):
    reasons = [
        key for key in ("held", "withdrawn", "paused", "protected")
        if record.get(key) is True
    ]
    if record.get("status") in {"paused", "blocked", "stopped", "withdrawn", "running", "cancelled"}:
        reasons.append(f"status_{record['status']}")
    if (record.get("humanDecision") or {}).get("blocksResearch") is True:
        reasons.append("human_decision")
    if "grantAvailable" in record and record["grantAvailable"] is not True:
        reasons.append("grant_unavailable_or_unknown")
    for field in ("deadline", "authorityExpiresAt"):
        if field in record:
            cutoff = record[field]
            if cutoff is None:
                reasons.append(f"{field}_unknown")
            elif _integer(cutoff, field) <= now:
                reasons.append(f"{field}_expired")
    return reasons


def _priority(target, policy, now):
    history = target.get("priorityHistory", [])
    assessment = history[-1] if history else {}
    scores = assessment.get("scores", {})
    dimensions = {
        name: {"score": scores.get(name), "weight": weight}
        for name, weight in sorted(policy["weights"].items())
    }
    known = [row for row in dimensions.values() if row["score"] is not None]
    total_weight = sum(row["weight"] for row in known)
    weighted_sum = sum(row["score"] * row["weight"] for row in known)
    score = (2 * weighted_sum + total_weight) // (2 * total_weight) if total_weight else None

    # A revocation or expiry never restores an older override.
    override = next((entry["override"] for entry in reversed(history) if "override" in entry), None)
    expiry = override.get("expiresAt") if override else None
    active = override is not None and (expiry is None or now < expiry)
    human_priority = (target.get("humanDecision") or {}).get("priority")
    effective = score
    basis = "weighted_scores"
    if active:
        effective, basis = override["priority"], "override"
    if human_priority is not None:
        effective = _integer(human_priority, "human decision priority", 0, 100)
        basis = "human_decision"

    next_times = [
        value for value in (target.get("dueAt"), target.get("deadline"),
                            target.get("authorityExpiresAt"), expiry if active else None)
        if value is not None and value > now
    ]
    if "nextEvaluationAt" in assessment:
        next_times.append(max(now, assessment["nextEvaluationAt"]))
    if not next_times:
        next_times.append(now + policy["recheckAfter"])
    return {
        "effectivePriority": effective, "basis": basis, "calculatedPriority": score,
        "policy": policy["version"], "assessmentId": assessment.get("id"),
        "assessmentPolicy": assessment.get("policy"), "guideRevision": assessment.get("guideRevision"),
        "rationale": assessment.get("rationale"), "confidence": assessment.get("confidence"),
        "dimensions": dimensions, "weightedSum": weighted_sum, "knownWeight": total_weight,
        "override": deepcopy(override), "overrideActive": active,
        "humanDecision": deepcopy(target.get("humanDecision")),
        "constraints": _constraints(target, now), "nextEvaluationAt": min(next_times),
    }


def effective_priority(target, policy, *, now):
    """Explain a target's score and current safeguards without rewriting history."""
    _integer(now, "clock")
    _policy(policy)
    return _priority(target, policy, now)


def prioritize(target, assessment, policy, *, now, actor):
    """Append a scoped assessment and return the current priority explanation."""
    _integer(now, "clock")
    _policy(policy)
    _text(target["id"], "target ID")
    _text(actor["id"], "actor ID")
    if not isinstance(actor["scopes"], list) or "target:prioritize" not in actor["scopes"]:
        raise ValueError("Priority assessment requires target:prioritize.")
    _text(assessment["id"], "assessment ID")
    if "override" in assessment and (
        actor.get("kind") != "human" or "target:override" not in actor["scopes"]
    ):
        raise ValueError("Priority overrides require a scoped human actor.")

    updated = deepcopy(target)
    history = updated.setdefault("priorityHistory", [])
    for entry in history:
        if entry["id"] == assessment["id"]:
            if (entry["submitted"] != assessment or entry["actor"] != actor["id"]
                    or entry["policySnapshot"] != policy):
                raise ValueError("Conflicting assessment ID.")
            return {"target": updated, **_priority(updated, policy, now)}

    if assessment["revision"] != target["revision"] or assessment["policy"] != policy["version"]:
        raise ValueError("Stale target revision or different priority policy.")
    for field in ("rationale", "guideRevision"):
        _text(assessment[field], field)
    confidence = assessment["confidence"]
    if confidence is not None:
        _integer(confidence, "confidence", 0, 100)
    scores = assessment["scores"]
    if not isinstance(scores, dict) or scores.keys() - policy["weights"].keys():
        raise ValueError("Unknown or invalid score dimension.")
    for value in scores.values():
        if value is not None:
            _integer(value, "score", 0, 100)
    for field in ("text", "locale", "intendedUse"):
        if field in assessment:
            _text(assessment[field], field)
    if "context" in assessment and not isinstance(assessment["context"], dict):
        raise ValueError("Context must be a JSON object.")
    reevaluate = _integer(assessment.get("nextEvaluationAt", now + policy["recheckAfter"]),
                          "next evaluation", now)
    override = assessment.get("override")
    if override is not None:
        _integer(override["priority"], "override priority", 0, 100)
        _text(override["reason"], "override reason")
        if override.get("expiresAt") is not None:
            _integer(override["expiresAt"], "override expiry", now + 1)

    entry = deepcopy(assessment)
    entry.update(actor=actor["id"], actorKind=actor.get("kind"), at=now,
                 nextEvaluationAt=reevaluate, submitted=deepcopy(assessment),
                 policySnapshot=deepcopy(policy))
    history.append(entry)
    return {"target": updated, **_priority(updated, policy, now)}


def _window(window):
    for field in ("id", "provider", "unit"):
        _text(window[field], field)
    start = _integer(window["startsAt"], "window start")
    _integer(window["endsAt"], "window end", start + 1)
    if window["amount"] is not None:
        _integer(window["amount"], "window amount")
    if window.get("scope") is not None:
        _text(window["scope"], "capacity scope")
    for field in ("observedUntil", "refreshAt"):
        if window.get(field) is not None:
            _integer(window[field], field)


def _expired(row, now):
    return row["status"] in _OPEN and row["expiresAt"] <= now


def _charge(row):
    if row["status"] in _OPEN:
        return row["amount"]
    if row["status"] == "settled":
        return row["actual"]
    raise ValueError("Unrecognized reservation state.")


def _pool(record):
    return record["provider"], record["unit"], record.get("scope")


def _capacity(window, reservations, now):
    rows = [row for row in reservations if row["windowId"] == window["id"]]
    if any(_pool(row) != _pool(window) for row in rows):
        raise ValueError("Capacity window identity changed.")
    reserved = sum(_charge(row) for row in rows if row["status"] in _OPEN)
    committed = sum(_charge(row) for row in rows if row["status"] not in _OPEN)
    # Uncertain usage can carry into a successor window in the same budget pool.
    reconcile = sorted(
        row["attemptId"] for row in reservations
        if _pool(row) == _pool(window)
        and (row["status"] == "reconcile" or _expired(row, now))
    )
    amount = window["amount"]
    if window.get("observedUntil") is not None and now >= window["observedUntil"]:
        amount = None
    balance = None if amount is None else amount - reserved - committed
    if not window["startsAt"] <= now < window["endsAt"]:
        status = "outside_window"
    elif reconcile:
        status = "reconciliation_required"
    elif amount is None:
        status = "capacity_unknown"
    elif balance < 0:
        status = "capacity_overrun"
    else:
        status = "available"
    return {
        "windowId": window["id"], "provider": window["provider"], "unit": window["unit"],
        "scope": window.get("scope"),
        "status": status, "amount": amount, "reserved": reserved, "committed": committed,
        "available": None if status != "available" else balance,
        "overrun": max(0, -balance) if balance is not None else None,
        "reconciliation": reconcile, "refreshAt": window.get("refreshAt"),
    }


def _unique(rows, key):
    index = {}
    for row in rows:
        identity = _text(row[key], key)
        if identity in index:
            raise ValueError(f"Duplicate {key}.")
        index[identity] = row
    return index


def show_capacity(window, reservations, *, now):
    """Return gross capacity and observed commitments for the window."""
    _integer(now, "clock")
    _window(window)
    _unique(reservations, "attemptId")
    return _capacity(window, reservations, now)


def _plan_reasons(plan, policy, now):
    reasons = _constraints(plan, now)
    if plan["status"] != "active" or plan.get("approved") is not True:
        reasons.append("plan_not_approved_active")
    if plan.get("grantAvailable") is not True:
        reasons.append("plan_grant_unavailable_or_unknown")
    if plan.get("policy", policy["version"]) != policy["version"]:
        reasons.append("policy_mismatch")
    return reasons


def _target_reasons(target, now):
    reasons = _constraints(target, now)
    if target.get("status", "queued") != "queued":
        reasons.append("target_not_queued")
    if _integer(target["dueAt"], "target due date") > now:
        reasons.append("not_due")
    if target["tier"] not in _TIERS:
        raise ValueError("Unknown scheduling tier.")
    if target["estimatedCost"] is None:
        reasons.append("cost_unknown")
    else:
        _integer(target["estimatedCost"], "estimated cost")
    return reasons


def _classes(target, policy):
    classes = sorted(set(target["classes"]))
    if not classes or any(name not in policy["shares"] for name in classes):
        raise ValueError("Target paying classes must be present in policy.")
    return classes


def _plan_balance(plan, window, reservations):
    limit = plan["budgets"].get(window["id"])
    if limit is None:
        return None
    _integer(limit, "plan budget")
    used = sum(_charge(row) for row in reservations
               if row["planId"] == plan["id"] and row["windowId"] == window["id"])
    return limit - used


def _target_charged(target, rows):
    return any(row["targetId"] == target["id"] and (
        row["status"] in _OPEN or row["targetRevision"] == target["revision"]
    ) for row in rows)


def _funding_reasons(target, window, view, balance):
    reasons = []
    cost = target["estimatedCost"]
    if "windowIds" in target and window["id"] not in target["windowIds"]:
        reasons.append("incompatible_window")
    if target.get("unit", window["unit"]) != window["unit"]:
        reasons.append("incompatible_unit")
    if view["status"] != "available":
        reasons.append(view["status"])
    elif cost is not None and cost > view["available"]:
        reasons.append("insufficient_capacity")
    if balance is None:
        reasons.append("plan_budget_unknown")
    elif cost is not None and cost > balance:
        reasons.append("insufficient_plan_budget")
    return reasons


def reserve_capacity(window, reservations, command, *, plan, target, policy, now):
    """Create one idempotent reservation and its pending intent in a copied ledger."""
    _integer(now, "clock")
    _window(window)
    _policy(policy)
    attempts = _unique(reservations, "attemptId")
    attempt_id = _text(command["attemptId"], "attempt ID")
    intent = {
        "attemptId": attempt_id, "planId": plan["id"], "planRevision": command["planRevision"],
        "targetId": target["id"], "targetRevision": command["targetRevision"],
        "windowId": window["id"], "provider": window["provider"], "unit": window["unit"],
        "scope": window.get("scope"),
        "payingClass": command["payingClass"], "expiresAt": command["expiresAt"],
        "policy": policy["version"],
    }
    if attempt_id in attempts:
        row = attempts[attempt_id]
        if intent != row["intent"]:
            raise ValueError("Conflicting reservation attempt ID.")
        return {"status": "replayed", "reservations": deepcopy(reservations),
                "reservation": deepcopy(row)}

    if plan["revision"] != intent["planRevision"] or target["revision"] != intent["targetRevision"]:
        raise ValueError("Stale plan or target revision.")
    expiry = _integer(intent["expiresAt"], "reservation expiry")
    if intent["payingClass"] not in _classes(target, policy):
        raise ValueError("Paying class is ineligible for target.")
    reasons = _plan_reasons(plan, policy, now) + _target_reasons(target, now)
    cutoff = min(value for value in (
        window["endsAt"], window.get("observedUntil"), plan.get("deadline"),
        plan.get("authorityExpiresAt"), target.get("deadline"), target.get("authorityExpiresAt"),
    ) if value is not None)
    if not now < expiry <= cutoff:
        reasons.append("reservation_expiry_outside_authority")
    if _target_charged(target, reservations):
        reasons.append("target_already_reserved_or_accounted")
    capacity = _capacity(window, reservations, now)
    balance = _plan_balance(plan, window, reservations)
    reasons.extend(_funding_reasons(target, window, capacity, balance))
    if reasons:
        return {"status": "blocked", "reasons": list(dict.fromkeys(reasons)),
                "reservations": deepcopy(reservations), "reservation": None}

    priority = _priority(target, policy, now)
    row = {
        **intent, "intent": deepcopy(intent), "status": "pending", "createdAt": now,
        "amount": target["estimatedCost"], "actual": None, "releases": [],
        "creditedProgrammes": sorted(set(target.get("programmes", [])) | {plan["id"]}),
        "effectivePriority": priority["effectivePriority"], "priorityBasis": priority["basis"],
        "assessmentId": priority["assessmentId"], "nextEvaluationAt": priority["nextEvaluationAt"],
    }
    return {"status": "reserved", "reservations": deepcopy(reservations) + [deepcopy(row)],
            "reservation": row}


def release_capacity(reservations, command, *, now):
    """Reconcile a known receipt, or retain the hold when actual use is unknown."""
    _integer(now, "clock")
    result = deepcopy(reservations)
    attempts = _unique(result, "attemptId")
    row = attempts[command["attemptId"]]
    receipt_id = _text(command["receiptId"], "receipt ID")
    actual = command["actual"]
    if actual is not None:
        _integer(actual, "actual consumption")
    observation = {"receiptId": receipt_id, "actual": actual,
                   "reason": _text(command["reason"], "release reason")}
    receipts = row.setdefault("releases", [])
    for saved in receipts:
        if saved["receiptId"] == receipt_id:
            if observation != {key: saved[key] for key in observation}:
                raise ValueError("Conflicting release receipt ID.")
            return {"status": "replayed", "reservations": result,
                    "reservation": deepcopy(row), "receipt": deepcopy(saved)}
    if row["status"] not in _OPEN:
        raise ValueError("Reservation already settled.")
    if now < max([row["createdAt"], *(receipt["at"] for receipt in receipts)]):
        raise ValueError("Release precedes the last recorded event.")
    row["actual"] = actual
    row["status"] = "reconcile" if actual is None else "settled"
    receipt = {**observation, "at": now,
               "difference": None if actual is None else actual - row["amount"]}
    receipts.append(receipt)
    return {"status": row["status"], "reservations": result,
            "reservation": deepcopy(row), "receipt": deepcopy(receipt)}


def resume_programme(windows, reservations, *, now):
    """Recover local reservation state after interruption without replaying work."""
    _integer(now, "clock")
    window_index = _unique(windows, "id")
    for window in windows:
        _window(window)
    result = deepcopy(reservations)
    _unique(result, "attemptId")
    reconciliation = []
    for row in result:
        if row["status"] in _OPEN:
            window = window_index.get(row["windowId"])
            if (row["status"] == "running" or _expired(row, now) or window is None
                    or window["endsAt"] <= now):
                if row["status"] != "reconcile":
                    row.setdefault("recoveryHistory", []).append(
                        {"at": now, "from": row["status"], "to": "reconcile"}
                    )
                    row["status"] = "reconcile"
            if row["status"] == "reconcile":
                reconciliation.append(row["attemptId"])
    capacity = {
        window["id"]: _capacity(window, result, now)
        for window in sorted(windows, key=lambda row: row["id"])
    }
    pending = [row for row in result if row["status"] == "pending"]
    return {
        "reservations": result, "reconciliation": sorted(reconciliation),
        "pendingIntents": sorted(row["attemptId"] for row in pending
                                 if capacity[row["windowId"]]["status"] == "available"),
        "blockedPendingIntents": {
            row["attemptId"]: capacity[row["windowId"]]["status"]
            for row in sorted(pending, key=lambda row: row["attemptId"])
            if capacity[row["windowId"]]["status"] != "available"
        },
        "canResumeImports": not reconciliation, "capacity": list(capacity.values()),
    }


def _forecast_choice(plan, candidates, window, rows, policy, now):
    view = _capacity(window, rows, now)
    plan_balance = _plan_balance(plan, window, rows)
    if view["status"] != "available" or plan_balance is None or _plan_reasons(plan, policy, now):
        return []
    used = dict.fromkeys(policy["shares"], 0)
    for row in rows:
        if row["windowId"] == window["id"]:
            used[row["payingClass"]] += _charge(row)
    cap = view["available"]
    limit = plan_balance
    # Prepare the eligible slice once, then consume budget in the specified order.
    remaining = {}
    for target in candidates:
        if (_target_reasons(target, now) or _target_charged(target, rows)
                or _funding_reasons(target, window, view, limit)):
            continue
        priority = _priority(target, policy, now)
        remaining[target["id"]] = (target, priority, _classes(target, policy))
    selections = []
    while remaining:
        def rank(candidate):
            target, priority, classes = candidate
            # Deficits are in hundredths of the capacity unit to avoid floats.
            deficits = {name: policy["shares"][name] * view["amount"] - 100 * used[name]
                        for name in classes}
            payer = min(classes, key=lambda name: (-deficits[name], name))
            score = priority["effectivePriority"]
            return (_TIERS.index(target["tier"]), -deficits[payer],
                    -score if score is not None else 1, target["dueAt"],
                    target["createdAt"], target["id"], payer)

        ranked = [rank(candidate) for candidate in remaining.values()
                  if candidate[0]["estimatedCost"] <= min(cap, limit)]
        if not ranked:
            break
        _, deficit, _, _, _, identity, payer = min(ranked)
        target, priority, _ = remaining.pop(identity)
        amount = target["estimatedCost"]
        cap -= amount
        limit -= amount
        used[payer] += amount
        selections.append({
            "targetId": identity, "targetRevision": target["revision"],
            "planId": plan["id"], "planRevision": plan["revision"], "windowId": window["id"],
            "at": now, "tier": target["tier"], "payingClass": payer, "amount": amount,
            "deficitHundredths": -deficit, "policy": policy["version"],
            "effectivePriority": priority["effectivePriority"], "priorityBasis": priority["basis"],
            "nextEvaluationAt": priority["nextEvaluationAt"],
            "creditedProgrammes": sorted(set(target.get("programmes", [])) | {plan["id"]}),
        })
    return selections


def simulate_programme(plan, targets, policy, windows, reservations, *, now):
    """Forecast due work and capacity by window without reserving or dispatching."""
    _integer(now, "clock")
    _policy(policy)
    _unique(targets, "id")
    _unique(reservations, "attemptId")
    _unique(windows, "id")
    for target in targets:
        _integer(target["createdAt"], "target creation date")
        _integer(target["dueAt"], "target due date")
        _classes(target, policy)
    for window in windows:
        _window(window)

    windows = sorted(windows, key=lambda window: (window["startsAt"], window["id"]))
    targets = sorted(targets, key=lambda target: target["id"])
    slots = sorted({
        (max(now, time, window["startsAt"]), window["id"])
        for window in windows
        for time in {now, *(target["dueAt"] for target in targets)}
        if max(now, time, window["startsAt"]) < window["endsAt"]
    })
    window_index = {window["id"]: window for window in windows}
    rows = list(reservations)
    selections = []
    for at, identity in slots:
        window = window_index[identity]
        chosen = _forecast_choice(plan, targets, window, rows, policy, at)
        selections.extend(chosen)
        rows.extend({
            **row, "provider": window["provider"], "unit": window["unit"], "scope": window.get("scope"),
            "status": "settled", "actual": row["amount"],
        } for row in chosen)

    # Report unmet demand at the last forecast point in each compatible window.
    selected_ids = {row["targetId"] for row in selections}
    last_slot = {identity: at for at, identity in slots}
    funding = {
        window["id"]: (
            _capacity(window, rows, last_slot.get(window["id"], now)),
            _plan_balance(plan, window, rows),
        ) for window in windows
    }
    blocked = []
    for target in targets:
        if target["id"] in selected_ids:
            continue
        reasons = []
        if _target_charged(target, reservations):
            reasons.append("target_already_reserved_or_accounted")
        by_window = {}
        for window in windows:
            identity = window["id"]
            at = last_slot.get(identity, now)
            view, balance = funding[identity]
            by_window[identity] = list(dict.fromkeys(
                _plan_reasons(plan, policy, at) + _target_reasons(target, at)
                + _funding_reasons(target, window, view, balance)
            ))
        if not windows:
            reasons.extend(_plan_reasons(plan, policy, now) + _target_reasons(target, now))
            reasons.append("no_capacity_windows")
        blocked.append({
            "targetId": target["id"], "estimatedCost": target["estimatedCost"],
            "ageSeconds": max(0, now - target["createdAt"]),
            "reasons": list(dict.fromkeys(reasons)), "windows": by_window,
        })

    allocations = []
    credits = {}
    for row in selections:
        for programme in row["creditedProgrammes"]:
            credits.setdefault(programme, []).append(row["targetId"])
    for window in windows:
        identity = window["id"]
        view, balance = funding[identity]
        allocation = dict.fromkeys(policy["shares"], 0)
        for row in rows:
            if row["windowId"] == identity:
                allocation[row["payingClass"]] += _charge(row)
        possible = [row for row in blocked if not row["reasons"]
                    and "incompatible_window" not in row["windows"][identity]
                    and "incompatible_unit" not in row["windows"][identity]]
        funding_blocks = {"insufficient_capacity", "insufficient_plan_budget", "capacity_unknown",
                          "plan_budget_unknown", "capacity_overrun", "reconciliation_required"}
        unmet = [
            row["estimatedCost"] for row in possible
            if row["estimatedCost"] is not None and row["windows"][identity]
            and set(row["windows"][identity]) <= funding_blocks
        ]
        shortfall = None
        if view["available"] is not None and balance is not None:
            shortfall = max(0, sum(unmet) - max(0, min(balance, view["available"])))
        allocations.append({
            **view, "byPayingClass": allocation, "shares": dict(policy["shares"]),
            "planBudgetRemaining": balance, "unfundedKnownDemand": sum(unmet),
            "expectedShortfall": shortfall,
            "unknownCostTargets": sum(row["estimatedCost"] is None for row in possible),
            "asOf": last_slot.get(identity, now),
        })
    return {
        "simulation": True, "now": now, "planId": plan["id"], "planRevision": plan["revision"],
        "policy": policy["version"], "objective": deepcopy(plan.get("objective")),
        "stopConditions": deepcopy(plan.get("stopConditions", [])), "selections": selections,
        "blocked": blocked, "allocations": allocations, "programmeCredits": credits,
    }

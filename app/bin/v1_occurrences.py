"""Calculate local programme occurrences and submit through the W01 work path."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from v1_core import Problem, identifier, require
import v1_programmes as programmes
import v1_supervision as supervision
import v1_workers as workers


MAX_PLANS = 30
MAX_EXCEPTIONS = 100
START_FORMAT = r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}"
DATE_FORMAT = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"


def local_value(value, pattern, parse, label):
    require(isinstance(value, str) and re.fullmatch(pattern, value), f"Invalid {label}.")
    try:
        return parse(value)
    except ValueError:
        raise Problem(400, f"Invalid {label}.") from None


@dataclass(frozen=True)
class Schedule:
    zone: ZoneInfo
    anchor: datetime
    interval: int
    duration: int
    amount: int
    priority: int
    exceptions: frozenset
    deadline: int

    def nominal(self, index):
        if index < 0 or (index > 0 and not self.interval):
            return None
        try:
            return self.anchor + timedelta(days=index * self.interval)
        except OverflowError:
            return None

    def start(self, nominal):
        # A UTC round trip detects gaps. In a fold, choose the first real instant.
        for fold in (0, 1):
            instant = nominal.replace(tzinfo=self.zone, fold=fold).astimezone(timezone.utc)
            if instant.astimezone(self.zone).replace(tzinfo=None) == nominal:
                return int(instant.timestamp())
        return None

    def window(self, nominal, start):
        return {"localStart": nominal.isoformat(timespec="minutes"),
                "windowStart": start, "windowEnd": min(start + self.duration, self.deadline)}

    def latest(self, now):
        local = datetime.fromtimestamp(now, self.zone)
        days = (local.date() - self.anchor.date()).days
        index = days // self.interval if self.interval else 0
        nominal = self.nominal(index)
        if nominal is None:
            return -1
        start = self.start(nominal)
        pending = now < start if start is not None else local.replace(tzinfo=None) < nominal
        return index - int(pending)

    def next_window(self, index):
        while (nominal := self.nominal(index)) is not None:
            start = self.start(nominal)
            if start is not None:
                if start >= self.deadline:
                    break
                if nominal.date() not in self.exceptions:
                    return self.window(nominal, start)
            index += 1
        return None


def parsed_schedule(plan, value):
    required = {"startLocal", "windowSeconds", "amount"}
    require(isinstance(value, dict) and required <= value.keys() <= required | {"priority", "exceptions"},
            "Invalid schedule fields.")
    anchor = local_value(value["startLocal"], START_FORMAT, datetime.fromisoformat, "startLocal")
    duration = programmes.number(value, "windowSeconds", minimum=1)
    amount = programmes.number(value, "amount", minimum=programmes.minimum_amount(plan))
    priority = value.get("priority", 0)
    require(duration <= 86400 and amount <= plan["limits"]["perRun"],
            "Schedule exceeds the window or per-run limit.")
    require(type(priority) is int and -1000 <= priority <= 1000, "Invalid schedule priority.")
    cadence = plan["recurrence"]
    require(cadence in ("once", "daily", "weekly"), "Invalid recurrence.")
    interval = {"once": 0, "daily": 1, "weekly": 7}[cadence]
    dates = programmes.sequence({"exceptions": value.get("exceptions", [])}, "exceptions", MAX_EXCEPTIONS)
    exceptions = [local_value(item, DATE_FORMAT, date.fromisoformat, "exception date") for item in dates]
    require(len(set(exceptions)) == len(exceptions), "Duplicate schedule exception.")
    require(all(interval and day >= anchor.date() and (day - anchor.date()).days % interval == 0
                for day in exceptions), "Schedule exception must be on a recurring date.")
    try:
        zone = ZoneInfo(plan["timeZone"])
        schedule = Schedule(zone, anchor, interval, duration, amount, priority,
                            frozenset(exceptions), plan["deadline"])
        start = schedule.start(anchor)
        require(start is None or start >= 1,
                "Schedule starts before the supported epoch.")
        first = schedule.next_window(0)
        require(first and first["windowStart"] >= 1,
                "Schedule has no valid occurrence before the deadline.")
    except (ValueError, OverflowError, OSError, ZoneInfoNotFoundError):
        raise Problem(400, "Invalid time zone or schedule date.") from None
    return schedule


def schedule_fields(plan, value):
    """Normalize an optional A01/A04 schedule after validating the parent plan fields."""
    if value is None:
        return None
    schedule = parsed_schedule(plan, value)
    return {"startLocal": schedule.anchor.isoformat(timespec="minutes"),
            "windowSeconds": schedule.duration, "amount": schedule.amount,
            "priority": schedule.priority, "exceptions": sorted(day.isoformat() for day in schedule.exceptions)}


def checked_plan(ctx, plan_id):
    plan = ctx.get("plan", plan_id)
    if supervision.permits(ctx, {"W11", "W12"}) or supervision.personal_operator(ctx):
        return plan
    require(ctx.admin or plan["authorController"] == ctx.actor.get("controller"),
            "Plan unavailable.", 404)
    programmes.operator(ctx, plan)
    return plan


def run_input(ctx, plan, schedule, window, slot):
    """Reuse a compatible A17 reservation or prepare a fresh A08 input."""
    key = programmes.run_key(ctx, plan, slot)
    job = workers.acquisition(ctx, key, optional=True)
    reservation = ctx.get("capacityReservation", key, optional=True)
    command = {"planId": plan["id"], "revision": plan["revision"], "amount": schedule.amount,
               "windowStart": window["windowStart"], "windowEnd": window["windowEnd"]}
    if reservation:
        command["expiresAt"] = reservation["expiresAt"]
        programmes.check_binding(ctx, reservation, plan, command, slot, observe=ctx.op == "W11")
        attempt = programmes.saved_key("attempt", key, 1)
        require(reservation["jobId"] == key and reservation["attemptId"] == attempt,
                "Invalid occurrence reservation binding.", 409)
        if job:
            require(all(job[field] == reservation[field] for field in
                        ("planId", "planRevision", "programmeId", "provider", "windowStart", "windowEnd"))
                    and job["attempts"][0]["id"] == attempt
                    and job["attempts"][0]["reservationId"] == key,
                    "Invalid occurrence job binding.", 409)
        else:
            require(reservation["status"] == "reserved" and reservation["expiresAt"] > ctx.now,
                    "The occurrence reservation is unavailable.", 409)
    else:
        require(job is None, "Occurrence reservation is missing.", 409)
        capacity = programmes.capacity(ctx, plan["provider"], ctx.now)
        command["expiresAt"] = min([window["windowEnd"], *(w["endsAt"] for w in capacity["windows"])])
    return command, job


def simulate(ctx, plan):
    view = {"planId": plan["id"], "planRevision": plan["revision"], "timeZone": plan["timeZone"]}
    if plan.get("schedule") is None:
        return dict(view, state="unscheduled")

    try:
        schedule = parsed_schedule(plan, plan["schedule"])
    except Problem as error:
        if error.status != 400:
            raise
        return dict(view, state="blocked", reason="Stored schedule needs revision.")
    index = schedule.latest(ctx.now)
    next_window = schedule.next_window(index + 1)
    view.update(priority=schedule.priority, nextWindow=next_window)
    nominal = schedule.nominal(index)
    if nominal is None:
        return dict(view, state="future")
    local_start = nominal.isoformat(timespec="minutes")
    start = schedule.start(nominal)
    if ctx.now >= plan["deadline"] and (start is None or start >= plan["deadline"]):
        return dict(view, state="expired")
    if nominal.date() in schedule.exceptions or start is None:
        reason = "exception" if nominal.date() in schedule.exceptions else "nonexistent-local-time"
        return dict(view, state="skipped", localStart=local_start, reason=reason)
    window = schedule.window(nominal, start)
    slot = programmes.slot(plan, window)
    view.update(window, occurrence=slot["occurrence"])
    key = programmes.run_key(ctx, plan, slot)
    if ctx.now >= window["windowEnd"] and workers.acquisition(ctx, key, optional=True) is None:
        return dict(view, state="missed")
    try:
        command, _ = run_input(ctx, plan, schedule, window, slot)
        eligibility = workers.due_window(ctx, command, False)
        if eligibility["state"] == "due":
            programmes.check_creating_author(ctx, plan)
    except Problem as error:
        if error.status not in (403, 404, 409):
            raise
        return dict(view, state="blocked", reason=str(error),
                    expectedShortfall=getattr(error, "amount", None))
    result = dict(view, **{key: value for key, value in eligibility.items() if key not in view})
    if result["state"] == "due":
        result["canSubmit"] = can_submit(ctx, schedule.amount)
    return result


def submission_scope(ctx):
    return ctx if supervision.permits(ctx, {"W12"}) else workers.scoped(ctx, "W01")


def can_submit(ctx, amount):
    if not ctx.admin and not {"W12", "A08"} <= set(ctx.actor.get("actions", ())):
        return False
    try:
        submitter = workers.scoped(ctx, "W12")
        for operation in (submitter, submission_scope(submitter), workers.scoped(submitter, "A08")):
            workers.check_ceiling(operation, amount)
    except Problem as error:
        if error.status != 403:
            raise
        return False
    return True


def list_occurrences(ctx, data):
    require(data.keys() == {"planIds"} and isinstance(data["planIds"], str), "Provide planIds.")
    require(len(data["planIds"]) <= MAX_PLANS * 129 - 1, "Too many plan IDs.")
    ids = data["planIds"].split(",")
    require(1 <= len(ids) <= MAX_PLANS and len(set(ids)) == len(ids), "Invalid planIds.")
    plans = [checked_plan(ctx, identifier(key)) for key in ids]
    items = [simulate(ctx, plan) for plan in plans]
    items.sort(key=lambda item: (item["state"] != "due", -item.get("priority", 0),
                                 item.get("windowStart", programmes.MAX_INT), item["planId"]))
    return {"items": items, "asOf": ctx.now}


def submit(ctx, data):
    require(data.keys() == {"planId", "revision", "windowStart"}, "Select exactly one occurrence.")
    scope = submission_scope(ctx)
    run = workers.scoped(scope, "A08")
    plan = checked_plan(scope, data["planId"])
    require(plan["revision"] == programmes.number(data, "revision", minimum=1),
            "Revision conflict.", 409)
    require(plan.get("schedule") is not None, "The plan has no schedule.", 409)
    schedule = parsed_schedule(plan, plan["schedule"])
    workers.check_ceiling(ctx, schedule.amount)
    workers.check_ceiling(scope, schedule.amount)
    workers.check_ceiling(run, schedule.amount)
    start = programmes.number(data, "windowStart", minimum=1)
    try:
        selected = schedule.nominal(schedule.latest(start))
    except (ValueError, OverflowError, OSError):
        raise Problem(400, "Invalid windowStart.") from None
    require(selected is not None and schedule.start(selected) == start and start < schedule.deadline
            and selected.date() not in schedule.exceptions, "The selected occurrence is unavailable.", 409)
    window = schedule.window(selected, start)
    slot = programmes.slot(plan, window)
    command, job = run_input(run, plan, schedule, window, slot)
    if job is None:
        require(start <= ctx.now < window["windowEnd"]
                and selected == schedule.nominal(schedule.latest(ctx.now)),
                "The selected occurrence is no longer due.", 409)
    return workers.due_window(scope, command, True)


def replay(ctx, receipt):
    """Recheck live access to a cached transport receipt without submitting again."""
    scope = submission_scope(ctx)
    run = workers.scoped(scope, "A08")
    reservation = receipt["reservation"]
    plan = checked_plan(scope, reservation["planId"])
    programmes.operator(run, plan if supervision.permits(ctx, {"W12"}) else reservation)
    for operation in (ctx, scope, run):
        workers.check_ceiling(operation, reservation["amount"])
    return receipt


def handle(ctx, data):
    require(isinstance(data, dict), "A JSON object is required.")
    if ctx.op == "W11":
        return list_occurrences(ctx, data)
    require(ctx.op == "W12", "Unknown occurrence operation.", 404)
    return submit(ctx, data)

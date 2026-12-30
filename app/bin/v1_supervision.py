"""Explicit domain grants and operational views for named supervisors."""

INSPECTION_READS = frozenset({"A02", "A03", "A09", "A16", "W11", "K01"})
READ_ACTIONS = INSPECTION_READS | {"H01", "H02", "H03", "H06", "H08"}
CONTROL_ACTIONS = frozenset({"A04", "A05", "A06", "A07", "A08", "W12", "K02", "K03", "K04", "K05",
                             "H04", "H05", "H07"})
PLAN_CHANGES = frozenset({"recurrence", "timeZone", "deadline", "limits", "schedule"})


def is_supervisor(actor):
    return (actor.get("kind") == "agent" and actor.get("supervisor") is True
            and "editorialRole" not in actor and actor.get("id") == actor.get("controller"))


def personal_operator(ctx):
    return ctx.actor.get("kind") == "human" and {"A03", "W11", "W01"} <= set(ctx.actor.get("actions", ()))


def permits(ctx, actions):
    return (not ctx.admin and is_supervisor(ctx.actor) and ctx.op in actions
            and ctx.op in ctx.actor.get("actions", ()))


def fields(row, *keys):
    return {key: row[key] for key in keys if key in row}


def plan_view(row):
    from v1_programmes import minimum_amount as _minimum
    return dict(fields(row, "id", "domain", "owner", "revision", "updated", "status", "topic",
                       "programmeId", "previousPlanId", "previousPlanRevision", "provider",
                       "timeZone", "recurrence", "deadline", "schedule", "limits", "effectivePriority"),
                minimumAmount=_minimum(row),
                programmeCreator=row.get("programmeCreator", row["owner"]))


def pause_view(row):
    if row is None:
        return None
    return fields(row, "id", "revision", "status", "until", "protected", "founder", "actorId")


def job_view(row):
    return dict(fields(row, "id", "revision", "status", "planId", "planRevision", "provider",
                       "windowStart", "windowEnd"),
                checkpoint=fields(row.get("checkpoint") or {}, "step"),
                attempts=[fields(item, "id", "status") for item in row["attempts"]])


def run_view(receipt):
    return dict(fields(receipt, "replayed"), job=job_view(receipt["job"]),
                reservation=fields(receipt["reservation"], "id", "revision", "status", "planId",
                                   "planRevision", "amount", "expiresAt", "actual", "attemptId"))

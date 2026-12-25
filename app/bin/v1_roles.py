"""Approved role settings and scoped reports. The caller owns the transaction."""
from collections import defaultdict
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re

from live_provider import LIVE, live_provider
from v1_core import Problem, canonical, digest, field, identifier, require
from v1_drafts import evidence_right

CONFIG = Path(__file__).resolve().parents[1] / "config"
STEPS = {"author": ("submit",), "reviewer": ("assess",),
         "validator": ("source_decision", "content_decision")}
USES = ("discover", "store", "model", "read", "reference", "quote", "export")
VERDICTS = {"assess": ("supported", "contradicted", "insufficient", "ambiguous"),
            "source_decision": ("allow", "hold"),
            "content_decision": ("approve", "changes", "reject", "hold")}
LISTS = {"supporting_evidence", "contrary_evidence", "permitted_uses", "restrictions", "affected_subjects"}
OUTCOMES = ("reported", "recused", "missing-evidence", "unresolved", "failed", "cancelled")
EFFORT = ("low", "medium", "high")
REVISION = re.compile(r"[a-f0-9]{64}")
PLAIN = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*")


def shape(data, keys, label):
    require(isinstance(data, dict) and data.keys() <= set(keys), f"Invalid {label}.")
    return data


def integer(value, label, low=0, high=2**63 - 1):
    require(type(value) is int and low <= value <= high, f"Invalid {label}.")
    return value


def choice(value, options, label):
    require(isinstance(value, str) and value in options, f"Invalid {label}.")
    return value


def entries(value, label, limit=100):
    require(isinstance(value, list) and len(value) <= limit, f"Invalid {label}.")
    return value


def id_list(value, label):
    items = [identifier(item) for item in entries(value, label)]
    require(len(items) == len(set(items)), f"Duplicate {label}.")
    return items


def hashes(value, label):
    items = entries(value, label)
    require(all(isinstance(item, str) and REVISION.fullmatch(item) for item in items)
            and len(set(items)) == len(items), f"Invalid {label}.")
    return sorted(items)


def legacy_config(path):
    """Read the plain maps and inline scalar lists used by agents.yaml."""
    root = {}
    levels = [root]
    for line in path.read_text(encoding="utf-8").splitlines():
        content = line.partition("#")[0].rstrip()
        if not content:
            continue
        entry = re.fullmatch(r"( *)([a-z][a-z0-9_]*):(?: (.+))?", content)
        require(entry is not None, "Unsupported syntax in agents.yaml.")
        indent, key, value = entry.groups()
        level, remainder = divmod(len(indent), 2)
        require(not remainder and level < len(levels), "Invalid indentation in agents.yaml.")
        parent = levels[level]
        del levels[level + 1:]
        require(key not in parent, "Duplicate key in agents.yaml.")
        if value is None:
            parent[key] = {}
            levels.append(parent[key])
        elif value.startswith("[") and value.endswith("]"):
            values = [part.strip() for part in value[1:-1].split(",")]
            require(all(PLAIN.fullmatch(part) for part in values), "Invalid list in agents.yaml.")
            parent[key] = values
        else:
            require(PLAIN.fullmatch(value), "Unsupported scalar in agents.yaml.")
            parent[key] = int(value) if value.isascii() and value.isdecimal() else value
    return root


def unique_pairs(items):
    result = {}
    for key, value in items:
        require(key not in result, "Duplicate key in role extension.")
        result[key] = value
    return result


def configuration_files():
    try:
        base = legacy_config(CONFIG / "agents.yaml")
        extension = json.loads((CONFIG / "agents.v1.yaml").read_text(encoding="utf-8"),
                               object_pairs_hook=unique_pairs)
        shape(base, ("version", "defaults", "run", "roles"), "agents.yaml")
        shape(extension, ("version", "defaults", "permitted_overrides", "roles"), "role extension")
        require(type(base["version"]) is int and base["version"] == 1
                and type(extension["version"]) is int and extension["version"] == 1,
                "Unsupported role configuration version.")
        shape(base["run"], ("max_topics", "dispatch_seconds"), "run settings")
        shape(base["defaults"], ("provider", "model", "effort", "report_language"), "defaults")
        shape(base["roles"], STEPS, "role definitions")
        shape(extension["roles"], STEPS, "role extensions")
        overrides = id_list(extension["permitted_overrides"], "permitted overrides")
        require(set(overrides) <= {"effort", "dispatch_seconds", "token_budget", "max_attempts",
                                   "priority", "source_profiles", "eligible_controllers"},
                "Invalid override policy.")
        defaults = {**base["defaults"], "provider": live_provider(), **base["run"], **shape(
            extension["defaults"], ("schema_version", "policy_id", "source_profiles",
                                    "eligible_controllers", "token_budget", "max_attempts", "priority"),
            "role extension defaults")}
        settings(defaults, complete=True)
        return base["roles"], extension["roles"], defaults, overrides
    except (OSError, UnicodeError, ValueError, KeyError, TypeError, RecursionError, Problem):
        raise Problem(503, "Role configuration files are unavailable or invalid.") from None


def settings(data, *, complete=False):
    numeric = {"dispatch_seconds": (1, 86400), "max_topics": (1, 1000), "schema_version": (1, 1),
               "max_attempts": (1, 100), "priority": (0, 100), "token_budget": (1, 2**31 - 1)}
    fixed = {"provider": LIVE, "model": ("provider-default",), "effort": EFFORT,
             "report_language": ("fr",)}
    keys = (*numeric, *fixed, "policy_id", "source_profiles", "eligible_controllers")
    shape(data, keys, "role settings")
    require(not complete or data.keys() == set(keys), "Incomplete role settings.")
    for key in numeric.keys() & data.keys():
        if key != "token_budget" or data[key] is not None:
            integer(data[key], key, *numeric[key])
    for key in fixed.keys() & data.keys():
        choice(data[key], fixed[key], key)
    for key in ("source_profiles", "eligible_controllers"):
        if key in data:
            id_list(data[key], key)
    if "policy_id" in data:
        identifier(data["policy_id"])
    return data


def guide(guide_id):
    require(isinstance(guide_id, str) and re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", guide_id),
            "Invalid role guide.")
    path = CONFIG.resolve() / "guides" / (guide_id + ".md")
    try:
        require(path.resolve() == path and path.is_file(), "Role guide is unavailable.")
        raw = path.read_bytes()
        require(len(raw) <= 128 * 1024, "Role guide is too large.")
        instructions = raw.decode("utf-8")
    except (OSError, UnicodeError, RuntimeError):
        raise Problem(503, "Role guide is unavailable.") from None
    require(instructions.strip(), "Role guide is blank.")
    return {"id": guide_id, "revision": hashlib.sha256(raw).hexdigest(), "instructions": instructions}


def report_rules(role, required, additions):
    shape(required, STEPS[role], "legacy reports")
    shape(additions, STEPS[role], "additional report steps")
    rules = {}
    for step in STEPS[role]:
        names = id_list(required.get(step), "required report fields")
        extra = additions.get(step, {})
        require(isinstance(extra, dict) and len(extra) <= 30, "Invalid additional report fields.")
        for name, kind in extra.items():
            require(re.fullmatch(r"[a-z][a-z0-9_]{0,63}", name) and name not in names,
                    "Invalid or reserved report field.")
            choice(kind, ("string", "string-list", "integer", "boolean"), "report field type")
            require(name not in {"description", "relation", "transcript", "password", "credential",
                                 "api_key", "private_reasoning"}, "Reserved report field.")
        rules[step] = {"required": {
            name: list(VERDICTS[step]) if name == "verdict" else
            list(USES) if name in {"permitted_uses", "restrictions"} else
            "string-list" if name in LISTS else "string"
            for name in names
        }, "optional": extra}
    return rules


def approved(ctx, role):
    return ctx.get("role_settings", role, optional=True, global_scope=True)


def base_role(role):
    roles, extension, defaults, permitted = configuration_files()
    try:
        base = roles[role]
        shape(base, ("instructions", "reports", "effort", "provider", "model", "report_language"), role)
        additions = shape(extension[role], ("report_fields",), "role extension")
        values = {key: value for key, value in base.items() if key not in ("instructions", "reports")}
        settings(values)
        report_rules(role, base["reports"], additions["report_fields"])
        return defaults, dict(values, instructions=base["instructions"], **additions), base["reports"], permitted
    except (KeyError, TypeError, Problem):
        raise Problem(503, "Role definition is unavailable or invalid.") from None


def narrow(effective, overrides, permitted):
    shape(overrides, permitted, "run overrides")
    settings(overrides)
    for key, value in overrides.items():
        limit = effective[key]
        if key in ("source_profiles", "eligible_controllers"):
            require(not limit or (value and set(value) <= set(limit)), f"{key} override expands scope.")
        elif key == "effort":
            require(EFFORT.index(value) <= EFFORT.index(limit), "Effort override expands scope.")
        else:
            require(value is not None and (limit is None or value <= limit), f"{key} override expands scope.")
    return {**effective, **overrides}


def resolve(role, defaults, values, required, permitted, overrides):
    base = settings({**defaults, **{key: value for key, value in values.items()
                                   if key not in ("instructions", "report_fields")}}, complete=True)
    effective = narrow(base, overrides, permitted)
    chosen_guide = guide(values["instructions"])
    schema = report_rules(role, required, values["report_fields"])
    resolved = {"role": role, "settings": effective, "guide": chosen_guide, "schema": schema,
                "schemaRevision": digest([effective["schema_version"], schema]),
                "policyRevision": digest([effective["policy_id"], effective["source_profiles"], None]),
                "modelRevision": digest([effective["provider"], effective["model"]]),
                "sourcePolicy": None, "permittedOverrides": permitted}
    return {**resolved, "settingsId": digest(resolved)}


def proposal(ctx, role, data):
    defaults, values, required, permitted = base_role(role)
    prior = approved(ctx, role)
    before = prior["resolved"] if prior else resolve(role, defaults, values, required, permitted, {})
    if prior:
        defaults.update(prior["defaultChanges"])
        values.update(prior["roleChanges"])
    default_changes = {**(prior["defaultChanges"] if prior else {}), **settings(data.get("defaults", {}))}
    edits = shape(data.get("settings", {}), (*defaults, "instructions", "report_fields"), "role changes")
    role_changes = {**(prior["roleChanges"] if prior else {}), **edits}
    defaults.update(default_changes)
    values.update(edits)
    overrides = data.get("overrides", {})
    retired = hashes(data.get("retiredRevisions", prior["retiredRevisions"] if prior else []),
                     "retired revisions")
    resolved = resolve(role, defaults, values, required, permitted, overrides)
    delta = {name: {"before": before[key], "after": resolved[key]}
             for name, key in (("settings", "settings"), ("guide", "guide"), ("schema", "schemaRevision"),
                               ("overridePolicy", "permittedOverrides"),
                               ("policy", "policyRevision"), ("model", "modelRevision"))
             if before[key] != resolved[key]}
    result = {"id": role, "revision": prior["revision"] if prior else 0,
              "defaults": defaults, "roleValues": values, "overrides": overrides,
              "retiredRevisions": retired, "resolved": resolved, "changes": delta}
    return result, default_changes, role_changes


def role_id(data):
    role = data.get("id")
    require(isinstance(role, str) and role in STEPS, "Role unavailable.", 404)
    return role


def current_role(ctx, role):
    row = approved(ctx, role)
    if row:
        return row["resolved"], row["revision"]
    return proposal(ctx, role, {})[0]["resolved"], 0


def show(ctx, data):
    role = role_id(data)
    if "revision" not in data:
        resolved, revision = current_role(ctx, role)
    else:
        raw = data["revision"]
        require(isinstance(raw, str) and re.fullmatch(r"[0-9]{1,19}", raw), "Invalid revision.")
        revision = integer(int(raw), "revision")
        if revision:
            resolved = ctx.get("role_settings", role, revision, global_scope=True)["resolved"]
        else:
            defaults, values, required, permitted = base_role(role)
            resolved = resolve(role, defaults, values, required, permitted, {})
    return {"id": role, "revision": revision, "resolved": resolved}


def compare(ctx, data):
    require(ctx.admin, "Founder approval required.", 403)
    shape(data, ("id", "defaults", "settings", "overrides", "retiredRevisions"), "comparison")
    comparison = proposal(ctx, role_id(data), data)[0]
    return {**comparison, "comparisonDigest": digest(comparison)}


def revise(ctx, data):
    require(ctx.admin, "Founder approval required.", 403)
    require(ctx.domain == "general", "Manage deployment settings in the general domain.", 409)
    shape(data, ("id", "defaults", "settings", "retiredRevisions", "revision",
                 "comparisonDigest", "reason"), "revision request")
    role = role_id(data)
    comparison, default_changes, role_changes = proposal(ctx, role, data)
    expected = integer(data.get("revision"), "revision")
    require(expected == comparison["revision"] and data.get("comparisonDigest") == digest(comparison),
            "Role comparison changed. Compare again before approval.", 409)
    resolved = comparison["resolved"]
    retired = comparison["retiredRevisions"]
    require(resolved["settingsId"] not in retired, "The selected settings are retired.", 409)
    row = ctx.save("role_settings", role, {
        "status": "approved", "resolved": resolved, "defaultChanges": default_changes,
        "roleChanges": role_changes, "retiredRevisions": retired, "reason": field(data, "reason"),
        "comparisonDigest": digest(comparison), "approvedBy": ctx.user,
    }, expected)
    roles = {key: current_role(ctx, key)[0] for key in STEPS}
    validator = roles["validator"]
    decision = ctx.get("adjudication_settings", "current", optional=True)
    configuration = ctx.save("adjudication_settings", "current", {
        "status": "approved", "roles": roles, "roleSettingsId": validator["settingsId"],
        "guideId": validator["guide"]["id"], "guideRevision": validator["guide"]["revision"],
        "policyId": validator["settings"]["policy_id"], "schemaRevision": validator["schemaRevision"],
        "model": validator["settings"]["model"], "provider": validator["settings"]["provider"],
        "changedRole": role, "roleRevision": row["revision"],
    }, decision["revision"] if decision else 0)
    return {"role": row, "configurationRevision": configuration["revision"]}


def effective_run_role(frozen, overrides, source_policy, source_policy_revision):
    """Apply approved narrowing to the exact approved guide and schema."""
    snapshot = deepcopy(frozen)
    base = narrow(snapshot["settings"], overrides, snapshot["permittedOverrides"])
    snapshot["settings"] = base
    if source_policy is not None:
        identifier(source_policy)
    if source_policy_revision is not None:
        require(source_policy is not None, "A policy ID is required for a policy revision.")
        integer(source_policy_revision, "source policy revision", 1)
    if base["source_profiles"]:
        require(source_policy in base["source_profiles"], "Source profile is outside the role settings.", 409)
    snapshot["sourcePolicy"] = source_policy
    snapshot["sourcePolicyRevision"] = source_policy_revision
    snapshot["policyRevision"] = digest([base["policy_id"], base["source_profiles"], source_policy,
                                         source_policy_revision])
    snapshot.pop("settingsId")
    return {**snapshot, "settingsId": digest(snapshot), "approvedSettingsId": frozen["settingsId"],
            "overrides": overrides}


def freeze_role_run(ctx, overrides=None, *, source_policy=None, source_policy_revision=None, revisions=None):
    """Build the roleRun value for a new job under its approved plan."""
    overrides = {} if overrides is None else shape(overrides, STEPS, "per-run role overrides")
    revisions = {} if revisions is None else shape(revisions, STEPS, "approved role revisions")
    roles = {}
    for role in STEPS:
        if role in revisions:
            revision = integer(revisions[role], "approved role revision", 1)
            current = ctx.get("role_settings", role, revision, global_scope=True)["resolved"]
        else:
            current, revision = current_role(ctx, role)
        resolved = effective_run_role(current, overrides.get(role, {}), source_policy, source_policy_revision)
        resolved["revision"] = revision
        check_retirement(ctx, role, resolved)
        roles[role] = resolved
    return {"roles": roles, "frozenAt": ctx.now, "settingsDigest": digest(roles), "attempts": {}}


def reassess_role_run(ctx, job, *, overrides=None, source_policy=None, source_policy_revision=None):
    """Prepare a fresh snapshot and a link for a separate reassessment job."""
    require(job.get("domain") == ctx.domain, "Record unavailable.", 404)
    run = freeze_role_run(ctx, overrides, source_policy=source_policy, source_policy_revision=source_policy_revision)
    return {**run, "predecessor": {"jobId": identifier(job.get("id")), "jobRevision": job["revision"],
                                  "settingsDigest": (job.get("roleRun") or {}).get("settingsDigest")}}


def check_retirement(ctx, role, frozen):
    row = approved(ctx, role)
    retired = row["retiredRevisions"] if row else ()
    require(all(frozen.get(key) not in retired for key in ("settingsId", "approvedSettingsId")),
            "Frozen role settings are retired. Open a reassessment.", 409)


def claim_role_run(ctx, job, attempt_id, assignments, *, queued_at=None):
    """Return a run value for the caller to save atomically with its attempt lease."""
    require(job.get("domain") == ctx.domain, "Record unavailable.", 404)
    require(job.get("status") in {"queued", "running"} and not any(
        job.get(key) for key in ("hold", "stopRequested", "withdrawn", "retired",
                                 "unresolvedSpend", "reconciliationRequired")),
        "Role dispatch is blocked.", 409)
    run = job.get("roleRun")
    require(isinstance(run, dict), "Job has no frozen role settings. Open a reassessment.", 409)
    attempt_id = identifier(attempt_id)
    shape(assignments, STEPS, "role assignments")
    require(assignments, "Select at least one role.")
    prior = run["attempts"].get(attempt_id)
    if isinstance(job.get("attempts"), list) and job["attempts"]:
        latest = job["attempts"][-1]
        require(latest.get("id") == attempt_id and latest.get("status") in {"queued", "running"},
                "A current active attempt is required.", 409)
    actors = {}
    for role, actor in assignments.items():
        chosen = run["roles"][role]
        check_retirement(ctx, role, chosen)
        require(isinstance(actor, dict), "Verified role principal required.")
        controller = identifier(actor.get("controller"))
        actor_id = identifier(actor.get("id"))
        kind = choice(actor.get("kind"), ("human", "agent", "service"), "actor kind")
        scope = chosen["settings"]["eligible_controllers"]
        require(not scope or controller in scope, "Controller outside the frozen role profile.", 403)
        # Only the local campaign precondition can supply authenticated decision actors.
        commissioned = getattr(ctx, "campaign_evaluators", {}).get(role) is actor
        require(commissioned or actor.get("founder") is True or "G04" in actor.get("actions", ()),
                "Report action is not granted.", 403)
        actors[role] = {"id": actor_id, "controller": controller, "kind": kind,
                        **{key: actor[key] for key in ("grantId", "grantRevision")
                           if key in actor and type(actor[key]) in (str, int)}}
        count = sum(role in item["actors"] for key, item in run["attempts"].items() if key != attempt_id)
        require(count < chosen["settings"]["max_attempts"], "Role attempt limit reached.", 409)
    prior_roles = defaultdict(set)
    for attempt in run["attempts"].values():
        for role, actor in attempt["actors"].items():
            prior_roles[("actor", actor["id"])].add(role)
            prior_roles[("controller", actor["controller"])].add(role)
    for role, actor in actors.items():
        prior_roles[("actor", actor["id"])].add(role)
        prior_roles[("controller", actor["controller"])].add(role)
    require(all(len(roles) == 1 for roles in prior_roles.values()),
            "Roles require independent actors and controllers.", 409)
    if prior:
        require(prior["actors"] == actors, "Role assignment changed for this attempt.", 409)
        return run
    require(len(run["attempts"]) < 300, "Too many role attempts.", 409)
    queued = job["updated"] if queued_at is None else queued_at
    integer(queued, "attempt queue time", run["frozenAt"], ctx.now)
    return {**run, "latestAttemptId": attempt_id, "attempts": {
        **run["attempts"], attempt_id: {"actors": actors, "claimedAt": ctx.now, "queuedAt": queued}
    }}


def report_value(value, rule, name):
    if rule == "integer":
        return integer(value, name, -(2**63), 2**63 - 1)
    if rule == "boolean":
        require(type(value) is bool, f"Invalid {name}.")
        return value
    if rule == "string":
        require(value is None or isinstance(value, str), f"Invalid {name}.")
        return field({name: value}, name)
    accepted = USES if rule == list(USES) else None
    if rule == "string-list" or accepted:
        return [choice(item, accepted, name) if accepted else field({name: item}, name)
                for item in entries(value, name)]
    return choice(value, rule, name)


def report_content(data, rules, outcome, allow_new):
    if outcome != "reported":
        require("report" not in data, "Supply the disposition and rationale without a role verdict.")
        return None
    required = dict(rules["required"])
    if allow_new:
        required.update(description="string", relation="string")
    allowed = {**required, **rules["optional"]}
    payload = shape(data.get("report"), allowed, "report fields")
    require(required.keys() <= payload.keys(), "Missing required report fields.")
    return {name: report_value(value, allowed[name], name) for name, value in payload.items()}


def evidence_reference(ctx, evidence, revision):
    """Read an exact evidence locator only while the current record permits citation."""
    current = ctx.get("evidence", evidence, optional=True)
    unavailable = {"withdrawn", "restricted", "declined", "excluded", "revoked", "hold"}
    if not evidence_right(current, "cite", ctx.now) or current.get("status") in unavailable:
        return None
    old = ctx.get("evidence", evidence, revision, optional=True)
    if (not old or old.get("authenticated") is not True or old.get("status") in unavailable
            or old.get("rights", {}).get("cite") is not True
            or any(old.get(key) != current.get(key) for key in ("edition", "digest"))):
        return None
    return {"id": evidence, "revision": revision, "edition": old.get("edition"),
            "digest": old.get("digest"), "locator": old.get("locator")}


def evidence_list(ctx, job, data):
    refs = id_list(data.get("evidence", []), "evidence")
    result = []
    for key in refs:
        selected = job.get("roleEvidence", {}).get(key)
        require(type(selected) is int and selected > 0, "Evidence is outside the job scope.", 409)
        row = evidence_reference(ctx, key, selected)
        require(row is not None, "Evidence is unavailable for citation.", 409)
        result.append(row)
    return result


def check_report_evidence(step, payload, evidence):
    if payload is None or step not in {"submit", "assess"}:
        return
    available = {item["id"]: item for item in evidence}
    if step == "submit":
        cited = available.get(payload["evidence"])
        require(cited and payload["locator"] == cited["locator"],
                "The submission must cite its exact permitted evidence location.", 409)
    else:
        support = set(payload["supporting_evidence"])
        contrary = set(payload["contrary_evidence"])
        require((support | contrary) <= available.keys() and not (support & contrary),
                "The assessment references unavailable or conflicting evidence.", 409)
        require(payload["verdict"] != "supported" or support,
                "A supported finding requires evidence.", 409)


def observed_usage(value):
    if value is None:
        return None
    shape(value, ("receiptId", "unit", "amount"), "usage")
    return {"receiptId": identifier(value.get("receiptId")), "unit": identifier(value.get("unit")),
            "amount": integer(value.get("amount"), "usage amount")}


def observed_quota(value, ctx):
    if value is None:
        return None
    keys = ("windowId", "accountRef", "start", "end", "observedAt", "unit", "before", "after")
    shape(value, keys, "quota observation")
    require(set(keys) == value.keys(), "Incomplete quota observation.")
    start = integer(value["start"], "window start")
    end = integer(value["end"], "window end", start + 1)
    integer(value["observedAt"], "quota observation time", start, min(end, ctx.now))
    for key in ("before", "after"):
        if value[key] is not None:
            integer(value[key], key)
    for key in ("windowId", "accountRef", "unit"):
        identifier(value[key])
    return value


def submit(ctx, data):
    shape(data, ("jobId", "jobRevision", "attemptId", "step", "outcome", "rationale", "report",
                 "evidence", "unresolved", "effects", "usage", "quota"), "role report")
    job = ctx.get("job", identifier(data.get("jobId")))
    attempt_id = identifier(data.get("attemptId"))
    step = choice(data.get("step"), tuple(step for steps in STEPS.values() for step in steps), "role step")
    role = next(role for role, steps in STEPS.items() if step in steps)
    run = job.get("roleRun") or {}
    attempts = run.get("attempts", {})
    assignment = attempts.get(attempt_id, {})
    actor = assignment.get("actors", {}).get(role)
    require(actor and actor["id"] == ctx.user and actor["controller"] == ctx.actor.get("controller")
            and actor["kind"] == ctx.actor.get("kind"), "Only the assigned role actor can report.", 403)
    key = "role-report-" + digest([ctx.domain, job["id"], attempt_id, step])
    previous = ctx.get("role_report", key, optional=True)
    binding = digest({name: value for name, value in data.items() if name != "jobRevision"})
    if previous:
        require(previous["binding"] == binding, "A different report already exists for this step.", 409)
        return {"reportId": key, "revision": previous["revision"], "reused": True}
    require(integer(data.get("jobRevision"), "job revision", 1) == job["revision"], "Job revision changed.", 409)
    outcome = choice(data.get("outcome"), OUTCOMES, "outcome")
    job_attempts = job.get("attempts")
    latest = (job_attempts[-1].get("id") if isinstance(job_attempts, list) and job_attempts
              else run.get("latestAttemptId"))
    current = (latest == attempt_id and job.get("status") == "running"
               and not (job.get("stopRequested") or job.get("hold") or job.get("withdrawn"))
               and ctx.now < job.get("windowEnd", 2**63 - 1))
    usage = observed_usage(data.get("usage"))
    quota = observed_quota(data.get("quota"), ctx)
    if not current:
        require(outcome in {"cancelled", "failed"} and (usage is not None or quota is not None)
                and not (data.get("evidence") or data.get("effects")),
                "Closed attempts accept only late usage or quota observations.", 409)
    chosen = run["roles"][role]
    allow_new = step == "submit" and job.get("roleAllowNew") is True
    payload = report_content(data, chosen["schema"][step], outcome, allow_new)
    evidence = evidence_list(ctx, job, data)
    check_report_evidence(step, payload, evidence)
    unresolved = [field({"action": value}, "action", 1000)
                  for value in entries(data.get("unresolved", []), "unresolved actions")]
    require(outcome not in {"missing-evidence", "unresolved"} or unresolved, "Supply an unresolved action.")
    effects = id_list(data.get("effects", []), "effects")
    require(outcome == "reported" or not effects, "Only a completed report can reference effects.")
    require(all(effect in job.get("roleEffects", []) for effect in effects),
            "An effect is outside the job scope.", 409)
    row = ctx.save("role_report", key, {
        "status": outcome, "binding": binding, "jobId": job["id"], "jobRevision": job["revision"],
        "attemptId": attempt_id, "step": step, "role": role, "actor": actor,
        "rationale": field(data, "rationale"), "report": payload, "evidence": evidence,
        "unresolved": unresolved, "effects": effects, "usage": usage, "quota": quota, "late": not current,
        **report_context(job, chosen, assignment, ctx.now),
    })
    return {"reportId": row["id"], "revision": row["revision"], "reused": False}


def report_context(job, chosen, assignment, reported_at):
    return {
        "startedAt": assignment["claimedAt"], "reportedAt": reported_at,
        "waitingSeconds": assignment["claimedAt"] - assignment["queuedAt"],
        "elapsedSeconds": integer(reported_at - assignment["claimedAt"], "elapsed seconds"),
        "settingsId": chosen["settingsId"], "roleRevision": chosen["revision"],
        "guideId": chosen["guide"]["id"], "guideRevision": chosen["guide"]["revision"],
        "schemaRevision": chosen["schemaRevision"], "policyId": chosen["settings"]["policy_id"],
        "policyRevision": chosen["policyRevision"], "model": chosen["settings"]["model"],
        "sourcePolicy": chosen.get("sourcePolicy"), "sourcePolicyRevision": chosen.get("sourcePolicyRevision"),
        "provider": chosen["settings"]["provider"], "upstream": job.get("roleUpstream", []),
        "subjectId": job.get("subjectId"), "subjectRevision": job.get("subjectRevision"),
        "priorDecisionId": job.get("decisionId"),
    }


def runner_attempts(ctx, job):
    from v1_workers import effect_state, reservation_for

    rows = {}
    for attempt in job.get("attempts", []):
        key = attempt["id"]
        row = {"attemptId": key, "pulse": ctx.get("runner_pulse", key, optional=True),
               "receipt": ctx.get("runner_report", key, optional=True)}
        if job.get("kind") == "acquisition":
            hold = reservation_for(ctx, job, attempt, optional=True)
            row.update(status=attempt["status"], effectState=effect_state(attempt),
                       usageState=hold["status"] if hold else "missing",
                       actual=hold.get("actual") if hold else None,
                       reservationId=hold["id"] if hold else None)
        rows[key] = row
    return rows


def runner_author_report(ctx, job, attempt, assignment, observation, key):
    """Project a bound W10 observation with canonical result and usage receipts."""
    receipt = observation["receipt"]
    actor = assignment["actors"]["author"]
    if (job.get("kind") != "acquisition" or not receipt or not receipt.get("authorReport", True)
            or receipt.get("worker") != actor["id"] or receipt.get("jobId") != job["id"]):
        return None
    result_id = (job.get("result") or {}).get("resultId")
    result = ctx.get("result", result_id, optional=True) if result_id else None
    if not (result and result.get("jobId") == job["id"] and result.get("attemptId") == attempt["id"]
            and attempt["status"] == "completed"):
        result = None

    evidence, unresolved, effects = [], [], []
    if result:
        outcome = "reported" if result["claims"] else "missing-evidence"
        effects = [result["id"]]
        evidence = [{"id": ref, "revision": revision} for ref, revision in result["evidenceRevisions"].items()]
        if result["gaps"]:
            unresolved = ["Review the gaps in the acquisition result."]
    elif attempt["status"] == "stopped" or receipt.get("code") == "interrupted":
        outcome = "cancelled"
    else:
        outcome = "failed"

    usage = None
    if observation["usageState"] == "settled":
        # W06 commissions only request-denominated capacity, including offline modes.
        usage = {"receiptId": observation["reservationId"], "unit": "requests", "amount": observation["actual"]}
    return {**report_context(job, job["roleRun"]["roles"]["author"], assignment, receipt["updated"]),
            "id": key, "attemptId": attempt["id"], "step": "submit", "role": "author", "actor": actor,
            "status": outcome, "report": None, "evidence": evidence, "unresolved": unresolved,
            "effects": effects, "usage": usage, "quota": None, "provider": job["provider"], "source": "runner",
            "resultId": result["id"] if result else None,
            "late": receipt.get("jobStatus") == "stopped"}


def usage_totals(rows):
    receipts, conflicts = {}, set()
    for row in rows:
        usage = row.get("usage")
        if usage is None:
            continue
        key = (row["provider"], usage["receiptId"])
        value = (usage["unit"], usage["amount"])
        if key in receipts and receipts[key] != value:
            conflicts.add(key)
        receipts[key] = value
    totals = defaultdict(lambda: defaultdict(int))
    for (provider, key), (unit, amount) in receipts.items():
        if (provider, key) not in conflicts:
            totals[provider][unit] += amount
    return {"byProviderAndUnit": {key: dict(value) for key, value in totals.items()},
            "missingReports": sum(row.get("usage") is None for row in rows),
            "conflictingReceipts": [{"provider": provider, "receiptId": key}
                                    for provider, key in sorted(conflicts)]}


def group(groups, name, value, report_id):
    groups[name][value].append(report_id)


def summary(ctx, data):
    job = ctx.get("job", identifier(data.get("id")))
    require(ctx.admin or job["owner"] == ctx.user, "Record unavailable.", 404)
    run = job.get("roleRun") or {}
    runner = runner_attempts(ctx, job)
    attempts = {attempt["id"]: attempt for attempt in job.get("attempts", [])}
    # Use the known bounded attempt/step keys. Avoid a full report scan per job.
    rows = []
    pending = []
    for attempt_id, assignment in run.get("attempts", {}).items():
        for role, actor in assignment["actors"].items():
            for step in STEPS[role]:
                key = "role-report-" + digest([ctx.domain, job["id"], attempt_id, step])
                row = ctx.get("role_report", key, optional=True)
                if row is None and step == "submit" and attempt_id in runner:
                    row = runner_author_report(ctx, job, attempts[attempt_id], assignment, runner[attempt_id], key)
                if row:
                    rows.append(row)
                else:
                    pending.append({"attemptId": attempt_id, "step": step, "actorId": actor["id"]})
    groups = {key: defaultdict(list) for key in
              ("outcome", "verdict", "unresolved", "evidenceLocation", "effect", "actor", "quotaWindow")}
    views, observations = [], []
    for row in rows:
        report_id = row["id"]
        group(groups, "outcome", row["status"], report_id)
        verdict = (row["report"] or {}).get("verdict")
        if verdict:
            group(groups, "verdict", verdict, report_id)
        group(groups, "actor", row["actor"]["id"], report_id)
        for action in row["unresolved"]:
            group(groups, "unresolved", action, report_id)
        for effect in row["effects"]:
            group(groups, "effect", effect, report_id)
        evidence = []
        for ref in row["evidence"]:
            visible = evidence_reference(ctx, ref["id"], ref["revision"])
            if visible:
                evidence.append(visible)
                group(groups, "evidenceLocation", visible["locator"] or visible["id"], report_id)
        if row["quota"] is not None:
            quota = row["quota"]
            group(groups, "quotaWindow", canonical([row["provider"], quota["accountRef"], quota["windowId"]]),
                  report_id)
            observations.append({**quota, "provider": row["provider"], "reportId": report_id})
        views.append({key: row.get(key) for key in (
            "id", "status", "step", "role", "actor", "attemptId", "elapsedSeconds", "waitingSeconds",
            "late", "settingsId", "guideId", "guideRevision", "schemaRevision", "policyId", "policyRevision",
            "sourcePolicy", "sourcePolicyRevision", "model", "provider", "unresolved", "effects", "upstream",
            "startedAt", "reportedAt", "usage")
        } | {"verdict": verdict, "evidence": evidence,
             "unavailableEvidence": len(row["evidence"]) - len(evidence)}
          | {key: row[key] for key in ("source", "resultId") if key in row})
    providers = defaultdict(list)
    for role, chosen in run.get("roles", {}).items():
        providers[chosen["settings"]["provider"]].append(role)
    return {"jobId": job["id"], "jobRevision": job["revision"], "settingsDigest": run.get("settingsDigest"),
            "legacySettingsUnknown": not bool(run), "reports": views, "pendingReports": pending,
            "runner": list(runner.values()),
            "groups": groups, "callUsage": usage_totals(rows), "accountQuotaObservations": observations,
            "missingQuotaObservations": sum(row["quota"] is None for row in rows),
            "providerRoles": dict(providers), "upstream": job.get("roleUpstream", [])}


def handle(ctx, data):
    """Execute one private operation through an authorized V1 Context."""
    handlers = {"G01": show, "G02": compare, "G03": revise, "G04": submit, "G05": summary}
    require(ctx.op in handlers, "Role operation unavailable.", 404)
    require(ctx.admin or ctx.op in ctx.actor.get("actions", ()), "Action not granted.", 403)
    return handlers[ctx.op](ctx, data)

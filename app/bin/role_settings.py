"""Resolve private acquisition settings and check reports without running roles.

Guides are UTF-8 Markdown files in the config file's sibling ``guides``
directory. The revision is SHA-256 of the UTF-8 canonical JSON of the returned
``run`` and ``roles`` entries (sorted keys, compact separators, literal Unicode).
Persist this snapshot for a running job and reuse it on resume. Resolve new
settings only when preparing a new run or reassessment. The service checks
report identifiers, evidence, permissions and decisions against the live case.
"""

from hashlib import sha256
import json
from pathlib import Path
import re

import yaml
from yaml.events import AliasEvent

from live_provider import LIVE


_ROLE_STEPS = {
    "author": ("submit",),
    "reviewer": ("assess",),
    "validator": ("source_decision", "content_decision"),
}
_SETTING_VALUES = {
    "provider": LIVE,
    "model": ("provider-default",),
    "effort": ("low", "medium", "high"),
    "report_language": ("fr",),
}
_REPORT_FIELDS = {
    "submit": {
        "subject": str,
        "subject_title": str,
        "subject_type": str,
        "predicate": str,
        "claim": str,
        "evidence": str,
        "locator": str,
        "uncertainty": str,
    },
    "assess": {
        "verdict": ("supported", "contradicted", "insufficient", "ambiguous"),
        "supporting_evidence": list,
        "contrary_evidence": list,
        "rationale": str,
    },
    "source_decision": {
        "verdict": ("allow", "hold"),
        "permitted_uses": list,
        "restrictions": list,
        "rationale": str,
    },
    "content_decision": {
        "verdict": ("approve", "changes", "reject", "hold"),
        "assessment_id": str,
        "affected_subjects": list,
        "rationale": str,
    },
}
_GUIDE_ID = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")
# Spell out whitespace so Python and JSON Schema regex engines agree.
_NONBLANK = r"[^\u0009-\u000d\u0020\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff]"


class _StrictSafeLoader(yaml.SafeLoader):
    def compose_node(self, parent, index):
        event = self.peek_event()
        if isinstance(event, AliasEvent) or event.anchor is not None or event.tag is not None:
            raise ValueError("YAML aliases, anchors and explicit tags are unsupported.")
        return super().compose_node(parent, index)

    def construct_mapping(self, node, deep=False):
        if not isinstance(node, yaml.MappingNode):
            raise ValueError("Expected a YAML mapping.")
        mapping = {}
        for key_node, value_node in node.value:
            if key_node.tag != "tag:yaml.org,2002:str":
                raise ValueError("YAML keys must be strings. Merge keys are unsupported.")
            key = key_node.value
            if key in mapping:
                raise ValueError("Duplicate YAML mapping key.")
            mapping[key] = self.construct_object(value_node, deep=deep)
        return mapping


def _check_keys(value, required, location, optional=()):
    if not isinstance(value, dict):
        raise ValueError(f"{location} must be a mapping.")
    missing = set(required) - value.keys()
    if missing:
        raise ValueError(f"{location} is missing: {', '.join(sorted(missing))}.")
    if value.keys() - set(required) - set(optional):
        raise ValueError(f"{location} contains unexpected keys.")


def _check_settings(settings, location):
    for key, accepted in _SETTING_VALUES.items():
        if key in settings and settings[key] not in accepted:
            raise ValueError(f"Unsupported {key} in {location}.")


def _read_guide(directory, guide_id, role):
    from storage_path import storage_path

    if not isinstance(guide_id, str) or not _GUIDE_ID.fullmatch(guide_id):
        raise ValueError(f"Invalid instruction guide ID for {role}.")
    try:
        path = storage_path(directory / f"{guide_id}.md", relative=True)
        if not path.is_file():
            raise ValueError(f"Expected a regular instruction guide for {role} in config/guides.")
        instructions = path.read_bytes().decode("utf-8")
    except (OSError, UnicodeError, RuntimeError, ValueError):
        raise ValueError(f"Cannot read the UTF-8 instruction guide for {role}.") from None
    if not re.search(_NONBLANK, instructions):
        raise ValueError(f"Empty instruction guide for {role}.")
    return instructions


def load(path: Path) -> dict:
    """Return the JSON-ready effective configuration, with its revision."""
    from storage_path import storage_path

    path = storage_path(path, relative=True)
    try:
        config = yaml.load(path.read_text(encoding="utf-8"), Loader=_StrictSafeLoader)
    except (OSError, UnicodeError, yaml.YAMLError, RecursionError):
        raise ValueError("Cannot read the config as a single UTF-8 YAML document.") from None

    _check_keys(config, ("version", "defaults", "run", "roles"), "config")
    if type(config["version"]) is not int or config["version"] != 1:
        raise ValueError("Expected config version 1.")

    defaults = config["defaults"]
    _check_keys(defaults, _SETTING_VALUES, "defaults")
    _check_settings(defaults, "defaults")

    run = config["run"]
    _check_keys(run, ("max_topics", "dispatch_seconds"), "run")
    for key, value in run.items():
        if type(value) is not int or value < 1:
            raise ValueError(f"run.{key} must be a positive integer.")

    _check_keys(config["roles"], _ROLE_STEPS, "roles")
    guide_directory = path.parent / "guides"
    guides = {}
    roles = {}
    for role, steps in _ROLE_STEPS.items():
        settings = config["roles"][role]
        _check_keys(settings, ("instructions", "reports"), role, optional=_SETTING_VALUES)
        _check_settings(settings, role)
        reports = settings["reports"]
        _check_keys(reports, steps, f"{role}.reports")
        resolved_reports = {}
        for step in steps:
            fields = reports[step]
            expected = list(_REPORT_FIELDS[step])
            if (not isinstance(fields, list) or not all(isinstance(field, str) for field in fields)
                    or sorted(fields) != sorted(expected)):
                raise ValueError(f"{role}.reports.{step} must list each required field exactly once.")
            resolved_reports[step] = expected

        guide_id = settings["instructions"]
        if not isinstance(guide_id, str) or guide_id not in guides:
            instructions = _read_guide(guide_directory, guide_id, role)
            guides[guide_id] = instructions
        roles[role] = {
            **{key: settings.get(key, value) for key, value in defaults.items()},
            "instructions": guides[guide_id],
            "guide": guide_id,
            "guide_revision": sha256(guides[guide_id].encode()).hexdigest(),
            "schema_revision": sha256(json.dumps({step:schema(step) for step in resolved_reports},
                                                  sort_keys=True).encode()).hexdigest(),
            "reports": resolved_reports,
        }

    snapshot = {"run": run, "roles": roles}
    serialized = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return {"revision": sha256(serialized.encode("utf-8")).hexdigest(), **snapshot}


def schema(step: str, *, allow_new=False) -> dict:
    """Return a fresh JSON Schema with all report fields required."""
    if not isinstance(step, str) or step not in _REPORT_FIELDS:
        raise ValueError("Unknown report step.")

    properties = {}
    fields = _REPORT_FIELDS[step].copy()
    if step == "submit" and allow_new:
        fields.update(description=str, relation=str)
    for name, field_type in fields.items():
        text = {"type": "string", "minLength": 1, "pattern": _NONBLANK}
        if field_type is str:
            properties[name] = text
        elif field_type is list:
            if step == "source_decision" and name in ("permitted_uses", "restrictions"):
                text = {"type":"string", "enum":["discover","store","model","read","reference","quote","export"]}
            properties[name] = {"type": "array", "items": text}
        else:
            properties[name] = {"type": "string", "enum": list(field_type)}

    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def _matches(value, rule):
    if rule["type"] == "array":
        return isinstance(value, list) and all(_matches(item, rule["items"]) for item in value)
    if not isinstance(value, str):
        return False
    if "enum" in rule:
        return value in rule["enum"]
    return re.search(rule["pattern"], value) is not None


def validate(step: str, report: dict, *, allow_new=False) -> None:
    """Raise ValueError on an invalid report. Check context in the service."""
    properties = schema(step, allow_new=allow_new)["properties"]
    _check_keys(report, properties, step)
    for name, rule in properties.items():
        if not _matches(report[name], rule):
            raise ValueError(f"Invalid field {step}.{name}.")

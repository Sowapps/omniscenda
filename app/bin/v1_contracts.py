"""Validate the request against the published top-level contract before domain handling."""
import json
from pathlib import Path
import re

from v1_core import require


class DecimalText(str):
    """Preserve decimal digits for nested handlers and retain the input token's type."""


class TransportValidation:
    def __init__(self, path, operations):
        manifest = json.loads(Path(path).read_text(encoding="utf-8"))
        self.rows = manifest["operations"]
        if manifest["version"] != "1.0" or self.rows.keys() != operations.keys():
            raise RuntimeError("Operation contract catalogue differs.")
        for operation, row in self.rows.items():
            if any(row[key] != operations[operation][key] for key in ("command", "route", "access")):
                raise RuntimeError(f"Operation contract registration differs: {operation}")

    def check_and_bind(self, message, data):
        """Check the wire object and bind paths before the existing decode conversions."""
        op = message["op"]
        if op in ("login", "logout"):
            return data
        row = self.rows[op]
        if message.get("cli") or "path" not in message:
            validate(row["input"], data)
            return data

        path = message.get("path", {})
        require(set(path) == set(row.get("path", ())), "Invalid path bindings.")
        bindings = row.get("pathBindings", {})
        bound = dict(data)
        for name, value in path.items():
            target = bindings.get(name, name)
            require(name not in data or data[name] == value, "Conflicting path parameter.")
            require(target not in data or data[target] == value, "Conflicting path parameter.")
            bound.pop(name, None)
            bound.pop(target, None)

        checked = bound.copy()
        if (row["route"] or "").startswith("GET "):
            require(all(type(value) is str for value in bound.values()), "Invalid query parameter.")
            query = row["query"]
            require(bound.keys() <= query["properties"].keys(), "Unexpected input field.")
            checked = {}
            for name, value in bound.items():
                kind = query["properties"][name]["type"]
                if kind == "integer":
                    require(re.fullmatch(r"[0-9]+", value), "Invalid query parameter.")
                    checked[name] = int(value)
                elif kind == "boolean":
                    require(value in ("true", "false"), "Invalid query parameter.")
                    checked[name] = value == "true"
                else:
                    checked[name] = value
            validate(query, checked)
        for name, value in path.items():
            target = bindings.get(name, name)
            bound[target] = checked[target] = value
        validate(row["input"], checked)
        return bound


def validate(schema, data):
    properties = schema["properties"]
    require(data.keys() <= properties.keys(), "Unexpected input field.")
    require(set(schema["required"]) <= data.keys(), "Required input field missing.")
    require(all(matches(properties[name], value) for name, value in data.items()), "Invalid input field type.")


def matches(rule, value):
    if "anyOf" in rule:
        return any(matches(option, value) for option in rule["anyOf"])
    kinds = rule.get("type")
    allowed = kinds if isinstance(kinds, list) else [kinds]
    types = {"string": str, "integer": int, "number": (int, float), "null": type(None),
             "object": dict, "array": list, "boolean": bool}
    if kinds is not None and not any(type(value) in (
            types[kind] if isinstance(types[kind], tuple) else (types[kind],)) for kind in allowed):
        return False
    if "const" in rule and (type(value) is not type(rule["const"]) or value != rule["const"]):
        return False
    if "enum" in rule and value not in rule["enum"]:
        return False
    if "pattern" in rule and not re.fullmatch(rule["pattern"], value):
        return False
    return True

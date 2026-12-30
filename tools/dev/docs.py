"""Look up an operation or view and verify documentation against product registries."""
import argparse
import ast
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
CONFIG = ROOT / "app/config"


def load(name):
    def unique(pairs):
        data = dict(pairs)
        if len(data) != len(pairs):
            raise ValueError(f"Duplicate key in {name}")
        return data
    return json.loads((CONFIG / name).read_text(), object_pairs_hook=unique)


def acquisition_scenarios():
    page = DOCS / "governance/acquisition.md"
    if not page.is_file():
        return ["Missing acquisition acceptance scenarios"]
    cases = re.findall(r"^\|.*\| ([a-z0-9-]+)\.(test_[a-z0-9_]+) \|$", page.read_text(), re.M)
    errors = []
    rows = [line for line in page.read_text().splitlines() if line.startswith("| ") and not line.startswith("| ---")]
    if len(set(cases)) < 28 or len(set(cases)) != len(cases) or len(cases) != len(rows)-1:
        errors.append("Incomplete or duplicate acquisition acceptance cases")
    for suite in {name for name, _ in cases}:
        path = ROOT / "app/tests" / f"v1-{suite}.py"
        functions = {n.name for n in ast.walk(ast.parse(path.read_text()))
                     if isinstance(n, ast.FunctionDef)} if path.is_file() else set()
        for name, test in cases:
            if name == suite and test not in functions:
                errors.append(f"Missing acquisition regression {name}.{test}")
    return errors


def check(ops, schemas, views):
    subprocess.run([sys.executable, "-IB", str(ROOT / "tools/dev/spec-integrity.py")],
                   cwd=ROOT, check=True)
    errors = acquisition_scenarios()
    if not (ROOT / "notes/history/reconciliation.md").is_file():
        errors.append("Missing historical reconciliation")
    for path in ["README.md", "specifications/current/README.md",
                 "specifications/target/README.md", "project/README.md",
                 "governance/README.md", "design/README.md", "guides/README.md",
                 "project/requirements.md",
                 "design/storage.md", "decisions/recovered.md", "specifications/current/wiki.md"]:
        if not (DOCS / path).is_file():
            errors.append(f"Missing docs/{path}")
    for name, prefix, count in (("project/requirements.md", "F", 41),
                                ("decisions/recovered.md", "D", 31)):
        page = DOCS / name
        if page.is_file():
            cells = [line.split("|")[1] for line in page.read_text().splitlines() if line.startswith("|")]
            keys = re.findall(r"\b" + prefix + r"\d{2}\b", " ".join(cells))
            for number in range(1, count + 1):
                key = f"{prefix}{number:02d}"
                if keys.count(key) != 1:
                    errors.append(f"{name} must account for {key} exactly once")
    if ops.keys() != schemas.keys():
        errors.append("Contract IDs differ between parameters and registry")
    for key, op in ops.items():
        spec = schemas.get(key, {})
        if (op.get("access") not in {"public", "local", "actor"} or not op.get("command")
            or any(spec.get(k) != op.get(k) for k in ("access", "command", "route"))
            or not op.get("input") or not op.get("output")
            or not all(isinstance(spec.get(k), dict) for k in ("input", "response"))
            or (op["access"] == "local" and op["route"])):
            errors.append(f"Incomplete or inconsistent contract {key}")
    for field in ("route", "command"):
        values = [op[field] for op in ops.values() if op[field]]
        if len(set(values)) != len(values):
            errors.append(f"Duplicate {field}")
    paths = set()
    for view in views:
        if (view["path"] in paths or type(view.get("session")) is not bool
            or not all(view.get(k) for k in ("fr", "en", "ops")) or set(view["ops"]) - ops.keys()):
            errors.append(f"Inconsistent view {view['path']}")
        paths.add(view["path"])
    for directory in [ROOT, DOCS, ROOT / "notes/history", ROOT / "notes/handover", ROOT / "notes", ROOT / "app", ROOT / "app/manual", ROOT / "app/catalogue",
                      ROOT / "tools/dev", ROOT / "scripts/dev", ROOT / "scripts/dev/agents", ROOT / "knowledges"]:
        for page in directory.glob("**/*.md" if directory == DOCS else "*.md"):
            content = page.read_text()
            for link in re.findall(r"\]\(([^) ]+)\)", content):
                url = urlsplit(link)
                if url.scheme or url.netloc or url.path.startswith("/") or not (url.path or url.fragment):
                    continue
                target = (page.parent / unquote(url.path)).resolve() if url.path else page
                if not target.is_relative_to(ROOT) or (not target.is_file() and not (url.path.endswith("/") and target.is_dir())):
                    errors.append(f"{page.relative_to(ROOT)} links to missing {link}")
                elif directory in (DOCS, ROOT / "notes") and target.suffix == ".md" and url.fragment:
                    headings = re.findall(r"^#+ (.+)$", target.read_text(), re.M)
                    anchors = {re.sub(r"[^\w -]", "", h.lower()).strip().replace(" ", "-") for h in headings}
                    if unquote(url.fragment) not in anchors:
                        errors.append(f"{page.relative_to(ROOT)} links to missing heading {link}")
    if errors:
        sys.exit("\n".join(errors))
    print(f"PASS {len(ops)} operations, {sum(bool(v['route']) for v in ops.values())} HTTP bindings, "
          f"{len(views)} views and local document links")


def find(query, ops, schemas, views):
    needle = query.casefold()
    matches = {key: op for key, op in ops.items()
               if any(needle in (value or "").casefold() for value in (key, op["command"], op["route"]))}
    pages = []
    direct = set(matches)
    for view in views:
        if any(needle in view[k].casefold() for k in ("path", "en", "fr")):
            pages.append(view)
            matches.update({k: ops[k] for k in view["ops"]})
        elif direct.intersection(view["ops"]):
            pages.append(view)
    if not matches and not pages:
        sys.exit("No matching operation or view")
    print(json.dumps({"operations": {k: dict(v, schema=schemas[k]) for k, v in matches.items()},
                      "views": pages}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check", "find"])
    parser.add_argument("query", nargs="?")
    args = parser.parse_args()
    base, extensions = load("operations.json"), load("extensions.json")
    if set(base) & set(extensions):
        sys.exit("Duplicate extension IDs")
    data = base | extensions, load("parameters.json")["operations"], load("views.json")
    if args.action == "check":
        check(*data)
        subprocess.run([sys.executable, "-IB", ROOT/"scripts/dev/agents/continuity.py"], check=True)
    elif args.query:
        find(args.query, *data)
    else:
        parser.error("Provide an operation ID, command, route or view")

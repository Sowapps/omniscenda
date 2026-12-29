"""Append one scoped observation, rule, question or checkpoint safely in one invocation.

python3 -IB scripts/dev/tracking/note.py --help
Supply a JSON object on stdin. The ISO date, heading and evidence are required.
Optional checkpoint updates the latest line in state.md. Supply an ID and either
rule or open for a new index row. Preserve actual questions with their answers.
Never use a note to approve a plan or to close an existing register row.
"""
import argparse
from contextlib import redirect_stdout
from datetime import date
import fcntl
import io
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import continuity as c


def check(mode, paths=()):
    output = io.StringIO()
    with redirect_stdout(output):
        c.check(mode, paths)
    return output.getvalue().splitlines()[0]


def prepare(data):
    c.require(isinstance(data, dict) and set(data) <=
              {"date", "heading", "evidence", "checkpoint", "rule", "open", "id"}, "Invalid note fields")
    c.require(all(isinstance(v, str) and v.strip() and len(v) <= 20000 for v in data.values()), "Invalid text")
    stamp = date.fromisoformat(data["date"]).isoformat()
    title = data["heading"]
    body = data["evidence"].strip()
    c.require(re.fullmatch(r"[a-zA-Z0-9]+(?:[ -][a-zA-Z0-9]+)*", title)
              and not re.search(r"^##? ", body, re.M), "Invalid heading or nested section")
    kind = set(data) & {"rule", "open"}
    c.require(len(kind) <= 1 and bool(kind) == ("id" in data), "Supply one register type with ID")
    for key in ("checkpoint", "rule", "open"):
        if key in data:
            c.require(not re.search(r"[|\r\n]", data[key]), "Use a single line without table delimiters")
    anchor = title.lower().replace(" ", "-")
    file = f"docs/evidence/{stamp}-notes.md"
    link = file[5:] + "#" + anchor
    record = f"## {title}\n\n{body}"
    existing = c.read(file).decode() if (c.ROOT / file).exists() else ""
    if any(t.lower().replace(" ", "-") == anchor for t in re.findall(r"^## (.+)$", existing, re.M)):
        old = c.section(f"[source]({link})", {file:existing.encode()})
        c.require(old == body, "Conflicting note. Use a new heading for a correction")
        if kind:
            status, text, ref, _ = c.parse(c.read(c.INDEX))[data["id"]]
            c.require(text == data[next(iter(kind))] and link in ref and
                      (status == "standing") == ("rule" in data), "Register differs")
        return {}
    edits = {file:(existing or "# Supervision notes · " + stamp + "\n") + "\n" + record + "\n"}
    if kind:
        key = data["id"]
        c.require(re.fullmatch(r"[A-Z]+-[0-9]+", key), "Invalid register ID")
        status = "standing" if "rule" in data else "open"
        text = data[next(iter(kind))]
        index = c.read(c.INDEX).decode()
        c.require(key not in c.parse(index.encode()), "Existing ID requires a specific transition")
        row = f"| {key} | {status} | {text} | [source]({link}) | - |"
        sep = c.HEADER + "\n| --- | --- | --- | --- | --- |"
        index = index.replace(sep, sep + "\n" + row, 1)
        if status == "open":
            marker = "| Priority | Outstanding outcome | First step or dependency |\n| --- | --- | --- |"
            c.require(marker in index, "Missing queue")
            index = index.replace(marker, marker + f"\n| Open · {key} | [{title}]({link}) | {text} |", 1)
        edits[c.INDEX] = index
    if "checkpoint" in data:
        state = c.read("docs/state.md").decode()
        marker = "**Latest checkpoint** "
        state = "\n".join(line for line in state.split("\n") if not line.startswith(marker))
        header, rest = state.split("\n", 1)
        edits["docs/state.md"] = f"{header}\n\n{marker}[{title}]({link}). {data['checkpoint']}\n" + rest.lstrip("\n")
    return {path: text.encode() for path, text in edits.items()}


def save(data, apply):
    c.require(c.ROOT.resolve() == c.ROOT, "Unsafe private root")
    lock = os.open(c.ROOT, os.O_DIRECTORY)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        check("handoff")
        edits = prepare(data)
        if not edits:
            return "Already recorded"
        manifest = c.read("MANIFEST.json")
        before = {name:c.read(name) if (c.ROOT / name).exists() else None for name in edits}
        files = {name:c.read(name) for name in json.loads(manifest)
                 if name in c.TRACKED or name in c.FIXED or c.EVIDENCE.fullmatch(name)}
        files.update(edits)
        c.validate(c.parse(files[c.INDEX]), files)
        if not apply:
            return "Preview " + ", ".join(sorted(edits))
        written = []
        try:
            for name, value in edits.items():
                target = c.ROOT / name
                c.require((c.read(name) if target.exists() else None) == before[name], "Concurrent edit")
                c.publish(target, value)
                written.append(name)
                c.require(c.read(name) == value, "Read-back mismatch")
            check("record", list(edits))
        except Exception:
            if c.read("MANIFEST.json") == manifest:
                for name in reversed(written):
                    if c.read(name) == edits[name]:
                        if before[name] is None:
                            (c.ROOT / name).unlink()
                        else:
                            c.publish(c.ROOT / name, before[name])
            raise
        return check("handoff") + " · recorded " + ", ".join(sorted(edits))
    finally:
        os.close(lock)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="commit the note after local checks")
    args = parser.parse_args()
    try:
        print(save(json.load(sys.stdin), args.apply))
    except (ValueError, KeyError, TypeError, OSError) as exc:
        sys.exit(f"Note refused: {exc}")

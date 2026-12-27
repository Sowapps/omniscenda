"""Name everything a reader would lose between two editions of one knowledge. A loss is never normal."""
from collections import Counter
import json
import re

LINK = re.compile(r"\]\((article-[0-9a-f]{24})\)")
NUMBER = re.compile(r"\d+(?:[ \u00a0\u202f]\d{3}(?!\d))*(?:,\d+)?")


def text(record):
    """One passage a line, so that no figure runs into the next one."""
    return "\n".join([record["lead"], *(s["heading"] + "\n" + s["text"] for s in record["sections"]), *(str(f["value"]) for f in record["facts"])])


def numbers(record):
    """How many times each figure is given. One that leaves a passage is missed even when another passage repeats it."""
    return Counter(re.sub(r"\s", " ", n) for n in NUMBER.findall(LINK.sub("]", text(record))))


def links(record):
    return {edge["target"] for edge in record["relations"]} | set(LINK.findall(text(record)))


def address(source):
    return source["url"] or source["locator"].split(" — ")[0]


def shared(record):
    """Addresses that several references use, such as two annexes of one document."""
    return {name for name, count in Counter(map(address, record["sources"])).items() if count > 1}


def sources(record, apart=frozenset()):
    """The title tells apart the references that share an address. A page read again can change its title, so it counts there only."""
    return Counter(address(s) + (" · " + " ".join(s["title"].split()) if address(s) in apart else "") for s in record["sources"])


def compare(old, new):
    """What one subject loses between two editions."""
    measures = [{(f["label"], json.dumps(f["value"], ensure_ascii=False)) for f in r["facts"]} for r in (old, new)]
    lost = [f"measure {label} {value}" for label, value in sorted(measures[0] - measures[1])]
    for name, read in (("link to", links), ("source", lambda record: sources(record, shared(old))), ("figure", numbers)):
        lost += [f"{name} {value}" for value in sorted(read(old) - read(new))]  # A set or a count: what the new one lacks.
    return lost + [f"{field} {old[field]}" for field in ("slug", "title") if old.get(field) and old[field] != new.get(field)]


def forgotten(folder):
    """Statements of the earlier editions of one subject whose figures no longer appear anywhere in the current one."""
    earlier = sorted(folder.glob("revisions/*/record.json"), key=lambda p: int(p.parent.name))
    if not earlier:
        return []
    return forgotten_records(json.loads((folder / "record.json").read_bytes()), (json.loads(path.read_bytes()) for path in earlier))


def forgotten_records(current, earlier):
    known, rows = set(numbers(current)), {}
    for record in earlier:
        address = {s["id"]: s["url"] or s["locator"].split(" — ")[0] for s in record["sources"]}
        for part in [dict(text=record["lead"], refs=record.get("leadRefs", [])), *record["sections"]]:
            for sentence in re.split(r"(?<=[.!?…])\s+", LINK.sub("]", part["text"]).replace("[", "").replace("]", "")):
                if {re.sub(r"\s", " ", n) for n in NUMBER.findall(sentence)} - known and sentence not in rows:
                    rows[sentence] = dict(statement=sentence[:1500], revision=record["revision"], addresses=[a for a in dict.fromkeys(address.get(r, "") for r in part["refs"]) if a.startswith("https://")][:10])
    return list(rows.values())

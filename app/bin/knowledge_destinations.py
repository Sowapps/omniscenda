"""Reviewed destinations travel in exchange metadata, apart from the source prose."""
from collections import defaultdict
from hashlib import sha256
import json
import re
import unicodedata

import catalogue_tree as tree
import v1_links as links
import knowledge_trails as trails
from v1_granularity import KINDS, passages

ID = re.compile(r"subject-[a-f0-9]{24}")
PARENTS = ("is_a", "instance_of")
TRAILS = {"doi", "pmc", "journal", "year", "via", "passage"}


def check(condition, reason="Invalid subject decision"):
    if not condition:
        raise ValueError(reason)


def label(text):
    return isinstance(text, str) and 0 < len(text) <= 300 and text.isprintable() and text.strip() == text


def identity(sense):
    """The reviewed sense is a permanent disambiguator, independent of display names."""
    check(label(sense))
    return "subject-" + sha256(unicodedata.normalize("NFC", " ".join(sense.split())).encode()).hexdigest()[:24]


def pending(dossiers, sense, title=None):
    """Only reuse a published request for that precise sense. Never infer it from the name."""
    if not label(sense):
        return None
    sid = identity(sense)
    if any(d.meta.get("navigation", {}).get("binding") == sid for d in dossiers.values()):
        return None
    refs = [ref for d in dossiers.values()
            if (ref := d.meta.get("navigation", {}).get("references", {}).get(sid)) and not d.withdrawn
            and readable(d)]
    if not refs:
        return None
    current = max(refs, key=lambda r: r["generation"])
    if title is None or title == current["title"]:
        return current["sense"]


def eligible(record, sid, anchor, term, layout=None):
    digest, start, end = anchor
    names = links.Names({sid: dict(proper=True, forms=[term])})
    texts = [t.strip() for t in links.texts(record)]
    return any(links.digest(text) == digest and len(text[:a].encode()) == start and len(text[:b].encode()) == end
               for i, a, b, targets in links.passages(record["id"], record, names, layout)
               for text in [texts[i]])


def validate(nav, record):
    """The public format deliberately has no fields for private research activity."""
    check(isinstance(nav, dict) and nav.keys() <= {"references", "trails", "root", "binding"})
    if "binding" in nav:
        check(ID.fullmatch(nav["binding"]))
    if "root" in nav:
        check(type(nav["root"]) is bool)
    for source, fields in nav.get("trails", {}).items():
        sources = [s for s in record["sources"] if s["id"] == source and s["policy"]["read"] and not s["policy"]["revoked"]]
        check(len(sources) == 1)
        check(isinstance(fields, dict) and fields.keys() <= TRAILS and all(label(v) for v in fields.values()))
        check("via" not in fields or fields["via"] == "europepmc")
        for key, pattern in (("pmc", trails.PMC), ("year", r"[0-9]{4}"), ("doi", trails.DOI)):
            check(key not in fields or re.fullmatch(pattern, fields[key]))
        check("journal" not in fields or trails.public_journal(fields["journal"]))
        check("passage" not in fields or trails.public_locator(fields["passage"], fields.get("pmc")))
        check("://" not in fields.get("doi", ""))
        check("via" not in fields or "pmc" in fields)
        if "pmc" in fields:
            address = trails.consulted(sources[0])
            check(trails.accession(address) == fields["pmc"], "Source and repository do not match")
    for sid, ref in nav.get("references", {}).items():
        check(set(ref) - {"label_generation", "original_title"} == {"sense", "title", "kind", "generation", "name", "anchor", "proof"})
        check("original_title" not in ref or label(ref["original_title"]))
        check(type(ref.get("label_generation", 0)) is int and ref.get("label_generation", 0) >= 0)
        check(identity(ref["sense"]) == sid and label(ref["title"]) and ref["kind"] in (*KINDS, "mention"))
        check(supported(record, ref), "No matching evidence in this edition")
        check(type(ref["generation"]) is int and ref["generation"] > 0)
        check(ref["name"] == "" or label(ref["name"]))
        if ref["anchor"] is not None:
            digest, start, end = ref["anchor"]
            check(digest == ref["proof"]["digest"])
            check(type(start) == type(end) == int and 0 <= start < end)
            matches = [t.strip() for t in links.texts(record) if links.digest(t.strip()) == digest]
            check(len(matches) == 1, "Stale or repeated text")
            raw = matches[0].encode()
            term = raw[start:end].decode()
            check(end <= len(raw) and links.usable(term))
            check(eligible(record, sid, ref["anchor"], term), "Ineligible passage")


def supported(record, ref):
    proof = ref["proof"]
    return (set(proof) == {"digest", "refs"} and any(
        links.digest(p["text"]) == proof["digest"] and p["refs"] == proof["refs"]
        for p in passages(record).values()))


def retained(before, record):
    """Keep decisions only when the supporting text and its sources are unchanged."""
    nav = before.meta.get("navigation", {})
    out = {k: v for k, v in nav.items() if k == "binding"}
    former = before.entry["article"]
    known = {s["id"]: s for s in former["sources"]}
    same = {s["id"] for s in record["sources"] if s == known.get(s["id"])}
    for sid, ref in nav.get("references", {}).items():
        if set(ref["proof"]["refs"]) <= same and supported(record, ref):
            if ref["anchor"]:
                try:
                    validate({"references": {sid: ref}}, record)
                except ValueError:
                    ref = dict(ref, anchor=None)
            out.setdefault("references", {})[sid] = ref
    for sid, trail in nav.get("trails", {}).items():
        if sid in same:
            out.setdefault("trails", {})[sid] = trail
    if "root" in nav and record == former:
        out["root"] = nav["root"]
    return out


def combined_reference(sid, current, incoming):
    """A title belongs to a destination. Its label belongs to this one edge."""
    out = dict(current)
    for field, stamp in (("title", "generation"), ("name", "label_generation")):
        old, new = current.get(stamp, 0), incoming.get(stamp, 0)
        check(new != old or current[field] == incoming[field], "Conflicting decisions for " + sid)
        if new > old:
            out.update({field: incoming[field], stamp: new})
    for field in ("proof", "sense", "kind", "anchor"):
        check(current[field] == incoming[field], "Conflicting decisions for " + sid)
    if "original_title" in incoming:
        check(out.setdefault("original_title", incoming["original_title"]) == incoming["original_title"],
              "Conflicting original names for " + sid)
    return out


def merged(left, right):
    """Independent decisions commute. A concurrent incompatible edit must be adjudicated."""
    out = dict(left)
    for key, value in right.items():
        if key in ("references", "trails"):
            rows = dict(out.get(key, {}))
            for sid, incoming in value.items():
                current = rows.get(sid)
                if current is not None and current != incoming:
                    check(key == "references", "Conflicting decisions for " + sid)
                    incoming = combined_reference(sid, current, incoming)
                rows[sid] = incoming
            out[key] = dict(sorted(rows.items()))
        else:
            check(key not in out or value == out[key], "Conflicting subject " + key)
            out[key] = value
    return out


def graph(dossiers):
    """Resolve references once per edition. Only readable owners can vouch for a subject."""
    pages, subjects, bindings = {}, {}, defaultdict(set)
    hidden = set()
    for key, d in dossiers.items():
        nav = d.meta.get("navigation", {})
        sid = nav.get("binding")
        if d.withdrawn or not (d.row["readable"] if hasattr(d, "row") else readable(d)):
            if sid:
                hidden.add(sid)
            continue
        if sid:
            bindings[sid].add(key)
        group = d.meta["group"]
        pages[key] = dict(title=d.title, group=group, path=[tree.NAVIGATION["_group_label"](part) for part in group.split("/")],
                          parents=[], links={}, related=[], root=nav.get("root", False), trails=nav.get("trails", {}))
        if "naming" in d.meta:
            pages[key]["naming"] = d.meta["naming"]
        for target, ref in nav.get("references", {}).items():
            item = subjects.setdefault(target, dict(title=ref["title"], generation=ref["generation"], incoming=[]))
            if ref["generation"] > item["generation"]:
                item.update(title=ref["title"], generation=ref["generation"])
            elif ref["generation"] == item["generation"]:
                check(item["title"] == ref["title"], "Conflicting subject names")
            item["incoming"].append(key)
    for sid, targets in bindings.items():
        check(len(targets) == 1 and sid not in hidden, "Competing bindings for " + sid)
        subjects.setdefault(sid, dict(incoming=[], generation=1))
    for sid, item in list(subjects.items()):
        targets = bindings[sid]
        if sid in hidden:
            del subjects[sid]
        elif targets:
            item["target"] = next(iter(targets))
            item["title"] = pages[item["target"]]["title"]
        item["incoming"].sort()
    for key, page in pages.items():
        d = dossiers[key]
        refs = d.meta.get("navigation", {}).get("references", {})
        edges = d.row.get("parents", []) if hasattr(d, "row") else parents(d.entry["article"])
        page["parents"] = sorted(set(edges).intersection(pages))
        occupied = d.links.get("texts", {})
        drawn = {row[2] for rows in occupied.values() for row in rows}
        for sid, ref in sorted(refs.items()):
            if sid not in subjects:
                continue
            target = subjects[sid].get("target", sid)
            check(target != key, "Self reference")
            if ref["kind"] in PARENTS:
                if target not in page["parents"]:
                    page["parents"].append(target)
            page["related"].append(dict(id=sid, kind=ref["kind"], name=ref["name"]))
            if ref["anchor"] and target not in drawn:
                digest, start, end = ref["anchor"]
                layout = json.loads(raw) if (raw := d.layout) else None
                if layout and layout["texts"].get(digest):
                    record = d.entry["article"]
                    text = next(t.strip() for t in links.texts(record) if links.digest(t.strip()) == digest)
                    if not eligible(record, sid, ref["anchor"], text.encode()[start:end].decode(), layout):
                        continue
                rows = page["links"].setdefault(digest, [])
                if not any(a < end and start < b for a, b, _ in [*occupied.get(digest, []), *rows]):
                    rows.append([start, end, sid])
                    rows.sort()
                    drawn.add(target)
        check(not page["root"] or not page["parents"], "A root cannot have a parent")
    done = set()
    for key in pages:
        stack, active = [(key, False)], set()
        while stack:
            node, closing = stack.pop()
            if node in done or node not in pages:
                continue
            if closing:
                active.remove(node)
                done.add(node)
            else:
                check(node not in active, "Cyclic parentage")
                active.add(node)
                stack.append((node, True))
                stack.extend((parent, False) for parent in pages[node]["parents"])
    return pages, subjects


def readable(dossier):
    from knowledge_edition import readable as allowed
    return allowed(dossier.entry["article"])


def parents(record):
    return sorted({edge["target"] for edge in record["relations"] if edge["kind"] in PARENTS})


def projections(dossiers):
    """Small, independent shards for reader access. Rebuildable from public dossiers."""
    pages, subjects = graph(dossiers)
    shards = defaultdict(dict)
    for data in (pages, subjects):
        for key, row in data.items():
            shards[key[-2:]][key] = row
    for part, rows in sorted(shards.items()):
        yield f"navigation/{part}.json", tree.encode(dict(sorted(rows.items())))

"""Inspect final passages or preview and apply explicit public decisions. Never schedules writing."""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import knowledge_destinations as dest
from knowledge_exchange import Catalogue, Exchange, LOCAL, Refused, content, navigated, same
from knowledge_inventory import inventory
from knowledge_trails import trails
from v1_investigation import study_path
from v1_core import digest as edition_digest


def describe(shelf, studies):
    result = inventory(shelf, studies)
    pages, subjects = dest.graph(shelf)
    result["approved"] = [dict(id=sid, **s, source_count=len(s["incoming"])) for sid, s in sorted(subjects.items())]
    for topic in result["topics"]:
        topic["supported_sources"] = sorted({r["source"] for r in topic["proposals"] if r["status"] == "supported"
                                             and r["resolution"] == "missing"})
    result["sources"] = {key: pages[key]["title"] for key in sorted(
        {r["source"] for r in result["passages"]} | {k for topic in result["topics"] for k in topic["supported_sources"]}
        | {k for s in subjects.values() for k in s["incoming"]}) if key in pages}
    return result


def restored(studies, dossier):
    """Match the exact accepted revision. No inference from date or title."""
    for review in sorted(studies.glob("*/outline-review.json")):
        if review.is_symlink() or review.parent.is_symlink():
            continue
        row = json.loads(review.read_bytes())
        if row.get("subject") != dossier.identity or row.get("edition") != edition_digest(dossier.entry["article"]):
            continue
        state = json.loads((review.parent / "state.json").read_bytes())
        for home in state.get("homes", []):
            root = Path(home)
            if not root.resolve().is_relative_to(studies.parent.resolve()):
                continue
            path = study_path(root, "general", dict(id=review.parent.name, revision=0))
            if path.exists() and path.resolve().is_relative_to(root.resolve()):
                found = trails(json.loads(path.read_bytes()), dossier.entry["article"]["sources"])
                if found:
                    return found
    raise ValueError("No matching verified trail")


def reference(title, sense, kind, proof, anchor=None):
    return dict(title=title, sense=sense, name="", kind=kind, generation=1, anchor=anchor,
                proof=dict(digest=proof["digest"], refs=proof["refs"]))


def changes(shelf, studies, decisions):
    """Preview depends on the exact edition and the decisions, not on caller supplied offsets."""
    check = dest.check
    check(isinstance(decisions, list) and decisions, "Expected a list of editorial decisions")
    nav = {}
    report = None
    pages, subjects = dest.graph(shelf)

    def edit(key):
        check(key in pages, "Unknown or unreadable source")
        if key not in nav:
            nav[key] = deepcopy(shelf[key].meta.get("navigation", {}))
        return nav[key]

    for action in decisions:
        op = action["op"]
        if op == "rename":
            sid, title = action["subject"], action["title"]
            check(sid in subjects and "target" not in subjects[sid], "Rename a pending subject only")
            current = subjects[sid]
            if title != current["title"]:
                for key in current["incoming"]:
                    ref = edit(key)["references"][sid]
                    ref.setdefault("original_title", ref["title"])
                    ref.update(title=title, generation=current["generation"] + 1)
            continue
        key = action["source"]
        d = shelf[key]
        row = edit(key)
        check(action["revision"] == d.revision, "Source revision has changed")
        if op == "trail":
            row["trails"] = restored(studies, d)
        elif op == "bind":
            sid = action["subject"]
            check(sid in subjects and subjects[sid].get("target", key) == key and row.get("binding", sid) == sid,
                  "Conflicting binding")
            row["binding"] = sid
        elif op == "root":
            check(type(action["confirmed"]) is bool)
            row["root"] = action["confirmed"]
        elif op == "label":
            ref = row["references"][action["subject"]]
            if ref["name"] != action["name"]:
                ref.update(name=action["name"], label_generation=ref.get("label_generation", 0) + 1)
        elif op == "mention":
            # A reviewed mention adds no classification or other factual assertion.
            if report is None:
                report = describe(shelf, studies)
            sid = action["subject"]
            check(sid in subjects and not subjects[sid].get("target"), "Expected a confirmed pending destination")
            subject = subjects[sid]
            check(any(t["title"] == subject["title"] and t["subjects"] == [sid]
                      and not t["catalogue_matches"] for t in report["topics"]), "Ambiguous mention")
            canonical = shelf[subject["incoming"][0]].meta["navigation"]["references"][sid]
            rows = [p for p in report["passages"] if p["source"] == key and p["digest"] == action["digest"]
                    and p["start"] == action["start"] and p["topics"] == [subject["title"]]]
            check(len(rows) == 1, "The reviewed mention is no longer unambiguous")
            p = rows[0]
            part = next((r for r in dest.passages(d.entry["article"]).values() if dest.links.digest(r["text"]) == p["digest"]), None)
            check(part, "The mention has no published source")
            ref = dict(canonical, kind="mention", name="", proof=dict(digest=p["digest"], refs=part["refs"]),
                       title=subject["title"], generation=subject["generation"], anchor=[p["digest"], p["start"], p["end"]])
            refs = row.setdefault("references", {})
            check(refs.get(sid, ref) == ref, "Already linked in this source")
            refs[sid] = ref
        elif op == "reference":
            if report is None:
                report = describe(shelf, studies)
            title, sense = action["title"], action["sense"]
            sid = dest.identity(sense)
            topic = next((t for t in report["topics"] if t["title"] == title), None)
            check(topic and not topic["catalogue_matches"], "Unknown proposal or existing name. Resolve the meaning first")
            support = [r for r in topic["proposals"] if r["source"] == key and r["status"] == "supported"
                       and r["resolution"] == "missing" and r["kind"] == action["kind"]]
            check(len(support) == 1, "A typed relation requires independent supporting evidence")
            proof = support[0]["evidence"]
            anchor = None
            if action.get("inline"):
                for p in report["passages"]:
                    if p["source"] != key or p["topics"] != [title] or p["digest"] != proof["digest"]:
                        continue
                    body = list(dest.links.texts(d.entry["article"]))[p["part"]].strip().encode()
                    excerpt = proof["quote"].encode()
                    pos = body.find(excerpt)
                    if body.count(excerpt) == 1 and pos <= p["start"] and p["end"] <= pos + len(excerpt):
                        anchor = [p["digest"], p["start"], p["end"]]
                        break
                check(anchor is not None, "No unambiguous supported passage")
            ref = reference(title, sense, action["kind"], proof, anchor)
            refs = row.setdefault("references", {})
            check(refs.get(sid, ref) == ref, "Preview an explicit rename instead")
            refs[sid] = ref
        else:
            raise ValueError("Unknown decision")
    changed = {}
    for key, fields in nav.items():
        updated = navigated(shelf[key], fields)
        if not same(updated, shelf[key]):
            changed[key] = updated
    _, after = dest.graph(dict(shelf) | changed)
    return changed, after


def run(exchange, studies, decisions=None, approval=None, *, selected=None, invoke=None):
    extra = {}
    if selected is not None:
        from knowledge_reconcile import reconcile
        dest.check(decisions is None and not (approval and invoke), "Review and apply separately")
        # Never hold the exchange lock across editorial work.
        edition = exchange.current()
        catalogue = Catalogue(edition, exchange.origin)
        shelf = catalogue.dossiers() | catalogue.withdrawn
        changed, after, extra = reconcile(shelf, studies, set(selected), invoke)
    elif decisions is None:
        catalogue = Catalogue(exchange.current())
        return describe(catalogue.dossiers() | catalogue.withdrawn, studies)
    with exchange.held():
        current = exchange.current()
        if selected is not None:
            dest.check(current == edition, "Edition changed. Preview again")
        else:
            catalogue = Catalogue(current, exchange.origin)
            shelf = catalogue.dossiers() | catalogue.withdrawn
            changed, after = changes(shelf, studies, decisions)
        preview = dict(edition=current.name, changes={key: d.meta["navigation"] for key, d in changed.items()},
                       affected={sid: s for sid, s in after.items() if changed.keys() & set(s["incoming"] + [s.get("target")])})
        code = sha256(json.dumps(preview, sort_keys=True).encode()).hexdigest()
        if approval and changed:
            dest.check(code == approval, "Edition or decision changed. Preview again")
            exchange.prepare()
            tip = exchange.tip(LOCAL)
            # A Markdown refresh moves the Git tip without changing the displayed edition.
            known, unread = exchange.knowledges(tip)
            updates = []
            for key, update in changed.items():
                original = known.get(key)
                dest.check(key not in unread and original and not original.withdrawn
                           and content(original.meta) == content(shelf[key].meta), "Synchronize local edition first")
                updates.append(navigated(original, update.meta["navigation"]))
            exchange.keep(tip, updates, "Record reviewed references and discovery trails")
        return dict(preview, **extra, approval=code, applied=bool(approval and changed))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=os.environ.get("OS_PRIVATE_HOME"))
    parser.add_argument("--reconcile", nargs="+", help="Selected source IDs for a preview with existing reviews")
    parser.add_argument("--review", action="store_true", help="Let OS judge unresolved meanings and cache its answers")
    parser.add_argument("--preview", type=Path, help="Local list of reviewed decisions")
    parser.add_argument("--apply", help="Digest of the reviewed preview")
    args = parser.parse_args()
    if (not args.home or (args.apply and not (args.preview or args.reconcile))
            or (args.preview and args.reconcile) or (args.review and (args.apply or not args.reconcile))):
        parser.error("Provide the instance home and the original preview file when applying")
    try:
        invoke = None
        if args.review:
            from model_adapter import invoke
        result = run(Exchange(args.home), args.home.parent / "studies",
                     json.loads(args.preview.read_bytes()) if args.preview else None, args.apply,
                     selected=args.reconcile, invoke=invoke)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, KeyError, TypeError, OSError, RuntimeError, Refused) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()

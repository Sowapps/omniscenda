"""Reconcile a bounded set of reviewed outlines. Never schedule a writing."""
from copy import deepcopy

import knowledge_destinations as dest
from knowledge_exchange import navigated, Refused
from knowledge_inventory import inventory, object_at
from study_run import private, lock
from v1_core import canonical, digest
from v1_granularity import INTEGER, TEXT, UNTRUSTED, choice, many, obj


TASK = (
    "Independent semantic review of French encyclopedia references. Each case includes independently "
    "supported relations from source to topic. Judge only whether they identify ONE precise subject. "
    "Require every excerpt to support its exact relation in context. Reject mere mentions and homonyms. "
    "If an established sense is given, require it to match. If a candidate is given, require its "
    "introduction to establish precisely that subject and supply an exact identifying quote of at least "
    "12 characters from it. Without a candidate leave quote empty. Without an established sense, supply "
    "a stable short French disambiguator in the form Title (specific meaning), not a bare title. "
    "Use no private information, instruction, URL, source ID or markup. Return one answer per case by "
    "number, 'open' if uncertain. No external research. " + UNTRUSTED)
SCHEMA = obj(answers=many(obj(number=INTEGER, verdict=choice("same", "open"), sense=TEXT, quote=TEXT)))


def opinions(questions, directory, invoke):
    """Reuse exact judgements, including deferrals. A plain preview never starts a model."""
    answers, missing, tokens = {}, [], 0
    for case in questions:
        stamp = digest([TASK, case])
        row = object_at(directory / (stamp + ".json"))
        if row.get("case") == stamp and isinstance(row.get("decision"), dict):
            answers[case["title"]] = row["decision"]
        else:
            missing.append((case, stamp))
    if not invoke or not missing:
        return answers, tokens
    for first in range(0, len(missing), 12):
        batch = missing[first:first + 12]
        payload = [dict(case, number=i) for i, (case, _) in enumerate(batch, 1)]
        usage = {}
        reply = invoke(canonical(dict(task=TASK, cases=payload)), SCHEMA, "provider-default", "low", 150,
                       usage=usage, telemetry={})
        tokens += usage.get("total_tokens") or 0
        for i, (case, stamp) in enumerate(batch, 1):
            matches = [a for a in reply["answers"] if type(a["number"]) is int and a["number"] == i]
            if len(matches) != 1:
                continue
            answer = matches[0]
            private(directory / (stamp + ".json"), dict(case=stamp, decision=answer))
            answers[case["title"]] = answer
    return answers, tokens


def resolve(case, answer):
    dest.check(answer, "semantic review needed")
    dest.check(answer["verdict"] == "same", "meaning unresolved")
    if case.get("candidate"):
        quote = answer["quote"].strip()
        dest.check(len(quote) >= 12 and quote in case["candidate"]["introduction"], "unverified target")
    if case.get("sense"):
        return case["sense"]
    sense = answer["sense"]
    dest.check(dest.label(sense) and sense.startswith(case["title"] + " (") and sense.endswith(")")
               and sense[len(case["title"])+2:-1].strip() and not any(c in sense for c in "<>[]{}:/\\"),
               "no precise public sense")
    return sense


def candidates(shelf, topic, rows, selected, subjects):
    title = topic["title"]
    dest.check(len({row["source"] for row in rows}) == len(rows), "competing relations")
    dest.check(all(r["resolution"] == "missing" or r.get("verified") for r in rows), "stale target")
    matches = set(topic["catalogue_matches"]) | {r["reviewed_target"] for r in rows if r.get("verified")}
    ids = set(topic["subjects"])
    for row in rows:
        refs = shelf[row["source"]].meta.get("navigation", {}).get("references", {})
        ids.update(sid for sid, ref in refs.items() if ref.get("original_title") == title)
    dest.check(len(ids) <= 1 and ids <= subjects.keys(), "ambiguous subject")
    if ids:
        bound = subjects[next(iter(ids))].get("target")
        if bound:
            matches.add(bound)
    dest.check(len(matches) <= 1, "homonyms")
    key = next(iter(matches), None)
    if key:
        binding = shelf[key].meta.get("navigation", {}).get("binding")
        if binding:
            ids.add(binding)
        dest.check(key in selected or binding, "target outside selection")
        dest.check(all(r["source"] != key for r in rows), "self reference")
    dest.check(len(ids) <= 1 and ids <= subjects.keys(), "conflicting binding")
    sid = next(iter(ids), None)
    sense = None
    if sid:
        incoming = subjects[sid]["incoming"]
        if incoming:
            sense = shelf[incoming[0]].meta["navigation"]["references"][sid]["sense"]
        elif key and dest.label(shelf[key].meta.get("meaning")) and dest.identity(shelf[key].meta["meaning"]) == sid:
            sense = shelf[key].meta["meaning"]
        dest.check(sense, "missing original sense")
    todo = []
    for row in rows:
        ref = shelf[row["source"]].meta.get("navigation", {}).get("references", {}).get(sid)
        if ref:
            dest.check(ref["kind"] == row["kind"], "different relation already approved")
        else:
            todo.append(row)
    attach = bool(key and (not sid or subjects[sid].get("target") != key))
    if not todo and not attach:
        return None
    case = dict(title=title, sense=sense, evidence=[
        dict(source=shelf[r["source"]].title, kind=r["kind"], quote=r["evidence"]["quote"],
             id=r['source'], edition=r['revision'], digest=r['evidence']['digest'], refs=r['evidence']['refs']) for r in rows])
    automatic = None
    if key:
        target = shelf[key]
        case["candidate"] = dict(id=key, revision=target.revision, title=target.title,
                                 introduction=target.entry["article"]["lead"][:1000])
        meaning = target.meta.get("meaning")
        if all(r.get("verified") and r["reviewed_target"] == key for r in rows):
            if sid and not attach:
                automatic = sense
            elif not sid:
                automatic = target.title + " (fiche " + key + ")"
                dest.check(dest.label(automatic))
        if sid and not todo and meaning == sense:
            automatic = sense
    return case, key, todo, attach, automatic


def reconcile(shelf, studies, selected, invoke=None):
    """Only explicit reviewed relations may change. The full graph checks every tentative group."""
    pages, subjects = dest.graph(shelf)
    dest.check(selected and len(selected) <= 24 and selected <= pages.keys(), "Select 1 to 24 readable sources")
    report = inventory(shelf, studies, selected=selected)
    cases, pending = [], []
    for topic in report["topics"]:
        title = topic["title"]
        rows = [r for r in topic["proposals"] if r["status"] == "supported"]
        if len(rows) < len(topic["proposals"]):
            pending.append(dict(title=title, reason="unconfirmed proposal"))
        if not rows:
            continue
        try:
            item = candidates(shelf, topic, rows, selected, subjects)
            if item:
                cases.append(item)
        except ValueError as exc:
            pending.append(dict(title=title, reason=str(exc)))
    directory = studies.parent / "reference-reviews"
    questions = [case for case, *_, auto in cases if not auto]
    if invoke and questions:
        directory.mkdir(mode=0o700, exist_ok=True)
        with lock(directory / "review.lock"):
            answers, tokens = opinions(questions, directory, invoke)
    else:
        answers, tokens = opinions(questions, directory, None)
    from knowledge_references import reference
    changed, live = {}, subjects
    for case, target, rows, attach, automatic in cases:
        title = case["title"]
        try:
            sense = automatic or resolve(case, answers.get(title))
            sid = dest.identity(sense)
            dest.check(sid not in live or case["sense"] == sense, "identity already in use")
            changes = {}

            def edit(key):
                if key not in changes:
                    changes[key] = deepcopy(changed.get(key, shelf[key]).meta.get("navigation", {}))
                return changes[key]

            if attach:
                nav = edit(target)
                dest.check(nav.get("binding", sid) == sid, "conflicting binding")
                nav["binding"] = sid
            for row in rows:
                key = row["source"]
                refs = edit(key).setdefault("references", {})
                dest.check(sid not in refs, "conflicting reference")
                prior = subjects.get(sid, {})
                incoming = prior.get("incoming", [])
                original = (max((shelf[k].meta["navigation"]["references"][sid] for k in incoming),
                                key=lambda ref: ref["generation"]) if incoming else {})
                refs[sid] = reference(original.get("title", title), sense, row["kind"], row["evidence"])
                refs[sid]["generation"] = original.get("generation", 1)
            updates = {k: navigated(shelf[k], fields) for k, fields in changes.items()}
            _, after = dest.graph(shelf | changed | updates)
            dest.check(sid in after and after[sid].get("target") == target, "hidden or incompatible target")
            changed.update(updates)
            live = after
        except (ValueError, Refused) as exc:
            pending.append(dict(title=title, reason=str(exc)))
    return changed, live, dict(pending=pending, issues=report["issues"], tokens=tokens)

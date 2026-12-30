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
    "12 characters from it. Alternatives are IDs in the shared list. If exactly one of their "
    "introductions matches despite a different title, return same and quote it to identify that target. "
    "If the proposed sense is clear but absent from the alternatives, return same with an empty quote "
    "to confirm a pending subject. Otherwise return open. Without a candidate or alternatives leave "
    "quote empty. Without an established sense, supply "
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
        if case.get("sense") and case.get("alternatives") and not row:
            # A missing destination created by a previous preview now carries the reviewed name.
            prior = digest([TASK, dict(case, sense=None)])
            old = object_at(directory / (prior + ".json"))
            decision = old.get("decision", {})
            if (old.get("case") == prior and isinstance(decision, dict) and decision.get("verdict") == "same"
                    and decision.get("sense") == case["sense"] and decision.get("quote") == ""):
                answers[digest(case)] = decision
                continue
        if row.get("case") == stamp and isinstance(row.get("decision"), dict):
            answers[digest(case)] = row["decision"]
        else:
            missing.append((case, stamp))
    if not invoke or not missing:
        return answers, tokens
    for first in range(0, len(missing), 12):
        batch = missing[first:first + 12]
        alternatives = {}
        payload = []
        for i, (case, _) in enumerate(batch, 1):
            data = dict(case, number=i)
            if "alternatives" in data:
                options = {c["id"]: c for c in data["alternatives"]}
                alternatives.update(options)
                data["alternatives"] = list(options)
            payload.append(data)
        usage = {}
        reply = invoke(canonical(dict(task=TASK, cases=payload, alternatives=alternatives)), SCHEMA, "provider-default", "low", 150,
                       usage=usage, telemetry={})
        tokens += usage.get("total_tokens") or 0
        for i, (case, stamp) in enumerate(batch, 1):
            matches = [a for a in reply["answers"] if type(a["number"]) is int and a["number"] == i]
            if len(matches) != 1:
                continue
            answer = matches[0]
            private(directory / (stamp + ".json"), dict(case=stamp, decision=answer))
            answers[digest(case)] = answer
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


def candidate(shelf, key):
    target = shelf[key]
    return dict(id=key, revision=target.revision, title=target.title, introduction=target.entry["article"]["lead"][:1000])


def subjects_sense(shelf, subjects, sid):
    incoming = subjects[sid]["incoming"]
    if incoming:
        return shelf[incoming[0]].meta["navigation"]["references"][sid]["sense"]
    target = subjects[sid].get("target")
    meaning = shelf[target].meta.get("meaning") if target else None
    if dest.label(meaning) and dest.identity(meaning) == sid:
        return meaning
    return None


def candidates(shelf, topic, rows, selected, subjects):
    title = topic["title"]
    dest.check(len({row["source"] for row in rows}) == len(rows), "competing relations")
    dest.check(all(r["resolution"] == "missing" or r.get("verified") for r in rows), "stale target")
    matches = set(topic["catalogue_matches"])
    ids = set(topic["subjects"])
    for row in rows:
        refs = shelf[row["source"]].meta.get("navigation", {}).get("references", {})
        ids.update(sid for sid, ref in refs.items() if ref.get("original_title") == title)
    verified = all(r.get("verified") for r in rows)
    if verified:
        # A reviewed candidate is more specific than a title, including former titles.
        matches = {r["reviewed_target"] for r in rows}
        key, = matches
        # Resolve by public identity across the graph, including renamed subjects
        # referenced only by another source. A title never claims a homonym.
        meaning = shelf[key].meta.get("meaning")
        ids = {dest.identity(meaning)} & subjects.keys() if dest.label(meaning) else set()
        dest.check(all(subjects[sid].get("target", key) == key for sid in ids), "competing publication")
    dest.check(len(ids) <= 1 and ids <= subjects.keys(), "ambiguous subject")
    if ids:
        bound = subjects[next(iter(ids))].get("target")
        if bound:
            matches = {bound}
        elif not verified:
            # Even a single exact spelling can be the wrong homonym. Check all
            # selected introductions for an outstanding confirmed subject.
            established = subjects_sense(shelf, subjects, next(iter(ids)))
            matches = {k for k in matches | selected if established and shelf[k].meta.get("meaning") == established}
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
    sense = subjects_sense(shelf, subjects, sid) if sid else None
    dest.check(not sid or sense, "missing original sense")
    todo = []
    for row in rows:
        ref = shelf[row["source"]].meta.get("navigation", {}).get("references", {}).get(sid)
        if ref:
            dest.check(ref["kind"] == row["kind"], "different relation already approved")
        else:
            todo.append(row)
    attach = bool(key and (not sid or subjects[sid].get("target") != key))
    if not todo and not attach and key:
        return None
    case = dict(title=title, sense=sense, evidence=[
        dict(source=shelf[r["source"]].title, kind=r["kind"], quote=r["evidence"]["quote"],
             id=r['source'], edition=r['revision'], digest=r['evidence']['digest'], refs=r['evidence']['refs']) for r in rows])
    automatic = None
    if key:
        target = shelf[key]
        case["candidate"] = candidate(shelf, key)
        meaning = target.meta.get("meaning")
        if all(r.get("verified") and r["reviewed_target"] == key for r in rows):
            if sid and not attach:
                automatic = sense
            elif not sid:
                automatic = target.title + " (fiche " + key + ")"
                dest.check(dest.label(automatic))
        if sid and (verified or not todo) and meaning == sense:
            automatic = sense
    else:
        remaining = selected - {r["source"] for r in rows}
        case["alternatives"] = [candidate(shelf, k) for k in sorted(remaining)]
        if not case["alternatives"] and not todo:
            return None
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
        groups = {}
        for row in rows:
            key = row["reviewed_target"] if row.get("verified") else None
            groups.setdefault(key, []).append(row)
        for group in groups.values():
            try:
                item = candidates(shelf, topic, group, selected, subjects)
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
            answer = answers.get(digest(case))
            sense = automatic or resolve(case, answer)
            if case.get("alternatives") and answer["quote"].strip():
                quote = answer["quote"].strip()
                hits = [c["id"] for c in case["alternatives"] if len(quote) >= 12 and quote in c["introduction"]]
                dest.check(len(hits) == 1, "no unique target for this sense")
                target, attach = hits[0], True
            if not rows and not attach:
                pending.append(dict(title=title, reason="no confirmed publication in selection"))
                continue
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

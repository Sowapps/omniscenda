"""Apply editorial effects atomically. Rebuild public fields under today's evidence rights."""
from datetime import datetime, timezone
from pathlib import Path
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from v1_core import Context, Problem, canonical, digest, identifier, installed_reading, require
from v1_drafts import evidence_right


def paths(ctx):
    return ctx.get("wiki_paths", "registry-" + digest(ctx.domain), optional=True)


def local_ids(ctx):
    # Include hidden records and failed projections. A local withdrawal must never
    # fall back to the same article in the repository. This list stays internal.
    rows = ctx.db.execute("SELECT id FROM records WHERE kind='article' AND domain=? ORDER BY id", (ctx.domain,))
    return [key for key, in rows]


def catalogue_projection(home, operation, changes):
    def read(seconds):
        reply = subprocess.run(["php",str(Path(__file__).with_name("catalogue.php")),operation],
                               input=canonical(changes),text=True,timeout=seconds,capture_output=True,check=True,
                               env={"PATH":os.environ["PATH"],"OS_PRIVATE_HOME":str(home)})
        return json.loads(reply.stdout)
    try:
        return installed_reading(read)
    except (ValueError,OSError,subprocess.SubprocessError):
        raise Problem(409,"Cannot resolve the proposed page and its dependencies.") from None


def reserve(ctx, key):
    """Resolve the candidate in both languages before committing its public effect."""
    from v1_legacy import snapshot as overlays
    registry = paths(ctx)
    articles = {}
    for _, entry in ctx.scan("article", status="visible"):
        value = project(ctx,entry)
        if value:
            articles[entry["id"]] = value
    changes = {"localArticleIds":local_ids(ctx), "catalog":articles, "expect":key, "legacyOverlays":overlays(ctx),
               "reservedPaths":registry["paths"] if registry else {}}
    mapped = catalogue_projection(ctx.home, "reserve", changes)
    if not registry or registry["paths"] != mapped:
        ctx.save("wiki_paths","registry-" + digest(ctx.domain),{"paths":mapped},
                 registry["revision"] if registry else 0)


def apply(ctx, notice):
    from v1_decisions import complete_publication, publication_input
    info = publication_input(ctx, notice["id"])
    if info["subject"].get("type") in ("merge","split"):
        from v1_identity import apply as change_identity
        return change_identity(ctx,info)
    from v1_legacy import apply_effect
    legacy = apply_effect(ctx, info)
    if legacy is not None:
        if info["subject"].get("composition") and info["subject"]["status"]=="approved":
            reserve(ctx,ctx.get("articleBinding",info["subject"]["id"])["article"])
        return legacy
    row = info["subject"]
    key = "article-" + digest([ctx.domain, row["id"]])[:24]
    prior = ctx.get("article", key, optional=True)
    binding = ctx.get("articleBinding", row["id"], optional=True)
    if binding:
        key = binding["article"]
        prior = ctx.get("article", key)
        if prior["proposal"] != row["id"]:
            # A later correction controls this article. Never overwrite it through an older review.
            return complete_publication(ctx, notice["id"], notice["revision"])
    pointer = row.get("target") or row.get("base")
    if row["type"] in ("correction", "withdrawal", "relation") and row["status"] == "approved":
        require(isinstance(pointer, dict), "A target revision is required.", 409)
        key = identifier(pointer.get("id"))
        prior = ctx.get("article", key)
        require(prior["revision"] == pointer.get("revision") or prior["proposal"] == row["id"],
                "Target revision changed.", 409)
        if row.get("enrichment") is True:
            from v1_decisions import check_protection, controlling, principal
            actor = principal(ctx)
            require(actor == info["decision"]["authority"], "Current decision validator required.", 403)
            incumbent = ctx.get("proposal", prior["proposal"])
            check_protection(ctx, actor, "proposal", incumbent, controlling(ctx, "proposal", incumbent))
    visible = None
    if row["status"] == "approved" or prior:
        content = {"proposal": row["id"], "proposalRevision": row["revision"], "decision": row["decisionId"],
                   "status": "visible" if row["status"] == "approved" and row["type"] != "withdrawal" else "hidden"}
        if row.get("acquisition"):
            content["acquisition"] = row["acquisition"]
        dependencies = set((prior or {}).get("dependencies", []))
        for source in (row, prior or {}):
            if source.get("acquisition"):
                dependencies.add(source["acquisition"])
        if dependencies:
            content["dependencies"] = sorted(dependencies)
        entry = ctx.save("article", key, content, prior["revision"] if prior else 0)
        ctx.save("articleBinding", row["id"], {"article": entry["id"]},
                 (ctx.get("articleBinding", row["id"], optional=True) or {}).get("revision", 0))
        if entry["status"]=="visible":
            visible = project(ctx,entry)
            if row.get("measurement") or row["type"]=="relation" or row.get("enrichment") is True:
                require(visible is not None,"The selected change cannot be applied.",409)
            if visible:
                reserve(ctx,key)
    return complete_publication(ctx, notice["id"], notice["revision"], reader_visible=ctx.domain == "general" and visible is not None)


def process(ctx, output):
    from v1_decisions import complete_publication
    effects = output["effects"] if ctx.op == "D13" else [output]
    for i, effect in enumerate(effects):
        if effect["target"] != "wiki" or effect["status"] != "queued":
            continue
        ctx.db.execute("SAVEPOINT wiki")
        try:
            effects[i] = apply(ctx, effect)
        except Problem as error:
            ctx.db.execute("ROLLBACK TO wiki")
            effects[i] = complete_publication(ctx, effect["id"], effect["revision"], str(error))
        ctx.db.execute("RELEASE wiki")
    return output if ctx.op == "D13" else effects[0]


def policy(display, export, attribution):
    return {"read": display, "reference": True, "quote": False, "export": export,
            "attribution": attribution, "revoked": False}


def project(ctx, article):
    edits = []
    while True:
        if article["status"]!="visible":
            return None
        row = ctx.get("proposal",article["proposal"],article["proposalRevision"])
        if not row.get("measurement") and row["type"]!="relation" and row.get("enrichment") is not True:
            break
        pointer = row.get("target") or row.get("base")
        if (not isinstance(pointer, dict) or pointer.get("id") != article["id"]
                or type(pointer.get("revision")) is not int or not 0 < pointer["revision"] < article["revision"]):
            return None
        edits.append((article,row))
        article = ctx.get("article",pointer["id"],pointer["revision"])
    result = project_content(ctx,article)
    if not result:
        return None
    # A measurement replacement keeps the unit and field ID. Select the most
    # recent value per field before inspecting its evidence at this revision.
    retained, replaced = [], set()
    for edit, row in edits:
        if row.get("measurement") and row.get("enrichment") is not True:
            field = measurement_field(result, row["measurement"])
            if not field:
                return None
            if field["id"] in replaced:
                continue
            replaced.add(field["id"])
        retained.append((edit, row))
    for edit, row in reversed(retained):
        delta = project_content(ctx,edit)
        if not delta:
            return None
        if row.get("enrichment") is True:
            if not append_enrichment(result, delta):
                return None
        elif row.get("measurement"):
            change = row["measurement"]
            fact = measurement_field(result,change)
            if not fact:
                return None
            fact.update(value=change["value"]+" "+change["unit"], reason="",status="documented",
                        refs=delta["sections"][0]["refs"])
            for suffix in ("value","reason"):
                result.get("variants",{}).pop("fact."+fact["id"]+"."+suffix,None)
        else:
            if not delta["relations"]:
                return None
            result["relations"].extend(delta["relations"])
        if row.get("enrichment") is not True:
            sources = {source["id"]: source for source in result["sources"]}
            for source in delta["sources"]:
                prior = sources.get(source["id"])
                if prior and not source["url"] and prior["locator"] == unlinked_locator(source["locator"]):
                    source = dict(source, url=prior["url"], locator=prior["locator"])
                sources[source["id"]] = source
            result["sources"] = list(sources.values())
        result["policy"]["export"] &= delta["policy"]["export"]
        result["revision"] = edit["revision"]
        for variants in result.get("variants",{}).values():
            for variant in variants:
                variant["revision"] = edit["revision"]
    return result


def append_enrichment(base, delta):
    if base["lang"] != delta["lang"] or "_composition" in base:
        return False
    sources = {source["id"]: source for source in base["sources"]}
    additions = []
    for source in delta["sources"]:
        prior = sources.get(source["id"])
        if prior is None:
            additions.append(source)
        elif prior != source:
            # History matches the original source location exactly. Keep the
            # incumbent citation when the same evidence is reused.
            if prior["url"] and source["url"] and prior["url"] != source["url"]:
                return False
            locator = unlinked_locator(prior["locator"])
            if dict(prior, url="", locator=locator) != dict(
                    source, url="", locator=unlinked_locator(source["locator"])):
                return False
    sections = {(part.get("heading"), part.get("text")) for part in base["sections"]}
    if any((part["heading"], part["text"]) in sections for part in delta["sections"]):
        return False
    # Older articles use their whole bibliography for the introduction.
    lead_refs = base.get("leadRefs", list(sources)) if base["lead"] else []
    if delta["lead"]:
        old = " ".join(base["lead"].lower().split())
        addition = " ".join(delta["lead"].lower().split())
        if (f" {addition} " in f" {old} " or
                (base["lead"] and (not lead_refs or not set(lead_refs) <= sources.keys()))):
            return False
        base["lead"] = " ".join(filter(None, (base["lead"].rstrip(), delta["lead"])))
        lead_refs = list(dict.fromkeys(lead_refs + delta["leadRefs"]))
        base.get("variants", {}).pop("lead", None)
    if base["lead"]:
        base["leadRefs"] = lead_refs
    base["sections"].extend(delta["sections"])
    base["sources"].extend(additions)
    return True


def enrichment_content(row, sections, *, extend_intro):
    """Keep each approved claim in the selected introduction or section."""
    claims = row["claims"]
    if (row["type"] != "correction" or row.get("target") is not None
            or "articleFields" in row or row.get("measurement") or row.get("composition")
            or row.get("relations") or len(claims) < 2 or len(claims) != len(sections)
            or claims[0]["text"] != row["statement"]
            or any(not claim.get("heading") or claim["text"] == row["statement"] for claim in claims[1:])):
        return None
    lead, lead_refs = "", []
    if extend_intro:
        first, *sections = sections
        if not valid_addition(first):
            return None
        lead, lead_refs = first["text"].strip(), first["refs"]
    elif not claims[0].get("heading"):
        first, following, *rest = sections
        sections = [dict(following, text=first["text"] + "\n\n" + following["text"],
                         refs=list(dict.fromkeys(first["refs"] + following["refs"]))), *rest]
    keys = {(part["heading"], part["text"]) for part in sections}
    if len(keys) != len(sections) or not all(valid_addition(part) for part in sections):
        return None
    return {"lead": lead, "leadRefs": lead_refs, "sections": sections}


def valid_addition(part):
    return (part["refs"] and part["heading"].strip() and part["text"].strip()
            and not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", part["heading"] + part["text"])
            and not re.search(r"\[[^\]\r\n]+\]\([^)\r\n]+\)", part["text"]))


def research_url(locator):
    """Accept an unambiguous HTTPS DNS URL without resolving or fetching it.

    BundledKnowledge::linkable applies the same rule, so that a written edition reads as it was approved.
    An encoded apostrophe is ordinary in encyclopedia addresses and every page escapes it.
    """
    match = re.fullmatch(
        r"https://([a-zA-Z0-9.-]+)(?::443)?"
        r"((?:/|[?#])[a-zA-Z0-9._~:/?#@!$&()*+,;=%-]*)?", locator)
    if not match:
        return ""
    host, suffix = match.groups()
    labels = host.lower().split(".")
    if (len(host) > 253 or len(labels) < 2 or not re.fullmatch(r"[a-z][a-z0-9-]*", labels[-1])
            or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                   for label in labels)
            or labels[-1] in {"alt", "arpa", "corp", "example", "home", "internal", "invalid",
                              "lan", "local", "localdomain", "localhost", "onion", "test"}
            or labels[0] == "localhost"):
        return ""
    if suffix and (suffix.count("#") > 1 or re.search(
            r"%(?![0-9a-f]{2})|%(?:[01][0-9a-f]|22|25|3c|3e|5c|60|7f)", suffix, re.I)):
        return ""
    return locator


def unlinked_locator(locator):
    # The wiki otherwise treats this legacy compound locator as an external link.
    if locator.lower().startswith("https://") and "—" in locator:
        return f"({locator})"
    return locator


def measurement_field(article,change):
    choices = [item for item in (article or {}).get("facts",[])
               if item.get("id") and item["status"]=="documented"
               and ("factId" not in change or item["id"]==change["factId"])
               and re.fullmatch(r"[+-]?[0-9]+(?:[.,][0-9]+)?(?:[eE][+-]?[0-9]+)?\s*"+re.escape(change["unit"]),
                                str(item["value"]))]
    return choices[0] if len(choices)==1 else None


def project_content(ctx, article):
    if article["status"] != "visible":
        return None
    for acquisition in article.get("dependencies", [article["acquisition"]] if article.get("acquisition") else []):
        parent = ctx.get("result", acquisition)
        if parent["status"] != "approved":
            return None
    row = ctx.get("proposal", article["proposal"], article["proposalRevision"])
    current = ctx.get("proposal", article["proposal"])
    if current["status"] != "approved" or current.get("decisionId") != row.get("decisionId"):
        return None
    if row["status"] != "approved" or row["type"] in ("objection", "withdrawal"):
        return None
    extend_intro = (row.get("enrichment") is True and row.get("extendIntro") is True
                    and bool(row.get("campaignResult")))
    evidence, allowed, verified_research = {}, {}, set()
    decision = ctx.get("decision",row["decisionId"])
    findings = ctx.get("review",decision["reviewId"],decision["reviewRevision"])["assessment"]["findings"]
    from v1_lineage import current_profile, now_utc, requests_evidence
    for claim in row["claims"]:
        allowed[claim["id"]] = set()
        finding = findings.get(claim["id"],{})
        decisive = set(finding.get("evidence",()))
        if not decisive or finding.get("verdict")!="supported" or not decisive.issubset(claim["evidence"]):
            return None
        scope = {"domain":ctx.domain,"kind":"proposal","subjectId":row["id"],"claimId":claim["id"]}
        for root in claim["evidence"]:
            pending, chain = [root], {}
            while pending:
                key = pending.pop()
                if key in chain:
                    continue
                item = ctx.get("evidence",key)
                rights = ["cite","display"]
                uses = ["read","reference"]
                if item["custody"]=="retained":
                    rights.append("retain")
                    uses.append("store")
                profile = current_profile(ctx,item["source"],item["edition"])
                if not all(evidence_right(item,right,ctx.now) for right in rights) or (profile and any(
                        requests_evidence.source_use(item,profile,use,scope,now=now_utc(ctx))["verdict"]
                        != "allowed" for use in uses)):
                    if root in decisive:
                        return None
                    break
                chain[key] = item
                pending.extend(item["upstream"])
            else:
                evidence.update(chain)
                allowed[claim["id"]].add(root)
                if extend_intro and root in decisive and chain[root].get("authenticatedByController"):
                    verified_research.add(root)
    if not evidence:
        return None
    public_ids = {key: "source-" + digest([ctx.domain, key])[:24] for key in evidence}
    sources = []
    for key, item in evidence.items():
        name = item["source"] + " · " + item["edition"]
        locator = item["locator"]
        url = research_url(locator) if key in verified_research else ""
        if extend_intro and not url:
            locator = unlinked_locator(locator)
        sources.append({"id": public_ids[key], "title": name, "url": url, "locator": locator,
                        "edition": item["edition"],
                        "policy": policy(True, evidence_right(item, "redistribute", ctx.now), name)})
    export = all(item["policy"]["export"] for item in sources)
    def references(claim):
        return [public_ids[key] for key in claim["evidence"] if key in allowed[claim["id"]]]

    sections = [{"heading": claim.get("heading") or claim["text"][:75], "text": claim["text"],
                 "refs": references(claim)}
                for claim in row["claims"] if not claim.get("relationClaim")]
    title = row.get("title") or row["statement"][:160]
    relations = []
    reviewed = None
    for edge in row.get("relations", []):
        support = allowed.get("edge-" + digest(edge)[:32])
        if support is None:
            # Pre-questionnaire links were part of the reviewed text. Never
            # use this fallback for a managed edge missing its own finding.
            if reviewed is None:
                reviewed = ctx.get("proposal", row["id"], decision["subjectRevision"])
            if (edge not in reviewed.get("relations", [])
                    or edge in reviewed.get("discovery", {}).get("addedRelations", [])):
                continue
            support = set(edge["refs"])
            if not any(support <= allowed[claim["id"]]
                       and support <= set(findings[claim["id"]]["evidence"])
                       for claim in row["claims"] if not claim.get("relationClaim")):
                continue
        refs = [public_ids[key] for key in edge["refs"] if key in support]
        if refs:
            relations.append({"kind": edge["kind"], "target": edge["target"], "label": edge["label"], "refs": refs})
    if article.get("splitFrom"):
        relations.append({"kind":"part_of","target":article["splitFrom"],
                          "label":"Fait partie de" if row["locale"].startswith("fr") else "Part of",
                          "refs":references(row["claims"][0])})
    public = {"id": article["id"], "slug": article["id"], "title": title, "revision": article["revision"],
            "lead": row["statement"], "lang": row["locale"], "kind": "subject",
            "type": row.get("category", "Article"), "published": True, "allowed": True,
            "sections": sections, "facts": [], "relations": relations, "sources": sources,
            "policy": policy(True, export, title)}
    from v1_fields import project as project_fields
    visible = project_fields(ctx, article, row, public, public_ids, allowed=allowed)
    if visible is not None:
        visible["relations"] = relations
        if row.get("enrichment") is True:
            addition = enrichment_content(row, visible["sections"], extend_intro=extend_intro)
            return dict(visible, **addition) if addition else None
        # A default claim supports the lead. Do not generate a heading and a second copy of it.
        if "sections" not in row.get("articleFields", {}):
            unique = []
            for part in visible["sections"]:
                if part["text"] == row["statement"] and part["heading"] == part["text"][:75]:
                    visible["leadRefs"] = list(dict.fromkeys(visible.get("leadRefs", []) + part["refs"]))
                else:
                    unique.append(part)
            visible["sections"] = unique
        if row.get("composition"):
            from v1_pages import project as project_page
            try:
                visible["_composition"] = project_page(ctx,row)
            except Problem:
                return None
    return visible


def public_editions(ctx, article, visible):
    """Use one projection of the edition chain for reads and withdrawal checks."""
    key = article["id"]
    versions, events = [], []
    for revision in range(1, article["revision"] + 1):
        version = article if revision == article["revision"] else ctx.get("article", key, revision)
        if version is not article:
            previous = project(ctx, version)
            if not previous:
                continue
            versions.append(previous)
        events.append({"id": key, "revision": revision, "op": "correct",
                       "at": datetime.fromtimestamp(version["updated"], timezone.utc).isoformat()})
    return {"article": visible, "versions": versions, "history": events}


def snapshot(home):
    from storage_path import instance_path, sqlite_path

    home = instance_path(home)
    path = sqlite_path(home / "application.sqlite")
    require(path.is_file() and not path.is_symlink() and path.stat().st_nlink == 1, "Invalid instance.")
    # Path.as_uri() loads the whole network library, a quarter of this step.
    db = sqlite3.connect("file://" + quote(str(path)) + "?mode=ro", uri=True, isolation_level=None, timeout=3)
    try:
        db.execute("BEGIN")
        ctx = Context(db, home, {"id": "reader"}, "R02", now=int(time.time()))
        current, history, events = {}, {}, []
        # Only the common catalogue is eligible for anonymous delivery.
        for _, article in ctx.scan("article", status="visible"):
            key = article["id"]
            visible = project(ctx, article)
            if visible:
                current[key] = visible
                entry = public_editions(ctx, article, visible)
                history[key] = entry["versions"]
                events.extend(entry["history"])
        from v1_legacy import snapshot as overlays
        return {"localArticleIds": local_ids(ctx), "catalog": current, "catalogVersions": history, "history": events, "legacyOverlays": overlays(ctx),
                "reservedPaths":(paths(ctx) or {}).get("paths",{})}
    finally:
        db.close()


if __name__ == "__main__":
    print(canonical(snapshot(Path(sys.argv[1]))))

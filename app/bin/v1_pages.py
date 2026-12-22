"""Connect the authoring tree to a proposal's stable subject and current dependencies."""
from v1_core import Problem, digest, field, identifier, require
from v1_composition import validate_document, reviewed_composition, page_dependencies, revision, shape, walk


def identity(ctx, row):
    if row["type"] in ("new", "source", "split"):
        return "article-" + digest([ctx.domain, row["id"]])[:24]
    pointer = row.get("target") or row.get("base")
    require(row["type"] in ("correction","relation","merge") and isinstance(pointer, dict),
            "This proposal does not edit an article.", 409)
    return identifier(pointer["id"])


def default_document(key, version=1):
    return {"schema_version":1,"page_id":key,"revision":version,"purpose":"article",
            "subject":{"provider":"knowledge.record","id":key},
            "title":{"provider":"knowledge.field","field":"title"},
            "body":[{"key":"introduction","kind":"paragraph","source":{"provider":"knowledge.field","field":"lead"}},
                    {"key":"sections","kind":"sections","source":{"provider":"knowledge.sections"}},
                    {"key":"facts","kind":"facts","source":{"provider":"knowledge.facts"}}]}


def target_for(ctx, row):
    key = identity(ctx, row)
    existing = ctx.get("composition_target",row["id"],optional=True)
    pointer = row.get("target") or row.get("base")
    urls, parents = [], []
    document = default_document(key)
    if row["type"] in ("correction","relation","merge"):
        from v1_requests import articles
        current = next((item for item in articles(ctx,row["locale"]) if item["id"] == key), None)
        require(current and current["revision"] == pointer["revision"], "Page revision changed.", 409)
        urls = [current["url"]]
        document = default_document(key,current["revision"])
        for _, article in ctx.scan("article",status="visible"):
            other = ctx.get("proposal",article["proposal"],article["proposalRevision"])
            if other.get("composition"):
                body = other["composition"]["document"]
                if article["id"] == key:
                    document = body
                elif any(target == key for _,target,_ in page_dependencies(body)):
                    parents.append(article["id"])
    payload = {"status":"authorized","purpose":"article","pageId":key,"subjectId":key,
               "proposalTarget":row.get("target"),"proposalBase":row.get("base"),
               "parents":sorted(parents),"urls":urls,"exportScopes":["article","selection","catalogue"],
               "document":document,"mediaRelations":(existing or {}).get("mediaRelations",[])}
    if existing and all(existing.get(name)==value for name,value in payload.items()):
        return existing
    return dict(payload, revision=(existing or {}).get("revision",0)+1)


def install_target(ctx, row, target):
    if "id" not in target:
        return ctx.save("composition_target",row["id"],target,target["revision"]-1)
    return target


def configure(ctx, data):
    require(ctx.actor["kind"]=="human", "Human operator required.",403)
    reason = field(data, "reason")
    if ctx.op=="C06":
        shape(data,("id","revision","reason","document"))
        doc = validate_document(data["document"])
        require(doc["purpose"]=="article" and "template" not in doc, "Expected an article template.")
        return ctx.save("composition_template", identifier(data["id"]),
                        {"status":"authorized","document":doc,"reason":reason}, data["revision"])
    shape(data,("id","revision","reason","relations"))
    row = ctx.get("proposal",data["id"])
    require(row["status"] in ("draft","changes") and row["revision"]==revision(data["revision"]),
            "Current draft required.",409)
    target = install_target(ctx,row,target_for(ctx,row))
    edges, refs = [], []
    require(isinstance(data["relations"],list) and len(data["relations"])<=100,"Invalid media relations.")
    for item in data["relations"]:
        shape(item,("assetId","revision","relation","direction","evidenceId"))
        evidence = identifier(item["evidenceId"])
        media = ctx.get("media_edition",item["assetId"],revision(item["revision"]))
        require(evidence in row["evidence"] and any(r["evidence"]["id"]==evidence for r in media["renditions"].values()),
                "A shared passage must support this placement.",409)
        edge = {k:identifier(item[k]) for k in ("assetId","relation","direction")}
        edge["revision"] = item["revision"]
        require(edge not in edges,"Duplicate media relation.")
        edges.append(edge)
        refs.append(evidence)
    saved = ctx.save("composition_target",row["id"],dict(target,mediaRelations=edges,
                     mediaEvidence=refs,reason=reason),target["revision"])
    return {"id":row["id"],"targetRevision":saved["revision"],"relations":edges}


def check(ctx,row):
    if not row.get("composition"):
        return
    target = ctx.get("composition_target",row["id"])
    if target["purpose"]=="article":
        require(target["pageId"]==identity(ctx,row),"Subject changed.",409)
    require(set(target.get("mediaEvidence",[])) <= set(row["evidence"]), "Media evidence changed.",409)
    reviewed = reviewed_composition(ctx,row)
    if reviewed["media"]:
        from v1_assets import projected_assets
        projected_assets(ctx, reviewed)
    dependencies = page_dependencies(reviewed["document"])
    if dependencies:
        from v1_requests import articles
        allowed = {article["id"] for article in articles(ctx,row["locale"])}
        graph = {target["pageId"]:dependencies}
        for _, article in ctx.scan("article",status="visible"):
            if article["id"] in graph or article["id"] not in allowed:
                continue
            other = ctx.get("proposal",article["proposal"],article["proposalRevision"])
            if other.get("composition"):
                graph[article["id"]] = page_dependencies(other["composition"]["document"])
        def verify(key, chain):
            require(key not in chain and len(chain)<12, "Circular or too deep page inclusion.",409)
            for _, child, _ in graph.get(key,()):
                require(child in allowed,"Included page unavailable.",409)
                verify(child, chain | {key})
        verify(target["pageId"],set())


def project(ctx,row):
    reviewed = reviewed_composition(ctx,row,allow_optional_omissions=True,require_current_impact=False)
    if not reviewed:
        return None
    media = {}
    omissions = [{"key": item["key"]} for item in reviewed["omissions"]]
    if reviewed["media"]:
        from v1_assets import projected_assets
        optional = {node["key"] for node in walk(reviewed["document"]["body"])
                    if node["kind"] == "figure" and not node.get("required", True)}
        assets = projected_assets(ctx, reviewed, optional_keys=optional)
        try:
            reusable = reviewed_composition(ctx,row,for_export=True,allow_optional_omissions=True,
                                            require_current_impact=False)["media"]
        except Problem:
            reusable = {}
        for key, pin in reviewed["media"].items():
            if key in assets:
                media[key] = dict(assets[key], credit=pin["credit"], license=pin["license"], export=key in reusable)
            else:
                omissions.append({"key": key})
    return {"document": reviewed["document"], "media": media, "omissions": omissions}

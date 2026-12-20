"""Reviewed changes to existing article identities. Both heads move in one savepoint."""
from v1_core import digest, identifier, require


def pointers(row):
    target = row.get("target")
    require(isinstance(target,dict) and type(target.get("revision")) is int,
            "Select the exact published article revision.",409)
    if row["type"] == "split":
        return [target]
    base = row.get("base")
    require(isinstance(base,dict) and type(base.get("revision")) is int and base["id"] != target["id"],
            "Choose a separate article revision to absorb.",409)
    return [target,base]


def impact(row):
    if row["type"] == "merge":
        return {"keep":row.get("target"),"absorb":row.get("base")}
    return {"preserve":row.get("target"),"create":"linked article"}


def validate(ctx,row,actor):
    from v1_decisions import check_protection, controlling
    binding = ctx.get("articleBinding",row["id"],optional=True)
    require(not binding or binding.get("identity")==row["type"], "Previous binding is incompatible.",409)
    articles = []
    for pointer in pointers(row):
        article = ctx.get("article",identifier(pointer["id"]))
        expected = binding["heads"].get(article["id"]) if binding else pointer["revision"]
        require(article["revision"]==expected and (binding or article["status"]=="visible"),
                "Article changed. Review the current revisions.",409)
        prior = ctx.get("proposal",article["proposal"])
        if not binding:
            from v1_public import project
            require(project(ctx,article) is not None, "A participating article is unavailable.",409)
        check_protection(ctx,actor,"proposal",prior,controlling(ctx,"proposal",prior))
        articles.append(article)
    if binding and row["type"]=="split":
        child = ctx.get("article",binding["article"])
        require(child["revision"]==binding["heads"][child["id"]] and child["proposal"]==row["id"],
                "A later decision controls the separate article.",409)
    return articles, binding


def apply(ctx,info):
    from v1_decisions import complete_publication, principal
    from v1_public import project, reserve
    row, notice = info["subject"], info["receipt"]
    active = row["status"]=="approved"
    if not active and not ctx.get("articleBinding",row["id"],optional=True):
        return complete_publication(ctx,notice["id"],notice["revision"])
    actor = principal(ctx)
    require(actor==info["decision"]["authority"], "Current decision validator required.",403)
    articles, binding = validate(ctx,row,actor)
    originals = [ctx.get("article",p["id"],p["revision"]) for p in pointers(row)]
    heads = {article["id"]:article["revision"] for article in articles}
    dependencies = set()
    for original in originals:
        dependencies.update(original.get("dependencies",[]))
        if original.get("acquisition"):
            dependencies.add(original["acquisition"])
    content = {"proposal":row["id"],"proposalRevision":row["revision"],"decision":row["decisionId"],
               "status":"visible" if active else "hidden","dependencies":sorted(dependencies)}
    if row["type"]=="merge":
        key = articles[0]["id"]
        replacements = [content,dict(content,status="hidden",absorbedBy=key)] if active else originals
        for article, replacement in zip(articles,replacements):
            if not active:
                previous = ctx.get("proposal",replacement["proposal"])
                require(previous["revision"]==replacement["proposalRevision"] and previous["status"]=="approved",
                        "Original approval changed. Reassess before restoring.",409)
            saved = ctx.save("article",article["id"],replacement,article["revision"])
            heads[saved["id"]] = saved["revision"]
    else:
        key = "article-" + digest([ctx.domain,row["id"]])[:24]
        content["splitFrom"] = articles[0]["id"]
        saved = ctx.save("article",key,content,binding["heads"][key] if binding else 0)
        heads[key] = saved["revision"]
    ctx.save("articleBinding",row["id"],dict(article=key,heads=heads,identity=row["type"]),
             binding["revision"] if binding else 0)
    for name in heads:
        article = ctx.get("article",name)
        if article["status"]=="visible":
            require(project(ctx,article) is not None, "Affected article unavailable.",409)
            reserve(ctx,name)
    return complete_publication(ctx,notice["id"],notice["revision"])

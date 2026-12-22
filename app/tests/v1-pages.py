"""Exercise optional inclusions and a reviewed multilingual article workflow."""
import hashlib
from pathlib import Path
import os
import json
import runpy
import subprocess
import tempfile


def optional_inclusion():
    def document(identifier, body, article=False):
        result = dict(schema_version=1, revision=1, purpose="article" if article else "guide",
                      page_id=identifier, title=dict(provider="text.localized", values=dict(en=identifier)),
                      body=body)
        if article:
            result["subject"] = dict(provider="knowledge.record", id=identifier)
        return result

    def include(key, target, **options):
        return dict(kind="include_page", key=key, source=dict(provider="pages.by_id", page_id=target), **options)

    def passage(key, text_id, **options):
        return dict(kind="paragraph", key=key, source=dict(provider="knowledge.passage", text_id=text_id), **options)

    def article(identifier, text):
        return dict(id=identifier, revision=1, lang="en", lead=text, sections=[],
                    relations=[], attribution=f"{identifier} author",
                    passages=[dict(id="available", text=text, refs=["source"])],
                    sources=[dict(id="source", title=f"{identifier} source", attribution=f"{identifier} citation")])

    code = r"""
    require 'src/PrivateV1/PageSchema.php';
    require 'src/PrivateV1/RequiredPageContentUnavailable.php';
    require 'src/PrivateV1/PageResolver.php';
    [$documents, $articles, $reviewed, $export] =
        json_decode(stream_get_contents(STDIN), true, flags: JSON_THROW_ON_ERROR);
    try {
        $inclusions = null;
        $page = App\PrivateV1\PageResolver::resolve(
            'parent', $documents, $articles, [], [], 'en', $export, $reviewed, $inclusions
        );
        $result = ['page' => $page, 'inclusions' => $inclusions];
    } catch (DomainException $error) {
        $result = ['error' => $error->getMessage(), 'code' => $error->getCode()];
    }
    echo json_encode($result, JSON_THROW_ON_ERROR);
    """

    def resolve(export=False, reviewed=None):
        return json.loads(subprocess.check_output(
            ["php", "-r", code], cwd=Path(__file__).resolve().parents[1],
            input=json.dumps([documents, articles, reviewed or {}, export]).encode(), timeout=10,
        ))

    parent = article("parent", "Independent sourced paragraph.")
    child = article("child", "Child text with a [related page](leaf).")
    child["relations"] = [dict(target="leaf")]
    leaf = article("leaf", "Nested sourced paragraph.")
    articles = dict(parent=parent, child=child, leaf=leaf)
    last = dict(kind="paragraph", key="after", source=dict(provider="text.localized", values=dict(en="After.")))
    siblings = [passage("before", "available"), include("entry", "child"), last]
    required = passage("required", "withdrawn", required=True)
    child_body = [passage("child-text", "available"), include("nested", "leaf"), required]
    documents = dict(parent=document("parent", siblings, article=True),
                     child=document("child", child_body, article=True),
                     leaf=document("leaf", [passage("leaf-text", "available")], article=True))
    reviewed = {"child": {}}
    child["passages"].append(dict(id="withdrawn", text="Required text.", refs=["withdrawn"]))
    child["sources"].append(dict(id="withdrawn", title="Withdrawn source"))
    page = resolve(reviewed=reviewed)
    assert page["inclusions"] == {"entry": "child"}
    entry = page["page"]["body"][1]
    assert entry["target"] == "child" and entry["children"][1]["target"] == "leaf"

    child["sources"].pop()
    for export in (False, True):
        for compositions in ({}, reviewed):
            result = resolve(export, compositions)
            assert "page" in result, result
            page = result["page"]
            assert [(node["key"], node["text"]) for node in page["body"]] == [
                ("before", "Independent sourced paragraph."), ("after", "After."),
            ]
            assert page["body"][0]["refs"] == ["parent:1:source"]
            assert page["body"][0]["author_credits"] == ["parent author"]
            assert [source["id"] for source in page["sources"]] == ["parent:1:source"]
            assert page["credits"] == ["parent citation", "parent author"]
            assert not result["inclusions"]
    siblings[1]["required"] = True
    for compositions, status in (({}, 0), (reviewed, 404)):
        assert resolve(reviewed=compositions) == dict(error="Required page content unavailable.", code=status)
    del siblings[1]["required"]

    child_body.insert(0, include("cycle", "parent"))
    assert resolve() == dict(error="Cyclic page inclusion.", code=0)
    child_body.pop(0)
    for index in range(25):
        key = f"depth-{index}"
        documents[key] = document(key, [include("next", f"depth-{index + 1}")])
    siblings[1] = include("entry", "depth-0")
    assert resolve() == dict(error="Page exceeds resolution depth.", code=0)

    siblings[:] = [include(f"entry-{index}", "child") for index in range(12)]
    child["passages"].extend(dict(id=f"unused-{index}") for index in range(220))
    limit = dict(error="Page exceeds resolution limits.", code=0)
    assert resolve() == limit
    del child["passages"][2:]
    child["passages"][0]["text"] = "a" * 400_000
    assert resolve() == limit


def inclusion_ancestry():
    make = runpy.run_path(str(Path(__file__).with_name("v1-reader.py")))["article"]
    rows = {k: make(k, k.title()) for k in ("child", "parent", "grandparent")}
    for owner, target in (("parent", "child"), ("grandparent", "parent")):
        document = dict(schema_version=1, revision=1, purpose="article", page_id=owner,
                        subject=dict(provider="knowledge.record", id=owner),
                        title=dict(provider="knowledge.field", field="title"),
                        body=[dict(kind="section", key="group", heading=dict(fr="Fiches"),
                                   children=[dict(kind="include_page", key="entry",
                                                  source=dict(provider="pages.by_id", page_id=target),
                                                  display=dict(original_link=False))])])
        rows[owner]["_composition"] = dict(document=document, media={}, omissions=[])
    code = r"""
    require 'vendor/autoload.php';
    $state = json_decode(stream_get_contents(STDIN), true, flags: JSON_THROW_ON_ERROR);
    $pages = App\PrivateV1\PageLibrary::build($state, 'fr', false)['pages'];
    echo json_encode($pages, JSON_THROW_ON_ERROR);
    """
    def build():
        return json.loads(subprocess.check_output(
            ["php", "-r", code], cwd=Path(__file__).resolve().parents[1], input=json.dumps({"catalog": rows}).encode()))
    pages = build()
    assert [p["id"] for p in pages["child"]["parents"]] == ["parent"]
    assert pages["child"]["parents"][0]["anchor"] == "entry"
    assert [p["id"] for p in pages["parent"]["parents"]] == ["grandparent"]
    included, = pages["parent"]["body"][0]["children"]
    assert included["children"] and "target" not in included
    rows["parent"]["published"] = False
    assert not build()["child"]["parents"]
    rows["parent"]["published"] = True
    parent_body = rows["parent"]["_composition"]["document"]["body"]
    parent_body.append(dict(kind="paragraph", key="independent",
                            source=dict(provider="text.localized", values=dict(en="Independent paragraph."))))
    rows["child"]["_composition"] = dict(document=dict(
        schema_version=1, revision=1, purpose="article", page_id="child",
        subject=dict(provider="knowledge.record", id="child"),
        title=dict(provider="knowledge.field", field="title"),
        body=[dict(kind="paragraph", key="missing", required=True,
                   source=dict(provider="knowledge.passage", text_id="withdrawn"))],
    ), media={}, omissions=[])
    pages = build()
    assert "child" not in pages
    assert [node["key"] for node in pages["parent"]["body"]] == ["independent"]
    assert [p["id"] for p in pages["parent"]["parents"]] == ["grandparent"]


def figure(app, evidence):
    from v1_api import run
    import secrets
    fixture = runpy.run_path(str(Path(__file__).with_name("v1-assets.py")))
    png = fixture["png"]()
    digest = fixture["sha"](png)
    directory = Path(app.home) / "media"
    directory.mkdir(exist_ok=True)
    (directory / digest).write_bytes(png)
    operator = app.account("curator", ["C05","C03"])
    terms = dict(license="Invented terms", evidence=dict(id=evidence,revision=2),
                 rights=fixture["RIGHTS"], validFrom=0, validUntil=None)
    payload = dict(terms, action="provision", id="custody", revision=0, sha256=digest, mime="image/png",
                   credit={"en":"Fixture Author"}, reason="Signed image")
    run(dict(home=app.home, public=False, key=operator, op="C05", cli=True,
             token=secrets.token_hex(12), body=json.dumps(payload)))
    fragment = dict(kind="region", revision=1, x=4, y=1, width=3, height=2)
    rendition = dict(terms, id="primary", source=dict(id="custody",revision=1), fragments=[fragment])
    app.call(operator,"C03",id="sample",revision=0,reason="Approved selection",renditions=[rendition])
    return dict(kind="figure",key="diagram",source=dict(provider="media.asset",asset_id="sample"),
                select=dict(rendition="primary",fragment=fragment),
                display=dict(alt={"fr":"Extrait du schéma","en":"Diagram excerpt"}))


def exercise(app):
    from v1_public import snapshot
    web_get = runpy.run_path(str(Path(__file__).with_name("v1-reader.py")))["web_get"]
    home = Path(app.home)
    author = app.account("writer", ["P03","P05","P07","P08","P10","L01","L02","C01","C02"])
    reviewer = app.account("reader", ["D01","D02","D03","D04","D05","P11"])
    evidence = app.evidence(author)
    draft = app.call(author, "P03", title="Observatoire", category="Édifice", statement="Observation fictive.",
                     sources=[evidence], variants=[dict(field="title", lang="en", text="Observatory")],
                     facts=[dict(id="date", label="Construction",status="unknown",value=None,
                                 reason="Aucune année dans le registre.",evidence=[evidence])])
    key = draft["id"]
    form = app.call(author,"L01", id=key)
    answers = {q:dict(status="no-evidence",scopeChecked="Test register",reason="No named record")
               for q in form["questions"]}
    linked = app.call(author,"L02",id=key, revision=1,questionnaireVersion=form["questionnaireVersion"],
                      answers=answers, reason="Checked related subjects")
    baseline = app.call(author,"C01",id=key)["baseline"]
    baseline["revision"] += 1
    baseline["body"] = [baseline["body"][0],dict(kind="section",key="timeline",
                        heading={"fr":"Repères","en":"Milestones"}, children=baseline["body"][1:])]
    baseline["body"].append(figure(app,evidence))
    request = dict(id=key,revision=linked["revision"],reason="Group chronology",document=baseline)
    preview = app.call(author,"C02",action="preview",**request)
    edited = app.call(author,"C02",action="apply",previewDigest=preview["previewDigest"],**request)
    check = app.call(author,"P07",id=key,revision=edited["revision"])
    submitted = app.call(author,"P08",id=key,revision=edited["revision"],checkId=check["checkId"])
    saved = app.call(author,"P05",id=key)["proposal"]
    decided = app.decide(reviewer,submitted,"proposal",key,saved["claims"])
    assert all(entry["status"]=="completed" for entry in decided["effects"]), decided["effects"]
    article = snapshot(home)["catalog"][baseline["page_id"]]
    assert article["_composition"]["document"]==baseline
    assert article["facts"][0]["status"]=="unknown"
    assert not article["sections"] and article["leadRefs"]
    assert article["variants"]["title"][0]["text"]=="Observatory"
    result = app.call(None,"R01",q="Observatoire",lang="fr")
    assert "Observatoire" in str(result) and "_composition" not in str(result)
    record = app.call(None, "R02", id=article["id"])["article"]
    citation = app.call(None, "R03", id=record["sources"][0]["citationId"])
    source = citation["source"]
    edition = source["edition"]
    assert edition and source["editionLabel"] == "Edition 1"
    url = f"/v1/sources/{source['id']}/editions/"
    reuse = json.loads(web_get(home, url + edition + "?use=reference"))
    assert reuse["editionLabel"] == "Edition 1" and reuse["useAllowed"]
    assert {ref["id"] for ref in reuse["references"]} == {article["id"]}
    web_get(home, url + "unknown", status=404)
    evidence_digest = hashlib.sha256(b"test edition").hexdigest()
    assert evidence_digest not in json.dumps([article, record, citation, reuse])
    export = app.call(None,"R05",targets=[article["id"]],lang="en")
    package = json.dumps(export["package"],ensure_ascii=False)
    assert "Milestones" in package and "_composition" not in package and evidence not in package
    assert evidence_digest not in package
    from v1_api import run
    assert run(dict(home=app.home,op="R12",cli=True,public=False,body=json.dumps({"package":package})))["valid"]
    return article["id"]


if __name__ == "__main__":
    os.umask(0o077)
    subprocess.run(["php", Path(__file__).with_name("discography.php")], check=True, timeout=15)
    optional_inclusion()
    Instance = runpy.run_path(str(Path(__file__).with_name("v1-workflow.py")))["Instance"]
    inclusion_ancestry()
    with tempfile.TemporaryDirectory() as name:
        exercise(Instance(Path(name)/"instance"))
        print("Reviewed article, gap, questionnaire, edited composition, search and offline export passed.")

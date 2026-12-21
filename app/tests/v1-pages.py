"""One reviewed multilingual article with a documented gap, a questionnaire and a page edit."""
import hashlib
from pathlib import Path
import os
import json
import runpy
import subprocess
import tempfile

Instance = runpy.run_path(str(Path(__file__).with_name("v1-workflow.py")))["Instance"]
web_get = runpy.run_path(str(Path(__file__).with_name("v1-reader.py")))["web_get"]
from v1_public import snapshot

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
    inclusion_ancestry()
    with tempfile.TemporaryDirectory() as name:
        exercise(Instance(Path(name)/"instance"))
        print("Reviewed article, gap, questionnaire, edited composition, search and offline export passed.")

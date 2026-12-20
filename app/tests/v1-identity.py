"""One reversible two-head merge followed by a reviewed extraction."""
from pathlib import Path
import os
import runpy
import tempfile

Instance = runpy.run_path(str(Path(__file__).with_name("v1-workflow.py")))["Instance"]
from v1_public import snapshot


def exercise(home):
    app = Instance(home)
    author = app.account("writer", ["P01","P03","P05","P07","P08","P10"])
    reviewer = app.account("reviewer", ["D01","D02","D03","D04","D05","P11"])
    evidence = app.evidence(author)

    def publish(name, **args):
        row = app.call(author, "P03", title=name, statement=name+" (fiction)", sources=[evidence], **args)
        check = app.call(author, "P07", id=row["id"], revision=1)
        submitted = app.call(author,"P08", id=row["id"],revision=1,checkId=check["checkId"])
        receipt = app.decide(reviewer,submitted,"proposal",row["id"],row["claims"])
        assert all(item["status"]=="completed" for item in receipt["effects"]), receipt["effects"]
        return receipt

    def articles():
        return {value["title"]:value for value in snapshot(home)["catalog"].values()}

    def ref(name):
        return {key:articles()[name][key] for key in ("id","revision")}

    publish("Old tower")
    publish("Tower")
    target = ref("Tower")
    merged = publish("Clock tower",type="merge",target=target,base=ref("Old tower"))
    assert list(articles())==["Clock tower"] and ref("Clock tower")["id"]==target["id"]
    decision = merged["decision"]["id"]
    version = merged["subject"]["revision"]
    case = app.call(app.root,"D11",id=decision,revision=version,configurationRevision=0,
                    scope="replacement",reason="Two different buildings")["review"]
    lease = app.call(reviewer,"D02",id=case["id"],revision=case["revision"],duration=600)
    examined = app.call(reviewer,"D04",id=case["id"],revision=lease["revision"],
                        assignmentId=lease["assignment"]["id"],evidenceInspected=[evidence],
                        findings=[dict(claimId="claim-1",verdict="insufficient",evidence=[evidence],
                                       reason="Different buildings")],recommendation="hold",reason="Ambiguous names")
    preview = app.call(app.root,"D06",kind="proposal",subjectId=merged["subject"]["id"],revision=version,
                       reviewId=case["id"],reviewRevision=examined["revision"],outcome="hold")
    successor = app.call(app.root,"D12",id=decision,previewId=preview["id"],reason="Hold the merge")
    result = app.call(app.root,"D13",id=successor["id"],decisionId=successor["id"],revision=version)
    assert set(articles())=={"Tower","Old tower"}, result["effects"]
    assert all(item["title"] != "Clock tower" for item in snapshot(home)["catalogVersions"][target["id"]])
    publish("Clock",type="split",target=ref("Tower"))
    assert len(articles())==3 and articles()["Clock"]["relations"][0]["target"]==target["id"]
    assert any(edge["target"] == target["id"]
               for edge in app.call(app.root, "R02", id=ref("Clock")["id"])["article"]["relations"])
    publish("Dial",facts=[dict(id=name,label=name,status="documented",value=value,evidence=[evidence])
                         for name,value in (("width","17 mm"),("depth","200 mm"))])
    dial = ref("Dial")
    receipt = app.call(author,"P01",proposal_id="correct-width",base="a"*40,target=dial,sources=[evidence],
                       change=dict(kind="replace_measurement",factId="width",value="18.25",unit="mm"))
    key = receipt["proposalId"]
    draft = app.call(author,"P05",id=key)["proposal"]
    check = app.call(author,"P07",id=key,revision=1)
    submitted = app.call(author,"P08",id=key,revision=1,checkId=check["checkId"])
    applied = app.decide(reviewer,submitted,"proposal",key,draft["claims"])
    assert ref("Dial")==dict(dial,revision=2),applied["effects"]
    assert [f["value"] for f in articles()["Dial"]["facts"]]==["18.25 mm","200 mm"]
    assert articles()["Dial"]["lead"]=="Dial (fiction)"
    assert app.call(app.root,"O12",action="O03",entity=app.call(author,"O01")["id"])["items"]
    print("Approved merge, human reversal, linked extraction and preserved article identity passed.")


if __name__ == "__main__":
    os.umask(0o077)
    with tempfile.TemporaryDirectory() as name:
        exercise(Path(name)/"instance")

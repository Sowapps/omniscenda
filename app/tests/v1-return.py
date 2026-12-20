"""Ordinary author and reviewer workflow from returned draft to reviewed correction."""
from pathlib import Path
import os
import runpy
import tempfile

Instance = runpy.run_path(str(Path(__file__).with_name("v1-workflow.py")))["Instance"]
from v1_public import snapshot


def exercise(home):
    app = Instance(home)
    call = app.call
    author = app.account("author",["P03","P05","P06","P07","P08","P09","P10","O18"])
    reviewer = app.account("assessor",["D01","D02","D03","D04","D05","P11"])
    evidence = app.evidence(author)
    draft = call(author,"P03",statement="Initial wording",sources=[evidence])
    key = draft["id"]

    def submit(row, outcome, reason, previous=None):
        check = call(author,"P07",id=key,revision=row["revision"])
        item = call(author,"P08",id=key,revision=row["revision"],checkId=check["checkId"])
        case = call(reviewer,"D02",id=item["reviewId"],revision=1,duration=600)
        assessment = call(reviewer,"D04",id=case["id"],revision=case["revision"],
                          assignmentId=case["assignment"]["id"],evidenceInspected=[evidence],
                          findings=[dict(claimId="claim-1",verdict="supported",evidence=[evidence],reason="On file")],
                          recommendation=outcome,reason=reason)
        preview = call(app.root,"D06",kind="proposal",subjectId=key,revision=item["revision"],
                       reviewId=case["id"],reviewRevision=assessment["revision"],outcome=outcome)
        assert preview["status"]=="ready" and preview["predecessorId"]==previous,preview
        action = {"id":previous} if previous else {}
        decision = call(app.root,"D12" if previous else "D07",previewId=preview["id"],reason=reason,**action)
        reply = call(author,"P09",id=key,revision=item["revision"],reason="Late withdrawal")
        assert reply["status"]=="pending" and reply["decisionId"]==decision["id"]
        return call(app.root,"D13",id=decision["id"],decisionId=decision["id"],revision=item["revision"])["subject"]

    returned = submit(draft,"request-changes","Narrow the scope")
    assert call(author,"P05",id=key)["decisionReason"]=="Narrow the scope"
    assert call(author,"O18")["items"][0]["reason"]=="Narrow the scope"
    correction = call(author,"P06",id=key,revision=returned["revision"],reason="Scope narrowed",
                      replacement=dict(statement="Precise wording",sources=[evidence]))["proposal"]
    revised = submit(correction,"approve","Correction checked",returned["decisionId"])
    assert revised["status"]=="approved" and len(snapshot(home)["catalog"])==1
    print("Return, notification, revision, predecessor review, pending receipt and publication passed.")


if __name__=="__main__":
    os.umask(0o077)
    with tempfile.TemporaryDirectory() as name:
        exercise(Path(name)/"instance")

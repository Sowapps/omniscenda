"""Capacity, approved programme, exact attempt, settlement and resumable intake."""
from pathlib import Path
import os
import runpy
import tempfile
import time

Instance = runpy.run_path(str(Path(__file__).with_name("v1-workflow.py")))["Instance"]
from v1_core import digest

os.umask(0o077)
with tempfile.TemporaryDirectory() as name:
    app = Instance(Path(name)/"instance")
    curator = app.account("curator", ["P10", "A01", "T02"])
    reviewer = app.account("reviewer", ["D01","D02","D03","D04","D05","P11"])
    worker = app.account("metered", ["A08","A27","A10","G04","W02"], kind="service",
                         controller=app.call(curator,"O01")["id"])
    evidence = app.evidence(curator)
    claims = [{"id":"need", "text":"Verify the edition", "evidence":[evidence]}]
    now = int(time.time())
    plan = app.call(curator, "A01", topic="Observed material", scope="One book", sources=[evidence], claims=claims,
                    provider="local", recurrence="once", timeZone="UTC", deadline=now+3600,
                    schedule=dict(startLocal=time.strftime("%Y-%m-%dT%H:%M",time.gmtime(now)),windowSeconds=300,amount=10),
                    limits={"budget":30,"perRun":10})
    target = dict(identity="visible-item",predicate="test",language="fr",period=None,intendedUse=None,qualifiers={})
    page = dict(programme="p1",revision=1,items=[dict(key="1",target=target)])
    assert app.call(app.root,"A29",**page) == app.call(app.root,"A29",**page)
    need, = app.call(app.root,"T01",programmeId=plan["plan"]["programmeId"])["items"]
    plan = app.call(curator,"T02",id=plan["plan"]["id"],revision=1,reason="Verify imported need",
                    targets=[dict(id=need["id"],revision=need["revision"],amount=10)])
    receipt = {"revision":plan["plan"]["revision"],"reviewId":plan["review"]["id"]}
    approved = app.decide(reviewer, receipt, "plan", plan["plan"]["id"], claims)["subject"]
    slot = dict(revision=approved["revision"], windowStart=now, windowEnd=now+300, amount=10, expiresAt=now+180)
    assert not app.call(app.root,"A05",id=approved["id"],**slot)["eligible"]
    window = {"id":"local-1","class":"daily","startsAt":now-60,"endsAt":now+7200,
              "observedAt":now,"refreshAt":now+600,"protected":10,"remaining":40}
    app.call(app.root,"A25", provider="local", domains=["general"], unit="items", required=["daily"], windows=[window])
    assert app.call(app.root,"A05",id=approved["id"],**slot)["eligible"]
    due, = app.call(app.root,"W11",planIds=approved["id"])["items"]
    assert due["state"] == "due", due
    submit = dict(planId=approved["id"],revision=approved["revision"],windowStart=due["windowStart"])
    queued = app.call(app.root,"W12",**submit)
    first = queued["job"]
    assert app.call(app.root,"W12",**submit)["job"]["id"] == first["id"]
    lease = dict(id=first["id"],hostId="test-host",attemptId=first["attempts"][0]["id"])
    claimed = app.call(worker,"A27",revision=first["revision"],**lease)
    assert claimed["target"]["identity"] == target["identity"]
    beat = app.call(worker,"W02",revision=claimed["job"]["revision"],**lease)
    app.call(worker,"G04",jobId=first["id"],jobRevision=beat["job"]["revision"],attemptId=claimed["attemptId"],
             step="submit",outcome="unresolved",rationale="Checking the second observation",
             unresolved=["Identify the missing edition"],usage=dict(receiptId="meter-1",unit="items",amount=8))
    summary = app.call(app.root,"G05",id=first["id"])
    assert len(summary["reports"]) == 1 and summary["missingQuotaObservations"] == 1
    app.call(worker,"A10",jobId=first["id"],jobRevision=beat["job"]["revision"],attemptId=claimed["attemptId"],
             hostId="test-host",
             edition="Edition 1",accessBasis=evidence,claims=claims,gaps=[])
    bill = queued["reservation"]
    app.call(app.root,"A18",id=bill["id"],revision=bill["revision"],attemptId=claimed["attemptId"],
             actual=8,reason="Measured offline use")
    assert app.call(app.root,"A16",provider="local")["available"] == 22
    assert len(app.call(app.root,"A28")["items"]) == 1
    entries = [dict(key="1",title="Sample",edition="Edition 1")]
    package = app.call(app.root,"A26",entries=entries, digest=digest(entries),source=evidence,rights=evidence)
    assert package["revision"] == 1
    print("Approved slot, capacity, worker, settlement, checkpoint and package passed.")

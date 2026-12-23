"""Capacity, approved programme, exact attempt, settlement and resumable intake."""
from pathlib import Path
import hashlib
import json
import os
import runpy
import secrets
import tempfile
import time

Instance = runpy.run_path(str(Path(__file__).with_name("v1-workflow.py")))["Instance"]
from v1_api import run
from v1_core import Problem, digest


class ScheduleInstance(Instance):
    def supervisor(self, reference):
        key = secrets.token_hex(32)
        actor = self.call(self.root, "O03", kind="agent", identityRef=reference, supervisor=True,
                          fingerprint=hashlib.sha256(key.encode("ascii")).hexdigest())
        return key, actor["id"]

    def grant(self, principal, actions, *, ceiling=100, domain="general"):
        return self.call(self.root, "O07", principal=principal, actions=actions,
                         ceiling=ceiling, expires=int(time.time()) + 600, domain=domain)

    def reject(self, status, key, op, **data):
        try:
            self.call(key, op, **data)
        except Problem as error:
            assert error.status == status, (op, error.status, str(error))
        else:
            raise AssertionError(f"{op} unexpectedly succeeded")


def check_supervision(app, plan, slot, curator, evidence, claims):
    reader, reader_id = app.supervisor("shared-agenda-reader")
    pilot, pilot_id = app.supervisor("shared-agenda-controller")
    app.grant(reader_id, ["A02", "A03", "A09", "A16", "W11"], ceiling=0)
    app.grant(pilot_id, ["A03", "W11", "A05", "A06", "A07"])
    app.grant(pilot_id, ["A04", "A08"], domain="other")
    plan_id = plan["id"]
    ref = dict(id=plan_id, revision=plan["revision"])
    other_owner = app.account("other-creator", ["A01"])
    other_plan = app.call(other_owner, "A01", topic="Independent programme", scope="Private working notes",
                          sources=[evidence], claims=claims, provider="local", recurrence="once",
                          timeZone="UTC", deadline=plan["deadline"], limits=plan["limits"])["plan"]
    visible = app.call(reader, "A02")["items"]
    assert {row["owner"] for row in visible} == {plan["owner"], other_plan["owner"]}
    assert all(not {"scope", "sources", "claims", "roleRun", "sourcePolicy", "targetAttachments"} & row.keys()
               for row in visible)
    assert app.call(reader, "A03", id=plan_id)["plan"]["programmeCreator"] == plan["owner"]
    assert app.call(reader, "A16", provider="local")["available"] == 30
    app.reject(403, reader, "A03", id=plan_id, domain="other")
    app.reject(404, pilot, "A04", **ref, domain="other", changes={"limits": plan["limits"]}, reason="Wrong domain")
    app.reject(403, reader, "P11", id=evidence)
    app.reject(403, reader, "A09", worker=plan["owner"])
    app.reject(403, reader, "W01", mode="execute", windows=[dict(planId=plan_id, **slot)])
    app.reject(403, reader, "W12", planId=plan_id, revision=plan["revision"], windowStart=slot["windowStart"])
    ordinary = app.account("ordinary-agent", ["A04", "A05", "A06", "A08", "W11"],
                           kind="agent", controller=app.call(curator, "O01")["id"])
    app.reject(403, ordinary, "A05", id=plan_id, **slot)
    app.reject(403, ordinary, "A06", **ref, reason="Other creator")
    app.reject(403, ordinary, "A08", planId=plan_id, **slot)
    app.reject(403, pilot, "A04", **ref, changes={"deadline": plan["deadline"] + 60}, reason="No domain grant")
    app.reject(403, pilot, "A08", planId=plan_id, **slot)

    before = app.call(reader, "A09")
    due, = app.call(reader, "W11", planIds=plan_id)["items"]
    assert due["state"] == "due" and due["canSubmit"] is False
    assert app.call(reader, "A09") == before
    app.reject(403, other_owner, "W11", planIds=plan_id)
    assert app.call(pilot, "A05", id=plan_id, **slot)["eligible"]
    assert app.call(reader, "A09") == before

    app.grant(pilot_id, ["A04", "W12"])
    occurrence = dict(planId=plan_id, revision=plan["revision"], windowStart=due["windowStart"])
    app.reject(403, pilot, "W12", **occurrence)
    app.grant(pilot_id, ["A08"], ceiling=9)
    assert not app.call(pilot, "W11", planIds=plan_id)["items"][0]["canSubmit"]
    app.reject(403, pilot, "W12", **occurrence)
    run_grant = app.grant(pilot_id, ["A08"], ceiling=10)
    assert app.call(pilot, "W11", planIds=plan_id)["items"][0]["canSubmit"]

    app.reject(403, pilot, "A04", **ref, changes={"sources": []}, reason="Editorial content")
    revised = app.call(pilot, "A04", **ref, changes={"limits": {"budget": 35, "perRun": 10}},
                       reason="Increase the operating budget")
    successor = revised["plan"]
    assert successor["status"] == "pending" and successor["programmeCreator"] == plan["owner"]
    assert not app.call(pilot, "A03", id=plan_id)["canRevise"]
    assert "settings" not in revised["review"] and "claims" not in successor
    full = app.call(app.root, "A03", id=successor["id"])["plan"]
    assert full["authorController"] == plan["authorController"] and full["owner"] == pilot_id
    assert full["claims"] == plan["claims"] and full["roleRun"] == plan["roleRun"]
    app.reject(409, pilot, "A08", **dict(slot, planId=successor["id"], revision=successor["revision"]))

    paused = app.call(curator, "A06", **ref, reason="Human hold")["pause"]
    assert paused["protected"]
    app.reject(403, pilot, "A07", **ref, pauseRevision=paused["revision"], reason="Cannot lift human hold")
    app.reject(409, pilot, "W12", **occurrence)
    assert app.call(reader, "W11", planIds=plan_id)["items"][0]["state"] == "blocked"
    app.call(curator, "A07", **ref, pauseRevision=paused["revision"], reason="Human hold lifted")
    paused = app.call(pilot, "A06", **ref, reason="Operations pause")["pause"]
    assert not paused["protected"] and paused["actorId"] == pilot_id
    app.call(pilot, "A07", **ref, pauseRevision=paused["revision"], reason="Operations resumed")

    token = secrets.token_hex(12)
    message = dict(home=app.home, public=True, key=pilot, op="W12", token=token,
                   body=json.dumps(occurrence))
    queued = run(message)
    assert run(message) == queued
    app.call(app.root, "O08", id=run_grant["id"], revision=run_grant["revision"], reason="Return to observation")
    try:
        run(message)
    except Problem as error:
        assert error.status == 403
    else:
        raise AssertionError("A revoked amount ceiling allowed W12 replay")
    assert not {"roleRun", "result", "worker"} & queued["job"].keys()
    job, = app.call(reader, "A09")["items"]
    assert job == queued["job"]
    assert app.call(reader, "A03", id=plan_id)["progress"] == {"queued": 1}
    recorded, = app.call(reader, "W11", planIds=plan_id)["items"]
    assert recorded["state"] == "recorded", recorded

    return queued, revised, pilot

os.umask(0o077)
with tempfile.TemporaryDirectory() as name:
    app = ScheduleInstance(Path(name)/"instance")
    curator = app.account("curator", ["P10", "A01", "A06", "A07", "T02"])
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
    queued, revised, pilot = check_supervision(app, approved, slot, curator, evidence, claims)
    first = app.call(app.root,"W12",**submit)["job"]
    assert first["id"] == queued["job"]["id"]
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
    successor = revised["plan"]
    decided = app.decide(reviewer, {"reviewId":revised["review"]["id"], "revision":successor["revision"]},
                         "plan", successor["id"], claims)["subject"]
    assert decided["authorController"] == approved["authorController"]
    assert not app.call(pilot, "A03", id=approved["id"])["controlling"]
    app.reject(409, pilot, "A06", id=approved["id"], revision=approved["revision"], reason="Stale predecessor")
    assert len(app.call(app.root,"A28")["items"]) == 1
    entries = [dict(key="1",title="Sample",edition="Edition 1")]
    package = app.call(app.root,"A26",entries=entries, digest=digest(entries),source=evidence,rights=evidence)
    assert package["revision"] == 1
    print("Shared supervision, approved slot, capacity, worker, settlement, checkpoint and package passed.")

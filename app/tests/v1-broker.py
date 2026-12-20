"""One disposable, offline run through the same broker, worker and service as the console."""
from pathlib import Path
import hashlib
import json
import os
import runpy
import tempfile
import time

Instance = runpy.run_path(str(Path(__file__).with_name("v1-workflow.py")))["Instance"]
from v1_runner import LocalAPI, Runner
from v1_core import Problem

os.umask(0o077)
with tempfile.TemporaryDirectory() as name:
    home = Path(name)/"instance"
    app = Instance(home)
    curator = app.account("curator", ["P10", "A01"])
    reviewer = app.account("reviewer", ["D01","D02","D03","D04","D05","P11"])
    worker = app.account("worker", ["A08","A27","A10","A18","G04","W06","W07","W08","W09","W10"],
                         kind="service",controller=app.call(curator,"O01")["id"])
    key = home / "keys" / "worker.key"
    key.write_text(worker)
    evidence = app.evidence(curator)
    (home / "passages").mkdir()
    text = b"test edition"
    (home / "passages" / hashlib.sha256(text).hexdigest()).write_bytes(text)
    claims = [{"id":"need", "text":"Verify the edition", "evidence":[evidence]}]
    now = int(time.time())
    window = {"id":"local-1","class":"daily","startsAt":now-60,"endsAt":now+7200,
              "observedAt":now,"refreshAt":now+600,"protected":10,"remaining":40}
    app.call(app.root,"A25", provider="synthetic", domains=["general"], unit="requests", required=["daily"], windows=[window])
    client = LocalAPI(home,key)

    def commission(topic, mode="synthetic"):
        plan = app.call(curator, "A01", topic=topic, scope="One book", sources=[evidence], claims=claims,
                        provider="synthetic", execution=mode, recurrence="once", timeZone="UTC", deadline=now+3600,
                        limits={"budget":30,"perRun":10})
        receipt = {"revision":1,"reviewId":plan["review"]["id"]}
        approved = app.decide(reviewer, receipt, "plan", plan["plan"]["id"], claims)["subject"]
        return app.call(app.root, "A08", planId=approved["id"], revision=approved["revision"],
                        windowStart=now, windowEnd=now+300, amount=1, expiresAt=now+180)["job"]

    fixture = Path(name) / "fixture.json"
    fixture.write_text(json.dumps({"claims": [dict(claims[0], kind="fact")], "gaps": []}))
    for mode, answer, expected in (("synthetic", None, "missing-evidence"), ("fixture", fixture, "reported")):
        job = commission(mode, mode)
        result = Runner(client, job["id"], "general").run(mode, answer)
        assert result["status"] == "completed" and result["actual"] == 0, result
        assert Runner(client, job["id"], "general").run(mode, answer)["status"] == "blocked"
        row = app.call(app.root, "A11", id=result["resultId"])["result"]
        assert row["status"] == "pending" and row["retrieval"][0]["evidenceId"] == evidence
        summary = app.call(app.root, "G05", id=job["id"])
        assert len(summary["reports"]) == 1 and not summary["pendingReports"], summary
        report = summary["reports"][0]
        assert (report["step"], report["status"], report["resultId"]) == ("submit", expected, row["id"])
        assert report["attemptId"] == result["attemptId"] and report["evidence"][0]["id"] == evidence
        assert report["usage"] == {"receiptId": result["reservationId"], "unit": "requests", "amount": 0}
        assert report["elapsedSeconds"] == report["reportedAt"] - report["startedAt"]
        assert report["waitingSeconds"] >= 0
        assert summary["callUsage"]["byProviderAndUnit"] == {"synthetic": {"requests": 0}}
        assert summary["runner"][0]["effectState"] == "applied"

    job = commission("Observed interruption")

    def interrupt(operation, data, token):
        if operation == "W07":
            app.call(app.root, "O16", id=data["id"], revision=data["revision"], reason="Test stop")
            before = app.call(app.root, "G05", id=job["id"])
            assert before["pendingReports"][0]["step"] == "submit"
            assert before["runner"][0]["status"] == "stopped" and before["runner"][0]["receipt"] is None
            raise KeyboardInterrupt
        return client(operation, data, token)

    result = Runner(interrupt, job["id"], "general").run("synthetic")
    assert result["status"] == "reconcile" and result["code"] == "interrupted" and "report" not in result, result
    summary = app.call(app.root, "G05", id=job["id"])
    attempt = summary["runner"][0]
    report, = summary["reports"]
    assert not summary["pendingReports"] and report["status"] == "cancelled" and report["late"]
    assert not report["effects"] and report["resultId"] is None and report["usage"] is None
    assert (attempt["status"], attempt["usageState"], attempt["effectState"]) == ("stopped", "uncertain", "unknown")
    assert summary["callUsage"]["byProviderAndUnit"] == {}
    usage = app.call(app.root, "W05", id=job["id"])["job"]["usage"]
    app.call(app.root, "W04", id=job["id"], revision=summary["jobRevision"], attemptId=result["attemptId"],
             reservationRevision=usage["reservationRevision"], actual=0, reason="Confirm offline consumption")
    summary = app.call(app.root, "G05", id=job["id"])
    assert summary["reports"][0]["id"] == report["id"] and summary["reports"][0]["usage"]["amount"] == 0
    assert summary["runner"][0]["effectState"] == "unknown"
    assert summary["callUsage"]["byProviderAndUnit"] == {"synthetic": {"requests": 0}}
    try:
        app.call(worker, "G04", jobId=job["id"], jobRevision=summary["jobRevision"], attemptId=result["attemptId"],
                 step="submit", outcome="reported", rationale="Must remain refused after a stop")
    except Problem as error:
        assert error.status == 409, error
    else:
        raise AssertionError("G04 incorrectly accepted a late submission.")

    job = commission("Lost A10 response")

    def lose_submission_receipt(operation, data, token):
        receipt = client(operation, data, token)
        if operation == "A10":
            raise TimeoutError("The result was saved before the response was lost.")
        return receipt

    result = Runner(lose_submission_receipt, job["id"], "general").run("synthetic")
    assert result["status"] == "reconcile" and "resultId" not in result and "report" not in result, result
    summary = app.call(app.root, "G05", id=job["id"])
    report, = summary["reports"]
    assert report["resultId"] and report["usage"] is None and not summary["pendingReports"]
    assert summary["runner"][0]["usageState"] == "reserved" and summary["runner"][0]["effectState"] == "applied"
    assert b"test edition" not in (home/"application.sqlite").read_bytes()
    print("Synthetic and fixture completion, stopped summary, late metering, G04 refusal and lost A10 response passed.")

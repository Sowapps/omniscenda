"""A request made against a disposable, deliberately synthetic public catalogue."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]


def fixture(home, allowed=True, *, date_known=True, place_known=False, revision=7):
    policy = dict(read=allowed, reference=True, quote=False, export=False,
                  attribution="Archives d’essai", revoked=False)
    person = dict(id="person-1", title="Émile Beaumont", slug="emile-beaumont", revision=revision, lang="fr",
                  published=True, allowed=allowed, kind="subject", lead="Personnage fictif.", type="personne",
                  policy=policy, sections=[], relations=[], facts=[],
                  sources=[dict(id="s1", title="Registre fictif", url="", locator="Folio 8", policy=policy)])
    if date_known:
        person["facts"].append(dict(label="Date de naissance", value="1905-04-03", status="documented",
                                    reason="", refs=["s1"]))
    if place_known:
        person["facts"].append(dict(label="Lieu de naissance", value="Ville fictive", status="documented",
                                    reason="", refs=["s1"]))
    file = home / "data/state.json"
    payload = json.dumps({"catalog": {"person-1": person}})
    checksum = hashlib.sha256(("1\n"+payload).encode()).hexdigest()
    file.write_text(json.dumps(dict(payload=payload, version=1, sha256=checksum)))


def exercise():
    os.umask(0o077)
    with tempfile.TemporaryDirectory() as temp:
        home = Path(temp) / "instance"
        env = dict(os.environ, OS_PRIVATE_HOME=str(home), OS_READER_MODE="public")
        subprocess.run(["php", "bin/private.php", "init"], cwd=ROOT, env=env, check=True, stdout=subprocess.DEVNULL)
        fixture(home)

        def call(command, data, token=None, success=True):
            args = ["php", "bin/console", command, "--key-file", str(home/"keys/founder.key")]
            if token:
                args.extend(["--request-id", token])
            proc = subprocess.run(args, cwd=ROOT, env=env, capture_output=True, text=True,
                                  input=json.dumps(data), timeout=12)
            assert bool(proc.returncode) != success, (command, proc.stderr, proc.stdout[:200])
            return json.loads(proc.stdout if success else proc.stderr)

        query = {"text": "Quand est né Emile Beaumotn ?", "locale": "fr"}
        answer = call("request:create", query, "first")
        assert answer["state"] == "satisfied", answer
        part = answer["history"][-1]["assessment"]["parts"][0]
        assert part["answer"]["value"] == "1905-04-03"
        assert call("request:create", query, "first") == answer
        need = call("request:create", {"text": "Émile Beaumont: lieu de naissance"}, "second")
        assert len(call("request:list", {})["requests"]) == 2
        review = need["history"][-1]["assessment"]
        target = review["parts"][0]["targetId"]
        ranked = call("target:prioritize", {"id": target, "revision": 1, "policy": "v1-priority/1",
                      "guideRevision": "demo-1", "confidence": 80, "scores": {"benefit": 70},
                      "rationale": "Needed by the connected biography"}, "rank")
        assert ranked["effectivePriority"] == 70
        reviewed = call("request:qualify", {"id": need["id"], "revision": 1,
                        "previousAssessmentId": review["id"], "assessment": {
                            "guideRevision": "demo-1", "reason": "Two places share the same name",
                            "parts": [{"id": "place", "disposition": "clarification"}]}}, "check")
        assert reviewed["state"] == "needs-clarification"
        withdrawn = call("request:revise", {"id": need["id"], "revision": 1, "reason": "Duplicate",
                                           "action": "withdraw"}, "withdraw")
        assert withdrawn["state"] == "withdrawn"
        subprocess.run(["php", "tests/v1-http.php", str(home)], cwd=ROOT, env=env, check=True, timeout=12)
        review_queue = call("request:list", {"scope": "review"})
        partial = next(row for row in review_queue["items"]
                       if row["payload"]["text"] == "Emile Beaumont: birth date and birthplace")
        known, remaining = partial["history"][-1]["assessment"]["parts"]
        assert known["answer"]["value"] == "1905-04-03"
        assert remaining["targetDimensions"]["predicate"] == "birth_place"
        fixture(home, False)
        assert "1905-04-03" not in json.dumps(call("request:create", query, "first"))
        assert "1905-04-03" not in json.dumps(call("request:show", {"id": answer["id"]}))
        print("Request resolution, replay, withdrawal and rights recheck passed.")


def research_handoff():
    Instance = runpy.run_path(str(Path(__file__).with_name("v1-workflow.py")))["Instance"]
    from requests_store import RequestStore
    from v1_allocation import TargetIntake, recheck_need
    from v1_api import FOUNDER
    from v1_core import Context, Problem, connect, digest
    from v1_runner import LocalAPI, Runner
    from unittest.mock import patch

    def assessment(receipt):
        return receipt["history"][-1]["assessment"]

    def target(receipt):
        return assessment(receipt)["parts"][0]["targetId"]

    with tempfile.TemporaryDirectory() as temp:
        home = Path(temp) / "instance"
        app = Instance(home)
        fixture(home, date_known=False)
        requester = app.account("requester", ["A19", "A20", "A21"])
        curator = app.account("curator", ["P10", "A01", "T02"])
        reviewer = app.account("reviewer", ["D01", "D02", "D03", "D04", "D05", "P11"])
        worker = app.account("worker", ["A08", "A27", "A10", "A18", "G04", "W06", "W07", "W08", "W09", "W10"],
                             kind="service", controller=app.call(curator, "O01")["id"])
        secret = "Synthetic private context"
        first = app.call(requester, "A19", text="When was Emile Beaumont born?", locale="en")
        second = app.call(app.root, "A19", text="What is the date of birth of Emile Beaumont?", locale="en",
                          context={"subjectId": "person-1", "verification": False})
        shared = target(first)
        assert target(second) == shared
        assert len(app.call(requester, "A20")["requests"]) == 1
        for variant in (
            {"locale": "fr"},
            {"context": {"verification": True}},
            {"context": {"sourceHint": secret}},
            {"intendedUse": secret},
            {"domain": "other"},
        ):
            request = {"text": "When was Emile Beaumont born?", "locale": "en", **variant}
            assert target(app.call(app.root, "A19", **request)) != shared
        absent = "When was Unlisted Synthetic Person born?"
        unknown = [app.call(app.root, "A19", text=absent, locale="en") for _ in range(2)]
        assert target(unknown[0]) != target(unknown[1])
        queue = {item["id"]: item["dimensions"] for item in app.call(app.root, "A28")["items"]}
        assert queue[shared] == dict(identity="person-1", predicate="birth_date", qualifiers={},
                                     language="en", period=None, intendedUse=None, accessScope="general")
        assert all(queue[target(row)]["identity"].startswith("provisional:")
                   and queue[target(row)]["predicate"] == "birth_date" for row in unknown)
        encoded = json.dumps(queue)
        for private in (secret, absent, first["payload"]["text"], second["payload"]["text"],
                        first["id"], second["id"], unknown[0]["id"]):
            assert private not in encoded

        store = RequestStore(home)
        store.create("legacy-requester", "legacy", first["payload"])
        legacy = dict(queue[shared], predicate="fact", qualifiers={"question": digest(["birth date", {}])},
                      intendedUse=digest(None))
        old = store.qualify("coverage", "legacy-requester", "legacy", 1, "coverage-old",
                            {"reason":"unresolved","guideRevision":"coverage-1",
                             "parts":[{"id":"need-0","disposition":"gap","target":legacy}]})

        def recheck(key, expected=None):
            with closing(connect(home)) as db:
                db.execute("BEGIN")
                ctx = Context(db, home, FOUNDER, "A27", "general", now=int(time.time()))
                ctx.public = True
                intake = TargetIntake(ctx)
                try:
                    recheck_need(ctx, intake, intake.show_target(key))
                except Problem as error:
                    assert expected and error.status == 409 and expected in str(error), error
                else:
                    assert expected is None, expected

        recheck(target(old))
        recheck(target(unknown[0]), "provisional subject")

        evidence = app.evidence(curator)
        (home / "passages").mkdir()
        text = b"test edition"
        (home / "passages" / hashlib.sha256(text).hexdigest()).write_bytes(text)
        claims = [{"id": "material", "text": "Inspect the register", "evidence": [evidence]}]
        now = int(time.time())
        plan = app.call(curator, "A01", topic="Biographical material", scope="One book", sources=[evidence],
                        claims=claims, provider="synthetic", execution="synthetic", recurrence="once",
                        timeZone="UTC", deadline=now+3600, limits={"budget":30,"perRun":10})["plan"]
        attached = app.call(curator, "T02", id=plan["id"], revision=plan["revision"], reason="Review the shared target",
                            targets=[{"id": shared, "revision": 1, "amount": 1}])
        receipt = {"revision": attached["plan"]["revision"], "reviewId": attached["review"]["id"]}
        approved = app.decide(reviewer, receipt, "plan", plan["id"], claims)["subject"]
        window = {"id":"local-1","class":"daily","startsAt":now-60,"endsAt":now+7200,
                  "observedAt":now,"refreshAt":now+600,"protected":10,"remaining":40}
        app.call(app.root, "A25", provider="synthetic", domains=["general"], unit="requests",
                 required=["daily"], windows=[window])
        job = app.call(app.root, "A08", planId=approved["id"], revision=approved["revision"],
                       windowStart=now, windowEnd=now+300, amount=1, expiresAt=now+180)["job"]
        ranked = app.call(app.root, "T01", programmeId=approved["programmeId"], planId=approved["id"])["items"]
        blockers = {item["id"]: item["blockers"] for item in ranked}
        assert "legacy_target_pending" in blockers[target(old)]
        assert "subject_qualification_required" in blockers[target(unknown[0])]
        fixture(home, date_known=True, revision=8)
        recheck(target(old), "Current coverage")
        try:
            app.call(worker, "A27", id=job["id"], revision=job["revision"],
                     attemptId=job["attempts"][-1]["id"], hostId="stale-coverage")
        except Problem as error:
            assert error.status == 409 and "Current coverage" in str(error), error
        else:
            raise AssertionError("A27 claimed a target the current wiki had answered")
        fixture(home, date_known=False, revision=9)

        key_file = home / "keys" / "worker.key"
        key_file.write_text(worker)
        runner = Runner(LocalAPI(home, key_file), job["id"], "general")
        with patch.dict(os.environ, OS_READER_MODE="public"):
            outcome = runner.run("synthetic")
        assert outcome["status"] == "completed" and outcome["actual"] == 0, outcome
        assert runner.target == queue[shared]

        fixture(home, date_known=True, place_known=True, revision=10)
        for row in (first, second):
            checked = app.call(app.root, "A23", id=row["id"], revision=row["revision"], action="resolve",
                               previousAssessmentId=assessment(row)["id"],
                               assessment={"reason":"Review the updated register","guideRevision":"coverage-1",
                                           "parts":[]})
            assert checked["state"] == "satisfied"
            assert assessment(checked)["parts"][0]["answer"]["value"] == "1905-04-03"
        assert shared not in {item["id"] for item in app.call(app.root, "A28")["items"]}
        imported = app.call(app.root, "A29", programme="synthetic-import", revision=1,
                            nextCursor="next", items=[{"key":"one","target":queue[shared]}])
        assert imported == {"nextCursor":"next","done":False,"added":1,"skipped":0}
        complete = app.call(app.root, "A29", programme="synthetic-import", revision=1, cursor="next",
                            items=[{"key":"one","target":queue[shared]}])
        assert complete == {"nextCursor":None,"done":True,"added":0,"skipped":1}
        assert shared in {item["id"] for item in app.call(app.root, "A28")["items"]}
        print("Shared target, synthetic worker handoff, sourced closure and import replay passed.")


if __name__ == "__main__":
    exercise()
    research_handoff()

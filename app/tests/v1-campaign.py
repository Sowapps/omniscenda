"""Exercise the application campaign with a disposable collector and protocol double."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import secrets
import tempfile
import time
import unittest
from unittest.mock import patch

Instance = runpy.run_path(str(Path(__file__).with_name("v1-workflow.py")))["Instance"]
from v1_campaign import LocalAPI, run_next
from v1_core import Problem


class Campaign(unittest.TestCase):
    def setUp(self):
        old = os.umask(0o077)
        self.addCleanup(os.umask, old)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = self.root / "instance"
        self.app = app = Instance(self.home, install=True)
        self.team = {}
        now = int(time.time())
        for role, grants in {
            "author": "A01 A02 A03 A08 A09 A11 A13 A31 W01 W11 W12 P03 P07 P08 P10 D09",
            "reviewer": "D01 D02 D03 D04 P11",
            "validator": "D06 D07 D13",
            "worker": "A08 A27 A10 A18 G04 W06 W07 W08 W09 W10",
        }.items():
            key = secrets.token_hex(32)
            fields = (dict(kind="agent", editorialRole=role) if role != "worker" else
                      dict(kind="service", controller=self.team["author"]("O01", {})["id"]))
            account = app.call(app.root, "O03", identityRef=role, **fields,
                               fingerprint=hashlib.sha256(key.encode()).hexdigest())
            app.call(app.root, "O07", principal=account["id"], actions=grants.split(),
                     ceiling=100, expires=now + 1800)
            path = self.root / (role + ".key")
            path.write_text(key)
            self.team[role] = LocalAPI(self.home, path)
        self.author = self.team["author"].key
        self.evidence = evidence = app.evidence(self.author)
        (self.home / "passages").mkdir()
        (self.home / "passages" / hashlib.sha256(b"test edition").hexdigest()).write_bytes(b"test edition")
        self.profile = dict(id="Registre fictif", edition="Edition 1", classification="identified",
                            grants=[{"use": use} for use in ("read", "reference", "store", "model")])
        app.call(app.root, "S02", **self.profile, revision=0, restrictions=[], reason="Test custody")
        app.call(app.root, "O11", id="approved", revision=0, reason="Acquisition test",
                 rules=[dict(id="acquire", match={"kind": "acquisition"}, outcome="allow")])
        revisions = {}
        for role in ("author", "reviewer", "validator"):
            check = app.call(app.root, "G02", id=role)
            row = app.call(app.root, "G03", id=role, revision=check["revision"],
                           comparisonDigest=check["comparisonDigest"], reason="Test policy")
            revisions[role] = row["role"]["revision"]
        window = dict(id="test-day", **{"class": "daily"}, startsAt=now-60, endsAt=now+7200,
                      observedAt=now, refreshAt=now+600, protected=10, remaining=40)
        app.call(app.root, "A25", provider="codex", domains=["general"], unit="requests",
                 required=["daily"], windows=[window])
        claims = [dict(id="need", text="Inspect the edition", evidence=[evidence])]
        plan = app.call(self.author, "A01", topic="Observatoire fictif", scope="One book",
                        sources=[evidence], claims=claims, provider="codex", sourcePolicy="approved",
                        roleRevisions=revisions, execution="codex", recurrence="once", timeZone="UTC",
                        deadline=now+3600, limits={"budget": 3, "perRun": 3},
                        schedule=dict(startLocal=time.strftime("%Y-%m-%dT%H:%M", time.gmtime(now)),
                                      amount=3, windowSeconds=600, priority=5, exceptions=[]))
        approved = app.decide(self.team["reviewer"].key, dict(revision=1, reviewId=plan["review"]["id"]),
                              "plan", plan["plan"]["id"], claims)["subject"]
        self.selected = {approved["id"]: approved["revision"]}
        self.turns = []

    def provider(self, prompt, schema, model, effort, seconds, *, usage, telemetry=None):
        from model_adapter import _request
        _request(prompt, schema, model, effort, seconds)
        data = json.loads(prompt)
        self.turns.append(data.get("role", "author"))
        usage.update(requests=1, total_tokens=90)
        from v1_coverage import required
        coverage = [dict(question=q, status="covered", reason="The lead identifies the object.", claimIds=["dome"])
                    for q in data.get("questions", required({}))]
        if "binding" in data:
            return dict(binding=data["binding"], coverage=coverage, claims=[dict(id="dome", kind="attribution", heading="",
                        text="Le registre mentionne une coupole.", evidence=[self.evidence]),
                        dict(id="scope", kind="attribution", heading="Inventaire",
                             text="La coupole abrite un télescope fictif.", evidence=[self.evidence])], gaps=[])
        return dict(approve=True, coverage=coverage, reasons=["The supplied record supports the attribution."] * len(data["claims"]))

    def tick(self, invoke=None):
        return run_next(self.team, "general", self.selected, invoke=invoke or self.provider)

    def coverage(self):
        return self.app.call(self.author, "A03", id=next(iter(self.selected)))["coverage"]

    def test_optional_extension_is_retained_and_questions_are_grouped(self):
        def extend(*args, **kwargs):
            reply = self.provider(*args, **kwargs)
            reply["coverage"].append(dict(question="Qui entretient la coupole ?", status="optional",
                                          reason="Contexte complémentaire.", claimIds=[]))
            return reply
        outcome = self.tick(extend)
        self.assertEqual(outcome["status"], "published", outcome)
        report = self.coverage()
        self.assertFalse(report["blocked"])
        self.assertEqual(report["counts"]["optional"], 1)
        self.assertEqual(report["counts"]["covered"], 1)
        self.assertEqual(len(report["questions"][1]["findings"]), 3)
        operator = self.app.account("count-only", ["A03"])
        counts = self.app.call(operator, "A03", id=next(iter(self.selected)))["coverage"]
        self.assertEqual(counts["counts"], report["counts"])
        self.assertNotIn("questions", counts)
        self.assertNotIn("resultId", counts)
        self.assertEqual(self.tick()["status"], "idle")
        self.app.call(self.app.root, "S02", **self.profile, revision=1,
                      restrictions=[{"use": "read"}], reason="Withdraw public reading")
        self.assertEqual(self.coverage(), {"available": False})
        view = self.app.call(self.author, "A11", id=report["resultId"])
        self.assertFalse(view["detailsAvailable"])
        self.assertNotIn("coverage", view["result"])

    def test_one_material_omission_blocks_even_unanimous_approval(self):
        def padded(*args, **kwargs):
            reply = self.provider(*args, **kwargs)
            if "claims" in reply:
                reply["claims"][1]["text"] *= 20
            if self.turns[-1] == "validator":
                reply["coverage"].append(dict(question="Que permet cet instrument ?", status="essential",
                                              reason="La fonction manque.", claimIds=[]))
            return reply
        outcome = self.tick(padded)
        self.assertEqual(outcome["status"], "held", outcome)
        self.assertEqual(outcome["actual"], 3)
        self.assertEqual(outcome["refusals"], [])
        self.assertTrue(self.coverage()["blocked"])
        self.assertEqual(self.coverage()["counts"]["essential"], 1)
        self.assertEqual(self.tick()["status"], "idle")

    def test_coverage_contract(self):
        from v1_coverage import assessment, questions
        plan = {"questions": questions(["Où ?", "Quand ?"])}
        roles = ("author", "reviewer", "validator")
        def finding(q, state="covered", refs=("x",)):
            return dict(question=q, status=state, claimIds=list(refs), reason="Motif")
        def check(rows):
            return assessment(plan, [{"id":"x"}, {"id":"y"}], [],
                              dict(reports=dict.fromkeys(roles, rows), approvals=dict(reviewer=True, validator=True)))
        self.assertFalse(check([finding("Où ?"), finding("Quand ?")])["blocked"])
        for state in ("optional", "uncertain", "excluded", "essential"):
            self.assertTrue(check([finding("Où ?"), finding("Quand ?", state, ())])["blocked"])
        for bad in ([], [finding("Où ?")], [finding("Où ?"), finding("OÙ ?")],
                    [finding("Où ?"), finding("Quand ?", refs=("other",))],
                    [finding("Où ?"), finding("Quand ?", refs=())]):
            with self.assertRaises(Problem):
                check(bad)
        for value in (["  "], ["Quand ?", "quand ?"], "not a list", list(range(13))):
            with self.assertRaises(Problem):
                questions(value)

    def commission_revision(self, article, title="Observatoire fictif", revision=1):
        prior = self.app.call(self.author, "A03", id=next(iter(self.selected)))["plan"]
        fields = ("scope", "sources", "claims", "provider", "sourcePolicy", "roleRevisions",
                  "execution", "recurrence", "timeZone", "deadline", "limits", "schedule")
        data = {k:prior[k] for k in fields}
        # Use the caller-facing local calendar, never generated occurrence properties.
        data["schedule"] = {k:data["schedule"][k] for k in
                            ("startLocal", "amount", "windowSeconds", "priority", "exceptions")}
        row = self.app.call(self.author, "A01", topic=title, questions=["Quel instrument est décrit ?"],
                            enrich=dict(id=article, revision=revision), **data)
        approved = self.app.decide(self.team["reviewer"].key, dict(revision=1, reviewId=row["review"]["id"]),
                                   "plan", row["plan"]["id"], data["claims"])["subject"]
        self.selected = {approved["id"]: approved["revision"]}

    def supplement(self, *args, **kwargs):
        reply = self.provider(*args, **kwargs)
        if "claims" in reply:
            reply["claims"][0]["text"] = "La coupole abrite un instrument."
            reply["claims"][1].update(heading="Instrumentation", text="Le registre mentionne un télescope.")
        return reply

    def test_campaign_enriches_native_without_replacing(self):
        first = self.tick()
        self.assertEqual(first["status"], "published", first)
        self.commission_revision(first["article"])
        second = self.tick(self.supplement)
        self.assertEqual(second["status"], "published", second)
        self.assertEqual(second["article"], first["article"])
        self.assertEqual(second["articleRevision"], 2)
        from v1_public import snapshot
        data = snapshot(self.home)
        current = data["catalog"][first["article"]]
        old = data["catalogVersions"][first["article"]][0]
        self.assertEqual(current["lead"], old["lead"])
        self.assertEqual(current["sections"][:len(old["sections"])], old["sections"])
        self.assertIn("Instrumentation", [s["heading"] for s in current["sections"]])
        self.assertEqual(self.tick()["status"], "idle")
        self.commission_revision(first["article"])
        self.assertEqual(self.tick()["status"], "blocked")
        self.assertEqual(len(self.turns), 6)

    def test_campaign_enriches_installed_article(self):
        article = "article-f1fa96925deee379f7343acd"
        self.commission_revision(article, "Lac Michigan")
        second = self.tick(self.supplement)
        self.assertEqual(second["status"], "published", second)
        self.assertEqual(second["article"], article)
        self.assertEqual(second["articleRevision"], 2)

        handoff = runpy.run_path(str(Path(__file__).parents[1] / "bin/publication-handoff.py"))
        packet = self.root / "review.json"
        handoff["export"](self.home, [article], "qualification", packet)
        data = json.loads(packet.read_text())["projection"]
        self.assertEqual(data["localArticleIds"], [article])
        original = json.loads((Path(__file__).parents[1] / "catalogue/knowledges/lac-michigan.json").read_text())
        self.assertEqual(data["catalogVersions"][article], [*original["versions"], original["article"]])
        self.assertEqual(data["history"][:-1], original["history"])
        self.assertEqual(data["catalog"][article]["sections"][:-1], original["article"]["sections"])

    def test_installed_addition_loses_delivery_on_restriction(self):
        article = "article-f1fa96925deee379f7343acd"
        self.commission_revision(article, "Lac Michigan")
        def scoped(*args, **kwargs):
            prompt = json.loads(args[0])
            self.assertEqual(prompt["enrich"], dict(id=article, revision=1))
            self.assertEqual(prompt["questions"], ["Quel instrument est décrit ?"])
            self.assertNotIn("temps de rétention", args[0])
            return self.supplement(*args, **kwargs)
        self.assertEqual(self.tick(scoped)["status"], "published")
        from v1_core import Context, connect
        from contextlib import closing
        with closing(connect(self.home)) as db:
            ctx = Context(db, self.home, {"id": "fixture"}, "P14")
            evidence = ctx.get("evidence", self.evidence)
            ctx.save("evidence", evidence["id"], dict(evidence, rights=dict(evidence["rights"], display=False)),
                     evidence["revision"])
        handoff = runpy.run_path(str(Path(__file__).parents[1] / "bin/publication-handoff.py"))
        with self.assertRaisesRegex(ValueError, "publication signal"):
            handoff["export"](self.home, [article], "qualification", self.root / "denied.json")
        self.assertFalse((self.root / "denied.json").exists())
        self.assertEqual(self.coverage(), {"available": False})

    def test_conflicting_installed_section_is_never_confirmed(self):
        article = "article-f1fa96925deee379f7343acd"
        self.commission_revision(article, "Lac Michigan")
        original = json.loads((Path(__file__).parents[1] / "catalogue/knowledges/lac-michigan.json").read_text())
        def conflict(*args, **kwargs):
            reply = self.provider(*args, **kwargs)
            if "claims" in reply:
                section = original["article"]["sections"][0]
                reply["claims"].append(dict(reply["claims"][1], id="collision",
                                            heading=section["heading"], text=section["text"]))
            return reply
        self.assertEqual(self.tick(conflict)["status"], "reconcile")
        from v1_public import snapshot
        self.assertNotIn(article, snapshot(self.home)["legacyOverlays"])
        self.assertEqual(self.tick()["status"], "reconcile")
        self.assertEqual(len(self.turns), 3)

    def test_missing_target_never_starts(self):
        self.commission_revision("article-" + "0"*24)
        self.assertEqual(self.tick()["status"], "blocked")
        self.assertFalse(self.turns)

    def test_lead_without_a_supported_section_is_held(self):
        def incomplete(*args, **kwargs):
            result = self.provider(*args, **kwargs)
            result["claims"].pop()
            return result
        self.assertEqual(self.tick(incomplete)["status"], "held")
        self.assertEqual(self.turns, ["author"])

    def test_refusal_and_no_replay(self):
        def refuse(*args, **kwargs):
            result = self.provider(*args, **kwargs)
            if "approve" in result:
                result["approve"] = False
            return result
        result = self.tick(refuse)
        self.assertEqual(result["status"], "held")
        self.assertEqual(result["actual"], 3)
        self.assertEqual(result["refusals"], ["reviewer", "validator"])
        self.assertEqual(self.tick()["status"], "idle")
        self.assertEqual(self.turns, ["author", "reviewer", "validator"])

    def test_unknown_charge(self):
        def interrupted(*args, **kwargs):
            self.turns.append("lost")
            raise RuntimeError("Unknown provider result")
        outcome = self.tick(interrupted)
        self.assertEqual(outcome["status"], "reconcile", outcome)
        self.assertEqual(self.tick()["status"], "reconcile")
        self.assertEqual(self.turns, ["lost"], outcome)

    def test_restriction_before_review(self):
        def restrict(*args, **kwargs):
            reply = self.provider(*args, **kwargs)
            self.app.call(self.app.root, "S02", **self.profile, revision=1,
                          restrictions=[{"use": "model"}], reason="Review model use")
            return reply
        self.assertEqual(self.tick(restrict)["status"], "reconcile")
        self.assertEqual(self.turns, ["author"])

    def test_pause_between_preview_and_effect(self):
        from v1_campaign import EditorialRun
        act = EditorialRun.act
        count = []
        def intervene(run, role, operation, **data):
            if operation == "D13":
                count.append(data)
                if len(count) == 2:
                    self.app.call(self.app.root, "A06", id=run.plan["id"], revision=run.plan["revision"],
                                  reason="Pause before publication")
            return act(run, role, operation, **data)
        with patch.object(EditorialRun, "act", intervene):
            self.assertEqual(self.tick()["status"], "reconcile")
        self.assertEqual(len(count), 2)
        with self.assertRaisesRegex(Problem, "paused"):
            self.team["validator"]("D13", dict(count[-1], domain="general"), "resume-paused")
        self.assertEqual(self.tick()["status"], "blocked")
        self.assertEqual(len(self.turns), 3)
        from v1_public import snapshot
        self.assertFalse(snapshot(self.home)["localArticleIds"])

    def test_queued_by_operator(self):
        key = next(iter(self.selected))
        now = int(time.time())
        self.app.call(self.app.root, "A08", planId=key, revision=self.selected[key],
                      windowStart=now, windowEnd=now+300, amount=3, expiresAt=now+280)
        self.assertEqual(self.tick()["status"], "published")
        self.assertEqual(len(self.turns), 3)
        self.assertEqual(self.tick()["status"], "idle")

    def test_follow_and_run_cli(self):
        import v1_campaign
        from io import StringIO
        from contextlib import redirect_stdout

        plan = self.app.call(self.author, "A03", id=next(iter(self.selected)))["plan"]
        argv = ["campaign", "--home", str(self.home), "--keys", str(self.root),
                "--follow", plan["programmeId"]]
        output = StringIO()
        with patch("sys.argv", argv), redirect_stdout(output):
            self.assertEqual(v1_campaign.main(), 0)
            argv.append("--run")
            with patch("model_adapter.check", return_value={"available": False}):
                self.assertEqual(v1_campaign.main(), 2)
            self.assertEqual(self.turns, [])
            with patch("model_adapter.check", return_value={"available": True}), \
                    patch("model_adapter.invoke", self.provider):
                self.assertEqual(v1_campaign.main(), 0)
                self.assertEqual(v1_campaign.main(), 0)
        rows = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual([row["status"] for row in rows], ["configured", "blocked", "published", "idle"])
        self.assertEqual(len(self.turns), 3)
        with self.assertRaises(Problem):
            v1_campaign.call(self.team["author"], "general", "A03", id=plan["id"],
                             precondition=lambda ctx: v1_campaign.new_topic(ctx, plan["topic"]))

    def test_human_calendar_revision_keeps_author(self):
        from v1_campaign import following
        owner = next(iter(self.selected))
        original = self.app.call(self.author, "A03", id=owner)["plan"]
        operator = self.app.account("planner", ["A03", "A04"])
        successor = self.app.call(operator, "A04", id=owner, revision=original["revision"],
                                  reason="Extend", changes={"deadline": original["deadline"]+120})
        revised = successor["plan"]
        self.assertEqual(revised["authorController"], original["authorController"])
        self.assertEqual(revised["programmeCreator"], original["owner"])
        approved = self.app.decide(self.team["reviewer"].key, dict(revision=revised["revision"],
                    reviewId=successor["review"]["id"]), "plan", revised["id"], revised["claims"])["subject"]
        selected = following(self.team, "general", {owner})
        self.assertEqual(selected, {approved["id"]: approved["revision"]})
        self.assertEqual(run_next(self.team, "general", selected, invoke=self.provider)["status"], "published")

    def test_pause_queued_settles_without_charge(self):
        key = next(iter(self.selected))
        due = self.app.call(self.author, "W11", planIds=key)["items"][0]
        ref = dict(id=key, revision=self.selected[key])
        self.app.call(self.author, "W12", planId=key, revision=ref["revision"], windowStart=due["windowStart"])
        pause = self.app.call(self.app.root, "A06", **ref, reason="Stop before dispatch")
        self.assertEqual(len(pause["stopped"]), 1)
        self.app.call(self.app.root, "A07", **ref, pauseRevision=pause["pause"]["revision"], reason="Ready")
        self.assertEqual(self.turns, [])
        self.assertEqual(self.app.call(self.app.root, "A16", provider="codex")["available"], 30)

    def test_too_small_for_campaign(self):
        key = next(iter(self.selected))
        plan = self.app.call(self.author, "A03", id=key)["plan"]
        for amount in (1, 2):
            with self.assertRaises(Problem):
                self.app.call(self.app.root, "A04", id=key, revision=plan["revision"], reason="Reduce",
                              changes={"schedule":dict(plan["schedule"], amount=amount)})
            with self.assertRaises(Problem):
                now = int(time.time())
                self.app.call(self.app.root, "A08", planId=key, revision=plan["revision"],
                              windowStart=now, windowEnd=now+300, amount=amount, expiresAt=now+280)
        self.assertEqual(self.app.call(self.author, "A09", status="queued")["items"], [])

    def test_independent_refusal_is_preserved(self):
        def disagree(*args, **kwargs):
            payload = json.loads(args[0])
            self.assertNotIn("assessment", payload)
            result = self.provider(*args, **kwargs)
            if payload.get("role") == "validator":
                result["approve"] = False
            return result
        result = self.tick(disagree)
        self.assertEqual(result["refusals"], ["validator"])
        state = json.loads((self.home / ("campaign-" + result["jobId"] + ".json")).read_text())
        self.assertFalse(state["pending"])
        self.assertFalse(state["verdicts"]["validator"]["approve"])
        self.assertTrue(self.coverage()["blocked"])
        self.assertEqual(self.coverage()["refusals"], ["validator"])
        from v1_core import Context, connect
        from contextlib import closing
        with closing(connect(self.home, readonly=True)) as db:
            ctx = Context(db, self.home, {"id":"fixture"}, "A11")
            row = ctx.get("result", result["resultId"])
            review = next(r for _, r in ctx.scan("review") if r["subjectId"] == row["id"])
        reviewer = self.team["reviewer"].key
        assigned = self.app.call(reviewer, "D02", id=review["id"], revision=1, duration=300)
        assessed = self.app.call(reviewer, "D04", id=review["id"], revision=assigned["revision"],
                                 assignmentId=assigned["assignment"]["id"], evidenceInspected=[self.evidence],
                                 findings=[dict(claimId=c["id"], verdict="supported", evidence=c["evidence"],
                                                reason="Supported") for c in row["claims"]],
                                 recommendation="approve", reason="Reconsider")
        preview = self.app.call(self.team["validator"].key, "D06", kind="result", subjectId=row["id"],
                                revision=row["revision"], reviewId=review["id"],
                                reviewRevision=assessed["revision"], outcome="approve")
        self.assertIn("evaluator refused", preview["reason"])
        self.assertNotIn("id", preview)

    def test_lost_evaluator_stops_next_charge(self):
        actor = self.team["reviewer"]("O01", {})
        def revoke(*args, **kwargs):
            reply = self.provider(*args, **kwargs)
            self.app.call(self.app.root, "O04", id=actor["id"], revision=1, scope="*",
                          reason="No further evaluations")
            return reply
        self.assertEqual(self.tick(revoke)["status"], "reconcile")
        self.assertEqual(self.turns, ["author"])

    def test_interrupted_handoff_keeps_identity(self):
        from v1_campaign import deliver
        paths = [self.root / name for name in ("packets", "receipts")]
        for path in paths:
            path.mkdir()
        with patch("v1_campaign.deliver", side_effect=KeyboardInterrupt):
            result = run_next(self.team, "general", self.selected, invoke=self.provider, handoff=("iw1", *paths))
        self.assertEqual(result["status"], "reconcile")
        self.assertEqual(self.tick()["status"], "reconcile")
        self.assertEqual(len(self.turns), 3)
        state = json.loads((self.home / ("campaign-pending-" + result["jobId"] + ".json")).read_text())
        self.assertEqual(state["phase"], "handoff")
        with self.assertRaises(Problem):
            deliver(self.home, dict(state["outcome"], articleRevision=9999), "iw1", *paths)
        self.assertFalse(list(paths[0].iterdir()))
        self.assertEqual(deliver(self.home, state["outcome"], "iw1", *paths)["status"], "exported")

    def test_service_restart_without_provider(self):
        import subprocess
        import sys
        key = next(iter(self.selected))
        command = [sys.executable, "-IB", str(Path(__file__).resolve().parents[1] / "bin/v1_campaign.py"),
                   "--home", str(self.home), "--keys", str(self.root),
                   "--programme", key + "@" + str(self.selected[key]), "--run", "--watch", "1"]
        for _ in range(2):
            process = subprocess.run(command, env={"PATH": os.environ["PATH"]},
                                     capture_output=True, timeout=15, text=True)
            self.assertEqual(process.returncode, 2)
            self.assertEqual(json.loads(process.stdout)["status"], "blocked")
        self.assertFalse(self.app.call(self.author, "A09", status="queued")["items"])

    def test_noncontrolling_programme_does_not_starve_due_work(self):
        self.selected = {"absent": 1, **self.selected}
        result = self.tick()
        self.assertEqual(result["status"], "published")
        self.assertEqual(result["programmes"][0]["planId"], "absent")

    def test_service_termination_during_turn(self):
        import subprocess
        import sys
        key = next(iter(self.selected))
        script = Path(__file__).resolve().parents[1] / "bin/v1_campaign.py"
        # Deliver a real service stop to the CLI in a child with no model credentials.
        process = subprocess.run([sys.executable, "-IB", "-c", """
import os, runpy, signal, sys
from pathlib import Path
sys.argv = sys.argv[1:]
sys.path.insert(0, str(Path(sys.argv[0]).parent))
import model_adapter
def turn(*args, **kwargs):
    try:
        os.kill(os.getpid(), signal.SIGTERM)
    finally:
        print("unwound", flush=True)
model_adapter.check = lambda: {"available": True}
model_adapter.invoke = turn
runpy.run_path(sys.argv[0], run_name="__main__")
""", script, "--home", self.home, "--keys", self.root, "--follow", key, "--run"],
            env={"PATH": os.environ["PATH"]}, capture_output=True, timeout=30, text=True)
        self.assertEqual(process.returncode, 2)
        marker, outcome = process.stdout.splitlines()
        self.assertEqual(marker, "unwound")
        self.assertEqual(json.loads(outcome)["status"], "reconcile")
        self.assertEqual(self.tick()["status"], "reconcile")
        self.assertFalse(self.turns)

    def test_campaign_claim_cannot_be_consumed_by_single_role_runner(self):
        from v1_runner import Runner
        key = next(iter(self.selected))
        due = self.app.call(self.author, "W11", planIds=key)["items"][0]
        job = self.app.call(self.author, "W12", planId=key, revision=self.selected[key],
                            windowStart=due["windowStart"])["job"]
        runner = Runner(self.team["worker"], job["id"], "general", invoke=self.provider)
        runner.mandate()
        with self.assertRaises(Problem):
            runner.claim()
        self.assertFalse(self.turns)
        self.assertEqual(self.tick()["status"], "published")

    def test_restricted_reader_early_grant_check(self):
        from v1_accounts import _actor_operations
        _actor_operations.cache_clear()
        self.addCleanup(_actor_operations.cache_clear)
        with patch.dict(os.environ, OS_READER_MODE="restricted"):
            for role in ("author", "validator"):
                if role == "validator":
                    with self.assertRaises(Problem):
                        self.tick()
                    self.assertFalse(self.turns)
                actor = self.team[role]("O01", {})
                self.app.call(self.app.root, "O07", principal=actor["id"], actions=["R02"],
                              ceiling=25, expires=int(time.time())+600)
            self.assertEqual(self.tick()["status"], "published")

    def test_pending_calendar_change_keeps_creator(self):
        source = self.app.call(self.author, "A03", id=next(iter(self.selected)))["plan"]
        fields = ("scope", "sources", "claims", "provider", "sourcePolicy", "roleRevisions",
                  "execution", "recurrence", "timeZone", "deadline", "limits", "schedule")
        pending = self.app.call(self.author, "A01", topic="Second test",
                                **{k: source[k] for k in fields})["plan"]
        successor = self.app.call(self.app.root, "A04", id=pending["id"], revision=pending["revision"],
                                  reason="Extend", changes={"deadline": pending["deadline"]+120})["plan"]
        self.assertEqual(successor["programmeCreator"], pending["owner"])
        self.assertEqual(successor["authorController"], pending["authorController"])

    def test_stored_small_reservation_before_minimum(self):
        key = next(iter(self.selected))
        now = int(time.time())
        fields = dict(planId=key, revision=self.selected[key], windowStart=now,
                      windowEnd=now+300, amount=2, expiresAt=now+280)
        with patch("v1_programmes.minimum_amount", return_value=1):
            self.app.call(self.app.root, "A17", **fields)
        with self.assertRaises(Problem):
            self.app.call(self.app.root, "A08", **fields)
        self.assertFalse(self.app.call(self.author, "A09", status="queued")["items"])

    def test_preflight_and_claim_on_different_seconds(self):
        # The real claim may start later than the lease preview. Never extend the preview.
        from v1_campaign import EditorialRun
        original = EditorialRun.claim
        offset = 0
        wall = time.time
        def later(run):
            nonlocal offset
            before = run.expires
            offset = 2
            original(run)
            self.assertEqual(run.expires, before)
        with patch("v1_api.time.time", side_effect=lambda: wall() + offset), \
                patch.object(EditorialRun, "claim", later):
            result = self.tick()
        self.assertEqual(result["status"], "published", result)

    def test_schedule(self):
        outcome = self.tick()
        self.assertEqual(outcome["status"], "published", outcome)
        self.assertEqual(outcome["actual"], 3)
        self.assertEqual(self.tick()["status"], "idle")
        self.assertEqual(self.turns, ["author", "reviewer", "validator"])


if __name__ == "__main__":
    unittest.main()

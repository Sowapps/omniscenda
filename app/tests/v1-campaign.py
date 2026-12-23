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
        data = json.loads(prompt)
        self.turns.append(data.get("role", "author"))
        usage.update(requests=1, total_tokens=90)
        if "binding" in data:
            return dict(binding=data["binding"], claims=[dict(id="dome", kind="attribution", heading="",
                        text="Le registre mentionne une coupole.", evidence=[self.evidence]),
                        dict(id="scope", kind="attribution", heading="Inventaire",
                             text="La coupole abrite un télescope fictif.", evidence=[self.evidence])], gaps=[])
        return dict(approve=True, reasons=["The supplied record supports the attribution."] * len(data["claims"]))

    def tick(self, invoke=None):
        return run_next(self.team, "general", self.selected, invoke=invoke or self.provider)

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
        self.assertEqual(result["actual"], 2)
        self.assertEqual(self.tick()["status"], "idle")
        self.assertEqual(self.turns, ["author", "reviewer"])

    def test_unknown_charge(self):
        def interrupted(*args, **kwargs):
            self.turns.append("lost")
            raise RuntimeError("Unknown provider result")
        outcome = self.tick(interrupted)
        self.assertEqual(outcome["status"], "reconcile", outcome)
        self.assertEqual(self.tick()["status"], "idle")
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
                count.append(operation)
                if len(count) == 2:
                    self.app.call(self.app.root, "A06", id=run.plan["id"], revision=run.plan["revision"],
                                  reason="Pause before publication")
            return act(run, role, operation, **data)
        with patch.object(EditorialRun, "act", intervene), self.assertRaises(Problem):
            self.tick()
        self.assertEqual(len(count), 2)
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

    def test_schedule(self):
        outcome = self.tick()
        self.assertEqual(outcome["status"], "published", outcome)
        self.assertEqual(outcome["actual"], 3)
        self.assertEqual(self.tick()["status"], "idle")
        self.assertEqual(self.turns, ["author", "reviewer", "validator"])


if __name__ == "__main__":
    unittest.main()

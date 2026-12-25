"""Offline role-settings and report checks using the real V1 revision store."""
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "bin"))
from live_provider import live_provider
import v1_roles
from v1_core import Context, Problem, connect
from v1_decisions import configuration

FOUNDER = {"id": "founder", "controller": "founder", "kind": "human", "founder": True}
AUTHOR = {"id": "author-a", "controller": "team-a", "kind": "agent", "actions": ["G01", "G04"]}
REVIEWER = {"id": "reviewer-b", "controller": "team-b", "kind": "agent", "actions": ["G04", "G05"]}
VALIDATOR = {"id": "validator-c", "controller": "team-c", "kind": "agent", "actions": ["G04"]}


class RolesTest(unittest.TestCase):
    def setUp(self):
        root = Path(os.environ.get("V1_ROLES_TEST_ROOT", ".")).resolve()
        directory = Path(self.enterContext(tempfile.TemporaryDirectory(dir=root)))
        self.home = directory / "instance"
        self.home.mkdir(mode=0o700)
        self.db = connect(self.home)
        self.addCleanup(self.db.close)
        config = directory / "config"
        config.mkdir()
        for name in ("agents.yaml", "agents.v1.yaml"):
            shutil.copyfile(APP / "config" / name, config / name)
        shutil.copytree(APP / "config/guides", config / "guides")
        self.config = self.enterContext(patch.object(v1_roles, "CONFIG", config))
        self.now = 1800000000

    def transact(self, callback, op="A08", actor=FOUNDER, domain="general"):
        self.db.execute("BEGIN IMMEDIATE")
        ctx = Context(self.db, self.home, actor, op, domain, self.now)
        try:
            result = callback(ctx)
        except BaseException:
            self.db.rollback()
            raise
        self.db.commit()
        return result

    def call(self, operation, data, actor=FOUNDER, domain="general"):
        return self.transact(lambda ctx: v1_roles.handle(ctx, data), operation, actor, domain)

    def rejected(self, status, action):
        with self.assertRaises(Problem) as failure:
            action()
        self.assertEqual(failure.exception.status, status)

    def approve(self, role, **changes):
        request = {"id": role, **changes}
        compared = self.call("G02", request)
        return self.call("G03", {**request, "revision": compared["revision"],
                                 "comparisonDigest": compared["comparisonDigest"], "reason": "Fixture approval"})

    def new_job(self, overrides=None, name="job-1"):
        def seed(ctx):
            if not ctx.get("evidence", "passage-1", optional=True):
                ctx.save("evidence", "passage-1", {
                    "status": "verified", "authenticated": True, "rights": {"cite": True}, "edition": "edition-1",
                    "digest": "fixture-digest", "locator": "p. 7",
                })
            return ctx.save("job", name, {
                "kind": "acquisition", "status": "queued", "roleEvidence": {"passage-1": 1},
                "roleUpstream": ["edition-1"], "roleEffects": ["effect-1"],
                "roleRun": v1_roles.freeze_role_run(ctx, overrides),
                "attempts": [{"id": "attempt-1", "status": "queued"}],
            })
        return self.transact(seed)

    def start(self, job, actors=None):
        actors = actors or {"author": AUTHOR, "reviewer": REVIEWER, "validator": VALIDATOR}
        self.now += 10

        def claim(ctx):
            run = v1_roles.claim_role_run(ctx, job, "attempt-1", actors)
            return ctx.save("job", job["id"], dict(job, status="running", roleRun=run,
                            attempts=[{"id": "attempt-1", "status": "running"}]), job["revision"])
        return self.transact(claim)

    def report(self, job, step, outcome="reported", **content):
        return {"jobId": job["id"], "jobRevision": job["revision"], "attemptId": "attempt-1",
                "step": step, "outcome": outcome, "rationale": "Fixture observation", **content}

    def test_compare_approve_and_freeze(self):
        request = {"id": "reviewer", "settings": {"effort": "medium",
                   "report_fields": {"assess": {"observations": "string-list"}}}}
        self.rejected(403, lambda: self.call("G02", request, AUTHOR))
        baseline = self.call("G01", {"id": "reviewer"}, AUTHOR)
        compared = self.call("G02", dict(request, overrides={"effort": "low"}))
        self.assertEqual(compared["defaults"]["effort"], "high")
        self.assertEqual(compared["roleValues"]["effort"], "medium")
        self.assertEqual(compared["resolved"]["settings"]["effort"], "low")
        self.assertIn("schema", compared["changes"])
        self.assertEqual(self.call("G01", {"id": "reviewer"}), baseline)
        self.rejected(400, lambda: self.call("G02", dict(request, overrides={"effort": "high"})))
        self.rejected(400, lambda: self.call("G02", dict(request, overrides={"provider": "elsewhere"})))
        self.rejected(400, lambda: self.call("G02", {"id": "reviewer", "settings": {
            "report_fields": {"assess": {"verdict": "boolean"}}}}))
        self.rejected(409, lambda: self.call("G03", dict(request, revision=0,
                      comparisonDigest=compared["comparisonDigest"], reason="Stale preview")))
        job = self.new_job()
        saved = self.approve("reviewer", settings=request["settings"])
        self.assertEqual(saved["configurationRevision"], 1)
        self.assertEqual(self.transact(configuration)["revision"], 1)
        self.assertEqual(self.call("G01", {"id": "reviewer", "revision": "1"})["revision"], 1)
        started = self.start(job)
        self.assertEqual(started["roleRun"]["roles"]["reviewer"]["settings"]["effort"], "high")
        self.assertFalse(started["roleRun"]["roles"]["reviewer"]["schema"]["assess"]["optional"])
        fresh = self.transact(lambda ctx: v1_roles.reassess_role_run(
            ctx, started, overrides={"reviewer": {"effort": "low"}}))
        self.assertEqual(fresh["predecessor"]["jobId"], job["id"])
        self.assertEqual(fresh["roles"]["reviewer"]["settings"]["effort"], "low")

    def test_guide_drift_and_retirement(self):
        self.approve("author")
        job = self.new_job()
        path = self.config / "guides/acquisition-author.md"
        original = self.call("G01", {"id": "author"})["resolved"]
        compared = self.call("G02", {"id": "author"})
        path.write_text(path.read_text(encoding="utf-8") + "\nFixture update.\n", encoding="utf-8")
        self.rejected(409, lambda: self.call("G03", {"id": "author", "revision": 1,
                      "comparisonDigest": compared["comparisonDigest"], "reason": "Guide changed"}))
        self.assertEqual(self.call("G01", {"id": "author"})["resolved"], original)
        updated = self.approve("author", retiredRevisions=[original["settingsId"]])
        self.assertNotEqual(updated["role"]["resolved"]["guide"]["revision"], original["guide"]["revision"])
        self.assertEqual(updated["role"]["resolved"]["schemaRevision"], original["schemaRevision"])
        self.rejected(409, lambda: self.start(job))

    def test_pinned_revision_policy_and_retry(self):
        first = self.approve("author", settings={"effort": "low"})
        self.approve("author", settings={"effort": "medium"})
        one = self.transact(lambda ctx: v1_roles.freeze_role_run(
            ctx, source_policy="policy-a", source_policy_revision=1, revisions={"author": 1}))
        two = self.transact(lambda ctx: v1_roles.freeze_role_run(
            ctx, source_policy="policy-a", source_policy_revision=2, revisions={"author": 1}))
        self.assertEqual(one["roles"]["author"]["settings"]["effort"], "low")
        self.assertEqual(one["roles"]["author"]["approvedSettingsId"], first["role"]["resolved"]["settingsId"])
        self.assertNotEqual(one["roles"]["author"]["policyRevision"], two["roles"]["author"]["policyRevision"])
        job = self.start(self.new_job(), {"author": AUTHOR})

        def retry(ctx):
            queued = ctx.save("job", job["id"], dict(job, status="queued", attempts=job["attempts"] +
                              [{"id": "attempt-2", "status": "queued"}]), job["revision"])
            run = v1_roles.claim_role_run(ctx, queued, "attempt-2", {"author": AUTHOR})
            return ctx.save("job", job["id"], dict(queued, roleRun=run, status="running"), queued["revision"])

        resumed = self.transact(retry)
        self.assertEqual(resumed["roleRun"]["settingsDigest"], job["roleRun"]["settingsDigest"])
        self.assertEqual(set(resumed["roleRun"]["attempts"]), {"attempt-1", "attempt-2"})
        stale = self.report(resumed, "submit", "recused")
        self.rejected(409, lambda: self.call("G04", stale, AUTHOR))

    def test_reports_recusal_timing_and_rights(self):
        self.approve("reviewer", settings={"report_fields": {"assess": {"observations": "string-list"}}})
        job = self.new_job()
        self.rejected(409, lambda: self.start(job, {"author": AUTHOR,
                       "reviewer": dict(REVIEWER, controller=AUTHOR["controller"])}))
        job = self.start(job)
        self.now += 4
        usage = {"receiptId": "call-1", "unit": "tokens", "amount": 7}
        quota = {"windowId": "window-1", "accountRef": "shared", "start": self.now - 20,
                 "end": self.now + 20, "observedAt": self.now, "unit": "tokens", "before": 900, "after": 850}
        author = self.report(job, "submit", report={"subject": "song", "subject_title": "Fixture song",
            "subject_type": "song", "predicate": "publication", "claim": "2000", "evidence": "passage-1",
            "locator": "p. 7", "uncertainty": "None observed."}, evidence=["passage-1"], usage=usage, quota=quota)
        self.rejected(403, lambda: self.call("G04", author, REVIEWER))
        self.rejected(404, lambda: self.call("G04", author, AUTHOR, "music"))
        self.rejected(400, lambda: self.call("G04", dict(author, report={"claim": "2000"}), AUTHOR))
        self.rejected(409, lambda: self.call("G04", dict(author, evidence=[]), AUTHOR))
        self.assertFalse(self.call("G04", author, AUTHOR)["reused"])
        self.assertTrue(self.call("G04", author, AUTHOR)["reused"])
        self.rejected(409, lambda: self.call("G04", dict(author, rationale="Changed"), AUTHOR))
        assess = {"verdict": "supported", "supporting_evidence": ["passage-1"],
                  "contrary_evidence": [], "rationale": "Matches the passage.", "observations": ["Checked"]}
        self.rejected(400, lambda: self.call("G04", self.report(job, "assess", "recused", report=assess), REVIEWER))
        self.call("G04", self.report(job, "assess", report=assess, evidence=["passage-1"], usage=usage), REVIEWER)
        self.call("G04", self.report(job, "source_decision", "recused"), VALIDATOR)
        self.rejected(400, lambda: self.call("G04", self.report(job, "content_decision", "missing-evidence"), VALIDATOR))
        self.call("G04", self.report(job, "content_decision", "missing-evidence",
                                   unresolved=["Obtain independent edition."]), VALIDATOR)
        self.rejected(404, lambda: self.call("G05", {"id": job["id"]}, REVIEWER))
        summary = self.call("G05", {"id": job["id"]})
        self.assertEqual(len(summary["groups"]["outcome"]["reported"]), 2)
        self.assertIn("recused", summary["groups"]["outcome"])
        self.assertIn("Obtain independent edition.", summary["groups"]["unresolved"])
        self.assertEqual(summary["reports"][0]["waitingSeconds"], 20)
        self.assertEqual(summary["reports"][0]["elapsedSeconds"], 4)
        self.assertEqual(summary["callUsage"]["byProviderAndUnit"][live_provider()]["tokens"], 7)
        self.assertIn("supported", summary["groups"]["verdict"])
        self.assertEqual(summary["accountQuotaObservations"][0]["after"], 850)
        self.transact(lambda ctx: ctx.save("evidence", "passage-1", {"status": "withdrawn"}, 1))
        summary = self.call("G05", {"id": job["id"]})
        self.assertEqual(summary["reports"][0]["unavailableEvidence"], 1)
        self.assertFalse(summary["groups"]["evidenceLocation"])

    def test_cancelled_and_legacy_jobs(self):
        job = self.start(self.new_job())
        stopped = self.transact(lambda ctx: ctx.save("job", job["id"], dict(job, status="stopped"), job["revision"]))
        self.rejected(409, lambda: self.call("G04", self.report(stopped, "submit", "recused"), AUTHOR))
        self.call("G04", self.report(stopped, "submit", "cancelled",
                  usage={"receiptId": "late-1", "unit": "tokens", "amount": 0}), AUTHOR)
        summary = self.call("G05", {"id": job["id"]})
        self.assertTrue(summary["reports"][0]["late"])
        self.assertEqual(summary["callUsage"]["byProviderAndUnit"][live_provider()]["tokens"], 0)
        legacy = self.transact(lambda ctx: ctx.save("job", "legacy", {"status": "queued"}))
        self.assertTrue(self.call("G05", {"id": legacy["id"]})["legacySettingsUnknown"])
        self.rejected(409, lambda: self.start(legacy))

    def test_non_general_founder_configuration(self):
        compared = self.call("G02", {"id": "validator"}, domain="music")
        self.rejected(409, lambda: self.call("G03", {"id": "validator", "revision": 0,
                      "comparisonDigest": compared["comparisonDigest"], "reason": "Fixture"}, domain="music"))
        self.assertEqual(self.transact(configuration), {"revision": 0})

if __name__ == "__main__":
    unittest.main()

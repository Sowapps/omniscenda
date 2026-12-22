"""Offline five-channel provenance checks using synthetic records and no credentials."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from itertools import count
import json
from pathlib import Path
import runpy
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import v1_api
from requests_store import RequestStore
from v1_core import Context, Problem, connect, digest
from v1_discovery import COMMON, VERSION
from v1_maintenance import APPLICATION, REQUESTS
from v1_programmes import result_proposal_key
from v1_public import project

class OriginsTests(unittest.TestCase):
    # Reuse the production-shaped schedule, reservation, lease and report fixture.
    fixture = runpy.run_path(str(Path(__file__).with_name("v1-channel-replay.py")))["ChannelReplay"]
    queue_programme = fixture.queue_programme
    manual_programme = fixture.manual_programme
    del fixture

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = self.root / "source"
        self.home.mkdir(mode=0o700)
        self.tokens = count()
        self.founder = "founder"
        self.curator = "curator"
        self.worker = self.worker_id = "worker"
        self.reviewer = self.reviewer_id = "reviewer"
        self.validator = self.validator_id = "validator"
        self.grant(self.curator, ["A01", "A03", "A08", "A09", "A11", "A13", "A15",
                                  "A10", "A30", "A31", "P03", "P05", "P06", "P07", "P08", "P10", "D09"])
        self.grant(self.curator, ["A19", "A21", "A22", "A23", "L01", "L02", "L03"])
        self.grant(self.worker, ["A08", "A27", "A10", "A18"], kind="service", controller=self.curator)
        self.grant(self.reviewer, ["D01", "D02", "D04", "P14"])
        self.grant(self.validator, ["D06", "D07", "D13"])
        self.enterContext(patch.object(v1_api, "identity", side_effect=lambda _, message, now: (
            v1_api.FOUNDER if message["fixtureActor"] == "founder" else {"id": message["fixtureActor"]}, None,
        )))
        self.enterContext(patch("v1_requests.catalogue", return_value={"articles": []}))
        # PHP dependencies are absent in the source snapshot. Run the native article effect and
        # projection while substituting only the PHP path reservation.
        self.enterContext(patch("v1_public.reserve"))
        rights = {"cite": True, "retain": True, "display": True, "translate": False, "redistribute": False}
        evidence = self.call(self.curator, "P10", source="Synthetic register", edition="Synthetic edition 1",
                             origin="fixture", digest="a" * 64, custody="retained", locator="Leaf 1",
                             rights=rights, upstream=[])
        self.evidence = evidence["evidenceId"]
        self.call(self.reviewer, "P14", id=self.evidence, revision=evidence["revision"],
                  restrictionId=evidence["verificationId"], rights=rights, reason="Checked fixture",
                  verification="fixture")

    def grant(self, actor, actions, *, kind="human", controller=None, domain="general"):
        with closing(connect(self.home)) as db:
            ctx = Context(db, self.home, v1_api.FOUNDER, "O07", domain)
            if ctx.get("actor", actor, optional=True, global_scope=True) is None:
                ctx.save("actor", actor, dict(kind=kind, controller=controller or actor, expires=None, suspensions={}))
            return ctx.save("grant", f"{actor}-{domain}-{actions[0]}", dict(
                principal=actor, actions=actions, issuedAt=1, ceiling=10, expires=2**63 - 1))

    def call(self, actor, op, *, token=None, cli=True, **data):
        return v1_api.run({"op": op, "home": str(self.home), "fixtureActor": actor, "public": not cli,
                           "cli": cli, "body": json.dumps(data), "path": {},
                           "token": token or f"fixture-{next(self.tokens)}"})

    def refused(self, status, actor, op, *, reason, **data):
        with self.assertRaisesRegex(Problem, reason) as failure:
            self.call(actor, op, **data)
        self.assertEqual(failure.exception.status, status)

    def approve(self, case, claims):
        review = self.call(self.reviewer, "D02", id=case["id"], revision=case["revision"], duration=120)
        assessed = self.call(self.reviewer, "D04", id=review["id"], revision=review["revision"],
                             assignmentId=review["assignment"]["id"], evidenceInspected=[self.evidence],
                             findings=[dict(claimId=c["id"], verdict="supported", evidence=c["evidence"],
                                            reason="Supported by the fictional register") for c in claims],
                             recommendation="approve", reason="Independent fixture assessment")
        preview = self.call(self.validator, "D06", kind=case["kind"], subjectId=case["subjectId"],
                            revision=case["subjectRevision"], reviewId=case["id"],
                            reviewRevision=assessed["revision"], outcome="approve")
        self.assertEqual(preview["status"], "ready", preview.get("reason"))
        decision = self.call(self.validator, "D07", previewId=preview["id"], reason="Approve synthetic subject")
        applied = self.call(self.validator, "D13", id=decision["id"], decisionId=decision["id"],
                            revision=case["subjectRevision"])
        self.assertEqual(applied["decision"]["status"], "applied")
        return applied["subject"]

    def publish(self, draft):
        coordinates = dict(id=draft["id"], revision=draft["revision"])
        check = self.call(self.curator, "P07", **coordinates)
        submitted = self.call(self.curator, "P08", **coordinates, checkId=check["checkId"])
        self.assertTrue(submitted["submitted"], submitted)
        return self.approve(dict(id=submitted["reviewId"], revision=1, kind="proposal",
                                 subjectId=draft["id"], subjectRevision=submitted["revision"]), draft["claims"])

    def import_result(self):
        line = {"name": "shade", "text": "The fictional lantern has a blue shade.",
                "edition": "Synthetic edition 1"}
        package = self.call(self.founder, "A26", entries=[line], digest=digest([line]),
                            source=self.evidence, rights=self.evidence)
        stage = self.call(self.founder, "A14", packageId=package["id"], packageRevision=package["revision"],
                          digest=package["digest"], source=self.evidence, rights=self.evidence,
                          mapping={"key": "name", "text": "text", "edition": "edition"})["job"]
        item, = self.call(self.curator, "A15", id=stage["id"])["items"]
        result = self.call(self.curator, "A11", id=item["resultId"])["result"]
        case, = [item["review"] for item in self.call(self.reviewer, "D01", kind="result", conflict=False)["items"]
                 if item["review"]["subjectId"] == result["id"]]
        self.assertEqual(case["subjectId"], result["id"])
        return self.approve(case, result["claims"])

    def discovery_request(self):
        source = self.call(self.curator, "P03", statement="A fictional festival occurred.", locale="en")
        answers = {name: {"status": "deferred", "scopeChecked": "Fixture", "reason": "Later"}
                   for name in COMMON}
        answers["parts"] = {"status": "findings", "scopeChecked": "Fixture", "reason": "Open issue",
                            "findings": [dict(id="lantern", kind="includes", label="Lantern",
                                              assertion="relation", resolution="gap", evidence=[],
                                              identityReason="One lantern in the synthetic register",
                                              qualification="missing-from-projection",
                                              requestText="Fictional Lantern: height",
                                              assessment=dict(impact="Reuse", uncertainty="Unknown",
                                                              cost="One check", granularity="One lantern",
                                                              representation="separate-record",
                                                              followUp="investigate", rationale="Missing"))]}
        checked = self.call(self.curator, "L02", id=source["id"], revision=source["revision"],
                            questionnaireVersion=VERSION, types=[], answers=answers, reason="Record gap")
        data = dict(id=source["id"], revision=checked["revision"], findingId="lantern", reason="Investigate")
        need = self.call(self.curator, "L03", **data)
        self.assertEqual(self.call(self.curator, "L03", **data), need)
        return self.call(self.curator, "A21", id=need["requestId"])

    def link_request(self, receipt, draft):
        assessment = next(event["assessment"] for event in reversed(receipt["history"]) if "assessment" in event)
        part, = [part for part in assessment["parts"] if part["disposition"] == "gap"]
        self.call(self.curator, "A23", id=receipt["id"], revision=receipt["revision"],
                  previousAssessmentId=assessment["id"], action="link", assessment={"reason": "Private link rationale"},
                  link=dict(partId=part["id"], targetId=part["targetId"],
                            proposalId=draft["id"], proposalRevision=draft["revision"]))

    def trace(self, draft, **options):
        return self.call(self.curator, "A30", id=draft["id"], revision=draft["revision"], **options)

    def restore(self):
        self.call(self.founder, "O23", action="install")
        archive = self.root / "instance.zip"
        preview = self.root / "preview"
        backup = self.call(self.founder, "O24", scope="instance", destination=str(archive))
        self.call(self.founder, "O26", backup=str(archive), sha256=backup["sha256"], target=str(preview),
                  restricted=True, authority="Synthetic fixture")
        self.home = self.root / "restored"
        self.home.mkdir(mode=0o700)
        RequestStore(self.home)
        shutil.copy2(preview / (APPLICATION + ".snapshot"), self.home / APPLICATION)
        shutil.copy2(preview / (REQUESTS + ".snapshot"), self.home / "requests" / REQUESTS)
        with closing(connect(self.home)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM receipts").fetchone()[0], 0)

    def test_five_channels_application_and_recovery(self):
        imported = self.import_result()
        manual, case = self.manual_programme(self.evidence)
        manual = self.approve(case, manual["claims"])
        claims = manual["claims"] + imported["claims"]
        contribution = dict(statement="The fictional lantern is recorded.", title="Fictional Lantern",
                            claims=claims, locale="en")
        draft = self.call(self.curator, "P03", token="contribution", cli=False, **contribution)
        request = self.call(self.curator, "A19", text="Fictional Lantern: height", locale="en")
        self.link_request(request, draft)
        discovered = self.discovery_request()
        self.link_request(discovered, draft)

        def selection(result):
            return dict(id=draft["id"], revision=draft["revision"], resultId=result["id"],
                        resultRevision=result["revision"], claimId=result["claims"][0]["id"])

        first = selection(manual)
        # Different transport tokens for the same business coordinates must produce one link.
        with ThreadPoolExecutor(max_workers=2) as pool:
            receipts = list(pool.map(lambda token: self.call(self.curator, "A31", token=token, **first),
                                     ["manual-binding", "manual-race"]))
        self.assertEqual(receipts[0], receipts[1])
        self.refused(409, self.curator, "A31", reason="Idempotency key already used",
                     token="manual-binding", **dict(first, resultRevision=1))
        self.refused(409, self.curator, "A31", reason="Result revision conflict", **dict(first, resultRevision=1))
        self.call(self.curator, "A31", token="import-binding", **selection(imported))
        for result in (manual, imported):
            duplicates = self.call(self.curator, "A13", id=result["id"], revision=result["revision"],
                                   claimIds=[result["claims"][0]["id"]])
            self.assertEqual(duplicates["proposals"], [])
            self.assertEqual(duplicates["duplicates"], [dict(claimId=result["claims"][0]["id"],
                                                             proposalId=draft["id"])])

        self.grant("outsider", ["A30", "A31", "P05", "D09", "A13", "A11"])
        self.refused(404, "outsider", "A31", reason="Record unavailable", **first)
        self.refused(404, "outsider", "A30", reason="Record unavailable", id=draft["id"], revision=1)
        self.grant(self.curator, ["A30", "P05", "D09"], domain="other")
        self.refused(404, self.curator, "A30", reason="Record unavailable", id=draft["id"], revision=1, domain="other")
        self.refused(403, self.curator, "A30", reason="Offline command", id=draft["id"], revision=1, cli=False)

        approved = self.publish(draft)
        self.refused(409, self.curator, "A30", reason="Proposal revision conflict", id=draft["id"], revision=1)
        history = self.trace(approved)
        self.assertCountEqual([row["channel"] for row in history["origins"]],
                              ["contribution", "programme", "import", "request", "request", "discovery"])
        for origin in history["origins"]:
            self.assertEqual([row["id"] for row in origin["appliedDecisions"]], [approved["decisionId"]])
        self.assertNotIn("Private link rationale", json.dumps(history))
        with closing(connect(self.home)) as db:
            ctx = Context(db, self.home, v1_api.FOUNDER, "R02")
            article_id = ctx.get("articleBinding", draft["id"])["article"]
            article = ctx.get("article", article_id)
            public = project(ctx, article)
            self.assertIsNotNone(public)
            for private in (request["id"], discovered["id"], manual["id"], imported["id"], "Private"):
                self.assertNotIn(private, json.dumps(public))
        correction = self.call(self.curator, "P03", type="correction", title="Fictional Lantern",
                               statement=contribution["statement"], claims=claims, locale="en",
                               base={"id": article_id, "revision": article["revision"]})
        def detail(proposal):
            return self.call(self.curator, "D09", id=proposal["decisionId"])

        self.assertIs(detail(approved)["producedCurrentArticle"], True)
        corrected = self.publish(correction)
        original, latest = detail(approved), detail(corrected)
        self.assertEqual(original["article"], latest["article"])
        self.assertIs(original["producedCurrentArticle"], False)
        self.assertIs(latest["producedCurrentArticle"], True)
        history = self.trace(approved)
        change, = history["articleCorrections"]
        self.assertEqual(change["proposalId"], corrected["id"])
        self.assertEqual(change["decision"]["id"], corrected["decisionId"])
        self.assertEqual(change["decision"]["wikiStatus"], "completed")

        self.restore()
        self.assertEqual(self.call(self.curator, "P03", token="contribution", **contribution), draft)
        self.assertEqual(self.call(self.curator, "A31", token="manual-binding", **first), receipts[0])
        self.assertEqual(self.trace(approved), history)
        self.refused(409, self.curator, "P03", token="manual-binding",
                     reason="Idempotency key already used", **contribution)
        with closing(connect(self.home)) as db:
            ctx = Context(db, self.home, v1_api.FOUNDER, "O08")
            grant = ctx.get("grant", "curator-general-A19")
            ctx.save("grant", grant["id"], dict(grant, revokedAt=1), grant["revision"])
        visible = self.trace(approved)
        self.assertCountEqual([row["channel"] for row in visible["origins"]], ["contribution", "programme", "import"])
        self.assertNotIn(request["id"], json.dumps(visible))
        self.call(self.founder, "P13", id=self.evidence, revision=2, operation="cite",
                  reason="Withdraw citation", reviewDate="2099-01-01")
        self.assertEqual([row["channel"] for row in self.trace(approved)["origins"]], ["contribution"])
        self.refused(409, self.curator, "A31", token="manual-binding",
                     reason="Current evidence or use rights unavailable", **first)

    def test_replacing_a_discovered_subject_keeps_only_the_request_origin(self):
        old = self.discovery_request()
        first = self.call(self.curator, "P03", title="Fictional Lantern", statement="A lamp.", locale="en")
        self.link_request(old, first)
        revised = self.call(self.curator, "A22", id=old["id"], revision=old["revision"], action="revise",
                            reason="Replace the subject", payload={"text": "Other Bridge: length", "locale": "en"})
        second = self.call(self.curator, "P03", title="Other Bridge", statement="A bridge.", locale="en")
        self.link_request(revised, second)
        self.assertIn("discovery", [entry["channel"] for entry in self.trace(first)["origins"]])
        self.assertCountEqual([entry["channel"] for entry in self.trace(second)["origins"]],
                              ["contribution", "request"])

    def test_native_and_historical_bindings(self):
        imported = self.import_result()
        manual, case = self.manual_programme(self.evidence)
        manual = self.approve(case, manual["claims"])
        for result, channel in ((manual, "programme"), (imported, "import")):
            claim, = result["claims"]
            selection = dict(id=result["id"], revision=result["revision"], claimIds=[claim["id"]])
            receipt = self.call(self.curator, "A13", **selection)
            draft = receipt["proposals"][0]["receipt"]
            if channel == "programme":
                # Exercise a binding created before A13 stored the starting proposal revision.
                with closing(connect(self.home)) as db:
                    ctx = Context(db, self.home, v1_api.FOUNDER, "fixture")
                    link = ctx.get("resultProposal", result_proposal_key(result, claim))
                    old_format = dict(link)
                    del old_format["proposalRevision"]
                    ctx.save("resultProposal", link["id"], old_format, link["revision"])
            approved = self.publish(draft)
            origin, = self.trace(approved)["origins"]
            self.assertEqual(origin["channel"], channel)
            self.assertEqual(origin["proposalRevision"], draft["revision"])
            self.assertEqual(origin["appliedDecisions"][0]["id"], approved["decisionId"])

        # A client-written request context cannot manufacture the discovery origin.
        discovered = self.discovery_request()
        forged = self.call(self.curator, "A19", text="Fictional Lantern: elevation", locale="en",
                           context=discovered["payload"]["context"])
        for receipt, channels in ((forged, ["contribution", "request"]),
                                  (discovered, ["contribution", "request", "discovery"])):
            draft = self.call(self.curator, "P03", statement="A fictional lantern is recorded.", title="Fictional Lantern", locale="en",
                              sources=[self.evidence])
            self.link_request(receipt, draft)
            approved = self.publish(draft)
            self.assertCountEqual([row["channel"] for row in self.trace(approved)["origins"]], channels)

        reported = self.call(self.curator, "A10", origin="import", edition="Synthetic edition 1",
                             accessBasis=self.evidence, claims=manual["claims"], gaps=[])
        incidental = self.approve(reported["review"], reported["result"]["claims"])
        claim, = incidental["claims"]
        draft = self.call(self.curator, "P03", statement=claim["text"], claims=[claim], locale="en")
        self.call(self.curator, "A31", id=draft["id"], revision=draft["revision"],
                  resultId=incidental["id"], resultRevision=incidental["revision"], claimId=claim["id"])
        alternative = self.call(self.curator, "P03", statement=claim["text"], claims=[claim], locale="fr")
        self.refused(409, self.curator, "A31", id=alternative["id"], revision=alternative["revision"],
                     resultId=incidental["id"], resultRevision=incidental["revision"], claimId=claim["id"],
                     reason="already has a proposal binding")
        revised = self.call(self.curator, "P06", id=draft["id"], revision=draft["revision"],
                            statement="The fictional lantern was catalogued.", reason="Clarify assertion",
                            claims=[dict(claim, text="The lantern was catalogued.")])["proposal"]
        approved = self.publish(revised)
        origins = {row["channel"]: row for row in self.trace(approved)["origins"]}
        self.assertEqual(origins["incidental-result"]["appliedDecisions"], [])
        self.assertEqual(origins["contribution"]["appliedDecisions"][0]["id"], approved["decisionId"])
        independent = self.publish(alternative)
        self.assertEqual([row["channel"] for row in self.trace(independent)["origins"]], ["contribution"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

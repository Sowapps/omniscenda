"""Rehearse the normal research-to-publication contract with isolated synthetic turns."""
from contextlib import contextmanager, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import investigate
from v1_campaign import deliver
from v1_core import digest, Problem
from v1_investigation import Investigation
from v1_study_campaign import incumbent, publish


class Windows(unittest.TestCase):
    def test_settled_rounds_and_renewal(self):
        from v1_study_campaign import next_window
        past = [dict(commissionedAt=1000, reconciled=dict(requests=3)),
                dict(commissionedAt=1040, outcome=dict(actual=2))]
        window = next_window(past, 4444, 7)
        self.assertEqual((window["id"], window["startsAt"], window["endsAt"]), ("study", 940, 4600))
        self.assertEqual((window["refreshAt"], window["remaining"]), (4600, 12))
        renewed = next_window(past, 4600, 7)
        self.assertEqual((renewed["id"], renewed["remaining"]), ("study-2", 7))


class StudyFixture(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.umask, os.umask(0o077))
        self.temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.home = self.temp / "instance"
        catalogue = Path(__file__).resolve().parents[1] / "catalogue/knowledges"
        self.article = next(a for path in sorted(catalogue.glob("*.json"))
                            if (a := json.loads(path.read_text())["article"])["lang"] == "fr"
                            and not a.get("_composition") and a["lead"])
        self.notes = [dict(title=name, origin=name, url=f"https://{name}.org/doc", edition="Edition 1",
                           passage="Observation de vérification "+name, permitted=True, assessment="Synthetic trial")
                      for name in ("agency", "reference")]
        for note in self.notes:
            note["lens"] = "primary"
        self.questions = ["Quel objectif ?"]
        self.report = dict(complete=True, originalsChecked=True, conflictsResolved=True, signal="none",
                           draftingDecision="approve", draftingReason="Revue synthétique.", repairs=[],
                           questions=[dict(question=self.questions[0], essential=True, basis=[0, 1], reason="Scope")],
                           sources=[dict(index=i, retain=True, sameSubject=True, currentForUse=True, safe=True,
                                         reliableForUse=True, permitted=True, circular=False, primaryForUse=True,
                                         independentOrigin=n["origin"], assessment=n["assessment"])
                                    for i, n in enumerate(self.notes)])

    def provider(self, prompt, schema, model, effort, seconds, *, usage, telemetry):
        from model_adapter import _request
        _request(prompt, schema, model, effort, seconds)
        usage.update(requests=1, total_tokens=90)
        data = json.loads(prompt)
        if self.scope["target"]["revision"]:
            self.assertIn("original", data)
            lead = "Ajout de test."
        else:
            self.assertNotIn("original", data)
            self.assertNotIn("enrich", data)
            self.assertIn("new standalone article", data["instructions"])
            lead = "Cet observatoire fictif sert de cas de vérification."
        self.assertEqual(data["questions"], self.questions)
        result = dict(signal="none", leadReview=dict(sufficient=True, reason="Introduction précise."),
                      articleReview=dict(sufficient=True, reason="Dossier complet."), coverage=[dict(question="Quel objectif ?", status="covered",
                                                      claimIds=["detail"], reason="Vérification")])
        if "binding" in data:
            evidence = [s["evidenceId"] for s in data["sources"]]
            result.update(binding=data["binding"], gaps=[], claims=[
                dict(kind="fact", id="intro", heading="", text=lead, evidence=evidence[:1]),
                dict(kind="fact", id="detail", heading="Objet du test",
                     text="Observation de vérification.", evidence=evidence[1:])])
        else:
            result.update(approve=True, reasons=["Test validé.", "Précision validée."])
        return result

    @contextmanager
    def offline_research(self, editorial=None):
        from model_adapter import _matches

        editorial = editorial or self.provider
        addresses = [n["url"] for n in self.notes]

        def page(args):
            host, urls, topic = args
            return [dict(url=u, title="Survey", document=digest(u), accessed="now", rows=0,
                         links={}, paragraphs=[("1", "An institutional observation for this synthetic case.")])
                    for u in urls], {}

        def reply(prompt, schema, model, effort, seconds, *, usage, telemetry, quota):
            data = json.loads(prompt)
            usage.update(requests=1, total_tokens=12)
            if "bibliography" in data and "assessmentScope" in data:
                result = editorial(prompt, schema, model, effort, seconds, usage=usage, telemetry=telemetry)
            elif "requiredReview" in data:
                result = dict(self.report, reviewScope="writing-evidence")
            elif "theme" in data:
                result = dict(sources=[dict(title=n["title"], url=n["url"], edition=n["edition"],
                    origin=n["origin"], passage=n["passage"], lens="primary", purpose="test", basis="factual",
                    limitations="synthetic", original="synthetic", segments=[0]) for n in self.notes],
                    conflicts=[], omissions=[], signal="none")
            elif "surveys" in data:
                result = dict(themes=[dict(theme="Test", questions=self.questions, leads=addresses)],
                              bibliography=[], relations=[], subtopics=[], signal="none")
            else:
                result = dict(identity="sample", discipline="sample", subjectType="sample",
                              questions=self.questions, leads=[dict(title="Survey", url=u,
                              lens="primary", reason="survey") for u in addresses], comparisons=[
                              dict(reference=u, scope="reference", missing="test") for u in addresses],
                              bibliography=[], relations=[], subtopics=[], signal="none")
            self.assertTrue(_matches(result, schema))
            return result

        with patch("v1_library.load_host", side_effect=page), patch("v1_library.starters", return_value=addresses), \
                patch("v1_library.seeds", return_value={"translations": {}, "types": {},
                                                       "publishers": ["agency.org", "reference.org"]}), \
                patch("model_adapter.invoke", side_effect=reply):
            yield


class FullStudy(StudyFixture):
    def setUp(self):
        super().setUp()
        article = self.article
        self.scope = dict(title=article["title"], target=dict(id=article["id"], revision=article["revision"]), limit=12)
        investigate.prepare(self.home, self.scope)
        self.team, self.config = investigate.authorize(self.home, self.scope)
        self.study = self.enterContext(Investigation(self.home, **self.scope))
        from v1_research import adjudicate
        report, questions = self.report, self.questions
        usable, essential, missing = adjudicate(self.notes, report, questions)
        self.study.save(phase="review", pending=[], missing=missing, notes=usable, essential=essential,
                        questions=questions, completed=1, outline=dict(relations=[], subtopics=[]),
                        blind=dict(comparisons=[]), authorizedOriginal=digest(incumbent(self.team, self.scope)),
                        assessment=report, results=[dict(notes=self.notes)],
                        turns=[dict(stage="study-assess-"+digest(self.notes), status="done",
                                    reply=report, role="validator")],
                        clearance=digest([self.study.identity, self.notes, report, usable, essential]))

    def test_changed_clearance(self):
        self.study.state["notes"][0]["passage"] = "Different edition"
        with self.assertRaises(Problem):
            publish(self.study, self.team, self.config, invoke=self.fail)

    def test_authorized_progress_during_dispatch_lock(self):
        from v1_investigation import live_status
        from v1_runner import LocalAPI
        admin = LocalAPI(self.home, self.home / "keys" / "founder.key")
        old = self.study.path.stat().st_mtime_ns
        expected = live_status(self.home, self.scope)
        self.assertEqual(admin("A02", {})["research"], expected)
        self.assertNotIn("research", self.team["author"]("A02", {}))
        self.assertNotIn("passage", json.dumps(expected))
        self.assertEqual(old, self.study.path.stat().st_mtime_ns)
        with self.assertRaises(Problem):
            live_status(self.home, dict(self.scope, limit=1))

    def test_no_drafting_on_warning(self):
        def warn(*args, **kwargs):
            result = self.provider(*args, **kwargs)
            result.update(signal="rights")
            return result
        outcome = publish(self.study, self.team, self.config, invoke=warn)
        self.assertEqual(outcome["status"], "held", outcome)
        self.assertEqual(len(self.study.state["turns"]), 2)

    def test_blocking_lead(self):
        from v1_study_campaign import editorial_verdict
        result = editorial_verdict("validator", dict(approve=True, signal="none",
            leadReview=dict(sufficient=False, reason="Unexplained"), articleReview=dict(sufficient=True, reason="OK")))
        self.assertFalse(result["approve"])

    def test_question_basis(self):
        from v1_study_campaign import question_evidence
        report = self.study.state["assessment"]
        report["sources"].insert(1, dict(index=1, retain=False))
        report["sources"][-1]["index"] = 2
        report["questions"][0]["basis"] = [2]
        self.assertEqual(question_evidence(report, ["first", "last"])[0]["evidenceIds"], ["last"])

    def test_eight_turn_path(self):
        """Use the actual collector, review, broker and decision machinery with offline endpoints."""
        from v1_research import research
        self.report.update(reviewScope="writing-evidence", complete=False,
                           originalsChecked=False, conflictsResolved=False, signal="coverage",
                           repairs=[dict(theme="Context", questions=["Quel objectif ?"], leads=[])])
        self.study.state = dict(self.study.identity, phase="research", turns=[], started=123456,
                                authorizedOriginal=digest(incumbent(self.team, self.scope)))
        with self.offline_research():
            self.assertTrue(research(self.study))
            result = publish(self.study, self.team, self.config, invoke=self.provider)
            self.assertEqual(result["status"], "published", result)
            self.assertEqual(len(self.study.state["turns"]), 8)

    def test_correct_incomplete_lead_before_review(self):
        def respond(prompt, *args, **kwargs):
            data = json.loads(prompt)
            result = self.provider(prompt, *args, **kwargs)
            if "revisionFeedback" in data:
                self.assertIn("Préciser le sens", str(data["revisionFeedback"]))
                result["claims"][0]["text"] += " Précision complémentaire."
            elif "role" not in data:
                result["leadReview"] = dict(sufficient=False, reason="Préciser le sens.")
            return result
        outcome = publish(self.study, self.team, self.config, invoke=respond)
        self.assertEqual(outcome["status"], "published", outcome)
        self.assertEqual(outcome["actual"], 4)

    def test_two_corrections_one_publication(self):
        roles = []
        drafts = 0

        def respond(prompt, *args, **kwargs):
            nonlocal drafts
            data = json.loads(prompt)
            result = self.provider(prompt, *args, **kwargs)
            role = data.get("role", "author")
            roles.append(role)
            if role == "author":
                drafts += 1
                if drafts > 1:
                    self.assertIn("Préciser", str(data["revisionFeedback"]))
                result["claims"][1]["text"] += " Version " + str(drafts) + "."
            elif (role == "reviewer" and drafts == 1) or (role == "validator" and drafts == 2):
                result.update(approve=False, reasons=["Vérifié.", "Préciser le sens."])
            return result

        outcome = publish(self.study, self.team, self.config, invoke=respond)
        self.assertEqual(outcome["status"], "published", outcome)
        self.assertEqual(roles, ["author", "reviewer", "author", "reviewer", "validator",
                                 "author", "reviewer", "validator"])
        self.assertEqual(outcome["actual"], len(roles))
        self.assertEqual(len(self.study.state["turns"]), len(roles) + 1)
        self.assertEqual(outcome, publish(self.study, self.team, self.config, invoke=self.fail))

    def test_no_retry_of_identical_draft(self):
        def respond(prompt, *args, **kwargs):
            result = self.provider(prompt, *args, **kwargs)
            if json.loads(prompt).get("role") == "reviewer":
                result.update(approve=False, reasons=["À revoir.", "Préciser."])
            return result

        outcome = publish(self.study, self.team, self.config, invoke=respond)
        self.assertEqual(outcome["status"], "held", outcome)
        self.assertEqual([r["role"] for r in self.study.state["turns"][1:]], ["author", "reviewer", "author"])
        self.assertEqual(outcome["actual"], 3)

    def test_paraphrase_cannot_discharge_a_question(self):
        from v1_study_campaign import editorial_verdict
        row = dict(question="But ?", status="covered", claimIds=["fact"], reason="Test")
        reply = dict(signal="none", coverage=[row], leadReview=dict(sufficient=True, reason="OK"),
                     articleReview=dict(sufficient=True, reason="OK"), approve=True)
        answer = editorial_verdict("reviewer", reply, self.questions)
        self.assertFalse(answer["approve"])
        self.assertEqual(len(reply["coverage"]), 1)
        self.assertEqual(answer["coverage"][-1]["status"], "essential")
        self.assertEqual(answer["coverage"][-1]["claimIds"], [])

    def test_recover_rejected_source_turn(self):
        from unittest.mock import patch
        from v1_study_campaign import editorial_verdict
        from v1_study_recovery import reconcile
        def respond(*args, **kwargs):
            result = self.provider(*args, **kwargs)
            result.update(signal="sources")
            result["coverage"][0]["question"] = "But ?"
            return result
        with patch("v1_study_campaign.editorial_verdict",
                   side_effect=lambda role, result, questions: editorial_verdict(role, result)):
            outcome = publish(self.study, self.team, self.config, invoke=respond)
        self.assertEqual(outcome.get("code"), "application-400", outcome)
        before = reconcile(self.study)
        self.assertEqual(before["requests"], 1)
        self.assertEqual(before, reconcile(self.study, apply=True))

    def test_failed_dispatch_receipt(self):
        from v1_study_recovery import reconcile
        def fail(*args, usage, telemetry, **options):
            telemetry.update(dispatch_confirmed=True)
            raise RuntimeError("Simulated interruption")
        outcome = publish(self.study, self.team, self.config, invoke=fail)
        self.assertEqual(outcome["status"], "reconcile", outcome)
        before = self.study.path.read_bytes()
        preview = reconcile(self.study)
        self.assertEqual(preview["requests"], 1)
        self.assertFalse(preview["tokenUsageComplete"])
        self.assertEqual(self.study.path.read_bytes(), before)
        for _ in range(2):
            self.assertEqual(preview, reconcile(self.study, apply=True))
        self.assertEqual(len(self.study.state["turns"]), 2)

    def test_advisory_review_cannot_approve_a_draft(self):
        roles = []
        def respond(prompt, *args, **kwargs):
            data = json.loads(prompt)
            roles.append(data.get("role", "author"))
            result = self.provider(prompt, *args, **kwargs)
            if len(roles) == 1:
                result.update(signal="sources", gaps=["Date à vérifier."])
            elif len(roles) == 2:
                self.assertIn("Date à vérifier.", data["draftConcerns"]["gaps"])
                result.update(approve=True, reasons=["Correction possible.", "Préciser la date."])
            elif len(roles) == 3:
                self.assertFalse(data["revisionFeedback"]["opinions"]["reviewer"]["approve"])
                result["claims"][1]["text"] += " Datation du test."
            else:
                self.assertNotIn("draftConcerns", data)
            return result
        outcome = publish(self.study, self.team, self.config, invoke=respond)
        self.assertEqual(roles, ["author", "reviewer", "author", "reviewer", "validator"])
        self.assertEqual(outcome["status"], "published", outcome)
        self.assertEqual(outcome["actual"], 5)

    def test_missing_evidence_goes_back_to_research(self):
        def respond(prompt, *args, **kwargs):
            result = self.provider(prompt, *args, **kwargs)
            if "draftConcerns" in json.loads(prompt):
                result.update(approve=False, signal="sources", reasons=["Vérifier cette donnée.", "Source manquante."])
            else:
                result.update(signal="sources", gaps=["Une source originale manque."])
            return result
        outcome = publish(self.study, self.team, self.config, invoke=respond)
        self.assertEqual(outcome["status"], "held")
        self.assertEqual(self.study.state["blocked"], "further-research")
        self.assertEqual(self.study.state["rounds"][0]["outcome"], outcome)
        self.assertNotIn("plan", self.study.state)
        self.assertEqual(len(self.study.state["turns"]), 3)
        self.assertIn("Source manquante.", str(self.study.state["editorialNeeds"]))

        from v1_study_recovery import request_research
        before = self.study.path.read_bytes()
        request_research(self.study, self.team)
        self.assertEqual(before, self.study.path.read_bytes())

        from v1_research import adjudicate, review_stage
        fresh = [dict(n, passage=n["passage"]+" Nouvelle observation.") for n in self.notes]
        fresh[0].update(url="https://agency.org/new")
        fresh[1] = self.notes[1]
        sources = [self.report["sources"][0], dict(self.report["sources"][1],
                   independentOrigin="New assessment of the same publisher", assessment="Rechecked.")]
        report = dict(self.report, reviewScope="writing-evidence", sources=sources)
        usable, essential, missing = adjudicate(fresh, report, self.questions)
        turns = self.study.state["turns"] + [dict(stage=review_stage(fresh, report), status="done",
                                               reply=report, role="validator")]
        self.study.save(phase="review", pending=[], blocked=None, missing=missing, notes=usable,
                        essential=essential, assessment=report, assessedNotes=fresh, turns=turns,
                        clearance=digest([self.study.identity, fresh, report, usable, essential]))
        def resume(prompt, *args, **kwargs):
            data = json.loads(prompt)
            if "binding" in data:
                history = data["revisionFeedback"]
                self.assertTrue(history["priorRevision"])
                self.assertNotIn("evidence", history["draft"][0])
                self.assertIn("Source manquante.", str(history))
            return self.provider(prompt, *args, **kwargs)
        revised = publish(self.study, self.team, self.config, invoke=resume)
        self.assertEqual(revised["status"], "published", revised)
        self.assertEqual(revised["actual"], 3)
        self.assertNotEqual(revised["jobId"], outcome["jobId"])
        self.assertEqual(self.study.state["evidence"][1], self.study.state["rounds"][0]["evidence"][1])
        self.assertEqual(publish(self.study, self.team, self.config, invoke=self.fail), revised)

    def test_delivery(self):
        outcome = publish(self.study, self.team, self.config, invoke=self.provider)
        self.assertEqual(outcome["status"], "published", outcome)
        self.assertEqual(len(self.study.state["turns"]), 4)
        info = self.team["author"]("A03", dict(id=self.study.state["plan"]["id"]))
        self.assertEqual(info["research"]["phase"], "published")
        self.assertNotIn("passage", json.dumps(info["research"]))
        for name in ("out", "receipts"):
            (self.temp / name).mkdir()
        args = (self.home, outcome, "disposable", self.temp/"out", self.temp/"receipts")
        self.assertEqual(deliver(*args)["status"], "exported")
        key = self.article["id"]
        projection = json.loads((self.temp / "out" / (key + ".json")).read_text())["projection"]
        self.assertEqual(outcome["articleRevision"], self.article["revision"] + 1)
        self.assertEqual(projection["catalogVersions"][key][-1]["lead"], self.article["lead"])
        self.assertEqual(projection["catalog"][key]["lead"], self.article["lead"].rstrip() + " Ajout de test.")
        with self.assertRaises(Problem):
            deliver(*args)


class CreationStudy(StudyFixture):
    def setUp(self):
        super().setUp()
        self.scope = dict(title="Observatoire fictif de la vallée", target=dict(id="creation-test", revision=0), limit=8)

    def cli(self, action, *options, title=None, revision=0):
        args = ["investigate.py", action, "--home", str(self.home), "--id", self.scope["target"]["id"],
                "--revision", str(revision), "--title", title or self.scope["title"],
                "--budget", str(self.scope["limit"]), *options]
        with patch.object(sys, "argv", args), redirect_stdout(StringIO()) as output:
            investigate.main()
        return json.loads(output.getvalue())

    def handoff_options(self):
        for name in ("out", "receipts"):
            (self.temp / name).mkdir()
        return ("--source", "disposable", "--outbox", str(self.temp / "out"),
                "--receipts", str(self.temp / "receipts"))

    def test_creation_through_cli_and_handoff(self):
        from v1_investigation import read_private, study_path
        from v1_public import snapshot

        self.assertEqual(self.cli("prepare")["calls"], 0)
        team, _ = investigate.authorize(self.home, self.scope)
        with self.offline_research(), patch("v1_study_campaign.incumbent", side_effect=AssertionError):
            status = self.cli("run")
        self.assertEqual((status["mode"], status["phase"], status["calls"]), ("creation", "published", 8), status)
        self.assertEqual((status["pending"], status["questions"], status["sources"], status["origins"]), (0, 1, 2, 2))
        self.assertEqual(self.cli("status"), status)
        state = read_private(study_path(self.home, "general", self.scope["target"]))
        self.assertNotIn("authorizedOriginal", state)
        plan = team["author"]("A03", dict(id=state["plan"]["id"]))
        self.assertNotIn("enrich", plan["plan"])
        self.assertEqual(plan["research"], {key: value for key, value in status.items() if key != "outcome"})
        self.assertEqual(self.cli("metrics")["totals"]["requests"], dict(observed=8, missing=0))

        outcome = status["outcome"]
        article = outcome["article"]
        self.assertNotEqual(article, self.scope["target"]["id"])
        self.assertEqual(outcome["articleRevision"], 1)
        projection = snapshot(self.home)
        current = projection["catalog"][article]
        self.assertEqual(current["title"], self.scope["title"])
        self.assertEqual(current["lead"], "Cet observatoire fictif sert de cas de vérification.")
        self.assertIn("Objet du test", [section["heading"] for section in current["sections"]])
        self.assertEqual(len(current["sources"]), 2)
        self.assertEqual(projection["catalogVersions"][article], [])
        decision = team["author"]("D09", dict(id=outcome["decisionId"]))
        self.assertEqual(decision["article"], dict(id=article, revision=1))
        self.assertTrue(decision["producedCurrentArticle"])
        with self.assertRaisesRegex(Problem, "existing title"):
            self.cli("run")
        self.assertEqual(self.cli("status"), status)

        options = self.handoff_options()
        self.assertEqual(self.cli("handoff", *options), dict(status, handoff="exported"))
        out = (self.temp / "out" / (article + ".json")).read_bytes()
        receipt = json.loads((self.temp / "receipts" / (article + ".json")).read_text())
        self.assertEqual(receipt["sha256"], sha256(out).hexdigest())
        handoff = json.loads(out)
        self.assertEqual(handoff["projection"]["catalog"], {article: current})
        self.assertEqual(handoff["events"][0]["decisionId"], outcome["decisionId"])
        self.assertEqual(handoff["decisions"][outcome["decisionId"]]["article"], dict(id=article, revision=1))
        with self.assertRaisesRegex(Problem, "repeated transfer"):
            self.cli("handoff", *options)

    def test_creation_collision_prevents_dispatch(self):
        title = "  " + self.article["title"].upper() + "  "
        with patch("model_adapter.invoke", side_effect=AssertionError) as provider, \
                self.assertRaisesRegex(Problem, "existing title") as refusal:
            self.cli("prepare", title=title)
        self.assertEqual(refusal.exception.status, 409)
        provider.assert_not_called()
        self.assertFalse((self.home / "research").exists())

    def test_creation_rejects_invalid_revision_and_original_permission(self):
        with self.assertRaisesRegex(Problem, "Invalid commission"):
            self.cli("prepare", revision=-1)
        with self.assertRaisesRegex(Problem, "has no original edition"):
            self.cli("prepare", "--review-original")
        self.assertFalse(self.home.exists())

    def test_creation_refusal_prevents_article_and_handoff(self):
        from v1_public import snapshot

        def refuse(prompt, *args, **kwargs):
            result = self.provider(prompt, *args, **kwargs)
            if json.loads(prompt).get("role") == "validator":
                result["articleReview"]["sufficient"] = False
            return result

        self.cli("prepare")
        with self.offline_research(refuse):
            status = self.cli("run")
        self.assertEqual((status["phase"], status["calls"]), ("held", 8), status)
        self.assertNotIn("outcome", status)
        self.assertEqual(snapshot(self.home)["localArticleIds"], [])
        options = self.handoff_options()
        with self.assertRaisesRegex(Problem, "Unconfirmed"):
            self.cli("handoff", *options)
        self.assertEqual(list((self.temp / "out").iterdir()), [])

    def test_creation_collision_after_review_prevents_publication(self):
        from v1_public import snapshot
        from v1_requests import articles

        collision = False

        def reader(ctx, locale):
            rows = articles(ctx, locale)
            return [*rows, dict(self.article, title=self.scope["title"].upper())] if collision else rows

        def validate(prompt, *args, **kwargs):
            nonlocal collision
            result = self.provider(prompt, *args, **kwargs)
            if json.loads(prompt).get("role") == "validator":
                collision = True
            return result

        self.cli("prepare")
        with self.offline_research(validate), patch("v1_requests.articles", side_effect=reader):
            status = self.cli("run")
        self.assertTrue(collision)
        self.assertEqual((status["phase"], status["calls"]), ("reconcile", 8), status)
        self.assertNotIn("outcome", status)
        self.assertEqual(snapshot(self.home)["localArticleIds"], [])


if __name__ == "__main__":
    unittest.main()

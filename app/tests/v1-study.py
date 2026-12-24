"""Rehearse the normal research-to-publication contract with isolated synthetic turns."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import investigate
from v1_campaign import deliver
from v1_core import digest, Problem
from v1_investigation import Investigation
from v1_study_campaign import incumbent, publish


class FullStudy(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.umask, os.umask(0o077))
        self.temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.home = self.temp / "instance"
        catalogue = Path(__file__).resolve().parents[1] / "catalogue/knowledges"
        article = next(a for path in sorted(catalogue.glob("*.json"))
                       if (a := json.loads(path.read_text())["article"])["lang"] == "fr"
                       and not a.get("_composition") and a["lead"])
        self.scope = dict(title=article["title"], target=dict(id=article["id"], revision=article["revision"]), limit=12)
        investigate.prepare(self.home, self.scope)
        self.team, self.config = investigate.authorize(self.home, self.scope)
        self.study = self.enterContext(Investigation(self.home, **self.scope))
        self.notes = [dict(title=name, origin=name, url=f"https://{name}.org/doc", edition="Edition 1",
                           passage="Observation de vérification "+name, permitted=True, assessment="Synthetic trial")
                      for name in ("agency", "reference")]
        from v1_research import adjudicate
        for note in self.notes:
            note["lens"] = "primary"
        questions = ["Quel objectif ?"]
        report = dict(complete=True, originalsChecked=True, conflictsResolved=True, signal="none",
                      draftingDecision="approve", draftingReason="Revue synthétique.", repairs=[],
                      questions=[dict(question=questions[0], essential=True, basis=[0,1], reason="Scope")],
                      sources=[dict(index=i, retain=True, sameSubject=True, currentForUse=True, safe=True,
                                    reliableForUse=True, permitted=True, circular=False, primaryForUse=True,
                                    independentOrigin=n["origin"], assessment=n["assessment"])
                               for i,n in enumerate(self.notes)])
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

    def provider(self, prompt, schema, model, effort, seconds, *, usage, telemetry):
        from model_adapter import _request
        _request(prompt, schema, model, effort, seconds)
        usage.update(requests=1, total_tokens=90)
        data = json.loads(prompt)
        self.assertIn("original", data)
        self.assertEqual(data["questions"], ["Quel objectif ?"])
        result = dict(signal="none", leadReview=dict(sufficient=True, reason="Introduction précise."),
                      articleReview=dict(sufficient=True, reason="Dossier complet."), coverage=[dict(question="Quel objectif ?", status="covered",
                                                      claimIds=["detail"], reason="Vérification")])
        if "binding" in data:
            evidence = [s["evidenceId"] for s in data["sources"]]
            result.update(binding=data["binding"], gaps=[], claims=[
                dict(kind="fact", id="intro", heading="", text="Ajout de test.", evidence=evidence[:1]),
                dict(kind="fact", id="detail", heading="Objet du test",
                     text="Observation de vérification.", evidence=evidence[1:])])
        else:
            result.update(approve=True, reasons=["Test validé.", "Précision validée."])
        return result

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
        from unittest.mock import patch
        from v1_research import research
        from model_adapter import _matches
        report = self.study.state["assessment"]
        addresses = [n["url"] for n in self.notes]
        def page(args):
            host, urls, topic = args
            return [dict(url=u, title="Survey", document=digest(u), accessed="now", rows=0,
                         links={}, paragraphs=[("1", "An institutional observation for this synthetic case.")])
                    for u in urls], {}
        def research_reply(prompt, schema, model, effort, seconds, *, usage, telemetry, quota):
            data = json.loads(prompt)
            usage.update(requests=1, total_tokens=12)
            if "requiredReview" in data:
                reply = dict(report, reviewScope="writing-evidence", complete=False,
                             originalsChecked=False, conflictsResolved=False, signal="coverage",
                             repairs=[dict(theme="Context", questions=["Quel objectif ?"], leads=[])])
            elif "theme" in data:
                reply = dict(sources=[dict(title=n["title"], url=n["url"], edition=n["edition"],
                    origin=n["origin"], passage=n["passage"], lens="primary", purpose="test", basis="factual",
                    limitations="synthetic", original="synthetic", segments=[0]) for n in self.notes],
                    conflicts=[], omissions=[], signal="none")
            elif "surveys" in data:
                reply = dict(themes=[dict(theme="Test", questions=["Quel objectif ?"], leads=addresses)],
                             bibliography=[], relations=[], subtopics=[], signal="none")
            else:
                reply = dict(identity="sample", discipline="sample", subjectType="sample",
                             questions=["Quel objectif ?"], leads=[dict(title="Survey", url=u,
                             lens="primary", reason="survey") for u in addresses], comparisons=[
                             dict(reference=u, scope="reference", missing="test") for u in addresses],
                             bibliography=[], relations=[], subtopics=[], signal="none")
            self.assertTrue(_matches(reply, schema))
            return reply
        self.study.state = dict(self.study.identity, phase="research", turns=[], started=123456,
                                authorizedOriginal=digest(incumbent(self.team, self.scope)))
        with patch("v1_library.load_host", side_effect=page), patch("v1_library.starters",return_value=addresses), \
                patch("v1_library.seeds",return_value={"translations":{}, "types":{}, "publishers":["agency.org","reference.org"]}), \
                patch("model_adapter.invoke", side_effect=research_reply):
            self.assertTrue(research(self.study))
            result = publish(self.study, self.team, self.config, invoke=self.provider)
            self.assertEqual(result["status"], "published", result)
            self.assertEqual(len(self.study.state["turns"]), 8)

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
        with self.assertRaises(Problem):
            deliver(*args)


if __name__ == "__main__":
    unittest.main()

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
        result = dict(signal="none", coverage=[dict(question="Quel objectif ?", status="covered",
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

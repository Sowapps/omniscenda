"""One real campaign and transfer using an offline provider at the adapter boundary."""
import json
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import v1_note_composition as composition
from v1_campaign import deliver
from v1_core import digest, Problem
from v1_research import adjudicate, review_stage
from v1_study_campaign import incumbent
from v1_programmes import minimum_amount
from model_adapter import _request, _matches

fixture = runpy.run_path(str(Path(__file__).with_name("v1-study.py")))


class Compose(fixture["StudyFixture"]):
    def setUp(self):
        super().setUp()
        import investigate
        from v1_investigation import Investigation
        self.scope = dict(title=self.article["title"],
                          target=dict(id=self.article["id"], revision=self.article["revision"]), limit=2)
        investigate.prepare(self.home, self.scope)
        self.team, self.config = investigate.authorize(self.home, self.scope)
        self.study = self.enterContext(Investigation(self.home, **self.scope))
        for note in self.notes:
            note.update(original="Original composition.", limitations="Fixture only.", basis="Synthetic.")
        self.report.update(reviewScope="writing-evidence", complete=False)
        self.report["questions"][0].update(resolution="partial")
        usable, essential, missing = adjudicate(self.notes, self.report, self.questions)
        self.original = incumbent(self.team, self.scope)
        self.study.save(phase="held", pending=[], missing=missing, notes=usable, essential=essential,
                        questions=self.questions, completed=1, outline=dict(relations=[], subtopics=[]),
                        blind=dict(comparisons=[]), authorizedOriginal=digest(self.original),
                        assessment=self.report, results=[dict(notes=self.notes)], assessedNotes=self.notes,
                        turns=[dict(stage=review_stage(self.notes,self.report), status="done", attempt="first",
                                    reply=self.report, role="validator")],
                        clearance=digest([self.study.identity,self.notes,self.report,usable,essential]),
                        blocked="capacity", awaitingEditorial="first")
        self.answer = dict(lead=dict(text="Vérification de cette observation par agency.",references=["n0s0"]),
                           sections=[dict(heading="La méthode",body=dict(
                               text="Cette observation fait appel à la vérification par reference.",references=["n1s0"]))],
                           limits=["Open issue"], unsafe="")
        self.calls = 0

    def choose(self, prompt, schema, model, effort, seconds, *, usage, telemetry):
        self.calls += 1
        self.assertEqual(self.calls,1)
        _request(prompt,schema,model,effort,seconds)
        self.assertTrue(_matches(self.answer,schema))
        self.assertEqual(json.loads(prompt)["original"], self.original)
        usage.update(requests=1,total_tokens=200)
        return self.answer

    def test_transfer(self):
        args = (self.study,self.team,self.config)
        with patch("model_adapter.invoke", side_effect=AssertionError):
            self.assertEqual(composition.compose(*args,preview=True)["dispatches"],0)
            outcome = composition.compose(*args,invoke=self.choose)
            self.assertEqual(outcome["status"],"published",outcome)
            self.assertEqual(outcome["actual"],1)
            self.assertEqual(composition.compose(*args,invoke=self.fail),outcome)
        self.assertEqual(self.calls,1)
        self.assertEqual(self.study.state["compositionChecks"]["openResearch"],[0])
        self.assertEqual(outcome["turns"]["validator"]["requests"],0)
        self.assertEqual(outcome["turns"]["reviewer"]["requests"],0)
        for k in ("out", "receipts"):
            (self.temp/k).mkdir()
        receipt = deliver(self.home,outcome,"disposable",self.temp/"out",self.temp/"receipts")
        self.assertEqual(receipt["status"],"exported")
        key = self.article["id"]
        projection = json.loads((self.temp/"out"/(key+".json")).read_text())["projection"]
        self.assertEqual(projection["catalogVersions"][key][-1]["lead"],self.article["lead"])
        self.assertTrue(projection["catalog"][key]["lead"].endswith(self.answer["lead"]["text"]))
        self.assertEqual(projection["catalog"][key]["sections"][-1]["text"],self.answer["sections"][0]["body"]["text"])

    def test_changed_text_or_evidence(self):
        state = self.study.state
        state["evidence"] = ["e1","e2"]
        projected = [dict(evidenceId=e,text=n["passage"]) for e,n in zip(state["evidence"],state["notes"])]
        state["turns"].append(dict(reply=self.answer))
        claims = composition.project(state,self.answer)
        composition.review(state, claims, projected)
        claims[0]["text"] += " Invention."
        with self.assertRaises(Problem):
            composition.review(state, claims, projected)
        projected[0]["text"] = "Changed."
        with self.assertRaises(Problem):
            composition.review(state, composition.project(state,self.answer), projected)
        self.answer["lead"]["references"]=["unknown"]
        with self.assertRaises(Problem):
            composition.project(state,self.answer)
        state["turns"].pop()
        for change in (dict(brief={"commission":{}}),dict(overflow=True),dict(authorizedOriginal="stale")):
            with patch.dict(state,change), self.assertRaises(Problem):
                composition.check_start(self.study,self.original)
        plan = dict(execution="codex",roleRevisions=dict(author=1,reviewer=1,validator=1))
        self.assertEqual(minimum_amount(plan),3)


if __name__ == "__main__":
    unittest.main()

"""Check commissioned gaps and targeted additions using the disposable campaign fixture."""
import json
from pathlib import Path
import runpy
import unittest

fixture = runpy.run_path(str(Path(__file__).with_name("v1-campaign.py")))
from v1_core import Problem


class Enrichment(fixture["CampaignFixture"]):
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

    def installed_michigan(self):
        original = json.loads((Path(__file__).parents[1] / "catalogue/knowledges/lac-michigan.json").read_text())
        current = original["article"]
        self.commission_revision(current["id"], current["title"], current["revision"])
        return original

    def test_campaign_enriches_installed_article(self):
        original = self.installed_michigan()
        article = original["article"]["id"]
        second = self.tick(self.supplement)
        self.assertEqual(second["status"], "published", second)
        self.assertEqual(second["article"], article)
        self.assertEqual(second["articleRevision"], original["article"]["revision"] + 1)

        handoff = runpy.run_path(str(Path(__file__).parents[1] / "bin/publication-handoff.py"))
        packet = self.root / "review.json"
        handoff["export"](self.home, [article], "qualification", packet)
        data = json.loads(packet.read_text())["projection"]
        self.assertEqual(data["localArticleIds"], [article])
        self.assertEqual(data["catalogVersions"][article], [*original["versions"], original["article"]])
        self.assertEqual(data["history"][:-1], original["history"])
        self.assertEqual(data["catalog"][article]["sections"][:-1], original["article"]["sections"])

    def test_installed_addition_loses_delivery_on_restriction(self):
        original = self.installed_michigan()
        article = original["article"]["id"]
        def scoped(*args, **kwargs):
            prompt = json.loads(args[0])
            self.assertEqual(prompt["enrich"], dict(id=article, revision=original["article"]["revision"]))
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
        original = self.installed_michigan()
        article = original["article"]["id"]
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


if __name__ == "__main__":
    unittest.main()

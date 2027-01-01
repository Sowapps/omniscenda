"""Private discovery in the ordinary title path. Offline, no release or queue mutations."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import title_acquisition as writer
import v1_agent_research as author
import v1_granularity as scope
from study_run import Stop


def topic(title, kind="has_part", choice="separate-record"):
    return dict(title=title, kind=kind, representation=choice, rationale="Un sujet distinct.")


def edition(title, lead):
    return dict(id=title.lower(), title=title, revision=1, lead=lead, leadRefs=["s"], sources=[dict(id="s")], sections=[])


def dossier(record):
    return SimpleNamespace(title=record["title"], withdrawn=False, links={}, meta=dict(group="exemple"), entry=dict(article=record))


class Granularity(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.folder = Path(work.name)
        self.subject = dict(title="Vérin à piston", revision=0, cover="Fonctionnement")
        self.edition = edition("Vérin à piston", "Le vérin à piston utilise un piston qui se déplace dans un cylindre.")
        self.other = edition("Piston", "Pièce mobile dans un cylindre.")
        self.known = {}
        self.catalogue = SimpleNamespace(dossiers=lambda: self.known)
        self.events = []

    def prepare(self, *topics):
        def plan(prompt, schema, *args, usage, **kw):
            self.events.append("plan")
            data = json.loads(prompt)
            self.assertNotIn("cover", data["subject"])
            usage["total_tokens"] = 17
            return dict(answers=dict.fromkeys(data["guide"], "À vérifier."), topics=list(topics))

        row = writer.outline(self.folder, self.subject, None, plan, 60, writer.TOKENS)
        self.assertEqual(row["tokens"], 17)
        return row["plan"]

    def opinion(self, prompt, schema, *args, usage, **kw):
        self.events.append("review")
        data = json.loads(prompt)
        self.assertNotIn("answers", data)
        self.assertNotIn("cover", data)
        usage["total_tokens"] = 23
        return dict(opinions=[dict(number=1, verdict="supported", scope="direct", passage=1,
                                   quote="Le vérin à piston utilise un piston", identity="Pièce mobile dans un cylindre",
                                   reason="Le composant figure dans la définition.")])

    def read(self, invoke=None, tokens=writer.TOKENS):
        writer.read_outline(self.folder, self.edition, self.catalogue, invoke or self.opinion, 60, self.events.append, tokens)
        return json.loads((self.folder / "outline-review.json").read_bytes())

    def test_piston_first_or_last_and_repeated_delivery(self):
        self.known["piston"] = dossier(self.other)
        plan = self.prepare(topic("Piston"), topic(" PISTON "), topic(self.edition["title"]))
        self.assertEqual(len(plan["topics"]), 1)
        self.assertEqual(self.prepare(), plan)
        prompt, _ = author.assignment(None, self.subject["title"], cover=self.subject["cover"], outline=plan)
        self.assertEqual(json.loads(prompt)["outline"], plan)
        self.assertEqual(json.loads(prompt)["cover"], "Fonctionnement")
        first = self.read()
        proof = first["findings"][0]
        self.assertEqual((proof["target"], proof["revision"], proof["refs"]), ("piston", 1, ["s"]))
        self.assertEqual(self.read(self.fail), first)
        self.assertEqual(self.events, ["plan", "review"])
        self.known.clear()
        missing = self.read()["findings"][0]
        self.assertEqual(missing["resolution"], "missing")
        self.assertNotIn("target", missing)
        self.assertEqual(self.known, {})
        self.known["piston"] = dossier(self.other)
        self.assertEqual(self.read()["findings"], first["findings"])
        self.other.update(revision=2)
        again = self.read()
        self.assertEqual(again["findings"][0]["revision"], 2)
        self.assertEqual(again["tokens"], 4 * 23)

    def test_piston_exists_before_lift_but_an_example_is_not_direct_evidence(self):
        self.known["piston"] = dossier(self.other)
        self.edition = edition("Ascenseur", "Dans cet exemple, le vérin de l’ascenseur hydraulique utilise un piston.")
        self.subject["title"] = self.edition["title"]
        self.prepare(topic("Piston"))

        def limited(*args, **kw):
            reply = self.opinion(*args, **kw)
            reply["opinions"][0].update(scope="limited", quote="utilise un piston")
            return reply

        finding = self.read(limited)["findings"][0]
        self.assertEqual(finding["status"], "open")
        self.assertNotIn("target", finding)

    def test_identity_must_have_its_own_excerpt(self):
        self.other["lead"] = "Pièce d’un instrument à vent."
        self.known["piston"] = dossier(self.other)
        self.prepare(topic("Piston"))
        self.assertNotIn("target", self.read()["findings"][0])

    def test_insufficient_budget_never_dispatches_and_can_resume(self):
        with self.assertRaisesRegex(Stop, "token limit"):
            writer.acquire("Titre neuf", None, self.folder, invoke=self.fail, tokens=0)
        def reached_catalogue():
            raise Stop("reached catalogue")
        with self.assertRaisesRegex(Stop, "reached catalogue"):
            writer.acquire("Titre neuf", SimpleNamespace(current=reached_catalogue),
                           self.folder, invoke=self.fail, tokens=1, say=self.events.append)
        self.assertIn("estimated", self.events[-1])
        with self.assertRaisesRegex(Stop, "token limit"):
            writer.outline(self.folder, self.subject, None, self.fail, 120, 0)
        self.prepare(topic("Piston"))
        self.assertEqual(self.read(self.fail, tokens=0)["pending"], "allowance")
        self.assertNotIn("pending", self.read(tokens=1))
        self.assertTrue(any("scope review:" in event for event in self.events))
        self.assertNotIn("pending", self.read())
        self.assertEqual(self.events.count("review"), 1)

    def test_failed_outline_retains_charged_and_unmeasured_costs(self):
        from v1_editorial import UNMEASURED

        def cut(*args, usage, **kw):
            usage.update(requests=1)
            if not (self.folder / "outline.json").exists():
                usage.update(total_tokens=43)
            raise RuntimeError("interrupted")

        for _ in range(2):
            with self.assertRaisesRegex(Stop, "interrupted"):
                writer.outline(self.folder, self.subject, None, cut, 60, writer.TOKENS)
        row = json.loads((self.folder / "outline.json").read_bytes())
        self.assertEqual((row["tokens"], row["counted"]), (43, 43 + UNMEASURED))
        with self.assertRaisesRegex(Stop, "token limit"):
            writer.outline(self.folder, self.subject, None, self.fail, 60, row["counted"])
        notices = []

        def affordable(prompt, schema, model, effort, seconds, *, usage, **kw):
            self.assertEqual(notices[0]["tokens"]["remaining"], 71_056)
            self.assertEqual((seconds, notices[0]["time"]["remaining"]), (59, 59))
            usage.update(requests=1, total_tokens=71_056)
            return dict(answers=dict.fromkeys(json.loads(prompt)["guide"], "À vérifier."), topics=[])

        saved = writer.outline(self.folder, self.subject, None, affordable, 59, row["counted"] + 71_056, notices.append)
        self.assertEqual(saved["counted"], row["counted"] + 71_056)
        self.assertEqual(writer.outline(self.folder, self.subject, None, self.fail, 0, 0), saved)

    def test_conflicting_boundaries_homonyms_and_unknowns_stay_open(self):
        self.known.update(a=dossier(self.other), b=dossier(edition("Piston (instrument)", "Une autre acception.")))
        plan = self.prepare(topic("Piston"), topic("Cabine"), topic("cabine", choice="within-subject"),
                            topic("Mécanisme", "is_a", "undecided"))
        self.assertEqual(plan["topics"][1]["representation"], "undecided")
        def late(prompt, schema, *args, **kw):
            self.assertEqual(json.loads(prompt)["proposals"], [])
            return dict(opinions=[], additions=[dict(title="cylindre", passage=1, kind="related", reason="Complément.")])
        receipt = self.read(late)
        self.assertEqual(receipt["additions"][0]["title"], "cylindre")
        findings = receipt["findings"]
        self.assertEqual(findings[0]["resolution"], "ambiguous")
        self.assertTrue(all(f["status"] == "open" and "target" not in f for f in findings))

    def test_no_proof_without_the_exact_edition_passage_and_its_sources(self):
        self.known["piston"] = dossier(self.other)
        self.prepare(topic("Piston"))
        self.edition["lead"] = "La cabine est actionnée par un vérin."
        self.assertEqual(self.read()["findings"][0]["status"], "open")
        self.edition["leadRefs"] = ["unknown"]
        self.assertNotIn("target", self.read(self.fail)["findings"][0])
        del self.edition["leadRefs"]
        self.assertNotIn("target", self.read(self.fail)["findings"][0])

    def test_a_technical_read_failure_keeps_the_subject_and_no_link(self):
        self.prepare(topic("Piston"))

        def unavailable(*a, **kw):
            raise RuntimeError("unavailable")

        receipt = self.read(unavailable)
        self.assertIn("pending", receipt)
        self.assertEqual(receipt["findings"][0]["status"], "open")
        self.assertIn("scope review pending", self.events[-1])
        self.assertNotIn("pending", self.read())
        self.assertEqual(self.read(self.fail)["tokens"], 23)

    def test_no_forced_parent_and_no_reuse_for_another_subject(self):
        self.assertEqual(self.prepare()["topics"], [])
        def late(prompt, schema, *args, **kw):
            return dict(opinions=[], additions=[dict(title=t, passage=1, kind="related", reason="Relié au sujet.")
                                                for t in ("cylindre", "absent", "cylindre")])
        receipt = self.read(late)
        self.assertEqual(receipt["findings"], [])
        self.assertEqual([r["title"] for r in receipt["additions"]], ["cylindre"])
        self.assertEqual(self.read(self.fail), receipt)
        self.subject["title"] = "Autre"
        with self.assertRaises(Stop):
            self.prepare()


if __name__ == "__main__":
    unittest.main()

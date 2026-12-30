"""Synthetic, offline tests of the inventory's receipts and passage coordinates."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
from knowledge_edition import Dossier
from knowledge_inventory import inventory
from v1_core import digest
from v1_layout import digest as text_digest


def dossier(key, lead, *, revision=1, title=None, names=None, sections=(), layout=None, allowed=True):
    record = dict(id=key, revision=revision, title=title or key, lead=lead, leadRefs=["s"],
                  sections=list(sections), sources=[dict(id="s", title="Piston")],
                  published=True, allowed=allowed, policy=dict(read=True, revoked=False))
    files = {"links.json": json.dumps(dict(names=names)).encode()} if names else {}
    return Dossier(key, dict(revision=revision, status="published"), dict(article=record), layout=layout, files=files)


def topic(title, kind="related", representation="separate-record"):
    return dict(title=title, kind=kind, representation=representation, rationale="Independent subject.")


def supported(quote, **fields):
    return dict(dict(status="supported", passage=1, quote=quote, refs=["s"]), **fields)


class Inventory(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.studies = Path(work.name)

    def study(self, name, source, *pairs, delivered=None, **stamps):
        folder = self.studies / name
        folder.mkdir()
        record = source.entry["article"]
        rows = [dict(dict(number=n, resolution="missing", status="open"), **finding)
                for n, (_, finding) in enumerate(pairs, 1)]
        review = dict(subject=source.identity, revision=source.revision, edition=digest(record), findings=rows)
        review["topics"] = digest([topic for topic, _ in pairs])
        review.update(stamps)
        files = {
            "state.json": dict(delivered=delivered if delivered is not None
                               else dict(article=source.identity, revision=source.revision)),
            "outline.json": dict(plan=dict(topics=[topic for topic, _ in pairs])),
            "outline-review.json": review,
        }
        for filename, value in files.items():
            (folder / filename).write_text(json.dumps(value), encoding="utf-8")
        return folder

    def snapshot(self):
        return {path.relative_to(self.studies): path.read_bytes() for path in self.studies.glob("*/*.json")}

    def test_eight_proposals_and_three_occurrences_from_two_current_sources(self):
        one = dossier("one", "  Éprouvé, le piston se déplace. Le piston revient.  ")
        two = dossier("two", "Le piston agit sur la tige.")
        three = dossier("three", "La version livrée vient de recevoir un ajout.", revision=2,
                        sections=[dict(heading="Piston", text="Ajout sur la Cabine.", refs=["s"])])
        extra = dossier("extra", "Une Cabine rend le toit accessible.")
        self.study("first", one, (topic("Piston", "has_part"), supported("le piston se déplace")),
                   (topic("Actionneur", "is_a"), {}), (topic("Étanchéité"), {}))
        self.study("second", two, (topic("Piston", "related"), supported("Le piston agit")),
                   (topic("Tige"), {}), (topic("Ressort"), {}))
        self.study("third", three, (topic("Cabine", "part_of"), {}), (topic("Guide"), {}))
        records = {row.identity: row for row in (one, two, three, extra)}
        before = self.snapshot()

        result = inventory(records, self.studies)
        self.assertEqual(json.loads(json.dumps(result)), result)
        self.assertEqual(inventory(dict(reversed(list(records.items()))), self.studies), result)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(result["issues"], [])
        topics = {row["title"]: row for row in result["topics"]}
        self.assertEqual(sum(len(row["proposals"]) for row in topics.values()), 8)
        piston = topics["Piston"]
        self.assertEqual((piston["proposal_source_count"], piston["mention_source_count"], piston["passage_count"]), (2, 2, 3))
        self.assertEqual([(p["kind"], p["source"], p["evidence"]["refs"]) for p in piston["proposals"]],
                         [("has_part", "one", ["s"]), ("related", "two", ["s"])])
        self.assertEqual(topics["Actionneur"]["proposals"][0]["kind"], "is_a")
        first = next(row for row in result["passages"] if row["source"] == "one")
        body = one.entry["article"]["lead"].strip()
        self.assertEqual(first["digest"], text_digest(body))
        self.assertEqual(body.encode()[first["start"]:first["end"]].decode(), "piston")
        self.assertEqual(first["start"], len("Éprouvé, le ".encode()))
        cabin = [row for row in result["passages"] if row["topics"] == ["Cabine"]]
        self.assertEqual([(row["source"], row["revision"], row["part"], row["text"]) for row in cabin],
                         [("extra", 1, 0, "Cabine"), ("three", 2, 1, "Cabine")])

    def test_restored_index_recovers_a_reviewed_spelling_without_studies(self):
        body = "Le piston avance. Le piston revient."
        one = dossier("one", body)
        one.meta["navigation"] = dict(references={"s1": dict(title="Piston", generation=1,
                                                             anchor=[text_digest(body), 3, 9])})
        two = dossier("two", "Le piston agit.")
        report = inventory({"one": one, "two": two}, self.studies / "unavailable")
        row, = report["topics"]
        self.assertEqual((row["subjects"], row["passage_count"], row["mention_source_count"]), (["s1"], 3, 2))
        self.assertEqual(row["proposals"], [])
        ref = one.meta["navigation"]["references"]["s1"]
        ref.update(anchor=None, proof={"digest": text_digest(body)})
        restored = inventory({"one": one, "two": two}, self.studies / "unavailable")
        self.assertEqual(restored["passages"], report["passages"])
        ref.update(title="Piston mécanique", original_title="Piston")
        restored = inventory({"one": one, "two": two}, self.studies / "unavailable")
        self.assertEqual(restored["topics"][0]["passage_count"], 3)
        self.study("open", one, (topic("Piston à vapeur (machine)"), {}))
        longer = dossier("longer", "Le piston à vapeur fonctionne.")
        checked = inventory({"one": one, "longer": longer}, self.studies)
        self.assertEqual([p["source"] for p in checked["passages"]], ["one", "one"])

    def test_lower_case_mention_is_not_a_classified_proper_name(self):
        body = "Le soleil levant éclaire la vallée."
        one = dossier("one", body)
        self.study("light", one, (topic("Soleil"), supported("Le soleil levant")))
        title = "Soleil levant"
        work = dossier("work", "Peinture.", title=title, names=dict(title=title, proper=True, forms=[title]))
        report = inventory({"one": one, "work": work}, self.studies)
        self.assertEqual([p["text"] for p in report["passages"]], ["soleil"])
        work.meta["navigation"] = {"binding": "painting"}
        sentence = "La toile Soleil levant dépeint le soleil levant."
        painting = dossier("painting", sentence)
        painting.meta["navigation"] = dict(references={"painting": dict(title=title, generation=1, anchor=None,
                                                                        proof={"digest": text_digest(sentence)})})
        for former in (title, title.lower(), "Nom provisoire"):
            painting.meta["navigation"]["references"]["painting"]["title"] = former
            report = inventory({"one": one, "painting": painting, "work": work}, self.studies)
            mentions = [p for p in report["passages"] if former in p["topics"]]
            self.assertEqual([(p["text"], p["source"]) for p in mentions], [(title, "painting")])
            self.assertEqual([p["text"] for p in report["passages"] if p["source"] == "one"], ["soleil"])
        report = inventory({"one": one, "work": work}, self.studies)
        self.assertEqual([p["text"] for p in report["passages"]], ["soleil"])

    def test_senses_full_names_and_places_allowed_by_the_passage_finder(self):
        lead = ('Mercure (planète), puis Mercure et Mercure (élément). '
                '« Mercure », [Mercure](https://example.test) et Mercure-Atlas. '
                'Un alliage de Mercure. Roche rouge et un HTML.')
        source = dossier("source", lead, sections=[dict(heading="Mercure", text="Aucun nom.", refs=["s"])])
        longer = dossier("longer", "A different knowledge.", title="Alliage de mercure",
                         names=dict(title="Alliage de mercure", proper=False, forms=["alliage de Mercure"]))
        element = dossier("element", "Le mercure est un élément métallique.", title="Mercure (métal)")
        cut = "Une Roche rouge recouvre le sol."
        breaks = dict(id="cut", revision=1, texts={text_digest(cut): [[2, "p"]]})
        split = dossier("cut", cut, layout=json.dumps(breaks).encode())
        private = dossier("private", "Mercure (planète) et HTML.", allowed=False)
        withdrawn = Dossier("gone", dict(revision=1, status="withdrawn"))
        self.study("review", source, (topic("Mercure (planète)"), {}),
                   (topic("Mercure (élément)"), dict(resolution="ambiguous")),
                   (topic("Roche rouge"), {}), (topic("HTML"), {}), (topic("XML"), {}))
        other = dossier("other", "Ni html ni 10 mars.")
        self.study("other", other, (topic("Mars"), {}))
        result = inventory({d.identity: d for d in (source, longer, element, split, private, withdrawn, other)}, self.studies)
        self.assertEqual([row["text"] for row in result["passages"]],
                         ["Mercure (planète)", "Mercure", "Mercure (élément)", "Roche rouge", "HTML"])
        first, ambiguous, third, *_ = result["passages"]
        self.assertEqual(first["topics"], ["Mercure (planète)"])
        self.assertEqual(third["topics"], ["Mercure (élément)"])
        self.assertEqual(ambiguous["topics"], ["Mercure (planète)", "Mercure (élément)"])
        self.assertEqual(ambiguous["catalogue_matches"], ["element"])
        self.assertEqual({row["source"] for row in result["passages"]}, {"source"})

    def test_exact_delivery_and_proof_before_reusing_a_review(self):
        source = dossier("source", "Le piston tient dans un cylindre.", revision=2)
        target = dossier("target", "Un cylindre est une forme solide.", title="Cylindre")
        item = (topic("Piston"), supported("Le piston tient"))
        self.study("stale-delivery", source, item, delivered=dict(article="source", revision=1))
        self.study("foreign", source, item, subject="other")
        self.study("stale-review", source, item, revision=1)
        self.study("same-revision-different-text", source, item, edition="different")
        self.study("pending", source, item, pending="allowance")
        self.study("undelivered", source, item, delivered={})
        self.study("misnumbered", source, item, findings=[dict(number=2)])
        self.study("bad-proof", source, (topic("Piston"), supported("Le piston tient", refs=["unknown"])))
        self.study("resolved", source, (topic("Cylindre"), supported("dans un cylindre", resolution="candidate",
                   target="target", revision=1, identity="Un cylindre est une forme solide.")))
        self.study("historic-target", source, (topic("Cylindre"), supported("dans un cylindre", resolution="candidate",
                   target="target", revision=9, identity="Un cylindre est une forme solide.")))
        self.study("valid", source, item, (topic("Section only", representation="within-subject"), {}))

        result = inventory({"source": source, "target": target}, self.studies)
        topics = {row["title"]: row for row in result["topics"]}
        self.assertEqual(set(topics), {"Piston", "Cylindre"})
        self.assertEqual([row["study"] for row in topics["Cylindre"]["proposals"]], ["historic-target"])
        self.assertEqual(topics["Cylindre"]["catalogue_matches"], ["target"])
        piston = topics["Piston"]
        self.assertEqual(piston["proposal_source_count"], 1)
        self.assertEqual([(row["study"], row["status"]) for row in piston["proposals"]],
                         [("bad-proof", "open"), ("pending", "open"), ("valid", "supported")])
        self.assertEqual({row["study"]: row["reason"] for row in result["issues"]},
                         {"bad-proof": "unverified-proof", "foreign": "edition-mismatch",
                          "misnumbered": "outline-review-mismatch", "pending": "unverified-proof",
                          "same-revision-different-text": "edition-mismatch", "stale-delivery": "edition-mismatch",
                          "stale-review": "edition-mismatch", "undelivered": "no-current-source"})


if __name__ == "__main__":
    unittest.main()

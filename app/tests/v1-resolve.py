"""Offline developer tests for the V1 knowledge request resolver."""

from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
from requests_resolve import resolve


def article(subject_id, title, *, revision=1, kind="person", sources=(), facts=(), relations=()):
    slug = subject_id.lower()
    return {
        "id": subject_id,
        "revision": revision,
        "title": title,
        "type": kind,
        "slug": slug,
        "lang": "fr",
        "lead": "",
        "sections": [],
        "facts": list(facts),
        "relations": list(relations),
        "sources": list(sources),
    }


def page(technical):
    return {
        "id": technical["id"],
        "revision": 99,
        "title": technical["title"],
        "technical": technical,
        "url": "/fr/wiki/" + technical["slug"],
    }


class ResolveTest(unittest.TestCase):
    def setUp(self):
        self.date = {
            "label": "Date de naissance", "value": "1905-04-03",
            "status": "documented", "reason": "", "refs": ["s1"],
        }
        source = {
            "id": "s1", "title": "Registre local", "url": "",
            "locator": "Volume 4, folio 8", "attribution": "Archives d’essai",
        }
        self.person = article(
            "person-1", "Émile Beaumont", revision=7, facts=[self.date], sources=[source],
            relations=[
                {"kind": "created", "target": "work-1", "label": "Clair de lune", "type": "song"},
                {"kind": "created", "target": "private-1", "label": "Restricted", "type": "song"},
            ],
        )
        self.work = article(
            "work-1", "Clair de lune", kind="song", revision=3,
            relations=[{"kind": "created_by", "target": "person-1", "label": "Émile Beaumont", "type": "person"}],
        )
        self.pages = [page(self.person), page(self.work)]

    def test_explicit_property_for_missing_subject(self):
        query = {"text": "Spectroscope : Pouvoir de résolution du mode haute résolution de NIRSpec"}
        gap, = resolve(query, [])["gaps"]
        self.assertEqual(gap["predicate"], "explicit_property")
        for text in ("what is the resolving power of NIRSpec", "Spectroscope :"):
            self.assertFalse(any(g.get("predicate") == "explicit_property"
                                 for g in resolve({"text": text}, [])["gaps"]))
        self.assertFalse(any(g.get("predicate") for g in resolve(
            dict(query, context={"subjectId": "pinned"}), [])["gaps"]))
        fact = dict(self.date, label=query["text"].split(": ")[1], value="Environ 2 700")
        obj = article("spec", "Spectroscope", kind="Instrument", facts=[fact], sources=self.person["sources"])
        answer, = resolve(query, [page(obj)])["answers"]
        self.assertEqual(answer["value"], fact["value"])
        obj["sources"] = []
        self.assertFalse(resolve(query, [page(obj)])["answers"])

    def test_inventory_number_from_missing_object_to_cited_fact(self):
        for question in ("Vase bleu : numéro d’inventaire", "Vase bleu: inventory number"):
            payload = {"text": question}
            gap, = resolve(payload, [])["gaps"]
            self.assertEqual(gap["predicate"], "inventory_number")
            fact = dict(self.date, label="Numéro d’entrée", value="X 401")
            obj = article("blue-vase", "Vase bleu", kind="Object", facts=[fact], sources=self.person["sources"])
            self.assertFalse(resolve(payload, [page(obj)])["answers"])
            fact["label"] = "Numéro d’inventaire"
            answer, = resolve(payload, [page(obj)])["answers"]
            self.assertEqual(answer["value"], "X 401")
            obj["sources"] = []
            self.assertFalse(resolve(payload, [page(obj)])["answers"])

    def test_inventory_requires_a_documented_identifier_across_languages(self):
        payload = {"text": "Vase bleu: inventory number"}
        known = dict(self.date, label="Inventory number", value="001")
        obj = article("blue-vase", "Vase bleu", kind="Object", facts=[known], sources=self.person["sources"])
        self.assertEqual(resolve(payload, [page(obj)])["answers"][0]["value"], "001")
        for change in ({"value": True}, {"value": " "}, {"value": 2.5}, {"status": "estimated"},
                       {"status": "disputed"}, {"refs": []}):
            candidate = dict(known, label="Numéro d’inventaire", **change)
            obj["facts"] = [candidate]
            self.assertFalse(resolve(payload, [page(obj)])["answers"])
            obj["facts"].append(known)
            self.assertTrue(resolve(payload, [page(obj)])["gaps"])
        obj["facts"] = [known, dict(known, label="Numéro d’inventaire", value="002")]
        self.assertTrue(resolve(payload, [page(obj)])["gaps"])
        obj["facts"] = []
        obj["sections"] = [{"heading": "Inventory number", "text": "001", "refs": ["s1"]}]
        self.assertFalse(resolve(payload, [page(obj)])["answers"])

    def test_typo_is_answered_without_a_gap(self):
        text = "  Quelle est la date de naissance d’Émile Beaumotn ? "
        payload = {"text": text, "locale": "fr-CA", "context": {"campaign": "test"}, "intendedUse": "lecture"}
        result = resolve(payload, json.loads(json.dumps(self.pages)))
        self.assertEqual(result["status"], "answered")
        self.assertEqual(result["request"], payload)
        self.assertNotEqual(result["normalizedText"], text)
        self.assertEqual(result["gaps"], [])
        answer, = result["answers"]
        self.assertEqual((answer["value"], answer["revision"]), ("1905-04-03", 7))
        wiki, citation = answer["references"]
        self.assertEqual(wiki["url"], "/fr/wiki/person-1/technical")
        self.assertEqual(citation["locator"], "Volume 4, folio 8")
        self.assertEqual(citation["attribution"], "Archives d’essai")
        self.assertEqual(citation["revision"], 7)
        self.assertIsNone(citation["url"])
        self.assertEqual(result["references"], answer["references"])

    def test_partial_coverage_for_properties_sharing_subject(self):
        for text in (
            "Émile Beaumont: date de naissance; lieu de naissance",
            "Quelle est la date de naissance et le lieu de naissance d’Émile Beaumont ?",
        ):
            with self.subTest(text=text):
                result = resolve({"text": text}, self.pages)
                self.assertEqual(result["status"], "partial")
                self.assertEqual(len(result["answers"]), 1)
                gap, = result["gaps"]
                self.assertEqual((gap["part"], gap["subjectId"]), (2, "person-1"))
                self.assertIn("lieu de naissance", gap["query"])

    def test_catalogue_question_preserves_subject_and_scope(self):
        pages = [page(article(key, name, kind="language", revision=1))
                 for key, name in (("c", "C"), ("cplusplus", "C++"))]
        result = resolve({"text": "C++ : Quels choix et usages ont marqué son évolution ?",
                          "context": {"atomicQuestion": True}}, pages)
        gap, = result["gaps"]
        self.assertEqual(gap["subjectId"], "cplusplus")
        self.assertIn("choix et usages", gap["query"])

    def test_unknown_fact_remains_a_gap(self):
        self.person["facts"].append({
            "label": "Lieu de naissance", "value": None,
            "status": "unknown", "reason": "Unknown", "refs": [],
        })
        result = resolve({"text": "Where was Emile Beaumont born?"}, self.pages)
        self.assertEqual(result["status"], "unresolved")
        self.assertEqual(result["gaps"][0]["reason"], "value_unavailable")

    def test_verification_does_not_close_a_known_value(self):
        requests = [
            {"text": "Verify the birth date of Emile Beaumont"},
            {"text": "Independent verification of the birth date of Emile Beaumont"},
            {"text": "Birth date of Emile Beaumont with an independent source"},
            {"text": "Quelle est la date de naissance d’Émile Beaumont ?",
             "context": {"verification": True}},
            {"text": "When was Emile Beaumont born?", "intendedUse": "independent verification"},
        ]
        for payload in requests:
            with self.subTest(payload=payload):
                result = resolve(payload, self.pages)
                self.assertEqual(result["status"], "partial")
                self.assertEqual(result["answers"][0]["value"], "1905-04-03")
                self.assertEqual(result["gaps"][0]["kind"], "verification")
                self.assertEqual(result["gaps"][0]["reason"], "independent_evidence_required")

    def test_ambiguity_and_explicit_choice(self):
        other = article("person-2", "Émile Beaumont", kind="musician", revision=2)
        projected = [page(other), *self.pages, {"id": "private-1", "technical": None}]
        question = {"text": "Quand est né Emile Beaumotn ?"}
        result = resolve(question, projected)
        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual([x["subjectId"] for x in result["choices"]], ["person-1", "person-2"])
        self.assertEqual(result["answers"], [])
        self.assertEqual(result["references"], [])
        result = resolve({**question, "context": {"subjectId": "person-1"}}, projected)
        self.assertEqual(result["status"], "answered")
        result = resolve({**question, "context": {"subjectType": "musician"}}, projected)
        self.assertEqual(result["gaps"][0]["subjectId"], "person-2")

    def test_typed_edges_and_visible_targets(self):
        result = resolve({"text": "Qui a créé Clair de lune ?"}, self.pages)
        answer, = result["answers"]
        self.assertEqual((answer["kind"], answer["label"]), ("relation", "created_by"))
        self.assertEqual(answer["value"]["subjectId"], "person-1")
        self.assertEqual([ref["revision"] for ref in answer["references"]], [3, 7])
        self.assertEqual({ref["kind"] for ref in answer["references"]}, {"wiki"})
        result = resolve({"text": "Émile Beaumont: created; member_of"}, self.pages)
        self.assertEqual(result["status"], "partial")
        self.assertEqual([answer["value"]["subjectId"] for answer in result["answers"]], ["work-1"])
        self.assertEqual(result["gaps"][0]["query"], "member_of")
        self.assertNotIn("private-1", json.dumps(result))

    def test_partial_relation_coverage_matches_the_visible_projection(self):
        payload = {"text": "Émile Beaumont: created; member_of"}
        visible = deepcopy(self.pages)
        visible[0]["technical"]["relations"] = self.person["relations"][:1]
        mixed = deepcopy(self.pages)
        mixed[0]["technical"]["relations"].append(
            {"kind": "member_of", "target": "private-group", "label": "Hidden group"}
        )
        result = resolve(payload, mixed)
        self.assertEqual(result, resolve(payload, visible))
        self.assertEqual(result["status"], "partial")
        self.assertEqual([answer["value"]["subjectId"] for answer in result["answers"]], ["work-1"])
        self.assertEqual([(gap["kind"], gap["query"]) for gap in result["gaps"]], [("relation", "member_of")])

    def test_subject_choice_is_stable_when_an_earlier_question_splits(self):
        other = article("person-2", "Émile Beaumont", kind="musician")
        pages = [page(other), *self.pages]
        payload = {"text": "Émile Beaumont: birth date and birthplace? Émile Beaumont?"}
        initial = resolve(payload, pages)
        self.assertEqual([(item["part"], item["question"]) for item in initial["choices"]],
                         [(1, 1), (1, 1), (2, 2), (2, 2)])
        payload["context"] = {"subjectChoices": {"1": "person-1", "2": "person-2"}}
        resolved = resolve(payload, pages)
        self.assertEqual([(item["part"], item["subjectId"]) for item in resolved["answers"]],
                         [(1, "person-1"), (3, "person-2")])
        unavailable = resolve(payload, self.pages)
        self.assertEqual([item["subjectId"] for item in unavailable["answers"]], ["person-1"])
        self.assertEqual([item["subjectId"] for item in unavailable["choices"]], ["person-1"])

    def test_missing_citation_does_not_answer(self):
        self.date["refs"].append("missing-id")
        result = resolve({"text": "When was Emile Beaumont born?"}, self.pages)
        self.assertEqual(result["status"], "unresolved")
        self.assertEqual(result["references"], [])

    def test_qualifier_is_not_discarded(self):
        result = resolve({"text": "Émile Beaumont: date de naissance in the official register"}, self.pages)
        self.assertEqual(result["status"], "unresolved")
        self.assertEqual(result["answers"], [])

    def test_conflicting_context_does_not_substitute_a_subject(self):
        result = resolve(
            {"text": "Birth date of Émile Beaumont", "context": {"subjectId": "work-1"}},
            self.pages,
        )
        self.assertEqual(result["status"], "unresolved")
        self.assertEqual(result["answers"], [])

    def test_independent_parts_and_old_receipt(self):
        payload = {"text": "When was Emile Beaumont born? Who created Clair de lune?"}
        catalogue = deepcopy(self.pages)
        first = resolve(payload, self.pages)
        self.assertEqual(first["status"], "answered")
        self.assertEqual([answer["part"] for answer in first["answers"]], [1, 2])
        self.assertEqual(self.pages, catalogue)
        self.person["revision"] = 8
        self.date["value"] = "1905-04-04"
        later = resolve(payload, self.pages)
        self.assertEqual((first["answers"][0]["revision"], first["answers"][0]["value"]), (7, "1905-04-03"))
        self.assertEqual((later["answers"][0]["revision"], later["answers"][0]["value"]), (8, "1905-04-04"))

    def test_duplicate_revisions_are_not_selected_by_order(self):
        previous = deepcopy(self.person)
        previous["revision"] -= 1
        result = resolve({"text": "Emile Beaumont"}, [*self.pages, page(previous)])
        self.assertEqual(result["status"], "unresolved")

    def test_invalid_request_and_empty_projection(self):
        self.assertEqual(resolve({"text": " "}, self.pages)["status"], "invalid")
        self.assertEqual(resolve({"text": "Emile", "context": []}, self.pages)["status"], "invalid")
        self.assertEqual(resolve({"text": "Emile"}, [])["status"], "unresolved")

    def test_flat_projection_and_exact_scalar_value(self):
        self.person["facts"].append({
            "label": "Trials", "value": 0, "status": "estimated", "reason": "Sample",
            "refs": ["s1"],
        })
        result = resolve({"text": "Emile Beaumont: Trials"}, [self.person])
        self.assertEqual(result["status"], "answered")
        self.assertEqual(result["answers"][0]["value"], 0)
        self.assertEqual(result["answers"][0]["status"], "estimated")
        self.assertIsNone(result["references"][0]["url"])


if __name__ == "__main__":
    unittest.main()

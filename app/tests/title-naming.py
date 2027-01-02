"""Navigation review at delivery. Isolated, no model, no network."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import knowledge_naming as labels
import title_acquisition as delivery
import title_naming as naming
import v1_agent_research as research


class Naming(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        self.article = dict(title="Acoustique appliquée", lang="fr", type="Article",
                            lead="En pratique, cette discipline étudie les ondes.", leadRefs=["s"], sections=[])
        self.entry = dict(fr="discipline", en="discipline", title="Applied acoustics",
                          reason="Usage technique.", reference="p")
        self.reply = dict(lead=dict(text=self.article["lead"], references=["p"]), naming=[self.entry])
        self.study = dict(turns=[dict(reply=self.reply)], agentDocuments=[
            dict(title="Public glossary", passages={"p": [1, "Applied acoustics"]})])
        self.review = dict(identity="yes", classification="yes", distinction="yes", usage="yes", reason="Established usage.")
        self.requests = []

    def invoke(self, prompt, schema, *args, usage, **kwargs):
        self.requests.append(json.loads(prompt))
        self.assertIn("naming", schema["properties"])
        usage.update(total_tokens=5)
        return dict(treats=True, subject="Discipline", naming=self.review)

    def check(self):
        return delivery.checked(self.home.name, self.article, "Discipline", self.invoke,
                                naming.proposal(self.study, self.article))

    def test_writer_and_independent_check(self):
        self.assertIn("naming", research.answer_schema(naming=True)["properties"])
        self.assertNotIn("naming", research.answer_schema()["properties"])
        tokens, result = self.check()
        self.assertEqual(tokens, 5)
        self.assertEqual(result, dict(title="Applied acoustics", fr="discipline", en="discipline",
                                      proof=labels.proof(self.article)))
        self.assertEqual(self.requests[0]["naming"]["passage"], "Applied acoustics")
        self.assertIn("social behaviour", self.requests[0]["task"])

    def test_cache_key_includes_witness_and_proposal(self):
        result = self.check()
        self.assertEqual(self.check(), result)
        self.assertEqual(len(self.requests), 1)
        self.entry["reason"] = "New explanation"
        self.assertEqual(self.check()[0], 10)
        self.assertEqual(len(self.requests), 2)

    def test_disagree_without_discarding_the_work(self):
        for field in ("classification", "distinction", "identity", "usage"):
            self.entry["reason"] = field
            self.review[field] = "no"
            self.assertIsNone(self.check()[1])
            self.review[field] = "yes"
            receipt = json.loads((Path(self.home.name)/"subject.json").read_bytes())
            self.assertEqual(receipt["namingReview"][field], "no")
            self.assertIsNone(receipt["other"])

    def test_private_missing_or_stale(self):
        for change in (dict(title="article-"+"a"*24), dict(fr="article"), dict(en="path/name"),
                       dict(title="x\ny"), dict(reference="other"), dict(reason=" ")):
            invalid = deepcopy(self.study)
            invalid["turns"][0]["reply"]["naming"][0].update(change)
            self.assertIsNone(naming.proposal(invalid, self.article))
        for change in (dict(lead="New opening"), dict(leadRefs=[]), dict(type="Private")):
            self.assertIsNone(naming.proposal(self.study, self.article | change))
        self.assertIsNone(naming.proposal({}, self.article))

    def test_registered_translation_cannot_be_overridden(self):
        fr, en = next(iter(naming.vocabulary().items()))
        self.entry.update(fr=fr, en="bad term")
        self.assertIsNone(self.check()[1])
        self.assertTrue(json.loads((Path(self.home.name)/"subject.json").read_bytes())["namingReview"]["registryConflict"])
        self.entry.update(en=en)
        self.assertEqual(self.check()[1]["en"], en)

    def test_a_true_trait_does_not_become_a_taxonomic_class(self):
        self.entry.update(fr="insecte social", en="social insect", title="Western honey bee")
        self.article.update(title="Abeille domestique", lead="Apis mellifera appartient aux insectes.")
        self.reply["lead"]["text"] = self.article["lead"]
        self.study["agentDocuments"][0]["passages"]["p"][1] = "Apis mellifera, Insecta."
        result = self.check()[1]
        self.assertEqual((result["fr"], result["en"]), ("insecte", "insect"))
        self.assertEqual(self.requests[0]["naming"]["labels"], result)


if __name__ == "__main__":
    unittest.main()

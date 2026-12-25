"""Clinical subjects: recognized publishers only, stated values only, and a continuation that carries no verdict."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import v1_agent_research as research
import v1_clinical as clinical
import v1_editorial as editorial
from v1_core import Problem
from v1_note_composition import WritingDefect

PRIOR = dict(title="Lombalgie", target=dict(id="request-1", revision=0), phase="held", clearance="c", questions=["PRIVATE QUESTION"],
             brief=dict(commission=dict(domain="health", scope="Adultes", facets=["Définition"]), request="PRIVATE REQUEST"),
             notes=[dict(url="https://www.who.int/a", passage="PRIVATE NOTE"), dict(url="https://www.who.int/a", passage="x")],
             assessment=dict(draftingDecision="approve"), turns=[dict(status="done", reply=dict(approve=True, text="PRIVATE DRAFT"))])


class Clinical(unittest.TestCase):
    def test_only_leads_are_carried_over(self):
        found = clinical.continuation(PRIOR, "Lombalgie")
        self.assertEqual(found["leads"], dict(addresses=["https://www.who.int/a"], facets=["Adultes", "Définition"]))
        self.assertNotIn("PRIVATE", json.dumps(found))
        for change in (dict(title="Autre"), dict(phase="published"), dict(turns=[dict(status="running")]),
                       dict(brief=dict(commission=dict(domain="geography"))), dict(brief=None), dict(target=dict(id="article-1", revision=1))):
            with self.assertRaises(Problem):
                clinical.continuation(dict(PRIOR, **change), "Lombalgie")

    def test_a_learned_society_is_admitted_with_the_same_leads(self):
        society = dict(PRIOR, brief=dict(commission=dict(PRIOR["brief"]["commission"], domain="general")))
        self.assertEqual(clinical.continuation(society, "Lombalgie"), clinical.continuation(PRIOR, "Lombalgie"))

    def test_a_lookalike_or_general_site_is_returned_to_the_author(self):
        clinical.check([dict(url=u) for u in ("https://www.has-sante.fr/x", "https://pmc-oa-opendata.s3.amazonaws.com/PMC1.1/PMC1.1.xml",
                                             "https://www.ncbi.nlm.nih.gov/books/NBK1/")])
        for address in ("https://fr.wikipedia.org/wiki/Lombalgie", "https://who.int.example.org/", "https://notnih.gov/", "https://clinic.example.com/"):
            with self.assertRaisesRegex(WritingDefect, "Replace these sources"):
                clinical.check([dict(url=address)])

    def test_an_unrecognized_publisher_is_refused_before_it_is_opened(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        def page(host_urls, public=False):
            address = host_urls[1][0]
            return [dict(url=address.replace("moved.who.int", "clinic.example.com").replace("doi.org/10.1/x", "www.thelancet.com/x"), document="d", accessed="2026", title="T", license=[],
                         bibliography={}, paragraphs=[("p", "text")])], {}, []
        def desk(state):
            study = SimpleNamespace(identity=dict(title="Lombalgie"), save=lambda **kw: None)
            return research.ResearchDesk(study).restrict(state)
        strict, open_desk = desk(dict(clinical=clinical.standing())), desk({})
        with patch.object(research, "load_host", side_effect=page) as load, \
                patch.object(research, "public_address", side_effect=lambda url: (url.split("/")[2], url)):
            read = lambda target, url: target.dispatch("os_read", dict(document=url, focus="dos"))
            self.assertIn("not admitted", read(strict, "https://fr.wikipedia.org/wiki/Dos")["error"])
            load.assert_not_called()
            self.assertIn("passages", read(strict, "https://www.who.int/a"))
            self.assertIn("not admitted", read(strict, "https://moved.who.int/a")["error"])
            self.assertIn("passages", read(strict, "https://doi.org/10.1/x"))
            self.assertEqual(len(strict.reads), 2)
            self.assertEqual([row["ok"] for row in strict.history], [False, True, False, True])
            # A refusal before opening is not an attempt to find a missing fact.
            from v1_deferred import attempted
            self.assertNotIn("https://fr.wikipedia.org/wiki/Dos", attempted(strict.history))
            self.assertIn("passages", read(open_desk, "https://fr.wikipedia.org/wiki/Dos"))
        clinical.check([dict(url="https://www.ebi.ac.uk/europepmc/webservices/rest/PMC1/fullTextXML")])
        self.assertFalse(clinical.recognized("https://www.ebi.ac.uk/other"))

    def test_every_role_receives_the_clinical_rules_only_for_such_a_subject(self):
        answer = dict(lead=dict(text="x", references=["a"]), sections=[], limits=[], sources=[], deferred=[])
        view = dict(title="Lombalgie", turns=[dict(reply=answer)], agentDocuments=[])
        for role in ("author", "reviewer", "validator"):
            plain, _ = editorial.brief(view, role, None, feedback={})
            strict, _ = editorial.brief(dict(view, clinical=clinical.standing()), role, None, feedback={})
            self.assertNotIn("clinical subject", plain)
            self.assertIn("never advises", json.loads(strict)["task"])
            self.assertIn("only if the exact cited passage states it", json.loads(strict)["task"])
        first, _ = research.assignment(None, "Lombalgie", clinical.continuation(PRIOR, "Lombalgie"))
        self.assertEqual(json.loads(first)["leads"]["addresses"], ["https://www.who.int/a"])
        self.assertNotIn("leads", json.loads(research.assignment(None, "Lac")[0]))

    def test_a_correction_cannot_bring_in_a_general_site(self):
        from unittest.mock import patch
        view = dict(clinical=clinical.standing(), agentDocuments=[], agentActions=[], turns=[])
        with patch.object(editorial, "signature", return_value="same"), \
                patch.object(editorial, "settled", return_value=dict(reply={})), \
                patch.object(editorial.research, "selected_documents", return_value=[dict(url="https://fr.wikipedia.org/wiki/Dos")]):
            with self.assertRaisesRegex(WritingDefect, "Replace these sources"):
                editorial.revised(deepcopy(view), dict(role="author", candidate="same"))


if __name__ == "__main__":
    unittest.main()

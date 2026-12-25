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

    def test_the_best_source_is_preferred_and_another_is_noted_never_refused(self):
        for address, expected in (("https://www.has-sante.fr/x", True), ("https://pmc-oa-opendata.s3.amazonaws.com/PMC1.1/PMC1.1.xml", True),
                                  ("https://www.ebi.ac.uk/europepmc/webservices/rest/PMC1/fullTextXML", True), ("https://www.ebi.ac.uk/other", False),
                                  ("https://who.int.example.org/", False), ("https://notnih.gov/", False)):
            self.assertEqual(clinical.recognized(address), expected, address)
        who = dict(url="https://www.who.int/a", bibliography=dict(key="web-1"))
        university = dict(url="https://archives.uness.fr/a", bibliography=dict(key="web-2"))
        clinical.check([who, university])
        self.assertEqual(clinical.reliability([who, university]), {"web-1": "recognized", "web-2": "other"})
        with self.assertRaisesRegex(WritingDefect, "at least one"):
            clinical.check([university])

    def test_reliability_is_noted_and_a_silent_site_is_left_alone(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        def load(item, public=False):
            host, (address,), _ = item
            if host == "slow.example.org":
                return [], {"transport-timeout": 1}, []
            if address.endswith("missing"):
                return [], {"http-404": 1}, []
            return [dict(url=address, document="d", accessed="2026", title="T", license=[], bibliography={}, paragraphs=[("p", "text")])], {}, []
        study = SimpleNamespace(identity=dict(title="Lombalgie"), save=lambda **kw: None)
        strict, plain = research.ResearchDesk(study).grade(dict(clinical=clinical.standing())), research.ResearchDesk(study).grade({})
        with patch.object(research, "load_host", side_effect=load) as calls, \
                patch.object(research, "public_address", side_effect=lambda url: (url.split("/")[2], url)):
            read = lambda desk, url: desk.dispatch("os_read", dict(document=url, focus="dos"))
            self.assertEqual(read(strict, "https://www.who.int/a")["reliability"], "recognized")
            self.assertEqual(read(strict, "https://archives.uness.fr/a")["reliability"], "other")
            self.assertEqual([row["reliability"] for row in strict.history], ["recognized", "other"])
            self.assertNotIn("reliability", read(plain, "https://www.who.int/a"))
            # One short wait for the site, then no request at all. An answer, even negative, is not silence.
            calls.reset_mock()
            self.assertIn("error", read(strict, "https://slow.example.org/a"))
            self.assertIn("site-not-answering", str(read(strict, "https://slow.example.org/b")))
            self.assertEqual(calls.call_count, 1)
            from v1_deferred import attempted
            self.assertIn("https://slow.example.org/a", attempted(strict.history))
            self.assertNotIn("https://slow.example.org/b", attempted(strict.history))
            # Works already cited: the silent site is asked once more for all of them, and never after a 429.
            cited = {f"web-{n}": dict(url=f"https://slow.example.org/{n}") for n in range(4)}
            for reason, asked in (("transport-timeout", 1), ("http-429", 0)):
                library = research.Library()
                library.silent["slow.example.org"] = reason
                calls.reset_mock()
                for _ in range(3):
                    research.stock(library, cited, "Lombalgie")
                self.assertEqual(calls.call_count, asked, reason)
            # The archive of studies follows the same rule after two lost exchanges, at once after a 429.
            for reason, asked in (("transport-timeout", 2), ("http-429", 1)):
                library, seen = research.Library(), []
                def refuse(item, public=False):
                    seen.append(item[0])
                    return [], {reason: 1}, []
                with patch.object(research, "load_host", side_effect=refuse):
                    desk = research.ResearchDesk(SimpleNamespace(identity=dict(title="Lombalgie"), save=lambda **kw: None, library=library))
                    for n in range(1, 7):
                        read(desk, f"PMC{n}")
                self.assertEqual([seen.count(research.literature.ARCHIVE), seen.count(research.literature.HOST)], [asked, asked], reason)
            self.assertIn("error", read(strict, "https://www.who.int/missing"))
            self.assertIn("passages", read(strict, "https://www.who.int/b"))

    def test_recorded_requests_keep_their_wording(self):
        for text in (clinical.AUTHOR, clinical.REVIEW):
            self.assertEqual(clinical.rules(text, 8), text)
            self.assertIn(clinical.STRICT, text)
            self.assertNotIn(clinical.STRICT, clinical.rules(text, 9))
            self.assertIn("never rests on a source marked other alone", clinical.rules(text, 9))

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

    def test_a_correction_cannot_leave_only_other_sources(self):
        from unittest.mock import patch
        view = dict(clinical=clinical.standing(), agentDocuments=[], agentActions=[], turns=[])
        with patch.object(editorial, "signature", return_value="same"), \
                patch.object(editorial, "settled", return_value=dict(reply={})), \
                patch.object(editorial.research, "selected_documents", return_value=[dict(url="https://fr.wikipedia.org/wiki/Dos")]):
            with self.assertRaisesRegex(WritingDefect, "at least one"):
                editorial.revised(deepcopy(view), dict(role="author", candidate="same"))


if __name__ == "__main__":
    unittest.main()

"""A cited page that redirects must remain one source for its author and its reviewers."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import v1_agent_research as research
import v1_editorial as editorial
from v1_core import Problem, digest
from v1_note_composition import WritingDefect

FIRST = "https://journal.example.org/articles/12"
FINAL = "https://journal.example.org/articles/12/full"
OTHER = "https://journal.example.org/articles/13/full"


def load(args, *, public=False):
    requested = args[1][0]
    final = FINAL if requested == FIRST else requested
    return [dict(url=final, document=digest("page 13" if final == OTHER else "page 12"), title="Étude", accessed="2026-01-01",
                 paragraphs=[("Findings", "The level was 2.68 m."), ("Context", "Two seasons were compared.")])], {}, []


class Redirected(unittest.TestCase):
    def desk(self, aliases=()):
        study = SimpleNamespace(identity=dict(title="Lac fictif"), state={}, save=lambda **fields: study.state.update(fields))
        desk = research.ResearchDesk(study)
        desk.aliases = dict(aliases)
        return study, desk

    def read(self, desk, address):
        with patch.object(research, "load_host", side_effect=load):
            return desk.dispatch("os_read", dict(document=address, focus="level"))

    def setUp(self):
        self.study, desk = self.desk()
        reply = self.read(desk, FIRST)
        self.key = reply["source"]
        saved = self.study.state["agentReads"][self.key]
        self.view = dict(agentDocuments=[saved], agentActions=self.study.state["agentActions"])
        self.assertEqual((saved["url"], self.key), (FINAL, "web-" + digest(FIRST)[:16]))

    def review(self, address, aliases):
        study, desk = self.desk(aliases)
        self.read(desk, address)
        return study.state

    def test_the_final_address_counts_as_the_cited_source(self):
        aliases = {FINAL: self.key}
        self.assertTrue(editorial.inspected(self.review(FINAL, aliases), self.view))
        self.assertTrue(editorial.inspected(self.review(FIRST, aliases), self.view))
        # The earlier desk ignored that both addresses lead to one page.
        self.assertFalse(editorial.inspected(self.review(FINAL, {}), self.view))

    def test_another_page_never_replaces_it(self):
        self.assertFalse(editorial.inspected(self.review(OTHER, {FINAL: self.key}), self.view))

    def test_changed_passages_are_still_refused(self):
        state = self.review(FINAL, {FINAL: self.key})
        state["agentReads"][self.key]["passages"][self.key + "-0"] = ["Findings", "9.99"]
        self.assertFalse(editorial.inspected(state, self.view))

    def test_a_correcting_author_can_cite_it_and_cannot_invent_an_alias(self):
        def package(events):
            turn = dict(answerDigest="x", reply=dict(lead=dict(references=[]), sections=[], sources=[]))
            research.evidence_package(events, turn, [])
        again = self.review(FINAL, {FINAL: self.key})["agentActions"]
        with self.assertRaisesRegex(Problem, "Distinct original publications"):
            package(self.view["agentActions"] + again)  # Identity accepted. Only the empty fixture is refused.
        with self.assertRaisesRegex(Problem, "Unconfirmed public source"):
            package(again)
        # Both addresses were read first, in either order. Any of the two identities stays usable.
        direct = self.review(FINAL, {})["agentActions"]
        for earlier in (direct + self.view["agentActions"], self.view["agentActions"] + direct):
            for later in (again, direct):
                with self.assertRaisesRegex(Problem, "Distinct original publications"):
                    package(earlier + later)
        forged = [dict(again[0], requested=OTHER, address=OTHER)]
        with self.assertRaisesRegex(Problem, "Unconfirmed public source"):
            package(self.view["agentActions"] + forged)

    def test_one_page_is_not_two_works(self):
        documents = [dict(self.view["agentDocuments"][0], passages={}), dict(self.view["agentDocuments"][0], passages={}, document="x")]
        turn = dict(answerDigest="x", reply=dict(lead=dict(references=[]), sections=[], sources=[]))
        with self.assertRaisesRegex(WritingDefect, "Repeated work"):
            research.evidence_package([], turn, documents)


if __name__ == "__main__":
    unittest.main()

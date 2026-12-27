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

    def test_a_page_moved_to_the_site_that_was_named_is_confirmed(self):
        first, final = "https://journal.example.org/articles/20", "https://www.journal.example.com/20"

        def moving(args, *, public=False):
            if args[1][0] == first:
                return [], {"redirect-scope": 1}, [dict(step="moved", target=final)]
            pages, *rest = load(args, public=public)
            return pages, *rest

        study, desk = self.desk()
        with patch.object(research, "load_host", side_effect=moving):
            reply = desk.dispatch("os_read", dict(document=first, focus="level"))
            desk.dispatch("os_read", dict(document=first, focus="seasons"))
        event, again = study.state["agentActions"]
        self.assertEqual((reply["url"], event["requested"], event["address"], reply["source"]), (final, first, final, "web-" + digest(first)[:16]))
        turn = dict(answerDigest="x", reply=dict(lead=dict(references=[]), sections=[], sources=[]))
        with self.assertRaisesRegex(Problem, "Distinct original publications"):
            research.evidence_package([event], turn, [])  # Identity accepted. Only the empty fixture is refused.
        # Read again from memory, it was not asked again. The first record speaks for the same bytes only.
        self.assertEqual((again["cached"], again["attempts"]), (True, event["attempts"]))
        again = {name:value for name, value in again.items() if name != "attempts"}  # As texts of an earlier version were recorded.
        with self.assertRaisesRegex(Problem, "Distinct original publications"):
            research.evidence_package([event, again], turn, [])
        for events in ([again], [again, event], [event, dict(again, sha256=digest("page 13"))], [event, dict(again, cached=False)], [event, dict(again, address="https://other.example.net/20")]):
            with self.subTest(events=len(events)), self.assertRaisesRegex(Problem, "Unconfirmed public source"):
                research.evidence_package(events, turn, [])
        # Its reviewers open the final address and meet the same source.
        study, desk = self.desk({final: reply["source"]})
        self.read(desk, final)
        with self.assertRaisesRegex(Problem, "Distinct original publications"):
            research.evidence_package([event, *study.state["agentActions"]], turn, [])
        # Without the word of the first site, or toward another one, the source is not confirmed.
        noted = event["attempts"]
        for attempts in ([], noted[1:], [dict(noted[0], errors={}), noted[1]], [noted[0], dict(noted[1], url="https://other.example.net/20")],
                         [noted[0], dict(noted[1], errors={"http-404": 1})], [dict(noted[0], url="https://other.example.net/20"), noted[1]], [*noted, noted[1]]):
            with self.subTest(attempts=attempts), self.assertRaisesRegex(Problem, "Unconfirmed public source"):
                research.evidence_package([dict(event, attempts=attempts)], turn, [])

    def test_the_works_found_apart_are_reads_of_the_writer(self):
        first, final = "https://journal.example.org/articles/20", "https://www.journal.example.com/20"
        found = [dict(address=address, aspect="Histoire", focus="level seasons") for address in (first, "not an address", "https://journal.example.org/articles/21", "https://journal.example.org/articles/21")]

        def moving(args, *, public=False):
            return ([], {"redirect-scope": 1}, [dict(step="moved", target=final)]) if args[1][0] == first else load(args, public=public)

        def scout(prompt, schema, model, effort, seconds, *, web, searches, usage, telemetry):
            asked.append(prompt)
            usage.update(total_tokens=20, requests=1)
            return dict(pages=found)

        asked, (study, desk) = [], self.desk()
        for _ in range(2):  # Its answer is kept. It is never paid twice.
            pages = research.scouted(study, "Lac fictif", None, "Un lac.", scout)
        self.assertEqual((len(asked), pages, study.state["scout"]["status"], editorial.volume(study.state["scout"])), (1, found, "done", 20))
        with patch.object(research, "load_host", side_effect=moving):
            self.assertEqual(desk.gather(pages), 2)
        self.assertIn("The level was 2.68 m.", desk.supplement)
        desk.further, desk.web_search = 1, False
        desk.offer(dict(type="object", properties={}), None)
        self.assertEqual([spec["name"] for spec in desk.specs], ["os_read", "os_check"])
        import claude_adapter
        command = claude_adapter._command("claude", model="opus", effort="low", schema="{}", research=desk)
        self.assertEqual(command[command.index("--tools") + 1], "")
        self.assertNotIn("WebSearch", claude_adapter._Turn("opus", research=desk).tools())
        self.assertIn("WebSearch", claude_adapter._Turn("opus", research=self.desk()[1]).tools())
        self.assertEqual([self.read(desk, address).get("error", "")[:20] for address in (FINAL, OTHER)], ["", "The research is over"])
        desk.history.pop()
        # Opened side by side, each one keeps how it was reached. It is evidence like any read of the writer.
        self.assertEqual([(e["ok"], e["requested"], e["address"]) for e in desk.history], [(True, first, final), (True, found[2]["address"], found[2]["address"])])
        turn = dict(answerDigest="x", reply=dict(lead=dict(references=[]), sections=[], sources=[]))
        with self.assertRaisesRegex(Problem, "Distinct original publications"):
            research.evidence_package(desk.history, turn, [])

        def refused(*args, telemetry, **options):
            telemetry["dispatch_confirmed"] = True
            raise RuntimeError("lost")

        for state in ({}, dict(scout=dict(status="running", usage={}))):
            study.state = state
            self.assertEqual(research.scouted(study, "Lac fictif", None, None, refused), [])
            self.assertEqual((study.state["scout"]["status"], editorial.volume(study.state["scout"])), ("failed", research.SCOUTING))

    def test_one_page_is_not_two_works(self):
        documents = [dict(self.view["agentDocuments"][0], passages={}), dict(self.view["agentDocuments"][0], passages={}, document="x")]
        turn = dict(answerDigest="x", reply=dict(lead=dict(references=[]), sections=[], sources=[]))
        with self.assertRaisesRegex(WritingDefect, "Repeated work"):
            research.evidence_package([], turn, documents)


if __name__ == "__main__":
    unittest.main()

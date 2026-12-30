"""What a reader may open and how: permissions of a page, moved pages, sites that refuse, same works elsewhere, repair by parts. No network."""
from collections import Counter
from email.message import Message
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import discovery
import v1_agent_research as research
import v1_library


class Reading(unittest.TestCase):
    def desk(self, **options):
        study = SimpleNamespace(identity=dict(title="Lac"), save=lambda **k: None, library=research.Library(), state={}, **options)
        return research.ResearchDesk(study)

    def test_only_a_real_restriction_excludes_a_page(self):
        for allowed in ("index, follow, max-snippet:-1", "max-snippet: -1, max-image-preview:large", "index, follow", ""):
            self.assertIsNone(discovery.PUBLISHER_EXCLUSION.search(allowed), allowed)
        for refused in ("noindex", "nosnippet", "noarchive, noodp", "noai", "max-snippet:0", "max-snippet:50", "max-snippet", "max-snippet:-10", "max-snippet:-1, noindex"):
            self.assertIsNotNone(discovery.PUBLISHER_EXCLUSION.search(refused), refused)

    def site(self, routes):
        """Serve fixed answers through the real rules of a public site."""
        asked = []
        def get(site, url, kinds, *, robots=False):
            # The real rule: a page needs the robots file of its own site, already read, and its permission.
            if not robots and (site.robots is None or not site.robots.allows("/" + url.split("/", 3)[3])):
                raise discovery._Refusal("robots-disallow")
            asked.append(url)
            status, body = routes.get(url, (404, ""))
            if status == 301:
                site.moved = body
                raise discovery._Refusal("redirect-scope")
            if status != 200 and not robots:
                raise discovery._Refusal(f"http-{status}")
            return url, body.encode(), "utf-8", ""
        return patch.object(discovery._Site, "get", get), asked

    def test_a_moved_page_is_read_under_the_rules_of_its_new_site(self):
        text = "<html><title>Lac</title><body><p>" + "Le lac couvre une grande surface mesurée. " * 3 + "</p></body></html>"
        cases = (
            ({"https://lac.example.org/robots.txt": (301, "https://www.lac.example.org/robots.txt")}, "https://www.lac.example.org/page"),
            ({"https://lac.example.org/robots.txt": (200, ""), "https://lac.example.org/page": (301, "https://autre.example.com/lac")}, "https://autre.example.com/lac"))
        for routes, final in cases:
            root = final[:final.index("/", 8)]
            for rules, reads in (("", True), ("User-agent: *\nDisallow: /", False)):
                with self.subTest(final=final, reads=reads):
                    serve, asked = self.site(routes | {root + "/robots.txt": (200, rules), final: (200, text)})
                    desk = self.desk()
                    with serve:
                        answer = desk.dispatch("os_read", dict(document="https://lac.example.org/page", focus="surface"))
                    self.assertEqual("passages" in answer, reads, answer)
                    self.assertEqual(final in asked, reads)
                    if reads:
                        self.assertEqual(answer["url"], final)

    def test_a_move_is_followed_once_and_never_outside_the_public_web(self):
        for target in ("http://lac.example.com/page", "https://127.0.0.1/page", "https://user@lac.example.com/", "https://www.britannica.com/lac"):
            serve, asked = self.site({"https://lac.example.org/robots.txt": (200, ""), "https://lac.example.org/page": (301, target)})
            with serve:
                self.assertIn("error", self.desk().dispatch("os_read", dict(document="https://lac.example.org/page", focus="x")))
            self.assertEqual(asked, ["https://lac.example.org/robots.txt", "https://lac.example.org/page"], target)
        loop = {"https://a.example.org/robots.txt": (200, ""), "https://a.example.org/p": (301, "https://b.example.org/p"),
                "https://b.example.org/robots.txt": (200, ""), "https://b.example.org/p": (301, "https://a.example.org/p")}
        serve, asked = self.site(loop)
        with serve:
            self.assertIn("error", self.desk().dispatch("os_read", dict(document="https://a.example.org/p", focus="x")))
        self.assertEqual(len(asked), 4)

    def test_a_site_that_refuses_is_not_asked_and_is_not_an_attempt(self):
        self.assertGreater(len(research.refusing()), 20)
        desk = self.desk()
        with patch.object(research, "load_host", side_effect=AssertionError):
            self.assertIn("refuses", desk.dispatch("os_read", dict(document="https://www.britannica.com/place/Lac", focus="x"))["error"])
        self.assertEqual(desk.history[0]["attempts"][0]["errors"], {"site-not-answering": 1})
        # A work already cited from such a site is still opened for its readers.
        url = "https://www.britannica.com/place/Lac"
        name = "web-" + research.digest(url)[:16]
        page = dict(url=url, title="Lac", paragraphs=[("p", "Un lac de 12 km.")], links={}, document="d", accessed="2026-12-26")
        with patch.object(research, "load_host", return_value=([page], {}, [])) as load:
            desk.assign({name: dict(url=url, passages={name + "-0": ["p", "12"]})})
        self.assertTrue(load.called)
        self.assertIn(name + "-0", desk.supplement)

    def test_a_writer_learns_the_year_and_the_journal_of_a_study(self):
        study = lambda **b: dict(url="https://pmc-oa-opendata.s3.amazonaws.com/PMC7.1/PMC7.1.xml", title="Lakes", paragraphs=[("PMC7 body 1", "The lake covers 12 km.")], links={},
                                 document="d", accessed="2026-12-26", license=["l"], bibliography=dict(pmc="PMC7", **b))
        for bibliography, told in ((dict(publicationYears=["2020", "2021"], journal="PLoS Biology"), ("2020", "PLoS Biology")), (dict(publicationYears=[], journal=""), (None, None)),
                                   (dict(), (None, None))):
            with patch.object(research, "load_host", return_value=([study(**bibliography)], {}, [])):
                answer = self.desk().dispatch("os_read", dict(document="PMC7", focus="lake"))
            self.assertEqual((answer.get("published"), answer.get("journal"), list(answer["passages"])), (*told, ["PMC7-0"]))
        # A web page has no certain date. OS never supplies one.
        page = dict(url="https://a.example.org/p", title="Lac 2019", paragraphs=[("p", "Un lac de 12 km.")], links={}, document="d", accessed="2026-12-26")
        with patch.object(research, "load_host", return_value=([page], {}, [])):
            self.assertNotIn("published", self.desk().dispatch("os_read", dict(document="https://a.example.org/p", focus="lac")))

    def test_the_same_work_is_read_where_it_answers(self):
        for address, same in (("https://pmc.ncbi.nlm.nih.gov/articles/PMC123456/", "PMC123456"), ("https://www.ncbi.nlm.nih.gov/pmc/articles/PMC123456/", "PMC123456"),
                              ("https://pmc-oa-opendata.s3.amazonaws.com/PMC123456.1/PMC123456.1.xml", "PMC123456"), ("https://europepmc.org/article/PMC/PMC123456", "PMC123456"),
                              ("https://arxiv.org/abs/1905.09866v1", "https://ar5iv.labs.arxiv.org/html/1905.09866"), ("https://arxiv.org/pdf/1905.09866.pdf", "https://ar5iv.labs.arxiv.org/html/1905.09866"),
                              ("https://arxiv.org/abs/hep-th/9901001", "https://ar5iv.labs.arxiv.org/html/hep-th/9901001")):
            self.assertEqual(research.equivalent(address), same)
        for address in ("https://arxiv.org/list/cs.CL/recent", "https://example.org/PMC123456", "https://www.ncbi.nlm.nih.gov/books/NBK1234/", "PMC123456"):
            self.assertEqual(research.equivalent(address), address)

    def test_the_research_of_a_first_writer_is_bounded(self):
        page = lambda i: dict(url=f"https://s{i}.example.org/p", title="Lac", paragraphs=[("p", f"Un lac de {i} km.")], links={}, document="d", accessed="2026-12-26")
        read = lambda desk, i: desk.dispatch("os_read", dict(document=f"https://s{i}.example.org/p", focus="lac"))
        with patch.object(research, "load_host", side_effect=lambda item, **k: ([page(item[0][1:].split(".")[0])], {}, [])):
            desk = self.desk()
            desk.offer(research.answer_schema(), lambda d: ([], []), whole=True)
            for step in (1, 2, 3):
                desk.step = step
                self.assertIn("passages", read(desk, step))
            desk.step = 4  # Three works are not enough yet.
            self.assertIn("passages", read(desk, 4))
            self.assertIn("guidance", read(desk, 5))
            repeated = read(desk, 5)
            self.assertTrue(repeated["supplied"])
            self.assertNotIn("passages", repeated)
            self.assertEqual(len(desk.history), 5)
            from model_adapter import _Turn
            turn = _Turn("test", research=desk)
            turn._item(dict(type="contextCompaction", id="event"), True)
            self.assertIn("passages", read(desk, 5))
            turn.notification(dict(method="thread/compacted", params=dict(threadId="test")))
            self.assertIn("passages", read(desk, 5))
            from claude_adapter import _Turn as ClaudeTurn
            ClaudeTurn("test", research=desk).observe(dict(type="system", subtype="compact_boundary"))
            self.assertIn("passages", read(desk, 5))
            self.assertIn("passages", read(self.desk(), 5))
            self.assertIn("passages", desk.dispatch("os_read", dict(document="https://s5.example.org/p", focus="lac"), room=5000))
            self.assertIn("passages", desk.dispatch("os_read", dict(document="https://s5.example.org/p", focus="relief")))
            self.assertIn("passages", read(desk, 6))
            # A correcting writer or a reader opens another work whenever it needs one, and so does a client that tells no step.
            for whole, step in ((False, 9), (True, 0)):
                desk = self.desk()
                desk.offer(research.answer_schema(), lambda d: ([], []), whole=whole)
                desk.step = step
                self.assertTrue(all("passages" in read(desk, i) for i in range(6)))

    def test_a_draft_is_repaired_by_parts(self):
        part = lambda text: dict(text=text, references=["r-1"])
        draft = dict(lead=part("Un."), sections=[dict(heading="A", body=part("Deux 7.")), dict(heading="B", body=part("Trois."))], sources=[], limits=[], unsafe="", deferred=[])
        desk = self.desk()
        desk.offer(research.answer_schema(), lambda d: (["Figure missing. part-2 (7)"] if "7" in d["sections"][0]["body"]["text"] else [], []), whole=True)
        repair = lambda *parts: desk.dispatch("os_repair", dict(parts=[dict(place=p, text=t, references=["r-2"]) for p, t in parts]))
        self.assertIn("complete draft", repair(("part-2", "x"))["error"])
        first = desk.dispatch("os_check", dict(draft=draft, weaknesses=[]))
        self.assertIn("part-N with os_repair", first["next"])
        self.assertIn("sources, limits or headings", first["next"])
        self.assertIsNone(desk.accepted)
        self.assertIn("part-3", repair(("part-9", "x"))["error"])
        self.assertIn("error", desk.dispatch("os_repair", dict(parts=[])))
        self.assertEqual(len(desk.checks), 1)  # A refused call costs no check.
        done = repair(("part-2", "Deux."))
        self.assertEqual((done["defects"], desk.accepted), ([], "draft2"))
        expected = dict(draft, sections=[dict(heading="A", body=dict(text="Deux.", references=["r-2"])), draft["sections"][1]])
        self.assertEqual(desk.final(desk.closed(research.closing(research.answer_schema()))), expected)
        self.assertEqual(draft["sections"][0]["body"]["text"], "Deux 7.")
        # A correcting writer already sends only what changes. It has no such tool.
        desk.offer(research.answer_schema(), lambda d: ([], []))
        self.assertNotIn("os_repair", [spec["name"] for spec in desk.specs])
        self.assertIn("error", desk.dispatch("os_repair", dict(parts=[dict(place="part-1", text="x", references=[])])))


class Deferred(unittest.TestCase):
    def test_a_fact_without_two_attempts_becomes_a_limit(self):
        import v1_deferred as deferred
        actions = [dict(tool="os_read", requested="https://ar5iv.labs.arxiv.org/html/1905.09866", asked="https://arxiv.org/abs/1905.09866", document="web-1", attempts=[dict(errors={})]),
                   dict(tool="os_read", requested="https://a.example.org/", document="web-2", attempts=[dict(errors={"http-404": 1})]),
                   dict(tool="os_read", requested="https://b.example.org/", document="web-3", attempts=[dict(errors={"site-not-answering": 1})])]
        row = lambda name, *sources: dict(section="", missing=name, sources=list(sources), notice="Le débit reste inconnu.")
        good = row("Le débit", "https://arxiv.org/abs/1905.09866", "https://a.example.org/")
        article = dict(lead=dict(text="Un lac. Le débit reste inconnu.", references=["r"]), sections=[], limits=["Déjà dit."], deferred=[good, row("La profondeur", "https://a.example.org/", "https://b.example.org/"), row("Déjà dit.", "https://a.example.org/")])
        kept, moved = deferred.settled(article, actions)
        self.assertEqual((kept["deferred"], kept["limits"], moved), ([good], ["Déjà dit.", "La profondeur"], ["La profondeur", "Déjà dit."]))
        self.assertEqual((kept["lead"], len(article["deferred"])), (article["lead"], 3))
        deferred.check(kept, actions)
        self.assertEqual(deferred.settled(kept, actions), (kept, []))
        with self.assertRaises(Exception):
            deferred.check(article, actions)

    def test_the_accepted_draft_is_the_settled_one(self):
        study = SimpleNamespace(identity=dict(title="Lac"), save=lambda **k: None, library=research.Library(), state={})
        desk = research.ResearchDesk(study)
        seen = []
        desk.offer(research.answer_schema(), lambda d: (seen.append(d) or [], []), whole=True, attempts=lambda: [])
        article = dict(lead=dict(text="Un.", references=["r"]), sections=[], sources=[], limits=[], unsafe="", deferred=[dict(section="", missing="Le débit", sources=[], notice="Un.")])
        answer = desk.dispatch("os_check", dict(draft=article, weaknesses=[]))
        self.assertEqual((answer["defects"], answer["movedToLimits"]), ([], ["Le débit"]))
        # A writer who sends the whole text again brings the fact back. The final answer follows the same rule.
        final = desk.final(dict(article, checked="none"))
        self.assertEqual((final["deferred"], final["limits"], final["lead"]), ([], ["Le débit"], article["lead"]))
        desk.attempts = lambda: 1 / 0
        self.assertEqual(desk.final(dict(article, checked="none")), article)
        desk.attempts = lambda: []
        self.assertEqual((seen[0]["deferred"], seen[0]["limits"], desk.drafts["draft1"], desk.checks[0]["moved"]), ([], ["Le débit"], seen[0], ["Le débit"]))


if __name__ == "__main__":
    unittest.main()

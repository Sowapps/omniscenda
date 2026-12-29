"""Offline tests of the public projection from synthetic research receipts."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import json
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))

from knowledge_trails import trails
from v1_agent_research import ResearchDesk
from v1_core import digest
import v1_scholar as scholar


PMC = "PMC1234"
ADDRESS = scholar.object_address(PMC)
WEB_ADDRESS = "https://publisher.example.org/work"
TITLE = "A synthetic study"
BODY = "The synthetic fixture has a deliberately long paragraph with 42 observations."
XML = f"""<article>
  <front>
    <journal-meta><journal-title-group><journal-title>Example Journal</journal-title></journal-title-group></journal-meta>
    <article-meta>
      <article-id pub-id-type="pmc">{PMC}</article-id>
      <article-id pub-id-type="doi">10.1234/synthetic</article-id>
      <title-group><article-title>{TITLE}</article-title></title-group>
      <pub-date><year>2025</year></pub-date><pub-date><year>2024</year></pub-date>
      <permissions><license>https://creativecommons.org/licenses/by/4.0/</license></permissions>
    </article-meta>
  </front>
  <body><p>{BODY}</p><p>{BODY} This is a second paragraph.</p></body>
</article>""".encode()


def public_source(doc, *, sid="source-test"):
    key = doc["bibliography"].get("pmc") or doc["bibliography"]["key"]
    edition = f'{key} · {doc["accessed"][:10]} · {doc["document"]}'
    return dict(id=sid, title=doc["title"] + " · " + edition, edition=edition, url="", locator=doc["url"])


class KnowledgeTrails(unittest.TestCase):
    def setUp(self):
        self.state = {}
        study = SimpleNamespace(identity=dict(title=TITLE), save=self.state.update)
        self.desk = ResearchDesk(study)
        self.desk.documents[PMC] = scholar.article((ADDRESS, XML, None, ""))
        with patch.object(scholar, "index_site", return_value=SimpleNamespace(deadline=float("inf"))), patch.object(
            scholar, "index_data", return_value=json.dumps(dict(resultList=dict(result=[
                dict(pmcid=PMC, title=TITLE, isOpenAccess="Y", pubYear="2099")
            ]))).encode()
        ):
            search = self.desk.dispatch("os_search", dict(focus="private fixture query"))
        self.assertEqual([row["document"] for row in search["results"]], [PMC])
        self.assertIn("passages", self.desk.dispatch("os_read", dict(document=PMC, focus="observations")))
        self.search, self.read = self.state["agentActions"]
        self.doc = self.state["agentReads"][PMC]
        self.source = public_source(self.doc)
        self.state = dict(agentActions=[self.search, self.read], agentDocuments=[self.doc])
        self.expected = dict(doi="10.1234/synthetic", journal="Example Journal", year="2024",
                             pmc=PMC, via="europepmc", passage=f"{PMC} body 1")

    def test_published_source_from_index_and_archive_read(self):
        before = deepcopy(self.state), deepcopy(self.source)
        self.assertEqual(trails(self.state, [self.source]), {"source-test": self.expected})
        self.assertEqual((self.state, self.source), before)
        self.assertEqual(trails(json.loads(json.dumps(self.state, sort_keys=True)), [self.source]),
                         {"source-test": self.expected})

    def test_discovery_must_precede_the_proven_read(self):
        expected = dict(self.expected)
        del expected["via"]
        other_index = dict(self.search, results=["PMC987"])
        cached = dict(tool="os_search", ok=True, results=[PMC])
        variants = ([self.read], [self.read, self.search], [cached, self.read],
                    [dict(self.search, ok=False), self.read], [other_index, self.read],
                    [dict(self.search, request="https://elsewhere.example.org/?query=x"), self.read],
                    [dict(self.search, indexDigest="invalid"), self.read])
        for i, events in enumerate(variants):
            with self.subTest(case=i):
                self.assertEqual(trails(dict(self.state, agentActions=events), [self.source]),
                                 {"source-test": expected})
        for prior in ([other_index, cached], [self.search, other_index]):
            self.assertEqual(trails(dict(self.state, agentActions=[*prior, self.read]), [self.source]),
                             {"source-test": self.expected})

    def test_requires_an_exact_successful_passage_receipt(self):
        variants = ([], [self.search], [dict(self.read, ok=False)], [dict(self.read, tool="os_search")],
                    [dict(self.read, document="PMC987")], [dict(self.read, sha256=digest("other bytes"))],
                    [dict(self.read, address=scholar.ROOT + PMC + "/fullTextXML")],
                    [dict(self.read, segments={f"{PMC}-0": digest("different passage")})])
        for i, events in enumerate(variants):
            with self.subTest(case=i):
                self.assertEqual(trails(dict(self.state, agentActions=events), [self.source]), {})
        one = dict(self.read, segments={f"{PMC}-1": self.read["segments"][f"{PMC}-1"]})
        expected = dict(self.expected, passage=f"{PMC} body 2")
        self.assertEqual(trails(dict(self.state, agentActions=[self.search, one]), [self.source]),
                         {"source-test": expected})

    def test_legacy_and_conflicting_public_sources(self):
        variants = (dict(self.source, title="Another work"), dict(self.source, edition=""),
                    dict(self.source, locator=ADDRESS + "?different=1"),
                    dict(self.source, url=scholar.ROOT + "PMC123/fullTextXML"), dict(self.source, edition=self.source["edition"][:-1]))
        for locator in [ADDRESS, scholar.ROOT + PMC + "/fullTextXML"]:
            doc = dict(self.doc, url=locator)
            source = dict(self.source, url=WEB_ADDRESS, locator=locator, policy=dict(read=True, revoked=False))
            found = trails(dict(self.state, agentDocuments=[doc], agentActions=[self.search, dict(self.read, address=locator)]), [source])
            self.assertEqual(found, {"source-test": self.expected})
            from knowledge_destinations import validate
            validate({"trails": found}, {"sources": [source]})
        for source in variants:
            with self.subTest(source=source):
                self.assertEqual(trails(self.state, [source]), {})
        self.assertEqual(trails({}, [self.source]), {})
        self.assertEqual(trails(self.state, [self.source, dict(self.source, title="Another work")]), {})
        same = dict(self.doc, bibliography=dict(self.doc["bibliography"], doi="10.1234/another"))
        self.assertEqual(trails(dict(self.state, agentDocuments=[self.doc, same]), [self.source]), {})

    def test_homonyms_and_revised_bytes_use_the_public_edition(self):
        other_pmc = "PMC987"
        other_address = scholar.object_address(other_pmc)
        other = scholar.article((other_address, XML.replace(PMC.encode(), other_pmc.encode()), None, ""))
        revised = scholar.article((ADDRESS, XML.replace(b"42 observations", b"43 observations"), None, ""))
        self.desk.documents.update({PMC: revised, other_pmc: other})
        self.desk.reads.clear()
        for key in (PMC, other_pmc):
            self.assertIn("passages", self.desk.dispatch("os_read", dict(document=key, focus="observations")))
        other_doc, revised_doc = (self.desk.reads[key] for key in (other_pmc, PMC))
        revised_hit = dict(self.expected)
        other_hit = dict(self.expected, pmc=other_pmc, passage=f"{other_pmc} body 1")
        del other_hit["via"]
        state = dict(self.state, agentDocuments=[other_doc, revised_doc], agentActions=self.desk.history)
        self.assertEqual(trails(state, [public_source(other_doc, sid="other"),
                                        public_source(revised_doc, sid="revised"), self.source]),
                         {"other": other_hit, "revised": revised_hit})

    def test_web_witness_and_safe_structural_locator(self):
        requested = WEB_ADDRESS + "/landing"
        key = "web-" + digest(requested)[:16]
        page = dict(url=WEB_ADDRESS, title=TITLE, document=digest("synthetic HTML"), accessed="2026-01-01",
                    paragraphs=[("Source prose in a heading / paragraph 7", BODY)])
        with patch("v1_agent_research.load_host", return_value=([page], {}, [])):
            reply = self.desk.dispatch("os_read", dict(document=requested, focus="observations"))
        self.assertIn("passages", reply)
        doc, read = self.desk.reads[key], self.desk.history[-1]
        source = public_source(doc, sid="web")
        state = dict(agentDocuments=[doc], agentActions=[self.search, read])
        self.assertEqual(trails(state, [source]), {"web": dict(passage="paragraph 7")})
        for field in ("witnesses", "segments"):
            self.assertEqual(trails(dict(state, agentActions=[dict(read, **{field: {}})]), [source]), {})
        self.assertEqual(trails(state, [dict(source, locator=requested)]), {})

    def test_non_structural_locators_and_private_fields_do_not_escape(self):
        doc = deepcopy(self.doc)
        doc["bibliography"].update(doi="https://private.example.org", journal="https://private.example.org",
                                   publicationYears=["private query"], abstract=BODY)
        for passage in doc["passages"].values():
            passage[0] = "https://private.example.org/?x=secret"
        self.assertEqual(trails(dict(self.state, agentDocuments=[doc]), [self.source]),
                         {"source-test": dict(pmc=PMC, via="europepmc")})


if __name__ == "__main__":
    unittest.main()

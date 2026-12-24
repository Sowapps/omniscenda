"""Offline bibliographic discovery and full-text access policy."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import v1_scholar as scholar
from discovery import _Refusal
from v1_library import diverse_links


def index_response(records):
    return json.dumps(dict(resultList=dict(result=records))).encode()


class Index(unittest.TestCase):
    def test_unordered_retry_after_empty_search(self):
        from unittest.mock import Mock, patch
        study = Mock(state={"literature": dict(leads=[], errors={})})
        study.save.side_effect = lambda **fields: study.state.update(fields)
        title = "Alpha and Beta"
        query = scholar.query(title, unordered=True)
        self.assertIn('TITLE_ABS:"alpha" AND TITLE_ABS:"beta" AND OPEN_ACCESS:y',
                      parse_qs(urlsplit(query).query)["query"][0])
        self.assertIsNone(scholar.query("Alpha", unordered=True))
        site = Mock(root=scholar.ROOT)
        site.get.side_effect = [("robots", b"", None, ""),
            (query, b'{"resultList":{"result":[]}}', None, "")]
        with patch("v1_scholar._Site", return_value=site):
            for _ in range(2):
                self.assertEqual(scholar.locate(study, dict(english=title)), [])
            self.assertEqual(site.get.call_count, 2)
            study.state.clear()
            site.get.side_effect = _Refusal("transport-timeout")
            self.assertEqual(scholar.locate(study, dict(english=title)), [])
            self.assertEqual(site.get.call_count, 3)

    def test_scoped_request(self):
        parts = urlsplit(scholar.query('Test")&format=xml/1'))
        self.assertEqual(parts.netloc, scholar.HOST)
        fields = parse_qs(parts.query)
        self.assertEqual(fields["format"], ["json"])
        self.assertEqual(set(fields), {"format", "query", "pageSize"})
        self.assertIn("OPEN_ACCESS:y", fields["query"][0])

    def test_candidates_are_not_evidence(self):
        row = dict(title="Alpha study", pmcid="PMC42", isOpenAccess="Y")
        data = dict(resultList=dict(result=[dict(row, pmcid="PMC45", isOpenAccess="N"),
                    dict(row, pmcid="PMC54/../../a"), dict(row, title="Beta", pmcid="PMC48"), row]))
        self.assertEqual(scholar.candidates(json.dumps(data), "Alpha"),
                         [scholar.ROOT+"PMC42/fullTextXML"])

    def test_focused_complement(self):
        names = ["Correction to Alpha beta", "Alpha beta", "Retraction of Alpha beta",
                 "Alpha beta review", "Question about alpha", "Alpha beta study",
                 "Alpha beta consensus", "Alpha beta cohort", "Editorial: Alpha beta"]
        raw = json.dumps(dict(resultList=dict(result=[
            dict(title=name, pmcid=f"PMC{i}", isOpenAccess="Y") for i,name in enumerate(names, 1)])))
        first = scholar.candidates(raw, "Alpha beta")
        self.assertEqual([scholar.accession(u) for u in first], ["PMC2", "PMC4", "PMC6", "PMC7"])
        second = scholar.candidates(raw, "Alpha beta", exclude=first)
        self.assertEqual([scholar.accession(u) for u in second], ["PMC8", "PMC5"])

    def test_relevance_interleaved(self):
        links = ["https://a.org/1", "https://a.org/2", "https://b.org/1"]
        self.assertEqual(diverse_links(links), [links[0], links[2], links[1]])

    def test_bibliography_uses_only_unambiguous_labels(self):
        from xml.etree import ElementTree
        def ref(ids):
            return '<ref><mixed-citation><article-title>Title</article-title>' + ''.join(
                f'<pub-id pub-id-type="pmcid">{key}</pub-id>' for key in ids) + '</mixed-citation></ref>'
        rows = [("PMC42",), ("PMC77", "PMC70"), ("PMC8/../1",), ("12",), ("PMC12",)]
        doc = ElementTree.fromstring("<article><back><ref-list>" +
            "".join(ref(ids) for ids in rows) + "</ref-list></back></article>")
        self.assertEqual(scholar.references(doc, "PMC42"), {scholar.object_address("PMC12"): "Title"})

    def test_identity_rights_and_exclusions(self):
        url = scholar.ROOT+"PMC42/fullTextXML"
        raw = b"""<article xmlns:xlink="http://www.w3.org/1999/xlink">
        <front><article-meta><article-id pub-id-type="pmc">42</article-id>
        <title-group><article-title>Fictional example</article-title></title-group>
        <permissions><license xlink:href="https://creativecommons.org/licenses/by/4.0/"/></permissions>
        </article-meta></front><body><p>Only original factual statements can support the supplied example.</p></body></article>"""
        from hashlib import md5
        from unittest.mock import Mock
        from v1_research import address
        site = Mock(host=scholar.ARCHIVE)
        archive = scholar.BASE + "PMC42.1/PMC42.1.xml"
        self.assertEqual(address(url), address(archive))
        self.assertIsNone(scholar.OBJECT.fullmatch(archive.replace("42.1/", "42.2/")))
        record = dict(pmcid="PMC42", version=1, is_retracted=False, is_manuscript=False,
                      is_pmc_openaccess=True, is_historical_ocr=False, license_code="CC BY",
                      xml_url="s3://pmc-oa-opendata/PMC42.1/PMC42.1.xml?md5=" +
                      md5(raw, usedforsecurity=False).hexdigest())
        def read(**override):
            site.get.side_effect = [(archive[:-3]+"json", json.dumps(dict(record, **override)).encode(), None, ""),
                                    (archive, raw, None, "")]
            return scholar.archive_article(site, archive)
        self.assertEqual(read()["url"], archive)
        for override in (dict(pmcid="PMC43"), dict(version=True), dict(is_retracted=True),
                         dict(is_manuscript=True), dict(is_historical_ocr=True), dict(license_code="CC BY-NC"),
                         dict(is_pmc_openaccess=False), dict(xml_url="wrong")):
            with self.assertRaises(_Refusal):
                read(**override)
        with_doi = raw.replace(b"<article-meta>", b'<article-meta><article-id pub-id-type="doi">10.1/test</article-id><pub-date><year>2025</year></pub-date>')
        page = scholar.article((url, with_doi, None, ""))
        self.assertEqual(page["bibliography"], dict(pmc="PMC42", doi="10.1/test", journal="", publicationYears=["2025"]))
        self.assertEqual(page["paragraphs"], scholar.article((url, raw, None, ""))["paragraphs"])
        self.assertEqual(page["paragraphs"][0][0], "PMC42 body 1")
        for bad in (b'<!ENTITY a "test">'+raw, raw.replace(b'/by/', b'/by-nc/'),
                    raw.replace(b'42', b'43'), b'broken'):
            with self.assertRaises(_Refusal):
                scholar.article((url, bad, None, ""))
        with self.assertRaises(_Refusal):
            scholar.article((url, raw, None, "noai"))


class Focused(unittest.TestCase):
    def setUp(self):
        self.scope = dict(domain="health", english='Alpha and Beta', facets=["PrivateFacet"],
                          title="PrivateTitle", request="PrivateRequest")
        self.study = Mock(state={})
        self.study.save.side_effect = lambda **fields: self.study.state.update(fields)
        self.site = Mock(root="https://" + scholar.HOST + "/")
        self.site_factory = self.enterContext(patch("v1_scholar._Site", return_value=self.site))
        self.policy = self.enterContext(patch("v1_research.seeds", return_value={
            "publishers": [scholar.HOST, scholar.ARCHIVE],
        }))

    @staticmethod
    def row(identifier, title, *, first="2024-01-01", **fields):
        entry = dict(pmcid=f"PMC{identifier}", title=title, isOpenAccess="Y", firstPublicationDate=first)
        return dict(entry, **fields)

    def test_scoped_ranked_mixed_leads_exclude_consulted_accessions(self):
        synthesis = [
            self.row(1, "Alpha Beta current guidelines", first="2025-01-01"),
            self.row(2, "Recommendations on Alpha Beta", first="2024-12-30", journalTitle="Fixture Journal"),
            self.row(3, "Alpha Beta consensus", first="2024-06-01", journalTitle="Fixture Journal", doi="10.1/test"),
            self.row(4, "Alpha Beta systematic review", first="2010-04-04", pubYear="2026",
                     dateOfRevision="2026-01-01"),
            self.row(5, "Alpha Beta guidelines", first="2026-01-01", pubType="journal article; published erratum"),
            self.row(6, "Correction to Alpha Beta guidelines", first="2026-01-01"),
            self.row(7, "Alpha unrelated review", first="2026-01-01", pubType="review"),
            self.row(8, "Alpha Beta guideline", first="2026-01-01", isOpenAccess="N"),
            self.row("8/../77", "Alpha Beta guideline", first="2026-01-01"),
            self.row(9, "Alpha Beta: a protocol for a systematic review", first="2026-01-01"),
        ]
        original = [
            self.row(11, "Alpha Beta trial", first="2026-01-01"),
            self.row(12, "Alpha Beta retrospective chart review", first="2024-02-01"),
            self.row(13, "Alpha Beta cohort", first="2025-01-01", pubType="observational study"),
            self.row(14, "Alpha Beta trial", first="2026-01-01", pubType="retracted publication; clinical trial"),
            self.row(15, "Alpha Beta cohort", first="2026-01-01"),
            self.row(16, "Alpha Beta case report", first="2026-01-01"),
            self.row(17, "Alpha Beta trial protocol", first="2026-01-01"),
        ]
        self.study.state.update(
            consultations=[dict(requests=[scholar.BASE + "PMC11.3/PMC11.3.xml"], pages=[
                dict(url=scholar.ROOT + "PMC1/fullTextXML"),
            ])],
            turns=[dict(events=[dict(action="publisherRead", status="completed",
                                     urls=[scholar.ROOT + "PMC15/fullTextXML"])])],
        )
        queries = []

        def get(url, kinds, *, robots=False):
            if robots:
                self.assertEqual((url, kinds), (self.site.root + "robots.txt", {"text/plain"}))
                return url, b"User-agent: *\nCrawl-delay: 2\n", None, ""
            self.assertEqual(self.site.index_request, url)
            self.assertEqual(self.site.robots.crawl_delay, 2)
            self.assertEqual(kinds, {"application/json"})
            parts = urlsplit(url)
            self.assertEqual((parts.netloc, parts.path), (scholar.HOST, urlsplit(scholar.SEARCH).path))
            fields = parse_qs(parts.query)
            self.assertEqual(set(fields), {"format", "query", "pageSize"})
            self.assertEqual(fields["pageSize"], [str(scholar.INDEX_SIZE)])
            expression = fields["query"][0]
            self.assertTrue(expression.startswith('TITLE_ABS:"alpha" AND TITLE_ABS:"beta" AND ('))
            self.assertTrue(expression.endswith('AND OPEN_ACCESS:y AND (LICENSE:"cc by" OR LICENSE:"cc0")'))
            self.assertNotIn("Private", expression)
            queries.append(expression)
            return url, index_response(synthesis if len(queries) == 1 else original), None, ""

        self.site.get.side_effect = get
        addresses = scholar.focused(self.study, self.scope)
        self.assertEqual(addresses, [scholar.object_address(key) for key in ("PMC3", "PMC13", "PMC2", "PMC12")])
        self.assertIn('TITLE:"consensus"', queries[0])
        self.assertIn('TITLE_ABS:"cohort"', queries[1])
        self.assertEqual(self.site.get.call_count, 3)
        self.assertEqual(self.site_factory.call_count, 1)
        self.study.state["consultations"].append(dict(requests=addresses, pages=[]))
        self.assertEqual(scholar.focused(self.study, self.scope), [scholar.object_address(key) for key in ("PMC4", "PMC16")])
        self.assertEqual(self.site.get.call_count, 3)

    def test_guidance_after_feedback_shares_slots_without_private_inputs(self):
        self.study.state.update(editorialNeeds={"gaps":["Confidential"]},
                                literatureFocused=dict(synthesis=[scholar.object_address("PMC10")],
                                                       original=[scholar.object_address("PMC11")]))
        def get(url, kinds, *, robots=False):
            if robots:
                return url, b"", None, ""
            query = parse_qs(urlsplit(url).query)["query"][0]
            self.assertIn('TITLE:"alpha" AND TITLE:"beta"', query)
            self.assertIn('TITLE:"guidelines"', query)
            self.assertNotIn("Confidential", query)
            self.assertNotIn("Private", query)
            return url, index_response([self.row(i, "Alpha Beta recommendations") for i in range(1, 6)]), None, ""
        self.site.get.side_effect = get
        leads = scholar.focused(self.study, self.scope)
        self.assertEqual(leads, [scholar.object_address("PMC"+str(i)) for i in (1, 10, 11, 2)])
        self.assertEqual(leads, scholar.focused(self.study, self.scope))
        self.assertEqual(self.site.get.call_count, 2)

    def test_index_refusal_cannot_trigger_another_query(self):
        def get(url, kinds, *, robots=False):
            return url, b"" if robots else index_response([]), None, "" if robots else "noai"

        self.site.get.side_effect = get
        self.assertEqual(scholar.focused(self.study, self.scope), [])
        self.assertEqual(self.site.get.call_count, 2)
        self.assertNotIn("literatureFocused", self.study.state)
        self.assertEqual(self.study.state["literatureFocusedFailure"],
                         dict(kind="synthesis", errors={"index-excluded": 1}))

    def test_resume_only_missing_query_after_transport_failure(self):
        def get(url, kinds, *, robots=False):
            if robots:
                return url, b"", None, ""
            if 'synthesis' in self.study.state.get("literatureFocused", {}):
                raise _Refusal("transport-timeout")
            return url, index_response([self.row(32, "Alpha Beta consensus")]), None, ""

        self.site.get.side_effect = get
        self.assertEqual(scholar.focused(self.study, self.scope), [scholar.object_address("PMC32")])
        self.assertEqual(self.study.state["literatureFocusedFailure"]["errors"], {"transport-timeout": 1})
        self.assertEqual(self.site.get.call_count, 3)
        self.site.get.side_effect = lambda url, kinds, robots=False: (url, b"" if robots else index_response([]), None, "")
        self.assertEqual(scholar.focused(self.study, self.scope), [scholar.object_address("PMC32")])
        self.assertEqual(self.site.get.call_count, 5)
        self.assertIn('TITLE_ABS:"cohort"', parse_qs(urlsplit(self.site.index_request).query)["query"][0])
        self.assertEqual(scholar.focused(self.study, self.scope), [scholar.object_address("PMC32")])
        self.assertEqual(self.site.get.call_count, 5)

    def test_requires_health_scope_and_both_approved_hosts(self):
        self.assertEqual(scholar.focused(self.study, dict(self.scope, domain="general")), [])
        self.assertEqual(scholar.focused(self.study, dict(self.scope, english="and the")), [])
        self.policy.return_value = {"publishers": [scholar.HOST]}
        self.assertEqual(scholar.focused(self.study, self.scope), [])
        self.site_factory.assert_not_called()


class XmlTables(unittest.TestCase):
    url = scholar.ROOT + "PMC42/fullTextXML"
    caption = "Fictional measurements for the two groups in this simulated experiment."
    footnote = "The cell values are observations in a fixture and have no clinical meaning."
    first = "The first eligible body paragraph precedes the tabulated measurements."
    last = "The final eligible body paragraph follows all tabulated measurements."
    abstract = "The simulated abstract precedes every paragraph in the body of the article."
    table = f"""<table-wrap><label>Table 1</label><caption><p>{caption}</p></caption>
        <table><thead><tr><th/><th scope="col">Volume (mm<sup>3</sup>)</th><th>Concentration</th></tr></thead>
        <tbody><tr><th scope="row">Group A</th><td>12.5</td><td>7 mg/mL</td></tr>
        <tr><td>Group B</td><td>8</td><td>3 mg/mL</td></tr></tbody></table>
        <table-wrap-foot><fn><p>{footnote}</p></fn></table-wrap-foot></table-wrap>"""

    def read(self, table, *, license_url="https://creativecommons.org/licenses/by/4.0/", directives=""):
        raw = f"""<article xmlns:xlink="http://www.w3.org/1999/xlink">
        <front><article-meta><article-id pub-id-type="pmc">42</article-id>
        <title-group><article-title>Fictional example</article-title></title-group>
        <permissions><license xlink:href="{license_url}"/></permissions>
        <abstract><p>{self.abstract}</p></abstract></article-meta></front>
        <body><p>{self.first}</p><p>Short.</p>{table}<p>{self.last}</p></body></article>""".encode()
        return scholar.article((self.url, raw, None, directives))

    def test_jats_table_rows_preserve_units_and_existing_evidence_locators(self):
        from v1_core import digest
        from v1_library import check_selection
        page = self.read(self.table)
        legacy = [("PMC42 abstract 1", self.abstract), ("PMC42 body 1", self.first),
                  ("PMC42 body 3", self.caption), ("PMC42 body 4", self.footnote), ("PMC42 body 5", self.last)]
        self.assertEqual(page["paragraphs"], legacy + [
            ("PMC42 body table 1 / row 2",
             f"Table 1 | {self.caption} | Group A | Volume (mm³): 12.5 | Concentration: 7 mg/mL | {self.footnote}"),
            ("PMC42 body table 1 / row 3",
             f"Table 1 | {self.caption} | Group B | Volume (mm³): 8 | Concentration: 3 mg/mL | {self.footnote}"),
        ])
        self.assertEqual(page["rows"], 2)
        note = dict(url=self.url, document=page["document"], passage="Fictional prose.",
                    segments=list(range(len(legacy))), segmentDigests=[digest(list(entry)) for entry in legacy])
        self.assertIsNone(check_selection({self.url: page}, [note]))

    def test_ambiguous_hidden_or_separately_credited_tables_supply_no_rows(self):
        for table in (
            self.table.replace("<td>12.5", '<td colspan="2">12.5'),
            self.table.replace("<td>12.5", '<td style="display: none">12.5'),
            self.table.replace("<td>12.5", '<td data-nosnippet="">12.5'),
            self.table.replace("<caption>", "<attrib>External rights holder</attrib><caption>"),
            self.table.replace("<caption>", "<permissions><license>All rights reserved</license></permissions><caption>"),
            self.table.replace("<table-wrap>", "<table-wrap><caption><title>Reproduced with permission</title></caption>")
                .replace(f"<caption><p>{self.caption}</p></caption>", ""),
            self.table.replace("</thead>", "<tr><th>A</th><th>B</th><th>C</th></tr></thead>"),
            self.table.replace("12.5", "<inline-formula><tex-math>frac(25,2)</tex-math></inline-formula>"),
            f'<sec hidden="hidden">{self.table}</sec>',
        ):
            with self.subTest(table=table):
                page = self.read(table)
                self.assertEqual(page["rows"], 0)
                self.assertTrue(all(" / row " not in locator for locator, _ in page["paragraphs"]))
        with self.assertRaises(_Refusal):
            self.read(self.table, license_url="https://creativecommons.org/licenses/by-nc/4.0/")
        with self.assertRaises(_Refusal):
            self.read(self.table, directives="noai")

    def test_single_column_table_follows_skipped_table_with_stable_ordinal(self):
        invalid = '<table><tr><th colspan="2">Header</th></tr></table>'
        table = "<table><tr><th>Flux (cm<sup>−2</sup>)</th></tr><tr><td>12</td></tr></table>"
        page = self.read(invalid + table)
        self.assertEqual(page["rows"], 1)
        self.assertEqual(page["paragraphs"][-1], ("PMC42 body table 2 / row 2", "Flux (cm⁻²): 12"))


if __name__ == "__main__":
    unittest.main()

"""Offline bibliographic discovery and full-text access policy."""
import json
from pathlib import Path
import sys
import unittest
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import v1_scholar as scholar
from discovery import _Refusal
from v1_library import diverse_links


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


if __name__ == "__main__":
    unittest.main()

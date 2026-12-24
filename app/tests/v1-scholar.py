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

    def test_relevance_interleaved(self):
        links = ["https://a.org/1", "https://a.org/2", "https://b.org/1"]
        self.assertEqual(diverse_links(links), [links[0], links[2], links[1]])

    def test_identity_rights_and_exclusions(self):
        url = scholar.ROOT+"PMC42/fullTextXML"
        raw = b"""<article xmlns:xlink="http://www.w3.org/1999/xlink">
        <front><article-meta><article-id pub-id-type="pmc">42</article-id>
        <title-group><article-title>Fictional example</article-title></title-group>
        <permissions><license xlink:href="https://creativecommons.org/licenses/by/4.0/"/></permissions>
        </article-meta></front><body><p>Only original factual statements can support the supplied example.</p></body></article>"""
        page = scholar.article((url, raw, None, ""))
        self.assertEqual(page["paragraphs"][0][0], "PMC42 body 1")
        for bad in (b'<!ENTITY a "test">'+raw, raw.replace(b'/by/', b'/by-nc/'),
                    raw.replace(b'42', b'43'), b'broken'):
            with self.assertRaises(_Refusal):
                scholar.article((url, bad, None, ""))
        with self.assertRaises(_Refusal):
            scholar.article((url, raw, None, "noai"))


if __name__ == "__main__":
    unittest.main()

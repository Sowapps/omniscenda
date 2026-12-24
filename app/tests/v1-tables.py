"""Offline publisher HTML tests. Run with python3 -B app/tests/v1-tables.py."""

from collections import Counter
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import discovery


HOST = "publisher.invalid"
URL = f"https://{HOST}/measurements"
HEADERS = "<tr><th>Site</th><th>Length (m)</th><th>Area (m<sup>2</sup>)</th></tr>"
READINGS = "<tr><td>North</td><td>2.5</td><td>6.25</td></tr>"
TABLE = f"<table>{HEADERS}{READINGS}</table>"


class TableTests(unittest.TestCase):
    def setUp(self):
        self.site = SimpleNamespace(host=HOST, reports=Counter())

    def response(self, html, robots=""):
        return URL, html.encode("utf-8"), "utf-8", robots

    def page(self, html, robots=""):
        result = discovery._page(self.site, self.response(html, robots))
        self.assertIsNotNone(result)
        return result

    def test_caption_units_row_header_and_source_locator(self):
        page = self.page(f"""
            <main><table id="survey">
            <caption>Field survey &amp; reference readings<br>Spring 2032</caption>
            <thead>{HEADERS}</thead><tbody>
              <tr id="north é"><th scope="row">North</th><td><strong>2.5</strong>&nbsp;m</td>
                <td>6.25 m²</td></tr>
              <tr><td>West</td><td></td><td>0 m²</td></tr>
            </tbody><tfoot><tr><td colspan="1">Draft note</td><td></td><td></td></tr></tfoot>
            </table></main>{TABLE}
        """)
        self.assertEqual(page.table_rows, [
            (True, "#north%20%C3%A9",
             "Field survey & reference readings Spring 2032 | Site: North | Length (m): 2.5 m | Area (m²): 6.25 m²"),
            (True, "table 1 / row 3", "Field survey & reference readings Spring 2032 | Site: West | Area (m²): 0 m²"),
            (False, "table 2 / row 2", "Site: North | Length (m): 2.5 | Area (m²): 6.25"),
        ])

    def test_blank_corner_requires_a_row_header(self):
        page = self.page("""
            <section role="main"><table>
            <tr><td></td><th scope="col">Pressure (kPa)</th></tr>
            <tr><td>Unlabelled</td><td>17</td></tr>
            <tr><th scope="row">Sample A</th><td>24</td></tr>
            </table></section>
        """)
        self.assertEqual(page.table_rows, [(True, "table 1 / row 3", "Sample A | Pressure (kPa): 24")])

    def test_paragraph_and_link_contract(self):
        html = """
            <title>Publisher title</title><nav><a href="/menu">Menu</a></nav>
            <article><h2>Measurements</h2><p id="start here">Normal <b>text</b>.</p>
            <table><tr><th>Source</th></tr><tr><td><p><a href="/report">Survey report</a></p></td></tr></table>
            <p data-nosnippet>Restricted paragraph.</p><p>More measurements.</p></article>
        """
        page = self.page(html)
        self.assertEqual(page.title, "Publisher title")
        self.assertEqual(page.first_heading, "Measurements")
        self.assertEqual(page.links, [("/menu", "Menu"), ("/report", "Survey report")])
        self.assertEqual(page.paragraphs, [
            (True, "#start%20here", "Normal text."),
            (True, "Measurements / paragraph 2", "Survey report"),
            (True, "Measurements / paragraph 3", "More measurements."),
        ])
        self.assertEqual(page.table_rows, [(True, "table 1 / row 2", "Source: Survey report")])
        excerpts = list(discovery._passages(self.site, self.response(html), "Publisher", {"survey"}))
        self.assertEqual([(item["locator"], item["text"]) for _, item in excerpts],
                         [("Measurements / paragraph 2", "Survey report")])

    def test_page_directives_hide_table_rows_even_after_the_table(self):
        for robots, meta in [
            ("OmniscendaDiscovery: nosnippet", ""),
            ("MAX-SNIPPET: 0", ""),
            ("noai", ""),
            ("", '<meta name="ROBOTS" content="NoSnippet">'),
            ("", '<meta name="OmniscendaDiscovery" content="none">'),
        ]:
            with self.subTest(robots=robots, meta=meta):
                page = self.page("<p>Legacy text.</p>" + TABLE + meta, robots)
                self.assertEqual(page.table_rows, [])
                self.assertEqual(page.paragraphs, [(False, "paragraph 1", "Legacy text.")])
        self.assertEqual(len(self.page(TABLE, "nofollow").table_rows), 1)

    def test_hidden_and_navigation_ancestors(self):
        for start, end in [
            ("<nav>", "</nav>"),
            ("<header>", "</header>"),
            ("<footer>", "</footer>"),
            ("<aside>", "</aside>"),
            ('<div role="NaViGaTiOn">', "</div>"),
            ("<div hidden>", "</div>"),
            ('<div aria-hidden="true">', "</div>"),
            ('<div aria-hidden="true" aria-hidden="false">', "</div>"),
            ("<div data-nosnippet>", "</div>"),
            ('<div style="color: red; Display: /* comment */ none!important">', "</div>"),
            ("<div inert>", "</div>"),
            ("<details>", "</details>"),
            ("<template>", "</template>"),
            ("<textarea>", "</textarea>"),
        ]:
            with self.subTest(start=start):
                hidden_table = TABLE.replace("North", "Withheld")
                page = self.page(f"{start}{hidden_table}{end}{TABLE}")
                self.assertEqual([row[2] for row in page.table_rows],
                                 ["Site: North | Length (m): 2.5 | Area (m²): 6.25"])
        self.assertEqual(self.page(TABLE.replace("<table>", '<table role="presentation">')).table_rows, [])

    def test_visibility_inside_table(self):
        page = self.page(f"""
            <table>
            <caption data-nosnippet>Withheld caption</caption>{HEADERS}
            <tr hidden><td>Withheld row</td><td>90</td><td>91</td></tr>
            <tr><td>Withheld cell</td><td hidden>92</td><td>93</td></tr>
            <tr><td>Withheld cell</td><td>94</td><td data-nosnippet>95</td></tr>
            <tr><td>North<span aria-hidden="true">Withheld suffix</span></td>
                <td>2<span data-nosnippet>96</span>.5</td>
                <td><span style="visibility: collapse">97</span>6.25<nav>Withheld nav</nav></td></tr>
            </table>
        """)
        self.assertEqual(page.table_rows, [(False, "table 1 / row 5",
                                            "Site: North | Length (m): 2.5 | Area (m²): 6.25")])
        hidden_header = HEADERS.replace("<th>Length", "<th hidden>Length")
        self.assertEqual(self.page(f"<table>{hidden_header}{READINGS}</table>").table_rows, [])

    def test_ambiguous_grid_is_rejected(self):
        cases = [
            READINGS,
            HEADERS.replace("Length (m)", "SITE") + READINGS,
            HEADERS + READINGS.replace("<td>North", '<td colspan="2">North'),
            HEADERS + READINGS.replace("<td>North", '<td hidden rowspan="0">North'),
            HEADERS + READINGS.replace("<td>North", '<td rowspan="invalid">North'),
            HEADERS + READINGS.replace("<td>North", '<td colspan="2" colspan="1">North'),
            HEADERS + READINGS.replace("<td>North", '<td headers="area">North'),
            HEADERS + READINGS + '<tr><th scope="col">Temperature (°F)</th><td></td><td></td></tr>' + READINGS,
            HEADERS + READINGS + "<tr><td>" + TABLE + "</td></tr>",
            '<colgroup style="visibility:collapse"></colgroup>' + HEADERS + READINGS,
            "<thead>" + HEADERS + HEADERS + "</thead><tbody>" + READINGS + "</tbody>",
        ]
        for body in cases:
            with self.subTest(body=body):
                page = self.page(f"<table>{body}</table>{TABLE}")
                self.assertEqual(len(page.table_rows), 1)
                self.assertEqual(page.table_rows[0][2], "Site: North | Length (m): 2.5 | Area (m²): 6.25")

    def test_ragged_rows_keep_later_column_alignment(self):
        short = "<tr><td>Short</td><td>200</td></tr>"
        long = "<tr><td>Long</td><td>12</td><td>144</td><td>Unknown</td></tr>"
        page = self.page(f"<table>{HEADERS}{short}{long}{READINGS}</table>")
        self.assertEqual(page.table_rows, [(False, "table 1 / row 4",
                                            "Site: North | Length (m): 2.5 | Area (m²): 6.25")])

    def test_truncated_or_implicitly_closed_grid_is_rejected(self):
        for html in [
            f"<table>{HEADERS}{READINGS}",
            f"<table>{HEADERS}{READINGS}<tr><td>Partial</table>",
            "<table><tr><th>Site<th>Length</tr><tr><td>North<td>2.5</tr></table>",
        ]:
            with self.subTest(html=html):
                self.assertEqual(self.page(html).table_rows, [])

    def test_long_rows_are_omitted_as_a_whole_and_output_is_bounded(self):
        long = READINGS.replace("2.5", "1" * discovery.MAX_PASSAGE_CHARS)
        page = self.page(f"<table>{HEADERS}{long}{READINGS}</table>")
        self.assertEqual([row[1] for row in page.table_rows], ["table 1 / row 3"])
        room = len(page.table_rows[0][2])
        with patch.object(discovery, "MAX_PAGE_BYTES", room):
            page = self.page(TABLE * 3 + "<p>After tables.</p>")
        self.assertEqual(page.table_rows, [(False, "table 1 / row 2",
                                            "Site: North | Length (m): 2.5 | Area (m²): 6.25")])
        self.assertEqual(page.paragraphs, [(False, "paragraph 1", "After tables.")])

    def test_legacy_html_refusals_and_table_free_pages(self):
        self.assertEqual(self.page("<p>Only text.</p>").table_rows, [])
        self.assertIsNone(discovery._page(self.site, (URL, b"\xff", "utf-8", "")))
        self.assertIsNone(discovery._page(self.site, self.response("<div>" * 129)))
        self.assertEqual(self.site.reports, Counter({(HOST, "html-encoding"): 1, (HOST, "html-depth"): 1}))


if __name__ == "__main__":
    unittest.main()

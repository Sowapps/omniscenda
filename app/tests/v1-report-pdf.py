"""Offline publisher PDF research tests with simulated HTTPS and decoding."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import socket
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import discovery
import media_service as worker
import media_transport as wire
import v1_assets as assets
import v1_library as library
from v1_core import Problem, digest


HOST = "publisher.example"
ROOT = f"https://{HOST}"
PDF = ROOT + "/report.pdf"
HTML = ROOT + "/article"
PASSAGE = "The synthetic fixture records a repeatable observation for this page."


def report_pdf(pages, *, padding=0):
    kids = b" ".join(b"%d 0 R" % n for n in range(3, 3 + 2 * len(pages), 2))
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>",
               b"<< /Type /Pages /Count %d /Kids [%s] >>" % (len(pages), kids)]
    for text in pages:
        page = (b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources "
                b"<< /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> "
                b"/Contents %d 0 R >>") % (len(objects) + 2)
        body = b"BT /F1 10 Tf 36 750 Td (%s) Tj ET" % text.encode("ascii") if text else b""
        objects.extend((page, b"<< /Length %d >>\nstream\n%s\nendstream" % (len(body), body)))
    raw = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, content in enumerate(objects, 1):
        offsets.append(len(raw))
        raw.extend(b"%d 0 obj\n%s\nendobj\n" % (number, content))
    raw.extend((b"%" + b" " * 1022 + b"\n") * (padding // 1024))
    xref = len(raw)
    size = len(objects) + 1
    raw.extend(b"xref\n0 %d\n0000000000 65535 f \n" % size)
    raw.extend(b"".join(b"%010d 00000 n \n" % offset for offset in offsets))
    raw.extend(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (size, xref))
    return bytes(raw)


class Response(BytesIO):
    def __init__(self, data, mime, *, status=200, length=True, **headers):
        super().__init__(data)
        self.status = status
        self.headers = {"Content-Type": mime}
        if length:
            self.headers["Content-Length"] = str(len(data))
        self.headers.update(headers)
        self.read_calls = 0
        self.bytes_read = 0

    def getheader(self, name, default=None):
        return self.headers.get(name, default)

    def read1(self, size):
        self.read_calls += 1
        chunk = super().read1(size)
        self.bytes_read += len(chunk)
        return chunk


class ReportResearch(unittest.TestCase):
    def setUp(self):
        self.deadline = time.monotonic() + 10
        self.text = [PASSAGE] * 16 + ["", PASSAGE + " Meridian."] + [PASSAGE] * 3
        self.small = report_pdf(self.text)
        self.fields = dict(operation="report-text", mime="application/pdf", fragment=None)

    def load(self, urls, responses):
        with patch.object(discovery, "HTTPSConnection") as https, \
                patch.object(library, "seeds", return_value={"publishers": [HOST]}):
            https.return_value.getresponse.side_effect = [
                Response(b"User-agent: *\nDisallow: /private\n", "text/plain"), *responses,
            ]
            pages, errors, _ = library.load_host((HOST, urls, "Meridian"))
        for request in https.return_value.request.call_args_list:
            self.assertEqual(request.args[0], "GET")
            self.assertNotIn("Range", request.kwargs["headers"])
        return pages, errors

    def decoder(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        path = directory / "decoder.sock"
        server = self.enterContext(socket.socket(socket.AF_UNIX, socket.SOCK_STREAM))
        server.bind(str(path))
        server.listen(1)
        server.settimeout(4)

        def serve():
            stream, _ = server.accept()
            with stream:
                worker.handle(stream)

        pool = self.enterContext(ThreadPoolExecutor(1))
        self.enterContext(patch.object(wire, "endpoint", return_value=path))
        return pool.submit(serve)

    def test_large_report_across_ranges_and_bound_evidence(self):
        raw = report_pdf(self.text, padding=discovery.MAX_BYTES_PER_HOST)
        self.assertGreater(len(raw), discovery.MAX_BYTES_PER_HOST)
        batches = []

        def decode(tool, args, data, deadline, *, limit):
            self.assertEqual(data, raw)
            self.assertGreater(deadline, time.monotonic())
            if tool == "pdfinfo":
                self.assertEqual(args, [assets.INPUT])
                return b"Pages: 21\nEncrypted: no\n"
            self.assertEqual(tool, "pdftotext")
            self.assertEqual(args[4:], ["-enc", "UTF-8", assets.INPUT, "-"])
            first, last = int(args[1]), int(args[3])
            batches.append((first, last, deadline, limit))
            return b"".join(text.encode() + b"\n\n\f" for text in self.text[first - 1:last])

        final_url = ROOT + "/edition.pdf"
        redirect = Response(b"", "text/html", status=302, Location="/edition.pdf")
        html = Response(f"<article><p>{PASSAGE}</p></article>".encode(), "text/html")
        with patch.object(assets, "container_tool", side_effect=decode) as backend:
            served = self.decoder()
            (page, article), errors = self.load([PDF, HTML], [redirect, Response(raw, "application/pdf"), html])
            served.result(timeout=4)
        self.assertEqual(errors, {})
        self.assertEqual(backend.call_count, 3)
        self.assertEqual([(first, last) for first, last, _, _ in batches], [(1, 16), (17, 21)])
        self.assertEqual(batches[0][2], batches[1][2])
        self.assertEqual(batches[0][3], wire.MAX_REPORT_TEXT)
        self.assertLess(batches[1][3], batches[0][3])
        self.assertEqual(article["url"], HTML)
        self.assertEqual((page["url"], page["document"]), (final_url, sha256(raw).hexdigest()))
        self.assertEqual(set(page), {"title", "url", "rows", "formats", "accessed", "document", "paragraphs", "links"})
        self.assertEqual(len(page["paragraphs"]), 20)
        selection = library.excerpts([page], "Meridian", limit=100)
        index, locator, passage = selection[0]["passages"][0]
        self.assertEqual(locator, "PDF page 18 / paragraph 1")
        note = dict(url=final_url, document=page["document"], segments=[index],
                    segmentDigests=[digest([locator, passage])])
        study = Mock(identity={"title": "Meridian"}, state={}, review_pages={final_url: page})
        library.consult(study, "review", "reviewer", {"task": "Review", "notes": [note]}, {},
                        urls=[final_url], selection=selection)
        receipt, = study.turn.call_args.kwargs["documents"]
        self.assertEqual(receipt["digest"], sha256(raw).hexdigest())
        self.assertEqual(receipt["segments"][str(index)], note["segmentDigests"][0])
        self.assertNotIn(PASSAGE, str(receipt))
        self.assertIsNone(library.check_selection({final_url: page}, [note]))
        changed = dict(page, document="new-edition")
        self.assertEqual(library.check_selection({final_url: changed}, [note]), "changed")

    def test_long_research_html_preserves_host_limit(self):
        raw = b" " * discovery.MAX_PAGE_BYTES + f"<p>{PASSAGE}</p>".encode()
        pages, errors = self.load([HTML], [Response(raw, "text/html")])
        self.assertEqual(errors, {})
        self.assertEqual([page["url"] for page in pages], [HTML])
        self.assertLess(discovery.MAX_PAGE_BYTES, len(raw))

    def test_robots_publisher_and_http_limits(self):
        excluded = Response(self.small, "application/pdf", **{"X-Robots-Tag": "OmniscendaDiscovery: noai"})
        oversized = Response(b"", "application/pdf", **{"Content-Length": str(wire.MAX_REPORT_BYTES + 1)})
        partial = Response(self.small, "application/pdf", **{"Content-Range": "bytes 0-99/1000"})
        mislabeled = Response(self.small, "application/octet-stream")
        redirect = Response(b"", "text/html", status=302, Location="/download")
        extensionless = Response(self.small, "application/pdf")
        large_html = Response(b"", "text/html", **{"Content-Length": str(discovery.MAX_BYTES_PER_HOST + 1)})
        html = Response(f"<p>{PASSAGE}</p>".encode(), "text/html")
        urls = [ROOT + suffix for suffix in ("/private/a.pdf", "/excluded.pdf", "/large.pdf",
                                              "/partial.pdf", "/mislabeled.pdf", "/redirect.pdf",
                                              "/large-html", "/article")]
        with patch.object(assets, "research_text") as decode:
            pages, errors = self.load(urls, [excluded, oversized, partial, mislabeled, redirect, extensionless,
                                              large_html, html])
            decode.assert_not_called()
        self.assertEqual([page["url"] for page in pages], [HTML])
        self.assertEqual(errors, {"robots-disallow": 1, "pdf-publisher-exclusion": 1, "pdf-byte-budget": 1,
                                  "response-framing": 1, "response-type": 1, "pdf-unrecheckable-url": 1,
                                  "byte-budget": 1})
        for response in (excluded, oversized, partial, mislabeled, large_html):
            self.assertEqual(response.read_calls, 0)

    def test_report_streaming_budget_is_shared_by_reports_only(self):
        stream = Response(b"x" * 65, "application/pdf", length=False, **{"Transfer-Encoding": "chunked"})
        html = Response(f"<p>{PASSAGE}</p>".encode(), "text/html")
        with patch.object(discovery, "MAX_REPORT_BYTES", 64), patch.object(assets, "research_text") as decode:
            pages, errors = self.load([PDF, ROOT + "/second.pdf", HTML], [stream, html])
            decode.assert_not_called()
        self.assertEqual(stream.bytes_read, 64)
        self.assertEqual(errors, {"pdf-byte-budget": 2})
        self.assertEqual([page["url"] for page in pages], [HTML])

    def test_report_refusal_via_wire_keeps_html_available(self):
        html = Response(f"<p>{PASSAGE}</p>".encode(), "text/html")
        with patch.object(assets, "container_tool", return_value=b"Pages: 21\nEncrypted: yes\n") as decode:
            served = self.decoder()
            pages, errors = self.load([PDF, HTML], [Response(self.small, "application/pdf"), html])
            served.result(timeout=4)
        self.assertEqual(errors, {"pdf-encrypted": 1})
        self.assertEqual([page["url"] for page in pages], [HTML])
        self.assertEqual(decode.call_count, 1)

    def test_public_measurement_and_conversion_keep_the_sixteen_page_cap(self):
        with patch.object(assets.os, "access", return_value=True), \
                patch.object(assets, "container_tool", return_value=b"Pages: 21\nEncrypted: no\n") as decode:
            for operation in ("probe", "convert", "text"):
                with self.assertRaisesRegex(Problem, "page count"):
                    worker.process(dict(self.fields, operation=operation), self.small, self.deadline)
        self.assertEqual([call.args[0] for call in decode.call_args_list], ["pdfinfo"] * 3)

    def test_later_ranges_never_yield_partial_results_on_failure(self):
        metadata = b"Pages: 21\nEncrypted: no\n"
        first = b"\f" * 16
        for outputs, reason in (
            ([b"Pages: 129\nEncrypted: no\n"], "pdf-page-limit"),
            ([b"Pages: 21\nEncrypted: no\nEncrypted: yes\n"], "pdf-invalid"),
            ([metadata, first, b"\f" * 4], "pdf-text-format"),
            ([metadata, first, b"x" * (wire.MAX_REPORT_TEXT - len(first))], "pdf-text-limit"),
            ([metadata, first, assets.TextOutputLimit()], "pdf-text-limit"),
        ):
            with self.subTest(reason=reason), patch.object(assets, "container_tool", side_effect=outputs) as run:
                with self.assertRaisesRegex(wire.ReportRefusal, f"^{reason}$"):
                    worker.process(self.fields, self.small, self.deadline)
                self.assertEqual(run.call_count, len(outputs))
        with patch.object(wire, "remaining", side_effect=[1, 1, TimeoutError]), \
                patch.object(assets, "container_tool", side_effect=[metadata, first]) as run:
            with self.assertRaises(TimeoutError):
                worker.process(self.fields, self.small, self.deadline)
            self.assertEqual(run.call_count, 2)

    def test_missing_service_cannot_fallback_and_blank_text_is_excluded(self):
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(wire, "endpoint", return_value=Path(directory) / "missing.sock"), \
                patch.object(assets, "media_tool") as decode:
            with self.assertRaisesRegex(discovery._Refusal, "^pdf-decoder-unavailable$"):
                library.report_page((PDF, self.small, None, ""), self.deadline)
            decode.assert_not_called()
        with patch.object(assets, "research_text", return_value=[""] * len(self.text)):
            with self.assertRaisesRegex(discovery._Refusal, "^pdf-no-passages$"):
                library.report_page((PDF, self.small, None, ""), self.deadline)


if __name__ == "__main__":
    unittest.main()

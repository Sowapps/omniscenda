"""Offline developer tests for private V1 media custody and projection."""

import argparse
import base64
from contextlib import contextmanager
import hashlib
from io import BytesIO
from pathlib import Path
import struct
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import wave
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import v1_assets as assets
import v1_composition as composition
from v1_core import Context, Problem, connect
from v1_lineage import handle as profile

ACTOR = {"id": "curator", "kind": "human", "actions": ["C05"]}
RIGHTS = dict.fromkeys(composition.USES, True)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def png():
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    # Red left half, green right half.
    line = b"\x00" + b"\xff\x00\x00" * 4 + b"\x00\xff\x00" * 4
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 8, 6, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(line * 6)) + chunk(b"IEND", b""))


def audio():
    raw = BytesIO()
    with wave.open(raw, "wb") as stream:
        stream.setparams((1, 2, 8000, 0, "NONE", ""))
        stream.writeframes(b"\x01\x00" * 2000 + b"\x02\x00" * 2000 + b"\x03\x00" * 4000)
    return raw.getvalue()


def pdf(*, text=False):
    first = b"0 1 0 rg 0 0 32 32 re f"
    second = b"1 0 0 rg 0 0 32 32 re f"
    page = b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 32 32] /Resources <<>> /Contents %d 0 R >>"
    stream = b"<< /Length %d >>\nstream\n%s\nendstream"
    if text:
        page = page.replace(b"/Resources <<>>", b"/Resources << /Font << /F1 "
                            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >>")
        first = b"BT /F1 6 Tf 1 16 Td (Test PDF) Tj ET"
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>",
               b"<< /Type /Pages /Count 2 /Kids [3 0 R 5 0 R] >>",
               page % 4, stream % (len(first), first), page % 6, stream % (len(second), second)]
    raw = b"%PDF-1.4\n"
    offsets = []
    for number, content in enumerate(objects, 1):
        offsets.append(len(raw))
        raw += b"%d 0 obj\n%s\nendobj\n" % (number, content)
    return (raw + b"xref\n0 7\n0000000000 65535 f \n"
            + b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
            + b"trailer\n<< /Size 7 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % len(raw))


class CustodyTests(unittest.TestCase):
    work_dir = None

    def setUp(self):
        directory = tempfile.TemporaryDirectory(dir=self.work_dir)
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name).resolve()
        self.media = self.home / "media"
        self.media.mkdir(mode=0o700)
        self.db = connect(self.home)
        self.addCleanup(self.db.close)
        self.root = self.proof("root")
        self.license = self.proof("proof", upstream=["root"])

    def ctx(self, operation="C05", actor=ACTOR, *, domain="general", now=100):
        return Context(self.db, self.home, actor, operation, domain, now)

    @contextmanager
    def transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        with self.db:
            yield

    def proof(self, key, *, upstream=()):
        return self.ctx().save("evidence", key, {
            "status": "verified", "source": "Fictitious " + key, "edition": "1", "locator": "clause 1",
            "digest": "a" * 64, "custody": "retained", "upstream": list(upstream), "authenticated": True,
            "rights": dict.fromkeys(("cite", "display", "retain", "redistribute"), True),
        })

    def request(self, raw, mime="image/png", key="custody", **changes):
        path = self.media / sha(raw)
        if not path.exists():
            path.touch(mode=0o600, exist_ok=False)
            path.write_bytes(raw)
        return dict(action="provision", id=key, revision=0, sha256=sha(raw), mime=mime,
                    license="Invented terms", credit={"en": "Fixture Author"},
                    evidence=composition.reference(self.license), rights=RIGHTS,
                    validFrom=0, validUntil=900, reason="Synthetic custody grant", **changes)

    def call(self, data, ctx=None, *, cli=True):
        with self.transaction():
            return assets.handle(ctx or self.ctx(), data, cli=cli)

    def edition(self, row, key="asset", *, revision=0, parent=None):
        terms = {k: row[k] for k in ("license", "evidence", "rights", "validFrom", "validUntil")}
        rendition = dict(terms, id="primary", source=composition.reference(row))
        if parent:
            rendition["derivedFrom"] = dict(id=parent, revision=1, rendition="primary")
        with self.transaction():
            return composition.handle(self.ctx("C03"), dict(id=key, revision=revision,
                                      reason="Synthetic rendition", renditions=[rendition]))

    def reviewed(self, row, *, asset="asset", fragment=None, ctx=None, for_export=False):
        context = ctx or self.ctx("read")
        pin = {"assetId": asset, "revision": 1, "rendition": "primary",
               "sha256": row["sha256"], "evidence": row["evidence"], "fragment": fragment}
        select = {"rendition": "primary"}
        if fragment:
            select["fragment"] = fragment
        document = {"schema_version": 1, "page_id": "guide", "revision": 1, "purpose": "guide",
                    "title": {"provider": "text.localized", "values": {"en": "Guide"}},
                    "body": [{"kind": "figure", "key": "diagram", "source": {
                        "provider": "media.asset", "asset_id": asset}, "select": select,
                        "display": {"alt": {"en": "A figure"}}}]}
        target = context.get("composition_target", "proposal", optional=True)
        if target is None:
            target = context.save("composition_target", "proposal", {
                "status": "authorized", "pageId": "guide", "purpose": "guide",
            })
        return composition.reviewed_composition(context, {"id": "proposal", "composition": {
            "targetRevision": target["revision"], "document": document, "media": {"diagram": pin},
        }}, for_export=for_export)

    def project(self, reviewed, ctx=None, *, for_export=False):
        with self.transaction():
            output = assets.projected_assets(ctx or self.ctx("read"), reviewed, for_export=for_export)
        self.assertEqual(list(output), ["diagram"])
        result = output["diagram"]
        self.assertEqual(set(result), {"mime", "sha256", "size", "dimensions", "bytes"})
        data = base64.b64decode(result["bytes"], validate=True)
        self.assertEqual((result["sha256"], result["size"]), (sha(data), len(data)))
        return result, data

    def restrict(self, row):
        return self.call(dict(composition.reference(row), action="restrict", reason="Withdraw permission"))

    def test_requires_delegated_human_cli_and_transaction(self):
        data = self.request(png())
        for actor, cli in ((ACTOR, False), (dict(ACTOR, kind="agent"), True),
                           (dict(ACTOR, founder=True), True), (dict(ACTOR, actions=[]), True)):
            with self.subTest(actor=actor, cli=cli), self.assertRaises(Problem) as denied:
                self.call(data, self.ctx(actor=actor), cli=cli)
            self.assertEqual(denied.exception.status, 403)
        with self.assertRaises(Problem) as denied:
            assets.handle(self.ctx(), data, cli=True)
        self.assertEqual(denied.exception.status, 503)

    def test_measure_revision_and_whole_projection(self):
        raw = png()
        data = self.request(raw)
        row = self.call(data)
        self.assertEqual(row["dimensions"], {"width": 8, "height": 6})
        self.assertEqual(row["size"], len(raw))
        self.edition(row)
        reviewed = self.reviewed(row, for_export=True)
        updated = self.call(dict(data, revision=1, reason="Refresh unchanged terms"))
        self.assertEqual(updated["revision"], 2)
        with self.assertRaises(Problem):
            self.call(dict(data, revision=1))
        output, returned = self.project(reviewed, for_export=True)
        self.assertEqual((output["mime"], returned), ("image/png", raw))

    def test_client_cannot_supply_measurements_and_mime_must_match(self):
        data = self.request(png())
        for invalid in (dict(data, size=1), dict(data, dimensions={"width": 1, "height": 1}),
                        dict(data, mime="image/jpeg"), self.request(b"fake png")):
            with self.subTest(invalid=invalid), self.assertRaises(Problem):
                self.call(invalid)
        self.assertIsNone(self.ctx().get(assets.KIND, "custody", optional=True))

    def test_private_modes_and_substitutions(self):
        raw = png()
        data = self.request(raw)
        path = self.media / sha(raw)
        for target in (self.home, self.media, path):
            initial = target.stat().st_mode & 0o777
            target.chmod(initial | 0o004)
            try:
                with self.assertRaises(Problem):
                    self.call(data)
            finally:
                target.chmod(initial)
        alternate = self.home / "alternate"
        path.rename(alternate)
        path.symlink_to(alternate)
        with self.assertRaises(Problem):
            self.call(data)
        path.unlink()
        path.hardlink_to(alternate)
        with self.assertRaises(Problem):
            self.call(data)
        path.unlink()
        saved = self.home / "saved"
        self.media.rename(saved)
        self.media.symlink_to(saved, target_is_directory=True)
        with self.assertRaises(Problem):
            self.call(data)

    def test_tampering_and_withdrawal_after_review(self):
        raw = png()
        row = self.call(self.request(raw))
        self.edition(row)
        reviewed = self.reviewed(row)
        path = self.media / sha(raw)
        path.write_bytes(raw[:-1] + b"!")
        with self.assertRaises(Problem):
            self.project(reviewed)
        path.unlink()
        self.assertEqual(self.restrict(row)["status"], "restricted")
        with self.assertRaises(Problem):
            self.project(reviewed)

    def test_source_profile_and_evidence_cascade(self):
        row = self.call(self.request(png()))
        self.edition(row)
        reviewed = self.reviewed(row)
        data = {"id": self.root["source"], "edition": "1", "revision": 0, "classification": "identified",
                "reason": "Synthetic policy", "grants": [{"use": use} for use in ("read", "reference", "store")],
                "restrictions": [{"use": "read", "scope": {"domain": "general",
                                                           "kind": assets.KIND, "subjectId": "custody"}}]}
        with self.transaction():
            profile(self.ctx("S02"), data)
        with self.assertRaisesRegex(Problem, "profile"):
            self.project(reviewed)
        with self.transaction():
            profile(self.ctx("S02"), dict(data, revision=1, restrictions=[]))
        self.project(reviewed)
        with self.transaction():
            self.ctx().save("evidence", "root", dict(self.root, rights={"cite": False}), 1)
        with self.assertRaisesRegex(Problem, "proof"):
            self.project(reviewed)

    def test_cascading_derivative_and_no_rights_escalation(self):
        parent = self.call(self.request(png(), key="original"))
        child = self.call(self.request(audio(), "audio/wav", key="derived",
                                       derivedFrom=composition.reference(parent)))
        self.edition(parent, "original")
        self.edition(child, "derived", parent="original")
        reviewed = self.reviewed(child, asset="derived")
        self.project(reviewed)
        with self.assertRaises(Problem):
            self.call(dict(self.request(audio(), "audio/wav", key="other",
                                        derivedFrom=composition.reference(parent)), validUntil=901))
        self.restrict(parent)
        with self.assertRaises(Problem):
            self.project(reviewed)

    def test_rights_and_expiry_rechecked_in_projection(self):
        data = self.request(png())
        row = self.call(data)
        self.edition(row)
        reviewed = self.reviewed(row)
        with self.assertRaises(Problem):
            self.project(reviewed, self.ctx("read", now=900))
        self.call(dict(data, revision=1, rights=dict(RIGHTS, redistribute=False)))
        self.project(reviewed)
        with self.assertRaises(Problem):
            self.project(reviewed, for_export=True)

    def test_region_pixel_selection(self):
        row = self.call(self.request(png()))
        self.edition(row)
        fragment = dict(kind="region", revision=1, x=4, y=1, width=3, height=2)
        output, data = self.project(self.reviewed(row, fragment=fragment))
        self.assertEqual(output["dimensions"], {"width": 3, "height": 2})
        from PIL import Image
        with Image.open(BytesIO(data), formats=["PNG"]) as image:
            self.assertEqual(image.convert("RGB").tobytes(), b"\x00\xff\x00" * 6)
        for invalid in (dict(fragment, x=0, y=0, width=8, height=6), dict(fragment, x=7)):
            with self.assertRaises(Problem):
                self.project(self.reviewed(row, fragment=invalid))

    def test_time_fragment_contains_only_selected_wav_samples(self):
        row = self.call(self.request(audio(), "audio/wav"))
        self.edition(row)
        fragment = dict(kind="time", revision=1, start_ms=250, end_ms=500)
        output, data = self.project(self.reviewed(row, fragment=fragment))
        self.assertEqual(output["dimensions"], {"duration_ms": 250})
        with wave.open(BytesIO(data), "rb") as stream:
            self.assertEqual(stream.readframes(8000), b"\x02\x00" * 2000)

    def test_jpeg_and_mp3_fragments(self):
        for mime, encoder, raw, fragment, expected in (
            ("image/jpeg", ["-frames:v", "1", "-threads", "1", "-c:v", "mjpeg", "-f", "image2pipe"],
             png(), dict(kind="region", revision=1, x=4, y=1, width=3, height=2), "image/png"),
            ("audio/mpeg", ["-c:a", "libmp3lame", "-f", "mp3"], audio(),
             dict(kind="time", revision=1, start_ms=250, end_ms=500), "audio/wav"),
        ):
            with self.subTest(mime=mime):
                source = "image/png" if mime == "image/jpeg" else "audio/wav"
                data = assets.media_tool("ffmpeg", ["-v", "error", *assets.input_args(source),
                                         *encoder, "pipe:1"], raw, time.monotonic() + 10)
                key = "photo" if mime == "image/jpeg" else "track"
                row = self.call(self.request(data, mime, key=key))
                self.edition(row, key)
                output, _ = self.project(self.reviewed(row, asset=key, fragment=fragment))
                self.assertEqual(output["mime"], expected)

    def test_mp4_region_and_time_outputs(self):
        raw = assets.media_tool("ffmpeg", [
            "-v", "error", "-f", "lavfi", "-i", "color=red:s=16x12:r=10:d=1",
            "-c:v", "libx264", "-threads", "1", "-movflags", "frag_keyframe+empty_moov",
            "-f", "mp4", "pipe:1",
        ], b"", time.monotonic() + 10)
        row = self.call(self.request(raw, "video/mp4"))
        self.edition(row)
        for fragment, dimensions in (
            (dict(kind="region", revision=1, x=2, y=2, width=5, height=7),
             {"width": 5, "height": 7, "duration_ms": 1000}),
            (dict(kind="time", revision=1, start_ms=100, end_ms=600),
             {"width": 16, "height": 12, "duration_ms": 500}),
        ):
            result, _ = self.project(self.reviewed(row, fragment=fragment))
            self.assertEqual((result["mime"], result["dimensions"]), ("video/mp4", dimensions))

    def test_mp4_with_audio_keeps_output_inside_time_selection(self):
        raw = assets.media_tool("ffmpeg", [
            "-v", "error", "-f", "lavfi", "-i", "color=red:s=16x12:r=10:d=1",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=8000:duration=1",
            "-c:v", "libx264", "-c:a", "aac", "-threads", "1",
            "-movflags", "frag_keyframe+empty_moov", "-f", "mp4", "pipe:1",
        ], b"", time.monotonic() + 10)
        row = self.call(self.request(raw, "video/mp4"))
        self.edition(row)
        fragment = dict(kind="time", revision=1, start_ms=200, end_ms=700)
        result, clip = self.project(self.reviewed(row, fragment=fragment))
        self.assertEqual(result["dimensions"]["duration_ms"], 500)
        track = assets.media_tool("ffmpeg", [
            "-v", "error", *assets.input_args("video/mp4"), "-map", "0:a:0", "-f", "s16le", "pipe:1",
        ], clip, time.monotonic() + 10)
        self.assertEqual(len(track), 2 * 8000 // 2)
        with self.assertRaises(Problem):
            self.project(self.reviewed(row, fragment=dict(fragment, start_ms=135, end_ms=537)))

    def test_no_fallback_when_tool_missing(self):
        row = self.call(self.request(png()))
        self.edition(row)
        reviewed = self.reviewed(row, fragment=dict(kind="region", revision=1, x=4, y=1, width=3, height=2))
        with patch.object(assets.os, "access", return_value=False), self.assertRaises(Problem) as denied:
            self.project(reviewed)
        self.assertEqual(denied.exception.status, 503)

    def test_pdf_refusal_when_poppler_is_missing(self):
        with patch.object(assets.wire, "endpoint", return_value=None), \
                patch.object(assets.os, "access", return_value=False), self.assertRaises(Problem) as denied:
            self.call(self.request(pdf(), "application/pdf"))
        self.assertEqual(denied.exception.status, 503)

    @unittest.skipUnless(assets.wire.endpoint() is not None or
                         all(Path("/usr/bin", tool).is_file() for tool in ("pdfinfo", "pdftoppm")),
                         "No local Poppler or media service")
    def test_pdf_page_and_passive_whole(self):
        if assets.wire.endpoint() is not None or Path("/usr/bin/pdftotext").is_file():
            extracted = assets.research_text(pdf(text=True), time.monotonic() + 10)
            self.assertEqual(extracted[0].strip(), "Test PDF")
        raw = pdf()
        row = self.call(self.request(raw, "application/pdf"))
        self.assertEqual(row["dimensions"], {"pages": 2})
        self.edition(row)
        first, _ = self.project(self.reviewed(row, fragment=dict(kind="page", revision=1, number=1)))
        second, _ = self.project(self.reviewed(row, fragment=dict(kind="page", revision=1, number=2)))
        self.assertEqual(second["mime"], "image/png")
        self.assertNotEqual(first["sha256"], second["sha256"])
        try:
            import PIL
        except ImportError:
            self.skipTest("Pillow is unavailable for passive whole-PDF projection")
        whole, data = self.project(self.reviewed(row))
        self.assertEqual((whole["mime"], whole["dimensions"]), ("application/pdf", {"pages": 2}))
        self.assertNotEqual(data, raw)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--work-dir", required=True, type=Path)
    parser.add_argument("--require-all", action="store_true", help="Reject skipped qualification cases")
    options, arguments = parser.parse_known_args()
    CustodyTests.work_dir = options.work_dir.resolve()
    result = unittest.main(argv=[sys.argv[0], *arguments], exit=False).result
    if options.require_all and (result.skipped or not result.testsRun):
        sys.exit("Required media cases were skipped or missing.")
    sys.exit(0 if result.wasSuccessful() else 1)

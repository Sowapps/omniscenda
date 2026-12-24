"""Exercise the private media protocol without starting external utilities."""
import json
from pathlib import Path
import socket
import sys
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import media_service as worker
import media_transport as wire
import v1_assets as assets
from v1_core import Problem


class Protocol(unittest.TestCase):
    def setUp(self):
        self.deadline = time.monotonic() + 2
        client, server = socket.socketpair()
        self.client = self.enterContext(client)
        self.server = self.enterContext(server)

    def test_exact_bytes(self):
        wire.send(self.client, {"sample": 1}, b"\x00\xff", self.deadline)
        self.assertEqual(wire.receive(self.server, self.deadline), ({"sample": 1}, b"\x00\xff"))

    def test_header_bounds_before_reading_input(self):
        for size, data in ((0, 0), (wire.MAX_HEADER + 1, 0), (2, wire.MAX_BYTES + 1)):
            self.client.sendall(wire.HEADER.pack(size, data))
            with self.assertRaises(ValueError):
                wire.receive(self.server, self.deadline)

    def test_truncated(self):
        self.client.sendall(wire.HEADER.pack(2, 1) + b"{}")
        self.client.shutdown(socket.SHUT_WR)
        with self.assertRaises(ValueError):
            wire.receive(self.server, self.deadline)

    def test_trailing_bytes_after_valid_reply(self):
        data = b'{"status":200}'
        self.client.sendall(wire.HEADER.pack(len(data), 0) + data + b"extra")
        self.client.shutdown(socket.SHUT_WR)
        with self.assertRaisesRegex(ValueError, "Trailing bytes"):
            wire.receive(self.server, self.deadline)

    def test_report_text(self):
        message = dict(operation="text", mime="application/pdf", fragment=None)
        with patch.object(assets, "container_tool", side_effect=[b"Pages: 1\nEncrypted: no\n", b"Test"]) as decoder:
            result, raw = worker.process(message, b"%PDF-1.4", self.deadline)
            wire.validate_reply("text", result, raw)
            self.assertEqual(raw, b"Test")
            self.assertEqual(decoder.call_args.args[0], "pdftotext")
            for bad in (dict(mime="image/png"), dict(fragment={"page":1}), dict(args=["file"])):
                with self.assertRaises(Problem):
                    worker.process(dict(message, **bad), b"%PDF-1.4", self.deadline)
        with self.assertRaises(Problem):
            wire.validate_reply("text", {"status":200}, b"")

    def test_research_report_protocol_bounds_and_shape(self):
        fields = dict(operation="report-text", mime="application/pdf", fragment=None)
        raw = json.dumps(dict(fields, deadline=self.deadline)).encode()
        self.client.sendall(wire.HEADER.pack(len(raw), wire.MAX_REPORT_BYTES + 1) + raw)
        with self.assertRaisesRegex(ValueError, "Report input too large"):
            wire.receive(self.server, self.deadline, from_client=True)
        with patch.object(assets, "container_tool") as decode, self.assertRaises(Problem):
            worker.process(dict(fields, fragment={"first": 17, "last": 21}), b"%PDF-1.4", self.deadline)
        decode.assert_not_called()
        wire.validate_reply("report-text", {"status": 200, "pages": 2}, b"One\fTwo\f")
        for reply, body in (
            ({"status": 200, "pages": True}, b"One\f"),
            ({"status": 200, "pages": 3}, b"\f\f"),
            ({"status": 200, "pages": wire.MAX_REPORT_PAGES + 1}, b"\f" * (wire.MAX_REPORT_PAGES + 1)),
            ({"status": 200, "pages": 1}, b"x" * wire.MAX_REPORT_TEXT),
            ({"status": 409, "reason": "unrecognized"}, b""),
        ):
            with self.assertRaises(Problem) as failure:
                wire.validate_reply("report-text", reply, body)
            self.assertEqual(failure.exception.status, 503)

    def test_expired_deadline(self):
        with self.assertRaises(TimeoutError):
            wire.receive(self.server, time.monotonic() - 1)

    def test_no_command_or_path_in_protocol(self):
        base = dict(operation="probe", mime="image/png", fragment=None)
        with patch.object(assets, "measure") as measure:
            for change in (dict(path="/tmp/image"), dict(args=[]), dict(operation="ffmpeg"),
                           dict(mime="unknown"), dict(fragment={}),
                           dict(operation="convert", fragment={"kind": "region"}),
                           dict(operation="convert", fragment={"kind": "page", "number": 1, "revision": 1})):
                with self.assertRaises(Problem):
                    worker.process(dict(base, **change), b"payload", self.deadline)
            measure.assert_not_called()

    def test_malformed_frame_refused(self):
        self.client.sendall(wire.HEADER.pack(2, 0) + b"[]")
        worker.handle(self.server)
        self.assertEqual(wire.receive(self.client, self.deadline), ({"status": 409}, b""))

    def test_failed_service_never_runs_local_command(self):
        with patch.object(wire, "endpoint", return_value=Path("/nonexistent/decoder.sock")), \
                patch.object(assets.subprocess, "run") as launch:
            with self.assertRaises(Problem) as failure:
                assets.probe("image/png", b"sample", self.deadline)
            self.assertEqual(failure.exception.status, 503)
            launch.assert_not_called()

    def test_only_exact_health_response_accepted(self):
        wire.validate_reply("health", {"status": 200}, b"")
        for fields, body in (({"status": 200.0}, b""), ({"status": 200, "extra": 0}, b""),
                             ({"status": 200}, b"unexpected"), ({"status": True}, b"")):
            with self.assertRaises(Problem):
                wire.validate_reply("health", fields, body)
        data = b'{"status":409,"status":200}'
        self.client.sendall(wire.HEADER.pack(len(data), 0) + data)
        with self.assertRaises(ValueError):
            wire.receive(self.server, self.deadline)

    def test_deadline_includes_queue_time(self):
        for deadline in (0, True, "unknown"):
            client, server = socket.socketpair()
            with client, server, patch.object(worker, "process") as process:
                wire.send(client, {"deadline": deadline}, b"", self.deadline)
                worker.handle(server)
                process.assert_not_called()
                self.assertEqual(wire.receive(client, self.deadline), ({"status": 409}, b""))
        wire.send(self.client, {"deadline": self.deadline}, b"", self.deadline)
        with patch.object(worker, "process", return_value=({"status": 200}, b"")) as process:
            worker.handle(self.server)
            process.assert_called_once_with({}, b"", self.deadline)
        self.assertEqual(wire.receive(self.client, self.deadline), ({"status": 200}, b""))

    def test_larger_or_smaller_region_never_served(self):
        from unittest.mock import Mock
        fragment = dict(kind="region", width=1, height=2, x=0, y=0, revision=1)
        pin = dict(assetId="sample", revision=1, rendition="a", fragment=fragment, size=1,
                   mime="image/png", sha256="test", dimensions={"width": 4, "height": 4},
                   evidence=[], source="public", license="test")
        for width in (2, 0):
            with patch.object(assets, "check_rendition", return_value=pin), \
                    patch.object(assets, "read_blob", return_value=b"x"), \
                    patch.object(assets, "isolate", return_value=("image/png", b"y")), \
                    patch.object(assets, "probe", return_value={"width": width, "height": 2}):
                reviewed = {"media": {"figure": pin}}
                with self.assertRaisesRegex(Problem, "region differs"):
                    assets.projected_assets(Mock(), reviewed)
                self.assertEqual(assets.projected_assets(Mock(), reviewed, optional_keys={"figure"}), {})

    def test_bad_reply_refused(self):
        with patch.object(wire, "endpoint", return_value=Path("/fixture")), \
                patch.object(wire, "request") as ask:
            for data in ({"width": 1}, {"width": 1, "height": False}, {"width": 8192, "height": 1}):
                ask.return_value = (dict(dimensions=data), b"")
                with self.assertRaises(Problem):
                    assets.probe("image/png", b"sample", self.deadline)

    def test_direct_execution_requires_worker_image(self):
        with patch.object(Path, "is_file", return_value=False), patch.object(assets.subprocess, "run") as launch:
            with self.assertRaises(Problem):
                assets.container_tool("ffprobe", ["-version"], b"", self.deadline)
            launch.assert_not_called()


if __name__ == "__main__":
    unittest.main()

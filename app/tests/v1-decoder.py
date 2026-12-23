"""Exercise the private media protocol without starting external utilities."""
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

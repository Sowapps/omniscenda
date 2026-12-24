"""Bounded local messages for an isolated decoder. Never send paths or command lines."""
import json
import math
import os
from pathlib import Path
import socket
import struct
import time

from v1_core import Problem, require

MAX_BYTES = 16 * 1024 * 1024
MAX_REPORT_BYTES = 8 * 1024 * 1024
MAX_REPORT_PAGES = 128
MAX_REPORT_TEXT = 512 * 1024
REPORT_REFUSALS = frozenset({
    "pdf-byte-budget", "pdf-invalid", "pdf-encrypted", "pdf-page-limit", "pdf-text-limit", "pdf-text-format",
})
DIRECTORY = Path("/run/omniscenda-media")
HEADER = struct.Struct("!II")
MAX_HEADER = 2048


class ReportRefusal(Problem):
    """A fixed, content-free PDF diagnostic for the research caller."""

    def __init__(self, reason):
        super().__init__(409, reason)
        self.reason = reason


def endpoint():
    # The decoder image calls the wire functions with its own fixed socket.
    from storage_path import storage_path

    try:
        # The packaged web image has this mount point even when the decoder is down.
        if storage_path(DIRECTORY).is_dir():
            return storage_path(DIRECTORY / "decoder.sock")
        if "OS_MEDIA_SOCKET" in os.environ:
            return storage_path(os.environ["OS_MEDIA_SOCKET"])
    except (OSError, ValueError) as error:
        raise Problem(503, "Invalid media socket.") from error
    return None


def remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise TimeoutError
    return seconds


def send(stream, fields, data, deadline):
    raw = json.dumps(fields, allow_nan=False, separators=(",", ":")).encode()
    if len(raw) > MAX_HEADER or len(data) > MAX_BYTES:
        raise ValueError("Media frame too large")
    stream.settimeout(remaining(deadline))
    stream.sendall(HEADER.pack(len(raw), len(data)) + raw)
    stream.settimeout(remaining(deadline))
    stream.sendall(data)
    stream.shutdown(socket.SHUT_WR)


def _unique(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("Duplicate media field")
    return result


def receive(stream, deadline, *, from_client=False, limit=MAX_BYTES):
    def read(size):
        buf = bytearray(size)
        view = memoryview(buf)
        while view:
            stream.settimeout(remaining(deadline))
            count = stream.recv_into(view)
            if not count:
                raise ValueError("Incomplete media frame")
            view = view[count:]
        return bytes(buf)

    length, size = HEADER.unpack(read(HEADER.size))
    if not 0 < length <= MAX_HEADER or size > min(limit, MAX_BYTES):
        raise ValueError("Invalid media frame bounds")
    fields = json.loads(read(length), object_pairs_hook=_unique)
    if type(fields) is not dict:
        raise ValueError("Invalid message")
    if from_client:
        requested = fields.get("deadline")
        if type(requested) not in (int, float) or not math.isfinite(requested):
            raise ValueError("Invalid media deadline")
        deadline = min(deadline, requested)
        if fields.get("operation") == "report-text" and size > MAX_REPORT_BYTES:
            raise ValueError("Report input too large")
    data = read(size)
    stream.settimeout(remaining(deadline))
    if stream.recv(1):
        raise ValueError("Trailing bytes after media frame")
    return fields, data


def validate_reply(operation, result, output):
    status = result.get("status")
    require(type(status) is int, "Invalid media status.", 503)
    if status == 409 and set(result) == {"status"} and not output:
        raise Problem(409, "Media processing refused.")
    if operation == "report-text":
        reason = result.get("reason")
        if (status == 409 and set(result) == {"status", "reason"} and not output
                and type(reason) is str and reason in REPORT_REFUSALS):
            raise ReportRefusal(reason)
        pages = result.get("pages")
        require(status == 200 and set(result) == {"status", "pages"}
                and type(pages) is int and 1 <= pages <= MAX_REPORT_PAGES
                and pages <= len(output) < MAX_REPORT_TEXT, "Invalid report response.", 503)
        return
    shapes = {"text":{"status"}, "probe": {"status", "dimensions"}, "convert": {"status", "mime"}, "health": {"status"}}
    require(status == 200 and shapes.get(operation) == set(result)
            and bool(output) == (operation in ("convert", "text")), "Invalid media response.", 503)


def request(path, operation, mime, data, deadline, fragment=None):
    require(os.access(path, os.R_OK), "Media service unavailable.", 503)
    if operation == "report-text" and len(data) > MAX_REPORT_BYTES:
        raise ReportRefusal("pdf-byte-budget")
    try:
        # UNIX socket connection permissions are checked even on a read-only mount.
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as stream:
            stream.settimeout(remaining(deadline))
            stream.connect(str(path))
            send(stream, dict(operation=operation, mime=mime, fragment=fragment, deadline=deadline), data, deadline)
            limit = MAX_REPORT_TEXT - 1 if operation == "report-text" else MAX_BYTES
            result, output = receive(stream, deadline, limit=limit)
        validate_reply(operation, result, output)
        return result, output
    except (OSError, ValueError, RecursionError):
        raise Problem(503, "Media service unavailable.") from None

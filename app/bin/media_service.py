"""Serial media transformations inside the networkless, disposable media service."""
import os
from pathlib import Path
import socket
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import media_transport as wire
import v1_assets as assets
from v1_core import Problem, require


def process(fields, data, deadline):
    require(set(fields) == {"operation", "mime", "fragment"}, "Unexpected media fields.", 409)
    operation, mime, fragment = fields["operation"], fields["mime"], fields["fragment"]
    if operation == "health":
        require(not data and mime is None and fragment is None, "Invalid health request.", 409)
        assets.check_tools(deadline, assets.container_tool)
        return {"status": 200}, b""
    if operation == "text":
        require(mime == "application/pdf" and fragment is None and data, "Expected a PDF.", 409)
        return {"status": 200}, assets.extract_text(data, deadline, assets.container_tool)
    if operation == "report-text":
        require(mime == "application/pdf" and fragment is None, "Expected a research PDF.", 409)
        pages, output = assets.extract_report_text(data, deadline, assets.container_tool)
        return {"status": 200, "pages": pages}, output
    require(operation in ("probe", "convert") and type(mime) is str
            and (mime in assets.DEMUXERS or mime == "application/pdf") and data,
            "Unsupported media request.", 409)
    if operation == "probe":
        require(fragment is None, "Unexpected selection.", 409)
    elif fragment is not None:
        kind = assets.composition.fragment_shape(fragment, "Fragment")
        require((kind == "page" and mime == "application/pdf")
                or (kind == "region" and mime.startswith(("image/", "video/")))
                or (kind == "time" and mime.startswith(("audio/", "video/"))),
                "Unsupported fragment.", 409)
    else:
        require(mime == "application/pdf", "Expected a fragment.", 409)
    # Derive all bounds and command arguments here, never from client metadata.
    dimensions = assets.measure(mime, data, deadline, assets.container_tool)
    if operation == "probe":
        return {"status": 200, "dimensions": dimensions}, b""
    output_type, output = assets.convert(data, dict(mime=mime, dimensions=dimensions),
                                         fragment, deadline, assets.container_tool)
    return {"status": 200, "mime": output_type}, output


def handle(stream):
    deadline = time.monotonic() + 30
    try:
        fields, data = wire.receive(stream, time.monotonic() + 5, from_client=True)
        # Both endpoints share the host monotonic clock. Queue time counts.
        deadline = min(deadline, fields.pop("deadline"))
        wire.remaining(deadline)
        result, output = process(fields, data, deadline)
        wire.remaining(deadline)
    except wire.ReportRefusal as error:
        result, output = {"status": 409, "reason": error.reason}, b""
    except Problem as error:
        result, output = {"status": 503 if error.status == 503 else 409}, b""
    except (ArithmeticError, KeyError, TypeError, ValueError, OSError, RecursionError):
        result, output = {"status": 409}, b""
    wire.send(stream, result, output, min(deadline, time.monotonic() + 5))


def main():
    directory = Path("/run/decoder")
    if os.geteuid() == 0 or not (directory.is_dir() and directory.stat().st_uid == os.geteuid()):
        raise SystemExit("Expected a dedicated unprivileged decoder volume")
    os.umask(0o077)
    path = directory / "decoder.sock"
    if sys.argv[1:] == ["--check"]:
        wire.request(path, "health", None, b"", time.monotonic() + 35)
        return
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
        if path.is_socket():
            path.unlink()
        server.bind(str(path))
        server.listen(8)
        while True:
            stream, _ = server.accept()
            with stream:
                try:
                    handle(stream)
                except OSError:
                    # An interrupted client owns only its current request.
                    pass


if __name__ == "__main__":
    main()

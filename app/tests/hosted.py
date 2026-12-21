"""Probe the internal Apache listener from the same container. No account or real credentials."""
import argparse
import http.client
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlsplit


def probe(port, origin):
    domain = urlsplit(origin).hostname
    if not domain or origin != "https://" + domain:
        raise ValueError("Set OS_PUBLIC_ORIGIN to the HTTPS origin without a trailing slash.")

    def get(path, status, *, host=domain, tls=True, headers=None):
        request = {"Host": host, "Accept-Language": "fr"}
        if tls:
            request["X-Forwarded-Proto"] = "https"
        request.update(headers or {})
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            conn.request("GET", path, headers=request)
            response = conn.getresponse()
            body = response.read()
            if response.status != status:
                raise RuntimeError(f"{path} expected {status}, received {response.status}")
            return response.headers, body
        finally:
            conn.close()

    get("/readyz", 200, tls=False)
    if get("/", 302)[0].get("Location") != "/fr/wiki/":
        raise RuntimeError("Unexpected wiki redirect")
    if "HTTPS only" not in json.loads(get("/openapi.json", 200)[1])["info"]["description"]:
        raise RuntimeError("Unexpected API document")
    get("/workspace/", 200)
    get("/v1/knowledge-requests", 401)
    get("/", 403, tls=False)
    get("/", 403, host="other.invalid")
    get("/", 403, headers={"Origin": "https://other.invalid"})
    for private_path in ("/local/adp.sh", "/tools/dev/adp.sh", "/docs/specifications/current/README.md",
                         "/bin/console", "/composer.json"):
        get(private_path, 404)
    if os.environ.get("OS_READER_MODE") != "restricted":
        if b"Omniscenda" not in get("/fr/wiki/omniscenda", 200)[1]:
            raise RuntimeError("Project article unavailable")
        get("/en/wiki/", 200)
    else:
        for language in ("fr", "en"):
            headers, _ = get(f"/{language}/wiki/omniscenda", 303)
            if headers.get("Location") != f"/reader/versions?lang={language}":
                raise RuntimeError("Unexpected restricted reader redirect")
        get("/api/reader/search?q=omniscenda", 403)
    print("Apache routes, API access and origin checks passed.")


def check_runtime():
    import sqlite3
    import yaml
    from PIL import Image

    if sys.version_info < (3, 12) or not (sqlite3.sqlite_version and yaml.safe_load("true") and Image):
        raise RuntimeError("Python runtime unavailable")
    if subprocess.check_output(["php", "-r", 'echo PHP_MAJOR_VERSION, ".", PHP_MINOR_VERSION;'],
                               timeout=5) != b"8.5":
        raise RuntimeError("Expected PHP CLI 8.5")
    for binary in ("prlimit", "bwrap", "ffmpeg", "ffprobe", "pdfinfo", "pdftoppm"):
        if not os.access(Path("/usr/bin") / binary, os.X_OK):
            raise RuntimeError(f"Missing media dependency {binary}")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
    from v1_assets import media_tool
    import time
    media_tool("ffprobe", ["-version"], b"", time.monotonic() + 5)
    print("PHP CLI, Python libraries and isolated media probe passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=80)
    parser.add_argument("--full", action="store_true", help="also check worker and isolated media tools")
    args = parser.parse_args()
    probe(args.port, os.environ.get("OS_PUBLIC_ORIGIN", ""))
    if args.full:
        check_runtime()

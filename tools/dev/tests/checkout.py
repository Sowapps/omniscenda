"""Check a committed application alone, on an ephemeral loopback port, and stop only our server."""
import argparse
import http.client
import json
import os
from pathlib import Path
import signal
import socket
import subprocess as sp
import sys
import tarfile
import tempfile
import time

root = Path(__file__).resolve().parents[3]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--browser", action="store_true", help="Also run the optional Playwright journey")
args = parser.parse_args()
os.umask(0o077)
with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    app = folder / "app"
    with tempfile.TemporaryFile() as output:
        sp.run(["git", "archive", "HEAD", "app"], cwd=root, stdout=output, check=True, timeout=30)
        output.seek(0)
        with tarfile.open(fileobj=output) as source:
            source.extractall(folder, filter="data")
    sp.run(["composer", "install", "--no-plugins", "--no-scripts", "--no-interaction",
            "--no-dev", "--quiet"], cwd=app, check=True, timeout=120)
    sys.path.insert(0, str(app / "bin"))
    from runtime import _start_time

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    home = folder / "instance"
    record = home / "runtime.pid.json"
    env = dict(PATH=os.environ["PATH"], HOME=tmp, OS_PRIVATE_PORT=str(port), OS_PRIVATE_HOME=str(home))
    cmd = [sys.executable, "-B", "bin/install.py", "--home", str(home)]
    first_pid = None
    try:
        for extra in (["--check"], [], []):
            sp.run(cmd + extra, cwd=app, env=env, stdout=sp.DEVNULL, check=True, timeout=30)
            if extra:
                assert not home.exists()
            elif first_pid is not None:
                assert json.loads(record.read_text())["pid"] == first_pid
            else:
                first_pid = json.loads(record.read_text())["pid"]
        for path, expected in [("/fr/wiki/omniscenda", 200), ("/openapi.json", 200),
                               ("/v1/knowledge-requests", 401)]:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=4)
            try:
                conn.request("GET", path)
                res = conn.getresponse()
                assert res.status == expected, (path, res.status)
                if path == "/openapi.json":
                    assert json.load(res)["openapi"] == "3.1.0"
            finally:
                conn.close()
        if args.browser:
            # The full journey follows catalogue links at six language/width pairs.
            # Keep each browser action bounded separately in wiki.cjs.
            sp.run(["node", Path(__file__).with_name("wiki.cjs")], check=True, timeout=90,
                   env=dict(os.environ, OS_PRIVATE_PORT=str(port)))
        print("PASS application-only install, repeat startup, public wiki and API, protected requests")
    finally:
        if record.exists():
            data = json.loads(record.read_text())
            pid = data["pid"]
            if data["start"] == _start_time(pid) and os.fsencode(home) in Path(f"/proc/{pid}/environ").read_bytes():
                os.kill(pid, signal.SIGTERM)
                for _ in range(50):
                    if _start_time(pid) != data["start"]:
                        break
                    time.sleep(.05)
                assert _start_time(pid) != data["start"], "Test server did not exit"
                listeners = [row.split()[1] for row in Path("/proc/net/tcp").read_text().splitlines()[1:]
                             if row.split()[3] == "0A"]
                assert f"0100007F:{port:04X}" not in listeners, "Test listener still active"
                print("Temporary listener closed")

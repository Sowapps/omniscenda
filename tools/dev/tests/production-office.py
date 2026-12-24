"""Check production Office permissions or render the standalone research fixtures."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import secrets
import socket
import subprocess as sp
import tempfile
import time

HERE = Path(__file__).resolve().parent
APP = HERE.parents[2] / "app"


def exercise(captures):
    campaign = runpy.run_path(str(APP / "tests/v1-campaign.py"))["Campaign"]
    instance = campaign()
    try:
        instance.setUp()
        app = instance.app
        key = secrets.token_hex(32)
        actor = app.call(app.root, "O03", identityRef="programme-inspector", kind="agent", supervisor=True,
                         fingerprint=hashlib.sha256(key.encode()).hexdigest())
        app.call(app.root, "O07", principal=actor["id"], ceiling=50, expires=int(time.time())+600,
                 actions=["W11", "A02", "A03", "A09", "A16", "A06", "A07", "A08", "W12"])
        member = app.account("visitor", ["A19", "A20", "A21", "P03"])
        operator = app.account("operator", ["A02", "A03", "A09", "W01", "W11", "W12", "A08"])
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        env = dict(PATH=os.environ["PATH"], OS_PRIVATE_HOME=str(instance.home), OS_PRIVATE_PORT=str(port),
                   OS_SUBMISSIONS="closed", OS_READER_MODE="public")
        process = sp.Popen(["php", "bin/private.php", "serve"], cwd=APP, env=env,
                           stdout=sp.DEVNULL, stderr=sp.DEVNULL)
        try:
            for _ in range(100):
                with socket.socket() as probe:
                    if process.poll() is None and probe.connect_ex(("127.0.0.1", port)) == 0:
                        break
                time.sleep(.05)
            else:
                raise RuntimeError("The test instance did not start.")
            payload = dict(origin=f"http://127.0.0.1:{port}", inspector=key, member=member, operator=operator,
                           plan=next(iter(instance.selected)), captures=str(captures))
            sp.run(["node", HERE / "production-office.cjs"], cwd=APP, input=json.dumps(payload),
                   text=True, timeout=100, check=True)
            def optional(*args, **kwargs):
                reply = instance.provider(*args, **kwargs)
                reply["coverage"].append(dict(question="Qui entretient la coupole ?", status="optional",
                                              reason="Contexte complémentaire.", claimIds=[]))
                return reply
            assert instance.tick(optional)["status"] == "published"
            assert instance.tick()["status"] == "idle"
            assert instance.turns == ["author", "reviewer", "validator"]
            payload.update(after=True, editor=app.account("editor", ["A02", "A03", "A09", "A11", "W11"]))
            sp.run(["node", HERE / "production-office.cjs"], cwd=APP, input=json.dumps(payload),
                   text=True, timeout=100, check=True)
            print("PASS one browser launch, campaign publication, scoped coverage and no replay")
        finally:
            process.terminate()
            process.wait(10)
    finally:
        instance.doCleanups()


def research_visuals(captures):
    sp.run(["node", HERE / "production-office.cjs"], cwd=APP,
           input=json.dumps(dict(research=True, captures=str(captures))),
           text=True, timeout=100, check=True, env={"PATH": os.environ["PATH"]})


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--visual", type=Path)
    parser.add_argument("--research", action="store_true", help="Render synthetic A03 research responses without an application instance.")
    options = parser.parse_args()
    run = research_visuals if options.research else exercise
    if options.visual:
        options.visual.mkdir(mode=0o700, parents=True, exist_ok=True)
        directory = Path(tempfile.mkdtemp(prefix="office-", dir=options.visual.resolve()))
        print("Captures", directory, flush=True)
        run(directory)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            run(tmp)

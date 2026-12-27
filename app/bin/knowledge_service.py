"""The separate process that exchanges knowledges and acquires the scheduled titles. It alone holds the GitHub key.

python3 -IB bin/knowledge_service.py [--home INSTANCE] [--once]
The web pages only write what is asked. A failure here never reaches a reader.
"""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import signal
import subprocess as sp
import sys
import time

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
from knowledge_exchange import Exchange, Refused, write  # noqa: E402
import v1_titles as titles  # noqa: E402

PULSE = 30        # Seconds between two looks at the schedule.
RECEIVE = 3600    # Seconds between two receptions.
PROBE = 900       # Seconds between two checks of the model client, which starts no turn.
ACTOR = {"id": "knowledge-service", "kind": "service"}


class Service:
    def __init__(self, home, *, exchange=None, acquire=None, probe=None, clock=time.time):
        self.home, self.clock = Path(home), clock
        self.exchange = exchange or Exchange(home, say=self.say)
        self.acquire = acquire or self.start
        self.probe = probe or self.check
        self.received = self.probed = 0
        self.model = dict(available=False, blockers=["not checked yet"])

    @staticmethod
    def say(text):
        print(time.strftime("%H:%M:%S"), text, flush=True)

    def write(self, change):
        """One short transaction, through the same store as the application."""
        from v1_core import Context, connect
        with closing(connect(self.home)) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                result = change(Context(db, self.home, ACTOR, "service", "general", int(self.clock())))
                db.commit()
                return result
            except BaseException:
                db.rollback()
                raise

    def pulse(self):
        """A sign of life is one small file, replaced each time. The store keeps history and must not grow with it."""
        state = self.exchange.status()
        shown = {key: state.get(key) for key in ("received", "sent", "waiting", "problem", "knowledges")}
        shown |= dict(aside=len(state.get("aside") or {}), conflicts=len(state.get("conflicts") or []))
        write(self.home / titles.SIGN, json.dumps(dict(seen=int(self.clock()), model=self.model["available"], blockers=self.model.get("blockers", []), exchange=shown)).encode())

    @staticmethod
    def check():
        for name, value in dict(OS_MODEL_PROVIDER="claude", OS_MODEL_LOGIN="native", OS_MODEL_NAME="opus").items():
            os.environ.setdefault(name, value)
        from model_adapter import check
        return check()

    def trade(self, action):
        """An exchange that fails is reported and tried again later. Nothing else stops."""
        try:
            return getattr(self.exchange, action)()
        except (Refused, OSError, ValueError, KeyError) as reason:
            self.say(f"exchange {action}: {reason}")
            try:
                self.exchange.status(problem=titles.readable(reason))
            except OSError:
                pass
            return None

    def update(self, key, **fields):
        def change(ctx):
            row = ctx.get(titles.KIND, key)
            return ctx.save(titles.KIND, key, dict(row, **fields), row["revision"])
        return self.write(change)

    def start(self, row):
        """The text is written in its own process, so that a stop or a fault leaves this one alive."""
        child = sp.Popen([sys.executable, "-IB", str(BIN / "title_acquisition.py"), row["title"], "--home", str(self.home)], cwd=BIN.parent, text=True,
                         stdout=sp.PIPE, stderr=sp.STDOUT, env={k: v for k, v in os.environ.items() if k != "OS_KNOWLEDGE_KEY"} | {"OS_PRIVATE_HOME": str(self.home)})
        os.set_blocking(child.stdout.fileno(), False)
        text = ""
        try:
            while child.poll() is None:
                time.sleep(5)
                text += child.stdout.read() or ""
                self.pulse()
                if self.write(lambda ctx: ctx.get(titles.KIND, row["id"])).get("stop"):
                    return dict(stopped=True)
        finally:
            # No writer goes on, and spends, once nobody follows it.
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=30)
                except sp.TimeoutExpired:
                    child.kill()
                    child.wait()
        text += child.stdout.read() or ""
        lines = [line for line in text.splitlines() if line.strip()]
        done = next((line for line in lines if line.startswith("ACQUIRED ")), None)
        if done:
            return json.loads(done.removeprefix("ACQUIRED "))
        raise Refused((lines or ["no answer"])[-1].split(": ", 1)[-1])

    def step(self):
        """One look: exchange when it is time, then at most one title."""
        now = self.clock()
        if self.exchange.remote and now - self.received >= RECEIVE:
            self.trade("receive")
            self.received = now
        row = self.write(titles.due)
        if row is None or now - self.probed >= PROBE:
            if now - self.probed >= PROBE:
                self.model, self.probed = self.probe(), now
        self.pulse()
        if row is None:
            if self.exchange.remote and self.exchange.due():
                self.trade("send")
            return False
        if row.get("stop"):
            self.update(row["id"], status="stopped", reason="Stopped by request")
            return True
        if not self.model["available"]:
            return False  # The row waits, and the page says why.
        if row["status"] == "queued" and self.exchange.remote:
            self.trade("receive")
            self.received = now
        row = self.update(row["id"], status="running", started=int(now))
        self.say(f"acquires {row['title']}")
        try:
            done = self.acquire(row)
            if done.get("stopped"):
                self.update(row["id"], status="stopped", reason="Stopped by request")
            else:
                self.update(row["id"], status="delivered", article=done["article"], seconds=done["seconds"], tokens=done["tokens"], reason="")
        except (Refused, OSError, ValueError, KeyError) as reason:
            # A quota reached or a lost login is not an answer on the title. Its text is kept and it waits.
            self.model, self.probed = self.probe(), self.clock()
            if self.model["available"]:
                self.update(row["id"], status="refused", reason=titles.readable(reason))
            else:
                self.update(row["id"], status="queued", reason="")
                self.pulse()
                return False
        # The end of a batch sends what it produced.
        if self.exchange.remote and (self.write(titles.due) is None or self.exchange.due()):
            self.trade("send")
        self.pulse()
        return True


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--home", type=Path, default=os.environ.get("OS_PRIVATE_HOME"))
    parser.add_argument("--once", action="store_true", help="One look, for a host timer")
    args = parser.parse_args()
    if not args.home:
        parser.error("set --home or OS_PRIVATE_HOME to the instance directory")
    os.umask(0o077)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    service = Service(args.home)
    while True:
        try:
            busy = service.step()
        except (Refused, OSError, ValueError) as reason:
            service.say(f"waits: {reason}")
            busy = False
        if args.once:
            return
        if not busy:
            time.sleep(PULSE)


if __name__ == "__main__":
    main()

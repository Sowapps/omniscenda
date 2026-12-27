"""Have OS write the planned subjects that are named, several at a time.

python3 -IB scripts/dev/acquire.py --titles "Biologie" "Eau" [--tokens 10000000]
python3 -IB scripts/dev/acquire.py --status | --stop | --resume [--tokens N] | --forget
OS writes, reviews and publishes each one through revise.py. A refused subject is noted with its reason, tried once
more at the end and never holds the others. A cut leaves everything in place: --resume goes on, with another volume
when --tokens gives one. --forget gives up the subjects that are left. A full window of a
client is waited for. The only quota limit is OS_MODEL_STOP_PERCENT, read by the model adapter when the operator sets it.
Two settings belong to the operator. OS_ACQUIRE_NEXT=1 lets --next N [--group water] choose the next missing subjects: without
it OS never chooses a subject. OS_ACQUIRE_CODEX=N gives N places to Codex at most: without it Claude works alone.
"""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess as sp
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from planned import Programme

HOME = ROOT / "local/state/acquire"
CLIENTS = {"claude": {}, "codex": dict(OS_MODEL_PROVIDER="codex", OS_MODEL_NAME="gpt-6.2-sol")}
RUN = 1800      # Seconds before a subject that never ends gives its place back.
PAUSE = 300     # Seconds between two looks at a full window.
UNKNOWN = 250_000  # Tokens counted when a run did not report its volume.
GRACE = 15      # Seconds left to a run to end by itself once interrupted.


class Chain:
    def __init__(self, say=print):
        HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path, self.guard, self.say = HOME / "state.json", threading.Lock(), say
        self.state = json.loads(self.path.read_text()) if self.path.exists() else dict(queue=[], done={}, spent={}, tokens=0)
        self.running, self.wake = set(), threading.Event()  # Set when the chain is interrupted.

    def save(self):
        pending = self.path.with_suffix(".pending")
        pending.write_text(json.dumps(self.state, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(pending, self.path)

    def note(self, text):
        line = time.strftime("%H:%M ") + text
        with (HOME / "journal.txt").open("a", encoding="utf-8") as out:
            out.write(line + "\n")
        self.say(line, flush=True)

    def full(self, client):
        """A window is full. A reading that fails never holds the work."""
        try:
            done = sp.run([sys.executable, "-IB", str(ROOT / "scripts/dev/agents/quota.py"), client, "checkpoint"], capture_output=True, text=True, timeout=60)
            return max(w["used_percent"] for w in json.loads(done.stdout)["windows"]) >= 100
        except (ValueError, KeyError, TypeError, OSError, sp.SubprocessError):
            return False

    def stopped(self):
        return self.wake.is_set() or (HOME / "STOP").exists()

    @staticmethod
    def signal(work, number):
        try:
            os.killpg(work.pid, number)
        except ProcessLookupError:
            pass  # Every program of this run has ended.

    def left(self):
        return self.state["queue"] + [t for t, r in self.state["done"].items() if not r["delivered"] and r["tries"] < 2]

    def free(self):
        with self.guard:
            return [t for t in self.left() if t not in self.running]

    def take(self):
        with self.guard:
            spent = sum(self.state["spent"].values())
            free = [t for t in self.left() if t not in self.running]
            if self.stopped() or not free or (self.state["tokens"] and spent >= self.state["tokens"]):
                return None
            self.running.add(free[0])
            return free[0]

    def work(self, client):
        waiting = False
        while not self.stopped() and self.free():
            if self.full(client):
                if not waiting:
                    self.note(f"{client} waits for the renewal of its window")
                waiting = True
                self.wake.wait(PAUSE)
                continue
            waiting = False
            title = self.take()
            if title is None:
                return
            if self.settle(client, title, *self.run(client, title)):
                self.wake.wait(PAUSE)

    @staticmethod
    def journals(title):
        """The start of the name of every journal of this subject. Its digest tells C from C++."""
        return re.sub(r"[^a-z0-9]+", "-", title.casefold()).strip("-")[:60] + "-" + hashlib.sha256(title.encode()).hexdigest()[:8]

    def volume(self, title):
        """The whole volume of a subject, as its runs reported it. A run that outlived its chain has its own journal."""
        found = [int(n.replace(",", "")) for path in (HOME / "runs").glob(self.journals(title) + "-*.txt")
                 for n in re.findall(r"^Tokens ([\d,]+)", path.read_text(encoding="utf-8", errors="replace"), re.M)]
        return max(found, default=0)

    def run(self, client, title):
        # Each run has its own journal, so that none speaks for another.
        (HOME / "runs").mkdir(mode=0o700, exist_ok=True)
        log = HOME / "runs" / f"{self.journals(title)}-{time.time_ns()}.txt"
        with log.open("x", encoding="utf-8") as out:
            work = sp.Popen([sys.executable, "-IB", str(ROOT / "scripts/dev/revise.py"), title, "--new"], stdout=out, stderr=sp.STDOUT,
                            env=os.environ | CLIENTS[client], start_new_session=True)
            limit, told = time.monotonic() + RUN, None
            while True:
                try:
                    code = work.wait(timeout=0.5)
                    break
                except sp.TimeoutExpired:
                    now = time.monotonic()
                    if told is None and (self.wake.is_set() or now > limit):
                        told = now  # Every program of the run can close its model client.
                        self.signal(work, signal.SIGINT)
                    elif told and now - told > GRACE:
                        self.signal(work, signal.SIGKILL)
            self.signal(work, signal.SIGKILL)  # A program that ignored the interruption does not outlive its run.
        text = log.read_text(encoding="utf-8", errors="replace")
        # The edition can reach main while the time limit falls.
        return 0 if re.search(r"^DELIVERED ", text, re.M) else code or (124 if told else 0), text

    def settle(self, client, title, code, text):
        """Record one outcome. True asks to wait: an earlier run of the same subject is still at work."""
        reason = (re.findall(r"^NOT DELIVERED .*", text, re.M) or ["the run ended without a result"])[-1] if code else ""
        # After a kill, the run of the former chain can still be writing or have just published.
        busy = "already being revised" in reason
        published = "this subject is already published as" in reason
        if published:
            code, reason = 0, "Published by an earlier run."
        cut = bool(code) and not busy and not self.wake.is_set() and self.full(client)
        with self.guard:
            self.running.discard(title)
            # Never less than before. A run that reported nothing counts for a usual volume, unless another one is still at work.
            before, known = self.state["spent"].get(title, 0), self.volume(title)
            counted = busy or re.search(r"^Tokens ", text, re.M) or (published and known)
            self.state["spent"][title] = max(before, known) if counted or known > before else before + UNKNOWN
            self.save()
            if cut or busy or (code and self.wake.is_set()):
                self.note(f"put back, {title}: " + (f"the window of {client} is full" if cut else "an earlier run is at work" if busy else "interrupted"))
                return busy
            tries = self.state["done"].get(title, {}).get("tries", 0) + 1
            if title in self.state["queue"]:
                self.state["queue"].remove(title)
            self.state["done"][title] = dict(delivered=not code, client=client, tries=tries, reason=reason[:500])
            self.save()
            self.note(f"{'delivered' if not code else 'refused'} {title}, {client}. {reason[:240]} {len(self.state['queue'])} left".replace("  ", " "))


def status(chain):
    done, spent = chain.state["done"], sum(chain.state["spent"].values())
    refused = {t: r["reason"] for t, r in done.items() if not r["delivered"]}
    lines = [f"Delivered {len(done) - len(refused)}, refused {len(refused)}, left {len(chain.left())}, tokens {spent:,}"]
    if chain.left() and chain.state["tokens"] and spent >= chain.state["tokens"]:
        lines.append(f"The volume granted, {chain.state['tokens']:,}, is reached. Go on with --resume --tokens N, or --forget.")
    return "\n".join(lines + [f"Refused {title}: {reason}" for title, reason in refused.items()])


def retired():
    """The operator ordered that knowledges come from the process of OS alone. See the exchange chapter."""
    sys.exit("OS acquires knowledges itself. Ask for the title at /admin/knowledges, or with knowledge:acquire. Nothing was started.")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--next", type=int, help="Choose this many missing subjects. Refused unless OS_ACQUIRE_NEXT is 1")
    action.add_argument("--titles", nargs="+", help="Take these planned subjects")
    action.add_argument("--resume", action="store_true", help="Go on with the subjects already chosen")
    action.add_argument("--forget", action="store_true", help="Give up the subjects that are left. Their private studies stay")
    action.add_argument("--status", action="store_true")
    action.add_argument("--stop", action="store_true", help="End after the subjects at work")
    parser.add_argument("--group", help="Only the groups of subjects.tsv that start so, such as water or health.anatomy")
    parser.add_argument("--tokens", type=int, help="Start no other subject once this volume is reached, 0 for none")
    parser.add_argument("--claude", type=int, default=3)
    parser.add_argument("--codex", type=int, help="Places of Codex, never more than OS_ACQUIRE_CODEX, which is their default number")
    args = parser.parse_args()
    if not (args.status or args.stop or args.forget):
        retired()
    granted = os.environ.get("OS_ACQUIRE_CODEX", "")
    granted = int(granted) if re.fullmatch(r"[0-9]{1,2}", granted) else 0
    args.codex = granted if args.codex is None else args.codex
    if args.codex > granted:
        parser.error(f"The operator grants {granted} places to Codex. OS_ACQUIRE_CODEX sets them")
    if min(1 if args.next is None else args.next, args.claude + 1, args.codex + 1, args.claude + args.codex, (args.tokens or 0) + 1) < 1:
        parser.error("Give positive numbers")
    if args.next is not None and os.environ.get("OS_ACQUIRE_NEXT") != "1":
        parser.error("OS writes only the subjects that are named. Use --titles, or let the operator set OS_ACQUIRE_NEXT=1")
    os.umask(0o077)
    chain = Chain()
    if args.status or args.stop:
        if args.stop:
            (HOME / "STOP").touch()
        print(status(chain))
        return
    with (HOME / "run.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit("Another chain is at work. Ask --status or --stop.")
        (HOME / "STOP").unlink(missing_ok=True)
        if args.forget:
            chain.state = dict(queue=[], done={t: r for t, r in chain.state["done"].items() if r["delivered"]}, spent=chain.state["spent"], tokens=0)
            chain.save()
            print(status(chain))
            return
        if args.resume and args.tokens is not None:
            chain.state["tokens"] = args.tokens
            chain.save()
        if not args.resume:
            programme = Programme(ROOT)
            if chain.left():
                sys.exit(f"{len(chain.left())} subjects are still chosen. Use --resume or --forget first.")
            rows = programme.missing(args.group)[:args.next] if args.titles is None else [programme.find(t) or sys.exit(f"Not a planned subject: {t}") for t in args.titles]
            twins = [r["subject_fr"] for r in rows if programme.twin(r)]
            if twins or not rows:
                sys.exit("Already published: " + ", ".join(twins) if twins else "No planned subject is missing here.")
            chain.state = dict(queue=list(dict.fromkeys(r["subject_fr"] for r in rows)), done={}, spent={}, tokens=args.tokens or 0)
            chain.save()
        chain.note(f"{len(chain.left())} subjects to take, first " + ", ".join(chain.left()[:4]))
        threads = [threading.Thread(target=chain.work, args=(client,)) for client, places in (("claude", args.claude), ("codex", args.codex)) for _ in range(places)]
        def interrupted(*_):
            raise KeyboardInterrupt
        signal.signal(signal.SIGTERM, interrupted)
        try:
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        except KeyboardInterrupt:
            # The lock is freed only once no run of this chain is left.
            signal.signal(signal.SIGINT, signal.SIG_IGN)
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
            chain.wake.set()
            for thread in threads:
                if thread.ident:
                    thread.join()
            chain.note("interrupted")
        print(status(chain))
    if any(not r["delivered"] for r in chain.state["done"].values()) or chain.state["queue"]:
        sys.exit(1)


if __name__ == "__main__":
    main()

"""Write one knowledge from its title: OS drafts, reviews and validates until the text is accepted or a limit stops it.

The forge command and the acquisitions launched from the application use this same code.
"""
from contextlib import contextmanager
import ctypes
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess as sp
import sys
import tempfile
import threading
import time

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
DELIVERY = 120  # Separate post-acceptance budget for checks, layout and delivery.
MANDATE, EXTENSION = 900, 6 * 3600  # Renew a mandate that ends within a run, for as long as a new one lasts.
BUSY = 30       # Seconds before a new try on a busy host. Nothing is paid yet.
ROUNDS = 40     # Technical ceiling of the ledger. Time and tokens are the real limits.
RETRY = {"correction-required", "review-pending", "validation-pending", "incomplete-inspection", "incomplete-findings"}
REASONS = {"time-limit": "time limit reached", "token-limit": "token limit reached",
           "no-progress": "the author returned the same text again", "validation-refused": "the validator refused the text"}
CLIENT = ("OS_MODEL_PROVIDER", "OS_MODEL_NAME")
DEFAULTS = dict(OS_MODEL_PROVIDER="claude", OS_MODEL_LOGIN="native", OS_MODEL_NAME="opus")


CHECKS = ("title selection", "homonym comparison", "subject verification", "illustration review", "discovery")


def interrupted_check(reason):
    """Only recognize explicit, bounded check labels from the worker."""
    name, separator, code = reason.partition(" interrupted: ")
    if separator and name in CHECKS:
        from v1_study_diagnostics import failure_code
        return name, failure_code(code)
    return None, None


class Stop(Exception):
    """A clear reason not to deliver. The published edition stays in place."""


def need(condition, reason):
    if not condition:
        raise Stop(reason)


def private(path, value):
    """Replace one owner-only record after flushing it."""
    pending = path.with_suffix(".pending")
    with open(os.open(pending, os.O_CREAT | os.O_WRONLY | os.O_TRUNC | os.O_NOFOLLOW, 0o600), "w") as out:
        json.dump(value, out)
        out.flush()
        os.fsync(out.fileno())
    os.replace(pending, path)


@contextmanager
def lock(path, busy=None):
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "a") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | (fcntl.LOCK_NB if busy else 0))
        except BlockingIOError:
            raise Stop(busy) from None
        yield


OURS = set()    # Commands that this process follows. Each one is closed on its own.
LAUNCH = threading.Lock()  # Held while a command starts, and while what another one left behind is looked for.


def adopt():
    """What a killed command leaves behind comes back to this process instead of leaving its sight (PR_SET_CHILD_SUBREAPER)."""
    ctypes.CDLL(None, use_errno=True).prctl(36, 1, 0, 0, 0)


def born(pid):
    """Start of a process, in ticks since the start of the host."""
    try:
        return int(Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[19])
    except (OSError, IndexError):
        return None


def children(pid):
    found = {}
    for path in Path("/proc").glob("[0-9]*/stat"):
        try:
            fields = path.read_text().rpartition(")")[2].split()
        except OSError:
            continue
        if int(fields[1]) == pid:
            found[int(path.parent.name)] = fields[19]
    return found


def descendants(pid):
    """Every process started below this one, with its start time, so that a number used again is never taken for it."""
    parents, starts = {}, {}
    for path in Path("/proc").glob("[0-9]*/stat"):
        try:
            fields = path.read_text().rpartition(")")[2].split()
        except OSError:
            continue
        parents.setdefault(int(fields[1]), []).append(int(path.parent.name))
        starts[int(path.parent.name)] = fields[19]
    found, waiting = {}, [pid]
    while waiting:
        for child in parents.get(waiting.pop(), []):
            if child not in found:
                found[child] = starts[child]
                waiting.append(child)
    return found


def end(process, grace):
    """Let a command close its own work, then make sure that nothing it started goes on, and spends, without it."""
    known, since = descendants(process.pid), born(process.pid)
    if process.poll() is None:
        process.terminate()
    limit = time.monotonic() + grace
    while process.poll() is None and time.monotonic() < limit:
        known |= descendants(process.pid)
        time.sleep(0.1)
    if process.poll() is None:
        process.kill()
    process.wait()
    # Those whose parent died first were adopted here. Nothing older than the command is touched, nor another command that is followed.
    with LAUNCH:
        for pid, start in children(os.getpid()).items():
            if since is not None and int(start) >= since and pid not in OURS:
                known |= {pid: start} | descendants(pid)
    for pid, started in known.items():
        try:
            if Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[19] == started:
                os.kill(pid, signal.SIGKILL)
                os.waitpid(pid, 0)
        except (OSError, IndexError):
            pass  # Already closed, or closed by its own parent.


def complete(study):
    """Published, with both opinions recorded. A cut between the two is finished by OS, which asks nothing more to the model."""
    return study["phase"] == "published" and study.get("editorial", {}).get("status") == "completed"


class StudyRun:
    """One study of one subject, in its own private instance. `place` holds these instances, `folder` the state of the run."""

    def __init__(self, article, started, folder, place, say=print):
        self.article, self.started, self.say, self.place = article, started, say, Path(place)
        self.subject = article["id"]  # Private study identity. A first article receives another one at delivery.
        self.folder = Path(folder)
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = self.folder / "state.json"
        self.state = json.loads(self.path.read_bytes()) if self.path.exists() else dict(homes=[], delivered=None)

    def group(self):
        return self.article.get("group") or ""

    def lost(self):
        """Statements of earlier editions to bring back, frozen before the study starts."""
        recover = self.article.get("recover")
        if recover:
            path = self.folder / "recover.json"
            private(path, recover)
            return path
        return None

    def save(self, **fields):
        self.state.update(fields)
        private(self.path, self.state)

    def progress(self, text):
        self.say(f"{int(time.time() - self.started) // 60:02}:{int(time.time() - self.started) % 60:02} {text}", flush=True)

    def study(self, home):
        from v1_investigation import read_private, study_path
        path = study_path(home, "general", dict(id=self.subject, revision=self.article["revision"]))
        return read_private(path) if path.exists() else None

    def turns(self):
        """Every recorded turn, including replaced ones and earlier interrupted instances."""
        for home in self.state["homes"]:
            study = self.study(Path(home)) if Path(home).exists() else None
            if study:
                ledger = study.get("editorial", {})
                yield from study["turns"]
                for bucket in ("steps", "retired"):
                    for step in ledger.get(bucket, []):
                        yield from step["turns"]

    def usage(self):
        from v1_editorial import volume
        turns = list(self.turns())
        rows = [t.get("usage", {}) for t in turns]
        total = sum(r.get("total_tokens") or 0 for r in rows)
        return dict(tokens=total, fresh=total - sum(r.get("cached_input_tokens") or 0 for r in rows),
                    unmeasured=sum(not r.get("total_tokens") for r in rows), counted=sum(map(volume, turns)))

    def home(self):
        """Resume the last instance, unless its first draft was interrupted or its mandate cannot be renewed."""
        from v1_agent_research import recoverable_draft
        from v1_investigation import read_private
        if self.state["homes"]:
            last = Path(self.state["homes"][-1])
            study = self.study(last) if last.exists() else None
            # OS itself goes back to the last complete text when only its repair was interrupted.
            kept = study and any(s.get("rejection") == "selection" for s in study.get("editorial", {}).get("retired", []))
            checkpoint = study and (not study["turns"] or study["turns"][0]["status"] != "done") and recoverable_draft(study)
            lost = study and study["turns"] and study["turns"][0]["status"] != "done" and not (kept or checkpoint)
            if study and study["phase"] == "reconcile":
                # Only OS can attest a failed job without effects. A possible
                # publication must never trigger another draft or delivery.
                self.same_client(last)
                result = self.investigate(last, "reconcile")
                need(not result.returncode, "publication receipt unresolved")
                study = self.study(last)
                need(study and study["phase"] == "held" and study.get("reconciled"),
                     "publication receipt unresolved")
                lost = False
            if not lost:
                written = bool(study and (study["turns"] or kept or checkpoint))
                if study and study["phase"] == "published" or self.current_mandate(last, written):
                    self.same_client(last)
                    return last
                need(not written, "study mandate renewal required")
        name = f'revise-{self.article["id"].rpartition("-")[2][:12]}-r{self.article["revision"]}-{len(self.state["homes"]) + 1}'
        home = self.place / name
        self.save(homes=[*self.state["homes"], str(home)], clients=self.state.get("clients", {}) | {str(home): {name: os.environ.get(name) for name in CLIENT}})
        return home

    def same_client(self, home):
        """OS freezes the client of a study and refuses to publish it with another one. Go on with the client that began it."""
        began = self.state.get("clients", {}).get(str(home))
        if began is None or began == {name: os.environ.get(name) for name in CLIENT}:
            return
        for name, value in began.items():
            os.environ.pop(name, None)
            if value is not None:
                os.environ[name] = value
        self.progress(f'goes on with {began[CLIENT[0]] or "codex"}, which began this text')

    def current_mandate(self, home, written):
        """An expired mandate does not cost a text already written. The same command extends it for the same subject and limits."""
        from v1_investigation import private_json, read_private
        marker = home / "commission.json"
        if not marker.exists():
            return True
        record, folder = read_private(marker), home / "renewals"
        done = sorted(folder.glob("resume-*.json"), key=lambda path: int(path.stem.rpartition("-")[2])) if folder.exists() else []
        expires = read_private(done[-1])["expires"] if done else record["expires"]
        now, fresh = int(time.time()), False
        if expires < now + MANDATE:
            if not written:
                return False
            folder.mkdir(mode=0o700, exist_ok=True)
            fresh = True
            done.append(folder / f"resume-{len(done) + 1}.json")
            private_json(done[-1], dict(home=str(home), commission=record["commission"], approvedAt=now, previousExpires=expires, expires=now + EXTENSION))
        if done:
            # OS checks the original mandate and its settled work, and answers a repeated renewal with its receipt.
            renewed = self.investigate(home, "renew", "--authorization", done[-1].stem)
            if renewed.returncode:
                if fresh:
                    done[-1].unlink()
                self.progress("mandate not renewed: " + renewed.stderr.strip()[-200:])
                return False
        return True

    def investigate(self, home, action, *extra):
        command = [sys.executable, "-IB", str(BIN / "investigate.py"), action, "--home", str(home), "--id", self.subject,
                   "--revision", str(self.article["revision"]), "--title=" + self.article["title"], "--budget", "1", *extra]
        adopt()
        with tempfile.TemporaryFile(mode="w+") as output:
            process = sp.Popen(command, cwd=BIN.parent, text=True, stdout=output, stderr=sp.PIPE)
            errors = []
            try:
                with process.stderr:
                    for line in process.stderr:
                        if line.startswith("ALLOWANCE "):
                            self.warn(json.loads(line.removeprefix("ALLOWANCE ")))
                        else:
                            errors.append(line)
                process.wait()
                output.seek(0)
                out, err = output.read(), "".join(errors)
            except BaseException:
                end(process, 20)
                raise
        return sp.CompletedProcess(command, process.returncode, out, err)

    def warn(self, warning):
        stage = warning["stage"]
        if "tokens" in warning:
            tokens = warning["tokens"]
            unit = " per role" if tokens["roles"] > 1 else ""
            self.progress(f'{stage}: {tokens["remaining"]:,} tokens left, estimated {tokens["estimated"]:,}{unit}')
        if "time" in warning:
            self.progress(f'{stage}: {warning["time"]["remaining"]} seconds left in this run')

    def edit(self, minutes, tokens):
        """OS writes, reviews and validates until both opinions agree or a limit stops it."""
        home = self.home()
        study = self.study(home) if home.exists() else None
        if study and study["phase"] == "published" and not complete(study):
            result = self.investigate(home, "agent", "--editorial-budget", str(ROUNDS),
                                      *(["--review-original"] if self.article["revision"] else []))
            study = self.study(home)
            need(not result.returncode and study and complete(study), "publication receipt unresolved")
        # A study already begun keeps exactly what it was asked.
        lost = None if study and study["turns"] and "recover" not in study else self.lost()
        if not study or not complete(study):
            deadline = int(self.started + minutes * 60)
            self.progress("preparing")
            for _ in range(3):
                need(time.time() < deadline, "time limit reached before preparation")
                prepared = self.investigate(home, "prepare")
                if "host is too busy" not in prepared.stderr:
                    break
                self.progress("the host is busy, trying again")
                time.sleep(min(BUSY, max(0, deadline - time.time())))
            need(not prepared.returncode, "preparation refused: " + prepared.stderr.strip()[-300:])
            if lost:
                # The application never reads the operator workspace. The study receives its own copy.
                private(home / "recover.json", json.loads(lost.read_bytes()))
                lost = home / "recover.json"
            if self.article.get("outline"):
                private(home / "outline.json", self.article["outline"])
            if len(self.state["homes"]) > 1 and not (home / "interrupted-leads.json").exists():
                previous = self.study(Path(self.state["homes"][-2]))
                if previous and previous.get("turns") and previous["turns"][0]["status"] in ("failed", "running"):
                    addresses = list(dict.fromkeys(action["address"] for action in previous.get("agentActions", [])
                                      if action.get("ok") and action.get("segments")
                                      and str(action.get("address", "")).startswith("https://")
                                      and len(action["address"]) <= 1024))
                    if addresses:
                        private(home / "interrupted-leads.json", dict(target=previous["target"], addresses=addresses[:10]))
            before, stalled = None, 0
            while True:
                from v1_editorial import volume
                spent = self.usage()
                # Interrupted instances of the same revision use the same allowance.
                allowance = tokens - (spent["counted"] - sum(map(volume, self.current(home))))
                need(allowance > 0, "token limit reached")
                self.progress(f'OS at work, {spent["tokens"]:,} tokens so far')
                done = self.investigate(home, "agent", *(["--review-original"] if self.article["revision"] else []), "--editorial-budget", str(ROUNDS),
                                        *(["--dossier", self.article["dossier"]] if "dossier" in self.article else
                                          ["--clinical"] if self.clinical() else []), *(["--recover", str(lost)] if lost else []),
                                        *(["--completion-reason=" + self.article["reason"]] if self.article.get("reason") else []),
                                        *(["--meaning=" + self.article["meaning"]] if self.article.get("meaning") else []),
                                        *(["--cover=" + self.article["cover"]] if self.article.get("cover") else []),
                                        *(["--outline"] if self.article.get("outline") else []),
                                        "--deadline", str(deadline), "--tokens", str(allowance), "--replace-attempt", "any")
                study = self.study(home)
                need(study, "OS refused to start: " + done.stderr.strip()[-300:])
                if complete(study):
                    break
                if "within the allowance: " in done.stderr:
                    raise Stop(REASONS.get(done.stderr.strip().rpartition(" ")[2].strip("."), "allowance reached"))
                reason = study.get("editorial", {}).get("reason")
                need(time.time() < deadline, "time limit reached")
                need(reason not in REASONS, REASONS.get(reason))
                failure = next((t.get("failure") for t in reversed(list(self.current(home))) if t["status"] == "failed"), None)
                if study["turns"] and study["turns"][0]["status"] == "failed":
                    raise Stop(f"the first draft was interrupted ({failure or 'unclassified'}). Inspect the receipt before resuming")
                seen = (reason, len(list(self.current(home))))
                stalled = stalled + 1 if seen == before else 0
                before = seen
                need(study["turns"] or not done.returncode, "OS refused to start: " + done.stderr.strip()[-300:])
                need(study["turns"] and study["turns"][0]["status"] == "done",
                     "the first draft was interrupted" + (f" ({failure})" if failure else "") + ". Run the same command again")
                need(stalled < 2 and (reason in RETRY or done.returncode),
                     f"OS stopped: {reason or done.stderr.strip()[-300:] or failure}")
        need(study["editorial"]["status"] == "completed", "both opinions are not recorded")
        self.progress("accepted")
        return home, study

    def current(self, home):
        study = self.study(home)
        if not study:
            return []
        ledger = study.get("editorial", {})
        return study["turns"] + [t for b in ("steps", "retired") for s in ledger.get(b, []) for t in s["turns"]]

    def clinical(self):
        return bool(self.article.get("clinical")) or self.group().startswith("medecine/")

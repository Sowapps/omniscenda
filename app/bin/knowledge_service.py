"""Two separate processes beside the site: `exchange` sends and receives knowledges, `write` acquires the scheduled titles
and follows the questions asked in plain words.

python3 -IB bin/knowledge_service.py exchange|write|both [--home INSTANCE] [--once]
Only the first holds the GitHub key, only the second holds the login of the model. The web pages only write what is asked.
A failure here never reaches a reader. `both` is for an instance without a key to protect, such as a rehearsal.
"""
import argparse
import atexit
import contextlib
from contextlib import closing, contextmanager
import fcntl
import json
import os
from pathlib import Path
import secrets
import signal
import sqlite3
import subprocess as sp
import sys
import tempfile
import threading
import time

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
from knowledge_exchange import Exchange, Later, Refused, write  # noqa: E402
from study_run import DEFAULTS, adopt, end  # noqa: E402
from v1_core import Context, Problem, connect  # noqa: E402
import activity  # noqa: E402
import host_room  # noqa: E402
import admissions  # noqa: E402
import title_campaign  # noqa: E402
import exchange_control  # noqa: E402
import study_run  # noqa: E402
import v1_questions as questions  # noqa: E402
import v1_titles as titles  # noqa: E402
from v1_subjects import CHECKED, Choose  # noqa: E402

PULSE = 30        # Seconds between two looks at the schedule.
FINAL_SEND = 40   # Allow a full sending within the performance contract.
CLOSE = 60        # Shared wait for writers, including transactions already in progress.
SHUTDOWN = 85     # Reserve five seconds of the forge command for reporting and exit.
RECEIVE = 3600    # Seconds between two receptions.
FRESH = 600       # A reception this recent is enough before a title.
PATIENCE = 60     # Seconds a title waits for the reception it asked.
PROBE = 900       # Seconds between two checks of the model client, which starts no turn.
BUSY = 120        # Seconds to try again when the store is locked by the site.
SETTLE = 60       # Seconds that a new writing needs before the host shows what it costs.
LINKING = 900     # Seconds between two looks for links when nothing new was delivered.
TIDY_AFTER = 40   # Deliveries after which the links and the topics no longer wait for an empty queue.
TIDY_TIME = 7200  # Seconds after which a single delivery is enough for that.
LONGEST = 3600    # Most seconds between two tries of a delivery that meets a fault of the host.
ACTOR = {"id": "knowledge-service", "kind": "service"}
FAULTS = (Refused, Problem, OSError, ValueError, KeyError, sqlite3.Error)


class Service:
    def __init__(self, home, *, exchange=None, acquire=None, probe=None, clock=time.time, room=host_room.refusal, link=None, survey=None, reader=None):
        self.home, self.clock = Path(home), clock
        self.exchange = exchange or Exchange(home, say=self.say)
        self.acquire = acquire or self.start
        self.probe = probe or self.check
        self.room, self.link, self.survey = room, link or self.start_links, survey or self.start_survey
        self.reader, self.asking = reader or self.read, None  # One question at a time, beside the writings.
        self.surveyed = (None, 0)  # The edition whose subjects are all checked, and when it was looked at.
        self.probed = self.launched = 0
        self.linked = (None, 0)    # The edition whose links are all judged, and when it was looked at.
        self.delivered, self.tidied, self.tidy = 0, self.clock(), set()  # What still has to be put in order before the next writing.
        self.working, self.closing, self.lock = {}, threading.Event(), threading.RLock()
        self.last_pulse = None
        self.writer_limit = int(os.environ.get("OS_WRITER_LIMIT", 0))
        if self.writer_limit < 0:
            raise ValueError("Invalid writer limit")
        self.holder = secrets.token_hex(8)
        self.positions = {}
        self.pause_marker = None
        self.admission_problem = False
        self.model = dict(available=False, blockers=["not checked yet"])

    @staticmethod
    def say(text):
        print(time.strftime("%H:%M:%S"), text, flush=True)

    @contextmanager
    def alone(self, role):
        """One process for each role. A second one leaves at once."""
        with contextlib.ExitStack() as locks:
            for name in ("write", "exchange") if role == "both" else (role,):
                lock = locks.enter_context(open(self.home / f"knowledge-{name}.lock", "a"))
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    raise SystemExit(f"Another {name} process is running.") from None
            yield locks

    # The store of the application

    def store(self, change, *, readonly=False):
        """One short transaction. The site can hold the store for a moment, which is never a fault."""
        limit = time.monotonic() + BUSY
        while True:
            try:
                with closing(connect(self.home, readonly=True) if readonly else connect(self.home)) as db:
                    db.execute("BEGIN" if readonly else "BEGIN IMMEDIATE")
                    try:
                        result = change(Context(db, self.home, ACTOR, "service", "general", int(self.clock())))
                        db.rollback() if readonly else db.commit()
                        return result
                    except BaseException:
                        db.rollback()
                        raise
            except sqlite3.OperationalError:
                if self.closing.is_set() or time.monotonic() > limit:
                    raise
                time.sleep(0.5)

    def next(self):
        """The next title to take. Those already at work here are not cut ones."""
        return self.store(lambda ctx: titles.due(ctx, self.working.keys()), readonly=True)

    def claim(self, key):
        """Take one title, unless its stop came first or another process holds it."""
        def change(ctx):
            row = ctx.get(titles.KIND, key)
            if row["status"] not in titles.OPEN:
                return None
            if row.get("stop"):
                ctx.save(titles.KIND, key, dict(row, status="stopped", reason="Stopped by request"), row["revision"])
                return None
            duplicate = titles.duplicate_reason(row)
            if duplicate and row["status"] in ("queued", "running"):
                ctx.save(titles.KIND, key, dict(row, status="refused", holder=None, reason=duplicate), row["revision"])
                return None
            return ctx.save(titles.KIND, key, dict(row, status="running", holder=self.holder, started=ctx.now), row["revision"])
        return self.store(change)

    def close(self, key, **fields):
        """Write the end of a title that this process still holds."""
        def change(ctx):
            row = ctx.get(titles.KIND, key)
            if row["status"] == "running" and row.get("holder") == self.holder:
                ctx.save(titles.KIND, key, dict(row, holder=None, **fields), row["revision"])
        self.store(change)

    def pulse(self):
        """A sign of life is one small file, replaced each time. The store keeps history and must not grow with it."""
        with self.lock:
            self.sign()

    def sign(self, publication=None):
        state = self.exchange.status()
        shown = {key: state.get(key) for key in ("received", "sent", "waiting", "problem", "knowledges")}
        shown |= dict(aside=len(state.get("aside") or {}), conflicts=len(state.get("conflicts") or []))
        if state.get("sendProblem"):
            shown["problem"] = state["sendProblem"]
        if publication:
            shown["publication"] = publication
        row = dict(seen=int(self.clock()), stopped=bool(publication), pid=os.getpid(), service=self.holder,
                   campaignVersion=1, model=self.model["available"],
                   blockers=self.model.get("blockers", []), writing=len(self.working), exchange=shown,
                   windows=self.model.get("windows"), measured=int(self.probed) or None)
        if exchange_control.configured(self.home):
            row["instance"] = exchange_control.binding(self.home)["instance"]
        path = self.home / titles.SIGN
        # The service owns this file under its exclusive lock. Never skip a changed or final receipt.
        payload = json.dumps({key:value for key, value in row.items() if key != "seen"}, sort_keys=True)
        if self.last_pulse and not publication:
            seen, previous = self.last_pulse
            if 0 <= row["seen"] - seen < 10 and payload == previous and path.is_file():
                return
        write(path, json.dumps(row).encode())
        self.last_pulse = row["seen"], payload

    # The exchange, with the key

    def exchange_enabled(self):
        return bool(self.exchange.remote) and os.environ.get("OS_KNOWLEDGE_EXCHANGE") != "off"

    def trade(self, action, *, manual=False):
        """An exchange that fails is reported and tried again later. Nothing else stops."""
        monitored = exchange_control.configured(self.home)
        if monitored:
            self.exchange_signal(action)
        else:
            self.exchange.observer = None
        try:
            if not manual and not exchange_control.automatic(self):
                return None
            if action == "receive" and monitored and not manual and self.exchange.status().get("historical"):
                return self.exchange.receive(resumed=True)
            return getattr(self.exchange, action)()
        except FAULTS as reason:
            self.exchange_problem(action, reason)
            return None
        finally:
            if monitored:
                self.exchange_signal()

    def exchange_problem(self, action, reason):
        self.say(f"exchange {action}: {reason}")
        try:
            problem = titles.readable(reason)
            self.exchange.status(problem=problem, lastErrorAt=int(self.clock()),
                                 **({"sendProblem": problem} if action == "send" else {}))
        except (OSError, ValueError):
            pass

    def finish_batch(self, *, stop_by=None):
        """Only the exchange owner, under its role lock. Never consult or resume the title queue."""
        if not self.exchange_enabled():
            return "exchange disabled"
        if not exchange_control.automatic(self):
            return "exchange paused"
        self.exchange.deadline = time.monotonic() + FINAL_SEND
        if stop_by is not None:
            self.exchange.deadline = min(self.exchange.deadline, stop_by)
        try:
            pending = self.exchange.outstanding()
            if pending:
                self.exchange.status(pushed=int(self.clock()))
                if self.trade("send") is None or self.exchange.outstanding():
                    return "publication unconfirmed, retry pending"
            state = self.exchange.status()
            if state.get("conflicts"):
                return "publication conflict, both versions kept"
            if state.get("sendProblem"):
                return "publication unconfirmed, check exchange status"
            if pending and not self.exchange.push_acknowledged:
                return "remote up to date, no new push acknowledged"
            return "publication confirmed" if pending else "nothing to send"
        except FAULTS as reason:
            self.exchange_problem("send", reason)
            return "publication unconfirmed, retry pending"
        finally:
            self.exchange.deadline = None

    def step_exchange(self):
        """Receive every hour or when a title asks for it. Send a full batch, an old one, or the last of a series."""
        self.exchange_signal()
        if exchange_control.configured(self.home) and exchange_control.process(self):
            self.exchange_signal()
            return False
        if not self.exchange_enabled() or not exchange_control.automatic(self):
            return False
        state, now = self.exchange.status(), self.clock()
        tried = state.get("tried") or 0
        if now - tried >= RECEIVE or (state.get("wanted") or 0) > tried or state.get("historical"):
            self.exchange.status(tried=int(now) + 1)
            self.trade("receive")
        waiting = len(self.exchange.waiting())
        # After a failed sending, the next one waits for its turn instead of insisting at each look.
        stale = self.exchange.stale()
        if (waiting or stale) and now - (state.get("pushed") or 0) >= PATIENCE and (waiting and self.exchange.due() or self.next() is None):
            self.exchange.status(pushed=int(now))
            self.trade("send")
        return False

    def exchange_signal(self, busy=None):
        if not exchange_control.configured(self.home):
            return
        from knowledge_exchange import REMOTE
        state = self.exchange.status()
        now = int(self.clock())
        exchange = self.exchange
        remote = exchange.tip(REMOTE) if (exchange.repository / "HEAD").exists() else None
        source = exchange.source()
        instance = exchange_control.installation(self.home, exchange)["instance"]
        if busy:
            exchange.observer = instance
        def here(name):
            return state.get(name) if source and state.get(name + "AtSource") == [instance, source] else None
        payload = dict(seen=now, instance=instance,
                       received=here("received"), sent=here("sent"), sending=here("sending"),
                       sentCommit=state.get("sentCommit") if here("sent") else None,
                       observed=here("observed"),
                       observedCommit=state.get("observedCommit") if here("observed") else None,
                       receivedFrom=source if here("received") else None, sentTo=source if here("sent") else None,
                       busy=busy, automatic=exchange_control.automatic(self), source=source,
                       problem=bool(here("problem") or here("sendProblem")),
                       commit=state.get("commit"), remote=remote if here("received") else None, edition=state.get("edition"),
                       waiting=state.get("waiting"), conflicts=len(state.get("conflicts") or []),
                       failed=here("lastErrorAt"), stopped=not self.exchange_enabled())
        write(self.home / "exchange-health.json", json.dumps(payload).encode())

    # The writing, with the login of the model

    @staticmethod
    def check():
        for name, value in DEFAULTS.items():
            os.environ.setdefault(name, value)
        from model_adapter import check
        return check()

    def refresh(self):
        """Ask the exchange for the last knowledges, so that a title published elsewhere is not written again. Never wait long."""
        if not self.exchange_enabled() or self.clock() - (self.exchange.status().get("received") or 0) < FRESH:
            return
        if not exchange_control.automatic(self):
            return
        asked = int(self.clock()) + 1
        self.exchange.status(wanted=max(asked, (self.exchange.status().get("tried") or 0) + 1))
        for _ in range(PATIENCE):
            if (self.exchange.status().get("received") or 0) >= asked - 1:
                return
            time.sleep(1)

    def start(self, row):
        """The text is written in its own process, so that a stop or a fault leaves this one alive."""
        def stopped():
            return self.store(lambda ctx: ctx.get(titles.KIND, row["id"]), readonly=True).get("stop")

        if stopped():
            return dict(stopped=True)
        adopt()
        with tempfile.TemporaryFile("w+") as log, contextlib.ExitStack() as files:
            hidden = ("OS_KNOWLEDGE_KEY", "OS_KNOWLEDGE_REMOTE")
            asked = ["--complete", "--request", row["id"], "--target", row["target"]] if row.get("complete") else ["--meaning=" + row["meaning"]] if row.get("meaning") else []
            if row.get("priorChoices") and not asked:
                options = files.enter_context(tempfile.TemporaryFile("w+"))
                json.dump(row["priorChoices"], options)
                options.seek(0)
                asked.append("--reconsider")
                input_file = {"stdin":options}
            else:
                input_file = {}
            asked += ["--cover=" + row["cover"]] if row.get("cover") else []
            command = ["title_acquisition.py", "--home", str(self.home), *asked, "--", row["title"]]
            if row.get("move"):
                command = ["knowledge_subjects.py", "--home", str(self.home), "--move", row["target"], "--revision", str(row["edition"]),
                           *(f"--{name}={row['move'][name]}" for name in ("title", "group", "meaning"))]
            child = self.launch([sys.executable, "-IB", str(BIN / command[0]), *command[1:]], cwd=BIN.parent,
                             **input_file,
                             stdout=log, stderr=sp.STDOUT, env={k: v for k, v in os.environ.items() if k not in hidden} | {"OS_PRIVATE_HOME": str(self.home)})
            self.follow(child, stopped)
            if stopped() and child.returncode:
                return dict(stopped=True)
            if self.closing.is_set():
                raise Later("the service is closing")
            log.seek(0)
            lines = [line for line in log.read().splitlines() if line.strip()]
        done = next((line for line in lines if line.startswith("ACQUIRED ")), None)
        if done:
            return json.loads(done.removeprefix("ACQUIRED "))
        last = (lines or ["no answer"])[-1]
        if last.startswith("CHOOSE "):
            raise Choose(json.loads(last.removeprefix("CHOOSE ")))
        # Only an explicit answer refuses a title. A writer that was killed or that failed goes on later from what it kept, within the same allowance.
        name = row["move"]["title"] if row.get("move") else row["title"]
        for marker, fault in (("NOT ACQUIRED", Refused), ("LATER", Later)):
            prefix = f"{marker} {name}: "
            if last.startswith(prefix):
                raise fault(last[len(prefix):])
        raise Later(f"the writer was cut, code {child.returncode}")

    @staticmethod
    def launch(command, **options):
        """Start a command that no other end can take for its own."""
        with study_run.LAUNCH:
            child = sp.Popen(command, **options)
            study_run.OURS.add(child.pid)
        return child

    def follow(self, child, stopped=lambda: False):
        """Wait for one command. Nothing that it started goes on, and spends, once nobody follows it."""
        try:
            while child.poll() is None and not stopped() and not self.closing.is_set():
                time.sleep(5)
                self.pulse()
        finally:
            end(child, 40)  # Still followed while it closes its own work, so that no other end cuts it.
            study_run.OURS.discard(child.pid)

    def start_links(self):
        """The links are judged in their own process too. What is not judged now waits for the next look."""
        return self.apart("knowledge_links.py", "LINKS ")

    def start_survey(self):
        return self.apart("knowledge_subjects.py", "SUBJECTS ")

    def read(self, asked):
        """The roles of the model read the question in their own process. Its words stay in a private file, never in a command."""
        folder = self.home.parent / "studies" / ("question-" + asked["row"]["id"])
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        study_run.private(folder / "asked.json", asked)
        return self.apart("knowledge_questions.py", "QUESTION ", "--folder", str(folder))

    def step_question(self, apart=True):
        """Follow one question: its first reading, or its answer once its writings have ended."""
        if self.asking and self.asking.is_alive():
            return False
        row = self.store(questions.due, readonly=True)
        if row is None:
            return False
        if self.clock() - self.probed >= PROBE:
            self.model, self.probed = self.probe(), self.clock()
        if not self.model["available"] or self.room(0, self.model.get("windows")):
            return False
        asked = self.store(lambda ctx: questions.claim(ctx, row["id"], self.holder))
        if asked is None:
            return True
        self.say(f"reads the question {row['id']}")
        if not apart:
            self.reply(asked)
            return True
        self.asking = threading.Thread(target=self.reply, args=(asked,), name=row["id"])
        self.asking.start()
        return False

    def reply(self, asked):
        key = asked["row"]["id"]
        try:
            found = self.reader(asked)
            self.store(lambda ctx: questions.settle(ctx, key, dict(found), self.holder))
        except FAULTS as reason:
            if self.closing.is_set():
                return  # Its record says that it was being read. The next start goes on from the replies already paid.
            self.say(f"question {key} waits: {reason}")
            self.model, self.probed = self.probe(), self.clock()
            text, counted = str(reason), self.model["available"]
            self.store(lambda ctx: questions.failed(ctx, key, text, self.holder, counted))

    def apart(self, program, mark, *more):
        with tempfile.TemporaryFile("w+") as log:
            adopt()
            child = self.launch([sys.executable, "-IB", str(BIN / program), "--home", str(self.home), *more], cwd=BIN.parent, stdout=log, stderr=sp.STDOUT,
                             env={k: v for k, v in os.environ.items() if k not in ("OS_KNOWLEDGE_KEY", "OS_KNOWLEDGE_REMOTE")})
            self.follow(child)
            log.seek(0)
            last = ([line for line in log.read().splitlines() if line.strip()] or ["no answer"])[-1]
        if not last.startswith(mark):
            raise Later(f"{program}: {last}")
        return json.loads(last.removeprefix(mark))

    def tidying(self):
        """Links and topics need a moment without any writing. A long queue leaves none, so the next titles wait for it once in a while."""
        now = self.clock()
        if not self.tidy and self.delivered and (self.delivered >= TIDY_AFTER or now - self.tidied >= TIDY_TIME):
            self.tidy = {"links", "subjects"}
            self.linked, self.surveyed = (None, 0), (None, 0)
            self.say(f"puts {self.delivered} knowledges in order before the next title")
        return bool(self.tidy) and self.model["available"]  # Without the model nothing can be put in order, and only a title asks for it again.

    def ordered(self, part):
        """One part is done, or cannot be done now. Either way the titles go on: it is tried again with the next ones."""
        if part in self.tidy:
            self.tidy.discard(part)
            if not self.tidy:
                self.delivered, self.tidied = 0, self.clock()

    def edition_held(self):
        state = self.exchange.status()
        return bool(state.get("historical") or state.get("switching"))

    def step_survey(self):
        """Check once that each published text treats the subject of its title. A doubt becomes a question on the page of the requests."""
        if self.edition_held():
            return False
        edition, now = self.exchange.current().name, self.clock()
        if self.working or not self.model["available"] or self.surveyed[0] == edition or now - self.surveyed[1] < (LINKING if self.surveyed[0] is None else 0):
            return False
        self.surveyed = (None, now)
        try:
            found = self.survey()
            for row in found["doubts"]:
                self.store(lambda ctx, row=row: titles.doubt(ctx, row))
            path = self.home / CHECKED
            # The questions are kept first. A cut in between asks again and never loses a doubt.
            write(path, json.dumps((json.loads(path.read_bytes()) if path.exists() else {}) | found["seen"]).encode())
            places = found.get("places") or dict(asked=0, tokens=0, left=0, moved=[])
        except FAULTS as reason:
            self.say(f"subjects wait: {reason}")
            self.ordered("subjects")
            return False
        self.say(f"subjects: {found['asked']} questions, {found['tokens']} tokens, {len(found['doubts'])} doubts, {found['left']} left")
        if places["asked"]:
            self.say(f"topics: {places['asked']} questions, {places['tokens']} tokens, {len(places['moved'])} knowledges moved, {places['left']} left")
        left = found["left"] or places["left"]
        self.surveyed = (self.exchange.current().name if not left else None, now if not left else 0)
        if not left:
            self.ordered("subjects")
        return bool(left)

    def step_link(self):
        """After the deliveries, never before them: a text is readable without its links."""
        if self.edition_held():
            return False
        edition, now = self.exchange.current().name, self.clock()
        if self.working or not self.model["available"] or self.linked[0] == edition or now - self.linked[1] < (LINKING if self.linked[0] is None else 0):
            return False
        self.linked = (None, now)
        try:
            done = self.link()
            self.say(f"links: {done}")
        except FAULTS as reason:
            self.say(f"links wait: {reason}")
            self.ordered("links")
            return False
        self.linked = (self.exchange.current().name if not done["left"] else None, now if not done["left"] else 0)
        if not done["left"]:
            self.ordered("links")
        return bool(done["left"])

    def refuse(self, row, reason):
        """A quota reached or a lost login is not an answer on the title. Its text is kept and it waits."""
        self.model, self.probed = self.probe(), self.clock()
        # A stopped client or an exhausted allowance is not an editorial decision.
        message = str(reason)
        from study_run import interrupted_check
        check, _ = interrupted_check(message)
        interrupted = bool(check) or message.startswith(("token limit reached", "time limit reached", "the first draft was interrupted",
                                           "OS refused to start", "preparation refused", "OS stopped:",
                                           "publication receipt unresolved", "study mandate renewal required"))
        # A provider refusal before drafting can wait for renewal. Losing the provider
        # after another interruption is not authorization to replace submitted work.
        waiting = (not self.model["available"] and not titles.published_receipt(message)
                   and (check or not interrupted))
        if waiting:
            self.close(row["id"], status="queued", reason=titles.readable(reason), begun=True)
        else:
            self.close(row["id"], status="interrupted" if interrupted else "refused", reason=titles.readable(reason))
        self.pulse()
        return self.model["available"]

    def step_write(self):
        """One title from its launch to its end, for an instance followed by hand and for the tests."""
        row = self.take()
        return row if isinstance(row, bool) else self.write(row)

    def step_once(self):
        """The same for a timer of the host, which meets a saturated host as well."""
        return False if self.room(0, self.model.get("windows")) else self.step_write()

    def step_writes(self):
        """Take one more title when the host can carry it. Each one is followed apart, so that a long text holds no other."""
        for key, thread in list(self.working.items()):
            if not thread.is_alive():
                del self.working[key]
                self.positions.pop(key, None)
        self.pulse()
        now = self.clock()
        event = dict(service=self.holder, at=int(now), limit=self.writer_limit, primary="error",
                     constraints=[], eligible=None, future=None)
        try:
            return self.admit(now, event)
        finally:
            size = self.writer_limit or len(self.working) + 1
            free = "cadence" if event["primary"] == "started" else event["primary"]
            event["slots"] = [free] * size
            event["positions"] = dict(self.positions)
            for index in self.positions.values():
                event["slots"][index] = "working"
            try:
                admissions.append(self.home, event)
                self.admission_problem = False
            except (OSError, ValueError):
                if not self.admission_problem:
                    self.say("Admission observations unavailable")
                self.admission_problem = True

    def admit(self, now, event):
        self.refresh_model(now)
        if self.pause_marker is None:
            return self.admit_ready(now, event)
        # A stop waits for a dispatch already in progress. Never wait here
        # for a controller which may itself be waiting for our shutdown.
        with admissions.control(self.pause_marker.parent, wait=False) as acquired:
            if not acquired or os.path.lexists(self.pause_marker):
                reason = "stopping" if os.path.lexists(self.pause_marker) else "maintenance"
                event["primary"] = reason
                event["constraints"].append(reason)
                return False
            return self.admit_ready(now, event)

    def admit_ready(self, now, event):
        count = len(self.working)
        windows = self.model.get("windows")
        reasons = event["constraints"]
        if self.writer_limit and count >= self.writer_limit:
            reasons.append("parallelism")
        if self.tidying():
            reasons.append("maintenance")
        if count and activity.busy(self.home, now):
            reasons.append("interactive")
        if self.room is host_room.refusal:
            conditions, event["host"] = host_room.assess(count, windows)
            reasons.extend(conditions)
        elif self.room(count, windows):
            reasons.append("host")
        event["settle"] = host_room.spacing(event.get("host"), PULSE, SETTLE)
        if count and now - self.launched < event["settle"]:
            reasons.insert(0,"cadence")
        event["fixedWait"] = max(0, int(SETTLE - (now-self.launched))) if count else 0
        if self.edition_held():
            reasons.append("edition")
        def inspect(ctx):
            return titles.waiting(ctx, self.working), bool(title_campaign.current(ctx))
        (first, ready, future, revisions), campaign = self.store(inspect, readonly=True)
        if campaign and not self.closing.is_set() and not reasons and self.model["available"]:
            def refill(ctx):
                if self.closing.is_set():
                    return "stopping"
                return title_campaign.advance(ctx,self.writer_limit or 1,windows,ready,count)
            try:
                event["supply"] = self.store(refill)
            except Problem as error:
                event["supply"] = "refill-error"
                self.say(f"Campaign refill deferred: {titles.readable(error)}")
            else:
                if event["supply"] == "supplied-wave":
                    (first, ready, future, revisions), campaign = self.store(inspect, readonly=True)
        elif campaign:
            event["supply"] = "deferred"
        event.update(eligible=ready, future=future, queue=revisions)
        if self.closing.is_set():
            reasons.insert(0, "stopping")
        elif first is None:
            if future or not campaign:
                reasons.insert(0, "scheduled" if future else "empty")
            elif not reasons:
                reasons.append("provider" if not self.model["available"] else event["supply"])
        if reasons:
            event["primary"] = reasons[0]
            # Keep the client and scheduler health pulse fresh on an idle instance.
            if reasons == ["empty"] or reasons == ["scheduled"]:
                self.take(selected=(first,))
            return False
        row = self.take(selected=(first,))
        if isinstance(row, bool):
            event["primary"] = "claim-changed" if row else ("edition" if self.edition_held() else "provider")
            return row
        self.launched = self.clock()
        thread = threading.Thread(target=self.write, args=(row,), name=row["id"])
        self.positions[row["id"]] = next(i for i in range(count + 1) if i not in self.positions.values())
        self.working[row["id"]] = thread
        thread.start()
        revisions.pop(row["id"])
        event.update(primary="started", at=int(self.launched), eligible=ready-1)
        self.say(f"{len(self.working)} at work")
        return False

    def close_all(self):
        """Every text at work is cut where it stands and goes on at the next start."""
        self.closing.set()
        until = time.monotonic() + CLOSE
        threads = [*self.working.values(), *([self.asking] if self.asking else [])]
        for thread in threads:
            if thread.is_alive():
                thread.join(max(0, until - time.monotonic()))
        if any(thread.is_alive() for thread in threads):
            return False
        self.working.clear()
        return True

    def shutdown(self, role, locks):
        signal.signal(signal.SIGTERM, lambda *_: None)
        stop_by = time.monotonic() + SHUTDOWN
        if not self.close_all():
            # Python waits for non-daemon threads before atexit. Do not admit a second
            # writer while a late transaction finishes, or publish a partial batch.
            result = "closure delayed, publication deferred until restart"
            held = locks.pop_all()
            if role == "both":
                held.callback(self.sign, publication=result)
                held.callback(self.working.clear)
            atexit.register(held.close)
            self.say(result)
            return
        if role != "write":
            result = self.finish_batch(stop_by=stop_by)
            self.say(result)
            if role == "both":
                self.sign(publication=result)

    def refresh_model(self, now):
        windows = self.model.get("windows") or {}
        if now - self.probed >= PROBE or any(w.get("renews", float("inf")) <= now for w in windows.values()):
            self.model, self.probed = self.probe(), now

    def take(self, *, selected=None):
        """The next title, marked as taken here. True asks for another look, False for a rest. A cut one comes first, because its text is already paid."""
        if self.edition_held():
            return False
        now = self.clock()
        successful = False
        try:
            self.refresh_model(now)
            self.pulse()
            row = self.next() if selected is None else selected[0]
            successful = True
        finally:
            if exchange_control.configured(self.home):
                write(self.home / "scheduler-health.json",
                      json.dumps(dict(seen=int(self.clock()), read=successful,
                                      instance=exchange_control.binding(self.home)["instance"])).encode())
        if row is None or not self.model["available"] and not row.get("stop"):
            return False  # The row waits, and the page says why.
        self.refresh()
        row = self.claim(row["id"])
        if row is None:
            return True
        return row

    def write(self, row):
        self.say(f"acquires {row['title']}")
        try:
            done = self.acquire(row)
        except Choose as question:
            self.close(row["id"], status="choice", choices=question.choices, reason="")
            self.pulse()
            return True
        except FAULTS as reason:
            if isinstance(reason, Refused) and not isinstance(reason, Later):
                return self.refuse(row, reason)
            # A busy folder or a full disk is never an answer on the title. What is written is kept, costs nothing more and leaves later by itself.
            if self.closing.is_set():
                self.close(row["id"], status="queued", begun=True)  # A stop of the service is no fault. Its paid text is the first of the next start.
                return True
            tries = row.get("tries", 0)
            self.close(row["id"], status="queued", at=int(self.clock()) + min(BUSY * 2 ** min(tries, 10), LONGEST), tries=tries + 1, begun=True, reason=titles.readable(reason))
            return True
        if done.get("stopped"):
            self.close(row["id"], status="stopped", reason="Stopped by request")
        else:
            self.close(row["id"], status="delivered", article=done["article"], seconds=done["seconds"], tokens=done["tokens"], reason="", stop=False)
            with self.lock:
                self.delivered += 1
        self.pulse()
        return True


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("role", choices=("exchange", "write", "both"))
    parser.add_argument("--home", type=Path, default=os.environ.get("OS_PRIVATE_HOME"))
    parser.add_argument("--once", action="store_true", help="One look, for a host timer")
    parser.add_argument("--confirm-start", action="store_true",
                        help="After taking the locks, require a start byte on stdin from the launcher")
    parser.add_argument("--pause-marker", type=Path,
                        help="After confirmation and pipe closure, start only if this stop marker is absent")
    args = parser.parse_args()
    if not args.home:
        parser.error("set --home or OS_PRIVATE_HOME to the instance directory")
    os.umask(0o077)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    service = Service(args.home)
    service.pause_marker = args.pause_marker
    with service.alone(args.role) as locks, contextlib.ExitStack() as last:
        # EOF means that the controller disappeared before confirming both roles.
        # Do not touch the queue or exchange, even during exit.
        if args.confirm_start and sys.stdin.buffer.read(2) != b"1":
            return
        if args.pause_marker is not None and os.path.lexists(args.pause_marker):
            return
        if args.once:
            last.callback(service.close_all)
        else:
            last.callback(service.shutdown, args.role, locks)
            if args.role != "write":
                service.say(service.finish_batch())
        steps = [service.step_exchange] if args.role == "exchange" else [(lambda: service.step_question(apart=False)) if args.once else service.step_question,
                                                                          service.step_once if args.once else service.step_writes, service.step_link, service.step_survey]
        steps += [service.step_exchange] if args.role == "both" else []
        while True:
            busy = False
            for step in steps:
                try:
                    busy = step() or busy
                except FAULTS as reason:
                    service.say(f"{getattr(step, '__name__', 'step')} waits: {reason}")
            if args.once:
                return
            if not busy:
                time.sleep(PULSE)


if __name__ == "__main__":
    main()

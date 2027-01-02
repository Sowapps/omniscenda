"""Acquire by title from any instance: schedule shared by the project, one service, no model, no network."""
from contextlib import closing
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "bin"))
import catalogue_tree as tree
import knowledge_exchange as exchange
import knowledge_service
import knowledge_subjects
import title_acquisition
import v1_subjects
import v1_titles
from study_run import Stop
from v1_api import fingerprint, run
from v1_core import Problem, connect

FOUNDER, SUPERVISOR, READER = "33" * 32, "44" * 32, "55" * 32


def edition(identity, title, template, revision=1, lead=None):
    """A valid public knowledge, made from a real one."""
    article = json.loads(json.dumps(template["article"]))
    article.update(id=identity, slug=identity, title=title, revision=revision, relations=[])
    article.pop("variants", None)
    article["variants"] = {}
    if lead:
        article["lead"] = lead
    return dict(template, article=article, versions=[], history=[dict(id=identity, revision=revision, op="publish", at="2026-12-27T08:00:00+00:00")])


def model(topic=1, health="no", forms=(), same=(), treats=True, tokens=0, asked=None, second="yes"):
    """Answers for one title: a single meaning, then whether published ones treat it, then whether the text does."""
    def invoke(prompt, schema, *rest, usage=None, **options):
        data = json.loads(prompt)
        if asked is not None:
            asked.append(data)
        if "guide" in data:
            return dict(answers=dict.fromkeys(data["guide"], "À examiner."), topics=[])
        if "expected" in data:
            return dict(subject="Un autre sujet.", treats=treats)
        if "meaning" in data and "rows" in data:
            return dict(same=list(same))
        if "reason" in schema["properties"] and "health" in schema["properties"]:
            return dict(health=second, reason="Une raison.")
        if "meanings" not in schema["properties"]:
            raise RuntimeError("no layout today")
        usage.update(total_tokens=tokens)
        number = topic if isinstance(topic, int) else next((t["number"] for t in data.get("topics", []) if t["topic"] == topic), 1)
        return dict(chosen=1, meanings=[dict(meaning="Le sujet demandé, dans son domaine.", qualifier="notion", forms=list(forms), health=health, topic=number)])
    return invoke


class Titles(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(prefix="os-titles-")
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.home = self.root / "instance"
        (self.home / "keys").mkdir(parents=True, mode=0o700)
        self.home.chmod(0o700)
        key = self.home / "keys/founder.key"
        key.write_text(FOUNDER)
        key.chmod(0o600)
        with closing(connect(self.home)):
            pass
        self.count, self.state = 0, dict(knowledges=3)
        for name, key, actions in (("supervisor", SUPERVISOR, ["K01", "K02", "K03", "K04"]), ("reader", READER, ["K01"])):
            row = self.call("O03", FOUNDER, kind="agent", supervisor=True, identityRef=name, fingerprint=fingerprint(key))
            self.call("O07", FOUNDER, principal=row["id"], actions=actions, ceiling=10, expires=int(time.time()) + 3600)

    def call(self, op, key, **data):
        self.count += 1
        path = {name: data[name] for name in ("id",) if name in data and op in ("K03", "K04")}
        return run(dict(op=op, key=key, home=str(self.home), body=json.dumps(data), path=path, public=False, cli=True, token=f"test-{self.count}"))

    def service(self, **options):
        trade = unittest.mock.Mock(remote="", folder=self.root / "knowledge", origin="production")
        trade.stale.return_value = False
        trade.status.side_effect = lambda **fields: self.state.update(fields) or dict(self.state)
        options.setdefault("probe", lambda: dict(available=True, blockers=[]))
        made = knowledge_service.Service(self.home, exchange=trade, **options)
        made.say = lambda text: None
        return made

    def test_everyone_with_the_right_drives_the_same_schedule(self):
        asked = self.call("K02", FOUNDER, title="Photosynthèse", at=int(time.time()) + 3600)["items"][0]
        seen = self.call("K01", SUPERVISOR)["items"]
        self.assertEqual([(row["title"], row["owner"]) for row in seen], [("Photosynthèse", "founder")])
        with self.assertRaises(Problem):
            self.call("K03", READER, id=asked["id"], revision=asked["revision"])
        with self.assertRaises(Problem):
            self.call("K02", READER, title="Levure")
        self.assertEqual(self.call("K03", SUPERVISOR, id=asked["id"], revision=asked["revision"])["status"], "stopped")

    def test_refuses_what_cannot_be_a_request(self):
        for data in ({}, dict(titles=[]), dict(title=" "), dict(title="x" * 201), dict(titles=["Levure", "levure"]), dict(title="Levure", at=1),
                     dict(titles=[f"Titre {n}" for n in range(25)])):
            with self.subTest(data=data), self.assertRaises(Problem):
                self.call("K02", FOUNDER, **data)
        self.call("K02", FOUNDER, title="Levure")
        with self.assertRaisesRegex(Problem, "Already waiting"):
            self.call("K02", SUPERVISOR, title="LEVURE")

    def test_completion_requires_an_explicit_request_for_one_published_title(self):
        marks = self.call("K01", READER)["toComplete"]
        self.assertIn("XML", {mark["title"] for mark in marks})
        self.assertEqual(self.call("K01", FOUNDER)["items"], [])
        for data, reason in ((dict(title="xml"), "already published as « XML ».*can be completed"),
                             (dict(title="XML", complete=False), "already published as « XML ».*can be completed"),
                             (dict(title="A missing title", complete=True), "No readable published knowledge"),
                             (dict(titles=["XML", "Autre titre"], complete=True), "one title to complete"),
                             (dict(title="Autre titre", titles=["XML"], complete=True), "one title to complete"),
                             (dict(title="XML", complete="true"), "Invalid input field type")):
            with self.subTest(data=data), self.assertRaisesRegex(Problem, reason):
                self.call("K02", FOUNDER, **data)
        self.assertEqual(self.call("K01", FOUNDER)["items"], [])
        with self.assertRaises(Problem):
            self.call("K02", READER, title="XML", complete=True)
        row = self.call("K02", SUPERVISOR, title=" xml ", complete=True)["items"][0]
        self.assertEqual((row["title"], row["complete"], row["status"]), ("XML", True, "queued"))
        self.assertEqual(self.call("K01", READER)["items"], [row])
        service = self.service()
        running = service.claim(row["id"])
        with patch.object(knowledge_service.sp, "Popen", side_effect=OSError("test")) as popen, self.assertRaises(OSError):
            service.start(running)
        identity = next(mark["id"] for mark in marks if mark["title"] == "XML")
        self.assertEqual(popen.call_args.args[0][-7:], ["--complete", "--request", row["id"], "--target", identity, "--", "XML"])

    def test_an_ambiguous_or_unreadable_title_never_queues_completion(self):
        rows = {key: dict(id=key, revision=1, lang="fr", title="Même titre", published=True, allowed=True, policy=dict(read=True, revoked=False)) for key in ("a", "b")}
        catalogue = exchange.Catalogue(exchange.RELEASE)
        catalogue.listed, catalogue.decoded = dict.fromkeys(rows, ""), lambda name: dict(article=rows[name])
        with patch.object(v1_titles, "catalogue", return_value=catalogue):
            with self.assertRaisesRegex(Problem, "Several readable published knowledges"):
                self.call("K02", FOUNDER, title="Même titre", complete=True)
            catalogue.withdrawn = {"a": True}
            rows["b"]["policy"]["read"] = False
            with self.assertRaisesRegex(Problem, "No readable published knowledge"):
                self.call("K02", FOUNDER, title="Même titre", complete=True)

    def test_uncertain_publication_never_starts_another_draft(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        run = title_acquisition.StudyRun(dict(id="title-x", revision=0, title="X"), 0,
                                         self.root / "study", self.root)
        run.save(homes=[str(self.home)])
        state = dict(phase="reconcile", turns=[dict(status="done")])
        with patch.object(run, "study", return_value=state), patch.object(run, "investigate") as check:
            check.return_value = SimpleNamespace(returncode=1)
            with self.assertRaisesRegex(title_acquisition.Stop, "publication receipt unresolved"):
                run.edit(15, 1500000)
            check.assert_called_once_with(self.home, "reconcile")
            self.assertEqual(run.state["homes"], [str(self.home)])
            check.return_value = SimpleNamespace(returncode=0)
            check_state = dict(state, phase="held", reconciled=dict(requests=1))
            with patch.object(run, "study", side_effect=[state, check_state]):
                self.assertEqual(run.home(), self.home)
            self.assertEqual(run.state["homes"], [str(self.home)])

    def test_interruption_is_visible_and_never_redispatched_as_an_opinion(self):
        def acquire(row):
            raise exchange.Refused("the first draft was interrupted (codex_timeout)")
        self.call("K02", FOUNDER, title="Sablier")
        service = self.service(acquire=acquire)
        service.step_write()
        self.assertFalse(service.step_write())
        receipt = self.call("K01", FOUNDER)["items"][0]
        self.assertEqual(receipt["status"], "interrupted")
        self.assertIn("codex_timeout", receipt["reason"])
        self.assertLessEqual(receipt["started"], receipt["updated"])

    def test_service_acquires_when_the_time_has_come(self):
        clock = [time.time()]
        self.call("K02", FOUNDER, titles=["Levure", "Enzyme"])
        self.call("K02", FOUNDER, title="Plus tard", at=int(clock[0]) + 3000)
        done = []

        def acquire(row):
            done.append(row["title"])
            if row["title"] == "Enzyme":
                raise exchange.Refused("the validator refused the text in /srv/data/private/study")
            return dict(article="article-" + "a" * 24, seconds=420, tokens=400000)

        service = self.service(acquire=acquire, clock=lambda: clock[0])
        while service.step_write():
            pass
        self.assertEqual(sorted(done), ["Enzyme", "Levure"])
        rows = {row["title"]: row for row in self.call("K01", FOUNDER)["items"]}
        self.assertEqual({t: r["status"] for t, r in rows.items()}, {"Levure": "delivered", "Enzyme": "refused", "Plus tard": "queued"})
        self.assertNotIn("/srv", rows["Enzyme"]["reason"])
        clock[0] += 3001
        self.assertTrue(service.step_write())
        self.assertEqual(done[-1], "Plus tard")

    def test_without_the_model_nothing_starts_and_the_page_says_so(self):
        self.call("K02", FOUNDER, title="Levure")
        self.assertFalse(self.call("K01", FOUNDER)["service"]["running"])
        service = self.service(acquire=lambda row: self.fail("started"), probe=lambda: dict(available=False, blockers=["claude_native_login_required"]))
        self.assertFalse(service.step_write())
        data = self.call("K01", FOUNDER)
        self.assertEqual((data["service"]["running"], data["service"]["model"], data["items"][0]["status"]), (True, False, "queued"))

    def test_a_cut_run_comes_first_again(self):
        self.call("K02", FOUNDER, titles=["Levure", "Enzyme"])

        def cut(row):
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            self.service(acquire=cut).step_write()
        started = next(row["title"] for row in self.call("K01", FOUNDER)["items"] if row["status"] == "running")
        again = []
        self.service(acquire=lambda row: again.append(row["title"]) or dict(article="a", seconds=1, tokens=1)).step_write()
        self.assertEqual(again, [started])

    def test_a_stop_asked_before_a_restart_is_not_forgotten(self):
        self.call("K02", FOUNDER, title="Levure")

        def cut(row):
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            self.service(acquire=cut).step_write()
        row = self.call("K01", FOUNDER)["items"][0]
        self.call("K03", FOUNDER, id=row["id"], revision=row["revision"])
        self.service(acquire=lambda row: self.fail("started again")).step_write()
        self.assertEqual(self.call("K01", FOUNDER)["items"][0]["status"], "stopped")

    def test_published_title_with_colon_is_not_retried_on_model_outage(self):
        title = "Énergie : géothermie"
        self.call("K02", FOUNDER, title=title)
        answers = [dict(available=True, blockers=[]), dict(available=False, blockers=["outage"])]
        end = "import sys; sys.exit(" + repr(f"NOT ACQUIRED {title}: " + v1_titles.already("Et après…")) + ")"
        popen = sp.Popen
        with patch.object(knowledge_service.sp, "Popen", lambda command, **options: popen([sys.executable, "-c", end], **options)):
            self.service(probe=lambda: answers.pop(0)).step_write()
        item = self.call("K01", FOUNDER)["items"][0]
        self.assertEqual(item["status"], "refused")
        self.assertEqual(item["reason"], v1_titles.already("Et après…"))
        from acquisition_report import explain
        self.assertEqual(explain(item, {}, 0)["next"], "check-catalogue")

    def test_legacy_foreign_duplicate_is_closed_before_launch(self):
        item = self.call("K02", FOUNDER, title="Falaise")["items"][0]
        service = self.service(acquire=lambda row: self.fail("duplicate launched"))
        service.claim(item["id"])
        service.close(item["id"], status="queued", reason=v1_titles.OTHER_EDITION, begun=True)
        from acquisition_report import explain
        queued = self.call("K01", FOUNDER)["items"][0]
        self.assertEqual(explain(queued, {}, 0)["next"], "check-catalogue")
        service.step_write()
        self.assertEqual(self.call("K01", FOUNDER)["items"][0]["status"], "refused")

    def test_legacy_cut_duplicate_with_colon_is_closed_before_launch(self):
        item = self.call("K02", FOUNDER, title="Énergie : géothermie")["items"][0]
        service = self.service(acquire=lambda row: self.fail("duplicate launched"))
        service.claim(item["id"])
        reason = "géothermie: " + v1_titles.already("Géothermie")
        service.close(item["id"], status="running", reason=reason, begun=True)
        from acquisition_report import explain
        cut = self.call("K01", FOUNDER)["items"][0]
        self.assertEqual(explain(cut, {}, 0)["existing"], "Géothermie")
        self.assertIsNone(v1_titles.duplicate_reason(dict(cut, title="Énergie : autre")))
        service.step_write()
        self.assertEqual(self.call("K01", FOUNDER)["items"][0]["status"], "refused")

    def test_active_requests_keep_creation_order_across_statuses(self):
        rows = [(1, dict(status="running")), (2, dict(status="choice")), (3, dict(status="queued"))]
        class Store:
            def scan(self, kind, status):
                return (pair for pair in rows if pair[1]["status"] == status)
        self.assertEqual(list(v1_titles.active(Store())), [row for _, row in rows])

    def test_quota_during_a_draft_does_not_authorize_replacement(self):
        self.call("K02", FOUNDER, title="Levure")
        answers = [dict(available=True, blockers=[]), dict(available=False, blockers=["claude_limits_reached"])]

        def acquire(row):
            raise exchange.Refused("the first draft was interrupted (rate limit)")

        self.assertFalse(self.service(acquire=acquire, probe=lambda: answers.pop(0)).step_write())
        item = self.call("K01", FOUNDER)["items"][0]
        self.assertEqual(item["status"], "interrupted")
        from acquisition_report import explain
        self.assertEqual(explain(item, {}, 0)["cause"], "rate-limit")

    def test_a_sign_of_life_adds_nothing_to_the_store(self):
        def size():
            with closing(connect(self.home, readonly=True)) as db:
                return [db.execute(f"SELECT count(*) FROM {name}").fetchone()[0] for name in ("records", "history", "audit")]

        service = self.service()
        service.step_write()
        before = size()
        for _ in range(20):
            service.pulse()
        self.assertEqual(size(), before)

    def test_no_writer_goes_on_after_the_service(self):
        import study_run
        children = []
        real = sp.Popen

        def slow(command, **options):
            children.append(real([sys.executable, "-c", "import time; time.sleep(60)"], **options))
            return children[-1]

        service = self.service()
        # Interrupt the service loop only. The child reaper needs its real sleep to finish.
        with patch.object(knowledge_service.sp, "Popen", slow), patch.object(knowledge_service, "time", wraps=time) as clock:
            clock.sleep.side_effect = SystemExit
            with self.assertRaises(SystemExit):
                service.start(self.call("K02", FOUNDER, title="Levure")["items"][0])
        self.assertIsNotNone(children[0].poll())
        self.assertNotIn(children[0].pid, study_run.OURS)

    def test_a_failed_exchange_never_stops_the_service(self):
        service = self.service()
        service.exchange.remote = "somewhere"
        service.exchange.receive.side_effect = exchange.Refused("git ls-remote: TimeoutExpired")
        service.exchange.waiting.return_value = {}
        self.assertFalse(service.step_exchange())
        self.assertIn("TimeoutExpired", self.state["problem"])
        service.step_exchange()
        self.assertEqual(service.exchange.receive.call_count, 1)  # Not again before its hour.

    def test_a_batch_leaves_when_nothing_else_is_scheduled(self):
        service = self.service()
        service.exchange.remote = "somewhere"
        service.exchange.waiting.return_value = {"article-a": 1}
        service.exchange.due.return_value = False
        self.call("K02", FOUNDER, title="Levure")
        service.step_exchange()
        service.exchange.send.assert_not_called()
        row = self.call("K01", FOUNDER)["items"][0]
        self.call("K03", FOUNDER, id=row["id"], revision=row["revision"])
        service.step_exchange()
        service.exchange.send.assert_called_once()

    def test_a_silent_writer_goes_on_and_its_answer_is_read(self):
        real = sp.Popen

        def silent(command, **options):
            return real([sys.executable, "-c", "import time; time.sleep(1); print('ACQUIRED {\"article\": \"a\", \"seconds\": 1, \"tokens\": 2}')"], **options)

        row = self.call("K02", FOUNDER, title="Levure")["items"][0]
        service = self.service()
        nap = time.sleep
        with patch.object(knowledge_service.sp, "Popen", silent), patch.object(knowledge_service.time, "sleep", lambda seconds: nap(0.2)):
            self.assertEqual(service.start(row)["article"], "a")

    def test_a_stop_reaches_what_the_writer_started_in_another_session(self):
        real, seen = sp.Popen, self.root / "client.pid"
        # The writer dies at once and leaves a client in its own session, as a killed study would.
        code = ("import subprocess, sys, time; p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], start_new_session=True); "
                f"open({str(seen)!r}, 'w').write(str(p.pid)); time.sleep(60)")

        def nested(command, **options):
            return real([sys.executable, "-c", code], **options)

        row = self.call("K02", FOUNDER, title="Levure")["items"][0]
        service, nap = self.service(), time.sleep
        running = service.claim(row["id"])

        def wait(seconds):
            nap(0.2)
            if seen.exists() and seen.read_text() and not running.get("asked"):
                running["asked"] = True
                self.call("K03", FOUNDER, id=running["id"], revision=running["revision"])

        with patch.object(knowledge_service.sp, "Popen", nested), patch.object(knowledge_service.time, "sleep", wait):
            self.assertEqual(service.start(running), dict(stopped=True))
        pid = int(seen.read_text())
        for _ in range(50):
            stat = Path(f"/proc/{pid}/stat")
            if not stat.exists() or stat.read_text().rpartition(")")[2].split()[0] == "Z":
                break
            nap(0.1)
        else:
            self.fail("the client is still at work")

    def test_a_client_never_outlives_its_killed_writer(self):
        import signal
        import study_run
        seen = self.root / "orphan.pid"
        code = ("import subprocess, sys, time; p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], start_new_session=True); "
                f"open({str(seen)!r}, 'w').write(str(p.pid)); time.sleep(60)")
        study_run.adopt()
        writer = sp.Popen([sys.executable, "-c", code])
        while not (seen.exists() and seen.read_text()):
            time.sleep(0.05)
        os.kill(writer.pid, signal.SIGKILL)
        os.waitid(os.P_PID, writer.pid, os.WEXITED | os.WNOWAIT)
        study_run.end(writer, 1)
        self.assertIsNone(study_run.born(int(seen.read_text())))

    def test_a_stop_just_before_the_launch_starts_nothing(self):
        row = self.call("K02", FOUNDER, title="Levure")["items"][0]
        service = self.service()
        running = service.claim(row["id"])
        self.call("K03", FOUNDER, id=running["id"], revision=running["revision"])
        with patch.object(knowledge_service.sp, "Popen", side_effect=AssertionError("started")):
            self.assertEqual(service.start(running), dict(stopped=True))

    def test_a_busy_folder_delays_a_delivery_and_never_refuses_it(self):
        clock, answers = [time.time()], [exchange.Later("another exchange is running"), dict(article="a", seconds=1, tokens=1)]

        def acquire(row):
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

        self.call("K02", FOUNDER, title="Levure")
        service = self.service(acquire=acquire, clock=lambda: clock[0])
        service.step_write()
        row = self.call("K01", FOUNDER)["items"][0]
        self.assertEqual((row["status"], row["reason"]), ("queued", "another exchange is running"))
        clock[0] += 121
        service.step_write()
        self.assertEqual(self.call("K01", FOUNDER)["items"][0]["status"], "delivered")

    def test_a_publication_without_its_receipt_is_completed(self):
        run_ = title_acquisition.StudyRun(dict(id="title-x", revision=0, title="X", group="eau/cycle"), time.time(), self.root / "study", self.root, lambda text, **_: None)
        home = self.root / "cut"
        home.mkdir()
        study = dict(phase="published", turns=[dict(status="done")], editorial=dict(status="approved", steps=[]))
        asked = []

        def investigate(home, action, *extra):
            asked.append(action)
            if action == "agent":
                study["editorial"]["status"] = "completed"
            return sp.CompletedProcess([], 0, "", "")

        run_.home, run_.study, run_.investigate = lambda: home, lambda home: study, investigate
        run_.edit(15, 1_500_000)
        self.assertEqual(study["editorial"]["status"], "completed")
        # A published text needs only its receipt. Re-entry must not prepare a second draft.
        self.assertEqual(asked, ["agent"])
        run_.edit(15, 1_500_000)
        self.assertEqual(asked, ["agent"])

    def test_every_open_title_is_listed(self):
        for start in range(0, 200, 20):
            self.call("K02", FOUNDER, titles=[f"Titre {n}" for n in range(start, start + 20)])
        self.assertEqual(len(self.call("K01", SUPERVISOR)["items"]), 200)
        with self.assertRaisesRegex(Problem, "At most 200"):
            self.call("K02", FOUNDER, title="Un de plus")

    def test_a_title_that_begins_with_a_dash_is_a_title(self):
        seen = []
        real = sp.Popen

        def spy(command, **options):
            seen.append(command)
            return real([sys.executable, "-c", "print('no')"], **options)

        with patch.object(knowledge_service.sp, "Popen", spy), self.assertRaises(exchange.Refused):
            self.service().start(self.call("K02", FOUNDER, title="-isme")["items"][0])
        self.assertEqual(seen[0][-2:], ["--", "-isme"])

    def test_a_stop_during_the_checks_starts_nothing(self):
        self.call("K02", FOUNDER, title="Levure")
        row = self.call("K01", FOUNDER)["items"][0]
        service = self.service(acquire=lambda row: self.fail("started"))
        service.refresh = lambda: self.call("K03", FOUNDER, id=row["id"], revision=row["revision"])
        service.step_write()
        self.assertEqual(self.call("K01", FOUNDER)["items"][0]["status"], "stopped")

    def test_two_services_never_take_the_same_title(self):
        self.call("K02", FOUNDER, title="Levure")
        first, second = self.service(), self.service()
        with first.alone("write"), self.assertRaises(SystemExit):
            with second.alone("write"):
                pass
        with first.alone("write"), self.assertRaises(SystemExit):
            with second.alone("both"):
                pass
        row = first.claim(self.call("K01", FOUNDER)["items"][0]["id"])
        second.close(row["id"], status="refused", reason="not mine")
        self.assertEqual(self.call("K01", FOUNDER)["items"][0]["status"], "running")

    def test_a_store_held_by_the_site_is_waited_for(self):
        import sqlite3
        import threading
        self.call("K02", FOUNDER, title="Levure")
        busy = sqlite3.connect(self.home / "application.sqlite", isolation_level=None, check_same_thread=False)
        self.addCleanup(busy.close)
        busy.execute("BEGIN IMMEDIATE")
        threading.Timer(1.5, lambda: busy.execute("ROLLBACK")).start()
        self.assertIsNotNone(self.service().claim(self.call("K01", FOUNDER)["items"][0]["id"]))

    def test_pause_between_registration_and_signal_stops_refill_and_claim(self):
        import admissions
        import title_campaign
        service = self.service(room=lambda *_: None, acquire=lambda _: self.fail("unexpected writer"))
        service.pause_marker = self.root / "stopped"
        title_campaign.command(service, "submit", dict(name="next", until=int(time.time())+600,
                                                       recover=[], waves=[["Accord musical"]]))
        with admissions.control(self.root):
            self.assertFalse(service.step_writes())
            service.pause_marker.touch()
        self.assertFalse(service.closing.is_set())
        self.assertFalse(service.step_writes())
        self.assertEqual(title_campaign.command(service, "report", "next")["remainingWaves"], 1)
        self.call("K02", FOUNDER, title="Tempo")
        self.assertFalse(service.step_writes())
        self.assertFalse(service.working)
        self.assertEqual(self.call("K01", FOUNDER)["items"][0]["status"], "queued")
        service.pause_marker.unlink()
        with patch.object(knowledge_service.threading.Thread, "start") as dispatch:
            def check_lock():
                with admissions.control(self.root, wait=False) as acquired:
                    self.assertFalse(acquired)
            dispatch.side_effect = check_lock
            service.step_writes()
            dispatch.assert_called_once()
        with admissions.control(self.root, wait=False) as acquired:
            self.assertTrue(acquired)

    def test_several_titles_are_written_side_by_side_as_the_host_allows(self):
        import threading
        clock, gate, room = [time.time()], threading.Event(), [None]
        begun = []

        def acquire(row):
            begun.append(row["title"])
            gate.wait(20)
            return dict(article="a", seconds=1, tokens=1)

        self.call("K02", FOUNDER, titles=["Levure", "Enzyme", "Virus", "Gène"])
        service = self.service(acquire=acquire, clock=lambda: clock[0], room=lambda running, windows: room[0] if running else None)
        try:
            service.step_writes()
            service.step_writes()
            self.assertEqual(len(service.working), 1)  # The first one has just begun, its cost is not known yet.
            for _ in range(2):
                clock[0] += knowledge_service.SETTLE + 1
                service.step_writes()
            self.assertEqual(len(service.working), 3)
            clock[0] += knowledge_service.SETTLE + 1
            room[0] = "load 9.0 for 4 processors"
            service.step_writes()
            self.assertEqual(len(service.working), 3)
            self.assertEqual(json.loads((self.home / v1_titles.SIGN).read_text())["writing"], 3)
        finally:
            gate.set()
        for thread in list(service.working.values()):
            thread.join(10)
        service.step_writes()  # Nobody is at work any more: the next one begins even on a busy host.
        for thread in list(service.working.values()):
            thread.join(10)
        self.assertEqual(len(set(begun)), 4)
        self.assertEqual({row["status"] for row in self.call("K01", FOUNDER)["items"]}, {"delivered"})

    def test_the_end_of_one_writing_leaves_the_others_at_work(self):
        import study_run
        study_run.adopt()
        first, second = (sp.Popen([sys.executable, "-c", "import time; time.sleep(60)"]) for _ in range(2))
        study_run.OURS |= {first.pid, second.pid}
        try:
            study_run.OURS.discard(first.pid)
            study_run.end(first, 1)
            self.assertIsNotNone(first.poll())
            self.assertIsNone(second.poll())
        finally:
            study_run.OURS.clear()
            study_run.end(second, 1)

    def test_two_writings_that_close_together_keep_their_own_delay(self):
        import study_run
        import threading
        study_run.adopt()
        code = "import signal, sys, time; signal.signal(signal.SIGTERM, lambda *_: (time.sleep(1), sys.exit(7))); print('ready', flush=True); time.sleep(60)"
        service = self.service()
        both = [service.launch([sys.executable, "-c", code], stdout=sp.PIPE) for _ in range(2)]
        for child in both:
            self.addCleanup(child.stdout.close)
            child.stdout.readline()
        service.closing.set()
        threads = [threading.Thread(target=service.follow, args=(child,)) for child in both]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(15)
        self.assertEqual([child.returncode for child in both], [7, 7])
        self.assertEqual(study_run.OURS, set())

    def test_a_command_is_followed_from_its_first_instant(self):
        import study_run
        import threading
        study_run.adopt()
        first = sp.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        real, born = sp.Popen, threading.Event()

        def slow(command, **options):
            child = real([sys.executable, "-c", "import time; time.sleep(60)"], **options)
            born.set()
            time.sleep(0.5)  # The other end looks for its orphans exactly now.
            return child

        service, second = self.service(), []
        with patch.object(knowledge_service.sp, "Popen", slow):
            thread = threading.Thread(target=lambda: second.append(service.launch(["x"])))
            thread.start()
            born.wait(5)
            study_run.end(first, 1)
            thread.join(5)
        try:
            self.assertIsNone(second[0].poll())
        finally:
            study_run.OURS.discard(second[0].pid)
            study_run.end(second[0], 1)

    def test_the_room_follows_the_host_and_the_quota(self):
        import host_room
        calm = dict(getloadavg=lambda: (0.5, 0, 0))
        with patch.multiple(host_room.os, **calm), patch.object(host_room, "memory", lambda: 5000), patch.object(host_room, "waiting", lambda: 1.0), patch.object(host_room, "processors", lambda: 4.0):
            self.assertIsNone(host_room.refusal(0, {"300": dict(used=99)}))
            self.assertIsNone(host_room.refusal(3, {"300": dict(used=40)}))
            self.assertIn("quota", host_room.refusal(3, {"300": dict(used=85)}))
            with patch.object(host_room, "waiting", lambda: 60.0):
                self.assertIn("disk", host_room.refusal(1, {}))
            with patch.object(host_room, "memory", lambda: 200):
                self.assertIn("free", host_room.refusal(1, {}))
            with patch.object(host_room.os, "getloadavg", lambda: (2.1, 0, 0)):
                self.assertIn("load", host_room.refusal(1, {}))  # Half of the host stays with the others.
                self.assertIsNone(host_room.refusal(0))
        with patch.object(host_room.os, "getloadavg", lambda: (48.0, 0, 0)):
            self.assertIn("load", host_room.refusal(1, {}))
            self.assertIn("load", host_room.refusal(0))  # Not even the first one on a saturated host.

    def test_links_are_looked_for_after_the_deliveries_and_wait_without_harm(self):
        clock, answers = [time.time()], [dict(left=3), dict(left=0)]
        service = self.service(clock=lambda: clock[0], link=lambda: answers.pop(0))
        service.model = dict(available=True)
        service.exchange.current.return_value = Path("/edition/one")
        self.assertTrue(service.step_link())
        self.assertFalse(service.step_link())
        self.assertEqual(answers, [])
        self.assertFalse(service.step_link())  # The same edition is not read again.
        service.exchange.current.return_value = Path("/edition/two")
        service.link = unittest.mock.Mock(side_effect=exchange.Later("quota"))
        self.assertFalse(service.step_link())
        self.assertFalse(service.step_link())
        service.link.assert_called_once()

    def test_the_writer_never_sees_the_key(self):
        seen = {}
        real = sp.Popen

        def spy(command, **options):
            seen.update(options["env"])
            return real([sys.executable, "-c", "print('no')"], **options)

        with patch.dict(os.environ, OS_KNOWLEDGE_KEY="/run/key", OS_KNOWLEDGE_REMOTE="git@example.invalid:x"), patch.object(knowledge_service.sp, "Popen", spy):
            with self.assertRaises(exchange.Refused):
                self.service().start(self.call("K02", FOUNDER, title="Levure")["items"][0])
        self.assertFalse({"OS_KNOWLEDGE_KEY", "OS_KNOWLEDGE_REMOTE"} & seen.keys())

    def test_a_medical_title_keeps_its_two_readers_whatever_its_place(self):
        programme = title_acquisition.Programme(exchange.RELEASE)

        def place(title, health, **more):
            return programme.place(title, model(health=health, **more), {})["clinical"]

        self.assertTrue(place("Traitement de l’hypoglycémie sévère", "no"))
        self.assertTrue(place("Sujet douteux", "unsure"))
        self.assertTrue(place("Sujet douteux", "yes"))
        self.assertFalse(place("Tectonique des plaques", "no"))
        # The look of a word asks a second agent and decides nothing. A doubt keeps the health rules, and a medical place always does.
        for title in ("Granite", "Satellite", "Régime politique"):
            self.assertEqual([place(title, "no", second=answer) for answer in ("no", "unsure", "yes")], [False, True, True])
        medical = next(n for n, row in enumerate(programme.rows, 1) if row["group"] == "health.terms")
        self.assertTrue(place("Indice", "no", topic=medical, second="no"))
        nutrition = next(n for n, row in enumerate(programme.rows, 1) if row["group"] == "food.nutrition")
        self.assertTrue(programme.place("Aspirine", model(nutrition), {})["clinical"])
        known = next(row["subject_fr"] for row in programme.subjects if row["group"] == "food.nutrition")
        self.assertTrue(programme.place(known, model(), {})["clinical"])
        self.assertFalse(programme.place("Tiramisu", model(nutrition, second="no"), {})["clinical"])
        run_ = title_acquisition.StudyRun(dict(id="title-x", revision=0, title="X", group="eau/eau-potable", clinical=True), 0, self.root / "study", self.root)
        self.assertTrue(run_.clinical())

    def test_a_completion_judges_the_mark_of_a_dish_again_and_never_the_one_of_a_begun_study(self):
        asked = []

        def base(group, marked=None, title="Tiramisu"):
            return unittest.mock.Mock(title=title, meta=dict(group=group, **({} if marked is None else dict(clinical=marked))), entry=dict(article=dict(lead="Un dessert italien.")))

        def judged(name, row, second="no"):
            folder = self.root / name
            folder.mkdir(exist_ok=True)
            return title_acquisition.judged(folder, row, model(second=second, asked=asked))[0]

        self.assertFalse(judged("dish", base("alimentation/nutrition", True)))
        self.assertFalse(judged("dish", base("alimentation/nutrition", True), "yes"))  # Judged once.
        self.assertTrue(judged("diet", base("alimentation/nutrition", True, "Régime cétogène"), "unsure"))
        self.assertEqual(len(asked), 2)
        self.assertTrue(judged("care", base("medecine/disciplines", False)))
        self.assertTrue(judged("drug", base("chimie/molecules", title="Aspirine"), "yes"))  # An old text without a mark, whose title shows nothing.
        # Without an answer the health rules apply, and the study that began with them keeps them after a cut.
        (self.root / "silent").mkdir()
        silent = base("chimie/molecules", title="Aspirine")
        self.assertEqual(title_acquisition.judged(self.root / "silent", silent, unittest.mock.Mock(side_effect=RuntimeError)), (True, 0))
        (self.root / "silent/state.json").write_text("{}")
        self.assertTrue(judged("silent", silent))
        (self.root / "begun").mkdir()
        (self.root / "begun/state.json").write_text("{}")
        self.assertTrue(judged("begun", base("alimentation/nutrition", True)))
        self.assertEqual(len(asked), 3)

    def test_a_long_queue_makes_room_for_the_links_and_the_topics(self):
        clock, log = [time.time()], []
        self.call("K02", FOUNDER, titles=["Levure", "Enzyme", "Virus", "Gène"])
        service = self.service(clock=lambda: clock[0], room=lambda running, windows: None, acquire=lambda row: log.append(row["title"]) or dict(article="a", seconds=1, tokens=1),
                               link=lambda: log.append("links") or dict(left=0), survey=unittest.mock.Mock(side_effect=exchange.Later("quota")))
        service.exchange.current.return_value = Path("/edition/one")

        def turn():
            for step in (service.step_writes, service.step_link, service.step_survey):
                step()
                for thread in list(service.working.values()):
                    thread.join(10)
        with patch.object(knowledge_service, "TIDY_AFTER", 2):
            for _ in range(5):
                clock[0] += knowledge_service.SETTLE + 1
                turn()
        # Two deliveries, then the order, which fails on the topics and still lets the titles go on.
        self.assertEqual((len(log), log.index("links")), (5, 2))
        self.assertEqual({row["status"] for row in self.call("K01", FOUNDER)["items"]}, {"delivered"})
        # One delivery is enough after a while, and without the model the pause holds nothing.
        service.delivered, service.tidied, service.tidy = 1, clock[0], set()
        self.assertFalse(service.tidying())
        clock[0] += knowledge_service.TIDY_TIME
        self.assertTrue(service.tidying())
        service.model = dict(available=False)
        self.assertFalse(service.tidying())

    def test_pulse_coalesces_only_identical_live_status(self):
        now = [int(time.time())]
        service = self.service(clock=lambda: now[0])
        with patch.object(knowledge_service, "write", wraps=knowledge_service.write) as record:
            service.pulse()
            service.pulse()
            self.assertEqual(record.call_count, 1)
            service.model["available"] = not service.model["available"]
            service.pulse()
            self.assertEqual(record.call_count, 2)
            now[0] += 10
            service.pulse()
            self.assertEqual(record.call_count, 3)
            (self.home / v1_titles.SIGN).unlink()
            service.pulse()
            self.assertEqual(record.call_count, 4)
            service.sign(publication="closed")
            self.assertEqual(record.call_count, 5)

    def test_one_title_at_a_time_while_someone_works(self):
        import activity
        import threading
        now, gate, talk = time.time(), threading.Event(), self.root / "talk"
        clock = [now]
        self.assertFalse(activity.busy(self.home, now))  # Nobody is waited for where nothing was declared.
        talk.write_text("")
        os.utime(talk, (now, now))
        activity.declare(self.home, watch=str(talk))
        self.call("K02", FOUNDER, titles=["Levure", "Enzyme", "Virus"])
        service = self.service(clock=lambda: clock[0], room=lambda running, windows: None, acquire=lambda row: gate.wait(20) and dict(article="a", seconds=1, tokens=1))
        try:
            for _ in range(3):
                service.step_writes()
                clock[0] += knowledge_service.SETTLE + 1
            self.assertEqual(len(service.working), 1)
            clock[0] = now + activity.QUIET + 1  # The conversation is silent: the full pace comes back alone.
            service.step_writes()
            self.assertEqual(len(service.working), 2)
        finally:
            gate.set()
            for thread in list(service.working.values()):
                thread.join(10)
        later = now + 2 * activity.QUIET
        activity.declare(self.home, works=later)
        # A declared work ends with the silence of a known conversation, and later only where no file can tell it.
        self.assertEqual([activity.busy(self.home, later + seconds) for seconds in (0, activity.QUIET - 1, activity.QUIET)], [True, True, False])
        activity.declare(self.home, watch=str(self.root / "none"))
        self.assertEqual([activity.busy(self.home, later + seconds) for seconds in (0, activity.DECLARED - 1, activity.DECLARED)], [True, True, False])
        activity.declare(self.home, watch=str(talk))
        activity.declare(self.home, works=None, rests=now)
        self.assertFalse(activity.busy(self.home, now + 1))
        os.utime(talk, (now + activity.CLOSING + 1,) * 2)  # A new message ends the rest that was declared.
        self.assertTrue(activity.busy(self.home, now + activity.CLOSING + 2))
        (self.home / activity.SIGN).write_text("[1]")
        self.assertFalse(activity.busy(self.home, now))

    def test_a_text_in_a_wrong_domain_moves_only_when_a_second_reader_agrees(self):
        trade = self.trade()
        catalogue = exchange.Catalogue(trade.current())
        dossiers = catalogue.dossiers()
        rows = title_acquisition.table(exchange.RELEASE, "placements.tsv")
        keys = sorted(row["id"] for row in v1_titles.published(catalogue) if row["lang"] == "fr")
        batch, seen = keys[:v1_subjects.BATCH], []

        def invoke(prompt, schema, *rest, usage, **options):
            data = json.loads(prompt)
            seen.append(data)
            if "places" in data:
                return dict(place=next(row["number"] for row in data["places"] if (row["topic"] == "Optique") == (data["title"] == dossiers[batch[0]].title)))
            optics = next(t["number"] for t in data["topics"] if t["topic"] == "Optique")
            return dict(moves=[dict(number=n, topic=optics) for n in (1, 2)])

        found = knowledge_subjects.sort(trade, catalogue, {}, rows, invoke, 1, lambda text: None, whole="2027-01-01")
        read = exchange.Catalogue(trade.current()).dossiers()
        self.assertEqual((found["moved"], found["asked"], found["left"]), ([dossiers[batch[0]].title], 3, len(keys) - len(batch)))
        self.assertEqual((read[batch[0]].meta["group"], read[batch[1]].meta["group"]), ("physique/optique", dossiers[batch[1]].meta["group"]))
        self.assertEqual(read[batch[0]].entry["article"]["sections"], dossiers[batch[0]].entry["article"]["sections"])
        self.assertNotIn("proposed", json.dumps(seen[1]))  # The second reader never learns which place is the present one.
        done = dict.fromkeys(keys, "2027-01-01")
        self.assertEqual(knowledge_subjects.sort(trade, exchange.Catalogue(trade.current()), done, rows, lambda *rest, **options: self.fail("asked twice"), 9, lambda text: None, whole="2027-01-01")["asked"], 0)

    def test_a_busy_host_is_tried_again_before_a_title_is_refused(self):
        import study_run
        answers = ["The host is too busy, try again later.", "The host is too busy, try again later.", "another reason"]
        run_ = title_acquisition.StudyRun(dict(id="title-x", revision=0, title="X", group="eau/cycle"), time.time(), self.root / "study", self.root, lambda text, **_: None)
        run_.investigate = lambda home, action, *extra: sp.CompletedProcess([], 1, "", answers.pop(0))
        with patch.object(study_run.time, "sleep"), self.assertRaisesRegex(Stop, "another reason"):
            run_.edit(15, 1_500_000)
        self.assertEqual(answers, [])

    def test_only_the_domain_that_is_served_accepts_a_title(self):
        with self.assertRaisesRegex(Problem, "general domain"):
            self.call("K02", FOUNDER, title="Levure", domain="astronomie")
        self.call("K02", FOUNDER, title="Appel d’air")
        with self.assertRaisesRegex(Problem, "Already waiting"):
            self.call("K02", FOUNDER, title="Appel d'air")

    def test_an_edition_refused_by_the_site_can_never_be_sent(self):
        trade = self.trade()
        with patch.object(exchange.Exchange, "read_by_the_site", side_effect=exchange.Refused("the site cannot read the new edition")):
            with self.assertRaises(exchange.Refused):
                self.acquire("Sujet hors programme", model(), trade)
        self.assertIsNone(trade.tip(exchange.LOCAL))
        self.assertEqual(trade.waiting(), {})

    # From the title to the branch

    def trade(self):
        made = exchange.Exchange(folder=self.root / "knowledge", origin="production")
        with made.held():
            pass
        return made

    def fake_run(self, identity, title, group_seen):
        template = next(iter(exchange.Catalogue(exchange.RELEASE).entries.values()))[1]
        home = self.home

        class Run:
            def __init__(self, article, started, folder, place, say):
                group_seen.append(article["group"])
                self.path, self.say = Path(folder) / "state.json", say
                self.state = json.loads(self.path.read_text()) if self.path.exists() else {}

            def progress(self, text):
                self.say(text)

            def edit(self, minutes, tokens):
                return home, dict(outcome=dict(article=identity, articleRevision=1))

            def save(self, **fields):
                self.state.update(fields)
                self.path.write_text(json.dumps(self.state))

            def usage(self):
                return dict(tokens=1234)

        return Run, edition(identity, title, template)

    def acquire(self, title, invoke, trade=None, *, letter="c", published=None, **options):
        groups, identity = [], "article-" + letter * 24
        maker, entry = self.fake_run(identity, published or title, groups)
        with patch.object(title_acquisition, "accepted", lambda home, key, number: entry):
            done = title_acquisition.acquire(title, trade or self.trade(), self.root, invoke=invoke, say=lambda text: None, run=maker, **options)
        return done, groups, identity

    def test_a_title_outside_the_programme_gets_its_place_and_is_readable_at_once(self):
        trade, invoke = self.trade(), model("Optique", tokens=50)
        done, groups, identity = self.acquire("Sujet hors programme", invoke, trade)
        self.assertEqual(set(groups), {"physique/optique"})
        read = exchange.Catalogue(trade.current())
        self.assertEqual(read.entries[identity][1]["article"]["title"], "Sujet hors programme")
        self.assertEqual(len(read.entries), len(exchange.Catalogue(exchange.RELEASE).entries) + 1)
        self.assertEqual(read.dossiers()[identity].meta["group"], "physique/optique")
        self.assertEqual(trade.waiting().keys(), {identity})
        self.assertEqual(done["tokens"], 1234 + 50)
        # The same request again gives its receipt and writes nothing.
        with patch.object(title_acquisition, "finish", side_effect=AssertionError):
            self.assertEqual(self.acquire("Sujet hors programme", invoke, trade)[0]["article"], done["article"])

    def test_published_labels_survive_only_supported_corrections(self):
        import knowledge_naming
        key = "article-" + 24 * "a"
        _, entry = self.fake_run(key, "Exemple", [])
        article = entry["article"]
        article.update(type="Article", lang="fr", leadRefs=[article["sources"][0]["id"]])
        labels = dict(fr="exemple", en="example", title="Example", proof=knowledge_naming.proof(article))

        def pack(record, **meta):
            return exchange.pack(key, record, group="physique/optique", origin="production", alias=key,
                                 filename=key+".json", extra=meta)

        first = pack(entry, naming=labels)
        other = pack(entry, naming=labels | dict(en="illustration"))
        notices = []
        self.assertEqual(exchange.together(first, other, notices.append).meta["naming"], labels)
        self.assertTrue(notices)
        self.assertEqual(exchange.together(pack(entry), first).meta["naming"], labels)
        self.assertNotIn("naming", exchange.withdraw(first).meta)
        corrected = json.loads(json.dumps(entry))
        corrected["article"]["sections"][0]["text"] += " Exemple."
        self.assertEqual(exchange.carried(first, pack(corrected)).meta["naming"], labels)
        changed = json.loads(json.dumps(entry))
        changed["article"]["sources"][0]["edition"] += " (bis)"
        self.assertNotIn("naming", exchange.carried(first, pack(changed)).meta)
        alternate = json.loads(json.dumps(entry))
        alternate["article"]["leadRefs"] = []
        self.assertNotIn("naming", exchange.carried(first, pack(alternate)).meta)
        corrected["article"]["lead"] = "Une nouvelle définition."
        self.assertNotIn("naming", exchange.carried(first, pack(corrected)).meta)
        with self.assertRaises(exchange.Refused):
            pack(corrected, naming=labels)

    def test_a_full_disk_never_refuses_an_accepted_text(self):
        import errno
        trade, invoke = self.trade(), model()
        with patch.object(title_acquisition, "laid_out", lambda *rest: None):
            for place in ("settle", "write"):  # An edition already on the disk is not written twice.
                with patch.object(exchange, place, side_effect=OSError(errno.ENOSPC, "No space left on device")), self.assertRaisesRegex(exchange.Later, "No space left"):
                    self.acquire("Sujet hors programme", invoke, trade)
            real = sp.run

            def full(command, *rest, **options):
                return sp.CompletedProcess(command, 128, b"", b"fatal: No space left on device") if command[0] == "git" else real(command, *rest, **options)

            with patch.object(exchange.sp, "run", full), self.assertRaisesRegex(exchange.Later, "No space left"):
                self.acquire("Sujet hors programme", invoke, trade)
            identity = self.acquire("Sujet hors programme", invoke, trade)[2]
        self.assertEqual(trade.waiting().keys(), {identity})

    def test_explicit_retry_finishes_only_the_pending_scope_reading(self):
        trade, calls, usual = self.trade(), [], model("Optique", tokens=50)

        def responder(prompt, schema, *args, **kw):
            data = json.loads(prompt)
            if "guide" in data:
                return dict(answers=dict.fromkeys(data["guide"], "À examiner."), topics=[
                    dict(title="Autre thème", kind="related", representation="separate-record",
                         rationale="Un sujet distinct.")])
            if "proposals" in data:
                calls.append("reading")
                kw["usage"]["total_tokens"] = 20
                if len(calls) == 1:
                    raise RuntimeError("interruption")
                return dict(opinions=[])
            return usual(prompt, schema, *args, **kw)

        title = "Sujet à compléter ensuite"
        first, _, key = self.acquire(title, responder, trade)
        with patch.object(title_acquisition, "finish", side_effect=AssertionError):
            second = self.acquire(title, responder, trade)[0]
            third = self.acquire(title, self.fail, trade)[0]
        self.assertEqual(calls, ["reading", "reading"])
        self.assertEqual((first["tokens"], second["tokens"], third["tokens"]), (1304, 1324, 1324))
        self.assertEqual(list(trade.waiting()), [key])

    def test_a_killed_program_is_no_answer_about_the_text(self):
        trade, invoke, real = self.trade(), model(), sp.run
        for code, kind in ((-9, exchange.Later), (255, exchange.Later), (1, exchange.Refused)):
            def answer(command, *rest, **options):
                return sp.CompletedProcess(command, code, "", "said") if command[0] == "php" else real(command, *rest, **options)

            with self.subTest(code=code), patch.object(title_acquisition, "laid_out", lambda *rest: None), patch.object(exchange.sp, "run", answer):
                with self.assertRaises(exchange.Refused) as caught:
                    self.acquire("Sujet hors programme", invoke, trade)
                self.assertIs(type(caught.exception), kind)
        row, popen = self.call("K02", FOUNDER, title="Levure")["items"][0], sp.Popen
        for end, kind in (("import os; os.kill(os.getpid(), 9)", exchange.Later), ("raise MemoryError", exchange.Later),
                          ("import sys; sys.exit('LATER Levure: full')", exchange.Later), ("import sys; sys.exit('NOT ACQUIRED Levure: no')", exchange.Refused)):
            with self.subTest(end=end), patch.object(knowledge_service.sp, "Popen", lambda command, **options: popen([sys.executable, "-c", end], **options)):
                with self.assertRaises(exchange.Refused) as caught:
                    self.service().start(row)
                self.assertIs(type(caught.exception), kind)

    def test_a_program_that_the_host_cannot_start_refuses_nothing(self):
        import errno
        self.call("K02", FOUNDER, title="Levure")
        with patch.object(knowledge_service.sp, "Popen", side_effect=BlockingIOError(errno.EAGAIN, "Resource temporarily unavailable")):
            self.service().step_write()
        self.assertEqual(self.call("K01", FOUNDER)["items"][0]["status"], "queued")
        for fault, word in ((BlockingIOError(errno.EAGAIN, "busy"), "LATER"), (KeyError("x"), "LATER"), (Stop("no"), "NOT ACQUIRED"), (exchange.Refused("no"), "NOT ACQUIRED"), (exchange.Later("busy"), "LATER")):
            with self.subTest(fault=fault), patch.object(title_acquisition, "acquire", side_effect=fault), patch.object(sys, "argv", ["x", "Levure", "--home", str(self.home)]):
                with self.assertRaises(SystemExit) as caught:
                    title_acquisition.main()
                self.assertTrue(str(caught.exception).startswith(word + " Levure"), caught.exception)

    def test_the_tries_of_a_delivery_never_end_and_grow_apart(self):
        clock, seen = [time.time()], []

        def acquire(row):
            seen.append(clock[0])
            raise exchange.Later("No space left on device")

        self.call("K02", FOUNDER, title="Levure")
        service = self.service(acquire=acquire, clock=lambda: clock[0])
        for _ in range(12):
            service.step_write()
            row = self.call("K01", FOUNDER)["items"][0]
            self.assertEqual(row["status"], "queued")
            clock[0] = row["at"] + 1
        self.assertEqual(len(seen), 12)
        self.assertLessEqual(max(b - a for a, b in zip(seen, seen[1:])), 3602)

    def test_provider_error_during_comparison_is_reported_as_an_interruption(self):
        import acquisition_report
        def acquire(row):
            reason = title_acquisition.failed_check("homonym comparison", RuntimeError("Provider unavailable (codex_timeout)."))
            raise exchange.Refused(str(reason))
        self.call("K02", FOUNDER, title="Sablier")
        self.service(acquire=acquire).step_write()
        item = self.call("K01", FOUNDER)["items"][0]
        self.assertEqual(item["status"], "interrupted")
        result = acquisition_report.explain(item, {}, 0)
        self.assertEqual((result["check"], result["cause"]), ("homonym comparison", "codex_timeout"))

    def test_no_delivery_dispatch_after_expiration(self):
        trade = self.trade()
        key = "article-" + "c"*24
        _, entry = self.fake_run(key, "Exemple", [])
        study = dict(outcome=dict(article=key, articleRevision=1))
        with patch.object(title_acquisition, "accepted", return_value=entry):
            for old, left, expected in ((0, 100, "time limit"), (time.time()+60, 0, "token limit")):
                with self.assertRaisesRegex(Stop, expected):
                    title_acquisition.finish(trade, study, self.root, "physique/optique",
                            self.fail, self.fail, self.root, deadline=old, remaining=left, meaning="Sens")

    def test_a_charged_layout_leaves_no_room_to_dispatch_on_retry(self):
        trade = self.trade()
        key = "article-" + "c"*24
        _, entry = self.fake_run(key, "Exemple", [])
        study = dict(outcome=dict(article=key, articleRevision=1))
        for name in ("layout.json", "delivery-usage.json"):
            (self.root / name).write_text(json.dumps(dict(tokens=10, pending="DeliveryLimit")))
            self.assertEqual(title_acquisition.delivery_spent(self.root), 10)
        def attempt(folder, record, invoke, say):
            with self.assertRaisesRegex(title_acquisition.DeliveryLimit, "token limit"):
                invoke("prompt", {}, "provider-default", "low", 1)
            return dict(tokens=10, layout=None)
        with patch.object(title_acquisition, "accepted", return_value=entry), patch.object(
                title_acquisition, "layout_once", attempt), patch.object(trade, "accept"):
            result = title_acquisition.finish(trade, study, self.root, "physique/optique",
                         self.fail, self.fail, self.root, deadline=time.time()+60, remaining=10)
        self.assertEqual(result[-1], 10)

    def test_layout_skipped_for_time_can_be_retried_during_delivery(self):
        record = dict(lead="Exemple. " * 900, title="Exemple", sections=[])
        def late(*args, **kwargs):
            raise title_acquisition.DeliveryLimit("time limit reached during delivery")
        row = title_acquisition.layout_once(self.root, record, late, lambda *args: None)
        self.assertEqual(row["pending"], "DeliveryLimit")
        with patch.object(title_acquisition, "laid_out", return_value=None) as layout:
            for _ in range(2):
                result = title_acquisition.layout_once(self.root, record, late, lambda *args: None)
                self.assertNotIn("pending", result)
            layout.assert_called_once()

    def test_visible_delivery_without_a_layout_receipt_never_invokes_a_model(self):
        trade = self.trade()
        _, _, key = self.acquire("Sujet hors programme", model(), trade)
        entry = exchange.Catalogue(trade.current()).dossiers()[key].entry
        study = dict(outcome=dict(article=key, articleRevision=1))
        with patch.object(title_acquisition, "accepted", return_value=entry), patch.object(
                title_acquisition, "layout_once", side_effect=AssertionError("duplicate layout")):
            self.assertEqual(title_acquisition.finish(trade, study, self.root, "physique/optique",
                             self.fail, self.fail, self.root, deadline=0, remaining=0), (key, 1, 0))

    def test_a_layout_is_paid_once_when_the_delivery_is_tried_again(self):
        paid, trade = [], self.trade()

        def laid(record, invoke, say, usage):
            paid.append(1)
            usage.update(total_tokens=70)
            return None

        invoke = model()
        with patch.object(title_acquisition, "laid_out", laid):
            with patch.object(trade, "accept", side_effect=exchange.Later("another exchange is running")), self.assertRaises(exchange.Later):
                self.acquire("Sujet hors programme", invoke, trade)
            self.assertEqual(self.acquire("Sujet hors programme", invoke, trade)[0]["tokens"], 1234 + 70)
        self.assertEqual(paid, [1])

    def test_one_subject_under_two_names_gives_one_knowledge(self):
        trade, quiet = self.trade(), patch.object(title_acquisition, "laid_out", lambda *rest: None)
        with quiet:
            identity = self.acquire("Sujet hors programme", model(forms=["Autre nom du sujet"]), trade)[2]
            names = title_acquisition.names_of(exchange.Catalogue(trade.current()).dossiers())
            self.assertEqual(names[identity][0], ["Sujet hors programme", "Autre nom du sujet"])
            asked = []
            with self.assertRaisesRegex(Stop, "already published as « Sujet hors programme »"):
                self.acquire("Autre nom du sujet", model(same=[1], asked=asked), trade, letter="d")
            self.assertEqual([row["title"] for row in asked[-1]["rows"]], ["Sujet hors programme"])

    def test_two_writings_on_one_subject_that_end_together_give_one_knowledge(self):
        trade, real = self.trade(), exchange.Exchange.accept
        first = lambda: self.acquire("Sujet hors programme", model(forms=["Autre nom du sujet"]), trade)

        def late(this, dossier, **options):
            with patch.object(exchange.Exchange, "accept", real):
                first()  # The other one is published between the last question and this publication.
            return real(this, dossier, **options)

        with patch.object(title_acquisition, "laid_out", lambda *rest: None):
            with patch.object(exchange.Exchange, "accept", late), self.assertRaisesRegex(exchange.Later, "just been published"):
                self.acquire("Autre nom du sujet", model(), trade, letter="d")
            with self.assertRaisesRegex(Stop, "already published as « Sujet hors programme »"):
                self.acquire("Autre nom du sujet", model(same=[1]), trade, letter="d")
        self.assertEqual(len(trade.waiting()), 1)

    # Two subjects with one name

    def test_two_homonyms_have_each_their_knowledge(self):
        trade, asked = self.trade(), []
        with patch.object(title_acquisition, "laid_out", lambda *rest: None):
            first = self.acquire("Sujet hors programme", model(), trade)[2]
            second = self.acquire("Sujet hors programme", model("Optique", asked=asked), trade, letter="d", published="Sujet hors programme (notion)", meaning="celui de l’optique")[2]
        self.assertEqual(asked[0]["precision"], "celui de l’optique")
        read = exchange.Catalogue(trade.current()).dossiers()
        self.assertEqual({read[key].title for key in (first, second)}, {"Sujet hors programme", "Sujet hors programme (notion)"})
        self.assertEqual(read[second].meta["meaning"], "Le sujet demandé, dans son domaine.")
        self.assertIn("meaning", exchange.unpack(second, trade.waiting()[second].files).meta)

    def test_the_programme_tells_which_subject_a_title_means(self):
        asked = []
        found = title_acquisition.Programme(exchange.RELEASE).place("DOM", model(asked=asked), {})
        self.assertEqual((asked[0]["place"]["domain"], "topics" in asked[0], found["group"].split("/")[0]), ("Web", False, "web"))
        title_acquisition.Programme(exchange.RELEASE).place("DOM", model(asked=asked), {}, "un département d’outre-mer")
        self.assertEqual(("place" in asked[1], "topics" in asked[1]), (False, True))

    def test_a_text_on_another_subject_is_kept_and_never_published(self):
        trade, asked = self.trade(), []
        with patch.object(title_acquisition, "laid_out", lambda *rest: None):
            for _ in range(2):  # The refusal is not paid twice.
                with self.assertRaisesRegex(Stop, "treats another subject and stays unpublished: Un autre sujet"):
                    self.acquire("Sujet hors programme", model(treats=False, asked=asked), trade)
        self.assertEqual(sum("expected" in row for row in asked), 2)
        self.assertEqual(trade.current(), exchange.RELEASE)

    def test_an_ambiguous_title_waits_for_a_choice_and_holds_no_other(self):
        senses = [dict(meaning="Un langage de programmation.", qualifier="langage"), dict(meaning="Une île d’Indonésie.", qualifier="île")]

        def unclear(prompt, schema, *rest, **options):
            return dict(chosen=0, meanings=[dict(row, forms=[], health="no", topic=1) for row in senses])

        with self.assertRaises(v1_subjects.Choose) as caught:
            self.acquire("Sujet hors programme", unclear)
        self.assertEqual(caught.exception.choices, senses)
        self.call("K02", FOUNDER, titles=["Java", "Levure"])
        done = []

        def acquire(row):
            if row["title"] == "Java" and "meaning" not in row:
                raise v1_subjects.Choose(senses)
            done.append((row["title"], row.get("meaning")))
            return dict(article="a", seconds=1, tokens=1)

        service = self.service(acquire=acquire)
        while service.step_write():
            pass
        self.assertEqual(done, [("Levure", None)])
        row = next(row for row in self.call("K01", SUPERVISOR)["items"] if row["title"] == "Java")
        self.assertEqual((row["status"], row["choices"]), ("choice", senses))
        with self.assertRaisesRegex(Problem, "Already waiting"):
            self.call("K02", FOUNDER, title="Java")
        for wrong in ({}, dict(choice=3), dict(choice=True), dict(choice=1, meaning="une île"), dict(meaning=" ")):
            with self.subTest(wrong=wrong), self.assertRaises(Problem):
                self.call("K04", SUPERVISOR, id=row["id"], revision=row["revision"], **wrong)
        with self.assertRaises(Problem):
            self.call("K04", READER, id=row["id"], revision=row["revision"], choice=1)
        self.assertEqual(self.call("K04", SUPERVISOR, id=row["id"], revision=row["revision"], choice=2)["status"], "queued")
        while service.step_write():
            pass
        self.assertEqual(done[-1], ("Java", "Une île d’Indonésie."))
        with self.assertRaises(Problem):
            self.call("K02", FOUNDER, titles=["Rate", "Mole"], meaning="un organe")

    def test_the_writer_receives_the_chosen_subject_and_its_question_is_read(self):
        popen, seen = sp.Popen, []

        def start(command, **options):
            seen.append(command)
            return popen([sys.executable, "-c", """import sys; sys.exit('CHOOSE [{"meaning": "Un: sens"}]')"""], **options)

        row = self.call("K02", FOUNDER, title="Java", meaning="une île")["items"][0]
        with patch.object(knowledge_service.sp, "Popen", start), self.assertRaises(v1_subjects.Choose) as caught:
            self.service().start(row)
        self.assertEqual(seen[0][-3:], ["--meaning=une île", "--", "Java"])
        self.assertEqual(caught.exception.choices, [dict(meaning="Un: sens")])

    # The published subjects

    def test_a_misplaced_text_becomes_a_question_and_loses_nothing(self):
        trade = self.trade()
        with patch.object(title_acquisition, "laid_out", lambda *rest: None):
            identity = self.acquire("Sujet hors programme", model(), trade)[2]
        catalogue = exchange.Catalogue(trade.current())
        rows, before = title_acquisition.table(exchange.RELEASE, "placements.tsv"), catalogue.dossiers()[identity]
        optics = next(n for n, row in enumerate(rows, 1) if row["topic_fr"] == "Optique")
        waiting = knowledge_subjects.unchecked(catalogue, {})
        self.assertNotIn(identity, waiting)  # Its subject was checked before its publication.
        victim = waiting[0]
        name = catalogue.entries[victim][1]["article"]["title"]

        def invoke(prompt, schema, *rest, usage, **options):
            data = json.loads(prompt)
            if "misplaced" in schema["properties"]:
                return dict(misplaced=data["title"] == name, subject="Un sujet d’optique.", title="Vrai nom du sujet", topic=optics)
            return dict(doubts=[row["number"] for row in data["rows"][:2]])

        found = knowledge_subjects.check(catalogue, {}, rows, invoke, 3, lambda text: None)
        self.assertEqual([row["id"] for row in found["doubts"]], [victim])  # The second opinion clears the other one.
        self.assertEqual((len(found["seen"]), found["left"]), (v1_subjects.BATCH, len(waiting) - v1_subjects.BATCH))
        whole = knowledge_subjects.check(catalogue, {}, rows, lambda prompt, *rest, **options: dict(doubts=[]), 99, lambda text: None)
        self.assertEqual((whole["seen"].keys(), whole["left"]), (set(waiting), 0))  # A place outside the programme is checked too.
        service = self.service(survey=lambda: dict(found, left=0), link=lambda: dict(left=0))
        service.model = dict(available=True, blockers=[])
        service.exchange.current.return_value = Path("one")
        service.step_survey()
        service.surveyed = (None, 0)
        service.step_survey()  # Asked again after a cut, it stays one question.
        self.assertEqual(json.loads((self.home / v1_subjects.CHECKED).read_text()), found["seen"])
        question, = self.call("K01", FOUNDER)["items"]
        self.assertEqual((question["status"], question["about"], question["choices"][1]), ("choice", victim, dict(keep=True)))
        self.assertEqual(exchange.Catalogue(trade.current()).entries[victim][1]["article"]["title"], name)
        asked = self.call("K02", FOUNDER, title=name, meaning="un autre sujet du même nom")["items"][0]  # The question holds no homonym.
        self.call("K03", FOUNDER, id=asked["id"], revision=asked["revision"])
        self.call("K04", FOUNDER, id=question["id"], revision=question["revision"], choice=1)
        row = service.take()
        self.assertEqual(row["move"], dict(title="Vrai nom du sujet", group="physique/optique", meaning="Un sujet d’optique."))
        old = catalogue.dossiers()[victim]
        for _ in range(2):  # A lost receipt changes nothing more.
            new = knowledge_subjects.move(trade, victim, row["edition"], *(row["move"][key] for key in ("title", "group", "meaning")))
        read = exchange.Catalogue(trade.current()).dossiers()
        self.assertEqual((read[victim].title, read[victim].meta["group"], read[victim].revision, new.revision), ("Vrai nom du sujet", "physique/optique", old.revision + 1, old.revision + 1))
        self.assertTrue(exchange.continues(old, read[victim]))
        for field in ("lead", "sections", "sources", "facts", "relations", "slug"):
            self.assertEqual(read[victim].entry["article"][field], old.entry["article"][field])
        self.assertEqual((read[victim].meta["filename"], read[victim].layout, read[victim].assets.keys()), (old.meta["filename"], old.layout, old.assets.keys()))
        self.assertEqual(read[victim].links.get("texts", {}), old.links.get("texts", {}))
        self.assertIn(name, read[victim].links["names"]["forms"])
        self.assertTrue(exchange.same(before, read[identity]))
        with self.assertRaisesRegex(exchange.Refused, "already published"):
            knowledge_subjects.move(trade, identity, 1, "Vrai nom du sujet", "physique/optique")

    def test_an_added_topic_takes_once_the_texts_written_before_it(self):
        trade = self.trade()
        catalogue = exchange.Catalogue(trade.current())
        dossiers = catalogue.dossiers()
        rows = [dict(row, since="") for row in title_acquisition.table(exchange.RELEASE, "placements.tsv")]
        keys = sorted(row["id"] for row in v1_titles.published(catalogue) if row["lang"] == "fr" and dossiers[row["id"]].meta["group"].startswith("medecine/"))
        rows.append(dict(group="health.new", placement="medecine/nouvelle-rubrique", domain_fr="Médecine", topic_fr="Nouvelle rubrique", since="2026-12-27"))
        seen = []

        def invoke(prompt, schema, *rest, usage, **options):
            data = json.loads(prompt)
            seen.append(data)
            new, old = next(t["number"] for t in data["topics"] if t["topic"] == "Nouvelle rubrique"), next(t["number"] for t in data["topics"] if t["topic"] != data["rows"][1]["topic"] and t["topic"] != "Nouvelle rubrique")
            return dict(moves=[dict(number=1, topic=new), dict(number=2, topic=old), dict(number=99, topic=new), dict(number=2, topic=99)])

        saved = []
        # Cut right after the first decision was saved, before its move.
        with patch.object(knowledge_subjects, "move", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            knowledge_subjects.sort(trade, catalogue, {}, rows, invoke, 9, lambda text: None, lambda placed: saved.append(json.loads(json.dumps(placed))), whole="")
        self.assertEqual(saved[-1][keys[0]], dict(to="medecine/nouvelle-rubrique", since="2026-12-27", revision=dossiers[keys[0]].revision))
        # An edition that nobody read never moves on an earlier opinion. The text is looked at again.
        stale, dropped = {**saved[-1], keys[0]: dict(saved[-1][keys[0]], revision=dossiers[keys[0]].revision - 1)}, []
        with patch.object(knowledge_subjects, "move", side_effect=AssertionError):
            again = knowledge_subjects.sort(trade, catalogue, stale, rows, lambda prompt, *rest, usage, **options: dropped.append(len(json.loads(prompt)["rows"])) or dict(moves=[]), 9, lambda text: None, whole="")
        self.assertEqual((dropped, again["moved"]), ([1], []))
        # After such a fall the present edition is read, and not the one that was loaded before.
        fresh, shown = json.loads(json.dumps(dossiers[keys[0]].entry)), []
        fresh["article"]["lead"] = "Une introduction plus récente."
        present = {**dossiers, keys[0]: unittest.mock.Mock(withdrawn=False, revision=dossiers[keys[0]].revision, meta=dossiers[keys[0]].meta, entry=fresh, title=dossiers[keys[0]].title, since=dossiers[keys[0]].since)}
        former = unittest.mock.Mock(dossiers=lambda only=None: dossiers)
        with patch.object(knowledge_subjects.Catalogue, "dossiers", lambda self, only=None: {only: present[only]} if only else present):
            knowledge_subjects.sort(trade, former, stale, rows, lambda prompt, *rest, usage, **options: shown.extend(row["text"] for row in json.loads(prompt)["rows"]) or dict(moves=[]), 9, lambda text: None, whole="")
        self.assertEqual(shown, ["Une introduction plus récente."])
        # The same between the opinion and its move: the text is counted as still to be looked at.
        class Between(type(catalogue)):
            def dossiers(self, only=None):
                found = super().dossiers(**(dict(only=only) if only else {}))
                return {only: unittest.mock.Mock(withdrawn=False, revision=found[only].revision + 1, meta=found[only].meta, entry=found[only].entry)} if only else found
        kept = {}
        with patch.object(knowledge_subjects, "move", side_effect=AssertionError), patch.object(knowledge_subjects, "Catalogue", Between):
            later = knowledge_subjects.sort(trade, catalogue, {}, rows, invoke, 1, lambda text: None, lambda placed: kept.update(now=dict(placed)), whole="")
        self.assertEqual((later["moved"], later["left"], keys[0] in kept["now"]), ([], len(keys) - min(len(keys), v1_subjects.BATCH) + 1, False))
        found = knowledge_subjects.sort(trade, exchange.Catalogue(trade.current()), saved[-1], rows, lambda *rest, **options: self.fail("asked twice"), 9, lambda text: None,
                                        lambda placed: saved.append(dict(placed)), whole="")
        read = exchange.Catalogue(trade.current()).dossiers()
        # A lost receipt asks nothing more. Another text that came by itself to the chosen place was read by nobody.
        decided, counted = {**saved[-1], keys[0]: dict(to="medecine/nouvelle-rubrique", since="2026-12-27", revision=dossiers[keys[0]].revision)}, []
        silent = lambda prompt, *rest, usage, **options: counted.append(len(json.loads(prompt)["rows"])) or dict(moves=[])
        knowledge_subjects.sort(trade, exchange.Catalogue(trade.current()), decided, rows, silent, 9, lambda text: None, whole="")
        self.assertEqual(counted, [])
        article = read[keys[0]].entry["article"]
        article["versions-test"] = read[keys[0]].entry["versions"][-1]["versions-test"] = 1
        for changed in (dict(lead="Un autre texte."), dict(facts=[*article["facts"], dict(label="Un fait de plus")]), {"versions-test": True}):
            with patch.dict(article, changed), patch.object(knowledge_subjects.Catalogue, "dossiers", lambda self, only=None: {only: read[only]} if only else read):
                knowledge_subjects.sort(trade, exchange.Catalogue(trade.current()), decided, rows, silent, 9, lambda text: None, whole="")
        self.assertEqual(counted, [1, 1, 1])
        del article["versions-test"], read[keys[0]].entry["versions"][-1]["versions-test"]
        # The same when it comes at the very moment of the move, which then finds the place already taken.
        other = unittest.mock.Mock(title=read[keys[0]].title, meta=read[keys[0]].meta, entry=dict(read[keys[0]].entry, article=dict(read[keys[0]].entry["article"], lead="Un autre texte.")))
        with patch.object(knowledge_subjects, "move", return_value=other), patch.object(knowledge_subjects.Catalogue, "dossiers", lambda self, only=None: {only: dossiers[only]} if only else dossiers):
            during = knowledge_subjects.sort(trade, catalogue, {}, rows, invoke, 1, lambda text: None, whole="")
        self.assertEqual((during["moved"], during["left"]), ([], len(keys) - min(len(keys), v1_subjects.BATCH) + 1))
        # Only the added topic takes a text. Its words, translated title, address and earlier editions stay.
        self.assertEqual((found["moved"], found["left"], set(saved[-1])), ([dossiers[keys[0]].title], 0, set(keys)))
        self.assertEqual({key for key in dossiers if read[key].meta["group"] != dossiers[key].meta["group"]}, {keys[0]})
        self.assertEqual((read[keys[0]].meta["group"], read[keys[0]].revision), ("medecine/nouvelle-rubrique", dossiers[keys[0]].revision + 1))
        self.assertEqual((read[keys[0]].entry["article"]["sections"], read[keys[0]].meta["filename"]), (dossiers[keys[0]].entry["article"]["sections"], dossiers[keys[0]].meta["filename"]))
        self.assertTrue(exchange.continues(dossiers[keys[0]], read[keys[0]]))
        # A later topic is compared again, and an older one never takes the text back.
        later = [*rows, dict(group="health.later", placement="medecine/plus-tard", domain_fr="Médecine", topic_fr="Plus tard", since="2027-01-01")]
        again = knowledge_subjects.sort(trade, exchange.Catalogue(trade.current()), saved[-1], later,
                                        lambda prompt, schema, *rest, usage, **options: dict(moves=[dict(number=n, topic=next(t["number"] for t in json.loads(prompt)["topics"] if t["topic"] == "Nouvelle rubrique")) for n in (1, 2)]), 9, lambda text: None, whole="")
        self.assertEqual((again["asked"], again["moved"]), (1, []))
        # A topic older than the text was already offered to it. Nothing is asked.
        ancient = [dict(row, since="2000-01-02" if row["since"] else "") for row in rows]
        none = knowledge_subjects.sort(trade, exchange.Catalogue(trade.current()), {}, ancient, lambda *rest, **options: self.fail("asked"), 9, lambda text: None, whole="")
        self.assertEqual((none["asked"], none["left"]), (0, 0))
        # An English title stays with the same title.
        base = dossiers[keys[1]]
        entry = json.loads(json.dumps(base.entry))
        entry["article"]["variants"] = {"title": [dict(lang="en", value="An English title", revision=base.revision)]}
        translated = unittest.mock.Mock(identity=base.identity, entry=entry, assets={}, links={}, meta=base.meta, layout=None, title=base.title)
        with patch.object(knowledge_subjects, "pack", lambda identity, entry, **fields: entry["article"]["variants"]):
            self.assertEqual(knowledge_subjects.retitled(translated, base.title, "medecine/essai"), {"title": [dict(lang="en", value="An English title", revision=base.revision + 1)]})
            self.assertEqual(knowledge_subjects.retitled(translated, "Un autre titre", "medecine/essai"), {})
        # A topic in use outside the plan is offered too, with its name.
        names = {row["placement"]: row["topic_fr"] for row in knowledge_subjects.topics(rows, dossiers)}
        self.assertEqual((names["geographie/montagnes"], len(names)), ("Montagnes", len(set(names))))

    def test_a_knowledge_that_a_question_waits_for_comes_first(self):
        self.call("K02", FOUNDER, titles=["Levure", "Enzyme"], at=int(time.time()) - 200)
        service = self.service()
        service.store(lambda ctx: v1_titles.join(ctx, "need-1", "PageRank", "Le principe du PageRank.", meaning="Un algorithme de classement de pages."))
        done = []
        service = self.service(acquire=lambda row: done.append(row["title"]) or dict(article="a", seconds=1, tokens=1))
        service.step_write()
        self.assertEqual(done, ["PageRank"])
        started = self.call("K01", FOUNDER)["items"]
        key = next(row["id"] for row in started if row["status"] == "queued")

        def cut(ctx):
            row = ctx.get(v1_titles.KIND, key)
            ctx.save(v1_titles.KIND, key, dict(row, status="running", holder="gone"), row["revision"])
            v1_titles.join(ctx, "need-2", "QUIC", "Le principe de QUIC.", meaning="Un protocole de transport.")
        service.store(cut)
        self.assertEqual(service.next()["id"], key)  # What is already paid still comes before.
        # A normal stop of the service puts the text back in the queue. It is still the first of the next start.

        def stopped(row):
            service.closing.set()
            raise exchange.Later("the service is closing")
        service = self.service(acquire=stopped)
        service.step_write()
        row = next(row for row in self.call("K01", FOUNDER)["items"] if row["id"] == key)
        self.assertEqual((row["status"], self.service().next()["id"]), ("queued", key))

    def test_an_illustrated_text_keeps_its_image_under_its_right_title(self):
        trade = self.trade()
        old = next(d for d in exchange.Catalogue(trade.current()).dossiers().values() if "diagram.json" in d.assets)
        knowledge_subjects.move(trade, old.identity, old.revision, "Vrai nom du sujet", old.meta["group"])
        new = exchange.Catalogue(trade.current()).dossiers()[old.identity]
        self.assertEqual((new.title, new.assets["diagram.png"]), ("Vrai nom du sujet", old.assets["diagram.png"]))

    def test_two_annexes_of_one_document_are_two_sources(self):
        from knowledge_losses import compare
        source = lambda title, url="https://example.invalid/doc": dict(title=title, url=url, locator="x — y")
        record = lambda *rows: dict(lead="Texte.", sections=[], facts=[], relations=[], sources=list(rows), slug="a", title="A")
        old = record(source("Annexe 1"), source("Annexe 2"), source("Page", "https://example.invalid/page"))
        self.assertIn("Annexe 2", " ".join(compare(old, record(source("Annexe 1"), source("Annexe 3"), source("Page relue", "https://example.invalid/page")))))
        self.assertEqual(compare(old, record(source("Annexe 1"), source("Annexe 2"), source("Page relue", "https://example.invalid/page"))), [])

    def test_a_published_title_is_refused_before_any_cost(self):
        title = next(iter(exchange.Catalogue(exchange.RELEASE).entries.values()))[1]["article"]["title"]
        with self.assertRaisesRegex(Stop, "already published"):
            self.acquire(title, lambda *args, **options: self.fail("a turn was paid"))

    def test_the_code_folder_stays_the_same(self):
        def seal():
            if not (APP.parent / ".git").exists():
                # verify-v1 supplies the exact application archive without a Git index.
                from hashlib import sha256
                return {str(p.relative_to(APP)): (p.stat().st_mode, sha256(p.read_bytes()).digest())
                        for child in APP.iterdir() if child.name not in {"var", "vendor"}
                        for p in (child.rglob("*") if child.is_dir() else [child]) if p.is_file()}
            files = sp.run(["git", "ls-files", "-s", "app"], cwd=APP.parent, capture_output=True, check=True).stdout
            return files, sp.run(["git", "status", "--porcelain", "--", "app/catalogue", "app/src"], cwd=APP.parent, capture_output=True, check=True).stdout

        before = seal()
        self.acquire("Sujet hors programme", model())
        self.assertEqual(seal(), before)


if __name__ == "__main__":
    unittest.main()

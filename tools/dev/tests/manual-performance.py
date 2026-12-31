"""Small offline checks only. Never copy a real edition or launch a measurement."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from threading import Event
from pathlib import Path
from types import SimpleNamespace
import contextlib
import io
import os
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "checks"))
import manual_performance as guard
import operations as measures
import knowledge_service
import v1_titles


class Approval(unittest.TestCase):
    def test_refuse_automatic_or_redirected_calls(self):
        for args in ([], ["--knowledges", "2000"], ["--manual"], ["--only", "exchange"],
                     ["--place", "/tmp", "--step", "send"],
                     ["--manual", "--only", "reading", "--folder", "/srv/persist"],
                     ["--manual", "--only", "reading", "--knowledges", "2001"]):
            with self.subTest(args=args), patch.object(sys, "argv", ["measure", *args]), \
                    contextlib.redirect_stderr(io.StringIO()), patch.object(guard, "run") as run:
                with self.assertRaises(SystemExit):
                    measures.main()
                run.assert_not_called()
        with patch.object(sys.stdin, "isatty", return_value=False), self.assertRaises(SystemExit):
            guard.confirm("exchange", 0)

    def test_manual_confirmation_is_bound_to_the_run(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(sys.stdin, "isatty", return_value=True), \
                patch.object(sys.stdout, "isatty", return_value=True), patch.object(guard.secrets, "token_hex", return_value="b12215"):
            with patch("builtins.input", return_value="old"), self.assertRaises(SystemExit):
                guard.confirm("management", 0)
            with patch("builtins.input", return_value="b12215"):
                guard.confirm("reading", 2000)
                with patch.dict(os.environ, CI="true"), self.assertRaises(SystemExit):
                    guard.confirm("reading", 0)

    def test_wrong_host_or_production_never_gets_a_fixture(self):
        for host, env in (("web", {}), ("forge", {"OS_KNOWLEDGE_ORIGIN":"production"}),
                          ("forge", {"OS_PRIVATE_HOME":"/srv/persist/data/instance"})):
            with self.subTest(host=host, env=env), patch.dict(os.environ, env, clear=True), \
                    patch.object(guard.socket, "gethostname", return_value=host), \
                    patch.object(guard, "confirm") as ask, patch.object(guard, "supervise") as run:
                with self.assertRaisesRegex(SystemExit, "FORGE"):
                    guard.run(SimpleNamespace(only="reading", knowledges=0), Mock())
                ask.assert_not_called()
                run.assert_not_called()


class Pause(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.place = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.home = self.place / "instance"
        self.home.mkdir()
        self.marker = self.place / "stopped"
        self.marker.touch()
        self.sign = self.home / v1_titles.SIGN
        self.sign.write_text('{"stopped":true}')
        for name, value in (("HOME", self.home), ("PLACE", self.place), ("RESTS", self.marker)):
            stack.enter_context(patch.object(guard.forge, name, value))
        self.store = stack.enter_context(patch.object(knowledge_service.Service, "store", return_value=False))

    def test_pause_must_be_known_and_no_active_job_may_remain(self):
        self.marker.unlink()
        with self.assertRaises(SystemExit), guard.quiet_service():
            self.fail("missing marker")
        self.marker.touch()
        self.sign.write_text("{}")
        with self.assertRaises(SystemExit), guard.quiet_service():
            self.fail("no stop receipt")
        self.sign.write_text('{"stopped":true}')
        self.store.return_value = True
        with self.assertRaises(SystemExit), guard.quiet_service():
            self.fail("running title")
        self.assertTrue(self.store.call_args.kwargs["readonly"])

    def test_writer_and_manual_measurement_exclude_each_other(self):
        service = knowledge_service.Service(self.home)
        with service.alone("write"), self.assertRaises(SystemExit), guard.quiet_service():
            self.fail("admitted beside a writer")
        with guard.quiet_service():
            self.assertFalse(guard.forge.runs())
            self.assertEqual(guard.forge.stop(), "OS rests")
            for role in ("write", "exchange", "both"):
                with self.assertRaises(SystemExit), service.alone(role):
                    self.fail("a service entered")
            with patch.object(guard.forge, "pace") as pace, patch.object(guard.forge.sp, "Popen") as launch:
                with self.assertRaises(SystemExit):
                    guard.forge.start()
                launch.assert_not_called()
                pace.assert_not_called()
        self.assertTrue(self.marker.is_file())
        with service.alone("both"):
            self.assertTrue(guard.forge.runs())
        with patch.object(guard.forge, "pace"), patch.object(guard.forge, "writer_locked", return_value=True):
            with self.assertRaisesRegex(SystemExit, "Another writer"):
                guard.forge.start()
        self.assertTrue(self.marker.exists())

    def test_only_the_started_process_holding_both_roles_can_lift_the_pause(self):
        service = knowledge_service.Service(self.home)
        with service.alone("write"):
            self.assertFalse(guard.forge.holds_roles(os.getpid()))
        with patch.object(guard.forge, "pace"), patch.object(guard.forge, "environment", return_value={}), \
                patch.object(guard.forge.sp, "Popen") as launch, patch.object(guard.forge.time, "sleep"):
            child = launch.return_value
            child.poll.return_value = None
            child.pid = -1
            with patch.object(guard.forge, "writer_locked", return_value=False), service.alone("both"):
                with self.assertRaises(SystemExit):
                    guard.forge.start()
                child.terminate.assert_called_once()
                self.assertTrue(self.marker.exists())
                self.assertFalse((self.place / "service.pid").exists())
                child.pid = os.getpid()
                self.assertEqual(guard.forge.start(), "OS started")
                self.assertEqual((self.place / "service.pid").read_text(), str(child.pid))
        self.assertFalse(self.marker.exists())

    def test_stop_during_start_is_not_lost_and_recovery_cannot_override_it(self):
        entered, release, stopping = Event(), Event(), Event()

        def preparing():
            entered.set()
            self.assertTrue(release.wait(3))

        def stopping_now():
            stopping.set()
            return guard.forge.stop()

        with patch.object(guard.forge, "prepared", side_effect=preparing), ThreadPoolExecutor(2) as pool, \
                patch.object(guard.forge, "launch_service", return_value="OS started") as launch:
            startup = pool.submit(guard.forge.start)
            self.assertTrue(entered.wait(2))
            stop = pool.submit(stopping_now)
            try:
                self.assertTrue(stopping.wait(2))
                with self.assertRaises(TimeoutError):
                    stop.result(timeout=.05)
            finally:
                release.set()
            self.assertEqual(startup.result(), "OS started")
            self.assertEqual(stop.result(), "OS rests")
            self.assertTrue(self.marker.exists())
            self.assertIsNone(guard.forge.start(automatic=True))
            launch.assert_called_once()

    def test_failed_preflight_or_spawn_preserves_stop_and_allows_later_checks(self):
        with patch.object(guard.forge, "pace") as pace, patch.object(guard.forge, "environment", return_value={}), \
                patch.object(guard.forge.sp, "Popen", side_effect=OSError("spawn failed")) as launch:
            pace.side_effect = ValueError("unavailable")
            with self.assertRaises(ValueError):
                guard.forge.start()
            launch.assert_not_called()
            self.assertTrue(self.marker.is_file())
            pace.side_effect = None
            with self.assertRaises(OSError):
                guard.forge.start()
            launch.assert_called_once()
            self.assertTrue(self.marker.is_file())
        with guard.quiet_service():
            pass

    def test_small_child_exits_before_locks_and_directory_are_released(self):
        def tiny(directory, args):
            self.assertTrue(self.marker.is_file())
            with self.assertRaises(SystemExit), guard.quiet_service():
                self.fail("admitted a second run")
            return [sys.executable, "-IB", "-c",
                    "from pathlib import Path; import os; (Path(os.environ['TMPDIR'])/'count').write_text('2')"]

        with patch.object(guard, "location"), patch.object(guard, "confirm"), patch.object(guard, "capacity"), \
                patch.object(guard, "SCRATCH", self.place), patch.object(guard.signal, "signal"), \
                patch.object(guard.os, "umask"):
            self.assertEqual(guard.run(SimpleNamespace(only="reading", knowledges=0), tiny), 2)
        self.assertTrue(self.marker.exists())
        self.assertFalse(list(self.place.glob("os-operations-*")))
        with guard.quiet_service():
            pass

    def test_interruption_during_spawn_still_reaps_the_group(self):
        handlers = {}
        child = Mock(pid=1234)

        def spawn(*args, **kwargs):
            handlers[signal.SIGTERM]()
            return child

        with patch.object(guard, "location"), patch.object(guard, "confirm"), patch.object(guard, "capacity"), \
                patch.object(guard, "SCRATCH", self.place), patch.object(guard.os, "umask"), \
                patch.object(guard.signal, "signal", side_effect=handlers.__setitem__), \
                patch.object(guard.subprocess, "Popen", side_effect=spawn), patch.object(guard.os, "killpg") as kill:
            with self.assertRaisesRegex(SystemExit, "interrupted"):
                guard.run(SimpleNamespace(only="reading", knowledges=0), Mock())
            kill.assert_called_once_with(child.pid, signal.SIGKILL)
            child.wait.assert_called_once_with()
        self.assertTrue(self.marker.exists())
        self.assertFalse(list(self.place.glob("os-operations-*")))

    def test_interruption_disposes_only_the_fixture_and_does_not_resume(self):
        def fail(command, env, check_interruption):
            (Path(env["TMPDIR"]) / "partial").touch()
            raise KeyboardInterrupt
        with patch.object(guard, "location"), patch.object(guard, "confirm"), patch.object(guard, "capacity"), \
                patch.object(guard, "SCRATCH", self.place), patch.object(guard, "supervise", side_effect=fail), \
                patch.object(guard.signal, "signal"), patch.object(guard.os, "umask"), self.assertRaises(KeyboardInterrupt):
            guard.run(SimpleNamespace(only="reading", knowledges=0), Mock())
        self.assertTrue(self.marker.is_file())
        self.assertFalse(list(self.place.glob("os-operations-*")))
        with guard.quiet_service():
            pass


class Monitor(unittest.TestCase):
    def test_unknown_pressure_or_busy_host_aborts(self):
        with patch.object(guard.heavy, "inside", return_value=True), patch.object(guard.host_room, "refusal") as reason, \
                patch.object(guard.host_room, "waiting") as pressure, patch.object(guard.shutil, "disk_usage") as disk, \
                patch.object(guard.host_room, "memory") as memory:
            for reason.return_value, pressure.return_value, disk.return_value.free, memory.return_value in (
                    (None, None, guard.RESERVE, 4096), ("busy", 90, guard.RESERVE, 4096),
                    (None, 0, 0, 4096), (None, 0, guard.RESERVE, guard.HEADROOM_MIB - 1)):
                with self.assertRaises(SystemExit):
                    guard.capacity()

    def test_monitor_terminates_only_the_disposable_group_on_overload(self):
        with patch.object(guard, "capacity", side_effect=[None, SystemExit("busy")]), \
                patch.object(guard.subprocess, "Popen") as launch, patch.object(guard.os, "killpg") as kill:
            child = launch.return_value
            child.wait.side_effect = [subprocess.TimeoutExpired("tiny", 1), -9]
            with self.assertRaisesRegex(SystemExit, "busy"):
                guard.supervise(["example"], {}, Mock())
            self.assertTrue(launch.call_args.kwargs["start_new_session"])
            kill.assert_called_once_with(child.pid, signal.SIGKILL)
            self.assertEqual(child.wait.call_count, 2)


class Selection(unittest.TestCase):
    def test_select_one_group_without_repeating_unrelated_work(self):
        for group in measures.LIMITS:
            with self.subTest(group=group), tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
                events = {name: stack.enter_context(patch.object(measures, name)) for name in
                          ("Site", "reading", "references", "renewed", "management", "measure_exchange")}
                measures.selected(group, Mock(), {}, Path(tmp), {})
                used = {name for name, fn in events.items() if fn.called}
                self.assertEqual(used, {"exchange": {"measure_exchange"},
                                       "reading": {"Site", "reading", "renewed"},
                                       "management": {"Site", "references", "management"}}[group])


if __name__ == "__main__":
    unittest.main()

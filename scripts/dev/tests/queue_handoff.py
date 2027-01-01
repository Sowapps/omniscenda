"""Exercise finite campaign handoff with simulated OS, clocks and submission."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

# Give this test module a distinct name from the command when run with -I.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import queue_handoff as handoff


class HandoffTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(patch.stopall)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "next.json"
        self.marker = self.path.with_name("stopped")
        patch.object(handoff, "POLL_SECONDS", 5).start()
        self.now = 100
        self.spec = dict(name="next", until=180, recover=[], waves=[["Synthetic title"]])
        self.path.write_text(json.dumps(self.spec), encoding="utf-8")
        self.prior = dict(started=60, batches=[{"at":80}], ids=["first"], admitted=["Prior"], excluded=[], status="supplied", cursor=1, spec=dict(until=170, waves=[["Prior"]]))
        self.record_patch = patch.object(handoff, "records", return_value=(self.prior, None))
        self.records = self.record_patch.start()
        patch.object(handoff, "connect", side_effect=AssertionError("Live OS store")).start()
        patch.object(handoff.forge, "RESTS", self.marker).start()
        self.runs = patch.object(handoff.forge, "runs", return_value=True).start()
        self.roles = patch.object(handoff.forge, "holds_roles", return_value=True).start()
        self.sign = patch.object(handoff.titles, "last_sign", side_effect=lambda home: {
            "pid": 42, "seen": int(self.now), "campaignVersion": 1,
        }).start()
        patch.object(handoff, "time", Mock(time=lambda: self.now, monotonic=lambda: self.now,
                                           sleep=self.advance)).start()
        self.child = Mock(returncode=0)
        self.child.communicate.return_value = ('{"name":"next","intake":"active"}', "")
        self.popen = patch.object(handoff.subprocess, "Popen").start()
        self.popen.return_value.__enter__.return_value = self.child

    def advance(self, seconds):
        self.now += seconds

    def cli(self, *args):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = handoff.main(["prior", str(self.path), "--max-wait", "12", *args])
        return code, out.getvalue(), err.getvalue()

    def test_inspection_is_read_only_even_when_ready_or_paused(self):
        self.marker.touch()
        code, out, err = self.cli("--inspect")
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(json.loads(out)["paused"])
        self.assertEqual(json.loads(out)["result"], "ready")
        self.popen.assert_not_called()
        self.runs.assert_not_called()
        self.records.return_value = (self.prior | {"status": "active", "cursor": 0}, None)
        self.assertEqual(json.loads(self.cli("--inspect")[1])["remainingWaves"], 1)
        self.popen.assert_not_called()

    def test_repeated_title_from_previous_intake_or_recovery_refuses(self):
        for first in ({"waves": [["Synthetic title"]]},
                      {"recover": [{"title": "Synthetic title"}]}):
            self.records.return_value = (self.prior | {"spec": self.prior["spec"] | first}, None)
            for mode in ("--inspect", "--submit"):
                self.assertIn("repeats a title", self.cli(mode)[2])
        self.popen.assert_not_called()

    def test_exclusions_are_reconciled_without_counting_them_as_admissions(self):
        for reason in ("Already open", handoff.titles.already("PRIOR"), handoff.titles.OTHER_EDITION):
            skipped = [{"title": "Prior", "reason": reason}]
            self.records.return_value = (self.prior | dict(ids=[], admitted=[], excluded=skipped), None)
            state = json.loads(self.cli("--submit")[1])
            self.assertEqual((state["admitted"], state["excluded"]), (0, skipped))
        self.popen.reset_mock()
        for change in (dict(admitted=["Different"]), dict(ids=[], admitted=[]),
                       dict(ids=[], admitted=[], excluded=[{"title":"Prior", "reason":"Unknown"}])):
            self.records.return_value = self.prior | change, None
            self.assertIn("reconciliation", self.cli("--submit")[2])
        self.popen.assert_not_called()

    def test_concurrent_handoff_refuses_before_submission(self):
        with self.marker.with_name("queue-handoff.lock").open("a") as lock:
            handoff.fcntl.flock(lock, handoff.fcntl.LOCK_EX)
            self.assertIn("already active", self.cli("--submit")[2])
        self.popen.assert_not_called()

    def test_simulation_validates_without_observing_os(self):
        for args in ((), ("--dry-run",)):
            code, out, err = self.cli(*args)
            self.assertEqual((code, err), (0, ""))
            self.assertEqual(json.loads(out)["result"], "valid-specification")
        self.records.assert_not_called()
        self.sign.assert_not_called()
        self.popen.assert_not_called()

    def test_campaign_records_are_read_in_one_readonly_snapshot(self):
        db = Mock()
        context = Mock()
        context.get.side_effect = [self.prior, None, {"title": "Prior"}]
        with patch.object(handoff, "connect", return_value=db) as connect, \
                patch.object(handoff, "Context", return_value=context):
            self.record_patch.stop()
            self.assertEqual(handoff.records("prior", "next"), (self.prior, None))
        connect.assert_called_once_with(handoff.forge.HOME, readonly=True)
        db.execute.assert_called_once_with("BEGIN")
        db.close.assert_called_once()
        self.assertEqual([call.args for call in context.get.call_args_list],
                         [(handoff.KIND, "prior"), (handoff.KIND, "next"), (handoff.titles.KIND, "first")])
        self.assertTrue(all(call.kwargs == {"optional": True} for call in context.get.call_args_list[:2]))

    def test_invalid_inputs_are_refused_before_any_os_access(self):
        for change in (dict(recover=[{"id": "unfinished"}]), dict(until=True), dict(until=100),
                       dict(name="prior"), dict(name="--help"), dict(waves=[]),
                       dict(waves=[["Synthetic title"], ["SYNTHETIC TITLE"]])):
            with self.subTest(change=change):
                self.path.write_text(json.dumps(self.spec | change), encoding="utf-8")
                self.assertEqual(self.cli()[0], 1)
        self.path.write_text('{"recover":["unfinished"],"recover":[]}', encoding="utf-8")
        self.assertIn("repeated JSON fields", self.cli()[2])
        self.records.assert_not_called()
        self.popen.assert_not_called()

    def test_supplied_releases_one_immutable_submission_before_delivery(self):
        pending = self.prior | {"status": "active", "cursor": 0}
        observations = iter([(pending, None), (self.prior, None)])

        def observe(previous, following):
            self.path.write_text("changed after validation", encoding="utf-8")
            return next(observations)

        def launch(command, *, pass_fds, **kwargs):
            self.assertEqual(command[:2], [sys.executable, "-IB"])
            self.assertEqual(command[2:5], [str(handoff.forge.ROOT / "scripts/dev/knowledges.py"),
                                           "campaign", "submit"])
            self.assertEqual(command[5], f"/proc/self/fd/{pass_fds[0]}")
            self.assertEqual(json.loads(os.pread(pass_fds[0], 4096, 0)), self.spec)
            return self.popen.return_value

        self.records.side_effect = observe
        self.popen.side_effect = launch
        code, out, err = self.cli("--submit")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads(out)["result"], "registered")
        self.assertEqual(self.records.call_count, 2)
        self.assertEqual(self.roles.call_count, 2)
        self.popen.assert_called_once()
        self.child.communicate.assert_called_once_with(timeout=7)

    def test_unknown_expired_or_inconsistent_predecessor_refuses(self):
        for prior in (None, self.prior | {"status": "expired", "cursor": 0},
                      self.prior | {"cursor": 0}):
            with self.subTest(prior=prior):
                self.records.return_value = prior, None
                self.assertEqual(self.cli("--submit")[0], 1)
        self.popen.assert_not_called()

    def test_wait_is_bounded_even_when_prior_remains_active(self):
        self.records.return_value = self.prior | {"status": "active", "cursor": 0}, None
        self.assertIn("time limit reached", self.cli("--submit")[2])
        self.assertEqual(self.now, 112)
        self.assertEqual(self.records.call_count, 3)
        self.popen.assert_not_called()

    def test_pause_between_observation_and_submission_refuses(self):
        def paused(previous, following):
            self.marker.touch()
            return self.prior, None

        self.records.side_effect = paused
        self.assertIn("OS is paused", self.cli("--submit")[2])
        self.assertIn("OS is paused", self.cli("--submit")[2])
        self.records.assert_called_once()
        self.popen.assert_not_called()

    def test_running_service_requires_current_matching_role_owner(self):
        self.roles.return_value = False
        self.assertIn("Cannot confirm", self.cli("--submit")[2])
        self.roles.return_value = True
        self.sign.side_effect = None
        self.sign.return_value = {"seen": -200, "pid": 42, "campaignVersion": 1}
        self.assertIn("Cannot confirm", self.cli("--submit")[2])
        self.popen.assert_not_called()

    def test_uncertain_submission_is_not_retried_and_repeat_checks_exact_spec(self):
        for failure in (subprocess.TimeoutExpired("synthetic", 12), KeyboardInterrupt()):
            with self.subTest(failure=failure):
                self.child.communicate.side_effect = failure
                self.assertIn("outcome is uncertain", self.cli("--submit")[2])
                self.popen.assert_called_once()
                self.child.kill.assert_called_once()
                self.popen.reset_mock()
                self.child.kill.reset_mock()
        self.now = self.spec["until"]
        self.records.return_value = self.prior, {"spec": self.spec, "status": "expired", "started": 95}
        self.assertEqual(json.loads(self.cli("--submit")[1]),
                         {"result": "already-registered", "name": "next", "intake": "expired",
                          "previous": "prior", "admitted": 1, "excluded": []})
        self.records.return_value = self.prior, {"spec": self.spec | {"until": 181}, "status": "active"}
        self.assertIn("different specification", self.cli("--submit")[2])
        self.popen.assert_not_called()

    def test_matching_successor_needs_reconciled_earlier_intake_even_after_expiry(self):
        successor = {"spec": self.spec, "status": "supplied", "started": 90}
        self.now = 200
        for prior in (None, self.prior | {"status":"active"}, self.prior | {"batches":[{"at":95}]},
                      self.prior | {"admitted":["Wrong"]}, self.prior | {"cursor":0}):
            self.records.return_value = prior, successor
            self.assertEqual(self.cli("--inspect")[0], 1)
            self.assertEqual(self.cli("--submit")[0], 1)
        for change in ({"started": 180}, {"started":181}, {"status":"unexpected"}):
            self.records.return_value = self.prior, successor | change
            self.assertIn("Inconsistent recorded", self.cli("--inspect")[2])
        mismatch = [{"title":"Prior", "reason":handoff.titles.already("Different")}]
        self.records.return_value = self.prior | dict(ids=[], admitted=[], excluded=mismatch), successor
        self.assertIn("reconciliation", self.cli("--submit")[2])
        skipped = [{"title":"Prior", "reason":"Already open"}]
        self.records.return_value = self.prior | dict(ids=[], admitted=[], excluded=skipped), successor
        self.assertEqual(json.loads(self.cli("--inspect")[1])["excluded"], skipped)
        self.popen.assert_not_called()

    def test_os_rejection_and_unusable_receipt_end_without_resending(self):
        self.child.returncode = 1
        for error, expected in (("Campaign name already used", "Campaign name already used"),
                                ("Campaign not submitted. Start the intended OS service first.",
                                 "final service or pause check")):
            with self.subTest(error=error):
                self.child.communicate.return_value = "", error
                self.assertIn(expected, self.cli("--submit")[2])
                self.popen.assert_called_once()
                self.popen.reset_mock()
        self.child.returncode = 0
        self.child.communicate.return_value = '{"name":"next"}', ""
        self.assertIn("no matching receipt", self.cli("--submit")[2])
        self.popen.assert_called_once()


if __name__ == "__main__":
    unittest.main()

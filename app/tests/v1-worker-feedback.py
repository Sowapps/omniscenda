"""Exercise legacy worker conclusions with a disposable journal and offline doubles."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))

import v1_feedback
import worker


PRIVATE = "synthetic private evidence 689ad0c"
LEASE = "93d01fc9f59e40ce9acc9974be395442"
ROLES = {"discover": "worker", "source_decision": "validator", "submit": "author",
         "bind_source": "validator", "assess_link": "reviewer", "assess": "reviewer",
         "content_decision": "validator"}


def assignment(step, *, mode="live"):
    return dict(id=f"Q1-{step}", lease=LEASE, role=ROLES[step], status="running", step=step,
                seconds=10, mode=mode, context={"topic": PRIVATE, "passage": {"id": "evidence-1"}})


def receipt(step, status):
    return dict(id="Q1", version=12, status=status, step=step)


def assessment(verdict):
    return dict(verdict=verdict, supporting_evidence=["evidence-1"], contrary_evidence=[], rationale=PRIVATE)


class WorkerFeedbackTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="legacy-worker-feedback-")))
        self.home = self.root / "instance"
        self.home.mkdir(mode=0o700)
        self.db = self.home / "feedback" / "journal.sqlite3"
        self.console = self.enterContext(patch.object(worker, "call"))
        self.provider = self.enterContext(patch.object(worker, "live_reply"))
        self.progress = Mock()

    def run_step(self, job, source=None):
        return worker.process(self.home, job, source, {}, self.progress)

    def expect_calls(self, job, operation, *, usage=None, **data):
        key = dict(job=job["id"], lease=job["lease"])
        role = job["role"] if operation == "researchreply" else "worker"
        self.assertEqual(self.console.call_args_list, [
            call(self.home, job["role"], "researchauthorize", **key),
            call(self.home, role, operation, **key, usage=usage or {}, **data),
        ])

    def groups(self):
        groups = v1_feedback.summary(self.home)
        for row in groups:
            for attempt in row["attempts"]:
                self.assertRegex(attempt, r"^attempt-[0-9a-f]{64}$")
        data = self.db.read_bytes()
        for value in (PRIVATE, LEASE, "evidence-1"):
            self.assertNotIn(value.encode(), data)
        return {(row["role"], row["outcome"], row["category"], row["severity"]): row for row in groups}

    def test_application_run_preserves_receipts_and_records_empty_discovery(self):
        for name in ("data", "keys", "research"):
            (self.home / name).mkdir(mode=0o700)
        for role in worker.ROLES:
            (self.home / "keys" / f"{role}.key").touch(mode=0o600)
        (self.home / "research" / "disposable").write_bytes(b"fixture\n")
        config = dict(mode="fixture", policies={}, run={"dispatch_seconds": 10})
        source = {"topics": {PRIVATE: {"passages": []}}}
        job = assignment("discover", mode="fixture")
        reply = receipt("discover", "deferred")
        setup = {"revision": "synthetic-revision", "version": 10}
        self.console.side_effect = [setup, job, {"authorized": True}, reply]
        output = StringIO()
        with (patch.object(worker, "configure", return_value=(config, source)),
              patch.object(sys, "argv", ["worker.py", "run", "--home", str(self.home), "--once"]),
              redirect_stdout(output)):
            worker.main()
        self.assertEqual([json.loads(line) for line in output.getvalue().splitlines()], [
            {"ready": setup, "mode": "fixture"}, reply, {"stopped": True, "steps": 1},
        ])
        self.assertEqual(self.console.call_args_list, [
            call(self.home, "worker", "researchsetup", config=config, restart=True),
            call(self.home, "worker", "researchclaim"),
            call(self.home, "worker", "researchauthorize", job=job["id"], lease=LEASE),
            call(self.home, "worker", "researchreply", job=job["id"], lease=LEASE, report={"passages": []}, usage={}),
        ])
        self.provider.assert_not_called()
        self.assertEqual(set(self.groups()), {("worker", "insufficient", "insufficient-research", "medium")})

    def test_role_outcomes_use_legacy_reports_and_receipts(self):
        cases = (
            ("discover", {"passages": [{"text": PRIVATE}]}, "source_decision", "queued",
             "success", "completion", "info"),
            ("source_decision", {"verdict": "hold", "permitted_uses": [], "restrictions": [], "rationale": PRIVATE},
             "source_decision", "deferred", "insufficient", "access-limit", "medium"),
            ("submit", dict(subject="subject-1", subject_title=PRIVATE, subject_type="concept", predicate="scope",
                            claim=PRIVATE, evidence="evidence-1", locator="p1", uncertainty="none"),
             "assess", "paused", "success", "completion", "info"),
            ("bind_source", {"evidence": "evidence-1"}, "assess_link", "queued", "success", "completion", "info"),
            ("assess_link", assessment("supported"), "assess", "queued", "success", "completion", "info"),
            ("assess", assessment("insufficient"), "assess", "compared", "insufficient", "insufficient-research", "medium"),
            ("content_decision", dict(verdict="changes", assessment_id="sample", affected_subjects=["subject-1"],
                                      rationale=PRIVATE),
             "content_decision", "deferred", "insufficient", "coverage-gap", "medium"),
        )
        expected = {}
        for step, report, next_step, status, outcome, category, severity in cases:
            with self.subTest(step=step):
                self.console.reset_mock()
                self.provider.reset_mock()
                job = assignment(step)
                reply = receipt(next_step, status)
                self.console.side_effect = [{"authorized": True}, reply]
                self.provider.return_value = report
                self.assertIs(self.run_step(job), reply)
                self.expect_calls(job, "researchreply", report=report)
                if step == "bind_source":
                    self.provider.assert_not_called()
                else:
                    self.provider.assert_called_once()
                key = (job["role"], outcome, category, severity)
                expected[key] = expected.get(key, 0) + 1
        self.assertEqual({key: row["count"] for key, row in self.groups().items()}, expected)

    def test_source_transport_failure_remains_a_legacy_deferred_reply(self):
        job = assignment("discover")
        reply = receipt("discover", "deferred")
        report = {"passages": [], "diagnostics": [{"code": f"dns ({PRIVATE})"}]}
        self.console.side_effect = [{"authorized": True}, reply]
        self.provider.return_value = report
        self.assertIs(self.run_step(job), reply)
        self.expect_calls(job, "researchreply", report=report)
        self.assertEqual(set(self.groups()), {("worker", "failed", "error", "high")})

    def test_provider_failure_preserves_settlement_and_live_suspension(self):
        job = assignment("assess")

        def fail(_job, _policies, usage):
            usage["turns"] = 1
            raise RuntimeError(PRIVATE)

        self.provider.side_effect = fail
        self.console.side_effect = [{"authorized": True}, receipt("assess", "deferred")]
        with self.assertRaisesRegex(RuntimeError, r"^Live dispatch suspended\. Reconcile Q1-assess before restarting\.$"):
            self.run_step(job)
        self.expect_calls(job, "researchfailure", reason=PRIVATE, usage={"turns": 1})
        self.provider.assert_called_once()
        self.assertEqual(set(self.groups()), {("reviewer", "failed", "error", "high")})

    def test_denied_authorization_and_unconfirmed_failure_do_not_invoke_provider(self):
        job = assignment("source_decision")
        rejection = RuntimeError("Job superseded.")
        self.console.side_effect = [{"authorized": False}, rejection]
        with self.assertRaises(RuntimeError) as error:
            self.run_step(job)
        self.assertIs(error.exception, rejection)
        self.expect_calls(job, "researchfailure", reason="Assignment not authorized.")
        self.provider.assert_not_called()
        self.assertEqual(set(self.groups()), {("validator", "failed", "error", "high")})

    def test_lost_receipt_retries_only_settlement_and_new_claim_counts_separately(self):
        job = assignment("assess")
        report = assessment("supported")
        reply = receipt("content_decision", "queued")
        self.provider.return_value = report
        self.console.side_effect = [
            {"authorized": True}, subprocess.TimeoutExpired("private console", 12), reply,
            {"authorized": True}, reply,
        ]
        self.assertIs(self.run_step(job), reply)
        self.provider.assert_called_once()
        self.assertEqual(self.console.call_args_list[1], self.console.call_args_list[2])
        key = ("reviewer", "success", "completion", "info")
        self.assertEqual(self.groups()[key]["count"], 1)

        renewed = dict(job, lease="1" * 32)
        self.assertIs(self.run_step(renewed), reply)
        self.assertEqual(self.provider.call_count, 2)
        self.assertEqual(self.groups()[key]["count"], 2)

    def test_corrupt_journal_preserves_success_and_failure_without_replay(self):
        self.db.parent.mkdir(mode=0o700)
        self.db.touch(mode=0o600)
        self.db.write_bytes(b"corrupt disposable feedback file" * 100)
        original = self.db.read_bytes()
        job = assignment("assess")
        reply = receipt("content_decision", "queued")
        report = assessment("supported")
        self.provider.return_value = report
        self.console.side_effect = [{"authorized": True}, reply]
        stderr = StringIO()
        with redirect_stderr(stderr):
            self.assertIs(self.run_step(job), reply)
        self.expect_calls(job, "researchreply", report=report)
        self.provider.assert_called_once()
        self.assertEqual(stderr.getvalue(), "Local research feedback could not be recorded.\n")

        self.console.reset_mock()
        self.provider.reset_mock()
        self.console.side_effect = [{"authorized": True}, receipt("assess", "deferred")]
        self.provider.side_effect = RuntimeError(PRIVATE)
        with redirect_stderr(stderr), self.assertRaisesRegex(RuntimeError, "Live dispatch suspended"):
            self.run_step(job)
        self.expect_calls(job, "researchfailure", reason=PRIVATE)
        self.provider.assert_called_once()
        self.assertEqual(self.db.read_bytes(), original)
        self.assertEqual(stderr.getvalue(), "Local research feedback could not be recorded.\n" * 2)

    def test_feedback_symlink_does_not_write_to_another_instance(self):
        neighbor = self.root / "neighbor"
        neighbor.mkdir(mode=0o700)
        self.db.parent.symlink_to(neighbor, target_is_directory=True)
        job = assignment("assess")
        reply = receipt("content_decision", "queued")
        self.provider.return_value = assessment("supported")
        self.console.side_effect = [{"authorized": True}, reply]
        with redirect_stderr(StringIO()) as stderr:
            self.assertIs(self.run_step(job), reply)
        self.assertEqual(list(neighbor.iterdir()), [])
        self.assertEqual(stderr.getvalue(), "Local research feedback could not be recorded.\n")


if __name__ == "__main__":
    unittest.main()

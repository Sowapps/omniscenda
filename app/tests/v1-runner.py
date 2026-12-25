"""Offline checks for a single V1 acquisition runner generation."""
from copy import deepcopy
from pathlib import Path
import sys
from threading import Event
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
from live_provider import live_provider
from v1_core import Problem
from v1_runner import Runner


NOW = 100
JOB = "synthetic-job"
ATTEMPT = "synthetic-attempt"
RESERVATION = "synthetic-reservation"


class Application:
    def __init__(self, mode="synthetic", actions=None):
        self.calls = []
        self.failure = None
        self.change = None
        self.sources = [
            {"evidenceId": "evidence-1", "revision": 1, "edition": "edition-1", "upstreamId": "upstream-1"},
            {"evidenceId": "evidence-2", "revision": 2, "edition": "edition-2", "upstreamId": "upstream-2"},
        ]
        self.reservation = {"id": RESERVATION, "revision": 2, "attemptId": ATTEMPT, "status": "reserved",
                            "expiresAt": NOW + 60, "provider": live_provider(), "unit": "tokens", "amount": 25}
        self.job = {
            "id": JOB, "domain": "general", "revision": 1, "kind": "acquisition", "status": "queued",
            "windowStart": NOW - 10, "windowEnd": NOW + 70, "provider": live_provider(),
            "roleRevisions": {"worker": 3},
            "attempts": [{"id": ATTEMPT, "reservationId": RESERVATION, "status": "queued"}],
        }
        self.mandate = {
            "worker": "synthetic-worker", "job": self.job, "reservation": self.reservation, "mode": mode,
            "actions": actions if actions is not None else ["A27", "W09", "W07", "W08", "A10", "A18", "W10"],
            "sources": self.sources, "accessBasis": "evidence-1", "edition": "edition-1",
            "topic": "Synthetic topic", "scope": "Synthetic scope",
            "settings": {"roleRevisions": {"worker": 3}, "model": "sample-model", "effort": "low",
                         "seconds": 20, "instructions": "Check the provided passages."},
        }

    def __call__(self, operation, body, token):
        self.calls.append((operation, deepcopy(body), token))
        if self.failure:
            self.failure(operation, body)
        receipt = self.reply(operation, body)
        if self.change:
            receipt = self.change(operation, deepcopy(receipt))
        return deepcopy(receipt)

    def reply(self, operation, body):
        binding = {key: body[key] for key in ("id", "revision", "attemptId", "generation") if key in body}
        if operation == "W06":
            return self.mandate
        if operation == "A27":
            if self.job["status"] != "queued":
                raise Problem(409, "Attempt consumed.")
            self.job.update(status="running", revision=2, worker="synthetic-worker")
            self.job["attempts"][0].update(status="running", worker="synthetic-worker")
            return {"job": self.job, "attemptId": ATTEMPT, "expiresAt": self.reservation["expiresAt"]}
        if operation in ("W09", "W10"):
            return dict(binding, accepted=True, observation=body.get("observation"))
        if operation == "W07":
            return dict(binding, authorized=True, uses=body["uses"], validUntil=self.reservation["expiresAt"],
                        grantId="grant-" + body["source"]["evidenceId"],
                        source=dict(body["source"], text="Synthetic passage"))
        if operation == "W08":
            return dict(binding, authorized=True, phase=body["phase"], sources=body["sources"],
                        validUntil=self.reservation["expiresAt"])
        if operation == "A10":
            self.job.update(status="completed", revision=3, result={"resultId": "synthetic-result"})
            self.job["attempts"][0].update(status="completed")
            return {"job": self.job, "result": {"id": "synthetic-result", "jobId": JOB, "attemptId": ATTEMPT}}
        if operation == "A18":
            return {"reservation": dict(self.reservation, status="settled", actual=body["actual"]), "overrun": 0}
        raise AssertionError(operation)

    def operations(self):
        return [op for op, _, _ in self.calls]

    def request(self, operation):
        return next(body for op, body, _ in self.calls if op == operation)


def synthetic_answer(prompt, schema, model, effort, timeout, *, usage):
    assert "Synthetic passage" in prompt
    assert (model, effort, timeout) == ("sample-model", "low", 20)
    usage.update(requests=1, total_tokens=12)
    return {"binding": schema["properties"]["binding"]["const"], "claims": [], "gaps": ["Synthetic gap"]}


class RunnerTests(unittest.TestCase):
    def run_job(self, app, mode="synthetic", fixture=None, **options):
        with patch("model_adapter.invoke", side_effect=AssertionError("Provider execution is forbidden in tests.")):
            return Runner(app, JOB, "general", now=lambda: NOW, **options).run(mode, fixture)

    def test_synthetic_order_and_revision_bindings(self):
        app = Application()
        outcome = self.run_job(app)
        self.assertEqual(outcome["status"], "completed")
        self.assertEqual(app.operations(),
                         ["W06", "A27", "W09", "W07", "W07", "W09", "W08", "W09", "W08", "A10", "A18", "W10"])
        self.assertEqual(app.request("A27"), {"id": JOB, "revision": 1, "attemptId": ATTEMPT, "domain": "general",
                                              "hostId":outcome["generation"]})
        self.assertEqual(app.request("A10")["jobRevision"], 2)
        self.assertEqual(app.request("A18")["revision"], 2)
        self.assertEqual(app.request("A18")["actual"], 0)
        self.assertEqual(app.request("W10")["revision"], 3)
        self.assertNotIn("Synthetic passage", str(outcome))
        self.assertEqual(app.calls[1][2], "runner-" + outcome["generation"] + "-A27")

    def test_dry_run_and_mode_mismatch_do_not_claim(self):
        for mode, status in (("dry-run", "ready"), ("codex", "blocked")):
            with self.subTest(mode=mode):
                app = Application()
                self.assertEqual(self.run_job(app, mode)["status"], status)
                self.assertEqual(app.operations(), ["W06"])

    def test_live_shape_uses_only_projected_sources_and_actual_usage(self):
        app = Application("codex")
        outcome = self.run_job(app, "codex", invoke=synthetic_answer)
        self.assertEqual(outcome["status"], "completed")
        self.assertEqual(app.request("W07")["uses"], ["retrieve", "cite", "model"])
        self.assertEqual(app.request("A18")["actual"], 12)

    def test_denial_of_second_source_blocks_execution_and_submission(self):
        app = Application("codex")

        def deny(operation, body):
            if operation == "W07" and body["source"]["evidenceId"] == "evidence-2":
                raise Problem(403, "Restricted source denied.")

        app.failure = deny
        outcome = self.run_job(app, "codex")
        self.assertEqual(outcome["status"], "reconcile")
        self.assertEqual(app.operations(), ["W06", "A27", "W09", "W07", "W07", "W10"])

    def test_mismatched_source_or_claim_receipt_stops(self):
        for operation, mutate in (("A27", lambda receipt: receipt.update(attemptId="other")),
                                  ("W07", lambda receipt: receipt["source"].update(edition="other"))):
            with self.subTest(operation=operation):
                app = Application()

                def change(op, receipt):
                    if op == operation:
                        mutate(receipt)
                    return receipt

                app.change = change
                self.assertEqual(self.run_job(app)["status"], "reconcile")
                self.assertNotIn("A10", app.operations())

    def test_fixture_citations_must_be_retrieved(self):
        for evidence, status in (("evidence-2", "completed"), ("outside", "reconcile")):
            with self.subTest(evidence=evidence):
                app = Application("fixture")
                fixture = {"claims": [{"id": "fact", "text": "Test claim", "kind": "fact",
                                       "evidence": [evidence]}], "gaps": []}
                with patch("v1_runner.read", return_value=fixture):
                    outcome = self.run_job(app, "fixture", Path("/synthetic/fixture.json"))
                self.assertEqual(outcome["status"], status)
                self.assertEqual("A10" in app.operations(), evidence != "outside")

    def test_scoped_permission_can_omit_auxiliary_writes(self):
        app = Application(actions=["A27", "W07", "W08", "A10"])
        self.assertEqual(self.run_job(app)["status"], "reported")
        self.assertEqual(app.operations(), ["W06", "A27", "W07", "W07", "W08", "W08", "A10"])

    def test_revocation_after_execution_blocks_a10(self):
        app = Application("codex")

        def revoke(op, body):
            if op == "W08" and body["phase"] == "report":
                raise Problem(403, "Permission revoked.")

        app.failure = revoke
        outcome = self.run_job(app, "codex", invoke=synthetic_answer)
        self.assertEqual((outcome["status"], outcome["actual"]), ("reconcile", 12))
        self.assertNotIn("A10", app.operations())
        self.assertNotIn("A18", app.operations())

    def test_failed_live_heartbeat_preserves_known_usage_and_blocks_a10(self):
        app = Application("codex")
        denied = Event()
        observations = []

        def deny(op, body):
            if op == "W09" and body["phase"] == "executing":
                observations.append(body["observation"])
                if len(observations) == 2:
                    denied.set()
                    raise Problem(409, "Lost heartbeat.")

        def invoke(*args, **kwargs):
            self.assertTrue(denied.wait(2))
            return synthetic_answer(*args, **kwargs)

        app.failure = deny
        with patch("v1_runner.HEARTBEAT_SECONDS", 0.01):
            outcome = self.run_job(app, "codex", invoke=invoke)
        self.assertEqual(len(set(observations)), 2)
        self.assertEqual((outcome["status"], outcome["actual"]), ("reconcile", 12))
        self.assertNotIn("A10", app.operations())

    def test_interruption_and_missing_usage_never_submit_or_retry(self):
        def interrupt(*args, **kwargs):
            raise KeyboardInterrupt

        def no_usage(prompt, schema, *args, **kwargs):
            return {"binding": schema["properties"]["binding"]["const"], "claims": [], "gaps": ["Gap"]}

        for invoke in (interrupt, no_usage):
            with self.subTest(invoke=invoke):
                app = Application("codex")
                outcome = self.run_job(app, "codex", invoke=invoke)
                self.assertEqual(outcome["status"], "reconcile")
                self.assertIsNone(outcome["actual"])
                self.assertNotIn("A10", app.operations())
                self.assertNotIn("A18", app.operations())
                app.calls.clear()
                self.assertEqual(self.run_job(app, "codex", invoke=invoke)["status"], "blocked")
                self.assertEqual(app.operations(), ["W06"])

    def test_adapter_error_after_meter_keeps_usage_for_reconciliation(self):
        app = Application("codex")

        def malformed_reply(*args, **kwargs):
            synthetic_answer(*args, **kwargs)
            raise RuntimeError("The completed answer is unusable.")

        outcome = self.run_job(app, "codex", invoke=malformed_reply)
        self.assertEqual((outcome["status"], outcome["actual"]), ("reconcile", 12))
        self.assertEqual(app.request("W10")["report"]["actual"], 12)
        self.assertNotIn("A10", app.operations())
        self.assertNotIn("A18", app.operations())

    def test_lost_receipt_is_not_replayed(self):
        for operation in ("A27", "A10", "A18", "W10"):
            with self.subTest(operation=operation):
                app = Application()

                def lose(op, receipt):
                    if op == operation:
                        raise TimeoutError("Lost receipt.")
                    return receipt

                app.change = lose
                outcome = self.run_job(app)
                self.assertEqual(outcome["status"], "reconcile")
                self.assertEqual(app.operations().count(operation), 1)
                if operation in ("A27", "A10"):
                    self.assertNotIn("A18", app.operations())
                if operation == "A18":
                    self.assertEqual(outcome["resultId"], "synthetic-result")
                    self.assertEqual(outcome["settlement"], "pending")


if __name__ == "__main__":
    unittest.main()

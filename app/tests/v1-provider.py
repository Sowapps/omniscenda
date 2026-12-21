"""Exercise both application consumers through an in-memory provider. No credentials or model calls."""
import json
import os
from pathlib import Path
import runpy
import sys
import time
import unittest
from contextlib import contextmanager, nullcontext
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import model_adapter as provider
import worker
from v1_runner import Runner

fixtures = runpy.run_path(str(Path(__file__).with_name("v1-runner.py")))


class Service:
    used = 5
    turns = 0
    usage = {"total": {"totalTokens": 12}}
    compactions = False
    turn_id = "turn"
    invalid_answer = False

    def send(self, message):
        assert message == {"method": "initialized"}

    def request(self, method, params, notify=None):
        if method == "initialize":
            return {"userAgent": "os_model_adapter/0.179.0", "platformOs": "linux",
                    "codexHome": "/scratch/home/.codex"}
        if method == "account/read":
            assert params["refreshToken"] is False
            return {"requiresOpenaiAuth": True, "account": {"type": "chatgpt"}}
        if method == "account/rateLimits/read":
            return {"rateLimits": {"primary": {"usedPercent": self.used,
                "resetsAt": int(time.time()) + 600, "windowDurationMins": 300}}}
        if method == "thread/start":
            assert params["dynamicTools"] == [] and params["ephemeral"]
            assert params["sandbox"] == "read-only" and params["approvalPolicy"] == "never"
            thread = dict(id="sample", turns=[], ephemeral=True, environments=[],
                          **{k: params[k] for k in ("cwd", "modelProvider", "model")})
            return dict(params, thread=thread, sandbox={"type": "readOnly", "networkAccess": False},
                        instructionSources=[], runtimeWorkspaceRoots=[])
        if method == "thread/unsubscribe":
            return {}
        assert method == "turn/start"
        self.turns += 1
        props = params["outputSchema"]["properties"]
        answer = ({"binding": props["binding"]["const"], "claims": [], "gaps": ["Missing"]}
                  if "binding" in props else {field: "sample" for field in props})
        def emit(method, **fields):
            notify({"method": method, "params": {"threadId": "sample", "turnId": "turn", **fields}})

        emit("thread/tokenUsage/updated", tokenUsage=self.usage)
        emit("thread/tokenUsage/updated", threadId="other", turnId="other",
             tokenUsage={"modelContextWindow": 999, "total": {"totalTokens": 999}})
        emit("thread/compacted")
        first = {"type": "contextCompaction", "id": "private-item-id", "text": "Private marker payload"}
        second = {"type": "contextCompaction", "id": "snapshot-item"}
        if self.compactions:
            emit("item/started", item=first)
            emit("item/completed", item=first)
            emit("item/completed", item=first)
            emit("item/started", item={"type": "contextCompaction", "id": "started-only"})
        turn = {"id": "turn", "status": "completed", "items": [
            {"type": "agentMessage", "phase": "final_answer",
             "text": "{}" if self.invalid_answer else json.dumps(answer)}]}
        emit("item/completed", item=turn["items"][0])
        if self.compactions:
            turn["items"].extend((first, second))
        emit("turn/completed", turn=turn)
        return {"turn": dict(turn, id=self.turn_id)}


@contextmanager
def offline_service(service):
    with patch.dict(os.environ, {"OS_MODEL_AUTH_FILE": "unused", "OS_MODEL_NAME": "sample",
                                 "OS_MODEL_STOP_PERCENT": "80"}, clear=True), \
         patch.object(provider, "_client_binary", return_value="unused"), \
         patch.object(provider, "_service_auth", side_effect=lambda: nullcontext(1)), \
         patch.object(provider, "_server", side_effect=lambda *a, **k: nullcontext(service)):
        yield


def run_codex(unit="tokens"):
    app = fixtures["Application"]("codex")
    app.reservation["unit"] = unit
    result = Runner(app, fixtures["JOB"], "general", now=lambda: fixtures["NOW"]).run("codex")
    return app, result


class Integration(unittest.TestCase):
    def test_consumers_and_quota(self):
        service = Service()
        with offline_service(service):
            self.assertTrue(provider.check()["available"])
            self.assertEqual(provider.capacity()["300"]["used"], 5)
            _, result = run_codex()
            self.assertEqual((result["status"], result["actual"]), ("completed", 12))
            self.assertEqual(result["providerTelemetry"], {
                "context_window_tokens": None, "last_input_tokens": None,
                "last_total_tokens": None, "compaction_events": None,
                "input_tokens": None, "cached_input_tokens": None, "output_tokens": None, "total_tokens": 12,
            })
            job = {"context": {}, "step": "submit", "seconds": 20,
                   "settings": {"instructions": "Check.", "model": "provider-default", "effort": "low"}}
            usage = {}
            self.assertEqual(worker.live_reply(job, {}, usage)["claim"], "sample")
            self.assertEqual(usage, {"requests": 1, "total_tokens": 12})
            service.used = 80
            self.assertEqual(provider.capacity(observation=True)["300"]["used"], 80)
            with self.assertRaisesRegex(RuntimeError, "quota_reserve"):
                provider.capacity()
            self.assertEqual(provider.check()["blockers"], ["quota_reserve"])
            with self.assertRaisesRegex(RuntimeError, "quota_reserve"):
                worker.live_reply(job, {})
            self.assertEqual(service.turns, 2)

    def test_telemetry_is_redacted_and_separate_from_receipts(self):
        service = Service()
        service.compactions = True
        service.usage = {"total": {"totalTokens": 12}, "modelContextWindow": 100,
                         "last": {"inputTokens": 4, "totalTokens": 7, "note": "Private usage payload"}}
        with offline_service(service):
            app, result = run_codex("requests")
        self.assertEqual((result["status"], result["actual"]), ("completed", 1))
        self.assertEqual(result["providerTelemetry"], {
            "context_window_tokens": 100, "last_input_tokens": 4,
            "last_total_tokens": 7, "compaction_events": 2,
            "input_tokens": None, "cached_input_tokens": None, "output_tokens": None, "total_tokens": 12,
        })
        self.assertNotIn("private-item-id", str(result))
        self.assertNotIn("Private", str(result))
        self.assertEqual(app.request("A18")["actual"], 1)
        self.assertEqual(app.request("W10")["report"],
                         {key: value for key, value in result.items() if key != "providerTelemetry"})

    def test_missing_totals_are_not_replaced_by_context_counters(self):
        service = Service()
        service.usage = {"total": None, "modelContextWindow": True,
                         "last": {"inputTokens": -1, "totalTokens": 7}}
        with offline_service(service):
            app, result = run_codex()
        self.assertEqual((result["status"], result["actual"]), ("reconcile", None))
        self.assertEqual(result["providerTelemetry"], {
            "context_window_tokens": None, "last_input_tokens": None,
            "last_total_tokens": 7, "compaction_events": None,
            "input_tokens": None, "cached_input_tokens": None, "output_tokens": None, "total_tokens": None,
        })
        self.assertNotIn("A10", app.operations())
        self.assertNotIn("A18", app.operations())

    def test_failed_answer_retains_bound_telemetry_only(self):
        service = Service()
        service.compactions = True
        service.invalid_answer = True
        with offline_service(service):
            app, result = run_codex()
            self.assertEqual((result["status"], result["actual"]), ("reconcile", 12))
            self.assertEqual(result["providerTelemetry"]["compaction_events"], 2)
            self.assertNotIn("A18", app.operations())
            service.turn_id = "mismatched"
            app, result = run_codex()
            self.assertEqual((result["status"], result["actual"]), ("reconcile", None))
            self.assertTrue(all(value is None for value in result["providerTelemetry"].values()))
            self.assertNotIn("A18", app.operations())

    def test_unconfigured_never_spawns(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(provider, "_server") as server:
            self.assertFalse(provider.check()["available"])
            server.assert_not_called()


if __name__ == "__main__":
    unittest.main()

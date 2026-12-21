"""Exercise both application consumers through an in-memory provider. No credentials or model calls."""
import json
import os
from pathlib import Path
import runpy
import sys
import time
import unittest
from contextlib import nullcontext
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import model_adapter as provider
import worker
from v1_runner import Runner

fixtures = runpy.run_path(str(Path(__file__).with_name("v1-runner.py")))


class Service:
    used = 5
    turns = 0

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
        notify({"method": "thread/tokenUsage/updated", "params": {"threadId": "sample",
                "turnId": "turn", "tokenUsage": {"total": {"totalTokens": 12}}}})
        turn = {"id": "turn", "status": "completed", "items": [
            {"type": "agentMessage", "phase": "final_answer", "text": json.dumps(answer)}]}
        notify({"method": "item/completed", "params": {"threadId": "sample", "turnId": "turn",
                                                       "item": turn["items"][0]}})
        notify({"method": "turn/completed", "params": {"threadId": "sample", "turn": turn}})
        return {"turn": turn}


class Integration(unittest.TestCase):
    def test_consumers_and_quota(self):
        service = Service()
        with patch.dict(os.environ, {"OS_MODEL_AUTH_FILE": "unused", "OS_MODEL_NAME": "sample",
                                     "OS_MODEL_STOP_PERCENT": "80"}, clear=True), \
             patch.object(provider, "_client_binary", return_value="unused"), \
             patch.object(provider, "_service_auth", side_effect=lambda: nullcontext(1)), \
             patch.object(provider, "_server", side_effect=lambda *a, **k: nullcontext(service)):
            self.assertTrue(provider.check()["available"])
            self.assertEqual(provider.capacity()["300"]["used"], 5)
            app = fixtures["Application"]("codex")
            result = Runner(app, fixtures["JOB"], "general", now=lambda: fixtures["NOW"]).run("codex")
            self.assertEqual((result["status"], result["actual"]), ("completed", 12))
            job = {"context": {}, "step": "submit", "seconds": 20,
                   "settings": {"instructions": "Check.", "model": "provider-default", "effort": "low"}}
            self.assertEqual(worker.live_reply(job, {})["claim"], "sample")
            service.used = 80
            self.assertEqual(provider.check()["blockers"], ["quota_reserve"])
            with self.assertRaisesRegex(RuntimeError, "quota_reserve"):
                worker.live_reply(job, {})
            self.assertEqual(service.turns, 2)

    def test_unconfigured_never_spawns(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(provider, "_server") as server:
            self.assertFalse(provider.check()["available"])
            server.assert_not_called()


if __name__ == "__main__":
    unittest.main()

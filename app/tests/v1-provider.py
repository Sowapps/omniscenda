"""Exercise both application consumers through an in-memory provider. No credentials or model calls."""
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
import time
import unittest
from contextlib import contextmanager, nullcontext
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import model_adapter as provider
import worker
from v1_runner import Runner

fixtures = runpy.run_path(str(Path(__file__).with_name("v1-runner.py")))


class Service:
    cwd = "/fixture/work"
    client_home = "/fixture/home/.codex"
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
                    "codexHome": self.client_home}
        if method == "account/read":
            assert params["refreshToken"] is False
            return {"requiresOpenaiAuth": True, "account": {"type": "chatgpt"}}
        if method == "account/rateLimits/read":
            return {"rateLimits": {"primary": {"usedPercent": self.used,
                "resetsAt": int(time.time()) + 600, "windowDurationMins": 300}}}
        if method == "thread/start":
            assert params["dynamicTools"] == [] and params["isolatedDynamicTools"]
            assert params["environments"] == [] and params["ephemeral"]
            assert params["sandbox"] == "read-only" and params["approvalPolicy"] == "never"
            thread = dict(id="sample", turns=[], ephemeral=True, environments=[],
                          **{k: params[k] for k in ("cwd", "modelProvider", "model")})
            return dict(params, thread=thread, sandbox={"type": "readOnly", "networkAccess": False},
                        instructionSources=[], runtimeWorkspaceRoots=[])
        if method == "thread/unsubscribe":
            return {}
        assert method == "turn/start"
        assert params["environments"] == []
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
            with self.assertRaisesRegex(RuntimeError, "chatgpt_service_auth_unconfigured"):
                provider.capacity()
            server.assert_not_called()

    def test_malformed_quota_fails_closed_with_fixed_reason(self):
        window = dict(windowDurationMins=5, usedPercent=12, resetsAt=int(time.time()) + 600)
        for limits in (None, [], "bad", {"primary": 1}, {"secondary": []},
                       {"primary": window, "secondary": window}):
            service = Mock()
            service.request.return_value = {"rateLimits": limits}
            with self.assertRaisesRegex(RuntimeError, "^invalid_quota_measurement$"):
                provider._capacity(service)

    def test_native_thread_rejects_weakened_controls(self):
        service = Service()
        request = service.request
        for field, value in (
            ("isolatedDynamicTools", False),
            ("sandbox", {"type": "readOnly", "networkAccess": True}),
            ("instructionSources", ["synthetic-instruction"]),
            ("runtimeWorkspaceRoots", ["/unexpected"]),
        ):
            def changed(method, params, notify=None):
                result = request(method, params, notify)
                if method == "thread/start":
                    result[field] = value
                return result

            with self.subTest(field=field), patch.object(service, "request", side_effect=changed):
                with offline_service(service):
                    self.assertEqual(provider.check()["blockers"], ["codex_isolated_thread_unverified"])
        self.assertEqual(service.turns, 0)

    def test_turn_start_rejects_tool_in_response_snapshot(self):
        service = Mock()
        service.request.return_value = {"turn": {
            "id": "turn", "status": "inProgress", "items": [{"type": "mcpToolCall"}],
        }}
        with self.assertRaisesRegex(RuntimeError, "codex_unexpected_turn_item"):
            provider._Turn("sample").run(service, "fixture", {}, "low")


class NativeLaunch(unittest.TestCase):
    def setUp(self):
        source_dir = self.enterContext(tempfile.TemporaryDirectory())
        self.source = Path(source_dir) / "auth.json"
        self.source.touch(mode=0o600)
        self.source.write_bytes(b"synthetic-auth-marker")
        self.enterContext(patch.dict(os.environ, {
            "OS_MODEL_AUTH_FILE": str(self.source), "OS_MODEL_NAME": "sample",
            "HOME": "/unusable-profile", "CODEX_HOME": "/unusable-client-home",
            "OPENAI_API_KEY": "synthetic-environment-marker",
        }, clear=True))
        self.enterContext(patch.object(provider, "_client_binary", return_value="/synthetic/codex"))
        self.enterContext(patch.object(provider.os, "access", return_value=True))
        self.spawn = self.enterContext(patch.object(provider.subprocess, "Popen"))
        self.kill = self.enterContext(patch.object(provider.os, "killpg"))

    def attach_process(self, output=b"", exit_code=0):
        reader, writer = os.pipe()
        with os.fdopen(writer, "wb") as stream:
            stream.write(output)
        stdout = self.enterContext(os.fdopen(reader, "rb"))
        reader, writer = os.pipe()
        self.enterContext(os.fdopen(reader, "rb"))
        stdin = self.enterContext(os.fdopen(writer, "wb"))
        process = Mock(pid=1234, returncode=None, stdin=stdin, stdout=stdout)

        def wait(*, timeout):
            self.assertGreater(timeout, 0)
            process.returncode = exit_code
            return exit_code

        process.wait.side_effect = wait
        self.spawn.return_value = process
        return process

    def test_native_command_stages_only_selected_state_and_reaps(self):
        process = self.attach_process(b'{"method":"final-notification"}\n')
        with provider._service_auth() as fd:
            with provider._server("/synthetic/codex", fd, timeout=1) as server:
                args, options = self.spawn.call_args
                command = args[0]
                self.assertEqual(command[1:8], ["--core=0", f"--fsize={provider._MAX_WIRE}", "--",
                    "/synthetic/codex", "app-server", "--listen", "stdio://"])
                self.assertEqual(command[8], "--strict-config")
                flags = set(zip(command[9::2], command[10::2], strict=True))
                for feature in ("shell_tool", "unified_exec", "multi_agent", "multi_agent_v2",
                                "apps", "plugins", "browser_use", "in_app_browser"):
                    self.assertIn(("--disable", feature), flags)
                for config in ('web_search="disabled"', "mcp_servers={}", 'sandbox_mode="read-only"',
                               'approval_policy="never"', 'forced_login_method="chatgpt"'):
                    self.assertIn(("--config", config), flags)
                self.assertEqual(set(options["env"]), {"HOME", "CODEX_HOME", "TMPDIR", "PATH", "LANG"})
                self.assertTrue(options["close_fds"] and options["start_new_session"])
                self.assertEqual(len(options["pass_fds"]), 1)
                self.assertEqual(options["stderr"], provider.subprocess.DEVNULL)
                self.assertEqual(str(options["cwd"]), server.cwd)
                staged = Path(server.client_home) / "auth.json"
                root = staged.parents[2]
                self.assertEqual(root.stat().st_mode & 0o777, 0o700)
                self.assertEqual(os.readlink(staged), f"/proc/self/fd/{options['pass_fds'][0]}")
                self.assertNotIn(str(self.source), str(self.spawn.call_args))
            self.assertFalse(root.exists())
        self.assertEqual(self.source.read_bytes(), b"synthetic-auth-marker")
        self.assertTrue(process.stdin.closed and process.stdout.closed)
        process.wait.assert_called_once()
        self.kill.assert_not_called()

    def test_selected_identity_is_sealed_and_never_stored_in_the_temporary_tree(self):
        with tempfile.TemporaryDirectory() as home, provider._service_auth() as fd:
            link = Path(home) / "auth.json"
            with provider._stage_auth(fd, Path(home)):
                self.assertTrue(link.is_symlink())
                self.assertEqual(link.stat().st_mode & 0o777, 0o600)
                self.assertEqual(link.read_bytes(), b"synthetic-auth-marker")
                with self.assertRaises(PermissionError):
                    link.write_bytes(b"blocked")
            self.assertFalse(link.exists())

    def test_failures_remove_staged_state_and_redact_spawn_errors(self):
        def failed_spawn(command, **options):
            self.root = options["cwd"].parent
            raise OSError("private synthetic detail")

        self.spawn.side_effect = failed_spawn
        self.assertEqual(provider.check()["blockers"], ["isolated_probe_failed"])
        self.assertFalse(self.root.exists())
        with self.assertRaisesRegex(RuntimeError, r"^The isolated Codex process failed\.$"):
            provider.capacity()
        self.assertFalse(self.root.exists())

    def test_unsafe_credential_is_rejected_before_spawn(self):
        self.source.chmod(0o644)
        self.assertEqual(provider.check()["blockers"], ["chatgpt_auth_file_invalid"])
        self.source.chmod(0o600)
        with patch.object(provider, "_MAX_BYTES", 1):
            self.assertEqual(provider.check()["blockers"], ["chatgpt_auth_file_invalid"])
        self.spawn.assert_not_called()

    def test_client_tool_request_closes_and_reaps_the_session(self):
        process = self.attach_process(b'{"id":42,"method":"item/commandExecution/requestApproval"}\n')
        with self.assertRaisesRegex(RuntimeError, "codex_requested_client_action"):
            provider.capacity()
        self.kill.assert_called_once_with(process.pid, provider.signal.SIGKILL)
        process.wait.assert_called_once()
        self.assertTrue(process.stdin.closed and process.stdout.closed)
        self.assertFalse(self.spawn.call_args.kwargs["cwd"].parent.exists())

    def test_failed_shutdown_is_rejected_and_cleans_up(self):
        for error, output, exit_code, wire_limit in (
            ("codex_online_exit_2", b"", 2, provider._MAX_WIRE),
            ("codex_protocol_size_limit", b"private synthetic overflow", 0, 4),
        ):
            with self.subTest(error=error):
                process = self.attach_process(output, exit_code)
                with patch.object(provider, "_MAX_WIRE", wire_limit), provider._service_auth() as fd:
                    with self.assertRaisesRegex(RuntimeError, error):
                        with provider._server("/synthetic/codex", fd, timeout=1):
                            pass
                self.assertTrue(process.stdin.closed and process.stdout.closed)
                process.wait.assert_called_once()
                self.assertFalse(self.spawn.call_args.kwargs["cwd"].parent.exists())

    def test_shutdown_timeout_kills_reaps_and_removes_state(self):
        process = self.attach_process()
        process.wait.side_effect = [provider.subprocess.TimeoutExpired("synthetic", 8), -9]
        with provider._service_auth() as fd:
            with self.assertRaises(provider.subprocess.TimeoutExpired):
                with provider._server("/synthetic/codex", fd, timeout=1):
                    pass
        self.kill.assert_called_once_with(process.pid, provider.signal.SIGKILL)
        self.assertEqual(process.wait.call_count, 2)
        self.assertTrue(process.stdin.closed and process.stdout.closed)
        self.assertFalse(self.spawn.call_args.kwargs["cwd"].parent.exists())


if __name__ == "__main__":
    unittest.main()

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
    account_type = "chatgpt"
    version = "0.179.0"
    web_mode = "live"
    search_events = ()
    search_snapshot = ()

    def send(self, message):
        assert message == {"method": "initialized"}

    def request(self, method, params, notify=None):
        if method == "initialize":
            return {"userAgent": f"os_model_adapter/{self.version}", "platformOs": "linux",
                    "codexHome": self.client_home}
        if method == "account/read":
            assert params["refreshToken"] is False
            return {"requiresOpenaiAuth": True, "account": {"type": self.account_type}}
        if method == "account/rateLimits/read":
            return {"rateLimits": {"primary": {"usedPercent": self.used,
                "resetsAt": int(time.time()) + 600, "windowDurationMins": 300}}}
        if method == "config/read":
            assert params == {"includeLayers": False, "cwd": self.cwd}
            return {"config": {"web_search": self.web_mode}}
        if method == "thread/start":
            assert params["dynamicTools"] == [] and params["isolatedDynamicTools"]
            assert params["environments"] == [] and params["ephemeral"]
            assert params["sandbox"] == "read-only" and params["approvalPolicy"] == "never"
            self.thread_params = params
            thread = dict(id="sample", turns=[], ephemeral=True, environments=[],
                          **{k: params[k] for k in ("cwd", "modelProvider", "model")})
            return dict(params, thread=thread, sandbox={"type": "readOnly", "networkAccess": False},
                        instructionSources=[], runtimeWorkspaceRoots=[])
        if method == "thread/unsubscribe":
            return {}
        assert method == "turn/start"
        assert params["environments"] == []
        self.turns += 1
        schema = params.get("outputSchema")
        if schema is None:
            assert self.thread_params.get("useSearchMcp") is False
            schema = json.loads(params["input"][0]["text"].split("after the search. ",1)[1].split("\nTask: ",1)[0])
        props = schema["properties"]
        answer = ({"binding": props["binding"]["const"], "claims": [], "gaps": ["Missing"]}
                  if "binding" in props else {field: "sample" for field in props})
        def emit(method, **fields):
            notify({"method": method, "params": {"threadId": "sample", "turnId": "turn", **fields}})

        emit("thread/tokenUsage/updated", tokenUsage=self.usage)
        emit("thread/tokenUsage/updated", threadId="other", turnId="other",
             tokenUsage={"modelContextWindow": 999, "total": {"totalTokens": 999}})
        emit("thread/compacted")
        for method, fields in self.search_events:
            emit(method, **fields)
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
        turn["items"].extend(self.search_snapshot)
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


@contextmanager
def quota_responses(service, *responses):
    wire = Mock(request_id=0)
    wire.read.side_effect = responses
    original = service.request

    def request(method, params, notify=None):
        if method == "account/rateLimits/read":
            return provider._Stdio.request(wire, method, params, notify)
        return original(method, params, notify)

    with offline_service(service), patch.object(service, "request", side_effect=request):
        yield wire


def run_codex(unit="tokens"):
    app = fixtures["Application"]("codex")
    app.reservation["unit"] = unit
    result = Runner(app, fixtures["JOB"], "general", now=lambda: fixtures["NOW"]).run("codex")
    return app, result


class Integration(unittest.TestCase):
    def test_isolated_structured_turn_on_both_qualified_versions(self):
        for version in ("0.179.0", "0.180.0"):
            service = Service()
            service.version = version
            with self.subTest(version=version), offline_service(service):
                _, result = run_codex()
                self.assertEqual((result["status"], result["actual"], service.turns), ("completed", 12, 1))

    def test_readiness_does_not_claim_a_search(self):
        service = Service()
        with offline_service(service):
            result = provider.check(web=True)
            self.assertTrue(result["live_search_configured"])
            self.assertFalse(result["search_observed"])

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


class QuotaMeasurement(unittest.TestCase):
    internal_error = {"id": 1, "error": {"code": -32603, "message": "Private synthetic detail"}}
    empty_windows = {"id": 1, "result": {"rateLimits": {"primary": None, "secondary": None}}}

    def measured(self, response_id, primary=5, secondary=None):
        renews = int(time.time()) + 600
        windows = {"primary": dict(usedPercent=primary, windowDurationMins=300, resetsAt=renews)}
        if secondary is not None:
            windows["secondary"] = dict(usedPercent=secondary, windowDurationMins=10080, resetsAt=renews)
        return {"id": response_id, "result": {"rateLimits": windows}}

    def test_recovers_with_one_read_only_retry_and_one_authorized_turn(self):
        for unavailable in (self.internal_error, self.empty_windows):
            service = Service()
            measured = self.measured(2)
            with self.subTest(unavailable=unavailable):
                with quota_responses(service, unavailable, measured):
                    self.assertTrue(provider.check()["available"])
                    self.assertEqual(service.turns, 0)
                with quota_responses(service, unavailable, measured) as wire:
                    app, result = run_codex("requests")
                    self.assertEqual((result["status"], result["actual"]), ("completed", 1))
                    self.assertEqual(app.request("A18")["actual"], 1)
                    self.assertEqual(service.turns, 1)
                    self.assertEqual([call.args[0] for call in wire.send.call_args_list], [
                        {"id": number, "method": "account/rateLimits/read", "params": {}} for number in (1, 2)
                    ])

    def test_persistent_missing_measurement_is_reported_without_a_turn(self):
        cases = (
            ((self.internal_error, dict(self.empty_windows, id=2)), 2),
            ((provider._Unavailable("codex_timeout"),), 1),
        )
        for replies, reads in cases:
            service = Service()
            with self.subTest(reads=reads):
                with quota_responses(service, *replies) as wire:
                    status = provider.check()
                    self.assertFalse(status["available"])
                    self.assertEqual(status["blockers"], ["quota_measurement_unavailable"])
                    self.assertEqual(wire.send.call_count, reads)
                with quota_responses(service, *replies) as wire:
                    with self.assertRaisesRegex(RuntimeError, r"^quota_measurement_unavailable$"):
                        provider.capacity(observation=True)
                    self.assertEqual(wire.send.call_count, reads)
                with quota_responses(service, *replies) as wire:
                    quota, usage = {}, {}
                    with self.assertRaisesRegex(RuntimeError, r"^Provider unavailable \(quota_measurement_unavailable\)\.$"):
                        provider.invoke("Fixture", LiveSearch.schema, "sample", "low", 1, quota=quota, usage=usage)
                    self.assertEqual((quota, usage), ({}, {}))
                    self.assertEqual(wire.send.call_count, reads)
                self.assertEqual(service.turns, 0)

    def test_fresh_measurement_distinguishes_reserve_and_exhaustion(self):
        for secondary, reason in ((79, "quota_reserve"), (100, "quota_exhausted")):
            service = Service()
            measured = self.measured(2, primary=80, secondary=secondary)
            with self.subTest(reason=reason), quota_responses(service, self.internal_error, measured):
                with self.assertRaisesRegex(RuntimeError, reason):
                    provider.invoke("Fixture", LiveSearch.schema, "sample", "low", 1)
                self.assertEqual(service.turns, 0)
            with quota_responses(service, self.empty_windows, measured):
                self.assertEqual(provider.capacity(observation=True)["10080"]["used"], secondary)

    def test_protocol_errors_and_rpc_rejections_are_never_retried(self):
        for response, reason in (
            (dict(self.internal_error, id=2), "codex_protocol_invalid"),
            (dict(self.internal_error, result={}), "codex_protocol_invalid"),
            ({"id": 1, "error": {"code": -32603}}, "codex_protocol_invalid"),
            ({"id": 1, "error": {"code": -32601, "message": "Method not found"}}, "codex_request_rejected"),
            (provider._Unavailable("codex_closed_stdio"), "codex_closed_stdio"),
        ):
            service = Service()
            with self.subTest(response=response), quota_responses(service, response) as wire:
                with self.assertRaisesRegex(RuntimeError, reason):
                    provider.invoke("Fixture", LiveSearch.schema, "sample", "low", 1)
                self.assertEqual(wire.send.call_count, 1)
                self.assertEqual(service.turns, 0)


class LiveSearch(unittest.TestCase):
    def test_usage_before_interrupted_start_reply_requires_one_matching_turn(self):
        for conflict, expected in (("lost", dict(requests=1, total_tokens=12)), ("other", {}), ("invalid", {}), ("event", {})):
            service, usage = Service(), {}
            request = service.request

            def early(method, params, notify=None):
                if method != "turn/start":
                    return request(method, params, notify)
                notify(dict(method="thread/tokenUsage/updated", params=dict(threadId="sample", turnId="turn", tokenUsage=service.usage)))
                if conflict == "event":
                    notify(dict(method="turn/started", params=dict(threadId="sample", turn=dict(id="different", items=None))))
                if conflict != "lost":
                    return dict(turn=dict(id="different", items=[] if conflict == "other" else None))
                raise RuntimeError("interrupted before start reply")

            with self.subTest(conflict=conflict), offline_service(service), patch.object(service, "request", early), self.assertRaises(RuntimeError):
                self.invoke(usage=usage)
            self.assertEqual(usage, expected)

    def test_non_web_interruption_keeps_the_confirmed_usage(self):
        service, usage = Service(), {}
        actual = provider._Turn.run

        def cut(*args, **kw):
            actual(*args, **kw)
            raise RuntimeError("interruption after dispatch")

        with offline_service(service), patch.object(provider._Turn, "run", cut), self.assertRaises(RuntimeError):
            self.invoke(usage=usage)
        self.assertEqual(usage, dict(requests=1, total_tokens=12))

    schema = {"type": "object", "properties": {"claim": {"type": "string"}},
              "required": ["claim"], "additionalProperties": False}
    search = {"type": "webSearch", "id": "private-search-id", "query": "IANA registry",
              "action": {"type": "search", "query": "IANA registry", "queries": ["IANA registry", "IANA history"]},
              "results": [{"url": "https://www.iana.org/", "text": "Private marker"},
                          {"url": "http://127.0.0.1/"}]}

    def invoke(self, **options):
        return provider.invoke("Research the public IANA registry.", self.schema,
                               "provider-default", "low", 1, **options)

    def test_explicit_live_search_projects_bound_events(self):
        service = Service()
        service.usage = {"total": {"inputTokens": 10, "cachedInputTokens": 2,
                                   "outputTokens": 4, "totalTokens": 14}}
        opened = {"type": "webSearch", "id": "private-open-id",
                  "action": {"type": "openPage", "url": "https://www.iana.org/about"}}
        found = {"type": "webSearch", "id": "private-find-id",
                 "action": {"type": "findInPage", "url": "https://www.iana.org/about", "pattern": "Private marker"}}
        service.search_events = [
            ("item/started", {"item": self.search}),
            ("item/completed", {"item": self.search}),
            ("item/completed", {"item": opened}),
            ("item/started", {"item": {"type": "webSearch", "id": "pending", "query": ""}}),
        ]
        service.search_snapshot = [self.search, found]
        searches, usage = ["stale"], {}
        with offline_service(service):
            self.assertEqual(self.invoke(web=True, searches=searches, usage=usage), {"claim": "sample"})
        self.assertIs(service.thread_params["useSearchMcp"], False)
        self.assertIn("native live web search", service.thread_params["developerInstructions"])
        self.assertEqual(usage, {"requests": 1, "input_tokens": 10, "cached_input_tokens": 2,
                                 "output_tokens": 4, "total_tokens": 14})
        self.assertEqual(searches, [
            {"type": "webSearch", "action": "search", "status": "completed",
             "queries": ["IANA registry", "IANA history"], "urls": ["https://www.iana.org/"]},
            {"type": "webSearch", "action": "openPage", "status": "completed",
             "queries": [], "urls": ["https://www.iana.org/about"]},
            {"type": "webSearch", "action": None, "status": "started", "queries": [], "urls": []},
            {"type": "webSearch", "action": "findInPage", "status": "completed",
             "queries": [], "urls": ["https://www.iana.org/about"]},
        ])

    def test_required_search_and_schema_failure_keep_completed_usage(self):
        service = Service()
        searches, usage = ["stale"], {}
        with offline_service(service):
            with self.assertRaisesRegex(RuntimeError, "codex_live_search_missing"):
                self.invoke(web=True, searches=searches, usage=usage)
            self.assertEqual(searches, [])
            self.assertEqual(usage, {"requests": 1, "total_tokens": 12})
            service.search_events = [("item/started", {"item": self.search})]
            with self.assertRaisesRegex(RuntimeError, "codex_live_search_missing"):
                self.invoke(web=True, searches=searches)
            self.assertEqual([event["status"] for event in searches], ["started"])
            service.search_events = [("item/completed", {"item": self.search})]
            service.invalid_answer = True
            with self.assertRaisesRegex(RuntimeError, "failed schema validation"):
                self.invoke(web=True, searches=searches, usage=usage)
            self.assertEqual(searches[0]["action"], "search")
            self.assertEqual(usage, {"requests": 1, "total_tokens": 12})

    def test_requires_explicit_mode_and_live_config(self):
        service = Service()
        service.search_events = [("item/completed", {"item": self.search})]
        searches = ["stale"]
        with offline_service(service):
            for options in ({"web": True}, {"web": 1, "searches": []}, {"web": True, "searches": {}}):
                with self.subTest(options=options), self.assertRaisesRegex(RuntimeError, "Invalid.*web"):
                    self.invoke(**options)
            self.assertEqual(service.turns, 0)
            service.web_mode = "cached"
            with self.assertRaisesRegex(RuntimeError, "codex_live_search_unverified"):
                self.invoke(web=True, searches=searches)
            self.assertEqual(searches, [])
            self.assertEqual(service.turns, 0)
            with self.assertRaisesRegex(RuntimeError, "codex_unexpected_turn_item"):
                self.invoke()

    def test_requires_a_qualified_version_and_chatgpt_before_dispatch(self):
        service = Service()
        with offline_service(service):
            service.version = "0.179.1"
            with self.assertRaisesRegex(RuntimeError, "codex_protocol_version_unverified"):
                self.invoke(web=True, searches=[])
            service.account_type = "apiKey"
            for service.version in ("0.179.0", "0.180.0"):
                with self.assertRaisesRegex(RuntimeError, "chatgpt_account_unverified"):
                    self.invoke(web=True, searches=[])
        self.assertEqual(service.turns, 0)

    def test_requires_strict_schema_and_isolation_with_web_enabled(self):
        searches = ["stale"]
        with patch.object(provider, "_launch") as launch:
            with self.assertRaisesRegex(RuntimeError, "Unsupported.*schema"):
                provider.invoke("Fixture", {"type": "object"}, "sample", "low", 1,
                                web=True, searches=searches)
            launch.assert_not_called()
        self.assertEqual(searches, [])
        service = Service()
        request = service.request

        def unexpected_environment(method, params, notify=None):
            result = request(method, params, notify)
            if method == "thread/start":
                result["thread"]["environments"] = ["unexpected"]
            return result

        with offline_service(service), patch.object(service, "request", side_effect=unexpected_environment):
            with self.assertRaisesRegex(RuntimeError, "codex_isolated_thread_unverified"):
                self.invoke(web=True, searches=searches)
        self.assertEqual(service.turns, 0)

    def test_rejects_unbound_events_unexpected_tools_and_forged_action_types(self):
        service = Service()
        for fields, reason in (
            ({"item": self.search, "threadId": "foreign"}, "codex_turn_mismatch"),
            ({"item": self.search, "turnId": "foreign"}, "codex_turn_mismatch"),
            ({"item": {"type": "commandExecution"}}, "codex_unexpected_turn_item"),
            ({"item": {"type": "mcpToolCall"}}, "codex_unexpected_turn_item"),
            ({"item": dict(self.search, action={"type": "download"})}, "codex_search_event_invalid"),
        ):
            with self.subTest(reason=reason), offline_service(service):
                service.search_events = [("item/completed", fields)]
                searches = []
                with self.assertRaisesRegex(RuntimeError, reason):
                    self.invoke(web=True, searches=searches)
                self.assertEqual(searches, [])

    def test_rejects_nonpublic_open_targets_and_limits_observed_actions(self):
        service = Service()
        with offline_service(service):
            for url in ("file:///tmp/private", "http://169.254.169.254", "http://[::1]",
                        "http://100.64.0.1", "http://192.168.1.1", "https://foo.local",
                        "https://foo", "https://user@www.iana.org", "https://www.iana.org:8000",
                        "https://www.iana.org\\@private.local", "https://www.iana.org/\n"):
                with self.subTest(url=url):
                    item = dict(self.search, action={"type": "openPage", "url": url})
                    service.search_events = [("item/completed", {"item": item})]
                    with self.assertRaisesRegex(RuntimeError, "codex_search_url_invalid"):
                        self.invoke(web=True, searches=[])
            service.search_events = [
                ("item/started", {"item": dict(self.search, id=str(index))})
                for index in range(provider._MAX_SEARCH_ITEMS + 1)
            ]
            with self.assertRaisesRegex(RuntimeError, "codex_search_limit"):
                self.invoke(web=True, searches=[])
            service.search_events = [("item/completed", {"item": dict(self.search, action={
                "type": "search", "queries": ["q" * (provider._MAX_QUERY_BYTES + 1)]})})]
            with self.assertRaisesRegex(RuntimeError, "codex_search_event_invalid"):
                self.invoke(web=True, searches=[])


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

    def test_native_uses_only_an_unresolved_login_reference_in_the_disposable_home(self):
        self.attach_process()
        with patch.dict(os.environ, {"OS_MODEL_LOGIN": "native", "HOME": "/synthetic/native-home",
                                     "CODEX_HOME": "/ignored", "OPENAI_API_KEY": "ignored"}, clear=True), \
                patch.object(provider, "_service_auth") as service_auth, \
                patch.object(provider, "_stage_auth") as stage_auth:
            with provider._launch(timeout=1, web=True) as server:
                options = self.spawn.call_args.kwargs
                home = Path(server.client_home)
                self.assertEqual(os.readlink(home / "auth.json"), "/synthetic/native-home/.codex/auth.json")
                self.assertEqual(list(home.iterdir()), [home / "auth.json"])
                self.assertEqual(options["pass_fds"], ())
                self.assertEqual(set(options["env"]), {"HOME", "CODEX_HOME", "TMPDIR", "PATH", "LANG"})
                self.assertEqual(options["env"]["HOME"], str(home.parent))
                command = self.spawn.call_args.args[0]
                self.assertIn('web_search="live"', command)
                self.assertIn('tools.web_search.context_size="low"', command)
                self.assertNotIn('web_search="disabled"', command)
                service_auth.assert_not_called()
                stage_auth.assert_not_called()
            self.assertFalse(home.exists())

    def test_native_check_and_capacity_require_chatgpt_and_quota(self):
        service = Service()
        with patch.dict(os.environ, {"OS_MODEL_LOGIN": "native", "HOME": "/synthetic/native-home",
                                     "OS_MODEL_NAME": "sample", "OS_MODEL_STOP_PERCENT": "80"}, clear=True), \
                patch.object(provider, "_server", return_value=nullcontext(service)) as server:
            self.assertTrue(provider.check()["available"])
            self.assertEqual(provider.capacity()["300"]["used"], 5)
            service.used = 80
            self.assertEqual(provider.check()["blockers"], ["quota_reserve"])
            self.assertEqual(provider.capacity(observation=True)["300"]["used"], 80)
            self.assertFalse(any(call.kwargs["web"] for call in server.call_args_list))
            self.assertEqual(service.turns, 0)
            service.used = 5
            service.search_events = [("item/completed", {"item": LiveSearch.search})]
            searches = []
            self.assertEqual(provider.invoke("Fixture", LiveSearch.schema, "sample", "low", 1,
                                             web=True, searches=searches), {"claim": "sample"})
            self.assertEqual(searches[0]["action"], "search")
            self.assertTrue(server.call_args.kwargs["web"])
            service.account_type = "apiKey"
            self.assertEqual(provider.check()["blockers"], ["chatgpt_account_unverified"])
            with self.assertRaisesRegex(RuntimeError, "chatgpt_account_unverified"):
                provider.capacity()

    def test_native_conflicts_and_invalid_login_do_not_start_the_client(self):
        for settings, reason in (
            ({"OS_MODEL_LOGIN": "native", "OS_MODEL_AUTH_FILE": ""}, "chatgpt_auth_mode_conflict"),
            ({"OS_MODEL_LOGIN": "native", "OS_MODEL_AUTH_FILE": "/synthetic/auth.json"}, "chatgpt_auth_mode_conflict"),
            ({"OS_MODEL_LOGIN": "native", "HOME": "relative"}, "chatgpt_native_home_invalid"),
            ({"OS_MODEL_LOGIN": "other"}, "chatgpt_auth_mode_invalid"),
        ):
            with self.subTest(reason=reason), patch.dict(os.environ, settings, clear=True):
                self.assertEqual(provider.check()["blockers"], [reason])
                with self.assertRaisesRegex(RuntimeError, reason):
                    provider.capacity()
                with self.assertRaisesRegex(RuntimeError, reason):
                    provider.invoke("Fixture", LiveSearch.schema, "sample", "low", 1)
        self.spawn.assert_not_called()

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
        with self.assertRaisesRegex(RuntimeError, r"^The isolated provider process failed\.$"):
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

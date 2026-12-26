"""Exercise the Claude transport against a scripted client. No credentials or model calls."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import claude_adapter as claude
import model_adapter as provider
from live_provider import live_provider

SCHEMA = {"type": "object", "properties": {"title": {"type": "string"}, "score": {"type": "number"}},
          "required": ["title", "score"], "additionalProperties": False}
CLIENT = r'''#!/usr/bin/python3 -I
import json, os, sys, time
plan = json.load(open(os.path.join(os.environ["HOME"], "plan.json")))
args = sys.argv[1:]
json.dump(dict(args=args, env=dict(os.environ), cwd=os.getcwd()), open(os.path.join(os.environ["HOME"], "seen.json"), "w"))
def put(**event): print(json.dumps(event), flush=True)
def get(): return json.loads(sys.stdin.readline())
option = lambda name: args[args.index(name) + 1]
servers = json.loads(option("--mcp-config"))["mcpServers"]
def rpc(number, method, **params):
    put(type="control_request", request_id="c%s" % number, request=dict(subtype="mcp_message", server_name="os",
        message=dict(jsonrpc="2.0", id=number, method=method, params=params)))
    return get()["response"]["response"]["mcp_response"]["result"]
tools = []
request = get()
if servers:
    rpc(0, "initialize", protocolVersion="2025-11-25")
    tools = ["mcp__os__" + t["name"] for t in rpc(1, "tools/list")["tools"]]
put(type="control_response", response=dict(subtype="success", request_id=request["request_id"], response={}))
line = sys.stdin.readline()
if not line: sys.exit(0)
request = json.loads(line)
put(type="control_response", response=dict(subtype="success", request_id=request["request_id"], response=plan["usage"]))
line = sys.stdin.readline()
if not line: sys.exit(0)
if plan.get("hang"): time.sleep(30)
model = plan.get("served", "claude-opus-5-6")
native = [t for t in option("--tools").split(",") if t]
init = dict(type="system", subtype="init", model=model, permissionMode="dontAsk", apiKeySource="none",
            tools=["StructuredOutput", *native, *tools], skills=[], slash_commands=[],
            mcp_servers=[dict(name=k) for k in servers])
put(**dict(init, **plan.get("init", {})))
def say(*content, **extra):
    put(type="assistant", parent_tool_use_id=None, message=dict(model=extra.get("model", model), content=list(content), id=extra.get("id", "m"),
        usage=dict(input_tokens=2, cache_creation_input_tokens=30, cache_read_input_tokens=60, output_tokens=8)))
put(type="rate_limit_event", rate_limit_info=dict(dict(status="allowed", isUsingOverage=False), **plan.get("limit", {})))
if native and plan.get("search", True):
    say(dict(type="tool_use", id="s1", name="WebSearch", input=dict(query="lake level")))
    put(type="user", parent_tool_use_id=None, message=dict(content=[dict(type="tool_result", tool_use_id="s1")]),
        tool_use_result=dict(results=[dict(content=[dict(url="https://example.org/a"), dict(url="http://127.0.0.1/x")]), "note"]))
replies = [rpc(10 + i, "tools/call", name="os_read", arguments=dict(document="PMC1", focus=str(i))) for i in range(plan.get("reads", 0))]
for i in range(plan.get("spoken", 0)): say(dict(type="text", text="x"), id="m%s" % i)
if plan.get("draft"):
    put(type="control_request", request_id="d1", request=dict(subtype="mcp_message", server_name="os",
        message=dict(jsonrpc="2.0", id="d1", method="tools/call", params=dict(name="os_read", arguments=dict(draft=1)))))
    answer = get()
    json.dump(answer, open(os.path.join(os.environ["HOME"], "stop.json"), "w"))
    if answer["type"] == "control_request":
        # A late call after the stop is not served.
        put(type="control_request", request_id="d2", request=dict(subtype="mcp_message", server_name="os",
            message=dict(jsonrpc="2.0", id="d2", method="tools/call", params=dict(name="os_read", arguments={}))))
        put(type="control_response", response=dict(subtype="success", request_id=answer["request_id"], response={}))
        put(**dict(dict(type="result", subtype="error_during_execution", is_error=True, modelUsage={model: dict(contextWindow=1000000)},
            usage=dict(input_tokens=4, cache_creation_input_tokens=40, cache_read_input_tokens=100, output_tokens=20)), **plan.get("result", {})))
        sys.stdin.read()
        sys.exit(plan.get("exit", 1))
if plan.get("tool"): say(dict(type="tool_use", id="x", name=plan["tool"], input={}))
if plan.get("other"): say(dict(type="text", text="x"), model="claude-haiku-5-5")
say(dict(type="tool_use", id="end", name="StructuredOutput", input={}))
json.dump(replies, open(os.path.join(os.environ["HOME"], "replies.json"), "w"))
result = dict(type="result", subtype="success", is_error=False, structured_output=plan.get("answer", dict(title="Été", score=2.5)),
    usage=dict(input_tokens=4, cache_creation_input_tokens=40, cache_read_input_tokens=100, output_tokens=20),
    modelUsage={model: dict(contextWindow=1000000)})
put(**dict(result, **plan.get("result", {})))
sys.stdin.read()
sys.exit(plan.get("exit", 0))
'''


def usage(five=10, week=20, extra=False, **rows):
    renewal = "2100-01-01T00:00:00+00:00"
    return dict(subscription_type="max", rate_limits=dict(
        five_hour=dict(utilization=five, resets_at=renewal), seven_day=dict(utilization=week, resets_at=renewal),
        extra_usage=dict(is_enabled=extra), **rows))


class Desk:
    specs = [dict(name="os_read", description="Read.", inputSchema=dict(type="object"))]

    def __init__(self):
        self.calls, self.native = [], []

    def dispatch(self, name, args):
        self.calls.append((name, args))
        return dict(text="passage")

    def observe_search(self, identifier):
        self.native.append(identifier)


class ClaudeProvider(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.home = Path(self.folder.name)
        client = self.home / "claude"
        client.write_text(CLIENT)
        client.chmod(0o755)
        environment = dict(PATH=str(self.home) + os.pathsep + os.environ["PATH"], HOME=str(self.home),
                           OS_MODEL_PROVIDER="claude", OS_MODEL_LOGIN="native", OS_MODEL_NAME="opus",
                           ANTHROPIC_API_KEY="must-not-travel")
        patcher = patch.dict(os.environ, environment)
        patcher.start()
        self.addCleanup(patcher.stop)
        settle = patch.object(claude, "_SETTLE", 0)
        settle.start()
        self.addCleanup(settle.stop)
        for name in ("OS_MODEL_AUTH_FILE", "OS_MODEL_STOP_PERCENT"):
            os.environ.pop(name, None)
        self.plan()

    def plan(self, **options):
        (self.home / "plan.json").write_text(json.dumps(dict(dict(usage=usage()), **options)))

    def seen(self):
        return json.loads((self.home / "seen.json").read_text())

    def ask(self, **options):
        return provider.invoke("private prompt", SCHEMA, "provider-default", "medium", options.pop("seconds", 20), **options)

    def refused(self, reason, **options):
        with self.assertRaisesRegex(RuntimeError, rf"^Provider unavailable \({reason}\)\.$"):
            self.ask(**options)

    def test_structured_turn_is_isolated_and_attributed(self):
        counts, details, quota = {}, {}, {}
        self.assertEqual(self.ask(usage=counts, telemetry=details, quota=quota), dict(title="Été", score=2.5))
        self.assertEqual(counts, dict(input_tokens=144, cached_input_tokens=100, output_tokens=20,
                                      total_tokens=164, requests=1))
        self.assertEqual(details, dict(client="claude", served_model="claude-opus-5-6", last_input_tokens=92,
                                       last_total_tokens=100, context_window_tokens=1000000, compaction_events=None))
        self.assertEqual({k: v["used"] for k, v in quota.items()}, {"300": 10, "10080": 20})
        seen = self.seen()
        args = seen["args"]
        self.assertEqual(args[args.index("--tools") + 1], "")
        for flag in ("--restricted", "--strict-mcp-config", "--no-session-persistence", "--disable-slash-commands"):
            self.assertIn(flag, args)
        self.assertNotIn("private prompt", " ".join(args))
        self.assertNotIn("--allowedTools", args)
        self.assertNotIn("ANTHROPIC_API_KEY", seen["env"])
        self.assertFalse(Path(seen["cwd"]).exists())

    def test_research_uses_only_the_application_desk(self):
        desk = Desk()
        self.plan(reads=22)
        self.ask(research=desk)
        self.assertEqual((len(desk.calls), desk.native), (20, ["s1"]))
        replies = json.loads((self.home / "replies.json").read_text())
        self.assertIn("passage", replies[0]["content"][0]["text"])
        self.assertIn("budget reached", replies[-1]["content"][0]["text"])

    def test_an_accepted_draft_ends_the_turn_with_its_measure(self):
        class Writing(Desk):
            accepted = None
            def dispatch(self, name, args):
                self.accepted = "draft1" if self.ready else None
                return super().dispatch(name, args)
            def closed(self, schema):
                return dict(title=self.accepted, score=len(schema["properties"]))
        self.plan(draft=True)
        desk, counts, details = Writing(), {}, {}
        desk.ready = True
        self.assertEqual(self.ask(research=desk, usage=counts, telemetry=details), dict(title="draft1", score=2))
        self.assertEqual((counts["total_tokens"], counts["requests"], details["context_window_tokens"], len(desk.calls)), (164, 1, 1000000, 1))
        self.assertEqual(json.loads((self.home / "stop.json").read_text())["request"], dict(subtype="interrupt"))
        # A client that left out its last message is corrected by what OS saw: 92 tokens per message, and the draft it holds.
        self.plan(draft=True, spoken=3)
        desk, counts = Writing(), {}
        desk.ready, desk.drafts = True, dict(draft1=dict(title="x" * 100))
        self.ask(research=desk, usage=counts)
        self.assertEqual((counts["input_tokens"], counts["cached_input_tokens"]), (4 * 92, 4 * 60))
        self.assertGreater(counts["output_tokens"], 20 + 50)
        self.plan(draft=True)
        # A draft that still has a defect gets its answer, and the turn goes on to the writer's own.
        desk = Writing()
        desk.ready = False
        self.assertEqual(self.ask(research=desk), dict(title="Été", score=2.5))
        self.assertEqual(json.loads((self.home / "stop.json").read_text())["type"], "control_response")
        # An unknown charge, another failure or another status is never taken for a stop.
        for reason, options in (("claude_response_missing", dict(result=dict(usage={}))), ("claude_turn_rejected", dict(result=dict(subtype="error_max_turns"))), ("claude_online_exit_3", dict(exit=3))):
            with self.subTest(reason):
                self.plan(draft=True, **options)
                desk = Writing()
                desk.ready = True
                self.refused(reason, research=desk)

    def test_explicit_search_requires_an_observed_result(self):
        events = []
        self.ask(web=True, searches=events)
        self.assertEqual(events, [dict(type="webSearch", action="search", status="completed", queries=["lake level"],
                                       urls=["https://example.org/a"])])
        self.plan(search=False)
        self.refused("claude_live_search_missing", web=True, searches=[])

    def test_limits_and_billing_stop_before_the_prompt(self):
        for reason, options in [("claude_paid_usage_not_disabled", dict(extra=True)),
                                ("claude_paid_usage_not_disabled", dict(extra=None)),
                                ("quota_exhausted", dict(week=100)),
                                ("quota_exhausted", dict(seven_day_opus=dict(utilization=100, resets_at="2100-01-01T00:00:00+00:00")))]:
            self.plan(usage=usage(**options), hang=True)
            self.refused(reason)
            self.assertEqual(provider.check()["blockers"], [reason])
        self.plan(usage=usage(week=79.2))
        with patch.dict(os.environ, OS_MODEL_STOP_PERCENT="80"):
            self.refused("quota_reserve")
            self.assertEqual(provider.capacity(observation=True)["10080"]["used"], 80)
        self.plan()
        self.assertTrue(provider.check()["available"])

    def test_unexpected_sessions_are_refused(self):
        for reason, options in [
                ("claude_isolated_session_unverified", dict(served="claude-sonnet-5-6")),
                ("claude_isolated_session_unverified", dict(init=dict(tools=["StructuredOutput", "Bash"]))),
                ("claude_isolated_session_unverified", dict(init=dict(apiKeySource="ANTHROPIC_API_KEY"))),
                ("claude_isolated_session_unverified", dict(init=dict(permissionMode="default"))),
                ("claude_unexpected_turn_item", dict(tool="Bash")),
                ("claude_turn_rejected", dict(other=True)),
                ("claude_paid_usage_not_disabled", dict(limit=dict(isUsingOverage=True))),
                ("quota_exhausted", dict(limit=dict(status="rejected"))),
                ("claude_response_invalid", dict(result=dict(subtype="error_max_structured_output_retries"))),
                ("claude_response_missing", dict(result=dict(structured_output=None))),
                ("claude_online_exit_3", dict(exit=3))]:
            with self.subTest(reason, **options):
                self.plan(**options)
                self.refused(reason)

    def test_uncertain_dispatch_is_reported_and_answers_are_validated(self):
        details, counts = {}, {}
        self.plan(tool="Bash")
        self.refused("claude_unexpected_turn_item", telemetry=details, usage=counts)
        self.assertEqual((details["dispatch_confirmed"], counts), (True, {}))
        self.plan(answer=dict(title="Sans note"))
        with self.assertRaisesRegex(RuntimeError, "failed schema validation"):
            self.ask()
        self.plan(hang=True)
        details = {}
        self.refused("claude_timeout", seconds=1, telemetry=details)
        self.assertIs(details["dispatch_confirmed"], True)

    def test_provider_selection_is_explicit(self):
        os.environ["OS_MODEL_PROVIDER"] = "other"
        self.assertEqual(provider.check()["blockers"], ["model_provider_invalid"])
        with self.assertRaises(ValueError):
            live_provider()
        self.refused("model_provider_invalid")
        del os.environ["OS_MODEL_PROVIDER"]
        self.assertEqual(live_provider(), "codex")
        os.environ.update(OS_MODEL_PROVIDER="claude", OS_MODEL_LOGIN="")
        self.refused("claude_native_login_required")

    def test_roles_name_the_selected_provider(self):
        import v1_roles
        for name in ("claude", "codex"):
            os.environ["OS_MODEL_PROVIDER"] = name
            self.assertEqual(v1_roles.configuration_files()[2]["provider"], name)


class ExistingJourneys(unittest.TestCase):
    """The ordinary campaign, runner and role records with Claude selected."""
    def test_application_records(self):
        import subprocess
        folder = Path(__file__).resolve().parent
        jobs = [subprocess.Popen([sys.executable, "-IB", folder / f"v1-{name}.py"],
                                 env=dict(os.environ, OS_MODEL_PROVIDER="claude"),
                                 stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
                for name in ("campaign", "runner", "roles")]
        for job in jobs:
            errors = job.communicate(timeout=300)[1]
            self.assertEqual(job.returncode, 0, errors[-2000:])


if __name__ == "__main__":
    unittest.main()

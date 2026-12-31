"""One restricted Claude Code turn with the same contract as the Codex adapter."""
from contextlib import contextmanager
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import tempfile
import time
from datetime import datetime

import model_adapter as shared

_Unavailable = shared._Unavailable
_ANSWER = "StructuredOutput"
_SEARCH = "WebSearch"
_MAX_CALLS = 20
_SETTLE = 1.0  # The tool call starts before the client has noted the charge of the message that holds it.
_WINDOWS = {"five_hour": 300, "seven_day": 10080}


def _client_binary():
    candidate = shutil.which("claude")
    if not candidate:
        raise _Unavailable("claude_unavailable")
    binary = Path(candidate).resolve()
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise _Unavailable("claude_unavailable")
    return binary


def _count(value):
    return value if type(value) is int and 0 <= value <= shared._MAX_SAFE_INT else None


class _Stdio(shared._Stdio):
    client = "claude"

    def __init__(self, process, deadline, cwd, research):
        super().__init__(process, deadline, cwd, "")
        self.research = research
        self.handled = {}
        self.active = False
        self.stopped = False

    def control(self, key, request):
        self.send({"type": "control_request", "request_id": key, "request": request})
        while True:
            event = self.event()
            if event["type"] != "control_response":
                continue
            response = event.get("response")
            if type(response) is dict and response.get("request_id") == key:
                if response.get("subtype") != "success" or type(response.get("response")) is not dict:
                    raise _Unavailable("claude_request_rejected")
                return response["response"]

    def event(self):
        """Return the next observation. Serve the research tools in between."""
        while True:
            event = self._frame()
            if type(event.get("type")) is not str:
                raise _Unavailable("claude_protocol_invalid")
            if event["type"] != "control_request":
                return event
            request = event.get("request")
            if (self.research is None or type(request) is not dict or request.get("subtype") != "mcp_message"
                    or request.get("server_name") != "os" or type(request.get("message")) is not dict):
                raise _Unavailable("claude_requested_client_action")
            message = request["message"]
            if self.stopped:
                continue
            reply = {"jsonrpc": "2.0", "result": self.serve(message)}
            if message.get("method") == "tools/call" and getattr(self.research, "accepted", None):
                # OS holds a draft in order. Another exchange would send the whole context again only to name it.
                self.stopped = True
                time.sleep(max(0, min(_SETTLE, self._remaining() - 1)))
                self.send({"type": "control_request", "request_id": "os-closed", "request": {"subtype": "interrupt"}})
                continue
            if "id" in message:
                reply["id"] = message["id"]
            self.send({"type": "control_response", "response": {
                "subtype": "success", "request_id": event.get("request_id"), "response": {"mcp_response": reply}}})

    def finish(self, process):
        try:
            super().finish(process)
        except _Unavailable:
            # A client stopped on purpose leaves with status 1, after its measured result.
            if not self.stopped or process.returncode != 1:
                raise

    def serve(self, message):
        method, params = message.get("method"), message.get("params")
        if method == "initialize" and type(params) is dict:
            return {"protocolVersion": params.get("protocolVersion"), "capabilities": {"tools": {}},
                    "serverInfo": {"name": "os", "version": "1.0"}}
        if method == "tools/list":
            return {"tools": [{key: spec[key] for key in ("name", "description", "inputSchema")}
                              for spec in self.research.specs]}
        if type(method) is str and method.startswith("notifications/") or method == "ping":
            return {}
        if (method != "tools/call" or not self.active or type(params) is not dict
                or params.get("name") not in {spec["name"] for spec in self.research.specs}
                or type(params.get("arguments")) is not dict or type(message.get("id")) not in (int, str)):
            raise _Unavailable("claude_unexpected_research_call")
        call = [params["name"], params["arguments"]]
        if message["id"] in self.handled:
            prior, response = self.handled[message["id"]]
            if prior != call:
                raise _Unavailable("claude_protocol_invalid")
            return response
        if len(self.handled) >= 2 * _MAX_CALLS:
            raise _Unavailable("claude_search_limit")
        # Several calls can arrive together. Refuse the surplus without losing the charged turn.
        data = (self.research.dispatch(*call) if len(self.handled) < _MAX_CALLS else
                {"error": "Research budget reached. Write the answer from successful reads."})
        response = {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}]}
        self.handled[message["id"]] = (call, response)
        return response


def _command(binary, *, model=None, effort=None, schema=None, web=False, research=None):
    tools = [_SEARCH] if web or research is not None else []
    allowed = tools + ["mcp__os__" + spec["name"] for spec in (research.specs if research is not None else ())]
    servers = {"os": {"type": "sdk", "name": "os"}} if research is not None else {}
    instructions = (shared.RESEARCH_INSTRUCTIONS if research is not None else
                    shared.WEB_INSTRUCTIONS if web else shared.INPUT_INSTRUCTIONS)
    command = [
        str(shared._PRLIMIT), "--core=0", f"--fsize={shared._MAX_WIRE}", "--", str(binary),
        "--print", "--restricted", "--tools", ",".join(tools), "--permission-mode", "dontAsk",
        "--strict-mcp-config", "--mcp-config", json.dumps({"mcpServers": servers}),
        "--no-session-persistence", "--setting-sources", "", "--disable-slash-commands", "--verbose",
        "--input-format", "stream-json", "--output-format", "stream-json",
        "--system-prompt", shared.BASE_INSTRUCTIONS + " " + instructions,
        "--settings", json.dumps({"disableAllHooks": True, "forceLoginMethod": "claudeai",
                                  "claudeMdExcludes": ["/**"]}),
    ]
    if allowed:
        command += ["--allowedTools", ",".join(allowed)]
    if model is not None:
        command += ["--model", model, "--effort", effort, "--json-schema", schema]
    return command


@contextmanager
def _launch(*, timeout, research=None, **options):
    """Use the worker's own Claude login in place. The client alone reads and refreshes it."""
    if timeout <= 0:
        raise _Unavailable("claude_timeout")
    if os.environ.get("OS_MODEL_LOGIN", "") != "native" or "OS_MODEL_AUTH_FILE" in os.environ:
        raise _Unavailable("claude_native_login_required")
    if not os.access(shared._PRLIMIT, os.X_OK):
        raise _Unavailable("claude_limits_unavailable")
    home = Path(os.environ.get("HOME", ""))
    if not home.is_absolute() or ".." in home.parts:
        raise _Unavailable("claude_native_home_invalid")
    binary = _client_binary()
    deadline = time.monotonic() + timeout
    with tempfile.TemporaryDirectory(prefix="os-model-adapter-", dir="/tmp") as directory:
        root = Path(directory)
        for name in ("work", "tmp"):
            (root / name).mkdir(mode=0o700)
        env = {"HOME": str(home), "TMPDIR": str(root / "tmp"), "PATH": str(root / "empty"), "LANG": "C.UTF-8",
               "DISABLE_AUTOUPDATER": "1", "MCP_TOOL_TIMEOUT": str(int(timeout * 1000))}
        process = subprocess.Popen(
            _command(binary, research=research, **options), cwd=root / "work", env=env,
            start_new_session=True, close_fds=True,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        try:
            server = _Stdio(process, deadline, root / "work", research)
            server.control("initialize", {"subtype": "initialize",
                                          **({"sdkMcpServers": ["os"]} if research is not None else {})})
            yield server
            server.finish(process)
        finally:
            try:
                if process.returncode is None:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    process.wait(timeout=shared._SHUTDOWN_SECONDS)
            finally:
                process.stdin.close()
                process.stdout.close()


def _capacity(server, *, observation=False):
    ceiling = shared._ceiling()
    usage = server.control("usage", {"subtype": "get_usage", "detached": True, "skip_behaviors": True})
    limits = usage.get("rate_limits")
    if not usage.get("subscription_type") or type(limits) is not dict:
        raise _Unavailable("claude_subscription_unverified")
    # Work beyond the subscription would be billed. Unknown billing counts as enabled.
    if (limits.get("extra_usage") or {}).get("is_enabled") is not False:
        raise _Unavailable("claude_paid_usage_not_disabled")
    windows = {}
    for name, minutes in _WINDOWS.items():
        # A model can have its own weekly window beside the common one.
        for key, row in limits.items():
            if not (key == name or key.startswith(name + "_")) or type(row) is not dict:
                continue
            used, reset = row.get("utilization"), row.get("resets_at")
            if used is None or reset is None:
                continue
            try:
                renews = int(datetime.fromisoformat(reset).timestamp())
            except (TypeError, ValueError, OverflowError):
                raise _Unavailable("invalid_quota_measurement") from None
            if type(used) not in (int, float) or not math.isfinite(used) or not 0 <= used <= 100:
                raise _Unavailable("invalid_quota_measurement")
            if renews > time.time() and math.ceil(used) >= windows.get(str(minutes), {"used": -1})["used"]:
                windows[str(minutes)] = {"used": math.ceil(used), "renews": renews}
    if not windows:
        raise _Unavailable("quota_measurement_unavailable")
    if not observation:
        shared._admit(windows, ceiling)
    return windows


class _Turn:
    def __init__(self, model, *, web=False, research=None, schema=None):
        self.requested, self.web, self.research, self.schema = model, web, research, schema
        self.stopped = False
        self.messages = {}
        self.steps = set()
        self.served = None
        self.sent = False
        self.completed = False
        self.usage = {}
        self.telemetry = dict(shared._UNKNOWN_TELEMETRY)
        self.searches = {}
        self.answer = None

    def tools(self):
        names = {_ANSWER}
        if self.web or self.research is not None:
            names.add(_SEARCH)
        if self.research is not None:
            names.update("mcp__os__" + spec["name"] for spec in self.research.specs)
        return names

    def _opened(self, event):
        served = event.get("model")
        exact = self.requested.startswith("claude-")
        if (self.served not in (None, served) or type(served) is not str
                or not (served == self.requested if exact else served.startswith(f"claude-{self.requested}-"))
                or event.get("permissionMode") != "dontAsk" or event.get("apiKeySource") != "none"
                or type(event.get("tools")) is not list or set(event["tools"]) - self.tools()
                or self.tools() - set(event["tools"]) or event.get("skills") or event.get("slash_commands")
                or [s.get("name") for s in event.get("mcp_servers", [])] != (["os"] if self.research is not None else [])):
            raise _Unavailable("claude_isolated_session_unverified")
        self.served = served

    def _assistant(self, message):
        if type(message) is not dict or message.get("model") != self.served or type(message.get("content")) is not list:
            raise _Unavailable("claude_turn_rejected")
        if self.research is not None and message.get("id") not in self.steps:
            self.steps.add(message.get("id"))
            self.research.step = len(self.steps)
        usage = message.get("usage")
        if type(usage) is dict:
            sent = [_count(usage.get(k, 0)) for k in
                    ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")]
            output = _count(usage.get("output_tokens"))
            if None not in sent and output is not None:
                self.telemetry.update(last_input_tokens=sum(sent), last_total_tokens=sum(sent) + output)
                # The events of one message repeat its charge.
                self.messages[message.get("id") or len(self.messages)] = (sum(sent), sent[2])
        for block in message["content"]:
            kind = block.get("type") if type(block) is dict else None
            if kind in ("text", "thinking", "redacted_thinking"):
                continue
            if kind != "tool_use" or block.get("name") not in self.tools():
                raise _Unavailable("claude_unexpected_turn_item")
            if block["name"] == _SEARCH:
                query = (block.get("input") or {}).get("query")
                if (not shared._bounded_text(query, shared._MAX_QUERY_BYTES) or not query.strip()
                        or self.web and len(self.searches) >= shared._MAX_SEARCH_ITEMS):
                    raise _Unavailable("claude_search_event_invalid")
                self.searches[block.get("id")] = {"type": "webSearch", "action": "search", "status": "started",
                                                  "queries": [query], "urls": []}

    def _results(self, event):
        content = (event.get("message") or {}).get("content")
        for block in content if type(content) is list else ():
            search = self.searches.get(block.get("tool_use_id")) if type(block) is dict else None
            if search is None or block.get("is_error"):
                continue
            found = event.get("tool_use_result")
            for group in found.get("results", ()) if type(found) is dict else ():
                for row in group.get("content", ()) if type(group) is dict else ():
                    url = row.get("url") if type(row) is dict else None
                    if shared._public_url(url) and url not in search["urls"]:
                        search["urls"].append(url)
            search["status"] = "completed"
            if self.research is not None:
                # Native discovery is optional. Only OS document reads constitute evidence.
                self.research.observe_search(block["tool_use_id"])

    def _finished(self, event):
        stopped = self.stopped and event.get("subtype") == "error_during_execution"
        if not stopped and (event.get("subtype") != "success" or event.get("is_error") is not False):
            raise _Unavailable("claude_response_invalid"
                               if event.get("subtype") == "error_max_structured_output_retries"
                               else "claude_turn_rejected")
        usage = event.get("usage") or {}
        fresh, written, cached, output = (_count(usage.get(k)) for k in (
            "input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"))
        if None not in (fresh, written, cached, output):
            total = fresh + written + cached
            seen = [sum(row[i] for row in self.messages.values()) for i in (0, 1)]
            if stopped and total < seen[0]:
                # The client left out its last message. Count what OS saw, and the draft it holds at a prudent size.
                total, cached = seen
                output += len(json.dumps(self.research.drafts[self.research.accepted], ensure_ascii=False)) // 2
            self.usage.update(input_tokens=total, cached_input_tokens=cached, output_tokens=output,
                              total_tokens=total + output)
        models = event.get("modelUsage") or {}
        window = _count((models.get(self.served) or {}).get("contextWindow"))
        self.telemetry["context_window_tokens"] = window or None
        if stopped and "total_tokens" not in self.usage:
            raise _Unavailable("claude_response_missing")
        answer = self.research.closed(json.loads(self.schema)) if stopped else event.get("structured_output")
        if type(answer) is not dict:
            raise _Unavailable("claude_response_missing")
        self.answer = json.dumps(answer, ensure_ascii=False, allow_nan=False)
        self.completed = True

    def observe(self, event):
        kind, detail = event["type"], event.get("subtype")
        if kind == "system" and detail == "init":
            self._opened(event)
        elif kind == "system" and detail == "compact_boundary":
            refresh = getattr(self.research, "context_compacted", None)
            if refresh is not None:
                refresh()
            self.telemetry["compaction_events"] = (self.telemetry["compaction_events"] or 0) + 1
        elif kind == "rate_limit_event":
            info = event.get("rate_limit_info") or {}
            if info.get("isUsingOverage") is not False:
                raise _Unavailable("claude_paid_usage_not_disabled")
            if info.get("status") == "rejected":
                raise _Unavailable("quota_exhausted")
        elif kind in ("assistant", "user", "result"):
            if self.served is None or event.get("parent_tool_use_id") is not None:
                raise _Unavailable("claude_turn_mismatch")
            if kind == "assistant":
                self._assistant(event.get("message"))
            elif kind == "user":
                self._results(event)
            else:
                self._finished(event)

    def run(self, server, prompt):
        if self.web:
            prompt = ("MANDATORY first action: use web search. Do not answer from memory or invent URLs. "
                      "\nTask: " + prompt)
        if hasattr(self.research, "before_dispatch"):
            self.research.before_dispatch()
        server.active = True
        self.sent = True
        try:
            server.send({"type": "user", "message": {"role": "user", "content": prompt},
                         "parent_tool_use_id": None, "session_id": ""})
            while not self.completed:
                event = server.event()
                self.stopped = server.stopped
                self.observe(event)
        finally:
            server.active = False
        return self.answer


def check(*, web=False, research=None):
    """Verify login, limits and disabled paid usage without a model turn."""
    status = {"available": False, "provider": "claude", "version": None, "provider_access_verified": False,
              "blockers": []}
    try:
        shared._model("provider-default")
        version = _client_binary().name
        status["version"] = version if re.fullmatch(r"\d+\.\d+\.\d+", version) else None
        with _launch(timeout=15, web=web, research=research) as server:
            status["windows"] = _capacity(server, observation=True)
            shared._admit(status["windows"], shared._ceiling())
        status["available"] = True
    except _Unavailable as error:
        status["blockers"].append(str(error))
    except (OSError, RuntimeError, subprocess.SubprocessError, OverflowError, ValueError, KeyError,
            TypeError, AttributeError):
        status["blockers"].append("isolated_probe_failed")
    return status


def capacity(*, observation=False):
    with _launch(timeout=12) as server:
        return _capacity(server, observation=observation)


def turn(prompt, schema, model, effort, timeout, *, usage, telemetry, web, searches, quota, research):
    with _launch(timeout=timeout, model=model, effort=effort, schema=schema, web=web, research=research) as server:
        windows = _capacity(server)
        if quota is not None:
            quota.update(windows)
        current = _Turn(model, web=web, research=research, schema=schema)
        try:
            answer = current.run(server, prompt)
        finally:
            # A prompt already sent may be charged even if the client never answers.
            if telemetry is not None and current.sent:
                telemetry.update(current.telemetry, client="claude", served_model=current.served)
                if not current.completed:
                    telemetry["dispatch_confirmed"] = True
            if current.completed:
                if web:
                    searches.extend(current.searches.values())
                if usage is not None:
                    usage.update(current.usage, requests=1)
    if web and not any(event["status"] == "completed" for event in current.searches.values()):
        raise _Unavailable("claude_live_search_missing")
    return answer

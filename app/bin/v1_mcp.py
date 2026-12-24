"""MCP stdio adapter for the three V1 console reading commands."""

import argparse
import json
import os
from pathlib import Path
import selectors
import signal
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from storage_path import instance_path, storage_path


VERSION = "2025-06-18"
CONSOLE = Path(__file__).resolve().with_name("console")
MAX_LINE = 16 * 1024
MAX_ARGUMENTS = 4096
MAX_RESULT = 4 * 1024 * 1024
CONSOLE_TIMEOUT = 30

LANGUAGE = {"type": "string", "pattern": r"^(?:[Ff][Rr]|[Ee][Nn])(?:-(?:[A-Za-z]{2}|[0-9]{3}))?$"}
SNAPSHOT = {"type": "string", "pattern": r"^(?:current|[a-f0-9]{64})$"}
SUBJECT = {"type": "string", "pattern": r"^[A-Za-z0-9-]{1,128}$"}
QUERY = {"type": "string", "maxLength": 512}
DEPTH = {"type": "integer", "minimum": 0, "maximum": 3}


def tool(name, command, description, fields, **constraints):
    schema = {"type": "object", "additionalProperties": False,
              "properties": {"lang": LANGUAGE, "language": LANGUAGE, "snapshot": SNAPSHOT,
                             "domain": {"type": "string", "enum": ["general"]}, **fields},
              **constraints}
    return name, (command, {"name": name, "description": description, "inputSchema": schema,
                            "annotations": {"readOnlyHint": True, "openWorldHint": False}})


TOOLS = dict([
    tool("knowledge_search", "knowledge:search", "Find published knowledge by text or subject ID.",
         {"id": SUBJECT, "q": QUERY, "text": QUERY,
          "limit": {"type": "integer", "minimum": 1, "maximum": 50},
          "cursor": {"type": "string", "maxLength": 143}},
         anyOf=[{"required": ["id"], "not": {"anyOf": [{"required": ["q"]}, {"required": ["text"]}]}},
                {"required": ["q"], "not": {"required": ["id"]}},
                {"required": ["text"], "not": {"required": ["id"]}}]),
    tool("knowledge_show", "knowledge:show", "Read a visible subject at the selected snapshot.",
         {"id": SUBJECT, "depth": DEPTH, "maxDepth": DEPTH}, required=["id"]),
    tool("citation_show", "citation:show", "Read a citation returned by the knowledge reader.",
         {"id": {"type": "string", "pattern": r"^[A-Za-z0-9_.:-]{1,128}$"}}, required=["id"]),
])

# Only fixed console diagnostics may be forwarded on failure.
CONSOLE_ERRORS = {
    "Account unavailable.", "Article unavailable.", "Authentication required.", "Citation unavailable.",
    "Conflicting parameters.", "Invalid citation identifier.", "Invalid credential.",
    "Invalid depth.", "Invalid knowledge identifier.", "Invalid limit.", "Invalid q.",
    "Invalid reading language.", "Invalid search cursor.", "Invalid SHA-256.",
    "No active grant for this operation and domain.", "Private key file required.",
    "Public reading disabled.", "Reading projection unavailable.", "Reading scope unavailable.",
    "Search snapshot changed. Restart the search.", "Select text or an identifier.",
    "Snapshot unavailable. Restart with the current snapshot.",
}


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate field.")
        result[key] = value
    return result


def invalid_number(_):
    raise ValueError("Invalid number.")


def decode(value, *, preserve_numbers=False):
    numbers = {"parse_int": str, "parse_float": str} if preserve_numbers else {}
    return json.loads(value, object_pairs_hook=unique_fields, parse_constant=invalid_number, **numbers)


def collect_console(process, body):
    deadline = time.monotonic() + CONSOLE_TIMEOUT
    # An empty pipe can accept this entire request even before PHP reads stdin.
    if len(body) > os.fpathconf(process.stdin.fileno(), "PC_PIPE_BUF"):
        raise ValueError("Console input too large.")
    with process.stdin:
        process.stdin.write(body)
    output = bytearray()
    with selectors.DefaultSelector() as selector:
        selector.register(process.stdout, selectors.EVENT_READ)
        while selector.select(max(0, deadline - time.monotonic())):
            chunk = os.read(process.stdout.fileno(), min(65536, MAX_RESULT + 1 - len(output)))
            if not chunk:
                status = process.wait(timeout=max(0, deadline - time.monotonic()))
                return status, output.decode("utf-8").strip()
            output.extend(chunk)
            if len(output) > MAX_RESULT:
                raise ValueError("Console response too large.")
            if time.monotonic() >= deadline:
                break
    raise subprocess.TimeoutExpired(process.args, CONSOLE_TIMEOUT)


def read_console(command, body, home, key_file):
    args = ["php", str(CONSOLE), command]
    if key_file is not None:
        args.extend(["--key-file", key_file])
    env = {"PATH": os.environ.get("PATH") or os.defpath, "OS_PRIVATE_HOME": home}
    if "OS_READER_MODE" in os.environ:
        env["OS_READER_MODE"] = os.environ["OS_READER_MODE"]
    try:
        with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, env=env, start_new_session=True) as process:
            try:
                return collect_console(process, body)
            finally:
                if process.returncode is None:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
    except subprocess.TimeoutExpired:
        return 1, "Reading operation timed out."
    except (OSError, ValueError):
        return 1, "Reading operation unavailable or response too large."


def rpc_error(code, message):
    return {"error": {"code": code, "message": message}}


def tool_result(text, *, failed=False):
    result = {"content": [{"type": "text", "text": text}]}
    if failed:
        result["isError"] = True
    return {"result": result}


def call_tool(params, home, key_file):
    name = params.get("name")
    if not isinstance(name, str) or name not in TOOLS:
        return rpc_error(-32602, "Unknown reading tool.")
    command, definition = TOOLS[name]
    schema = definition["inputSchema"]
    arguments = params.get("arguments", {})
    if (not isinstance(arguments, dict) or arguments.keys() - schema["properties"].keys()
            or any(field not in arguments for field in schema.get("required", []))):
        return rpc_error(-32602, "Invalid reading arguments.")
    for field, value in arguments.items():
        expected = str if schema["properties"][field]["type"] == "string" else int
        if type(value) is not expected:
            return rpc_error(-32602, "Invalid reading argument type.")
    try:
        body = json.dumps(arguments, ensure_ascii=False).encode("utf-8")
    except UnicodeError:
        return rpc_error(-32602, "Invalid reading argument text.")
    if len(body) > MAX_ARGUMENTS:
        return rpc_error(-32602, "Reading arguments exceed 4096 bytes.")

    status, output = read_console(command, body, home, key_file)
    try:
        data = decode(output, preserve_numbers=True)
    except (ValueError, RecursionError):
        data = None
    if status == 0 and isinstance(data, dict):
        # Keep the application JSON intact, including its original number tokens.
        return tool_result(output)
    message = data.get("error") if isinstance(data, dict) else output
    if isinstance(message, str) and message in CONSOLE_ERRORS:
        return tool_result(message, failed=True)
    if output == "Reading operation timed out.":
        return tool_result(output, failed=True)
    return tool_result("Reading operation failed. Check the input and local instance.", failed=True)


class Session:
    def __init__(self, home, key_file):
        self.home = home
        self.key_file = key_file
        self.initialized = False
        self.ready = False

    def dispatch(self, message):
        if (not isinstance(message, dict) or message.get("jsonrpc") != "2.0"
                or not isinstance(message.get("method"), str)
                or ("id" in message and type(message["id"]) not in (int, str))):
            return None, rpc_error(-32600, "Invalid request.")

        method = message["method"]
        params = message.get("params", {})
        if "id" not in message:
            if method == "notifications/initialized" and self.initialized and isinstance(params, dict):
                self.ready = True
            return None, None
        request_id = message["id"]
        if not isinstance(params, dict):
            return request_id, rpc_error(-32602, "Expected object parameters.")
        if method == "ping":
            return request_id, {"result": {}}
        if method == "initialize":
            if self.initialized:
                return request_id, rpc_error(-32600, "Session is already initialized.")
            client = params.get("clientInfo")
            if (not isinstance(params.get("protocolVersion"), str)
                    or not isinstance(params.get("capabilities"), dict)
                    or not isinstance(client, dict)
                    or not all(isinstance(client.get(field), str) for field in ("name", "version"))):
                return request_id, rpc_error(-32602, "Invalid initialize parameters.")
            self.initialized = True
            return request_id, {"result": {"protocolVersion": VERSION, "capabilities": {"tools": {}},
                                           "serverInfo": {"name": "omniscenda-v1", "version": "1.0.0"}}}
        if not self.ready:
            return request_id, rpc_error(-32000, "Send initialize and notifications/initialized first.")
        if method == "tools/list":
            if "cursor" in params:
                return request_id, rpc_error(-32602, "Tool discovery has no continuation cursor.")
            return request_id, {"result": {"tools": [definition for _, definition in TOOLS.values()]}}
        if method == "tools/call":
            return request_id, call_tool(params, self.home, self.key_file)
        return request_id, rpc_error(-32601, "Method not found.")


def serve(session):
    while line := sys.stdin.buffer.readline(MAX_LINE + 1):
        valid_frame = len(line) <= MAX_LINE and line.endswith(b"\n")
        try:
            if not valid_frame:
                raise ValueError("Invalid frame.")
            request_id, response = session.dispatch(decode(line.decode("utf-8")))
        except (ValueError, RecursionError):
            request_id, response = None, rpc_error(-32700, "Invalid JSON or input frame.")
        if response is not None:
            print(json.dumps({"jsonrpc": "2.0", "id": request_id, **response}), flush=True)
        if not valid_frame:
            break


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", required=True, help="Local V1 instance directory.")
    parser.add_argument("--key-file", help="Path to a private V1 console key file.")
    settings = parser.parse_args()
    try:
        home = instance_path(settings.home)
        if not storage_path(home / "data").is_dir():
            parser.error("--home must name an existing V1 instance with a data directory.")
    except (OSError, ValueError) as error:
        parser.error(str(error))
    try:
        serve(Session(str(home), settings.key_file))
    except (BrokenPipeError, KeyboardInterrupt):
        # Avoid a second flush when the client has already closed its output pipe.
        sys.stdout = None


if __name__ == "__main__":
    main()

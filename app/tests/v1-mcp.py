"""Replay the V1 MCP reader over stdio with a disposable catalogue."""

from contextlib import closing
import json
import os
from pathlib import Path
import runpy
import sqlite3
import subprocess
import sys
import tempfile


APP = Path(__file__).resolve().parents[1]
SERVER = APP / "bin/v1_mcp.py"
CONSOLE = APP / "bin/console"
VERSION = "2025-06-18"
FIXTURE = Path(__file__).with_name("v1-reader.py")
sys.path.insert(0, str(APP / "bin"))
from v1_core import connect


def request(number, method, **params):
    return {"jsonrpc": "2.0", "id": number, "method": method, "params": params}


def call(number, name, **arguments):
    return request(number, "tools/call", name=name, arguments=arguments)


def handshake():
    return [
        request(1, "initialize", protocolVersion=VERSION, capabilities={},
                clientInfo={"name": "local-test", "version": "1"}),
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
    ]


def replay(home, mode, messages, key_file=None, trailer=b""):
    command = [sys.executable, "-IB", str(SERVER), "--home", str(home)]
    if key_file:
        command.extend(["--key-file", str(key_file)])
    wire = b"".join(json.dumps(message).encode() + b"\n" for message in messages) + trailer
    result = subprocess.run(command, input=wire, capture_output=True, check=True, timeout=60,
                            env=dict(os.environ, OS_READER_MODE=mode))
    assert not result.stderr, result.stderr
    responses = [json.loads(line) for line in result.stdout.splitlines()]
    assert all(row["jsonrpc"] == "2.0" for row in responses), responses
    assert len({row["id"] for row in responses}) == len(responses), responses
    return {row["id"]: row for row in responses}, result.stdout


def payload(reply):
    result = reply["result"]
    assert not result.get("isError"), result
    text = result["content"][0]
    assert text["type"] == "text", text
    return text["text"]


def tool_error(reply, message):
    result = reply["result"]
    assert result["isError"] and result["content"] == [{"type": "text", "text": message}], result


def console(home, command, arguments):
    result = subprocess.run(["php", str(CONSOLE), command], input=json.dumps(arguments), text=True,
                            capture_output=True, check=True, timeout=30,
                            env=dict(os.environ, OS_PRIVATE_HOME=str(home), OS_READER_MODE="public"))
    assert not result.stderr, result.stderr
    return result.stdout.strip()


def secret_file(path, content):
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as stream:
        stream.write(content)


def main():
    if not (APP / "vendor/autoload.php").is_file():
        raise SystemExit("V1 console dependencies are required for this end-to-end replay.")
    fixture = runpy.run_path(str(FIXTURE))
    article = fixture["article"]
    with tempfile.TemporaryDirectory(prefix="v1-mcp-") as directory:
        home = Path(directory).resolve()
        (home / "data").mkdir(mode=0o700)
        (home / "keys").mkdir(mode=0o700)
        key = "a" * 64
        key_file = home / "keys/founder.key"
        secret_file(key_file, key)
        wrong_key = home / "keys/wrong.key"
        secret_file(wrong_key, "b" * 64)
        symlink = home / "keys/link.key"
        symlink.symlink_to(key_file)
        visible = article("mcp-subject", "Pendule fictif", text="Un pendule de démonstration.")
        hidden = dict(article("mcp-hidden", "Pendule interne"), kind="control")
        previous_umask = os.umask(0o077)
        try:
            initial = fixture["store"](home, {"catalog": {row["id"]: row for row in (visible, hidden)}})
        finally:
            os.umask(previous_umask)
        connect(home).close()

        calls = [
            call(4, "knowledge_search", q="pendule", limit=1),
            call(5, "knowledge_show", id="mcp-subject"),
            call(6, "citation_show", id="mcp-subject:1:s1"),
        ]
        public, wire = replay(home, "public", [
            request(0, "tools/list"), *handshake(), request(2, "tools/list"), request(3, "ping"),
            *calls, call(7, "knowledge_show", id="mcp-hidden"),
            call(8, "export_create", targets=["mcp-subject"]),
            call(9, "knowledge_show", id=["mcp-subject"]),
            call(10, "knowledge_show", id="mcp-subject", key="should-never-be-forwarded"),
            call(11, "knowledge_search", q="pendule", limit=True),
            request(12, "tools/call", name="knowledge_show", arguments=[]),
            request(13, "resources/list"),
        ], trailer=b'{"jsonrpc":"2.0","id":9,"id":10,"method":"ping"}\n')
        assert set(public) == {None, *range(14)}, public.keys()
        assert public[0]["error"]["code"] == -32000
        assert public[1]["result"]["protocolVersion"] == VERSION
        tools = {item["name"]: item for item in public[2]["result"]["tools"]}
        assert set(tools) == {"knowledge_search", "knowledge_show", "citation_show"}
        assert all(item["annotations"]["readOnlyHint"] and
                   not item["inputSchema"]["additionalProperties"] for item in tools.values())
        assert public[3]["result"] == {}
        assert json.loads(payload(public[4]))["total"] == 1
        assert json.loads(payload(public[4]))["hits"][0]["id"] == "mcp-subject"
        assert json.loads(payload(public[5]))["article"]["sources"][0]["citationId"] == "mcp-subject:1:s1"
        citation = json.loads(payload(public[6]))
        assert citation["locator"] == "Section 1" and citation["quotation"] is None
        for number, command, args in (
            (4, "knowledge:search", {"q": "pendule", "limit": 1}),
            (5, "knowledge:show", {"id": "mcp-subject"}),
            (6, "citation:show", {"id": "mcp-subject:1:s1"}),
        ):
            assert payload(public[number]) == console(home, command, args), public[number]
        tool_error(public[7], "Article unavailable.")
        assert all(public[n]["error"]["code"] == -32602 for n in range(8, 13))
        assert public[13]["error"]["code"] == -32601
        assert public[None]["error"]["code"] == -32700
        assert b"should-never-be-forwarded" not in wire

        restricted, _ = replay(home, "restricted", [*handshake(), *calls])
        for number in (4, 5, 6):
            tool_error(restricted[number], "Authentication required.")
        authenticated, wire = replay(home, "restricted", [
            *handshake(), *calls, call(7, "knowledge_show", id="mcp-hidden"),
        ], key_file)
        assert b"mcp-hidden" not in wire and key.encode() not in wire
        for number in (4, 5, 6):
            assert payload(authenticated[number]) == payload(public[number])
        tool_error(authenticated[7], "Article unavailable.")

        invalid, _ = replay(home, "restricted", [*handshake(), calls[1]], wrong_key)
        tool_error(invalid[5], "Invalid credential.")
        unsafe, _ = replay(home, "restricted", [*handshake(), calls[1]], symlink)
        tool_error(unsafe[5], "Private key file required.")

        bounded, _ = replay(home, "public", handshake(), trailer=b" " * (16 * 1024) + b"\n")
        assert set(bounded) == {1, None} and bounded[None]["error"]["code"] == -32700
        assert (home / "data/state.json").read_bytes() == initial
        with closing(sqlite3.connect(home / "application.sqlite")) as db:
            assert db.execute("SELECT COUNT(*) FROM records").fetchone()[0] == 0
            logged = set(db.execute("SELECT DISTINCT operation, result FROM audit"))
        assert {("R01", 200), ("R02", 200), ("R03", 200), ("R02", 401)} <= logged, logged

    print("V1 MCP passed protocol, console parity, restricted access, key file and EOF checks.")


if __name__ == "__main__":
    main()

"""Reduce one ephemeral Codex exec JSONL stream to private numeric observations."""
import json
import os
import selectors
import signal
import subprocess as sp
import time

MAX_LINE = 256 * 1024
MAX_COUNT = 2**53 - 1
FIELDS = ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens",
          "total_tokens", "context_window_tokens", "compaction_events", "context_reset_events")


def count(value):
    return value if type(value) is int and 0 <= value <= MAX_COUNT else None


def empty():
    return dict.fromkeys(FIELDS) | {"coverage": "unavailable", "observed_compactions": None}


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


class Stream:
    """One prompt, one turn. Never sum snapshots or keep tool arguments or text."""

    def __init__(self):
        self.buffer = b""
        self.skipping = self.damaged = False
        self.starts = self.ends = 0
        self.completed = {}
        self.compactions = set()

    def feed(self, chunk):
        for i, part in enumerate(chunk.split(b"\n")):
            if i:
                if not self.skipping and self.buffer.strip():
                    self.line(self.buffer)
                self.buffer, self.skipping = b"", False
            if len(self.buffer) + len(part) > MAX_LINE:
                self.buffer = b""
                self.damaged = self.skipping = True
            if not self.skipping:
                self.buffer += part

    def line(self, raw):
        try:
            event = json.loads(raw, object_pairs_hook=unique_object)
        except (ValueError, RecursionError):
            self.damaged = True
            return
        if not isinstance(event, dict) or not isinstance(event.get("type"), str):
            self.damaged = True
            return
        kind = event["type"]
        if kind == "turn.started":
            self.starts += 1
            if self.ends:
                self.damaged = True
        elif kind == "turn.completed":
            self.ends += 1
            usage = event.get("usage")
            if isinstance(usage, dict):
                self.completed = {key: count(usage.get(key)) for key in FIELDS}
                if any(key in usage and self.completed[key] is None for key in FIELDS):
                    self.damaged = True
        elif kind == "turn.failed":
            self.damaged = True
        elif kind == "item.completed":
            item = event.get("item")
            if isinstance(item, dict) and item.get("type") in ("context_compaction", "contextCompaction"):
                key = item.get("id")
                if isinstance(key, str) and 0 < len(key) <= 128 and len(self.compactions) < 1024:
                    self.compactions.add(key)
                else:
                    self.damaged = True

    def finish(self, code):
        if self.buffer.strip() and not self.skipping:
            self.line(self.buffer)
        self.buffer = b""
        data = empty()
        if self.compactions:
            data["observed_compactions"] = len(self.compactions)
        if self.ends != 1 or self.starts > 1:
            return data
        data.update(self.completed)
        incoming, outgoing = data["input_tokens"], data["output_tokens"]
        for key, limit in (("cached_input_tokens", incoming), ("reasoning_output_tokens", outgoing)):
            if limit is not None and (data[key] or 0) > limit:
                data[key] = None
                self.damaged = True
        if incoming is not None and outgoing is not None:
            total = count(incoming + outgoing)
            if data["total_tokens"] not in (None, total):
                data["total_tokens"] = None
                self.damaged = True
            else:
                data["total_tokens"] = total
        if (all(data[key] is not None for key in FIELDS[:5]) and not (code or self.damaged)
                and self.starts == 1):
            data["coverage"] = "complete"
        elif any(data[k] is not None for k in ("input_tokens", "output_tokens", "total_tokens")):
            data["coverage"] = "partial"
        return data


def run(command, seconds, cancelled=lambda: False):
    """Drain bounded chunks under the worker's own deadline, independent of quota checks."""
    deadline = time.monotonic() + seconds
    stream = Stream()
    with sp.Popen(command, stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.DEVNULL,
                  start_new_session=True) as client:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(client.stdout, selectors.EVENT_READ)
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0 or cancelled():
                        raise sp.TimeoutExpired("client", seconds)
                    if not selector.select(min(remaining, 0.2)):
                        continue
                    chunk = os.read(client.stdout.fileno(), 65536)
                    if not chunk:
                        break
                    stream.feed(chunk)
            while client.poll() is None:
                if cancelled() or time.monotonic() >= deadline:
                    raise sp.TimeoutExpired("client", seconds)
                time.sleep(0.02)
            code = client.returncode
        except sp.TimeoutExpired:
            code = 124
        finally:
            # The batch owns its process group, independently of tmux and other clients.
            try:
                os.killpg(client.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            client.wait()
    return code, stream.finish(code)

"""One-turn stream validation and private coordinator integration, without provider calls."""
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agents"))
import coordinator
from mission import validate
import telemetry

START = {"type": "turn.started"}
USAGE = {"input_tokens": 23, "cached_input_tokens": 12, "output_tokens": 5, "reasoning_output_tokens": 3}
DONE = {"type": "turn.completed", "usage": USAGE}
ITEM = {"type": "item.completed", "item": {"type": "context_compaction", "id": "test-item"}}


def encode(*rows):
    return b"\n".join(row if isinstance(row, bytes) else json.dumps(row).encode() for row in rows)


def parse(*rows, code=0):
    stream = telemetry.Stream()
    raw = encode(*rows)
    for i in range(0, len(raw), 29):
        stream.feed(raw[i:i + 29])
    return stream.finish(code)


class TestMetrics(unittest.TestCase):
    def test_only_allowlisted_counts_and_no_double_count(self):
        data = parse(START, {"type": "item.completed", "item": {"text": "PRIVATE"}},
                     dict(DONE, usage=dict(USAGE, extra="PRIVATE", context_window_tokens=100)))
        self.assertNotIn("PRIVATE", json.dumps(data))
        self.assertEqual(data["total_tokens"], 28)
        self.assertEqual(data["context_window_tokens"], 100)
        self.assertEqual(data["coverage"], "complete")
        for field in ("observed_compactions", "compaction_events", "context_reset_events"):
            self.assertIsNone(data[field])

    def test_observed_is_distinct_from_total_and_reset(self):
        data = parse(START, ITEM, ITEM, DONE)
        self.assertEqual(data["observed_compactions"], 1)
        self.assertIsNone(data["compaction_events"])
        self.assertIsNone(data["context_reset_events"])
        self.assertNotIn("test-item", json.dumps(data))
        data = parse(START, dict(DONE, usage=dict(USAGE, compaction_events=2, context_reset_events=0)))
        self.assertEqual(data["compaction_events"], 2)
        self.assertEqual(data["context_reset_events"], 0)

    def test_missing_conflicting_and_duplicate_turns(self):
        for events in [(), (START,), (START, DONE, DONE), (START, DONE, START, DONE)]:
            data = parse(*events)
            self.assertEqual(data["coverage"], "unavailable")
            self.assertIsNone(data["total_tokens"])
        for bad in (None, True, 1.5, -1, "23", 2**64):
            data = parse(START, dict(DONE, usage=dict(USAGE, input_tokens=bad)))
            self.assertIsNone(data["total_tokens"])
            self.assertEqual(data["coverage"], "partial")
        for key in ("cached_input_tokens", "reasoning_output_tokens", "total_tokens"):
            data = parse(START, dict(DONE, usage=dict(USAGE, **{key: 123})))
            self.assertIsNone(data[key])
            self.assertEqual(data["coverage"], "partial")
        self.assertEqual(parse(START, DONE, code=124)["coverage"], "partial")

    def test_incomplete_or_invalid_counts(self):
        for usage in (dict(total_tokens=5), dict(USAGE, total_tokens=-1),
                      dict(USAGE, cached_input_tokens=True), dict(USAGE, output_tokens=None)):
            self.assertEqual(parse(START, dict(DONE, usage=usage))["coverage"], "partial")

    def test_worker_finished_during_checkpoint(self):
        with tempfile.TemporaryDirectory() as work:
            args = [sys.executable, "-IB", "-c",
                    "import sys,time;time.sleep(.45);print(sys.argv[1])", encode(START, DONE).decode()]
            target = telemetry.empty()

            def unavailable():
                time.sleep(.8)
                return False

            with self.assertRaisesRegex(RuntimeError, "Quota"):
                coordinator.supervise(args, work, 331, 4, unavailable,
                                       {"PATH": os.environ["PATH"]}, interval=.1, usage=target)
            self.assertEqual(target["total_tokens"], 28)

    def test_signal_and_cancelled_descendant(self):
        with tempfile.TemporaryDirectory() as work:
            env = {"PATH": os.environ["PATH"]}
            args = [sys.executable, "-IB", "-c", "import os;os.kill(os.getpid(),15)"]
            code = coordinator.supervise(args, work, 331, 4, lambda: True, env, usage={})
            self.assertEqual(code, -15)
            child = "import pathlib,time;time.sleep(1);pathlib.Path('late').touch()"
            args = [sys.executable, "-IB", "-c",
                    "import subprocess,sys,time;subprocess.Popen([sys.executable,'-IB','-c',sys.argv[1]]);time.sleep(5)", child]
            with self.assertRaisesRegex(RuntimeError, "Quota"):
                coordinator.supervise(args, work, 331, 4, lambda: False, env, interval=.1, usage={})
            time.sleep(1.05)
            self.assertFalse((Path(work) / "late").exists())

    def test_duplicate_key_cannot_supply_a_total(self):
        raw = json.dumps(DONE).replace('"input_tokens": 23', '"input_tokens": 23, "input_tokens": 230')
        data = parse(START, raw.encode())
        self.assertIsNone(data["total_tokens"])
        self.assertEqual(data["coverage"], "unavailable")

    def test_fragmented_and_damaged(self):
        for corrupt in (b"{", b"[]", b"\xff", b"[" * 5000, b"z" * (telemetry.MAX_LINE + 1)):
            data = parse(START, corrupt, DONE)
            self.assertEqual(data["coverage"], "partial")
        self.assertEqual(parse(START, dict(DONE, usage={"input_tokens": 0, "output_tokens": 0}))["total_tokens"], 0)

    def test_real_tmux_reducer_and_private_output(self):
        with tempfile.TemporaryDirectory() as work:
            args = [sys.executable, "-IB", "-c", "import sys;print(sys.argv[1])",
                    encode(START, ITEM, DONE).decode()]
            target = telemetry.empty()
            code = coordinator.supervise(args, work, 331, 4, lambda: True,
                                         {"PATH": os.environ["PATH"]}, usage=target)
            self.assertEqual(code, 0)
            self.assertEqual(target, parse(START, ITEM, DONE))
            self.assertFalse(list(Path(work).iterdir()))

    def test_continuous_output_cannot_disable_timeout(self):
        start = time.monotonic()
        code, result = telemetry.run([sys.executable, "-IB", "-c",
                                      "while True: print('x' * 8192)"], 0.25)
        self.assertEqual(code, 124)
        self.assertEqual(result["coverage"], "unavailable")
        self.assertLess(time.monotonic() - start, 3)

    def test_mandate_binding(self):
        job = dict(id="TEST", issue=1, model="test", type="reviewer", provider="codex",
                   base="a" * 40, effort="low", brief="Test")
        for invalid in ("text", ["a", "a"], ["a/b"], [None], ["a" * 65], [str(i) for i in range(33)]):
            with self.assertRaises(ValueError):
                validate(dict(repository="Sowapps/omniscenda", missions=[dict(job, items=invalid)]))


if __name__ == "__main__":
    unittest.main()

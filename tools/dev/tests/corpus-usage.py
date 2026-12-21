"""Exercise private, recoverable monitoring without an account or provider."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


spec = importlib.util.spec_from_file_location("usage", Path(__file__).parents[1] / "corpus-usage.py")
usage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(usage)


class Checkpoint(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        usage.ROOT = Path(temp)
        self.db = usage.private_db()
        self.addCleanup(self.db.close)
        self.data = dict(status="completed", jobId="job", attemptId="a", settlement="settled",
                         reservationId="hold", resultId="result", text="PRIVATE",
                         providerTelemetry=dict(total_tokens=23, context_window_tokens=8200,
                                                compaction_events=2, prompt="PRIVATE"))

    def test_resume_and_conflict(self):
        self.assertFalse(usage.ingest(self.db, "local", "shared", "job", self.data)["replayed"])
        self.db.close()
        db = usage.private_db()
        self.addCleanup(db.close)
        self.assertTrue(usage.ingest(db, "local", "shared", "job", self.data)["replayed"])
        with self.assertRaises(ValueError):
            usage.ingest(db, "local", "import", "job", self.data)
        with self.assertRaises(ValueError):
            usage.ingest(db, "local", "shared", "job", dict(self.data, status="reconcile"))
        self.assertNotIn("PRIVATE", json.dumps(usage.report(db, "local")))
        self.assertEqual(usage.report(db, "local")["byChannel"]["shared"]["observedTokens"], 23)
        self.assertEqual(usage.report(db, "other")["observations"], [])

    def test_partial_measurements(self):
        data = dict(self.data, status="reconcile", providerTelemetry={"total_tokens": True, "input_tokens": -2})
        usage.ingest(self.db, "sample", "request", "job", data)
        summary = usage.report(self.db, "sample")
        self.assertEqual(summary["byChannel"]["request"],
                         dict(measured=0, observedTokens=None, reconcile=1, attempts=1))
        self.assertTrue(all(summary["observations"][0][k] is None for k in usage.COUNTERS))
        with self.assertRaises(ValueError):
            usage.ingest(self.db, "sample", "request", "different-job", data)
        with self.assertRaises(ValueError):
            usage.ingest(self.db, "sample", "request", "job", dict(data, attemptId=None))

    def test_snapshots_are_never_attributed_to_attempts(self):
        for phase in ("before", "checkpoint", "after"):
            usage.save(self.db, "sample", "programme", "job", phase,
                       dict(source="supervisor", windows=None))
        result = usage.report(self.db, "sample", "job")
        self.assertEqual(len(result["observations"]), 3)
        self.assertFalse(result["byChannel"])


if __name__ == "__main__":
    unittest.main()

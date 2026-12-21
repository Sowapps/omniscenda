"""Synthetic contract and disclosure tests for the corpus desk."""
from contextlib import redirect_stderr, redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch


SPEC = importlib.util.spec_from_file_location("corpus_desk", Path(__file__).parents[1] / "corpus.py")
desk = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(desk)
PRIVATE = "SYNTHETIC-PRIVATE-CONTENT"
KEY_PATH = "/synthetic/unopened path"


class DeskTests(unittest.TestCase):
    def invoke(self, kind, key="item-1", *options, responses, run=None):
        out, err = io.StringIO(), io.StringIO()
        calls = []
        pending = iter(responses)

        def fake(command, body, key_path):
            self.assertEqual(key_path, KEY_PATH)
            calls.append((command, body))
            return next(pending)

        positional = [kind] if key is None else [kind, key]
        with redirect_stdout(out), redirect_stderr(err):
            code = desk.main([*positional, "--key-file", KEY_PATH, *options], run=run or fake)
        self.assertNotIn(PRIVATE, out.getvalue() + err.getvalue())
        self.assertNotIn(KEY_PATH, out.getvalue() + err.getvalue())
        self.assertIsNone(next(pending, None))
        return code, json.loads(out.getvalue()) if out.getvalue() else None, err.getvalue(), calls

    def test_queue_reads_only_granted_lists_and_hides_content(self):
        replies = iter([
            {"actions": ["A20", "A21", "P04", "D01"]},
            {"requests": [{"id": "n1", "revision": 2, "state": "accepted", "payload": PRIVATE}],
             "nextCursor": PRIVATE},
            {"items": [{"id": "p1", "revision": 1, "stage": "draft", "reason": PRIVATE}]},
            {"items": [{"review": {"id": "r1", "revision": 2, "status": "queued"},
                        "conflicts": [PRIVATE]}]},
        ])
        calls = []
        def read(command, query, path):
            calls.append(command)
            return next(replies)
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(desk.main(["queue", "--key-file", KEY_PATH], run=read), 0)
        self.assertNotIn(PRIVATE, out.getvalue())
        report = json.loads(out.getvalue())
        self.assertEqual(calls, ["access:whoami", "request:list", "proposal:list", "review:list"])
        self.assertTrue(report["request"]["hasMore"])
        self.assertTrue(report["review"]["items"][0]["conflict"])
        self.assertNotIn("inspect", report["proposal"]["items"][0])
        self.assertEqual(report["request"]["items"][0]["inspect"][:2], ["request", "n1"])

    def test_queue_pages_keep_cursors_separate_and_first_record_by_id(self):
        grants = {"actions": ["A20", "A21", "P04", "P05"]}
        opaque_cursor = f"{PRIVATE}+/="
        request = {"id": "request-1", "revision": 1, "state": "accepted", "payload": PRIVATE}
        proposal = {"id": "proposal-1", "revision": 1, "stage": "draft", "reason": PRIVATE}
        code, report, err, calls = self.invoke("queue", None, "--pages", "2", "--domain", "catalogue",
            responses=[
                grants, {"requests": [request], "nextCursor": opaque_cursor},
                grants, {"requests": [dict(request, revision=2), dict(request, id="request-2")],
                         "nextCursor": "another-cursor"},
                grants, {"items": [proposal], "next": "0012"},
                grants, {"items": [dict(proposal, id="proposal-2")], "next": None},
                {"actions": ["A20", "P04", "P05"]},
            ])
        self.assertEqual((code, err), (0, ""))
        domain = {"domain": "catalogue"}
        first = dict(domain, limit=20)
        whoami = ("access:whoami", domain)
        self.assertEqual(calls, [whoami, ("request:list", first),
                                 whoami, ("request:list", dict(first, cursor=opaque_cursor)),
                                 whoami, ("proposal:list", first),
                                 whoami, ("proposal:list", dict(first, cursor=12)), whoami])
        self.assertTrue(report["request"]["hasMore"])
        self.assertFalse(report["proposal"]["hasMore"])
        self.assertEqual([(item["id"], item["revision"]) for item in report["request"]["items"]],
                         [("request-1", 1), ("request-2", 1)])
        self.assertNotIn("inspect", report["request"]["items"][0])
        self.assertEqual(report["proposal"]["items"][1]["inspect"],
                         ["proposal", "proposal-2", "--domain", "catalogue", "--revision", "1"])

    def test_queue_rejects_bad_cursors_and_discards_partial_output(self):
        for kind, field, cursor_field, grant, first, bad in [
            ("request", "requests", "nextCursor", "A20", "opaque-1", "opaque-1"),
            ("request", "requests", "nextCursor", "A20", "opaque-1", 18),
            ("request", "requests", "nextCursor", "A20", "opaque-1", "\n"),
            ("request", "requests", "nextCursor", "A20", "opaque-1", "x" * 513),
            ("proposal", "items", "next", "P04", "10", "0010"),
            ("proposal", "items", "next", "P04", "10", "9"),
            ("proposal", "items", "next", "P04", "10", str(2**63)),
            ("proposal", "items", "next", "P04", "10", PRIVATE),
        ]:
            with self.subTest(kind=kind, cursor=bad):
                grants = {"actions": [grant]}
                code, report, err, calls = self.invoke("queue", None, "--pages", "2", responses=[
                    grants, {field: [], cursor_field: first}, grants, {field: [], cursor_field: bad},
                ])
                self.assertEqual((code, report, len(calls)), (1, None, 4))
                self.assertIn("list cursor", err)

    def test_queue_loss_of_grant_and_console_refusal_stop_scan(self):
        grants = {"actions": ["A20", "P04"]}
        page = {"requests": [], "nextCursor": "resume"}
        for responses in ([grants, page, {"actions": ["P04"]}],
                          [grants, {"requests": []}, grants, {"items": []}, {"actions": ["A20"]}]):
            with self.subTest(responses=responses):
                code, report, err, _ = self.invoke("queue", None, "--pages", "2", responses=responses)
                self.assertEqual((code, report), (1, None))
                self.assertIn("List grant no longer available", err)

        replies = [subprocess.CompletedProcess([], 0, json.dumps(result).encode())
                   for result in (grants, page, grants)]
        replies.append(subprocess.CompletedProcess([], 1, PRIVATE.encode(), PRIVATE.encode()))
        with patch.object(desk.subprocess, "run", side_effect=replies) as process:
            code, report, err, _ = self.invoke("queue", None, "--pages", "2", responses=[], run=desk.console)
        self.assertEqual((code, report, process.call_count), (1, None, 4))
        self.assertIn("Inspection stopped", err)

    def test_queue_bounds_and_cli_option_scope(self):
        grants = {"actions": ["O14"]}
        replies = []
        for page in range(desk.MAX_QUEUE_PAGES):
            replies.extend([grants, {"items": [], "next": str(page + 1)}])
        code, report, _, calls = self.invoke("queue", None, "--pages", "5", responses=[*replies, grants])
        self.assertEqual(code, 0)
        self.assertTrue(report["job"]["hasMore"])
        self.assertEqual(sum(cmd == "job:list" for cmd, _ in calls), 5)
        for args in (["queue", "--pages", "0"], ["queue", "--pages", "6"],
                     ["request", "item-1", "--pages", "1"], ["queue", "--scope", "review"],
                     ["queue", "--cursor", "12"]):
            with self.subTest(args=args), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                desk.main([*args, "--key-file", KEY_PATH], run=lambda *call: self.fail(call))
            self.assertEqual(exc.exception.code, 2)

    def test_registered_actor_reads_and_arguments(self):
        def config(name):
            return json.loads((desk.ROOT / "app/config" / f"{name}.json").read_text())

        registry = config("operations") | config("extensions")
        schemas = config("parameters")["operations"]
        for kind, (op, command, envelope, identity) in desk.READS.items():
            with self.subTest(kind=kind):
                entry = registry[op]
                self.assertEqual(entry["command"], command)
                self.assertEqual(entry["access"], "actor")
                self.assertTrue(entry["route"].startswith("GET "))
                properties = schemas[op]["input"]["properties"]
                self.assertLessEqual({"id", "domain"}, properties.keys())
                self.assertEqual("revision" in properties, kind in desk.HISTORY)
                fields = schemas[op]["response"]["properties"]
                self.assertIn(envelope or identity, fields)
        self.assertEqual(registry["O01"]["command"], "access:whoami")
        self.assertTrue(registry["O01"]["route"].startswith("GET "))
        for kind, (op, command) in desk.LISTS.items():
            self.assertEqual(registry[op]["command"], command)
            self.assertEqual(registry[op]["access"], "actor")
            self.assertTrue(registry[op]["route"].startswith("GET "))
            self.assertLessEqual({"domain", "cursor", "limit"}, schemas[op]["input"]["properties"].keys())
            fields = ("requests", "nextCursor") if kind == "request" else ("items", "next")
            self.assertLessEqual(set(fields), schemas[op]["response"]["properties"].keys())
        self.assertEqual(schemas["A21"]["input"]["properties"]["scope"]["enum"], ["review"])
        self.assertIn("intakeOrigins", schemas["A21"]["response"]["properties"])

    def test_request_distinguishes_recorded_state_from_availability(self):
        row = dict(id="item-1", revision=3, state="satisfied", archived=False,
                   payload={"text": PRIVATE}, intakeOrigins=[PRIVATE], history=[
                       {"revision": 2, "assessment": {"parts": [{"answerStatus": "available"}]}},
                       {"revision": 3, "assessment": {"parts": [
                           {"disposition": "answered", "answerStatus": "withdrawn", "reason": PRIVATE}
                       ]}},
                       {"revision": 3, "event": "archived", "reason": PRIVATE},
                   ])
        code, report, err, calls = self.invoke("request", "item-1",
                                               "--revision", "3", responses=[row])
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(calls, [("request:show", {"id": "item-1", "domain": "general"})])
        self.assertEqual(report["state"], "satisfied")
        self.assertEqual(report["answerAvailability"], {"withdrawn": 1})
        self.assertNotIn("intakeOrigins", report)
        self.assertIn("answer-availability-changed-or-unverified", report["blockers"])

    def test_request_review_projects_explicit_lineage_and_read_hints(self):
        decision = {"id": "decision-1", "subjectRevision": 4, "appliedRevision": 5,
                    "controlling": False, "effective": True, "wikiStatus": "completed",
                    "outcome": PRIVATE, "appliedAt": 123, "rawDecision": PRIVATE}
        origin = {"requestRevision": 1, "assessmentId": "assessment-1", "partId": "part-1",
                  "targetId": "target-1", "proposalId": "proposal-1", "proposalRevision": 3,
                  "linkedBy": PRIVATE, "reason": PRIVATE, "linkedAt": 120,
                  "appliedDecisions": [decision, dict(decision, id="decision-2", wikiStatus=PRIVATE)]}
        row = dict(id="item-1", revision=2, state="withdrawn", archived=True, history=[],
                   payload={"text": PRIVATE}, intakeOrigins=[origin, dict(origin, proposalRevision=4)])
        grants = {"actions": ["A21", "A23", "D09", "P05"]}
        code, report, err, calls = self.invoke("request", "item-1", "--scope", "review",
            "--domain", "catalogue", "--revision", "2", responses=[row, grants])
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(calls, [("request:show", {"id": "item-1", "domain": "catalogue", "scope": "review"}),
                                 ("access:whoami", {"domain": "catalogue"})])
        self.assertTrue(report["archived"])
        self.assertEqual(report["originCount"], 2)
        self.assertEqual(report["intakeOrigins"][0], {
            "requestRevision": 1, "assessmentId": "assessment-1", "partId": "part-1",
            "targetId": "target-1", "proposalId": "proposal-1", "proposalRevision": 3,
            "appliedDecisionCount": 2, "appliedDecisions": [
                {"id": "decision-1", "subjectRevision": 4, "appliedRevision": 5,
                 "controlling": False, "effective": True, "wikiStatus": "completed"},
                {"id": "decision-2", "subjectRevision": 4, "appliedRevision": 5,
                 "controlling": False, "effective": True, "wikiStatus": "unknown"},
            ],
        })
        self.assertEqual([link["arguments"] for link in report["nextReads"]], [
            ["proposal", "proposal-1", "--domain", "catalogue", "--revision", "3"],
            ["decision", "decision-1", "--domain", "catalogue"],
            ["decision", "decision-2", "--domain", "catalogue"],
            ["proposal", "proposal-1", "--domain", "catalogue", "--revision", "4"],
        ])
        code, report, _, _ = self.invoke("request", "item-1", "--scope", "review",
                                         responses=[row, {"actions": ["A21", "A23", "D09"]}])
        self.assertEqual(code, 0)
        self.assertEqual([link["operation"] for link in report["nextReads"]], ["D09", "D09"])

    def test_request_review_bounds_empty_trace_staleness_and_revocation(self):
        options = ("request", "item-1", "--scope", "review")
        grants = {"actions": ["A21", "A23", "D09"]}
        row = dict(id="item-1", revision=3, state="accepted", history=[], intakeOrigins=[])
        code, report, _, _ = self.invoke(*options, responses=[row, grants])
        self.assertEqual((code, report["originCount"], report["intakeOrigins"]), (0, 0, []))
        code, report, _, _ = self.invoke(*options, "--revision", "2", responses=[row, grants])
        self.assertEqual((code, report["nextReads"]), (3, []))
        self.assertNotIn("intakeOrigins", report)
        for reply, rights in ((row, {"actions": ["A21", "D09"]}), (dict(row, intakeOrigins=PRIVATE), grants)):
            code, report, err, _ = self.invoke(*options, responses=[reply, rights])
            self.assertEqual((code, report), (1, None))
            self.assertIn("Inspection stopped", err)

        decision = dict(id="decision-1", subjectRevision=2, appliedRevision=3,
                        controlling=True, effective=True)
        origin = dict(requestRevision=2, assessmentId="assessment-1", partId="part-1",
                      targetId="target-1", proposalId="proposal-1", proposalRevision=2,
                      appliedDecisions=[decision] * 21)
        code, report, _, _ = self.invoke(*options, responses=[dict(row, intakeOrigins=[origin] * 21), grants])
        self.assertEqual((code, report["originCount"], len(report["intakeOrigins"])), (0, 21, 20))
        linked, = report["nextReads"]
        self.assertEqual(linked["operation"], "D09")
        self.assertEqual(report["intakeOrigins"][0]["appliedDecisionCount"], 21)
        self.assertEqual(len(report["intakeOrigins"][0]["appliedDecisions"]), 20)

    def test_request_review_console_refusal_skips_grant_read(self):
        response = subprocess.CompletedProcess([], 1, PRIVATE.encode(), PRIVATE.encode())
        with patch.object(desk.subprocess, "run", return_value=response) as process:
            code, report, err, _ = self.invoke("request", "item-1", "--scope", "review",
                                                responses=[], run=desk.console)
        self.assertEqual((code, report, process.call_count), (1, None, 1))
        self.assertIn("Inspection stopped", err)

    def test_historical_programme_and_stale_current_lookup(self):
        programme = {"plan": {"id": "item-1", "revision": 2, "status": "approved"},
                     "currentRevision": 3, "nextRun": {"id": "new-job"}}
        code, report, _, calls = self.invoke("programme", "item-1", "--revision", "2",
                                              responses=[programme])
        self.assertEqual(code, 3)
        self.assertEqual(calls[0][1]["revision"], 2)
        self.assertEqual(report["revisionCheck"], "historical")
        self.assertEqual(report["state"], "approved")
        self.assertEqual(report["nextReads"], [])

        job = {"job": {"id": "item-1", "revision": 3, "status": "running"}}
        code, report, _, calls = self.invoke("job", "item-1", "--revision", "2", responses=[job])
        self.assertEqual(code, 3)
        self.assertNotIn("revision", calls[0][1])
        self.assertEqual(report["revisionCheck"], "mismatch")
        self.assertIsNone(report["state"])
        self.assertEqual(report["nextReads"], [])

    def test_import_only_links_granted_reads_and_pins_pagination(self):
        data = {"job": {"id": "item-1", "revision": 7, "status": "queued",
                        "checkpoint": {"nextOffset": 2, "total": 4, "other": PRIVATE},
                        "binding": {"digest": PRIVATE}},
                "items": [{"status": "quarantined", "reason": PRIVATE},
                          {"status": "staged", "resultId": "result-1", "itemKey": PRIVATE}],
                "next": "12"}
        code, report, _, calls = self.invoke(
            "import", "item-1", "--domain", "catalogue", "--revision", "7", "--cursor", "4",
            responses=[data, {"actions": ["A15", "A14", "A29"]}],
        )
        self.assertEqual(code, 0)
        self.assertEqual(calls, [
            ("import:show", {"id": "item-1", "domain": "catalogue", "cursor": 4}),
            ("access:whoami", {"domain": "catalogue"}),
        ])
        self.assertEqual(report["pageCounts"], {"quarantined": 1, "staged": 1})
        self.assertEqual(report["nextReads"], [{
            "operation": "A15", "command": "import:show",
            "arguments": ["import", "item-1", "--domain", "catalogue", "--revision", "7",
                          "--cursor", "12"],
        }])

    def test_channel_projections_and_links(self):
        row = {"id": "item-1", "revision": 2, "reason": PRIVATE}
        actions = ["A03", "A11", "D03", "D09", "L01", "O15", "P05", "W05"]
        cases = [
            ("programme", {"plan": dict(row, status="approved"), "currentRevision": 2,
                           "pause": {"status": "paused", "reason": PRIVATE},
                           "nextRunState": "queued", "nextRun": {"id": "job-1"}},
             "programme-paused", ["O15"]),
            ("discovery", {"proposalId": "item-1", "revision": 2, "questions": {"q": PRIVATE},
                           "answers": {"q": PRIVATE}, "missing": ["q"], "needsRecheck": True},
             "discovery-dependencies-need-recheck", ["P05"]),
            ("proposal", {"proposal": dict(row, owner="author-1", status="draft"),
                          "currentRevision": 2, "diff": {"after": PRIVATE}, "nextAction": "check",
                          "decisionId": None},
             None, ["L01"]),
            ("measurement-receipt", {"proposal_id": "item-1", "proposalId": "draft-1",
                                     "revision": 2, "disposition": "hold", "change": PRIVATE},
             "measurement-receipt-held", ["P05"]),
            ("review", {"review": dict(row, status="assessed", kind="proposal", subjectId="draft-1",
                                       subjectRevision=1, jobId="job-1"),
                        "currentSubjectRevision": 2, "assessmentCurrent": False,
                        "canTrackJob": False, "reviewActive": False, "evidence": {"missing": [PRIVATE]}},
             "review-subject-revision-changed", ["P05"]),
            ("decision", {"decision": dict(row, status="applied", kind="result", subjectId="result-1",
                                           subjectRevision=1, reviewId="review-1", reviewRevision=2),
                          "controllingDecisionId": "successor-1", "effectiveDecisionId": "item-1",
                          "effects": [{"status": "failed", "error": PRIVATE}]},
             "decision-effects-unsettled", ["A11", "D03", "D09"]),
            ("job", {"job": dict(row, status="stopped", kind="acquisition", planId="plan-1",
                                 planRevision=4, checkpoint={"reason": PRIVATE}, stopRequested=True)},
             "job-stop-or-recovery", ["A03", "W05"]),
            ("result", {"result": dict(row, status="approved"), "decisionId": "decision-1",
                        "detailsAvailable": False, "proposalIds": ["hidden-proposal"]},
             "result-evidence-unavailable", ["D09"]),
        ]
        for kind, response, blocker, operations in cases:
            with self.subTest(kind=kind):
                code, report, _, _ = self.invoke(
                    kind, responses=[response, {"id": "author-1", "actions": actions}],
                )
                self.assertEqual(code, 0)
                if blocker:
                    self.assertIn(blocker, report["blockers"])
                self.assertEqual([link["operation"] for link in report["nextReads"]], operations)

    def test_uncertain_job_excludes_write_actions(self):
        response = {"job": {"id": "item-1", "revision": 2, "status": "failed",
                            "effectState": "unknown", "block": PRIVATE,
                            "usage": {"reconciliationRequired": True},
                            "recoveryOptions": ["recover", "reconcile-usage", "reconcile-effects"]}}
        code, report, _, _ = self.invoke(
            "acquisition-job", responses=[response, {"actions": ["A18", "O17", "W04"]}],
        )
        self.assertEqual(code, 0)
        self.assertEqual(report["nextReads"], [])
        self.assertIn("usage-requires-reconciliation", report["blockers"])
        self.assertIn("effects-require-reconciliation", report["blockers"])
        self.assertIn("unclassified-queue-block", report["blockers"])

    def test_refusal_stops_without_retry_or_raw_output(self):
        response = subprocess.CompletedProcess([], 1, PRIVATE.encode(), PRIVATE.encode())
        with patch.object(desk.subprocess, "run", return_value=response) as process:
            code, report, err, _ = self.invoke("proposal", responses=[], run=desk.console)
        self.assertEqual(code, 1)
        self.assertIsNone(report)
        self.assertIn("Inspection stopped", err)
        process.assert_called_once()
        argv = process.call_args.args[0]
        self.assertEqual(argv, ["php", str(desk.ROOT / "app/bin/console"),
                                "proposal:show", "--key-file", KEY_PATH])
        self.assertEqual(json.loads(process.call_args.kwargs["input"]),
                         {"id": "item-1", "domain": "general"})

    def test_followup_grant_refusal_discards_partial_output(self):
        response = {"proposal": {"id": "item-1", "revision": 2, "status": "draft"},
                    "currentRevision": 2}
        with patch.object(desk.subprocess, "run", side_effect=[
            subprocess.CompletedProcess([], 0, json.dumps(response).encode()),
            subprocess.CompletedProcess([], 1, PRIVATE.encode()),
        ]) as process:
            code, report, err, _ = self.invoke("proposal", responses=[], run=desk.console)
        self.assertEqual((code, report, process.call_count), (1, None, 2))
        self.assertIn("Inspection stopped", err)

    def test_malformed_timeout_and_mismatched_response_stop(self):
        failures = [
            subprocess.CompletedProcess([], 0, PRIVATE.encode()),
            subprocess.CompletedProcess([], 0, b'{"id":"wrong-id","revision":2}'),
            subprocess.TimeoutExpired(["php"], 30, output=PRIVATE),
        ]
        for reply in failures:
            with self.subTest(reply=type(reply)):
                with patch.object(desk.subprocess, "run", side_effect=[reply]) as process:
                    code, report, err, _ = self.invoke("request", responses=[], run=desk.console)
                self.assertEqual((code, report, process.call_count), (1, None, 1))
                self.assertIn("Inspection stopped", err)


if __name__ == "__main__":
    unittest.main()

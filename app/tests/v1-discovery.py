"""Offline developer tests. Run with python3 -B app/tests/v1-discovery.py."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sys
import tempfile
from threading import Barrier
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import v1_discovery as discovery
import v1_drafts as drafts
import v1_requests as requests
from v1_core import Context, Problem, connect


AUTHOR = {"id": "author", "controller": "author", "kind": "human", "actions": ["R02", "A19"]}
REVIEWER = {"id": "reviewer", "controller": "reviewer", "kind": "human", "actions": []}
FOUNDER = {"id": "founder", "controller": "founder", "kind": "human", "founder": True}
RIGHTS = dict.fromkeys(drafts.RIGHTS, True)


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        work = Path("local").resolve()
        work.mkdir(exist_ok=True)
        temporary = tempfile.TemporaryDirectory(prefix="v1-discovery-", dir=work)
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name)
        self.pages = [{"id": "subject-1", "revision": "r3", "title": "Cedar Society"}]
        projection = patch.object(requests, "catalogue", return_value={"articles": self.pages})
        projection.start()
        self.addCleanup(projection.stop)
        evidence = self.call("P10", {"source": "Synthetic register", "edition": "1", "digest": "a" * 64,
                                    "locator": "Leaf 12", "custody": "retained", "rights": RIGHTS,
                                    "origin": "Developer fixture"})
        self.evidence = evidence["evidenceId"]
        self.call("P14", {"id": self.evidence, "revision": 1, "restrictionId": evidence["verificationId"],
                          "rights": RIGHTS, "reason": "Recorded synthetic proof", "verification": "Fixture"},
                  actor=REVIEWER)
        self.row = self.call("P03", {"statement": "A festival occurred.", "locale": "en",
                                     "sources": [self.evidence]})

    def call(self, operation, data, *, actor=AUTHOR, domain="general", public=False, now=100):
        with closing(connect(self.home)) as db:
            db.execute("BEGIN IMMEDIATE")
            ctx = Context(db, self.home, actor, operation, domain, now)
            ctx.public = public
            try:
                if operation.startswith("L"):
                    result = discovery.handle(ctx, data)
                elif operation.startswith("P"):
                    result = drafts.handle(ctx, data)
                else:
                    result = requests.handle(ctx, data)
                db.commit()
                return result
            except Exception:
                db.rollback()
                raise

    def assert_problem(self, status, operation, data, **kwargs):
        with self.assertRaises(Problem) as failure:
            self.call(operation, data, **kwargs)
        self.assertEqual(failure.exception.status, status)

    def finding(self, **changes):
        return {"id": "organizer", "kind": "related_to", "label": "Festival organizer", "assertion": "relation",
                "resolution": "known", "target": "subject-1", "identityReason": "Stable register identity",
                "evidence": [{"id": self.evidence, "locator": "Leaf 12, entry 3"}],
                "period": "2032 edition", **changes}

    def gap(self, **changes):
        item = self.finding(id="programme", resolution="gap", kind="includes", label="Programme",
                            qualification="missing-from-projection", requestText="Find the 2032 festival programme.",
                            assessment={"impact": "Independent reuse", "uncertainty": "The original is unlocated",
                                        "cost": "One catalogue check", "granularity": "One edition",
                                        "representation": "separate-record", "followUp": "investigate",
                                        "rationale": "The detailed schedule can be cited separately"}, **changes)
        del item["target"]
        return item

    def answer(self, *findings):
        return {"status": "findings", "scopeChecked": "The 2032 register, leaves 11–14",
                "reason": "Recorded observations", "findings": list(findings)}

    def save(self, answers, *, revision=1, types=()):
        return self.call("L02", {"id": self.row["id"], "revision": revision, "types": list(types),
                                 "questionnaireVersion": discovery.VERSION, "reason": "First review",
                                 "answers": answers})

    def current(self):
        return self.call("P05", {"id": self.row["id"]})["proposal"]

    def validate(self, *, now=100):
        with closing(connect(self.home)) as db:
            ctx = Context(db, self.home, AUTHOR, "P08", now=now)
            ctx.public = False
            discovery.validate_for_submission(ctx, ctx.get("proposal", self.row["id"]))

    def convert_data(self, revision, finding_id="programme"):
        return {"id": self.row["id"], "revision": revision, "findingId": finding_id,
                "reason": "Request evidence for the 2032 edition"}

    def complete(self, **answers):
        return dict.fromkeys(discovery.COMMON, {"status": "deferred", "scopeChecked": "Register leaves 11–14",
                                               "reason": "Other material will be reviewed later."}) | answers

    def test_questions_and_only_supported_resolved_links(self):
        first = self.call("L01", {"id": self.row["id"], "types": "event,work"})
        self.assertEqual(first["types"], ["event", "work"])
        self.assertIn("event.organizers", first["questions"])
        self.assertIn("work.editions", first["questions"])
        ambiguous = self.finding(id="participant", resolution="ambiguous", candidates=["subject-1"])
        del ambiguous["target"]
        saved = self.save({"event.organizers": self.answer(self.finding()),
                           "unexpected": self.answer(self.finding(id="mention", assertion="mention"),
                                                     ambiguous, self.gap())}, types=["event"])
        self.assertEqual(saved["relations"], [{"kind": "related_to", "target": "subject-1",
                                               "label": "Festival organizer", "refs": [self.evidence]}])
        assertion, = [c for c in self.current()["claims"] if c.get("relationClaim")]
        self.assertIn("subject-1",assertion["text"])
        self.assertEqual(assertion["evidence"],[self.evidence])
        self.assertEqual(self.current()["relations"], saved["relations"])
        self.assertIn("event.place", saved["missing"])
        self.assertEqual(self.call("L01", {"id": self.row["id"]})["answers"], saved["answers"])

    def test_owner_scope_and_reader_projection(self):
        for op, data in [("L01", {}), ("L02", {"revision": 1}), ("L03", {"revision": 1})]:
            for actor in (REVIEWER, FOUNDER):
                self.assert_problem(404, op, {"id": self.row["id"], **data}, actor=actor)
        self.assert_problem(404, "L01", {"id": self.row["id"]}, domain="other")
        data = {"id": self.row["id"], "revision": 1, "questionnaireVersion": discovery.VERSION,
                "reason": "Check visibility", "answers": {"unexpected": self.answer(self.finding())}}
        self.assert_problem(409, "L02", data, actor=dict(AUTHOR, actions=["A19"]))
        data["answers"]["unexpected"]["findings"][0]["target"] = "subject-restricted"
        self.assert_problem(409, "L02", data)
        self.assertEqual(self.current()["revision"], 1)

    def test_prior_check_is_stale_and_complete_review_can_submit(self):
        key = self.row["id"]
        check = self.call("P07", {"id": key, "revision": 1})
        self.validate()  # Legacy draft.
        review = self.save({"unexpected": self.answer(self.finding())})
        with self.assertRaisesRegex(Problem, "Complete the questionnaire"):
            self.validate()
        self.assert_problem(409, "P07", {"id": key, "revision": review["revision"]})
        self.assert_problem(409, "P08", {"id": key, "revision": review["revision"], "checkId": check["checkId"]})
        review = self.save(self.complete(unexpected=self.answer(self.finding())), revision=review["revision"])
        self.validate()
        check = self.call("P07", {"id": key, "revision": review["revision"]})
        self.assertTrue(self.call("P08", {"id": key, "revision": review["revision"],
                                          "checkId": check["checkId"]})["submitted"])
        self.assert_problem(409, "L01", {"id": key})

    def test_scoped_absence_requires_evidence_and_creates_no_edge(self):
        absence = {"status": "supported-absence", "scopeChecked": "Only the 2032 session",
                   "reason": "Signed register explicitly states there was no organizer."}
        with self.assertRaisesRegex(Problem, "Retained evidence is required"):
            self.save({"context": absence})
        absence["evidence"] = [{"id": self.evidence, "locator": "Leaf 12, exception note"}]
        review = self.save(self.complete(context=absence, parts={"status": "no-evidence",
                           "scopeChecked": "Register leaf 12 only", "reason": "No parts described."}))
        self.assertEqual(review["relations"], [])
        self.validate()

    def test_revalidate_target_and_evidence_revisions(self):
        saved = self.save(self.complete(unexpected=self.answer(self.finding())))
        query = {"id": self.row["id"]}
        self.assertFalse(self.call("L01", query)["needsRecheck"])
        self.pages[0]["revision"] = "r4"
        stale = self.call("L01", query)
        self.assertTrue(stale["needsRecheck"])
        self.assertEqual(stale["revision"], saved["revision"])
        self.assertEqual(stale["answers"], {})
        with self.assertRaisesRegex(Problem, "dependencies changed"):
            self.validate()
        self.pages.clear()
        self.assertEqual(self.call("L01", query), stale)
        with self.assertRaisesRegex(Problem, "unavailable in the reading projection"):
            self.validate()
        self.pages.append({"id": "subject-1", "revision": "r3", "title": "Cedar Society"})
        self.assertEqual(self.call("L01", query)["answers"], saved["answers"])
        self.call("P13", {"id": self.evidence, "revision": 2, "operation": "cite",
                          "reason": "Restrict display of citation", "reviewDate": "2032-01-03"},
                  actor=REVIEWER)
        self.assertTrue(self.call("L01", query)["needsRecheck"])
        with self.assertRaisesRegex(Problem, "Independently authenticated retained evidence"):
            self.validate()

    def test_p06_hook_removes_managed_links_and_requires_fresh_review(self):
        legacy = {"kind": "part_of", "target": "parent", "label": "Parent", "refs": [self.evidence]}
        with closing(connect(self.home)) as db:
            db.execute("BEGIN IMMEDIATE")
            ctx = Context(db, self.home, AUTHOR, "P06", now=100)
            self.row = ctx.save("proposal", self.row["id"], dict(self.row, relations=[legacy]), 1)
            db.commit()
        self.save(self.complete(unexpected=self.answer(self.finding())), revision=2)
        original = drafts.save_revision

        def reset(ctx, row, changes):
            return original(ctx, row, dict(changes, **discovery.invalidate_for_revision(row)))

        with patch.object(drafts, "save_revision", side_effect=reset):
            result = self.call("P06", {"id": self.row["id"], "revision": 3, "reason": "Refine wording",
                                       "replacement": {"statement": "A spring festival occurred.",
                                                       "sources": [self.evidence]}})
        self.assertEqual(result["proposal"]["relations"], [legacy])
        self.assertTrue(self.call("L01", {"id": self.row["id"]})["needsRecheck"])
        with self.assertRaisesRegex(Problem, "Review the current questionnaire"):
            self.validate()

    def test_explicit_conversion_and_concurrent_retry_create_one_a19_receipt(self):
        review = self.save({"unexpected": self.answer(self.gap(), self.finding())})
        data = self.convert_data(review["revision"])
        self.assert_problem(403, "L03", data, actor=dict(AUTHOR, actions=["R02"]))
        self.assert_problem(409, "L03", self.convert_data(review["revision"], "organizer"))
        self.assert_problem(409, "L03", self.convert_data(1))
        self.assertFalse((self.home / "requests").exists())
        barrier = Barrier(2, timeout=5)

        def convert():
            barrier.wait()
            return self.call("L03", data)

        with ThreadPoolExecutor(max_workers=2) as pool:
            receipts = list(pool.map(lambda _: convert(), range(2)))
        self.assertEqual(receipts[0], receipts[1])
        request_id = receipts[0]["requestId"]
        request = self.call("A21", {"id": request_id})
        self.assertEqual(request["payload"]["context"], {"proposalId": self.row["id"], "findingId": "programme"})
        self.assertEqual(request["payload"]["text"], self.gap()["requestText"])
        self.assert_problem(404, "A21", {"id": request_id}, actor=REVIEWER)
        change = self.save({"unexpected": self.answer(self.gap())}, revision=review["revision"])
        self.assertEqual(self.call("L03", self.convert_data(change["revision"])), receipts[0])
        with closing(connect(self.home)) as db:
            counts = dict(db.execute("SELECT kind, COUNT(*) FROM records GROUP BY kind").fetchall())
        self.assertEqual(counts["request"], 1)
        self.assertEqual(counts["discovery_need"], 1)
        self.assertEqual(set(counts), {"proposal", "evidence", "evidence_access", "request", "discovery_need"})

    def test_failure_after_a19_rolls_back_both_stores(self):
        review = self.save({"unexpected": self.answer(self.gap())})
        data = self.convert_data(review["revision"])
        original = requests.handle
        captured = []

        def fail(ctx, body):
            captured.append(original(ctx, body)["id"])
            raise Problem(503, "Synthetic failure before the conversion receipt.")

        with patch.object(requests, "handle", side_effect=fail):
            self.assert_problem(503, "L03", data)
        self.assert_problem(404, "A21", {"id": captured[0]})
        retry = self.call("L03", data)
        self.assertNotEqual(retry["requestId"], captured[0])


if __name__ == "__main__":
    unittest.main()

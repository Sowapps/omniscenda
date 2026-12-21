"""Offline developer tests. Run with python3 -B app/tests/v1-requests.py."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
from threading import Barrier
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import v1_requests as requests
from v1_requests import access
from requests_store import Conflict, InvalidInput, NotFound, RequestStore
from v1_core import Context, Problem, connect


def dimensions(identity="subject:1", **changes):
    return {
        "identity": identity, "predicate": "foundedIn", "qualifiers": {"place": "city:2"},
        "language": "en", "period": None, "intendedUse": "reading", "accessScope": "public",
        **changes,
    }


def assessment(*parts):
    return {"reason": "Coverage reviewed", "guideRevision": "guide-7", "parts": list(parts)}


def gap(target=None):
    return {"id": "missing", "disposition": "gap", "target": dimensions() if target is None else target}


def answer():
    return {
        "id": "known", "disposition": "answered",
        "answer": {"revision": "article-r4", "reference": "record:1#passage", "evidence": "permitted passage"},
    }


def last_assessment(receipt):
    return next(event["assessment"] for event in reversed(receipt["history"]) if "assessment" in event)


class RequestStoreTests(unittest.TestCase):
    def setUp(self):
        work = Path("local")
        work.mkdir(exist_ok=True)
        temporary = tempfile.TemporaryDirectory(prefix="v1-requests-", dir=work)
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name)
        self.store = RequestStore(self.home)

    def call(self, operation, data, *, pages=(), token="test-command", replay=False):
        actor = {"id": "reader", "actions": ["R02", "A23"]}
        with closing(connect(self.home.resolve())) as db, db, patch.object(
            requests, "catalogue", return_value={"articles": pages}
        ):
            db.execute("BEGIN IMMEDIATE")
            ctx = Context(db, self.home.resolve(), actor, operation)
            ctx.public = False
            ctx.token = token
            return requests.replay(ctx, data) if replay else requests.handle(ctx, data)

    def test_unknown_review_action_keeps_all_parts_and_bindings(self):
        pages = [{"id": "emile", "revision": 1, "slug": "emile", "title": "Emile",
                  "type": "person", "lang": "en"}]
        row = self.call("A19", {"text": "Emile? Emile: birth date; birthplace", "locale": "en"}, pages=pages)
        previous = last_assessment(row)
        answered, first, second = previous["parts"]
        data = {"id": row["id"], "revision": row["revision"], "previousAssessmentId": previous["id"],
                "assessment": assessment({"id": first["id"], "disposition": "rejected"})}
        with self.assertRaisesRegex(InvalidInput, "assessment action"):
            self.call("A23", dict(data, action="revie"), pages=pages)
        self.assertEqual(self.call("A21", {"id": row["id"]}, pages=pages)["history"], row["history"])
        self.assertTrue(self.store.show_target(first["targetId"])["active"])
        reviewed = self.call("A23", dict(data, action="review"), pages=pages)
        self.assertEqual(last_assessment(reviewed)["parts"], [
            answered, {"id": first["id"], "disposition": "rejected", "reviewed": True, "query": first["query"]},
            second,
        ])
        self.assertFalse(self.store.show_target(first["targetId"])["active"])
        self.assertTrue(self.store.show_target(second["targetId"])["active"])
        replayed = self.call("A23", {"id": row["id"]}, pages=pages, replay=True)
        self.assertEqual(replayed, reviewed)

    def test_subject_choice_keeps_unrelated_rejection_when_part_numbers_shift(self):
        pages = [{"id": key, "revision": 1, "slug": key, "title": title, "type": "person", "lang": "en"}
                 for key, title in (("emile-1", "Emile"), ("emile-2", "Emile"), ("lea", "Lea"))]
        row = self.call("A19", {"text": "Emile: birth date and birthplace? Lea: birth date",
                                "locale": "en"}, pages=pages)
        previous = last_assessment(row)
        gap = previous["parts"][-1]
        self.call("A23", {"id": row["id"], "revision": row["revision"], "action": "review",
                          "previousAssessmentId": previous["id"],
                          "assessment": assessment({"id": gap["id"], "disposition": "rejected"})}, pages=pages)
        payload = dict(row["payload"], context={"subjectChoices": {"1": "emile-1"}})
        data = {"id": row["id"], "revision": row["revision"], "reason": "Subject selected",
                "action": "clarify", "payload": payload}
        revised = self.call("A22", data, pages=pages)
        first, second, third = last_assessment(revised)["parts"]
        self.assertNotEqual(third["id"], gap["id"])
        self.assertEqual((third["disposition"], third["reviewed"], third["query"]), ("rejected", True, gap["query"]))
        self.assertFalse(self.store.show_target(gap["targetId"])["active"])
        self.assertTrue(all("targetId" in part for part in (first, second)))
        edited = self.call("A22", dict(data, revision=revised["revision"], action="revise",
                                      payload={"locale": "en", "text": "Lea: birth date"}), pages=pages)
        self.assertEqual(last_assessment(edited)["parts"][0]["disposition"], "gap")
        self.assertTrue(self.store.show_target(gap["targetId"])["active"])

    def test_catalogue_shift_keeps_rejection_on_the_original_question(self):
        self.catalogue_shift()

    def test_legacy_rejection_survives_catalogue_shift_by_unique_target(self):
        self.catalogue_shift(legacy=True)

    def test_rechecking_before_subject_choice_keeps_legacy_rejection(self):
        self.catalogue_shift(legacy=True, recheck_first=True)

    def test_rechecking_before_subject_choice_keeps_current_rejection(self):
        self.catalogue_shift(recheck_first=True)

    def catalogue_shift(self, legacy=False, recheck_first=False):
        pages = [{"id": key, "revision": 1, "slug": key, "title": title, "type": "person", "lang": "en"}
                 for key, title in (("emile-1", "Emile"), ("emile-2", "Emile"), ("lea", "Lea"),
                                    ("nora-1", "Nora"), ("nora-2", "Nora"))]
        payload = {"text": "Emile? Nora: birth date and birthplace? Lea: birth date", "locale": "en"}
        if legacy:
            with patch.object(requests, "gap_origins", return_value=None):
                row = self.call("A19", payload, pages=pages)
        else:
            row = self.call("A19", payload, pages=pages)
        previous = last_assessment(row)
        gap = previous["parts"][-1]
        data = {"id": row["id"], "revision": row["revision"], "action": "review",
                "previousAssessmentId": previous["id"],
                "assessment": assessment({"id": gap["id"], "disposition": "rejected"})}
        reviewed = self.call("A23", data, pages=pages)
        if recheck_first:
            first = self.call("A23", dict(data, action="resolve", previousAssessmentId=last_assessment(reviewed)["id"]),
                              pages=pages[:-1], token="resolve-1")
            self.assertEqual(last_assessment(first)["parts"][-1]["disposition"], "rejected")
            self.assertFalse(self.store.show_target(gap["targetId"])["active"])
        payload = dict(row["payload"], context={"subjectChoices": {"1": "emile-1"}})
        revised = self.call("A22", {"id": row["id"], "revision": row["revision"], "reason": "Subject",
                                    "action": "clarify", "payload": payload}, pages=pages[:-1])
        current = last_assessment(revised)
        self.assertNotEqual(current["parts"][-1]["id"], gap["id"])
        self.assertEqual([p["disposition"] for p in current["parts"]], ["answered", "gap", "gap", "rejected"])
        self.assertFalse(self.store.show_target(gap["targetId"])["active"])
        rechecked = self.call("A23", dict(data, revision=revised["revision"], action="resolve",
                                          previousAssessmentId=current["id"]), pages=pages, token="resolve-2")
        self.assertEqual(last_assessment(rechecked)["parts"][-1]["disposition"], "rejected")
        self.assertFalse(self.store.show_target(gap["targetId"])["active"])
        for receipt in (row, reviewed, revised, rechecked):
            self.assertTrue(all("origins" not in e.get("assessment", {}) for e in receipt["history"]))

    def test_clarifying_one_namesake_preserves_other_questions(self):
        pages = [{"id": key, "revision": 1, "slug": key, "title": title, "type": "person", "lang": "en"}
                 for key, title in (("emile-1", "Emile"), ("emile-2", "Emile"), ("lea", "Lea"))]
        row = self.call("A19", {"text": "Emile? Lea? Emile: birth date", "locale": "en"}, pages=pages)
        self.assertEqual([choice["question"] for choice in row["choices"]], [1, 1, 3, 3])
        payload = dict(row["payload"], context={"subjectChoices": {"1": "lea"}})
        data = {"id": row["id"], "revision": row["revision"], "reason": "Subject selected",
                "action": "clarify", "payload": payload}
        with self.assertRaisesRegex(Problem, "current subject choice"):
            self.call("A22", data, pages=pages)
        revised = self.call("A22", dict(data, payload=dict(
            payload, context={"subjectChoices": {"1": "emile-1"}}
        )), pages=pages)
        self.assertEqual(revised["revision"], row["revision"] + 1)
        self.assertEqual([part["answer"]["subjectId"] for part in last_assessment(revised)["parts"]
                          if "answer" in part], ["emile-1", "lea"])
        self.assertEqual([choice["question"] for choice in revised["choices"]], [3, 3])
        self.assertEqual(self.call("A22", {"id": row["id"]}, pages=pages, replay=True), revised)

    def test_partial_coverage_sharing_withdrawal_and_archive(self):
        alice = {"text": "Private translation Alice", "locale": "en", "context": {"hint": "secret A"}}
        bob = {"text": "Private wording Bob", "intendedUse": "reading"}
        self.assertEqual(self.store.create("alice", "same-id", alice)["state"], "proposed")
        self.store.create("bob", "same-id", bob)
        allowed = lambda actor, _: actor == "alice"
        alice_receipt = self.store.qualify(
            "reviewer", "alice", "same-id", 1, "coverage-a", assessment(answer(), gap()),
            answer_access=allowed,
        )
        self.assertEqual(alice_receipt["state"], "partially-satisfied")
        self.assertEqual(last_assessment(alice_receipt)["parts"][0]["answer"]["revision"], "article-r4")
        bob_receipt = self.store.qualify("reviewer", "bob", "same-id", 1, "coverage-b", assessment(gap()))
        target = last_assessment(bob_receipt)["parts"][0]["targetId"]
        self.assertEqual(last_assessment(alice_receipt)["parts"][1]["targetId"], target)
        self.assertNotIn("Private translation Alice", json.dumps(bob_receipt))
        self.assertNotIn("Private wording Bob", json.dumps(alice_receipt))
        self.assertEqual(self.store.list_targets()["targets"], [self.store.show_target(target)])
        self.assertEqual(set(self.store.show_target(target)), {"id", "active", "dimensions"})
        with self.assertRaises(NotFound):
            self.store.show("eve", "same-id")
        self.assertEqual(self.store.list_requests("eve")["requests"], [])

        withdrawn = self.store.revise("alice", "same-id", 1, "No longer needed", action="withdraw")
        self.assertEqual(withdrawn["state"], "withdrawn")
        self.assertEqual(withdrawn["revision"], 2)
        self.assertEqual(self.store.show("bob", "same-id")["state"], "accepted")
        self.assertTrue(self.store.show_target(target)["active"])
        self.store.archive("alice", "same-id", 2, "Keep closed receipt in archive")
        reopened = RequestStore(self.home)
        self.assertEqual(reopened.list_requests("alice")["requests"], [])
        self.assertEqual(reopened.list_requests("alice", archived=True)["requests"][0]["id"], "same-id")
        saved = reopened.show("alice", "same-id")
        part = last_assessment(saved)["parts"][0]
        self.assertEqual(part["answerStatus"], "restricted")
        self.assertNotIn("permitted passage", json.dumps(saved))
        self.assertNotIn("article-r4", json.dumps(saved))
        self.assertEqual(saved["revisions"][0]["payload"], alice)
        self.assertEqual(saved["history"][-1]["event"], "archived")
        legacy = reopened.show("alice", "same-id", answer_access=access([]))
        self.assertEqual(last_assessment(legacy)["parts"][0]["answerStatus"], "restricted")
        self.assertNotIn("permitted passage", json.dumps(legacy))
        for refs in (None, [], ["legacy"], [{}], [{"subjectId": []}]):
            self.assertFalse(access([])("alice", {"references": refs}))
        saved = reopened.show("alice", "same-id", answer_access=lambda *_: "superseded")
        self.assertEqual(last_assessment(saved)["parts"][0]["answer"]["revision"], "article-r4")
        self.assertEqual(last_assessment(saved)["parts"][0]["answerStatus"], "superseded")
        saved = reopened.show("alice", "same-id", answer_access=lambda *_: "withdrawn")
        self.assertEqual(last_assessment(saved)["parts"][0]["answerStatus"], "withdrawn")
        self.assertNotIn("record:1#passage", json.dumps(saved))
        reopened.abandon("reviewer", "bob", "same-id", 1, "No practicable source")
        self.assertFalse(reopened.show_target(target)["active"])

    def test_existing_answer_and_revisions(self):
        original = {"text": "Which organization?"}
        self.store.create("owner", "r", original)
        self.assertEqual(self.store.create("owner", "r", original)["revision"], 1)
        with self.assertRaises(Conflict):
            self.store.create("owner", "r", {"text": "Different submission"})
        with self.assertRaises(NotFound):
            self.store.revise("other", "r", 1, "Private", payload=original)
        unclear = assessment({"id": "subject", "disposition": "clarification"})
        receipt = self.store.qualify("reviewer", "owner", "r", 1, "ask", unclear)
        self.assertEqual(receipt["state"], "needs-clarification")
        receipt = self.store.revise("owner", "r", 1, "Specify identity",
                                    payload={"text": "Which organization funded subject 1?"}, action="clarify")
        self.assertEqual(receipt["revision"], 2)
        with self.assertRaises(Conflict):
            self.store.qualify("reviewer", "owner", "r", 1, "stale", assessment(answer()))
        receipt = self.store.qualify("reviewer", "owner", "r", 2, "covers", assessment(answer()))
        self.assertEqual(receipt["state"], "satisfied")
        self.assertEqual(self.store.list_targets()["targets"], [])
        replay = self.store.qualify("reviewer", "owner", "r", 2, "covers", assessment(answer()))
        self.assertEqual(receipt, replay)
        with self.assertRaises(Conflict):
            self.store.qualify("reviewer", "owner", "r", 2, "stale-coverage", assessment(gap()))
        amended = self.store.qualify("reviewer", "owner", "r", 2, "recheck", assessment(gap()),
                                     previous_assessment_id="covers")
        self.assertEqual(amended["state"], "accepted")
        self.assertEqual(amended["history"][-2]["state"], "satisfied")
        self.assertEqual(len(self.store.list_targets()["targets"]), 1)

    def test_matching_dimensions_and_cursors(self):
        for index, variant in enumerate((
            dimensions(),
            dimensions(accessScope="restricted"),
            dimensions(language="fr"),
            dimensions(intendedUse="research"),
        )):
            request_id = str(index)
            self.store.create("actor", request_id, {"text": "Identical spelling"})
            self.store.qualify("reviewer", "actor", request_id, 1, "check", assessment(gap(variant)))
        page = self.store.list_requests("actor", state="accepted", limit=2)
        self.assertEqual([row["id"] for row in page["requests"]], ["0", "1"])
        tail = self.store.list_requests("actor", cursor=page["nextCursor"], limit=2)
        self.assertEqual([row["id"] for row in tail["requests"]], ["2", "3"])
        self.assertIsNone(tail["nextCursor"])
        targets = self.store.list_targets(limit=2)
        remaining = self.store.list_targets(cursor=targets["nextCursor"], limit=2)
        self.assertEqual(len(targets["targets"] + remaining["targets"]), 4)
        self.assertIsNone(remaining["nextCursor"])

    def test_import_resume_and_atomic_failure(self):
        first = {"key": "item-1", "target": dimensions()}
        second = {"key": "item-2", "target": dimensions("subject:2")}
        result = self.store.import_page("programme", "r1", None, "page-2", [first])
        self.assertEqual(result, {"nextCursor": "page-2", "done": False, "added": 1, "skipped": 0})
        resumed = RequestStore(self.home)
        self.assertEqual(resumed.import_checkpoint("programme", "r1"), {"nextCursor": "page-2", "done": False})
        self.assertEqual(resumed.import_page("programme", "r1", None, "page-2", [first]), result)
        conflict = {"key": "item-1", "target": dimensions("other")}
        with self.assertRaises(Conflict):
            resumed.import_page("programme", "r1", "page-2", None, [second, conflict])
        self.assertEqual(len(resumed.list_targets(active=None)["targets"]), 1)
        self.assertEqual(resumed.import_checkpoint("programme", "r1")["nextCursor"], "page-2")
        final = resumed.import_page("programme", "r1", "page-2", None, [first, second])
        self.assertEqual(final, {"nextCursor": None, "done": True, "added": 1, "skipped": 1})
        self.assertEqual(resumed.import_page("programme", "r1", "page-2", None, [first, second]), final)
        self.assertEqual(resumed.import_page("programme", "r1", None, "page-2", [first]), result)
        with self.assertRaises(Conflict):
            resumed.import_page("programme", "r1", None, "page-2", [second])
        self.assertEqual(len(resumed.list_targets()["targets"]), 2)

    def test_concurrent_initialization_target_binding_and_page_replay(self):
        home = self.home / "concurrent"
        start = Barrier(8)

        def work(index):
            start.wait(timeout=10)
            store = RequestStore(home)
            actor = f"actor-{index}"
            store.create(actor, "r", {"text": f"Private need {index}"})
            receipt = store.qualify("reviewer", actor, "r", 1, "assessment", assessment(gap()))
            imported = store.import_page("programme", "r1", None, None,
                                         [{"key": "same-item", "target": dimensions()}])
            return last_assessment(receipt)["parts"][0]["targetId"], imported

        with ThreadPoolExecutor(max_workers=8) as pool:
            outcomes = list(pool.map(work, range(8)))
        self.assertTrue(all(result == outcomes[0] for result in outcomes))
        store = RequestStore(home)
        self.assertEqual(len(store.list_targets()["targets"]), 1)
        for index in range(8):
            self.assertEqual(store.show(f"actor-{index}", "r")["state"], "accepted")

    def test_private_modes_and_reversible_storage_activation(self):
        location = self.store.path
        self.assertEqual(location.parent.stat().st_mode & 0o777, 0o700)
        self.assertEqual(location.stat().st_mode & 0o777, 0o600)
        self.store.create("owner", "r", {"text": "Preserve this receipt"})
        with closing(sqlite3.connect(location)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 1)
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
        backup = self.home / "requests-v1-suspended"
        location.parent.rename(backup)
        self.assertFalse(location.exists())
        backup.rename(location.parent)
        self.assertEqual(RequestStore(self.home).show("owner", "r")["payload"]["text"], "Preserve this receipt")

    def test_invalid_payloads_and_unknown_database_schema(self):
        for payload in ({"text": " "}, {"text": "valid", "context": []},
                        {"text": "valid", "context": {1: "not a JSON key"}},
                        {"text": "valid", "context": {"x": float("nan")}}):
            with self.assertRaises(InvalidInput):
                self.store.create("actor", "r", payload)
        self.assertEqual(self.store.list_requests("actor")["requests"], [])
        with closing(sqlite3.connect(self.store.path)) as db:
            db.execute("PRAGMA user_version = 99")
        with self.assertRaises(Conflict):
            RequestStore(self.home)


if __name__ == "__main__":
    unittest.main(verbosity=2)

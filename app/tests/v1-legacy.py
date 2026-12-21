"""Exercise the integrated legacy lifecycle with synthetic articles and real reader projections."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
from v1_core import Context, Problem, connect
from v1_catalogue import catalogue
from v1_decisions import handle, open_review
from v1_legacy import KIND, read_origin
from v1_maintenance import handle as maintenance, legacy_bytes
from v1_public import process, snapshot
from v1_reader import bridge, search


ACTIONS = [f"D{i:02}" for i in range(1, 20)]
FOUNDER = {"id": "founder", "controller": "founder", "kind": "human", "founder": True}
AUTHOR = {"id": "author", "controller": "author", "kind": "human"}
REVIEWER = {"id": "reviewer", "controller": "reviewer", "kind": "agent", "actions": ACTIONS}
VALIDATOR = {"id": "validator", "controller": "validator", "kind": "human", "actions": ACTIONS}
AGENT = dict(VALIDATOR, id="agent", controller="agent", kind="agent")
ID = "old-station"


class LegacyTest(unittest.TestCase):
    def setUp(self):
        root = Path(os.environ.get("V1_LEGACY_TEST_ROOT", ".")).resolve()
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory(dir=root)))
        self.home = self.work / "instance"
        self.home.mkdir(mode=0o700)
        for name in ("keys", "data"):
            (self.home / name).mkdir(mode=0o700)
        self.data = self.home / "data" / "state.json"
        self.db = connect(self.home)
        self.addCleanup(self.db.close)

        def authorize_reviewer(ctx):
            ctx.save("actor", REVIEWER["id"], dict(REVIEWER, expires=None, suspensions={}), global_scope=True)
            ctx.save("grant", "grant-reviewer", dict(principal=REVIEWER["id"], actions=["D04"],
                     issuedAt=ctx.now, expires=ctx.now + 3600, ceiling=0))

        self.transaction(authorize_reviewer, self.context("O03"))
        policy = {"read": True, "reference": True, "export": False, "quote": False,
                  "attribution": "Synthetic archive", "revoked": False}
        article = {"id": ID, "slug": "old-station-slug", "title": "Old station", "lead": "Original lead",
                   "type": "Building", "lang": "en", "kind": "subject", "allowed": True, "published": True,
                   "revision": 7, "policy": policy, "leadRefs": ["register"], "facts": [], "relations": [],
                   "sections": [{"heading": "Date", "text": "Original date", "refs": ["register"]}],
                   "sources": [{"id": "register", "title": "Synthetic register", "locator": "p. 7",
                                "url": "https://example.test/register", "policy": dict(policy, export=True)}],
                   "variants": {"title": [{"lang": "fr", "text": "Ancienne gare", "reviewed": True, "revision": 7}]}}
        self.legacy = {"catalog": {ID: article}, "catalogVersions": {ID: [dict(article, revision=6)]},
                       "protected": {ID: True}, "history": []}
        self.write_legacy()

    def write_legacy(self):
        stage = self.data.with_suffix(".pending")
        stage.touch(mode=0o600, exist_ok=False)
        stage.write_bytes(legacy_bytes(self.legacy))
        stage.replace(self.data)

    def context(self, operation="R01", actor=FOUNDER):
        return Context(self.db, self.home, actor, operation)

    def transaction(self, fn, ctx):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            result = fn(ctx)
        except BaseException:
            self.db.rollback()
            raise
        self.db.commit()
        return result

    def call(self, operation, data, actor=FOUNDER):
        def run(ctx):
            result = handle(ctx, data)
            return process(ctx, result) if operation in ("D13", "D15") else result
        return self.transaction(run, self.context(operation, actor))

    def proposal(self, key, revision, kind="correction"):
        def seed(ctx):
            evidence = key + "-cite"
            ctx.save("evidence", evidence, {"source": "register", "edition": "fixture", "locator": "p. 9",
                "digest": "a" * 64, "origin": "original", "upstream": [], "authenticated": True,
                "authenticatedByController": "registrar", "custody": "retained", "status": "active",
                "rights": {use: True for use in ("retain", "cite", "display", "redistribute")}})
            row = ctx.save("proposal", key, {"status": "pending", "type": kind, "authorController": "author",
                "statement": "Corrected lead", "title": "Proposed title", "locale": "en",
                "base": {"id": ID, "revision": revision}, "evidence": [evidence],
                "claims": [{"id": "date", "heading": "Date", "text": "Corrected date", "evidence": [evidence]}]})
            return open_review(ctx, "proposal", row)
        return self.transaction(seed, self.context("P08", AUTHOR))

    def assess(self, review, outcome):
        claimed = self.call("D02", {"id": review["id"], "revision": review["revision"], "duration": 60}, REVIEWER)
        evidence = review["subjectId"] + "-cite"
        return self.call("D04", {"id": claimed["id"], "revision": claimed["revision"],
            "assignmentId": claimed["assignment"]["id"], "recommendation": outcome, "reason": "Read the register.",
            "evidenceInspected": [evidence], "findings": [{"claimId": "date", "verdict": "supported",
                "reason": "Matches the reviewed passage.", "evidence": [evidence]}]}, REVIEWER)

    def preview(self, review, outcome="approve", actor=FOUNDER):
        return self.call("D06", {"kind": "proposal", "subjectId": review["subjectId"],
            "revision": review["subjectRevision"], "reviewId": review["id"], "reviewRevision": review["revision"],
            "outcome": outcome}, actor)

    def record(self, review, outcome="approve", predecessor=None):
        preview = self.preview(review, outcome)
        self.assertEqual(preview["status"], "ready", preview)
        data = {"previewId": preview["id"], "reason": "Reviewed changes."}
        if predecessor:
            data["id"] = predecessor["id"]
        return self.call("D12" if predecessor else "D07", data)

    def apply(self, decision):
        return self.call("D13", {"id": decision["id"], "decisionId": decision["id"],
                                  "revision": decision["subjectRevision"]})

    def hits(self, lang="fr"):
        return search(self.context(), {"id": ID}, lang)["hits"]

    def test_correct_withdraw_and_restore_at_stable_urls(self):
        originals = {lang: self.hits(lang)[0] for lang in ("fr", "en")}
        original_bytes = self.data.read_bytes()
        targets = {"fr": "Ancienne gare", "en": "Old station"}
        for lang, hit in originals.items():
            self.assertEqual((hit["id"], hit["revision"], hit["title"]), (ID, 7, targets[lang]))
        first = self.record(self.assess(self.proposal("first", 7), "approve"))
        first_receipt = self.apply(first)
        self.assertEqual(first_receipt["effects"][1]["status"], "completed", first_receipt)
        self.assertEqual(self.apply(first), first_receipt)
        self.assertEqual(self.context().get(KIND, ID)["origin"]["references"], ["register"])
        for lang, hit in originals.items():
            current = self.hits(lang)[0]
            self.assertEqual((current["url"], current["revision"], current["title"]), (hit["url"], 8, hit["title"]))
        history = bridge(self.context(), "en", "history", id=ID)
        self.assertEqual(history["revisions"], [6, 7, 8])
        self.assertIn("8", history["dates"])
        self.assertEqual(bridge(self.context(), "en", "catalogue")["articles"][0]["lead"], "Corrected lead")
        self.assertEqual(catalogue(self.context(), "en", export=True)["articles"], [])
        self.assertEqual(self.preview(self.assess(self.proposal("stale", 7), "approve"))["status"], "blocked")

        withdrawal = self.record(self.assess(self.proposal("withdraw", 8, "withdrawal"), "approve"))
        self.assertEqual(self.apply(withdrawal)["effects"][1]["status"], "completed")
        self.assertEqual(self.hits(), [])
        with self.assertRaises(Problem) as failure:
            bridge(self.context(), "en", "history", id=ID)
        self.assertEqual(failure.exception.status, 404)
        reopen = self.call("D11", {"id": withdrawal["id"], "revision": 2, "configurationRevision": 0,
            "requestId": "reconsider-withdrawal", "reason": "New independent review.", "scope": "replacement"})
        review = self.assess(reopen["review"], "decline")
        self.assertEqual(self.preview(review, "decline", actor=AGENT)["status"], "blocked")
        self.assertEqual(self.apply(self.record(review, "decline", withdrawal))["effects"][1]["status"], "completed")
        self.assertEqual(self.hits()[0]["revision"], 10)
        self.assertEqual(self.hits()[0]["url"], originals["fr"]["url"])
        self.assertEqual(bridge(self.context(), "en", "history", id=ID)["revisions"], [6, 7, 8, 10])
        operator = {"id": "local", "kind": "operator"}
        maintenance(self.context("O23", operator), {"action": "install"})
        backup = self.work / "backup.zip"
        maintenance(self.context("O24", operator), {"scope": "instance", "destination": str(backup)})
        with ZipFile(backup) as archive:
            self.assertTrue({"legacy.json", "application.sqlite"}.issubset(archive.namelist()))
        self.assertEqual(self.data.read_bytes(), original_bytes)

    def test_failed_effect_requires_current_founder_to_reconcile(self):
        decision = self.record(self.assess(self.proposal("retry", 7), "approve"))
        with patch("v1_legacy.project", return_value=None):
            receipt = self.apply(decision)["effects"][1]
        self.assertEqual(receipt["status"], "failed")
        self.assertEqual(self.hits()[0]["revision"], 7)
        data = {"id": decision["id"], "receiptId": receipt["id"], "revision": receipt["revision"],
                "reason": "Check the reviewed effect again."}
        blocked = self.call("D15", data, AGENT)
        self.assertEqual((blocked["status"], blocked["error"]), ("failed", "Current decision validator required."))
        self.assertIsNone(self.context().get(KIND, ID, optional=True))
        restored = self.call("D15", dict(data, revision=blocked["revision"]))
        self.assertEqual(restored["status"], "completed")
        self.assertEqual(self.hits()[0]["revision"], 8)

    def test_human_protection_and_live_rights(self):
        review = self.assess(self.proposal("protect", 7), "approve")
        for actor in (AGENT, VALIDATOR):
            self.assertEqual(self.preview(review, actor=actor)["reason"],
                             "Existing legacy publications require founder review.")
        decision = self.record(review)
        self.legacy["history"].append({"op": "reconsider", "url": "https://example.test/register", "published": False})
        self.write_legacy()
        with self.assertRaises(Problem) as failure:
            self.apply(decision)
        self.assertEqual(failure.exception.status, 404)
        self.assertEqual(self.hits(), [])
        self.assertIsNone(self.context().get(KIND, ID, optional=True))
        self.legacy["history"].append({"op": "reconsider", "url": "https://example.test/register", "published": True})
        self.write_legacy()
        self.assertEqual(self.apply(decision)["effects"][1]["status"], "completed")
        self.assertEqual(self.hits()[0]["revision"], 8)
        self.legacy["history"].append({"op": "reconsider", "url": "https://example.test/register", "published": False})
        self.write_legacy()
        self.assertEqual(self.hits(), [])
        self.legacy["history"].pop()
        self.write_legacy()
        self.assertEqual(self.hits()[0]["revision"], 8)
        ctx = self.context("P13")
        row = ctx.get("evidence", "protect-cite")
        self.transaction(lambda c: c.save("evidence", row["id"], dict(row, rights={}), row["revision"]), ctx)
        self.assertEqual(snapshot(self.home)["legacyOverlays"][ID]["current"]["mode"], "hidden")
        self.assertEqual(self.hits(), [])

    def test_changed_legacy_base_and_bridge_integrity_fail_closed(self):
        first = self.record(self.assess(self.proposal("first", 7), "approve"))
        competing = self.record(self.assess(self.proposal("competing", 7), "approve"))
        article = self.legacy["catalog"][ID]
        original = article["lead"]
        article["lead"] = "Different incumbent with the same revision"
        self.write_legacy()
        with self.assertRaises(Problem) as failure:
            self.apply(first)
        self.assertEqual((failure.exception.status, str(failure.exception)), (409, "Reviewed legacy target changed."))
        article["lead"] = original
        self.write_legacy()
        self.assertEqual(self.apply(first)["effects"][1]["status"], "completed")
        with self.assertRaises(Problem) as failure:
            self.apply(competing)
        self.assertEqual((failure.exception.status, str(failure.exception)), (409, "Target revision changed."))
        later = self.record(self.assess(self.proposal("later", 8), "approve"))
        article["revision"] = 8
        self.write_legacy()
        self.assertEqual(self.hits(), [])
        with self.assertRaises(Problem) as failure:
            self.apply(later)
        self.assertEqual(failure.exception.status, 409)
        self.assertEqual(self.context().get(KIND, ID)["revision"], 1)
        self.data.write_bytes(b'{"version":1,"payload":"[]","sha256":"bad"}')
        with self.assertRaises(Problem) as failure:
            read_origin(self.context(), ID)
        self.assertEqual(failure.exception.status, 503)


if __name__ == "__main__":
    unittest.main()

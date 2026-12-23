"""Exercise the integrated legacy lifecycle with synthetic articles and real reader projections."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
from v1_accounts import authorize
from v1_core import Context, Problem, connect
from v1_catalogue import catalogue
from v1_decisions import handle, open_review
from v1_fields import edit_fields
from v1_legacy import KIND, check_enrichment, read_origin
from v1_maintenance import handle as maintenance, legacy_bytes
from v1_public import process, snapshot
from v1_reader import bridge, search


ACTIONS = [f"D{i:02}" for i in range(1, 20)]
FOUNDER = {"id": "founder", "controller": "founder", "kind": "human", "founder": True}
AUTHOR = {"id": "author", "controller": "author", "kind": "human"}
REVIEWER = {"id": "reviewer", "controller": "reviewer", "kind": "agent",
            "editorialRole": "reviewer", "actions": ["D02", "D04"]}
VALIDATOR = {"id": "validator", "controller": "validator", "kind": "human", "actions": ACTIONS}
AGENT = dict(VALIDATOR, id="agent", controller="agent", kind="agent", editorialRole="validator",
             actions=["D06", "D07", "D11", "D12", "D13", "D15"])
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

        def seed_authority(ctx):
            for actor in (REVIEWER, AGENT):
                key = actor["id"]
                ctx.save("actor", key, dict(actor, expires=None, suspensions={}), global_scope=True)
                ctx.save("grant", "grant-" + key, dict(principal=key, actions=actor["actions"],
                         issuedAt=ctx.now, expires=ctx.now + 3600, ceiling=0))

        self.transaction(seed_authority, self.context("O03"))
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
            if actor.get("editorialRole"):
                ctx = Context(ctx.db, ctx.home, authorize(ctx), ctx.op, ctx.domain, ctx.now)
            result = handle(ctx, data)
            return process(ctx, result) if operation in ("D13", "D15") else result
        return self.transaction(run, self.context(operation, actor))

    def proposal(self, key, revision, kind="correction", *, enrichment=False, target=ID, heading=None):
        def seed(ctx):
            evidence = key + "-cite"
            ctx.save("evidence", evidence, {"source": "register", "edition": "fixture", "locator": "p. 9",
                "digest": "a" * 64, "origin": "original", "upstream": [], "authenticated": True,
                "authenticatedByController": "registrar", "custody": "retained", "status": "active",
                "rights": {use: True for use in ("retain", "cite", "display", "redistribute", "translate")}})
            statement = "New context" if enrichment else "Corrected lead"
            claims = [{"id": "date", "heading": "Date", "text": "Corrected date", "evidence": [evidence]}]
            if enrichment:
                claims[0]["text"] = "Additional date"
                claims.insert(0, {"id": "context", "text": statement, "evidence": [evidence]})
                if heading:
                    claims[0]["heading"] = heading
            row = {"status": "pending", "type": kind, "authorController": "author",
                   "statement": statement, "title": "Proposed title", "locale": "en",
                   "base": {"id": target, "revision": revision} if revision else None, "evidence": [evidence],
                   "claims": claims, **({"enrichment": True} if enrichment else {})}
            if kind == "new":
                row = edit_fields(ctx, {
                    "category": "Reference",
                    "facts": [{"id": "opened", "label": "Opening", "status": "documented",
                               "value": "1905", "evidence": [evidence]}],
                    "variants": [{"field": "lead", "lang": "fr", "text": "Introduction française"}],
                }, dict(row, sources=[evidence], relations=[
                    {"kind": "located_in", "target": ID, "label": "Station", "refs": [evidence]},
                ]))
            row = ctx.save("proposal", key, row)
            return open_review(ctx, "proposal", row)
        return self.transaction(seed, self.context("P08", AUTHOR))

    def assess(self, review, outcome, actor=REVIEWER):
        claimed = self.call("D02", {"id": review["id"], "revision": review["revision"], "duration": 60}, actor)
        evidence = review["subjectId"] + "-cite"
        row = self.context().get("proposal", review["subjectId"], review["subjectRevision"])
        return self.call("D04", {"id": claimed["id"], "revision": claimed["revision"],
            "assignmentId": claimed["assignment"]["id"], "recommendation": outcome, "reason": "Read the register.",
            "evidenceInspected": [evidence], "findings": [{"claimId": claim["id"], "verdict": "supported",
                "reason": "Matches the reviewed passage.", "evidence": [evidence]} for claim in row["claims"]]}, actor)

    def preview(self, review, outcome="approve", actor=FOUNDER):
        return self.call("D06", {"kind": "proposal", "subjectId": review["subjectId"],
            "revision": review["subjectRevision"], "reviewId": review["id"], "reviewRevision": review["revision"],
            "outcome": outcome}, actor)

    def record(self, review, outcome="approve", predecessor=None, actor=FOUNDER):
        preview = self.preview(review, outcome, actor)
        self.assertEqual(preview["status"], "ready", preview)
        data = {"previewId": preview["id"], "reason": "Reviewed changes."}
        if predecessor:
            data["id"] = predecessor["id"]
        return self.call("D12" if predecessor else "D07", data, actor)

    def apply(self, decision, actor=FOUNDER):
        return self.call("D13", {"id": decision["id"], "decisionId": decision["id"],
                                  "revision": decision["subjectRevision"]}, actor)

    def hits(self, lang="fr"):
        return search(self.context(), {"id": ID}, lang)["hits"]

    def set_legacy_path(self, lang, path):
        self.legacy.setdefault("pageRegistry", {})[lang] = {"byId": {ID: path}}
        self.write_legacy()

    def test_additive_legacy_effect_preserves_incumbent_and_refuses_another_overlay(self):
        ctx = self.context()
        pointer = {"id": ID, "revision": 7}
        self.assertEqual(check_enrichment(ctx, pointer), "en")
        with self.assertRaisesRegex(Problem, "Protected subject"):
            check_enrichment(self.context(actor=AGENT), pointer)
        with self.assertRaisesRegex(Problem, "Target revision changed"):
            check_enrichment(ctx, dict(pointer, revision=6))
        original_bytes = self.data.read_bytes()
        decision = self.record(self.assess(self.proposal("enrich", 7, enrichment=True), "approve"))
        receipt = self.apply(decision)["effects"][1]
        self.assertEqual(receipt["status"], "completed", receipt)
        self.assertTrue(receipt["readerVisibleAtApply"])
        overlay = snapshot(self.home)["legacyOverlays"][ID]["current"]
        self.assertTrue(overlay["enrichment"])
        self.assertEqual(overlay["article"]["lead"], "")
        self.assertEqual(len(overlay["article"]["sections"]), 1)
        article, = bridge(ctx, "fr", "catalogue")["articles"]
        self.assertEqual((article["revision"], article["title"], article["lead"], article["type"]),
                         (8, "Ancienne gare", "Original lead", "Building"))
        self.assertEqual([part["text"] for part in article["sections"]],
                         ["Original date", "New context\n\nAdditional date"])
        self.assertEqual(bridge(ctx, "en", "history", id=ID)["revisions"], [6, 7, 8])
        with self.assertRaisesRegex(Problem, "existing legacy overlay"):
            check_enrichment(ctx, dict(pointer, revision=8))
        competing = self.assess(self.proposal("stacked", 8, enrichment=True), "approve")
        self.assertIn("existing legacy overlay", self.preview(competing)["reason"])
        self.assertEqual(self.data.read_bytes(), original_bytes)

        withdrawal = self.record(self.assess(self.proposal("withdraw-enriched", 8, "withdrawal"), "approve"))
        self.assertEqual(self.apply(withdrawal)["effects"][1]["status"], "completed")
        self.assertEqual(self.hits(), [])

    def test_native_additive_effect_keeps_the_base_and_can_be_replayed(self):
        ctx = self.context()
        original = self.record(self.assess(self.proposal("native-original", None, "new"), "approve"))
        self.assertEqual(self.apply(original)["effects"][1]["status"], "completed")
        key = ctx.get("articleBinding", "native-original")["article"]
        self.assertEqual(check_enrichment(ctx, {"id": key, "revision": 1}), "en")
        previous = next(row for row in bridge(ctx, "fr", "catalogue")["articles"] if row["id"] == key)
        review = self.assess(self.proposal("native-enrichment", 1, enrichment=True, target=key,
                                           heading="New context"), "approve")
        decision = self.record(review)
        receipt = self.apply(decision)
        self.assertEqual(receipt["effects"][1]["status"], "completed", receipt)
        self.assertTrue(receipt["effects"][1]["readerVisibleAtApply"])
        self.assertEqual(self.apply(decision), receipt)
        article = next(row for row in bridge(ctx, "fr", "catalogue")["articles"] if row["id"] == key)
        self.assertEqual((article["revision"], article["lead"], article["type"]),
                         (2, "Introduction française", "Reference"))
        self.assertTrue(previous["facts"])
        self.assertTrue(previous["relations"])
        self.assertEqual(article["facts"], previous["facts"])
        self.assertEqual(article["relations"], previous["relations"])
        self.assertEqual(article["sources"][:1], previous["sources"])
        self.assertEqual([(part["heading"], part["text"]) for part in article["sections"]],
                         [("Date", "Corrected date"), ("New context", "New context"),
                          ("Date", "Additional date")])
        self.assertEqual(bridge(ctx, "en", "history", id=key)["revisions"], [1, 2])

    def test_conflicting_enrichment_does_not_replace_the_legacy_article(self):
        article = self.legacy["catalog"][ID]
        article["sections"][0]["text"] = "New context\n\nAdditional date"
        self.write_legacy()
        decision = self.record(self.assess(self.proposal("conflict", 7, enrichment=True), "approve"))
        effect = self.apply(decision)["effects"][1]
        self.assertEqual(effect["status"], "failed")
        self.assertIsNone(self.context().get(KIND, ID, optional=True))
        self.assertIsNone(self.context().get("articleBinding", "conflict", optional=True))
        self.assertEqual(self.hits()[0]["revision"], 7)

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
        reassessor = dict(VALIDATOR, id="reassessor", controller="reassessor")
        review = self.assess(reopen["review"], "decline", reassessor)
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
        with self.assertRaises(Problem) as failure:
            self.call("D15", data, AGENT)
        self.assertEqual((failure.exception.status, str(failure.exception)), (403, "Protected human decision."))
        self.assertIsNone(self.context().get(KIND, ID, optional=True))
        restored = self.call("D15", data)
        self.assertEqual(restored["status"], "completed")
        self.assertEqual(self.hits()[0]["revision"], 8)

    def test_human_protection_and_live_rights(self):
        review = self.assess(self.proposal("protect", 7), "approve")
        for actor in (AGENT, VALIDATOR):
            self.assertEqual(self.preview(review, actor=actor)["reason"],
                             "Protected subject requires human review.")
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

    def test_agent_corrects_and_withdraws_without_a_human_decision(self):
        self.legacy["protected"].clear()
        self.write_legacy()
        original = self.hits()[0]
        original_bytes = self.data.read_bytes()
        review = self.assess(self.proposal("agent-correction", 7), "approve")
        for controller in ("reviewer", "author"):
            self.assertEqual(self.preview(review, actor=dict(VALIDATOR, controller=controller))["reason"],
                             "Separate author, reviewer and validator controllers are required.")
        decision = self.record(review, actor=AGENT)
        receipt = self.apply(decision, AGENT)
        self.assertEqual(receipt["effects"][1]["status"], "completed", receipt)
        current = self.hits()[0]
        self.assertEqual((current["revision"], current["url"]), (8, original["url"]))
        self.assertEqual(bridge(self.context(), "en", "history", id=ID)["revisions"], [6, 7, 8])
        review = self.assess(self.proposal("agent-withdrawal", 8, "withdrawal"), "approve")
        withdrawal = self.record(review, actor=AGENT)
        receipt = self.apply(withdrawal, AGENT)
        self.assertEqual(receipt["effects"][1]["status"], "completed", receipt)
        self.assertEqual(self.apply(withdrawal, AGENT), receipt)
        self.assertEqual(self.hits(), [])
        self.assertEqual(self.data.read_bytes(), original_bytes)

    def test_founder_overlay_controls_later_proposals(self):
        self.legacy["protected"].clear()
        self.write_legacy()
        correction = self.record(self.assess(self.proposal("human-correction", 7), "approve"))
        self.assertEqual(self.apply(correction)["effects"][1]["status"], "completed")
        for kind in ("correction", "withdrawal"):
            review = self.assess(self.proposal("later-" + kind, 8, kind), "approve")
            self.assertEqual(self.preview(review, actor=AGENT)["reason"], "Protected human decision.")
            self.assertEqual(self.preview(review, actor=VALIDATOR)["reason"], "Founder decision is protected.")

    def test_recorded_human_intervention_blocks_pending_agent_withdrawal(self):
        self.legacy["protected"].clear()
        self.write_legacy()
        correction = self.record(self.assess(self.proposal("agent-correction", 7), "approve"), actor=AGENT)
        self.assertEqual(self.apply(correction, AGENT)["effects"][1]["status"], "completed")
        review = self.assess(self.proposal("agent-withdrawal", 8, "withdrawal"), "approve")
        withdrawal = self.record(review, actor=AGENT)
        reopen = self.call("D11", {"id": correction["id"], "revision": 2, "configurationRevision": 0,
            "requestId": "reconsider-correction", "reason": "Reassess the correction.", "scope": "replacement"})
        reassessor = dict(VALIDATOR, id="reassessor", controller="reassessor")
        self.record(self.assess(reopen["review"], "approve", reassessor), predecessor=correction)
        with self.assertRaises(Problem) as failure:
            self.apply(withdrawal, AGENT)
        self.assertEqual((failure.exception.status, str(failure.exception)), (403, "Protected human decision."))
        self.assertEqual(self.hits()[0]["revision"], 8)

    def test_php_protection_changes_before_recording_and_application(self):
        self.legacy["protected"].clear()
        self.write_legacy()
        review = self.assess(self.proposal("late-protection", 7), "approve")
        preview = self.preview(review, actor=AGENT)
        self.assertEqual(preview["status"], "ready", preview)
        self.legacy["researchProtected"] = {ID: True}
        self.write_legacy()
        with self.assertRaises(Problem) as failure:
            self.call("D07", {"previewId": preview["id"], "reason": "Reviewed changes."}, AGENT)
        self.assertEqual(failure.exception.status, 403)
        self.legacy["researchProtected"].clear()
        self.write_legacy()
        decision = self.record(review, actor=AGENT)
        self.legacy["history"].append({"op": "correct", "role": "founder", "id": ID})
        self.write_legacy()
        with self.assertRaises(Problem) as failure:
            self.apply(decision, AGENT)
        self.assertEqual((failure.exception.status, str(failure.exception)),
                         (403, "A human decision controls this subject."))
        self.assertIsNone(self.context().get(KIND, ID, optional=True))
        self.assertEqual(self.hits()[0]["revision"], 7)

    def test_protection_is_rechecked_for_effect_replay_and_reader(self):
        self.legacy["protected"].clear()
        self.write_legacy()
        decision = self.record(self.assess(self.proposal("agent-retry", 7), "approve"), actor=AGENT)
        process_effects = process

        def intervene(ctx, output):
            self.legacy["protected"][ID] = True
            self.write_legacy()
            return process_effects(ctx, output)

        with patch(__name__ + ".process", side_effect=intervene):
            receipt = self.apply(decision, AGENT)["effects"][1]
        self.assertEqual((receipt["status"], receipt["error"]),
                         ("failed", "Protected subject requires human review."))
        retry = {"id": decision["id"], "receiptId": receipt["id"], "revision": receipt["revision"],
                 "reason": "Check the reviewed effect again."}
        failed = self.call("D15", retry, AGENT)
        self.assertEqual((failed["status"], failed["error"]), (receipt["status"], receipt["error"]))
        self.assertIsNone(self.context().get(KIND, ID, optional=True))
        self.legacy["protected"].clear()
        self.write_legacy()
        self.assertEqual(self.call("D15", dict(retry, revision=failed["revision"]), AGENT)["status"], "completed")
        self.assertEqual(self.hits()[0]["revision"], 8)
        self.legacy["protected"][ID] = True
        self.write_legacy()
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

    def test_route_change_blocks_preview_record_and_apply(self):
        first = self.record(self.assess(self.proposal("first", 7), "approve"))
        self.assertEqual(self.apply(first)["effects"][1]["status"], "completed")
        ctx = self.context()
        origin = read_origin(ctx, ID)
        head = ctx.get(KIND, ID)
        review = self.assess(self.proposal("later", 8), "approve")
        preview = self.preview(review)
        self.assertEqual(preview["status"], "ready")
        record = {"previewId": preview["id"], "reason": "Reviewed changes."}
        conflict = "Legacy article canonical paths changed."

        self.set_legacy_path("fr", "gare-renommee")
        self.assertEqual(read_origin(ctx, ID), dict(origin, paths=dict(origin["paths"], fr="gare-renommee")))
        blocked = self.preview(review)
        self.assertEqual((blocked["status"], blocked.get("reason")), ("blocked", conflict))
        with self.assertRaises(Problem) as failure:
            self.call("D07", record)
        self.assertEqual((failure.exception.status, str(failure.exception)), (409, conflict))

        self.set_legacy_path("fr", origin["paths"]["fr"])
        decision = self.call("D07", record)
        self.set_legacy_path("en", "renamed-station")
        self.assertEqual(read_origin(ctx, ID), dict(origin, paths=dict(origin["paths"], en="renamed-station")))
        with self.assertRaises(Problem) as failure:
            self.apply(decision)
        self.assertEqual((failure.exception.status, str(failure.exception)), (409, conflict))
        self.assertEqual(ctx.get("decision", decision["id"])["status"], "recorded")
        self.assertEqual(ctx.get(KIND, ID), head)
        self.assertIsNone(ctx.get("articleBinding", "later", optional=True))

        self.set_legacy_path("en", origin["paths"]["en"])
        self.assertEqual(self.apply(decision)["effects"][1]["status"], "completed")
        self.assertEqual(self.hits("en")[0]["revision"], 9)

    def test_route_change_blocks_effect_and_reconciliation(self):
        first = self.record(self.assess(self.proposal("first", 7), "approve"))
        self.assertEqual(self.apply(first)["effects"][1]["status"], "completed")
        ctx = self.context()
        head = ctx.get(KIND, ID)
        decision = self.record(self.assess(self.proposal("later", 8), "approve"))
        old_path = head["origin"]["paths"]["en"]
        conflict = "Legacy article canonical paths changed."
        process_effects = process

        def intervene(ctx, output):
            self.set_legacy_path("en", "renamed-station")
            return process_effects(ctx, output)

        with patch(__name__ + ".process", side_effect=intervene):
            receipt = self.apply(decision)["effects"][1]
        self.assertEqual((receipt["status"], receipt["error"]), ("failed", conflict))
        retry = {"id": decision["id"], "receiptId": receipt["id"], "revision": receipt["revision"],
                 "reason": "Recheck the reviewed paths."}
        failed = self.call("D15", retry)
        self.assertEqual((failed["status"], failed["error"]), ("failed", conflict))
        self.assertEqual(ctx.get(KIND, ID), head)
        self.assertIsNone(ctx.get("articleBinding", "later", optional=True))
        self.assertEqual(self.hits("en"), [])

        self.set_legacy_path("en", old_path)
        restored = self.call("D15", dict(retry, revision=failed["revision"]))
        self.assertEqual(restored["status"], "completed")
        self.assertEqual(self.hits("en")[0]["revision"], 9)


if __name__ == "__main__":
    unittest.main()

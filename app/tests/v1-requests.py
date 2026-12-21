"""Offline developer tests. Run with python3 -B app/tests/v1-requests.py."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
from threading import Barrier
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import v1_requests as requests
import v1_api
import v1_decisions
from v1_requests import access
from requests_store import Conflict, InvalidInput, NotFound, RequestStore
from v1_core import Context, Problem, connect, digest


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


def measure_fact(label, value, **changes):
    return {"label": label, "value": value, "status": "documented", "reason": "", "refs": ["s1"], **changes}


def measure_page(key, title, kind, *facts, **changes):
    return {
        "id": key, "revision": 1, "slug": key, "title": title, "type": kind, "lang": "fr",
        "facts": list(facts), "sources": [{"id": "s1", "title": "Synthetic survey", "url": "",
                                         "locator": "Table 1"}], **changes,
    }


class RequestStoreTests(unittest.TestCase):
    def setUp(self):
        work = Path("local")
        work.mkdir(exist_ok=True)
        temporary = tempfile.TemporaryDirectory(prefix="v1-requests-", dir=work)
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name)
        self.store = RequestStore(self.home)

    def call(self, operation, data, *, pages=(), token="test-command", replay=False, actions=("R02", "A23")):
        actor = {"id": "reader", "actions": list(actions)}
        with closing(connect(self.home.resolve())) as db, db, patch.object(
            requests, "catalogue", return_value={"articles": pages}
        ):
            db.execute("BEGIN IMMEDIATE")
            ctx = Context(db, self.home.resolve(), actor, operation)
            ctx.public = False
            ctx.token = token
            return requests.replay(ctx, data) if replay else requests.handle(ctx, data)

    def trace_call(self, op, data, *, cli=True, path=None, actor=None, token=None):
        actor = dict(v1_api.FOUNDER) if actor is None else actor
        message = {"op": op, "home": str(self.home.resolve()), "public": True,
                   "cli": cli, "body": json.dumps(data), "path": path or {}, "token": token}
        with patch.object(v1_api, "identity", return_value=(actor, None)), patch(
                "v1_requests.catalogue", return_value={"articles": self.trace_pages}):
            return v1_api.run(message)

    def trace_context(self, db, op, domain="general"):
        return Context(db, self.home.resolve(), v1_api.FOUNDER, op, domain, now=123)

    def trace_grant(self, principal, actions, *, domain="general"):
        with closing(connect(self.home.resolve())) as db:
            ctx = self.trace_context(db, "O07", domain)
            if ctx.get("actor", principal, optional=True, global_scope=True) is None:
                ctx.save("actor", principal, {"kind": "human", "controller": principal,
                                              "expires": None, "suspensions": {}})
            return ctx.save("grant", "grant-" + principal + "-" + domain + "-" + actions[0], {
                "principal": principal, "actions": actions, "ceiling": 1,
                "issuedAt": 123, "expires": 2**63 - 1,
            })

    def trace_fixture(self):
        self.trace_pages = [measure_page("alder", "Alder", "River", measure_fact("Length", "57 km"))]
        receipt = self.trace_call("A19", {"text": "Alder: length; Alder: elevation", "locale": "en",
                                         "requestId": "trace-create"})
        latest = last_assessment(receipt)
        part, = [part for part in latest["parts"] if part["disposition"] == "gap"]
        with closing(connect(self.home.resolve())) as db:
            proposal = self.trace_context(db, "P03").save("proposal", "alder-correction", {
                "type": "correction", "status": "draft", "base": {"id": "alder", "revision": 1},
            })
        link = {"partId": part["id"], "targetId": part["targetId"], "proposalId": proposal["id"],
                "proposalRevision": proposal["revision"]}
        return receipt, {"id": receipt["id"], "revision": receipt["revision"],
                         "previousAssessmentId": latest["id"], "action": "link", "link": link,
                         "assessment": {"reason": "Research the missing elevation."}, "requestId": "trace-write"}

    def trace_apply(self, ctx, proposal, key, *, outcome="request-changes"):
        draft = dict(proposal, status="pending")
        ctx.op = "P08"
        pending = ctx.save("proposal", draft["id"], draft, draft["revision"])
        ctx.op = "D07"
        ctx.save("decision", key, {
            "kind": "proposal", "subjectId": pending["id"], "subjectRevision": pending["revision"],
            "status": "recorded", "effectiveAt": ctx.now, "recordAction": "D07", "outcome": outcome,
            "authority": v1_decisions.principal(ctx), "impact": {"targets": ["subject", "wiki"]},
        })
        head_key = v1_decisions.scoped_key("head", ctx, "proposal", pending["id"])
        old = ctx.get("decision_head", head_key, optional=True)
        ctx.save("decision_head", head_key, {"decisionId": key}, old["revision"] if old else 0)
        ctx.op = "D13"
        with patch.object(v1_decisions, "review_for_decision"):
            result = v1_decisions.apply_decision(ctx, {
                "id": key, "decisionId": key, "revision": pending["revision"],
            })
        return result["subject"]

    def test_provisional_intake_matches_subject_and_retitling(self):
        self.check_provisional_title("Peak Alder: elevation")

    def test_provisional_identity_survives_catalogue_shift(self):
        self.trace_pages = []
        receipt = self.trace_call("A19", {"text": "Alpha: foo and bar; Beta: serial marking; Gamma: special finish",
                                          "locale": "en", "requestId": "shift"})
        prior = last_assessment(receipt)
        part = next(p for p in prior["parts"] if p["query"] == "serial marking")
        self.assertEqual(part["id"], "need-3-subject")
        with closing(connect(self.home.resolve())) as db:
            ctx = self.trace_context(db, "P03")
            for key in ("beta", "gamma"):
                ctx.save("proposal", key, {"type": "new", "status": "draft", "title": key.title()})
        self.trace_pages = [measure_page("alpha", "Alpha", "Object", measure_fact("foo and bar", "one"))]
        link = dict(partId=part["id"], targetId=part["targetId"], proposalId="gamma", proposalRevision=1)
        data = dict(id=receipt["id"], revision=receipt["revision"], action="link", link=link,
                    previousAssessmentId=prior["id"], assessment={"reason": "Trace the marking."})
        with self.assertRaises(Problem) as denied:
            self.trace_call("A23", dict(data, requestId="wrong-marking"))
        self.assertEqual(denied.exception.status, 409)
        link["proposalId"] = "beta"
        self.trace_call("A23", dict(data, requestId="right-marking"))

    def test_explicit_property_provisional_title(self):
        self.check_provisional_title("Peak Alder: private instrument resolution")

    def check_provisional_title(self, question):
        self.trace_pages = []
        receipt = self.trace_call("A19", {"text": question, "locale": "en",
                                          "requestId": "alder-new"})
        part, = last_assessment(receipt)["parts"]
        with closing(connect(self.home.resolve())) as db:
            ctx = self.trace_context(db, "P03")
            for key, title in (("elm", "Peak Elm"), ("alder", "Peak Alder")):
                ctx.save("proposal", key, {"type": "new", "status": "draft", "title": title})
        link = dict(partId=part["id"], targetId=part["targetId"], proposalId="elm", proposalRevision=1)
        data = dict(id=receipt["id"], revision=receipt["revision"], action="link", link=link,
                    previousAssessmentId=last_assessment(receipt)["id"], assessment={"reason": "Trace elevation."})
        with self.assertRaises(Problem) as denied:
            self.trace_call("A23", dict(data, requestId="wrong-peak"))
        self.assertEqual(denied.exception.status, 409)
        link["proposalId"] = "alder"
        self.trace_call("A23", dict(data, requestId="right-peak"))
        with closing(connect(self.home.resolve())) as db, db:
            db.execute("BEGIN IMMEDIATE")
            ctx = self.trace_context(db, "P03")
            self.trace_apply(ctx, dict(ctx.get("proposal", "alder"), title="Peak Elm"), "changed-peak")
        reviewed = self.trace_call("A21", {"id": receipt["id"], "scope": "review"})
        self.assertEqual(reviewed["intakeOrigins"][0]["appliedDecisions"], [])

    def test_intake_trace_survives_application_replay_and_withdrawal(self):
        receipt, data = self.trace_fixture()
        key = receipt["id"]
        query = {"scope": "review"}
        self.assertEqual(self.trace_call("A21", query, cli=False, path={"id": key})["intakeOrigins"], [])
        linked = self.trace_call("A23", data)
        self.assertEqual(linked["state"], "partially-satisfied")
        self.assertEqual(linked["history"], receipt["history"])
        link, = linked["intakeOrigins"]
        self.assertEqual(link["appliedDecisions"], [])
        self.assertEqual(self.trace_call("A23", dict(data, requestId="duplicate-link")), linked)
        with self.assertRaisesRegex(Problem, "Idempotency key already used"):
            self.trace_call("A23", dict(data, assessment={"reason": "Changed."}))
        with self.assertRaisesRegex(Problem, "different rationale"):
            self.trace_call("A23", dict(data, requestId="changed-link", assessment={"reason": "Changed."}))

        with closing(connect(self.home.resolve())) as db, db:
            db.execute("BEGIN IMMEDIATE")
            ctx = self.trace_context(db, "P03")
            proposal = ctx.get("proposal", link["proposalId"])
            applied = self.trace_apply(ctx, proposal, "decision-exact")
        current = self.trace_call("A21", query, cli=False, path={"id": key})["intakeOrigins"][0]
        decision, = current["appliedDecisions"]
        self.assertTrue(decision["controlling"] and decision["effective"])

        with closing(connect(self.home.resolve())) as db, db:
            db.execute("BEGIN IMMEDIATE")
            retargeted = dict(applied, base={"id": "other", "revision": 1})
            self.trace_apply(self.trace_context(db, "P03"), retargeted, "decision-unrelated")

        seen = self.trace_call("A21", query, cli=False, path={"id": key})
        applied, = seen["intakeOrigins"][0]["appliedDecisions"]
        self.assertEqual(applied, {"id": "decision-exact", "subjectRevision": 2, "appliedRevision": 3,
                                   "outcome": "request-changes", "appliedAt": 123, "controlling": False,
                                   "effective": False, "wikiStatus": "queued"})
        self.assertEqual(self.trace_call("A23", {k: v for k, v in data.items() if k != "id"},
                                         cli=False, path={"id": key}), seen)
        self.assertNotIn("intakeOrigins", self.trace_call("A21", {"id": key}))
        self.assertNotIn("decision-exact", json.dumps(self.trace_call("A20", {"scope": "review"})))
        self.assertNotIn(key, json.dumps(self.trace_call("A28", {})))
        self.trace_call("A22", {"id": key, "revision": 1, "action": "withdraw", "reason": "Done",
                                "requestId": "withdraw-request"})
        withdrawn = self.trace_call("A23", data)
        self.assertEqual(withdrawn["state"], "withdrawn")
        self.assertEqual(withdrawn["intakeOrigins"], seen["intakeOrigins"])
        with self.assertRaisesRegex(Problem, "no longer accepts new links"):
            self.trace_call("A23", dict(data, revision=2, requestId="new-after-withdrawal"))

    def test_intake_trace_reuses_work_for_independent_receipts(self):
        first, data = self.trace_fixture()
        other = {"id": "second-reader"}
        self.trace_grant(other["id"], ["A19", "A21"])
        second = self.trace_call("A19", dict(first["payload"], requestId="other-intake"), actor=other)
        prior = last_assessment(second)
        part, = [part for part in prior["parts"] if part["disposition"] == "gap"]
        self.assertEqual(part["targetId"], data["link"]["targetId"])
        self.trace_call("A23", data)
        self.trace_call("A23", dict(data, id=second["id"], previousAssessmentId=prior["id"],
                                    link=dict(data["link"], partId=part["id"]), requestId="other-link"))
        with self.assertRaises(Problem) as denied:
            self.trace_call("A21", {"id": first["id"]}, actor=other)
        self.assertEqual(denied.exception.status, 404)
        self.assertNotIn("intakeOrigins", self.trace_call("A21", {"id": second["id"]}, actor=other))
        self.trace_call("A22", {"id": first["id"], "revision": 1, "action": "withdraw", "reason": "Done",
                                "requestId": "withdraw-one"})
        self.trace_call("A22", {"id": first["id"], "revision": 2, "action": "archive", "reason": "Archive",
                                "requestId": "archive-one"})
        self.trace_call("A23", {"id": second["id"], "revision": 1, "action": "resolve",
                                "previousAssessmentId": prior["id"], "assessment": assessment(),
                                "requestId": "refresh-other"})
        first_review = self.trace_call("A21", {"id": first["id"], "scope": "review"})
        second_review = self.trace_call("A21", {"id": second["id"], "scope": "review"})
        self.assertTrue(first_review["archived"])
        self.assertEqual(second_review["state"], "partially-satisfied")
        self.assertEqual(first_review["intakeOrigins"][0]["proposalId"],
                         second_review["intakeOrigins"][0]["proposalId"])
        self.assertNotIn(first["id"], json.dumps(second_review))
        self.assertTrue(self.store.show_target(part["targetId"])["active"])

    def test_intake_trace_keeps_distinct_assessments_at_one_revision(self):
        receipt, data = self.trace_fixture()
        first, = self.trace_call("A23", data)["intakeOrigins"]
        with closing(connect(self.home.resolve())) as db:
            ctx = self.trace_context(db, "A23")
            index = ctx.get("request", receipt["id"])
            # Use the key format from older instance backups.
            legacy_key = digest([first[field] for field in (
                "requestRevision", "partId", "targetId", "proposalId", "proposalRevision")])
            origin, = index["intakeOrigins"].values()
            ctx.save("request", index["id"], dict(index, intakeOrigins={legacy_key: origin}), index["revision"])
        self.assertEqual(self.trace_call("A23", dict(data, requestId="legacy-duplicate"))["intakeOrigins"], [first])

        updated = self.trace_call("A23", {
            "id": receipt["id"], "revision": receipt["revision"], "action": "resolve",
            "previousAssessmentId": first["assessmentId"], "assessment": assessment(), "requestId": "recheck",
        })
        self.assertEqual(updated["revision"], receipt["revision"])
        latest = last_assessment(updated)
        next_link = dict(data, previousAssessmentId=latest["id"], requestId="second-assessment-link",
                         assessment={"reason": "The missing value is still worth checking."})
        origins = self.trace_call("A23", next_link)["intakeOrigins"]
        by_assessment = {origin["assessmentId"]: origin for origin in origins}
        self.assertEqual(len(origins), 2)
        self.assertEqual(by_assessment[first["assessmentId"]], first)
        self.assertEqual(by_assessment[latest["id"]]["reason"], next_link["assessment"]["reason"])
        self.assertEqual(self.trace_call("A23", data)["intakeOrigins"], origins)

    def test_intake_trace_replays_on_restored_stores_after_withdrawal(self):
        from v1_maintenance import APPLICATION, REQUESTS, handle as maintenance

        receipt, data = self.trace_fixture()
        other = {"id": "second-examiner"}
        grant = self.trace_grant(other["id"], ["A23", "D09", "A22"])
        data["assessment"] = {"reason": "1.25"}
        linked, = self.trace_call("A23", data, actor=other)["intakeOrigins"]
        duplicate = dict(data, requestId="second-delivery")
        self.assertEqual(self.trace_call("A23", duplicate, actor=other)["intakeOrigins"], [linked])
        self.trace_call("A22", {"id": receipt["id"], "revision": 1, "action": "withdraw",
                                "reason": "Done", "requestId": "close-trace"})

        with tempfile.TemporaryDirectory(dir=self.home.parent) as tmp:
            root = Path(tmp).resolve()
            archive, preview, restored = (root / name for name in ("instance.zip", "preview", "restored"))
            with closing(connect(self.home.resolve())) as db:
                operator = {"id": "local", "kind": "operator"}
                maintenance(Context(db, self.home.resolve(), operator, "O23"), {"action": "install"})
                backup = maintenance(Context(db, self.home.resolve(), operator, "O24"),
                                     {"scope": "instance", "destination": str(archive)})
                maintenance(Context(db, self.home.resolve(), operator, "O26"), {
                    "backup": str(archive), "sha256": backup["sha256"], "target": str(preview),
                    "restricted": True, "authority": "synthetic fixture",
                })
            # Mount only the two restored stores in a disposable test instance.
            restored.mkdir(mode=0o700)
            RequestStore(restored)
            shutil.copy2(preview / (APPLICATION + ".snapshot"), restored / APPLICATION)
            shutil.copy2(preview / (REQUESTS + ".snapshot"), restored / "requests" / REQUESTS)
            with patch.object(self, "home", restored), closing(connect(restored)) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM receipts").fetchone()[0], 0)
                body = {key: value for key, value in data.items() if key not in {"id", "requestId"}}
                replayed = self.trace_call("A23", body, cli=False, path={"id": receipt["id"]},
                                           token=data["requestId"], actor=other)
                self.assertEqual(replayed["state"], "withdrawn")
                self.assertEqual(replayed["intakeOrigins"], [linked])
                self.assertEqual(self.trace_call("A23", duplicate, actor=other), replayed)
                for changes in ({"assessment": {"reason": "Changed."}}, {"revision": 2},
                                {"previousAssessmentId": "different"}, {"id": "different"},
                                {"domain": "other"}, {"action": "review", "assessment": assessment()}):
                    if "domain" in changes:
                        self.trace_grant(other["id"], ["A23", "D09"], domain="other")
                    with self.subTest(changes=changes), self.assertRaisesRegex(Problem, "Idempotency key already used"):
                        self.trace_call("A23", dict(data, **changes), actor=other)
                with self.assertRaises(Problem) as malformed:
                    self.trace_call("A23", dict(data, assessment={"reason": 1.25}), actor=other)
                self.assertEqual(malformed.exception.status, 400)
                with self.assertRaisesRegex(Problem, "Idempotency key already used"):
                    self.trace_call("A22", {"id": receipt["id"], "revision": 2, "action": "archive",
                                            "reason": "Archive", "requestId": data["requestId"]}, actor=other)
                for attempt in (dict(data, revision=2), dict(data, revision=2, requestId="new-token")):
                    with self.assertRaisesRegex(Problem, "no longer accepts new links"):
                        self.trace_call("A23", attempt)
                ctx = self.trace_context(db, "O08")
                ctx.save("grant", grant["id"], dict(grant, revokedAt=124), grant["revision"])
                with self.assertRaises(Problem) as denied:
                    self.trace_call("A23", data, actor=other)
                self.assertEqual(denied.exception.status, 403)

    def test_intake_trace_follows_publication_subjects(self):
        receipt, data = self.trace_fixture()
        with closing(connect(self.home.resolve())) as db, db:
            db.execute("BEGIN IMMEDIATE")
            ctx = self.trace_context(db, "P03")
            alder = {"id": "alder", "revision": 1}
            other = {"id": "other", "revision": 1}
            for kind, subject, expected in (
                ("new", "alder", False), ("source", "alder", False), ("objection", "alder", False),
                ("correction", "alder", True), ("relation", "alder", True), ("withdrawal", "alder", True),
                ("correction", "other", False), ("merge", "alder", True), ("merge", "other", True),
                ("split", "alder", False), ("new", "provisional:sample", False),
            ):
                with self.subTest(kind=kind, subject=subject):
                    row = {"id": kind, "type": kind, "target": alder, "base": other if kind != "new" else None}
                    self.assertEqual(requests.matches_subject(ctx, row, subject), expected)
            untargeted = {"id": "untargeted", "type": "new"}
            self.assertTrue(requests.matches_subject(ctx, untargeted, "provisional:sample"))
            proposal = ctx.save("proposal", "new-with-hint", dict(untargeted, target=alder, status="draft"))
        with self.assertRaisesRegex(Problem, "Proposal subject does not match"):
            self.trace_call("A23", dict(data, link=dict(data["link"], proposalId=proposal["id"])))

        with closing(connect(self.home.resolve())) as db, db:
            db.execute("BEGIN IMMEDIATE")
            ctx = self.trace_context(db, "P03")
            prior = self.trace_apply(ctx, proposal, "unpublished")
            applied = self.trace_apply(ctx, prior, "published", outcome="approve")
            ctx.save("article", "alder", {"status": "visible", "proposal": proposal["id"],
                                          "proposalRevision": applied["revision"], "decision": "published"})
            ctx.save("articleBinding", proposal["id"], {"article": "alder"})
            self.assertTrue(requests.matches_subject(ctx, proposal, "alder"))
            self.assertFalse(requests.matches_subject(ctx, proposal, "alder", applied_revision=prior["revision"]))
            self.assertTrue(requests.matches_subject(ctx, proposal, "alder", applied_revision=applied["revision"]))
            ctx.save("articleBinding", "split", {"article": "child"})
            split = {"id": "split", "type": "split", "target": alder}
            self.assertTrue(requests.matches_subject(ctx, split, "child"))
            self.assertFalse(requests.matches_subject(ctx, split, "alder"))
            # Keep the older link as audit history, including when it was
            # recorded before the article really existed.
            index = ctx.get("request", receipt["id"])
            origin = dict(data["link"], proposalId=proposal["id"], requestRevision=receipt["revision"],
                          assessmentId=data["previousAssessmentId"], subjectIdentity="alder",
                          linkedAt=ctx.now, linkedBy=ctx.user, reason=data["assessment"]["reason"])
            legacy_key = digest([origin[field] for field in (
                "requestRevision", "partId", "targetId", "proposalId", "proposalRevision")])
            ctx.save("request", index["id"], dict(index, intakeOrigins={legacy_key: origin}), index["revision"])
        linked, = self.trace_call("A21", {"id": receipt["id"], "scope": "review"})["intakeOrigins"]
        decision, = linked["appliedDecisions"]
        self.assertEqual(decision["id"], "published")
        self.assertEqual(type(linked["linkedAt"]), int)
        self.assertEqual(type(decision["appliedAt"]), int)

    def test_intake_trace_rejects_wrong_authority_identity_and_versions(self):
        receipt, data = self.trace_fixture()
        other = {"id": "other-reader"}
        self.trace_grant(other["id"], ["A21", "A23"])
        self.trace_grant(other["id"], ["D09"], domain="elsewhere")
        with self.assertRaises(Problem) as denied:
            self.trace_call("A23", data, actor=other)
        self.assertEqual(denied.exception.status, 403)
        with self.assertRaises(Problem) as denied:
            self.trace_call("A21", {"id": receipt["id"], "scope": "review"}, actor=other)
        self.assertEqual(denied.exception.status, 403)
        with self.assertRaises(Problem) as missing:
            self.trace_call("A21", {"id": receipt["id"]}, actor=other)
        self.assertEqual(missing.exception.status, 404)
        with closing(connect(self.home.resolve())) as db:
            for name, domain in (("other-subject", "general"), ("other-domain", "elsewhere")):
                self.trace_context(db, "P03", domain).save("proposal", name, {
                    "type": "correction", "status": "draft", "base": {"id": "other", "revision": 1},
                })
        with self.assertRaises(Problem) as missing:
            self.trace_call("A23", dict(data, link=dict(data["link"], proposalId="other-domain")))
        self.assertEqual(missing.exception.status, 404)
        for changes, error in (
            ({"revision": 2}, "Request revision"),
            ({"previousAssessmentId": "wrong-assessment"}, "Request assessment"),
            ({"link": dict(data["link"], proposalRevision=2)}, "Proposal revision"),
            ({"link": dict(data["link"], proposalId="other-subject")}, "Proposal subject"),
            ({"link": dict(data["link"], partId="answer-0")}, "unresolved part"),
            ({"link": dict(data["link"], targetId="wrong-target")}, "unresolved part"),
        ):
            with self.subTest(changes=changes), self.assertRaisesRegex(Problem, error):
                self.trace_call("A23", dict(data, **changes))
        grant = self.trace_grant(other["id"], ["D09"])
        linked = self.trace_call("A23", data, actor=other)
        self.assertEqual(linked["intakeOrigins"][0]["linkedBy"], other["id"])
        self.assertEqual(self.trace_call("A21", {"id": receipt["id"], "scope": "review"}, actor=other), linked)
        with closing(connect(self.home.resolve())) as db:
            self.trace_context(db, "O08").save("grant", grant["id"], dict(grant, revokedAt=124), grant["revision"])
        with self.assertRaises(Problem) as denied:
            self.trace_call("A23", data, actor=other)
        self.assertEqual(denied.exception.status, 403)

    def test_reopening_preserves_the_original_answer_kind(self):
        artist = measure_page("artist", "Artist", "Person")
        work = measure_page("alder", "Alder", "Work", measure_fact("Created by", "Other"),
                            relations=[{"kind": "created_by", "target": "artist"}],
                            sections=[{"heading": "Origin", "text": "Visible section", "refs": ["s1"]}])
        for question, kind, lost in [
            ("creator", "relation", dict(work, relations=[])),
            ("origin", "section", dict(work, sections=[])),
        ]:
            first = self.call("A19", {"text": "Alder: " + question, "locale": "en"}, pages=[work, artist])
            self.assertEqual(last_assessment(first)["parts"][0]["answer"]["kind"], kind)
            def reopen(article):
                current = self.call("A21", {"id": first["id"]}, pages=[article, artist])
                return last_assessment(current)["parts"][0]
            other = [*work["facts"], measure_fact("Origin", "Other")]
            self.assertEqual(reopen(dict(work, facts=other))["answer"]["kind"], kind)
            self.assertEqual(reopen(dict(lost, facts=other))["answerStatus"], "withdrawn")
            self.assertEqual(reopen(work)["answer"], last_assessment(first)["parts"][0]["answer"])

    def test_direct_answers_and_complete_names(self):
        river = measure_page("alder", "Alder", "River", measure_fact("Height", "700 m", target="tributary"),
                             measure_fact("Length at full capacity", "57 km"))
        title = measure_page("garden", "Garden of Glass", "Work",
                             relations=[{"kind": "created_by", "target": "artist"}])
        pages = [river, title, measure_page("glass", "Glass", "Object"),
                 measure_page("artist", "Artist", "Person")]
        def parts(text):
            receipt = self.call("A19", {"text": text, "locale": "en"}, pages=pages)
            return last_assessment(self.call("A21", {"id": receipt["id"]}, pages=pages))["parts"]

        self.assertEqual(parts("Alder: height")[0]["disposition"], "gap")
        self.assertEqual(parts("What is the creator of Garden of Glass?")[0]["answer"]["subjectId"], "garden")
        for text in ("At full capacity, how long is Alder?", "How long is Alder at full capacity?"):
            self.assertEqual(parts(text)[0]["answer"]["value"], "57 km")

    def test_bilingual_measurements_use_direct_cited_facts(self):
        pages = [
            measure_page("river", "Orme", "Fleuve", measure_fact("Overall length", "24 km")),
            measure_page("mount", "Mont de Brume", "Montagne", measure_fact("Altitude (m)", 730)),
            measure_page("lake", "Lac d’Argent", "Lac", measure_fact("Profondeur maximale", "18 m")),
        ]
        for locale, text, value, subject in (
            ("fr", "Quelle est la longueur totale du fleuve Orme ?", "24 km", "river"),
            ("en", "How long is the Orme River?", "24 km", "river"),
            ("fr", "Quelle est l’altitude du Mont de Brume ?", 730, "mount"),
            ("en", "What is the elevation of Mont de Brume?", 730, "mount"),
            ("fr", "Quelle est la profondeur maximale du lac d’Argent ?", "18 m", "lake"),
            ("en", "What is Lac d’Argent’s maximum depth?", "18 m", "lake"),
            ("en", "How deep is Lac d’Argent at its deepest point?", "18 m", "lake"),
        ):
            with self.subTest(text=text):
                payload = {"text": text, "locale": locale}
                row = self.call("A19", payload, pages=pages)
                self.assertEqual(row["payload"], payload)
                self.assertEqual(row["state"], "satisfied")
                part, = last_assessment(row)["parts"]
                result = part["answer"]
                self.assertEqual((result["value"], result["subjectId"], result["status"]),
                                 (value, subject, "documented"))
                self.assertEqual(result["references"][1]["locator"], "Table 1")
                self.assertEqual(result["references"][1]["sourceId"], "s1")
        listed = self.call("A20", {}, pages=pages)["requests"]
        self.assertEqual([row["state"] for row in listed], ["satisfied"] * 7)

    def test_measurement_scopes_survive_revision_and_recheck(self):
        base = measure_page("lake", "Lac d’Azur", "Lac", measure_fact("Maximum depth", "15 m"))
        full = "Quelle est la profondeur maximale du lac d’Azur à pleine capacité ?"
        dated = "Quelle est la profondeur maximale du lac d’Azur en 2025 ?"
        first = self.call("A19", {"text": full}, pages=[base])
        other = self.call("A19", {"text": dated}, pages=[base])
        empty = dict(base, facts=[])
        generic = self.call("A19", {"text": "Lac d’Azur: profondeur maximale"}, pages=[empty])
        scoped = last_assessment(first)["parts"][0]
        self.assertEqual(scoped["query"], "profondeur maximale a pleine capacite")
        targets = [self.store.show_target(last_assessment(row)["parts"][0]["targetId"])
                   for row in (first, other, generic)]
        self.assertEqual(len({target["id"] for target in targets}), 3)
        self.assertEqual([target["dimensions"]["predicate"] for target in targets], ["maximum_depth"] * 3)
        self.assertTrue(all("measurementScope" in target["dimensions"]["qualifiers"] for target in targets[:2]))
        self.assertEqual(targets[2]["dimensions"]["qualifiers"], {})
        self.assertNotIn("pleine capacite", json.dumps(targets))

        supported = dict(base, revision=2, facts=[*base["facts"],
                         measure_fact("Maximum depth at full capacity", "20 m")])
        peek = self.call("A21", {"id": first["id"]}, pages=[supported])
        self.assertNotIn("answer", last_assessment(peek)["parts"][0])
        data = {"id": first["id"], "revision": 1, "action": "resolve",
                "previousAssessmentId": last_assessment(first)["id"], "assessment": assessment()}
        rechecked = self.call("A23", data, pages=[supported])
        self.assertEqual(rechecked["state"], "satisfied")
        self.assertEqual(last_assessment(rechecked)["parts"][0]["answer"]["value"], "20 m")
        self.assertFalse(self.store.show_target(scoped["targetId"])["active"])
        self.assertTrue(self.store.show_target(targets[1]["id"])["active"])

        revised = self.call("A22", {"id": first["id"], "revision": 1, "action": "clarify",
                                    "reason": "Specify a different condition", "payload": {"text": dated}},
                            pages=[supported])
        self.assertEqual(last_assessment(revised)["parts"][0]["targetId"], targets[1]["id"])
        self.assertEqual([item["payload"]["text"] for item in revised["revisions"]], [full, dated])
        english = self.call("A19", {"text": "At full capacity, what is the maximum depth of Lac d’Azur?",
                                    "locale": "en"}, pages=[supported])
        self.assertEqual(last_assessment(english)["parts"][0]["answer"]["value"], "20 m")
        for condition in ("at full capacity and after dredging", "at +10 m"):
            signed = dict(supported, facts=[*supported["facts"],
                          measure_fact("Maximum depth at −10 m", "8 m")])
            row = self.call("A19", {"text": f"What is the maximum depth of Lac d’Azur {condition}?"},
                            pages=[signed])
            part, = last_assessment(row)["parts"]
            self.assertEqual((part["disposition"], part["query"]), ("gap", "maximum depth " + condition))

    def test_incomplete_conditional_disputed_and_indirect_measurements_remain_open(self):
        label = "Total length"
        answer = measure_fact(label, "24 km")
        for facts, reason in (
            ([measure_fact(label, "")], "value_unavailable"),
            ([measure_fact(label, True)], "value_unavailable"),
            ([measure_fact(label, 24)], "value_unavailable"),
            ([measure_fact(label, "24–32 km")], "value_unavailable"),
            ([measure_fact(label, "24 km at high water")], "value_unavailable"),
            ([measure_fact(label, "24 km", reason="Only at high water")], "value_unavailable"),
            ([measure_fact("Total length in 2024", "24 km")], "value_unavailable"),
            ([measure_fact(label, "24 km", refs=["missing"])], "value_unavailable"),
            ([measure_fact(label, "24 km", status="estimated")], "value_unavailable"),
            ([measure_fact(label, "24 km", status="disputed")], "conflicting_values"),
            ([answer, measure_fact("Longueur", "26 km")], "conflicting_values"),
            ([answer, measure_fact("Longueur", "22–28 km", status="disputed")], "conflicting_values"),
            ([measure_fact(label, "24 km", target="hidden")], "value_unavailable"),
            ([], "value_unavailable"),
        ):
            with self.subTest(facts=facts):
                page = measure_page("river", "Orme", "Fleuve", *facts,
                                    sections=[{"heading": label, "text": "24 km", "refs": ["s1"]}])
                row = self.call("A19", {"text": "What is the total length of Orme?"}, pages=[page])
                part, = last_assessment(row)["parts"]
                self.assertEqual((part["disposition"], part["reason"]), ("gap", reason))
                self.assertNotIn("answer", part)
                self.assertNotIn("hidden", json.dumps(row))
        page = measure_page("river", "Orme", "Fleuve", answer, measure_fact("Longueur (m)", 24000),
                            measure_fact("Total length in 2024", "26 km", status="disputed"))
        row = self.call("A19", {"text": "What is the length of Orme?"}, pages=[page])
        self.assertEqual(row["state"], "satisfied")

    def test_measurement_namesakes_and_read_scope(self):
        first = measure_page("lake-1", "Lac de Brume", "Lac", measure_fact("Maximum depth", "12 m"))
        second = dict(first, id="lake-2", slug="lake-2", facts=[measure_fact("Maximum depth", "15 m")])
        payload = {"text": "What is the maximum depth of Lac de Brume?"}
        pages = [first, second]
        pending = self.call("A19", payload, pages=pages)
        self.assertEqual([choice["subjectId"] for choice in pending["choices"]], ["lake-1", "lake-2"])
        revised = self.call("A22", {"id": pending["id"], "revision": 1, "action": "clarify",
                                    "reason": "Namesake selected", "payload": dict(
                                        payload, context={"subjectChoices": {"1": "lake-2"}}
                                    )}, pages=pages)
        self.assertEqual(last_assessment(revised)["parts"][0]["answer"]["value"], "15 m")
        restricted = self.call("A21", {"id": revised["id"]}, pages=pages, actions=("A23",))
        self.assertNotIn("answer", last_assessment(restricted)["parts"][0])
        unseen = self.call("A19", payload, pages=pages, actions=("A23",))
        self.assertNotIn("choices", unseen)
        self.assertNotIn("lake-1", json.dumps(unseen))
        self.assertNotIn("lake-2", json.dumps(unseen))
        third = measure_page("lake-3", "Lake in the Clouds", "Lake",
                             measure_fact("Maximum depth", "7 m"))
        row = self.call("A19", {"text": "What's the maximum depth of Lake in the Clouds?"}, pages=[third])
        self.assertEqual(last_assessment(row)["parts"][0]["answer"]["subjectId"], "lake-3")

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

"""Exercise four delegated editorial agents through the offline V1 service.

Run with python3 -IB app/tests/v1-editorial.py after integrating editorial
roles. The normal D13 and reader projections require the app's PHP autoloader.
"""
import hashlib
import json
from pathlib import Path
import secrets
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
from v1_api import run
from v1_core import Problem, connect


TITLE = "Zelvar paper lantern"
WITHDRAWN_TITLE = "Velmora paper lantern"
SOURCE = "Synthetic lantern register"
EDITION = "Fixture edition 1"
LOCATOR = "Leaf 1"
STATEMENT = "The synthetic register describes the lantern as having a blue shade."
PASSAGE = "Inventory entry: one paper lantern with a blue shade.\n"
CLAIM = {"id": "shade", "kind": "attribution", "text": STATEMENT, "heading": "Recorded shade"}
RIGHTS = {"cite": True, "retain": True, "display": True,
          "translate": False, "redistribute": False}


class EditorialAutonomy(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(dir="/tmp"))).resolve()
        (self.home / "data").mkdir(mode=0o700)
        keys = self.home / "keys"
        keys.mkdir(mode=0o700)
        founder = secrets.token_hex(32)
        key_file = keys / "founder.key"
        key_file.touch(mode=0o600, exist_ok=False)
        key_file.write_text(founder, encoding="ascii")
        connect(self.home).close()

        roles = {
            "author": ["P03", "P07", "P08", "P09", "P10", "P12"],
            "verifier": ["P11", "P14"],
            "reviewer": ["P11", "D01", "D02", "D04"],
            "validator": ["D06", "D07", "D13"],
        }
        self.keys = {}
        self.agents = {}
        expires = int(time.time()) + 600
        for role, actions in roles.items():
            key = secrets.token_hex(32)
            actor = self.call(
                founder, "O03", kind="agent", identityRef="editorial-fixture-" + role,
                editorialRole=role, fingerprint=hashlib.sha256(key.encode("ascii")).hexdigest(),
            )
            grant = self.call(founder, "O07", principal=actor["id"], actions=actions,
                              ceiling=10, expires=expires)
            self.assertEqual(grant["principal"], actor["id"])
            self.assertEqual(set(grant["actions"]), set(actions))
            self.call(founder, "O07", principal=actor["id"], actions=actions,
                      domain="optics", ceiling=10, expires=expires)
            self.keys[role] = key
            self.agents[role] = actor["id"]

        # Even an accidental reuse of the bootstrap key cannot authorize a later step.
        key_file.unlink()
        self.assertEqual(len(set(self.agents.values())), 4)
        for role, actions in roles.items():
            actor = self.act(role, "O01")
            self.assert_agent(actor, role)
            self.assertEqual(set(actor["ceilings"]), set(actions))

    def call(self, key, op, *, public=False, **body):
        return run({"home": str(self.home), "key": key, "op": op,
                    "public": public, "cli": not public,
                    "token": secrets.token_hex(12), "body": json.dumps(body)})

    def act(self, role, op, /, **body):
        return self.call(self.keys[role], op, domain=getattr(self, "domain", "general"), **body)

    def read(self, op, **body):
        return self.call(None, op, public=True, lang="en", **body)

    def refused(self, status, role, op, *, expected_reason=None, **body):
        with self.assertRaises(Problem, msg=f"{role} {op}") as failure:
            self.act(role, op, **body)
        self.assertEqual(failure.exception.status, status, f"{role} {op}: {failure.exception}")
        if expected_reason is not None:
            self.assertIn(expected_reason, str(failure.exception), f"{role} {op}")

    def assert_agent(self, actor, role):
        self.assertEqual(actor["id"], self.agents[role])
        self.assertEqual(actor["controller"], actor["id"])
        self.assertEqual(actor["kind"], "agent")
        self.assertFalse(actor["founder"])

    def verify_evidence(self):
        fixture = self.home / "lantern-register.txt"
        fixture.write_text(PASSAGE, encoding="utf-8")
        checksum = hashlib.sha256(fixture.read_bytes()).hexdigest()
        registered = self.act(
            "author", "P10", source=SOURCE, edition=EDITION, origin="synthetic-register",
            digest=checksum, custody="retained", locator=LOCATOR, upstream=[], rights=RIGHTS,
        )
        evidence = registered["evidenceId"]
        unverified = self.act("verifier", "P11", id=evidence, purpose="cite")
        self.assertEqual(unverified["digest"], checksum)
        self.assertFalse(unverified["authenticated"])
        self.assertFalse(unverified["allowed"])
        self.assertNotIn("locator", unverified)

        verification = {
            "id": evidence, "revision": registered["revision"],
            "restrictionId": registered["verificationId"], "rights": RIGHTS,
            "reason": "Checked the fixture digest, custody and permitted uses.",
            "verification": "fixture-leaf-1",
        }
        self.refused(403, "author", "P14", **verification)
        verified = self.act("verifier", "P14", **verification)
        self.assertEqual(verified["evidenceId"], evidence)
        self.assertGreater(verified["revision"], registered["revision"])
        self.assertEqual(verified["rights"], RIGHTS)
        self.refused(409, "verifier", "P14", **verification, expected_reason="Revision conflict")
        self.refused(403, "author", "P13", id=evidence, revision=verified["revision"], operation="cite",
                     reason="Synthetic suspension request", reviewDate="2099-01-01")
        cited = self.act("reviewer", "P11", id=evidence, purpose="cite")
        self.assertEqual(cited["revision"], verified["revision"])
        self.assertTrue(cited["authenticated"])
        self.assertTrue(cited["allowed"])
        self.assertEqual((cited["source"], cited["edition"], cited["locator"]), (SOURCE, EDITION, LOCATOR))
        self.assertFalse(self.act("reviewer", "P11", id=evidence, purpose="redistribute")["allowed"])
        return verified

    def submit(self, check):
        return self.act("author", "P08", id=check["proposalId"], revision=check["revision"],
                        checkId=check["checkId"])

    def assess(self, submitted, evidence):
        inbox = self.act("reviewer", "D01", kind="proposal", conflict=False)
        case, = [item["review"] for item in inbox["items"] if item["review"]["id"] == submitted["reviewId"]]
        self.assertEqual((case["subjectId"], case["subjectRevision"]),
                         (submitted["proposalId"], submitted["revision"]))
        claim = {"id": case["id"], "revision": case["revision"], "duration": 120}
        self.refused(403, "author", "D02", **claim)
        review = self.act("reviewer", "D02", **claim)
        self.assert_agent(review["assignment"]["actor"], "reviewer")
        self.refused(409, "reviewer", "D02", **claim, expected_reason="Revision conflict")
        findings = [{
            "claimId": CLAIM["id"], "verdict": "supported", "evidence": [evidence["evidenceId"]],
            "reason": "The inspected fixture explicitly records a blue shade.",
        }]
        assessed = self.act(
            "reviewer", "D04", id=review["id"], revision=review["revision"],
            assignmentId=review["assignment"]["id"], evidenceInspected=[evidence["evidenceId"]],
            findings=findings, recommendation="approve", reason="The fixture supports the attribution.",
        )
        assessment = assessed["assessment"]
        self.assert_agent(assessment["actor"], "reviewer")
        self.assertEqual(assessment["evidence"]["items"][evidence["evidenceId"]]["revision"], evidence["revision"])
        self.assertEqual(assessment["findings"][CLAIM["id"]],
                         {key: value for key, value in findings[0].items() if key != "claimId"})
        return assessed

    def apply(self, submitted, assessed, *, visible=True):
        request = {
            "kind": "proposal", "subjectId": submitted["proposalId"], "revision": submitted["revision"],
            "reviewId": assessed["id"], "reviewRevision": assessed["revision"], "outcome": "approve",
        }
        self.refused(403, "reviewer", "D06", **request)
        stale = self.act("validator", "D06", **dict(request, reviewRevision=assessed["revision"] - 1))
        self.assertEqual(stale["status"], "blocked")
        self.assertIn("Assessment does not match", stale["reason"])
        preview = self.act("validator", "D06", **request)
        self.assertEqual(preview["status"], "ready", preview.get("reason"))
        self.assert_agent(preview["authority"], "validator")

        reason = "Approve the independently supported synthetic attribution."
        self.refused(403, "reviewer", "D07", previewId=preview["id"], reason=reason)
        decision = self.act("validator", "D07", previewId=preview["id"], reason=reason)
        self.assert_agent(decision["authority"], "validator")
        self.assertFalse(decision["protected"])
        self.assertEqual(decision["reason"], reason)
        self.assertEqual((decision["reviewId"], decision["reviewRevision"]), (assessed["id"], assessed["revision"]))

        effect = {"id": decision["id"], "decisionId": decision["id"], "revision": submitted["revision"]}
        self.refused(403, "verifier", "D13", **effect)
        self.refused(409, "validator", "D13", **dict(effect, revision=effect["revision"] - 1),
                     expected_reason="Revision conflict")
        applied = self.act("validator", "D13", **effect)
        self.assertEqual(applied["decision"]["status"], "applied")
        self.assertEqual(applied["subject"]["status"], "approved")
        self.assertEqual(applied["subject"]["decisionId"], decision["id"])
        self.assertEqual(applied["subject"]["owner"], self.agents["author"])
        self.assertEqual({row["target"]: row["status"] for row in applied["effects"]},
                         {"subject": "completed", "wiki": "completed"}, applied["effects"])
        wiki, = [e for e in applied["effects"] if e["target"] == "wiki"]
        self.assertIs(wiki["readerVisibleAtApply"], visible)
        self.assertEqual(self.act("validator", "D13", **effect), applied)

    def test_other_domain_cannot_claim_public_visibility(self):
        self.domain = "optics"
        evidence = self.verify_evidence()
        draft = self.act("author", "P03", title=TITLE, statement=STATEMENT, locale="en",
                         claims=[CLAIM], sources=[evidence["evidenceId"]])
        submitted = self.submit(self.act("author", "P07", id=draft["id"], revision=draft["revision"]))
        self.apply(submitted, self.assess(submitted, evidence), visible=False)
        self.assertEqual(self.read("R01", q="Zelvar")["hits"], [])
        with self.assertRaises(Problem) as failure:
            self.read("R01", q="Zelvar", domain="optics")
        self.assertEqual(failure.exception.status, 404)

    def test_approval_without_display_permission_stays_private(self):
        from unittest.mock import patch
        with patch.dict(RIGHTS, display=False):
            evidence = self.verify_evidence()
        draft = self.act("author", "P03", title=TITLE, statement=STATEMENT, locale="en",
                         claims=[CLAIM], sources=[evidence["evidenceId"]])
        submitted = self.submit(self.act("author", "P07", id=draft["id"], revision=draft["revision"]))
        self.apply(submitted, self.assess(submitted, evidence), visible=False)
        self.assertEqual(self.read("R01", q="Zelvar")["hits"], [])

    def test_editorial_autonomy(self):
        evidence = self.verify_evidence()
        fields = {"title": TITLE, "statement": STATEMENT, "locale": "en", "claims": [CLAIM]}
        self.refused(403, "verifier", "P03", **fields)
        draft = self.act("author", "P03", **fields)
        self.assertEqual(draft["owner"], self.agents["author"])
        self.assertEqual(draft["authorController"], self.agents["author"])
        unsupported = self.act("author", "P07", id=draft["id"], revision=draft["revision"])
        self.assertFalse(unsupported["eligible"])
        self.assertFalse(self.submit(unsupported)["submitted"])

        attached = self.act("author", "P12", id=draft["id"], revision=draft["revision"], role="support",
                            claimId=CLAIM["id"], evidenceId=evidence["evidenceId"])["proposal"]
        self.refused(409, "author", "P08", id=attached["id"], revision=attached["revision"],
                     checkId=unsupported["checkId"], expected_reason="Check does not match")
        checked = self.act("author", "P07", id=attached["id"], revision=attached["revision"])
        self.assertTrue(checked["eligible"], checked)
        self.assertEqual(checked["evidence"], {evidence["evidenceId"]: evidence["revision"]})
        submitted = self.submit(checked)
        self.assertTrue(submitted["submitted"], submitted)
        self.assertEqual(submitted["status"], "pending")
        self.assertEqual(self.read("R01", q="Zelvar")["hits"], [])

        assessed = self.assess(submitted, evidence)
        self.apply(submitted, assessed)

        found = self.read("R01", q="Zelvar")
        article_id, = {hit["id"] for hit in found["hits"] if hit["title"] == TITLE}
        article = self.read("R02", id=article_id, snapshot=found["snapshot"])["article"]
        self.assertEqual((article["id"], article["title"], article["lead"]), (article_id, TITLE, STATEMENT))
        source, = article["sources"]
        self.assertEqual(source["locator"], LOCATOR)
        self.assertIn(SOURCE, source["title"])
        self.assertIn(EDITION, source["title"])
        self.assertTrue(source["citationId"])
        section, = [section for section in article["sections"] if section["text"] == STATEMENT]
        self.assertIn(source["id"], section["refs"])

        spare = self.act("author", "P03", **dict(fields, title=WITHDRAWN_TITLE),
                         sources=[evidence["evidenceId"]])
        pending = self.submit(self.act("author", "P07", id=spare["id"], revision=spare["revision"]))
        self.assertTrue(pending["submitted"], pending)
        withdrawn = self.act("author", "P09", id=spare["id"], revision=pending["revision"],
                             reason="Withdraw this second synthetic proposal.")
        self.assertEqual(withdrawn["status"], "withdrawn")
        inbox = self.act("reviewer", "D01", kind="proposal", conflict=False)
        self.assertNotIn(pending["reviewId"], {item["review"]["id"] for item in inbox["items"]})
        closed = self.act("reviewer", "D01", kind="proposal", conflict=True)
        case, = [item["review"] for item in closed["items"] if item["review"]["id"] == pending["reviewId"]]
        self.refused(409, "reviewer", "D02", id=case["id"], revision=case["revision"], duration=120,
                     expected_reason="stale-subject")
        self.assertEqual(self.read("R01", q="Velmora")["hits"], [])
        self.assertEqual(self.read("R02", id=article_id)["article"], article)


if __name__ == "__main__":
    unittest.main(verbosity=2)

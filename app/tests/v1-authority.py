"""Check private V1 authority and the anonymous projection with offline fixtures."""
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
from v1_public import snapshot

SOURCE = "Fictional observatory register"
EDITION = "Edition 1"
RIGHTS = dict.fromkeys(("cite", "retain", "display", "translate", "redistribute"), True)


class AuthorityTest(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(dir=Path.cwd()))).resolve()
        keys = self.home / "keys"
        (self.home / "data").mkdir(mode=0o700)
        keys.mkdir(mode=0o700)
        self.root = secrets.token_hex(32)
        founder_key = keys / "founder.key"
        founder_key.touch(mode=0o600, exist_ok=False)
        founder_key.write_text(self.root, encoding="ascii")
        connect(self.home).close()
        self.author = self.account("author", ["A10", "A11", "A13", "P05", "P06",
                                             "P07", "P08", "P10"])
        self.reviewer = self.account("reviewer", ["D02", "D03", "D04", "P05", "P06"])
        self.validator = self.account("validator", ["D06", "D07", "D09", "D11", "D12", "D13"])
        self.agent = self.account("agent", ["D06", "D07", "D10", "D11", "D12", "D13"], "agent", "founder")
        self.origin = self.evidence(SOURCE)
        self.evidence_id = self.evidence("Fictional catalogue", upstream=[self.origin])
        self.claim = {"id": "dome", "kind": "attribution",
                      "text": "The fictional catalogue records a telescope in the dome.",
                      "evidence": [self.evidence_id]}

    def call(self, key, op, **data):
        return run({"home": str(self.home), "key": key, "op": op, "public": True,
                    "token": secrets.token_hex(12), "body": json.dumps(data)})

    def account(self, name, actions, kind="human", controller=None):
        key = secrets.token_hex(32)
        owner = {"controller": controller} if controller else {}
        actor = self.call(self.root, "O03", identityRef=name, kind=kind, **owner,
                          fingerprint=hashlib.sha256(key.encode()).hexdigest())
        self.call(self.root, "O07", principal=actor["id"], actions=actions,
                  ceiling=100, expires=int(time.time()) + 600)
        return key

    def evidence(self, source, upstream=()):
        receipt = self.call(self.author, "P10", source=source, edition=EDITION,
                            origin="observation" if not upstream else "catalogue-transcription",
                            digest=hashlib.sha256(source.encode()).hexdigest(),
                            locator="folio 4", custody="retained", upstream=list(upstream), rights=RIGHTS)
        key = receipt["evidenceId"]
        self.call(self.root, "P14", id=key, revision=receipt["revision"],
                  restrictionId=receipt["verificationId"], rights=RIGHTS,
                  reason="Independent fixture verification", verification="fixture-check")
        return key

    def refused(self, status, key, op, **data):
        with self.assertRaises(Problem) as failure:
            self.call(key, op, **data)
        self.assertEqual(failure.exception.status, status, str(failure.exception))

    def discovery(self):
        receipt = self.call(self.author, "A10", origin="Fictional observation", edition=EDITION,
                            accessBasis=self.evidence_id, claims=[self.claim], gaps=[])
        return receipt["result"], receipt["review"]

    def assess(self, case, outcome="approve"):
        lease = self.call(self.reviewer, "D02", id=case["id"], revision=case["revision"], duration=120)
        refs = [self.evidence_id, self.origin]
        return self.call(self.reviewer, "D04", id=lease["id"], revision=lease["revision"],
                         assignmentId=lease["assignment"]["id"], evidenceInspected=refs,
                         findings=[dict(claimId=self.claim["id"], verdict="supported",
                                        evidence=[self.evidence_id], reason="Checked against the underlying entry")],
                         recommendation=outcome, reason="Independent fixture assessment")

    def decide(self, case, outcome="approve", predecessor=None):
        args = dict(kind=case["kind"], subjectId=case["subjectId"], revision=case["subjectRevision"],
                    reviewId=case["id"], reviewRevision=case["revision"], outcome=outcome)
        if predecessor:
            blocked = self.call(self.agent, "D06", **args)
            self.assertEqual(blocked["status"], "blocked")
            self.assertEqual(blocked["reason"], "Protected human decision.")
        preview = self.call(self.validator, "D06", **args)
        self.assertEqual(preview["status"], "ready", preview)
        link = {"id": predecessor} if predecessor else {}
        decision = self.call(self.validator, "D12" if predecessor else "D07", **link,
                             previewId=preview["id"], reason="Human fixture decision")
        application = dict(id=decision["id"], decisionId=decision["id"], revision=args["revision"])
        if predecessor:
            self.refused(403, self.agent, "D13", **application)
        return self.call(self.validator, "D13", **application)

    def test_revision_and_current_rights(self):
        result, review = self.discovery()
        decision = self.decide(self.assess(review))["decision"]
        draft = self.call(self.author, "A13", id=result["id"],
                          revision=decision["appliedRevision"], claimIds=[self.claim["id"]])["proposals"][0]["receipt"]
        edit = dict(id=draft["id"], revision=draft["revision"], reason="Clarify the attribution",
                    replacement={"statement": self.claim["text"], "claims": [self.claim]})
        self.refused(404, self.reviewer, "P05", id=draft["id"], revision=draft["revision"])
        self.refused(404, self.reviewer, "P06", **edit)
        revised = self.call(self.author, "P06", **edit)["proposal"]
        self.refused(409, self.author, "P06", **edit)
        historical = self.call(self.author, "P05", id=draft["id"], revision=draft["revision"])
        self.assertEqual(historical["proposal"], draft)
        self.assertEqual(historical["currentRevision"], revised["revision"])
        hold = self.call(self.root, "P13", id=self.evidence_id, revision=2, operation="cite",
                  reason="Suspend citation for review", reviewDate="2030-01-01")
        result_detail = self.call(self.author, "A11", id=result["id"])
        self.assertFalse(result_detail["detailsAvailable"])
        detail = self.call(self.validator, "D09", id=decision["id"])
        self.assertEqual(detail["effectiveDecisionId"], decision["id"])
        self.assertEqual(detail["assessment"]["evidence"]["items"][self.evidence_id],
                         {"revision": 2, "unavailable": True})
        self.call(self.root,"P14",id=self.evidence_id,revision=hold["revision"],
                  restrictionId=hold["restrictionId"],rights={"cite":True},
                  reason="Confirmed permission",verification="New receipt")
        self.assertFalse(self.call(self.author,"A11",id=result["id"])["detailsAvailable"])
        review = self.call(self.validator,"D11",id=decision["id"],revision=decision["appliedRevision"],
                           configurationRevision=0,scope="replacement",reason="Recheck the source")
        self.decide(self.assess(review["review"]), "approve",decision["id"])
        self.assertTrue(self.call(self.author,"A11",id=result["id"])["detailsAvailable"])

    def test_publication_dependence_and_human_reconsideration(self):
        result, review = self.discovery()
        selection = dict(id=result["id"], revision=result["revision"], claimIds=[self.claim["id"]])
        self.refused(409, self.author, "A13", **selection)
        self.assertFalse(snapshot(self.home)["catalog"])
        acquired = self.decide(self.assess(review))
        acquisition_id = acquired["decision"]["id"]
        selection["revision"] = acquired["subject"]["revision"]
        draft = self.call(self.author, "A13", **selection)["proposals"][0]["receipt"]
        locator = dict(id=draft["id"], revision=draft["revision"])
        check = self.call(self.author, "P07", **locator)
        self.assertTrue(check["eligible"], check)
        submitted = self.call(self.author, "P08", **locator, checkId=check["checkId"])
        editorial_review = self.call(self.reviewer, "D03", id=submitted["reviewId"])["review"]
        editorial = self.assess(editorial_review)
        delegated = self.call(self.agent, "D06", kind="proposal", subjectId=draft["id"],
                              revision=editorial["subjectRevision"], reviewId=editorial["id"],
                              reviewRevision=editorial["revision"], outcome="approve")
        self.assertEqual(delegated["status"], "ready", delegated)
        self.assertFalse(snapshot(self.home)["catalog"])
        published = self.decide(editorial)
        self.assertTrue(all(effect["status"] == "completed" for effect in published["effects"]))
        visible = snapshot(self.home)["catalog"]
        def exposure(revision):
            return self.call(self.root,"A12",id=result["id"],revision=revision)["publicationExposure"]
        self.assertEqual(exposure(selection["revision"]), "visible")
        self.assertEqual([article["title"] for article in visible.values()], [self.claim["text"]])

        profile = dict(id=SOURCE, edition=EDITION, classification="identified",
                       grants=[{"use": use} for use in ("read", "reference", "store")])
        restricted = self.call(self.root, "S02", **profile, revision=0,
                               reason="Recheck the original register", restrictions=[{"use": "reference"}])
        self.assertIn(self.evidence_id, restricted["impact"]["dependentEvidence"])
        self.assertEqual({row["decisionId"] for row in restricted["impact"]["decisions"]},
                         {acquisition_id, published["decision"]["id"]})
        hidden = snapshot(self.home)
        for key in ("catalog", "catalogVersions", "history"):
            self.assertFalse(hidden[key], key)
        self.call(self.root, "S02", **profile, revision=restricted["profile"]["revision"],
                  reason="Confirm reference permission", restrictions=[])
        self.assertEqual(snapshot(self.home)["catalog"], visible)

        role = dict(id="reviewer", settings={"effort": "medium"})
        comparison = self.call(self.root, "G02", **role)
        saved = self.call(self.root, "G03", **role, revision=comparison["revision"],
                          comparisonDigest=comparison["comparisonDigest"], reason="Adjust review effort")
        old_role = self.call(self.root, "G01", id="reviewer", revision="0")
        new_role = self.call(self.root, "G01", id="reviewer", revision="1")
        self.assertNotEqual(old_role["resolved"]["settingsId"], new_role["resolved"]["settingsId"])

        challenge = self.call(self.agent, "D10", id=acquisition_id, reason="Question the acquisition scope")
        self.assertEqual(challenge["kind"], "decision-challenge")
        self.assertEqual(snapshot(self.home)["catalog"], visible)
        reopen = dict(id=acquisition_id, revision=selection["revision"], scope="replacement",
                      challengeId=challenge["id"], reason="Review the acquisition scope")
        self.refused(409, self.validator, "D11", **reopen, configurationRevision=0)
        config = saved["configurationRevision"]
        self.refused(403, self.agent, "D11", **reopen, configurationRevision=config)
        replacement = self.call(self.validator, "D11", **reopen, configurationRevision=config)
        self.assertEqual(replacement["review"]["settings"]["revision"], config)
        reassessed = self.assess(replacement["review"], "decline")
        detail = self.call(self.reviewer, "D03", id=reassessed["id"])
        self.assertEqual(detail["comparison"]["previousSettings"]["revision"], 0)
        self.assertEqual(detail["effectiveDecisionId"], acquisition_id)
        self.assertEqual(snapshot(self.home)["catalog"], visible)
        excluded = self.decide(reassessed, "exclude", acquisition_id)
        self.assertEqual(excluded["subject"]["status"], "excluded")
        self.assertEqual(exposure(excluded["subject"]["revision"]), "hidden")
        self.assertFalse(snapshot(self.home)["catalog"])
        original = self.call(self.validator, "D09", id=acquisition_id)
        self.assertEqual(original["decision"]["outcome"], "approve")
        self.assertEqual(original["effectiveDecisionId"], excluded["decision"]["id"])


if __name__ == "__main__":
    unittest.main()

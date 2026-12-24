"""Exercise the real handlers together with independently controlled identities."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "bin"))
from v1_api import run
from v1_core import Problem, connect


class Instance:
    def __init__(self, home, *, install=False):
        self.home = str(home)
        if install:
            from install import initialize, preflight
            assert initialize(preflight(), home)
        else:
            subprocess.run(["php", "bin/private.php", "init"], cwd=APP,
                           env=dict(os.environ, OS_PRIVATE_HOME=self.home), check=True, stdout=subprocess.DEVNULL)
            connect(home).close()
        self.root = (home / "keys" / "founder.key").read_text()

    def call(self, key, op, **data):
        return run(dict(home=self.home, public=True, key=key, op=op, token=secrets.token_hex(12),
                        body=json.dumps(data, ensure_ascii=False)))

    def expect_read_error(self, status, op, **data):
        try:
            self.call(None, op, **data)
        except Problem as error:
            assert error.status == status, (op, status, error.status, str(error))
        else:
            raise AssertionError(f"{op} unexpectedly succeeded (expected {status})")

    def account(self, name, actions, kind="human", controller=None):
        key = secrets.token_hex(32)
        params = dict(controller=controller) if controller else {}
        actor = self.call(self.root, "O03", identityRef=name, kind=kind, **params,
                          fingerprint=hashlib.sha256(key.encode()).hexdigest())
        self.call(self.root, "O07", principal=actor["id"], actions=actions,
                  ceiling=100, expires=int(time.time())+600)
        return key

    def evidence(self, author):
        rights = dict.fromkeys(("cite","retain","display","translate","redistribute"), True)
        receipt = self.call(author, "P10", source="Registre fictif", edition="Edition 1", origin="observation-1",
                            digest=hashlib.sha256(b"test edition").hexdigest(), custody="retained", locator="folio 4",
                            upstream=[], rights=rights)
        evidence = receipt["evidenceId"]
        self.call(self.root, "P14", id=evidence, restrictionId=receipt["verificationId"],
                  rights=rights, revision=1, reason="Checked against the held edition", verification="check-1")
        return evidence

    def decide(self, reviewer, submitted, kind, key, claims):
        review = self.call(reviewer, "D02", id=submitted["reviewId"], revision=1, duration=600)
        refs = sorted(set(ref for row in claims for ref in row["evidence"]))
        assessed = self.call(reviewer, "D04", id=review["id"], revision=review["revision"],
                             assignmentId=review["assignment"]["id"], evidenceInspected=refs,
                             findings=[dict(claimId=row["id"], verdict="supported", evidence=row["evidence"],
                                            reason="Supported by retained edition") for row in claims],
                             recommendation="approve", reason="Independent assessment")
        preview = self.call(self.root, "D06", kind=kind, subjectId=key, revision=submitted["revision"],
                            reviewId=review["id"], reviewRevision=assessed["revision"], outcome="approve")
        decision = self.call(self.root, "D07", previewId=preview["id"], reason="Confirmed")
        return self.call(self.root, "D13", id=decision["id"], decisionId=decision["id"], revision=submitted["revision"])


def exercise():
    os.umask(0o077)
    with tempfile.TemporaryDirectory() as name:
        app = Instance(Path(name).resolve()/"instance", install=True)
        def catalogue():
            return json.loads(subprocess.check_output(["php","bin/catalogue.php","fr","read"],
                              cwd=APP, env=dict(os.environ, OS_PRIVATE_HOME=app.home)))["articles"]
        baseline = catalogue()
        existing = {article["id"] for article in baseline}
        author = app.account("author", ["A10","A13","P03","P07","P08","P10","O18","O19"])
        reviewer = app.account("reviewer", ["D01","D02","D03","D04","D05","P11"])
        evidence = app.evidence(author)
        claims = [dict(id="discovery", kind="attribution", text="Selon le registre, la coupole abrite un télescope.",
                       evidence=[evidence])]
        discovery = app.call(author, "A10", origin="Observatoire fictif", edition="Edition 1",
                             accessBasis=evidence, claims=claims, gaps=[])
        result = discovery["result"]
        report = dict(reviewId=discovery["review"]["id"], revision=result["revision"])
        acquired = app.decide(reviewer, report, "result", result["id"], claims)["subject"]
        proposal = app.call(author, "A13", id=acquired["id"], revision=acquired["revision"],
                            claimIds=["discovery"])
        draft = proposal["proposals"][0]["receipt"]
        assert draft["claims"][0]["kind"] == "attribution"
        check = app.call(author, "P07", id=draft["id"], revision=draft["revision"])
        assert check["eligible"], check
        submitted = app.call(author, "P08", id=draft["id"], revision=draft["revision"], checkId=check["checkId"])
        assert submitted["submitted"]
        applied = app.decide(reviewer, submitted, "proposal", draft["id"], draft["claims"])
        assert applied["subject"]["status"] == "approved"
        assert all(effect["status"] == "completed" for effect in applied["effects"]), applied["effects"]
        inbox = app.call(author, "O18")
        notice = next(item for item in inbox["items"] if item.get("kind") == "proposal-outcome")
        app.call(author, "O19", id=notice["id"], revision=notice["revision"])
        assert not app.call(author, "O18", state="unread")["items"]
        articles = catalogue()
        project, = [article for article in articles if article["id"] == "omniscenda"]
        added, = [article for article in articles if article["id"] not in existing]
        assert added["title"] == claims[0]["text"]
        profile = dict(id="Registre fictif", edition="Edition 1", classification="identified",
                       grants=[{"use": use} for use in ("read","reference","store")])
        blocked = app.call(app.root, "S02", **profile, revision=0, reason="Review the use permission",
                           restrictions=[{"use":"reference"}])
        assert catalogue() == baseline
        app.call(app.root, "S02", **profile, revision=blocked["profile"]["revision"],
                 reason="Confirmed permission", restrictions=[])
        assert catalogue() == articles
        def offline(command, **data):
            return json.loads(subprocess.check_output(["php","bin/console",command],
                              cwd=APP, env=dict(os.environ, OS_PRIVATE_HOME=app.home),
                              input=json.dumps(data).encode(),timeout=12))
        offline("repository:verify", action="verify")
        archive = str(Path(name)/"archive.zip")
        receipt = offline("backup:create", scope="instance", destination=archive)
        assert offline("backup:verify", backup=archive, sha256=receipt["sha256"])["verified"]
        preview_dir = Path(name)/"preview"
        offline("backup:restore", backup=archive, sha256=receipt["sha256"], target=str(preview_dir),
                restricted=True, authority="offline-exercise")
        assert (preview_dir/"RECONCILIATION.json").is_file() and not (preview_dir/"keys").exists()
        decision = applied["decision"]["id"]
        original = app.call(app.root, "D09", id=decision)
        assert original["article"]["id"] == added["id"]
        assert original["assessment"]["recommendation"] == "approve"
        assert original["assessment"]["findings"]["discovery"]["verdict"] == "supported"
        article_query = dict(id=added["id"], lang="fr")
        published = app.call(None, "R02", **article_query)
        assert published["article"]["id"] == added["id"]
        assert published["article"]["title"] == added["title"]
        source, = published["article"]["sources"]
        assert source["title"] == f'{profile["id"]} · {profile["edition"]}'
        assert source["citationId"] == f'{added["id"]}:{published["revision"]}:{source["id"]}'
        citation_query = dict(id=source["citationId"], lang="fr")
        citation = app.call(None, "R03", snapshot=published["snapshot"], **citation_query)
        assert citation["id"] == source["citationId"]
        assert citation["article"] == added["id"] and citation["revision"] == published["revision"]
        assert citation["locator"] == source["locator"] == "folio 4"

        robot = app.account("observer", ["D10","D11","D12","D06"], kind="agent", controller="founder")
        ground = "The cited record does not establish the observation's provenance"
        requested_review = "Recheck the provenance behind the attribution"
        challenge = app.call(robot, "D10", id=decision, reason=ground,
                             evidence=[evidence], requestedReview=requested_review)
        assert challenge["kind"] == "decision-challenge" and challenge["status"] == "queued"
        assert challenge["queue"] == "adjudication" and challenge["decisionId"] == decision
        assert challenge["ground"] == ground and challenge["requestedReview"] == requested_review
        assert challenge["evidence"] == [evidence]
        challenged = app.call(app.root, "D09", id=decision)
        assert challenged["controllingDecisionId"] == challenged["effectiveDecisionId"] == decision
        assert catalogue() == articles
        opened = app.call(app.root, "D11", id=decision, revision=applied["subject"]["revision"],
                          configurationRevision=0, scope="replacement", reason="Reconsider attribution",
                          challengeId=challenge["id"])
        case = opened["review"]
        assert case["challengeId"] == challenge["id"] and case["predecessorId"] == decision
        assert opened["effectiveDecisionId"] == decision
        reassessor = app.account("reassessor", ["D02", "D03", "D04"])
        leased = app.call(reassessor, "D02", id=case["id"], revision=case["revision"], duration=600)
        dissent = "I disagree with the original finding that the retained edition supports the attribution."
        examined = app.call(reassessor, "D04", id=leased["id"], revision=leased["revision"],
                            assignmentId=leased["assignment"]["id"], evidenceInspected=[evidence],
                            findings=[dict(claimId="discovery", verdict="insufficient", evidence=[evidence],
                                           reason="Insufficient provenance")],
                            recommendation="hold", reason="Requires confirmation", dissent=dissent)
        comparison = app.call(reassessor, "D03", id=case["id"])
        assert comparison["comparison"]["changedClaimIds"] == ["discovery"]
        assert comparison["comparison"]["previousAssessment"] == original["assessment"]
        assert comparison["review"]["assessment"]["dissent"] == dissent
        args = dict(kind="proposal", subjectId=draft["id"], revision=applied["subject"]["revision"],
                    reviewId=case["id"], reviewRevision=examined["revision"], outcome="hold")
        blocked = app.call(robot, "D06", **args)
        assert blocked["status"] == "blocked" and blocked["reason"] == "Protected human decision.", blocked
        preview = app.call(app.root, "D06", **args)
        successor = app.call(app.root, "D12", id=decision, previewId=preview["id"], reason="Hold pending review")
        recorded = app.call(app.root, "D09", id=successor["id"])
        assert recorded["controllingDecisionId"] == successor["id"]
        assert recorded["effectiveDecisionId"] == decision
        before_withdrawal = app.call(None, "R02", **article_query)
        assert before_withdrawal["article"] == published["article"]
        before_citation = app.call(None, "R03", snapshot=before_withdrawal["snapshot"], **citation_query)
        assert before_citation == dict(citation, snapshot=before_withdrawal["snapshot"])
        assert catalogue() == articles
        withdrawn = app.call(app.root, "D13", id=successor["id"], decisionId=successor["id"], revision=args["revision"])
        assert withdrawn["subject"]["status"] == "hold"
        wiki, = [effect for effect in withdrawn["effects"] if effect["target"] == "wiki"]
        assert wiki["status"] == "completed" and wiki["readerVisibleAtApply"] is False, wiki
        history = app.call(app.root, "D09", id=successor["id"])
        assert history["controllingDecisionId"] == history["effectiveDecisionId"] == successor["id"]
        assert history["decision"]["predecessorId"] == decision
        assert history["previousAssessment"] == original["assessment"]
        assert history["assessment"] == comparison["review"]["assessment"]
        assert history["assessment"]["recommendation"] == "hold"
        assert history["assessment"]["findings"]["discovery"]["verdict"] == "insufficient"
        assert history["assessment"]["actor"]["id"] != original["assessment"]["actor"]["id"]
        assert app.call(app.root, "D09", id=decision)["decision"]["successorId"] == successor["id"]
        app.expect_read_error(404, "R02", **article_query)
        app.expect_read_error(404, "R03", **citation_query)
        app.expect_read_error(409, "R02", snapshot=before_withdrawal["snapshot"], **article_query)
        assert app.call(None, "R02", id=project["id"], lang="fr")["article"]["id"] == project["id"]
        assert catalogue() == baseline
        print("Discovery, publication, backup, linked challenge, retained dissent and reader withdrawal passed.")


if __name__ == "__main__":
    exercise()

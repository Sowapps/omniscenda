"""Replay synthetic import and manual acquisition through the offline V1 service."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import secrets
import sqlite3
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
from v1_api import run
from v1_accounts import authorize
from v1_core import Context, Problem, connect, digest
from v1_programmes import claim_acquisition_attempt


EDITION = "Synthetic edition 1"
PROVIDER = "rehearsal-local"
ENTRY = "The fictional lantern has a blue shade."
OBSERVATION = "The fictional register records one paper lantern."
RIGHTS = {"cite": True, "retain": True, "display": False,
          "translate": False, "redistribute": False}


class ChannelReplay(unittest.TestCase):
    automated = False

    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        keys = self.home / "keys"
        keys.mkdir(mode=0o700)
        self.founder = secrets.token_hex(32)
        key_file = keys / "founder.key"
        key_file.touch(mode=0o600, exist_ok=False)
        key_file.write_text(self.founder, encoding="ascii")
        connect(self.home).close()

        imports = ["A26", "A29"] if self.automated else []
        self.curator, curator = self.account("curator", imports + [
            "P10", "P05", "A01", "A03", "A08", "A09", "A11", "A12", "A13", "A14", "A15",
        ])
        self.worker, self.worker_id = self.account(
            "worker", ["A08", "A27", "A10", "A18"], kind="service", controller=curator,
        )
        self.reviewer, self.reviewer_id = self.account("reviewer", ["D01", "D02", "D04"])
        self.validator, self.validator_id = self.account("validator", ["D06", "D07", "D13"])
        self.verifier, _ = self.account("verifier", ["P14", "P13", "S02"])
        self.assertEqual(len({"founder", curator, self.reviewer_id, self.validator_id}), 4)
        self.assertEqual(self.call(self.worker, "O01")["controller"], curator)

    def call(self, key, op, *, token=None, cli=True, **data):
        message = {"home": str(self.home), "key": key, "op": op,
                   "public": not cli, "cli": cli, "token": token or secrets.token_hex(12),
                   "body": json.dumps(data)}
        if not cli:
            message["path"] = {}
        return run(message)

    def account(self, label, actions, *, kind="human", controller=None, expires=None):
        key = secrets.token_hex(32)
        fields = {"controller": controller} if controller else {}
        if self.automated and kind != "service":
            kind = "agent"
            fields["editorialRole"] = "author" if label == "curator" else label
        if expires is not None:
            fields["expires"] = expires
        actor = self.call(self.founder, "O03", identityRef="channel-replay-" + label, kind=kind,
                          fingerprint=hashlib.sha256(key.encode("ascii")).hexdigest(), **fields)
        self.call(self.founder, "O07", principal=actor["id"], actions=actions,
                  ceiling=10, expires=expires if expires is not None else int(time.time()) + 600)
        return key, actor["id"]

    def refused(self, status, key, op, *, reason, **data):
        with self.assertRaises(Problem, msg=op) as failure:
            self.call(key, op, **data)
        self.assertEqual(failure.exception.status, status, f"{op}: {failure.exception}")
        self.assertIn(reason, str(failure.exception), op)

    def test_request_trace_requires_general_read_authority(self):
        from v1_accounts import _actor_operations
        self.enterContext(patch.dict("os.environ", OS_READER_MODE="restricted"))
        _actor_operations.cache_clear()
        self.addCleanup(_actor_operations.cache_clear)
        actor = self.call(self.curator, "O01")["id"]
        expires = int(time.time()) + 600
        self.call(self.founder, "O07", principal=actor, actions=["A19", "A21", "A23", "D09", "R02"],
                  domain="other", ceiling=1, expires=expires)
        with patch("v1_requests.catalogue", return_value={"articles": []}) as reader:
            request = self.call(self.curator, "A19", text="Lantern: height", locale="en", domain="other")
            details = dict(id=request["id"], scope="review", domain="other")
            self.call(self.curator, "A21", **details)
            reader.assert_not_called()
            self.call(self.founder, "O07", principal=actor, actions=["R02"], ceiling=1, expires=expires)
            self.call(self.curator, "A21", **details)
            reader.assert_called_once()
            self.call(self.founder, "O04", id=actor, revision=1, scope="general", reason="Reader withdrawn")
            reader.reset_mock()
            self.call(self.curator, "A21", **details)
            reader.assert_not_called()

    def inventory(self):
        """Read only the disposable store to detect extra business records."""
        uri = (self.home / "application.sqlite").as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            return dict(db.execute("SELECT kind, COUNT(*) FROM records GROUP BY kind"))

    def evidence(self):
        fixture = self.home / "synthetic-register.txt"
        fixture.write_text(f"{ENTRY}\n{OBSERVATION}\n", encoding="utf-8")
        registered = self.call(
            self.curator, "P10", source="Fictional lantern register", edition=EDITION,
            origin="synthetic-register", digest=hashlib.sha256(fixture.read_bytes()).hexdigest(),
            custody="retained", locator="Fixture leaf 1", upstream=[], rights=RIGHTS,
        )
        evidence = registered["evidenceId"]
        unverified = {"entries": [{"key": "lantern-shade", "text": ENTRY, "edition": EDITION}],
                      "source": evidence, "rights": evidence}
        self.refused(409, self.founder, "A26", **unverified, digest=digest(unverified["entries"]),
                     reason="Current evidence or use rights unavailable")
        verified = self.call(
            self.verifier, "P14", id=evidence, revision=registered["revision"],
            restrictionId=registered["verificationId"], rights=RIGHTS,
            reason="Checked the fictional register and its use permissions", verification="fixture-leaf-1",
        )
        self.assertEqual(verified["rights"], RIGHTS)
        return evidence, verified["revision"]

    def approve(self, case, claims):
        review = self.call(self.reviewer, "D02", id=case["id"], revision=case["revision"], duration=120)
        refs = sorted({ref for claim in claims for ref in claim["evidence"]})
        assessed = self.call(
            self.reviewer, "D04", id=review["id"], revision=review["revision"],
            assignmentId=review["assignment"]["id"], evidenceInspected=refs,
            findings=[{"claimId": claim["id"], "verdict": "supported", "evidence": claim["evidence"],
                       "reason": "The assertion matches the retained synthetic register"}
                      for claim in claims],
            recommendation="approve", reason="Independent assessment of the synthetic fixture",
        )
        self.assertEqual(assessed["assessment"]["actor"]["id"], self.reviewer_id)
        preview = self.call(
            self.validator, "D06", kind=case["kind"], subjectId=case["subjectId"],
            revision=case["subjectRevision"], reviewId=case["id"],
            reviewRevision=assessed["revision"], outcome="approve",
        )
        self.assertEqual(preview["status"], "ready", preview.get("reason"))
        decision = self.call(self.validator, "D07", previewId=preview["id"],
                             reason="Approve the assessed synthetic subject")
        self.assertEqual(decision["authority"]["id"], self.validator_id)
        applied = self.call(self.validator, "D13", id=decision["id"], decisionId=decision["id"],
                            revision=case["subjectRevision"])
        self.assertEqual(applied["decision"]["status"], "applied")
        self.assertEqual(applied["subject"]["decisionId"], decision["id"])
        self.assertEqual(applied["subject"]["status"], "approved")
        self.assertEqual([(effect["target"], effect["status"]) for effect in applied["effects"]],
                         [("subject", "completed")])
        return applied["subject"]

    def stage_import(self, evidence):
        line = {"key": "lantern-shade", "text": ENTRY, "edition": EDITION}
        entries = [line, dict(line, edition="Wrong synthetic edition"), line]
        registration = {"entries": entries, "digest": digest(entries),
                        "source": evidence, "rights": evidence}
        if not self.automated:
            self.refused(403, self.curator, "A26", **registration, reason="No active grant")
        registrar = self.curator if self.automated else self.founder
        package = self.call(registrar, "A26", token="register-package", **registration)
        self.assertEqual(self.call(registrar, "A26", token="register-package", **registration), package)
        stage = {"packageId": package["id"], "packageRevision": package["revision"],
                 "digest": registration["digest"], "source": evidence, "rights": evidence,
                 "mapping": {"key": "key", "text": "text", "edition": "edition"}, "pageSize": 2}
        self.refused(403, self.worker, "A14", **stage, reason="No active grant")
        self.refused(409, self.curator, "A14", **dict(stage, digest="0" * 64),
                     reason="Package digest differs")
        first = self.call(self.curator, "A14", cli=False, token="stage-first", **stage)
        job = first["job"]
        self.assertFalse(first["replayed"])
        self.assertEqual(job["checkpoint"], {"nextOffset": 2, "total": 3})
        self.assertEqual(self.call(self.curator, "A14", token="stage-first", **stage), first)
        self.refused(409, self.curator, "A14", token="stage-first", **stage, offset=2,
                     reason="Idempotency key already used")
        replay = self.call(self.curator, "A14", **stage)
        self.assertTrue(replay["replayed"])
        self.assertEqual(replay["job"], job)
        self.refused(409, self.curator, "A14", **stage, offset=3, reason="Import checkpoint differs")
        final = self.call(self.curator, "A14", **stage, offset=2)["job"]
        self.assertEqual(final["id"], job["id"])
        self.assertEqual(final["status"], "completed")
        self.assertEqual(len(final["attempts"]), 1)
        self.assertEqual(final["checkpoint"]["nextOffset"], 3)
        self.assertEqual(final["result"], {"staged": 1, "quarantined": 1, "duplicate": 1})

        page = self.call(self.curator, "A15", id=job["id"], limit=1)
        first_item, = page["items"]
        tail = self.call(self.curator, "A15", id=job["id"], cursor=page["next"])
        quarantined, duplicate = tail["items"]
        self.assertEqual([item["status"] for item in (first_item, quarantined, duplicate)],
                         ["staged", "quarantined", "duplicate"])
        self.assertIn("edition differs", quarantined["reason"])
        self.assertEqual(first_item["resultId"], duplicate["resultId"])
        result = self.call(self.curator, "A11", id=first_item["resultId"])["result"]
        self.refused(403, self.curator, "A11", id=result["id"], domain="other",
                     reason="No active grant")
        self.assertEqual((result["origin"], result["importId"], result["itemKey"]),
                         ("import", job["id"], line["key"]))
        self.assertEqual(result["claims"], [
            {"id": line["key"], "text": ENTRY, "evidence": [evidence]},
        ])
        inbox = self.call(self.reviewer, "D01", kind="result", conflict=False)
        case, = [item["review"] for item in inbox["items"] if item["review"]["subjectId"] == result["id"]]
        return result, case, stage

    def queue_programme(self, evidence, *, author=None, execution="manual", provider=PROVIDER):
        author = author or self.curator
        now = int(time.time())
        claims = [{"id": "lantern-count", "kind": "attribution", "text": OBSERVATION,
                   "evidence": [evidence]}]
        plan = self.call(
            author, "A01", topic="Fictional lantern inventory", scope="One synthetic register",
            sources=[evidence], claims=claims, execution=execution, provider=provider,
            recurrence="once", timeZone="UTC", deadline=now + 600, limits={"budget": 10, "perRun": 5},
        )
        approved = self.approve(plan["review"], claims)
        self.assertEqual(self.call(author, "A03", id=approved["id"])["plan"], approved)
        self.call(self.founder, "A25", provider=provider, domains=["general"],
                  unit="items" if execution == "manual" else "requests",
                  required=["daily"], windows=[{
                      "id": "fixture-day", "class": "daily", "startsAt": now - 60,
                      "endsAt": now + 600, "observedAt": now, "refreshAt": now + 300,
                      "protected": 2, "remaining": 12,
                  }])
        run_request = {"planId": approved["id"], "revision": approved["revision"], "windowStart": now,
                       "windowEnd": now + 240, "amount": 5, "expiresAt": now + 180}
        self.refused(409, author, "A08", **dict(run_request, revision=plan["plan"]["revision"]),
                     reason="Revision conflict")
        queued = self.call(author, "A08", token="queue-manual", **run_request)
        self.assertEqual(self.call(author, "A08", token="queue-manual", **run_request), queued)
        self.assertEqual(self.call(author, "A08", **run_request), queued)
        return queued, claims, approved

    def manual_programme(self, evidence):
        queued, claims, approved = self.queue_programme(evidence)
        job, reservation = queued["job"], queued["reservation"]
        self.assertEqual((job["planId"], job["planRevision"]), (approved["id"], approved["revision"]))
        attempt, = job["attempts"]
        claim = {"id": job["id"], "revision": job["revision"], "attemptId": attempt["id"],
                 "hostId": "rehearsal-host"}
        self.refused(403, self.curator, "A27", **claim, reason="No active grant")
        leased = self.call(self.worker, "A27", token="claim-manual", **claim)
        self.assertEqual(self.call(self.worker, "A27", token="claim-manual", **claim), leased)
        self.assertEqual(leased["job"]["worker"], self.worker_id)
        report = {"jobId": job["id"], "jobRevision": leased["job"]["revision"],
                  "attemptId": attempt["id"], "hostId": claim["hostId"],
                  "edition": EDITION, "accessBasis": evidence, "claims": claims, "gaps": []}
        self.refused(400, self.worker, "A10", cli=False,
                     **{key: value for key, value in report.items() if key != "hostId"},
                     reason="Invalid identifier")
        self.refused(403, self.worker, "A10", cli=False, **dict(report, hostId="other-fixture-host"),
                     reason="host differs from lease")
        submitted = self.call(self.worker, "A10", token="report-manual", cli=False, **report)
        self.assertEqual(self.call(self.worker, "A10", token="report-manual", **report), submitted)
        self.refused(409, self.worker, "A10", **report, reason="Job revision conflict")
        self.refused(409, self.worker, "A27", token="claim-manual", **claim,
                     reason="lease unavailable or expired")
        result = submitted["result"]
        self.assertEqual((result["jobId"], result["attemptId"]), (job["id"], attempt["id"]))
        self.assertEqual(result["claims"], claims)
        finished, = self.call(self.curator, "A09", planId=approved["id"])["items"]
        self.assertEqual(finished, submitted["job"])
        self.assertEqual(finished["status"], "completed")
        self.assertEqual(finished["result"]["resultId"], result["id"])
        self.assertEqual(len(finished["attempts"]), 1)

        meter = {"id": reservation["id"], "revision": reservation["revision"], "attemptId": attempt["id"],
                 "actual": 1, "reason": "One synthetic observation checked offline"}
        settled = self.call(self.worker, "A18", token="settle-manual", **meter)
        self.assertEqual(self.call(self.worker, "A18", **meter), settled)
        self.assertEqual(settled["reservation"]["status"], "settled")
        self.assertEqual(settled["capacity"]["available"], 9)
        return result, submitted["review"]

    def draft(self, result, case):
        claim, = result["claims"]
        selection = {"id": result["id"], "revision": result["revision"], "claimIds": [claim["id"]]}
        self.refused(409, self.curator, "A13", **selection, reason="current approved result")
        approved = self.approve(case, result["claims"])
        self.refused(409, self.curator, "A13", **selection, reason="Revision conflict")
        selection["revision"] = approved["revision"]
        token = "draft-" + claim["id"]
        created = self.call(self.curator, "A13", token=token, **selection)
        self.assertEqual(self.call(self.curator, "A13", token=token, **selection), created)
        item, = created["proposals"]
        draft = item["receipt"]
        replay = self.call(self.curator, "A13", **selection)
        self.assertEqual(replay["proposals"], [])
        self.assertEqual(replay["duplicates"], [{"claimId": claim["id"], "proposalId": draft["id"]}])
        stored = self.call(self.curator, "P05", id=draft["id"])["proposal"]
        self.assertEqual((stored["status"], stored["acquisition"], stored["claims"]),
                         ("draft", result["id"], [claim]))
        detail = self.call(self.curator, "A11", id=result["id"])
        self.assertEqual(detail["result"], approved)
        self.assertEqual(detail["proposalIds"], [draft["id"]])
        self.assertEqual(self.call(self.curator, "A12", id=result["id"],
                                   revision=approved["revision"])["publicationExposure"], "none")
        return selection

    def test_channel_replay(self):
        evidence, revision = self.evidence()
        imported, import_review, stage = self.stage_import(evidence)
        manual, manual_review = self.manual_programme(evidence)
        selections = [self.draft(imported, import_review), self.draft(manual, manual_review)]

        denied = self.call(self.verifier, "P13", id=evidence, revision=revision, operation="cite",
                           reason="Suspend citation for the rights regression check", reviewDate="2099-01-01")
        self.assertFalse(denied["rights"]["cite"])
        self.refused(409, self.curator, "A14", **stage, reason="Current evidence or use rights unavailable")
        for selection in selections:
            self.refused(409, self.curator, "A13", **selection, reason="Current evidence or use rights unavailable")
            detail = self.call(self.curator, "A11", id=selection["id"])
            self.assertFalse(detail["detailsAvailable"])
            self.assertEqual(set(detail["result"]), {"id", "revision", "status"})
            self.assertEqual(detail["proposalIds"], [])

        failures = self.call(self.founder, "O12", action="A10", result=403)["items"]
        self.assertEqual([(item["actor"], item["domain"]) for item in failures], [(self.worker_id, "general")])
        counts = self.inventory()
        expected = {"importPackage": 1, "importItem": 3, "job": 2, "capacityReservation": 1,
                    "plan": 1, "result": 2, "review": 3, "decision": 3,
                    "proposal": 2, "resultProposal": 2, "article": 0}
        self.assertEqual({kind: counts.get(kind, 0) for kind in expected}, expected)

    def test_internal_claim_cannot_report_through_route(self):
        evidence, _ = self.evidence()
        queued, claims, _ = self.queue_programme(evidence)
        job = queued["job"]
        attempt, = job["attempts"]
        claim = dict(id=job["id"], revision=job["revision"], attemptId=attempt["id"])
        with closing(connect(self.home)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            ctx = Context(db, self.home, {"id": self.worker_id}, "A08", now=int(time.time()))
            ctx.actor = authorize(ctx)
            if self.automated:
                with self.assertRaisesRegex(Problem, "must claim through A27") as failure:
                    claim_acquisition_attempt(ctx, claim)
                self.assertEqual(failure.exception.status, 403)
                self.assertEqual(ctx.get("job", job["id"]), job)
                return
            running = claim_acquisition_attempt(ctx, claim)["job"]
        self.assertNotIn("leaseExpiresAt", running["attempts"][0])
        before = self.inventory()
        self.refused(404, self.worker, "A10", cli=False, jobId=job["id"],
                     jobRevision=running["revision"], attemptId=attempt["id"], hostId="fixture-host",
                     edition=EDITION, accessBasis=evidence, claims=claims, gaps=[],
                     reason="Acquisition job unavailable")
        self.assertEqual(self.inventory(), before)


class DelegatedChannelReplay(ChannelReplay):
    automated = True

    def test_claim_replay_rechecks_shortened_and_revoked_grant(self):
        now = int(time.time())
        clock = self.enterContext(patch("v1_api.time.time", return_value=now))
        service, service_id = self.account("replay-worker", ["A08", "A10"], kind="service",
                                           controller=self.call(self.curator, "O01")["id"])
        grant = self.call(self.founder, "O07", principal=service_id, actions=["A27"],
                          ceiling=5, expires=now + 120)
        self.call(self.founder, "O07", principal=service_id, actions=["A27"], ceiling=1,
                  expires=now + 180)
        evidence, _ = self.evidence()
        queued, _, plan = self.queue_programme(evidence)
        job = queued["job"]
        attempt, = job["attempts"]
        claim = dict(id=job["id"], revision=job["revision"], attemptId=attempt["id"],
                     hostId="fixture-host", token="claim-replay")
        lease = self.call(service, "A27", **claim)
        self.assertEqual(lease["expiresAt"], now + 120)
        before = self.inventory()
        self.assertEqual(self.call(service, "A27", **claim), lease)
        self.assertEqual(self.call(self.curator, "A09", planId=plan["id"])["items"], [lease["job"]])

        expiry = now + 30
        self.call(self.founder, "O08", id=grant["id"], revision=grant["revision"],
                  effectiveAt=expiry, reason="Shorten the sufficient fixture grant")
        self.refused(409, service, "A27", **claim, reason="Worker lease shortened")

        clock.return_value = expiry
        self.assertEqual(self.call(service, "O01")["ceilings"]["A27"], 1)
        self.refused(403, service, "A27", **claim, reason="operation ceiling")
        self.assertEqual(self.call(self.curator, "A09", planId=plan["id"])["items"], [lease["job"]])
        self.assertEqual(self.inventory(), before)

    def check_runner_expiry(self, author_lifetime, service_lifetime, *, revoke_claim=False):
        now = int(time.time())
        clock = self.enterContext(patch("v1_api.time.time", return_value=now))
        author, author_id = self.account("author", ["A01", "A03", "A08"],
                                         expires=now + author_lifetime)
        actions = ["A08", "A10", "W06", "W07", "W08", "W09", "W10"]
        service, service_id = self.account("bounded-worker", actions, kind="service",
                                           controller=author_id, expires=now + service_lifetime)
        claim_grant = self.call(self.founder, "O07", principal=service_id, actions=["A27"],
                                ceiling=10, expires=now + service_lifetime)
        evidence, revision = self.evidence()
        passages = self.home / "passages"
        passages.mkdir(mode=0o700)
        content = (self.home / "synthetic-register.txt").read_bytes()
        passage = passages / hashlib.sha256(content).hexdigest()
        passage.touch(mode=0o600)
        passage.write_bytes(content)
        queued, claims, _ = self.queue_programme(evidence, author=author,
                                                 execution="synthetic", provider="synthetic")
        job = queued["job"]
        attempt, = job["attempts"]
        claim = dict(id=job["id"], revision=job["revision"], attemptId=attempt["id"], hostId="fixture-host")
        expiry = now + min(author_lifetime, service_lifetime)
        if revoke_claim:
            expiry = now + 30
            self.call(self.founder, "O08", id=claim_grant["id"], revision=claim_grant["revision"],
                      effectiveAt=expiry, reason="Scheduled fixture revocation")
            self.call(self.founder, "O07", principal=service_id, actions=["A27"], ceiling=1,
                      expires=expiry + 10)
        before = self.inventory()
        self.refused(403, service, "A10", origin="Incidental observation", edition=EDITION,
                     accessBasis=evidence, claims=claims, gaps=[], reason="assigned attempt")
        self.refused(403, service, "A27", **claim, domain="other", reason="No active grant")
        self.assertEqual(self.inventory(), before)
        self.assertGreater(queued["reservation"]["expiresAt"], expiry)
        mandate = self.call(service, "W06", id=job["id"])
        ref, = mandate["sources"]
        self.assertEqual((ref["evidenceId"], ref["revision"]), (evidence, revision))
        lease = self.call(service, "A27", token="claim-bounded", **claim)
        self.assertEqual(lease["expiresAt"], expiry)
        self.assertEqual(lease["job"]["attempts"][0]["leaseExpiresAt"], expiry)
        self.assertEqual(self.call(service, "A27", token="claim-bounded", **claim), lease)
        running = lease["job"]
        if author_lifetime < service_lifetime:
            # An attempt claimed before the correction can still carry a longer lease.
            with closing(connect(self.home)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                ctx = Context(db, self.home, {"id": service_id}, "fixture", now=now)
                attempt_with_legacy_expiry = dict(running["attempts"][0], leaseExpiresAt=now + service_lifetime)
                running = ctx.save("job", job["id"], dict(running, attempts=[attempt_with_legacy_expiry]),
                                   running["revision"])
        binding = dict(id=job["id"], revision=running["revision"],
                       attemptId=attempt["id"], generation=claim["hostId"])
        clock.return_value = expiry - 1
        read = self.call(service, "W07", **binding, source=ref, uses=["retrieve", "cite"])
        source = dict(ref, grantId=read["grantId"])
        check = dict(binding, phase="report", sources=[source])
        receipt = self.call(service, "W08", token="bounded-check", **check)
        self.assertEqual(receipt["validUntil"], expiry)
        self.refused(409, service, "W08", token="bounded-check", **check, reason="fresh execution check")
        clock.return_value = expiry
        status, reason = ((409, "lease unavailable or expired") if revoke_claim else
                          (401, "Programme author unavailable" if author_lifetime < service_lifetime
                           else "Actor unavailable"))
        self.refused(status, service, "W08", **check, reason=reason)

    def test_runner_lease_expires_with_author(self):
        self.check_runner_expiry(60, 120)

    def test_runner_lease_expires_with_service(self):
        self.check_runner_expiry(120, 60)

    def test_runner_lease_expires_with_sufficient_claim_grant(self):
        self.check_runner_expiry(120, 120, revoke_claim=True)

    def test_import_streams_and_protected_profiles(self):
        target = dict(identity="sample:1", predicate="built", qualifiers={}, language="en",
                      period=None, intendedUse="reading", accessScope="general")
        start = dict(programme="survey", revision=1, nextCursor="next",
                     items=[dict(key="first", target=target)])
        other, _ = self.account("author", ["A29"])
        for key in (self.curator, other, self.founder):
            self.assertEqual(self.call(key, "A29", **start)["nextCursor"], "next")
        finish = dict(programme="survey", revision=1, cursor="next", items=start["items"])
        for key in (other, self.founder, self.curator):
            self.assertTrue(self.call(key, "A29", **finish)["done"])
        self.refused(403, self.verifier, "A29", **start, reason="No active grant")

        profile = dict(id="Atlas", edition="edition-1", classification="identified",
                       grants=[{"use": "read"}], restrictions=[])
        agent = self.call(self.verifier, "S02", revision=0, **profile, reason="Verified this edition.")
        self.assertEqual(agent["profile"]["editorialRole"], "verifier")
        self.call(self.founder, "S02", revision=1, **profile, reason="Review the edition manually.")
        with self.assertRaisesRegex(Problem, "protected") as failure:
            self.call(self.verifier, "S02", revision=2, **profile, reason="Try replacing a human decision.")
        self.assertEqual(failure.exception.status, 403)


if __name__ == "__main__":
    unittest.main(verbosity=2)

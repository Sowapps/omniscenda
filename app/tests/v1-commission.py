"""Verify offline commissioned evidence through the real V1 local adapters."""

import hashlib
import os
from pathlib import Path
import runpy
import secrets
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from unittest.mock import patch

Instance = runpy.run_path(str(Path(__file__).with_name("v1-workflow.py")))["Instance"]
from v1_campaign import EditorialRun, REQUIRED
from v1_commission import register
from v1_core import Context, Problem, connect
from v1_runner import LocalAPI


class PrivateLedger(Instance):
    def __init__(self, home):
        self.home = str(home)
        keys = home / "keys"
        keys.mkdir(mode=0o700, parents=True)
        self.root = secrets.token_hex(32)
        (keys / "founder.key").write_text(self.root, encoding="ascii")
        connect(home).close()


class Commission(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.umask, os.umask(0o077))
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = root / "instance"
        self.ledger = PrivateLedger(self.home)
        self.founder = LocalAPI(self.home, self.home / "keys" / "founder.key")
        self.team = {"author": self.account("author", REQUIRED["author"] | {"P10", "A01"})}
        self.admin = self.account("verifier", {"P11", "P14", "S01", "S02"})
        self.note = {
            "title": "Observatoire fictif – inventaire",
            "url": "https://example.org/inventory?lang=fr#instruments",
            "edition": "Catalogue révisé 1",
            "origin": "fictional-inventory",
            "passage": "La coupole contient un télescope.\nL'inventaire indique 1920.",
            "assessment": "An independent check confirmed the original Omniscenda note against the catalogue.",
            "permitted": True,
        }

    def account(self, role, grants, **fields):
        key = secrets.token_hex(32)
        fields = fields or dict(kind="agent", editorialRole=role)
        actor = self.call("O03", identityRef=role, fingerprint=hashlib.sha256(key.encode()).hexdigest(), **fields)
        self.call("O07", principal=actor["id"], actions=sorted(grants), ceiling=100, expires=int(time.time()) + 600)
        path = self.home / "keys" / (role + ".key")
        path.write_text(key, encoding="ascii")
        return LocalAPI(self.home, path)

    def call(self, op, **data):
        return self.ledger.call(self.ledger.root, op, **data)

    def register(self, *notes):
        return register(self.home, self.team, self.admin, list(notes))

    def rows(self, kind, revision=None):
        with closing(connect(self.home, readonly=True)) as db:
            ctx = Context(db, self.home, {}, "O01")
            return [ctx.get(kind, row["id"], revision) if revision else row for _, row in ctx.scan(kind)]

    def profile(self, note=None):
        note = note or self.note
        return self.call("S01", id=note["title"], edition=note["edition"])["profile"]

    def blob(self, text):
        return self.home / "passages" / hashlib.sha256(text.encode("utf-8")).hexdigest()

    def test_prior_receipts_must_exist_and_match(self):
        def replay(evidence, note):
            return register(self.home, self.team, self.admin, [note], expected={0: evidence})

        with self.assertRaisesRegex(Problem, "Missing prior passage receipt"):
            replay("absent", self.note)
        self.assertEqual(self.rows("evidence"), [])
        original, = self.register(self.note)
        with self.assertRaisesRegex(Problem, "Prior passage receipt mismatch"):
            replay("unrelated", self.note)
        with self.assertRaisesRegex(Problem, "Missing prior passage receipt"):
            replay(original, dict(self.note, passage="Other content"))
        self.assertEqual(replay(original, dict(self.note, assessment="Reconfirmed")), [original])
        self.assertEqual(len(self.rows("evidence")), 1)

    def test_order_replay_and_editions(self):
        second = dict(self.note, title="Catalogue miroir", url="https://mirror.example.org/catalogue")
        revised = dict(self.note, edition="Catalogue révisé 2", passage="La coupole est vide depuis 2020.")
        first, mirror, edition, repeated = self.register(self.note, second, revised, self.note)
        self.assertEqual(len({first, mirror, edition}), 3)
        self.assertEqual(first, repeated)
        snapshot = self.rows("evidence")
        self.assertEqual([row["id"] for row in snapshot], [first, mirror, edition])
        first_row, mirror_row, revised_row = snapshot
        self.assertEqual(first_row["source"], self.note["title"])
        self.assertEqual(first_row["locator"], self.note["url"])
        self.assertEqual(first_row["edition"], self.note["edition"])
        self.assertEqual({row["origin"] for row in snapshot}, {self.note["origin"]})
        self.assertEqual((first_row["revision"], first_row["authenticated"]), (2, True))
        self.assertEqual(first_row["digest"], mirror_row["digest"])
        self.assertNotEqual(first_row["digest"], revised_row["digest"])
        self.assertEqual(first_row["rights"], dict(cite=True, retain=True, display=True,
                                                   translate=False, redistribute=True))
        initial = self.rows("evidence", 1)[0]
        self.assertFalse(initial["authenticated"])
        attestation = next(row for row in self.rows("evidence_access")
                           if row["type"] == "restoration" and row["evidenceId"] == first)
        self.assertEqual(attestation["reason"], self.note["assessment"])
        self.assertEqual(attestation["actor"], first_row["authenticatedByController"])
        self.assertEqual((self.profile()["revision"], self.profile(revised)["revision"]), (1, 1))
        self.assertEqual(self.register(dict(self.note, assessment="An additional checked rationale.")), [first])
        self.assertEqual(self.rows("evidence"), snapshot)
        first_blob = self.blob(self.note["passage"])
        self.assertEqual(first_blob.read_bytes(), self.note["passage"].encode("utf-8"))
        self.assertEqual(first_blob.stat().st_mode & 0o777, 0o600)
        self.assertEqual(first_blob.parent.stat().st_mode & 0o777, 0o700)
        addition = dict(self.note, passage="L'inventaire décrit également une horloge.")
        new_note, = self.register(addition)
        self.assertNotIn(new_note, (first, mirror, edition))
        self.assertEqual(self.rows("evidence")[:3], snapshot)
        self.assertEqual(self.profile()["revision"], 1)

    def test_restrictions_and_historical_profile_survive(self):
        evidence, = self.register(self.note)
        original_profile = self.profile()
        restricted_profile = self.call(
            "S02", id=self.note["title"], edition=self.note["edition"], revision=1,
            classification="identified", grants=original_profile["grants"],
            restrictions=[{"use": "model"}], reason="Model use is suspended.",
        )["profile"]
        blocked = self.call("P13", id=evidence, revision=2, operation="retain", reviewDate="2030-01-01",
                            reason="Retention suspended.")
        passage = self.blob(self.note["passage"])
        passage.unlink()
        self.assertEqual(self.register(self.note), [evidence])
        self.assertFalse(passage.exists())
        self.assertEqual(self.profile(), restricted_profile)
        row, = self.rows("evidence")
        self.assertEqual(row["restrictions"], [blocked["restrictionId"]])
        self.assertFalse(row["rights"]["retain"])
        self.assertEqual(row["revision"], 3)
        with self.assertRaisesRegex(Problem, "separate review"):
            self.register(dict(self.note, passage="A different note at the restricted locator."))
        self.assertEqual(len(self.rows("evidence")), 1)

    def test_store_restriction_prevents_custody(self):
        existing = self.call("S02", id=self.note["title"], edition=self.note["edition"], revision=0,
                             classification="identified", grants=[{"use": "store"}],
                             restrictions=[{"use": "store"}], reason="Private custody withheld.")["profile"]
        with self.assertRaisesRegex(Problem, "does not allow retention"):
            self.register(self.note)
        self.assertEqual(self.profile(), existing)
        self.assertFalse(self.blob(self.note["passage"]).exists())
        pending, = self.rows("evidence")
        self.assertFalse(pending["authenticated"])

    def test_existing_unprofiled_edition_is_not_given_new_rights(self):
        self.ledger.call(self.team["author"].key, "P10", source=self.note["title"], edition=self.note["edition"],
                         locator=self.note["url"], origin=self.note["origin"], digest="f" * 64, custody="external",
                         rights=dict(cite=True, retain=False, display=False, translate=False, redistribute=False))
        with self.assertRaisesRegex(Problem, "own source profile decision"):
            self.register(self.note)
        self.assertIsNone(self.profile())
        self.assertEqual(len(self.rows("evidence")), 1)

    def test_retry_resumes_pending_without_overwriting_custody(self):
        raw = self.note["passage"].encode("utf-8")
        passage = self.blob(self.note["passage"])
        passage.parent.mkdir(mode=0o700)
        passage.write_bytes(b"Unexpected bytes")
        with self.assertRaisesRegex(Problem, "unsafe or differs"):
            self.register(self.note)
        pending, = self.rows("evidence")
        self.assertFalse(pending["authenticated"])
        self.assertEqual(passage.read_bytes(), b"Unexpected bytes")
        passage.unlink()
        passage.write_bytes(raw)
        self.assertEqual(self.register(self.note), [pending["id"]])
        self.assertEqual(self.rows("evidence")[0]["revision"], 2)

    def test_retry_reuses_file_after_interrupted_attestation(self):
        from v1_api import handle

        def interrupt(ctx, data):
            if ctx.op == "P14":
                raise KeyboardInterrupt
            return handle(ctx, data)

        with patch("v1_api.handle", side_effect=interrupt), self.assertRaises(KeyboardInterrupt):
            self.register(self.note)
        pending, = self.rows("evidence")
        passage = self.blob(self.note["passage"])
        inode = passage.stat().st_ino
        self.assertFalse(pending["authenticated"])
        self.assertEqual(self.register(self.note), [pending["id"]])
        self.assertEqual(passage.stat().st_ino, inode)
        self.assertEqual(self.rows("evidence")[0]["revision"], 2)

    def test_concurrent_replays_share_the_same_records(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(self.register, [self.note, self.note]))
        self.assertEqual(results[0], results[1])
        self.assertEqual(len(self.rows("evidence")), 1)
        self.assertEqual(len(self.rows("evidence_access")), 2)
        self.assertEqual(self.profile()["revision"], 1)

    def test_symlink_custody_is_refused(self):
        destination = self.home / "other"
        destination.mkdir(mode=0o700)
        (self.home / "passages").symlink_to(destination, target_is_directory=True)
        with self.assertRaisesRegex(Problem, "Private passage store unavailable"):
            self.register(self.note)
        self.assertEqual(list(destination.iterdir()), [])
        self.assertFalse(self.rows("evidence")[0]["authenticated"])

    def test_batch_validation_precedes_mutations(self):
        invalid_urls = ("http://example.org/", "https://user@example.org/", "https://localhost/",
                        "https://catalogue.lan/", "https://127.0.0.1/", "https://0x7f000001/",
                        "https://127.0.0.0x1/", "https://[::1]/", "https://[2606:4700::1111]extra/",
                        "https://[fc00::1]/", "https://[fec0::1]/", "https://example.org:8443/", "https://example.org:/",
                        " https://example.org/", "https://example.org/\n", "https://example.org/%0a",
                        "https://example.org/%a", "https://example.org\\@another.org/")
        invalid = [dict(self.note, url=url) for url in invalid_urls]
        invalid += [dict(self.note, permitted=1), dict(self.note, permitted=False), dict(self.note, extra=True),
                    dict(self.note, origin="not a stable id"), dict(self.note, assessment=" "),
                    dict(self.note, passage="é" * 32769), dict(self.note, edition="\ud800")]
        for case, note in enumerate(invalid):
            with self.subTest(case=case):
                with self.assertRaises(Problem) as failure:
                    self.register(self.note, note)
                self.assertEqual(failure.exception.status, 400)
        self.assertEqual(self.rows("evidence"), [])
        self.assertIsNone(self.profile())
        self.assertFalse((self.home / "passages").exists())

    def test_grants_and_independence_precede_mutations(self):
        with self.assertRaises(Problem) as denied:
            register(self.home, self.team, self.admin, [self.note], domain="other")
        self.assertEqual(denied.exception.status, 403)
        with self.assertRaisesRegex(Problem, "independent"):
            register(self.home, {"author": self.founder}, self.founder, [self.note])
        self.assertEqual(self.rows("evidence"), [])
        self.assertIsNone(self.profile())

    @patch.dict(os.environ, {"OS_READER_MODE": "public"})
    def test_campaign_w07_reads_only_verified_notes(self):
        evidence, = self.register(self.note)
        self.team["reviewer"] = self.account("reviewer", REQUIRED["reviewer"] | {"P11"})
        self.team["validator"] = self.account("validator", REQUIRED["validator"])
        self.team["worker"] = self.account("worker", REQUIRED["worker"], kind="service",
                                           controller=self.team["author"]("O01", {})["id"])
        revisions = {}
        for role in ("author", "reviewer", "validator"):
            check = self.call("G02", id=role)
            approval = self.call("G03", id=role, revision=check["revision"],
                                 comparisonDigest=check["comparisonDigest"], reason="Offline test guide")
            revisions[role] = approval["role"]["revision"]
        self.call("O11", id="approved", revision=0, reason="Offline source policy",
                  rules=[dict(id="acquire", match={"kind": "acquisition"}, outcome="allow")])
        now = int(time.time())
        window = dict(id="test-day", **{"class": "daily"}, startsAt=now-60, endsAt=now+7200,
                      observedAt=now, refreshAt=now+600, protected=10, remaining=40)
        self.call("A25", provider="codex", domains=["general"], unit="requests",
                  required=["daily"], windows=[window])
        claims = [dict(id="need", text="Inspect the note", evidence=[evidence])]
        author = self.team["author"].key
        submitted = self.ledger.call(author, "A01", topic="Observatoire fictif", scope="One inventory",
                                     sources=[evidence], claims=claims, provider="codex", sourcePolicy="approved",
                                     roleRevisions=revisions, execution="codex", recurrence="once", timeZone="UTC",
                                     deadline=now+3600, limits={"budget": 3, "perRun": 3})
        plan = self.ledger.decide(self.team["reviewer"].key, dict(revision=1, reviewId=submitted["review"]["id"]),
                                  "plan", submitted["plan"]["id"], claims)["subject"]
        job = self.ledger.call(author, "A08", planId=plan["id"], revision=plan["revision"],
                               windowStart=now, windowEnd=now+300, amount=3, expiresAt=now+180)["job"]
        reader = EditorialRun(self.team, plan, job["id"], "general")
        reader.mandate()
        reader.claim()
        passage, = reader.sources_for_use()
        self.assertEqual(passage["text"], self.note["passage"])
        self.assertEqual((passage["evidenceId"], passage["edition"], passage["revision"]),
                         (evidence, self.note["edition"], 2))
        profile = self.profile()
        self.call("S02", id=self.note["title"], edition=self.note["edition"], revision=profile["revision"],
                  classification="identified", grants=profile["grants"],
                  restrictions=[{"use": "model"}], reason="Withhold model use.")
        with self.assertRaisesRegex(Problem, "Edition use unavailable"):
            reader.sources_for_use()


if __name__ == "__main__":
    unittest.main()

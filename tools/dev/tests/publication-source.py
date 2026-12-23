"""Verify the offline handoff against synthetic editorial effects and public history."""
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import shutil
import sqlite3
import subprocess
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
S = runpy.run_path(str(HERE.parent / "publication-source.py"))
EXPORT = S["H"]["export"]
Handoff = S["Handoff"]
C = S["C"]
SYNC = runpy.run_path(str(HERE.parent / "publication-sync.py"))
ORIGINS = runpy.run_path(str(ROOT / "app/tests/v1-origins.py"))


class InstalledAddition(unittest.TestCase):
    source = "synthetic-producer"

    def test_installed_enrichment_archives_previous_markdown_and_survives_upgrade(self):
        fixture = runpy.run_path(str(ROOT / "app/tests/v1-campaign.py"))["Campaign"]()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.path = fixture.root / "handoff.json"
        identity = "article-f1fa96925deee379f7343acd"
        fixture.commission_revision(identity, "Lac Michigan")
        result = fixture.tick(fixture.supplement)
        self.assertEqual(result["status"], "published", result)
        fingerprint = EXPORT(fixture.home, [identity], self.source, self.path)
        handoff = Handoff(self.path, fingerprint, self.source)
        projection = PublicationSource.confirm(self, handoff, dict(id=identity, revision=2))
        instance = SYNC["Instance"](fixture.home)
        with instance.reserve():
            self.assertEqual(instance.events(), handoff.events())
            self.assertEqual(instance.projection()["catalog"], projection["catalog"])
        files, entries = C["DELIVERY"]["load_inventory"](ROOT / "app/catalogue")[1:]
        filename, prior = entries[identity]
        after = projection["catalog"][identity]
        sources = prior["article"]["sources"]
        self.assertEqual(after["sources"][:len(sources)], sources)
        self.assertEqual(C["DELIVERY"]["encode"](projection["catalogVersions"][identity]),
                         C["DELIVERY"]["encode"]([*prior["versions"], prior["article"]]))
        scope = {identity:dict(action="upsert", expected=sha256(files[filename]).hexdigest())}
        diff = C["PROJECTION"]["project"](ROOT, projection, scope, {}, {})
        path = "knowledges/" + C["PROJECTION"]["KNOWLEDGE"]["dossier"](identity, 4)
        self.assertIn(b"Instrumentation", diff[path + "/README.md"])
        self.assertNotIn(b"Instrumentation", diff[path + "/revisions/1/README.md"])
        self.assertTrue(all(k.startswith(("knowledges/", "app/catalogue/")) for k in diff))

        # Reinstall the exact packet without mutating this checkout or the original fixture.
        app = fixture.root / "app"
        shutil.copytree(ROOT / "app", app)
        for key, body in diff.items():
            if key.startswith("app/catalogue/"):
                path = fixture.root / key
                path.parent.mkdir(parents=True, exist_ok=True)
                if body is None:
                    path.unlink()
                else:
                    path.write_bytes(body)
        reread = fixture.root / "replay.json"
        subprocess.run([sys.executable, "-IB", "-c",
                        "import runpy,sys; runpy.run_path('bin/publication-handoff.py')['export']"
                        "(sys.argv[1],[sys.argv[2]],'replay',sys.argv[3])",
                        fixture.home, identity, reread], cwd=app, check=True, timeout=30)
        self.assertEqual(json.loads(reread.read_bytes())["projection"], projection)


class PublicationSource(unittest.TestCase):
    source = "synthetic-producer"

    def setUp(self):
        self.os = ORIGINS["OriginsTests"]()
        self.addCleanup(self.os.doCleanups)
        self.os.setUp()
        self.path = self.os.root / "handoff.json"

    def publish(self, title="Fictional Lantern", **fields):
        draft = self.os.call(self.os.curator, "P03", title=title, statement="Recorded.",
                             locale="en", claims=[dict(id="lamp", text="First entry.",
                                                       evidence=[self.os.evidence])], **fields)
        return self.os.publish(draft)

    def handoff(self, article, path=None):
        path = path or self.path
        sha = EXPORT(self.os.home, [article["id"]], self.source, path)
        self.assertEqual(sha, sha256(path.read_bytes()).hexdigest())
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        return Handoff(path, sha, self.source)

    def confirm(self, handoff, article, *, withdrawn=False):
        with handoff.reserve():
            event, = handoff.events()
            self.assertEqual(event["article"], article)
            self.assertIs(event["withdrawn"], withdrawn)
            self.assertFalse(handoff.lock.in_transaction)
            handoff.guard_promotion()
            self.assertTrue(handoff.lock.in_transaction)
            identity = article["id"]
            snapshot = handoff.projection()
            permit = dict(action="withdraw" if withdrawn else "upsert", expected=None,
                          revision=article["revision"], decision=event["decisionId"],
                          digest=C["revision_digest"](snapshot, identity), group=None, omittedRevisions=[])
            self.assertEqual(C["authorized"]({identity: permit}, handoff.projection, handoff.decision),
                             snapshot)
        self.assertFalse(handoff.lock.in_transaction)
        return snapshot

    def test_scoped_projection_and_minimal_decision(self):
        proposal = self.publish()
        other = self.publish(title="Other synthetic subject")
        selected = self.os.signal_of(proposal)
        unrelated = self.os.signal_of(other)
        handoff = self.handoff(selected["article"])
        snapshot = self.confirm(handoff, selected["article"])
        identity = selected["article"]["id"]
        self.assertEqual(handoff.home, self.path.absolute())
        self.assertEqual(snapshot["localArticleIds"], [identity])
        self.assertEqual(list(snapshot["catalog"]), [identity])
        self.assertEqual(list(snapshot["catalogVersions"]), [identity])
        self.assertFalse(snapshot["catalog"][identity]["policy"]["export"])
        self.assertEqual(snapshot["catalog"][identity]["sources"][0]["title"],
                         "Synthetic register · Synthetic edition 1")
        contents = self.path.read_text()
        self.assertNotIn(unrelated["article"]["id"], contents)
        self.assertNotIn(unrelated["decisionId"], contents)
        for secret in (self.os.evidence, proposal["id"], other["id"], str(self.os.home),
                       "Other synthetic subject", "Independent fixture assessment",
                       "Decide synthetic subject", "curator", "validator", "reviewer", "a" * 64):
            self.assertNotIn(secret, contents)
        detail = handoff.decision(selected["decisionId"])
        self.assertEqual(detail.keys(), {
            "article", "producedCurrentArticle", "appliedRevision", "currentSubjectRevision",
            "controllingDecisionId", "effectiveDecisionId", "decision", "effects",
        })
        self.assertEqual(detail["decision"].keys(), {"id", "kind", "status", "outcome", "appliedRevision"})
        self.assertTrue(all(effect.keys() == {"target", "status"} for effect in detail["effects"]))
        with self.assertRaisesRegex(ValueError, "outside"):
            handoff.decision(unrelated["decisionId"])
        snapshot["catalog"].clear()
        self.assertIn(identity, handoff.projection()["catalog"])

    def test_correction_withdrawal_and_restored_public_history(self):
        first = self.os.signal_of(self.publish())["article"]
        second = self.os.signal_of(self.publish(title="Corrected title", type="correction", base=first))["article"]
        corrected = self.confirm(self.handoff(second), second)
        key = first["id"]
        self.assertEqual([row["revision"] for row in corrected["catalogVersions"][key]], [1])
        draft = self.publish(type="withdrawal", target=second)
        third = self.os.signal_of(draft, withdrawn=True)["article"]
        hidden = self.confirm(self.handoff(third, self.os.root / "withdrawal.json"), third, withdrawn=True)
        self.assertEqual(hidden, dict(catalog={}, catalogVersions={}, history=[], localArticleIds=[key],
                                      legacyOverlays={}, reservedPaths={}))
        fourth = self.os.signal_of(self.publish(type="correction", base=third))["article"]
        restored = self.confirm(self.handoff(fourth, self.os.root / "restored.json"), fourth)
        self.assertEqual([event["revision"] for event in restored["history"]], [1, 2, 4])
        self.assertEqual(corrected["history"], restored["history"][:2])

    def test_synchronizer_selects_batch_from_handoff(self):
        first = self.os.signal_of(self.publish())["article"]
        second = self.os.signal_of(self.publish(title="Other lamp"))["article"]
        identities = [first["id"], second["id"]]
        initial = SYNC["Instance"](self.os.home).projection()
        delivery = SYNC["D"]
        history = delivery["projection"](initial)
        entries = {key: (key + ".json", delivery["projected_entry"](initial, history, key))
                   for key in identities}
        files = {name: delivery["encode"](entry) for name, entry in entries.values()}
        changed = self.os.signal_of(self.publish(title="Corrected lamp", type="correction", base=first))
        digest = EXPORT(self.os.home, identities, self.source, self.path)
        handoff = Handoff(self.path, digest, self.source)
        state = dict(scope=dict(subjects=identities, group="catalogue/non-classe"), head="", latest={})
        with patch.dict(delivery, load_inventory=lambda _: (None, files, entries)), handoff.reserve():
            result = SYNC["select"](self.os.root, handoff, state)
        key = first["id"]
        self.assertEqual(list(result["permits"]), [key])
        self.assertEqual(result["permits"][key]["decision"], changed["decisionId"])
        self.assertEqual(result["permits"][key]["revision"], 2)

    def test_cli_with_only_application_scripts(self):
        event = self.os.signal_of(self.publish())
        bin_only = self.os.root / "app/bin"
        shutil.copytree(ROOT / "app/bin", bin_only)
        result = subprocess.run(
            [sys.executable, "-IB", str(bin_only / "publication-handoff.py"),
             "--home", str(self.os.home), "--source", self.source, "--subject", event["article"]["id"],
             "--destination", str(self.path)],
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.confirm(Handoff(self.path, result.stdout.strip(), self.source), event["article"])

    def test_unknown_scope_and_incomplete_effect_create_no_file(self):
        event = self.os.signal_of(self.publish())
        key = event["article"]["id"]
        for subjects in ([], [key, key], [key, "article-" + "0" * 24]):
            with self.subTest(subjects=subjects), self.assertRaises(ValueError):
                EXPORT(self.os.home, subjects, self.source, self.path)
            self.assertFalse(self.path.exists())
        core = S["H"]
        with closing(core["connect"](self.os.home)) as db:
            ctx = core["Context"](db, self.os.home, {"id": "fixture"}, "D13")
            decision = ctx.get("decision", event["decisionId"])
            effect = ctx.get("notice", decision["effectIds"][-1])
            ctx.save("notice", effect["id"], dict(effect, status="queued"), effect["revision"])
        with self.assertRaisesRegex(ValueError, "publication signal"):
            EXPORT(self.os.home, [key], self.source, self.path)
        self.assertFalse(self.path.exists())

    def test_concurrent_commit_rejects_mixed_snapshot(self):
        article = self.os.signal_of(self.publish())["article"]
        database = self.os.home / "application.sqlite"
        with closing(sqlite3.connect(database)) as writer:
            writer.execute("PRAGMA journal_mode=WAL")
            original = S["H"]["snapshot"]

            def changed(home):
                data = original(home)
                self.publish(title="Concurrent fixture")
                return data

            with patch.dict(EXPORT.__globals__, snapshot=changed):
                with self.assertRaisesRegex(ValueError, "Instance changed"):
                    EXPORT(self.os.home, [article["id"]], self.source, self.path)
        self.assertFalse(self.path.exists())

    def test_loss_of_public_rights_is_not_a_withdrawal(self):
        article = self.os.signal_of(self.publish())["article"]
        core = S["H"]
        with closing(core["connect"](self.os.home)) as db:
            ctx = core["Context"](db, self.os.home, {"id": "fixture"}, "P14")
            evidence = ctx.get("evidence", self.os.evidence)
            ctx.save("evidence", evidence["id"], dict(evidence, rights=dict(evidence["rights"], display=False)),
                     evidence["revision"])
        with self.assertRaisesRegex(ValueError, "publication signal"):
            EXPORT(self.os.home, [article["id"]], self.source, self.path)
        self.assertFalse(self.path.exists())

    def test_public_lead_without_sections_needs_editorial_completion(self):
        draft = self.os.call(self.os.curator, "P03", title="Lead only", statement="Intro.",
                             locale="en", sources=[self.os.evidence])
        article = self.os.signal_of(self.os.publish(draft))["article"]
        with self.assertRaisesRegex(ValueError, "supported sections"):
            EXPORT(self.os.home, [article["id"]], self.source, self.path)
        self.assertFalse(self.path.exists())

    def test_independent_receipt_and_private_file_required(self):
        event = self.os.signal_of(self.publish())
        self.handoff(event["article"])
        raw = self.path.read_bytes()
        digest = sha256(raw).hexdigest()
        with self.assertRaisesRegex(ValueError, "mismatch"):
            Handoff(self.path, "0" * 64, self.source)
        with self.assertRaisesRegex(ValueError, "independent SHA-256"):
            Handoff(self.path, "", self.source)
        with self.assertRaisesRegex(ValueError, "source"):
            Handoff(self.path, digest, "wrong-producer")
        with self.assertRaises(FileExistsError):
            EXPORT(self.os.home, [event["article"]["id"]], self.source, self.path)
        self.assertEqual(self.path.read_bytes(), raw)
        self.path.chmod(0o644)
        with self.assertRaisesRegex(ValueError, "owner-only"):
            Handoff(self.path, digest, self.source)
        self.path.chmod(0o600)
        alias = self.os.root / "alias"
        alias.symlink_to(self.path)
        with self.assertRaises(ValueError):
            Handoff(alias, digest, self.source)
        alias.unlink()
        os.link(self.path, alias)
        with self.assertRaisesRegex(ValueError, "owner-only"):
            Handoff(self.path, digest, self.source)

    def test_each_use_rejects_tampering_and_expiration(self):
        event = self.os.signal_of(self.publish())
        handoff = self.handoff(event["article"])
        methods = (lambda: self.enterContext(handoff.reserve()), handoff.events, handoff.projection,
                   lambda: handoff.decision(event["decisionId"]), handoff.guard_promotion)
        raw = self.path.read_bytes()
        self.path.write_bytes(raw + b" ")
        for method in methods:
            with self.assertRaisesRegex(ValueError, "mismatch"):
                method()
        self.path.write_bytes(raw)
        expiry = json.loads(raw)["expiresAt"]
        with patch.object(S["time"], "time", return_value=expiry):
            for method in methods:
                with self.assertRaisesRegex(ValueError, "expired"):
                    method()
        self.assertFalse(handoff.lock.in_transaction)

    def test_refuses_excess_decision_fields_scope_and_validity(self):
        event = self.os.signal_of(self.publish())
        self.handoff(event["article"])
        original = self.path.read_bytes()
        for field in ("decision", "scope", "validity"):
            payload = json.loads(original)
            if field == "decision":
                payload["decisions"][event["decisionId"]]["assessment"] = "Private rationale"
            elif field == "scope":
                payload["projection"]["localArticleIds"].append("article-" + "0" * 24)
            else:
                payload["expiresAt"] += 1
            raw = json.dumps(payload).encode()
            self.path.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, field):
                Handoff(self.path, sha256(raw).hexdigest(), self.source)


if __name__ == "__main__":
    unittest.main()

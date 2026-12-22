"""Offline regression tests for O22–O26. Pass an existing private work directory."""
import argparse
from contextlib import closing
import fcntl
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import warnings
import wave
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
from requests_store import RequestStore
from v1_core import Context, Problem, canonical, connect
from v1_maintenance import APPLICATION, LEGACY, REQUESTS, file_digest, handle, legacy_bytes, legacy_state


class MaintenanceTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(dir=self.work_dir)
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve()
        self.home = self.root / "source"
        self.home.mkdir(mode=0o700)
        self.db = connect(self.home)
        self.addCleanup(self.db.close)
        self.operator = {"id": "local", "kind": "operator"}

    def call(self, operation, data=None, actor=None, domain="general"):
        ctx = Context(self.db, self.home, self.operator if actor is None else actor, operation, domain)
        return handle(ctx, data or {})

    def rejected(self, status, operation, data=None, **options):
        with self.assertRaises(Problem) as failure:
            self.call(operation, data, **options)
        self.assertEqual(failure.exception.status, status, str(failure.exception))
        self.assertFalse(self.db.in_transaction)
        self.assertEqual([row[1] for row in self.db.execute("PRAGMA database_list")], ["main"])

    def install(self):
        return self.call("O23", {"action": "install"})

    def fixture(self):
        self.install()
        store = RequestStore(self.home)
        owner = canonical(["general", "reader"])
        store.create(owner, "need-1", {"text": "Private question"})
        dimensions = dict(identity="subject", predicate="date", qualifiers={}, language=None,
                          period=None, intendedUse=None, accessScope="general")
        store.qualify("reviewer", owner, "need-1", 1, "assessment", {
            "reason": "Synthetic", "guideRevision": "guide-1",
            "parts": [
                {"id": "answer", "disposition": "answered",
                 "answer": {"revision": "1", "reference": "held", "text": "Private answer"}},
                {"id": "gap", "disposition": "gap", "target": dimensions},
            ],
        })
        ctx = Context(self.db, self.home, {"id": "reader"}, "A19", now=1)
        ctx.save("request", "need-1", {"principal": owner, "status": "partially-satisfied"})
        ctx.save("request", "need-1", {"principal": owner, "status": "partially-satisfied"}, 1)
        self.db.execute("INSERT INTO sessions VALUES('test-session','reader','test-fingerprint',42)")
        self.db.execute("INSERT INTO receipts VALUES('reader','test-token','test-binding','private reply')")
        self.db.execute("INSERT INTO audit VALUES(20,1,'reader','A19','general','need-1',200,1)")
        legacy = {"version": 4, "catalog": {"held": {"published": True}},
                  "restricted": {"source": True}, "receipts": {"a": "test-legacy-reply"},
                  "admissionPreviews": {"a": {"token": "test-preview"}},
                  "researchConfig": {"settings": "test-config"}}
        (self.home / "data/state.json").write_bytes(legacy_bytes(legacy))
        (self.home / "keys").mkdir(mode=0o700)
        (self.home / "keys/founder.key").write_text("test-founder-key")
        return legacy

    def archive(self):
        archive = self.root / "backup.zip"
        receipt = self.call("O24", {"scope": "instance", "destination": str(archive)})
        return archive, receipt

    def test_install_verify_and_guard(self):
        self.rejected(409, "O23")
        self.rejected(403, "O23", actor={"id": "founder", "kind": "human", "founder": True})
        self.rejected(403, "O23", domain="other")
        self.db.execute("BEGIN")
        with self.assertRaises(Problem) as failure:
            self.call("O23")
        self.assertEqual(failure.exception.status, 503)
        self.db.rollback()
        result = self.install()
        self.assertIsInstance(result["inventory"], dict)
        self.assertEqual(self.install(), result)
        self.db.execute("INSERT INTO audit VALUES(1,1,'local','O23','general','',200,1)")
        self.assertEqual(self.call("O23", {"revision": result["revision"]})["revision"], result["revision"])
        evidence = self.home / "evidence"
        evidence.write_bytes(b"synthetic evidence")
        with evidence.open("rb") as stream:
            proof = file_digest(stream)
        self.assertEqual(self.call("O23", {"evidence": {"evidence": proof}})["evidenceChecked"], 1)
        self.rejected(409, "O23", {"evidence": {"absent": proof}})
        self.rejected(403, "O24", {"scope": "instance", "destination": str(self.home / "self.zip")},
                      domain="other")
        self.rejected(400, "O24", {"scope": "instance", "destination": str(self.home / "self.zip")})

    def test_migration_and_interruption(self):
        self.install()
        path = self.home / "requests" / REQUESTS
        with closing(sqlite3.connect(path, isolation_level=None)) as request_db:
            request_db.execute("PRAGMA user_version=0")
            self.db.execute("PRAGMA user_version=0")
            path = self.home / "data/state.json"
            path.write_bytes(b"corrupt")
            self.rejected(409, "O23", {"action": "migrate"})
            self.assertEqual(self.db.execute("PRAGMA user_version").fetchone()[0], 0)
            self.assertEqual(request_db.execute("PRAGMA user_version").fetchone()[0], 0)
            path.write_bytes(legacy_bytes([]))
            self.call("O23", {"action": "migrate"})
            self.assertEqual(self.db.execute("PRAGMA user_version").fetchone()[0], 1)
            self.assertEqual(request_db.execute("PRAGMA user_version").fetchone()[0], 1)
            request_db.execute("PRAGMA user_version=2")
            self.rejected(409, "O23", {"action": "migrate"})
            self.assertEqual(request_db.execute("PRAGMA user_version").fetchone()[0], 2)

    def test_rebuild_parity_and_failed_rebuild_rolls_back(self):
        self.fixture()
        snapshot = self.call("O23")["revision"]
        self.db.execute("DROP INDEX queue")
        self.rejected(409, "O22", {"snapshot": "0" * 64})
        self.assertIsNone(self.db.execute("SELECT 1 FROM sqlite_schema WHERE name='queue'").fetchone())
        result = self.call("O22", {"snapshot": snapshot})
        self.assertEqual(result["snapshot"], snapshot)
        self.assertTrue(result["parity"])
        self.assertIn("application.queue", result["rebuilt"])
        self.assertIn("requests.request_events", result["rebuilt"])
        self.db.execute("DELETE FROM history WHERE revision=1")
        self.db.execute("DROP INDEX queue")
        self.rejected(409, "O22")
        self.assertIsNone(self.db.execute("SELECT 1 FROM sqlite_schema WHERE name='queue'").fetchone())

    def test_backup_verify_and_restore_isolation(self):
        legacy = self.fixture()
        archive, receipt = self.archive()
        self.assertEqual(archive.stat().st_mode & 0o777, 0o600)
        self.rejected(409, "O24", {"scope": "instance", "destination": str(archive)})
        verify = {"backup": str(archive), "sha256": receipt["sha256"]}
        self.assertTrue(self.call("O25", verify)["verified"])
        self.rejected(409, "O25", dict(verify, sha256="0" * 64))
        self.rejected(409, "O25", dict(verify, inventory={}))
        before = archive.read_bytes()
        for secret in (b"test-founder-key", b"test-session", b"test-fingerprint",
                       b"test-token", b"test-preview", b"test-legacy-reply", b"test-config"):
            self.assertNotIn(secret, before)
        # Simulate later removal. A prior public flag and private answer stay quarantined.
        legacy["catalog"]["held"]["published"] = False
        (self.home / "data/state.json").write_bytes(legacy_bytes(legacy))
        target = self.root / "quarantine"
        data = dict(verify, target=str(target), restricted=True, mode="rollback", authority="TEST-1")
        self.rejected(409, "O26", dict(data, schemas={APPLICATION: 2, REQUESTS: 1, LEGACY: 1}))
        self.rejected(400, "O26", data)
        data["schemas"] = {APPLICATION: 1, REQUESTS: 1, LEGACY: 1}
        self.rejected(400, "O26", dict(data, restricted=False))
        self.assertFalse(target.exists())
        restored = self.call("O26", data)
        self.assertEqual(restored["status"], "restricted")
        self.assertEqual(restored["mode"], "rollback")
        self.assertEqual(target.stat().st_mode & 0o777, 0o700)
        self.assertEqual({path.name for path in target.iterdir()},
                         {"RECONCILIATION.json", *(name + ".snapshot" for name in (APPLICATION, REQUESTS, LEGACY))})
        self.assertTrue(legacy_state((target / (LEGACY + ".snapshot")).read_bytes())["catalog"]["held"]["published"])
        self.assertFalse(legacy_state((self.home / "data/state.json").read_bytes())["catalog"]["held"]["published"])
        with closing(sqlite3.connect(target / (APPLICATION + ".snapshot"))) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM sessions").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT count(*) FROM receipts").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT count(*) FROM audit").fetchone()[0], 1)
        self.rejected(409, "O26", data)

    def test_corruption_unknown_kind_and_busy_legacy(self):
        self.fixture()
        archive, _ = self.archive()
        tampered = self.root / "changed.zip"
        with ZipFile(archive) as source, ZipFile(tampered, "w") as changed:
            for name in source.namelist():
                changed.writestr(name, source.read(name) + (b"?" if name == LEGACY else b""))
        with tampered.open("rb") as stream:
            sha = file_digest(stream)
        self.rejected(409, "O25", {"backup": str(tampered), "sha256": sha})
        ctx = Context(self.db, self.home, {"id": "founder"}, "O02", now=1)
        ctx.save("unknown-account-kind", "principal", {"credential": "unreviewed"})
        destination = self.root / "blocked.zip"
        self.rejected(409, "O24", {"scope": "instance", "destination": str(destination)})
        self.assertFalse(destination.exists())
        fd = os.open(self.home / "data", os.O_DIRECTORY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.rejected(409, "O23")
        finally:
            os.close(fd)

    def test_store_files_require_private_single_links(self):
        self.install()
        requests = self.home / "requests" / REQUESTS
        hardlink = self.root / "other-request-store"
        os.link(requests, hardlink)
        self.rejected(403, "O23")
        hardlink.unlink()
        self.assertEqual(self.call("O23")["action"], "verify")

    def media_fixture(self, *, broken_pin=False):
        self.fixture()
        media = self.home / "media"
        media.mkdir(mode=0o700)
        ctx = Context(self.db, self.home, {"id": "editor"}, "C05", now=1)
        objects = {}
        custody = []
        for revision, tone in enumerate((b"\x80", b"\x90"), start=1):
            stream = BytesIO()
            with wave.open(stream, "wb") as audio:
                audio.setparams((1, 1, 8000, 0, "NONE", "not compressed"))
                audio.writeframes(tone * 80)
            raw = stream.getvalue()
            sha = hashlib.sha256(raw).hexdigest()
            (media / sha).write_bytes(raw)
            objects[sha] = raw
            metadata = dict(sha256=sha, size=len(raw), mime="audio/wav", dimensions={"duration_ms": 10},
                            evidence={"id": "proof", "revision": 1}, license="Synthetic")
            source = ctx.save("composition_media_source", "audio", dict(metadata, status="authorized"),
                              revision - 1)
            custody.append(source)
            rendition = dict(metadata, source={"id": "audio", "revision": revision}, derivedFrom=None)
            ctx.save("media_edition", "asset", {"renditions": {"original": rendition}}, revision - 1)
        source = custody[-1]
        ctx.save("composition_media_source", "audio", dict(source, status="restricted"), 2)
        figure = {"key": "sound", "kind": "figure", "source": {"asset_id": "asset"},
                  "select": {"rendition": "original"}}
        pin = {"assetId": "asset", "revision": 9 if broken_pin else 1, "rendition": "original",
               "sha256": custody[0]["sha256"], "evidence": custody[0]["evidence"]}
        ctx.save("proposal", "composition", {"composition": {"document": {"body": [figure]},
                                                              "media": {"sound": pin}}})
        (media / ("0" * 64)).write_bytes(b"Unregistered synthetic file")
        archive, receipt = self.archive()
        preview = self.root / "preview"
        self.call("O26", {"backup": str(archive), "sha256": receipt["sha256"], "target": str(preview),
                          "restricted": True, "authority": "synthetic-recovery"})
        self.media_args = ["--backup", str(archive), "--backup-sha256", receipt["sha256"],
                           "--preview", str(preview)]
        return media, objects, preview

    def media_call(self, action, target, *options, succeeds=True):
        script = Path(__file__).resolve().parents[1] / "bin/media-backup.py"
        result = subprocess.run([sys.executable, "-B", str(script), action, *self.media_args,
                                 "--target", str(target), *map(str, options)],
                                capture_output=True, text=True, check=False, timeout=15)
        self.assertEqual(result.returncode, 0 if succeeds else 1, result.stderr)
        if succeeds:
            return json.loads(result.stdout)
        self.assertIn("Media recovery failed:", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_media_companion_round_trip_and_refusals(self):
        media, objects, preview = self.media_fixture()
        package = self.root / "media.zip"
        target = self.root / "restored-objects"
        source = ("--source", self.home)
        sha, raw = next(iter(objects.items()))
        path = media / sha
        path.unlink()
        for substitute in ("missing", "altered", "directory", "fifo", "symlink", "hardlink", "open-mode"):
            with self.subTest(substitute=substitute):
                if substitute == "altered":
                    path.write_bytes(b"?" + raw[1:])
                elif substitute == "directory":
                    path.mkdir(mode=0o700)
                elif substitute == "fifo":
                    os.mkfifo(path, 0o600)
                elif substitute == "symlink":
                    path.symlink_to(self.home / "keys/founder.key")
                elif substitute == "hardlink":
                    os.link(self.home / "keys/founder.key", path)
                elif substitute == "open-mode":
                    path.write_bytes(raw)
                    path.chmod(0o644)
                self.media_call("create", package, *source, succeeds=False)
                self.assertFalse(package.exists())
                if substitute == "directory":
                    path.rmdir()
                elif substitute != "missing":
                    path.unlink()
        path.write_bytes(raw)
        before = {item.name: item.read_bytes() for item in preview.iterdir()}
        created = self.media_call("create", package, *source)
        self.assertEqual(created["objects"], 2)
        self.assertEqual(package.stat().st_mode & 0o777, 0o600)
        original = package.read_bytes()
        self.media_call("create", package, *source, succeeds=False)
        self.assertEqual(package.read_bytes(), original)
        retry = self.root / "media-retry.zip"
        self.assertEqual(self.media_call("create", retry, *source), created)
        self.assertEqual(retry.read_bytes(), original)
        self.assertEqual({key: (media / key).read_bytes() for key in objects}, objects)
        restore = ("--media-backup", package, "--media-sha256", created["sha256"])
        for key in objects:
            (media / key).unlink()
        media.rename(self.root / "detached-media")
        receipt = preview / "RECONCILIATION.json"
        altered = dict(json.loads(before[receipt.name]), authority="different-authority")
        receipt.write_bytes(canonical(altered).encode() + b"\n")
        self.media_call("restore", target, *restore, succeeds=False)
        receipt.write_bytes(before[receipt.name])
        self.assertFalse(target.exists())
        self.media_call("restore", target, "--media-backup", package, "--media-sha256", "0" * 64,
                        succeeds=False)
        snapshot = preview / (APPLICATION + ".snapshot")
        snapshot.write_bytes(before[snapshot.name] + b"?")
        self.media_call("restore", target, *restore, succeeds=False)
        snapshot.write_bytes(before[snapshot.name])
        for defect in ("loss", "corruption", "collision", "traversal", "non-file", "inventory"):
            with self.subTest(defect=defect):
                changed_path = self.root / (defect + ".zip")
                with ZipFile(package) as valid, ZipFile(changed_path, "w") as changed:
                    for member in valid.infolist():
                        data = valid.read(member)
                        if defect == "inventory" and member.filename == "media-inventory.json":
                            data = data.replace(b'"bytes":124', b'"bytes":125')
                        if member.filename == "objects/" + sha:
                            if defect == "loss":
                                continue
                            if defect == "corruption":
                                data = b"?" + data[1:]
                            if defect == "collision":
                                with warnings.catch_warnings():
                                    warnings.simplefilter("ignore", UserWarning)
                                    changed.writestr(member, data)
                                    changed.writestr(member, data)
                                continue
                            if defect == "traversal":
                                member.filename = "../unexpected"
                            if defect == "non-file":
                                member.external_attr = 0o120777 << 16
                        changed.writestr(member, data)
                changed_sha = hashlib.sha256(changed_path.read_bytes()).hexdigest()
                self.media_call("restore", target, "--media-backup", changed_path,
                                "--media-sha256", changed_sha, succeeds=False)
                self.assertFalse(target.exists())

        restored = self.media_call("restore", target, *restore)
        self.assertEqual(restored["status"], "restricted")
        self.assertEqual({item.name for item in target.iterdir()}, {"objects", "media-inventory.json"})
        self.assertEqual({item.name: item.read_bytes() for item in (target / "objects").iterdir()}, objects)
        for path in [target, *target.rglob("*")]:
            self.assertEqual(path.stat().st_mode & 0o777, 0o700 if path.is_dir() else 0o600)
        inventory = json.loads((target / "media-inventory.json").read_bytes())
        self.assertEqual(inventory["restoreReceiptSha256"], hashlib.sha256(before[receipt.name]).hexdigest())
        self.assertEqual(inventory["backupSha256"], restored["backupSha256"])
        self.assertEqual({key: len(entry["sources"]) for key, entry in inventory["objects"].items()},
                         {sha: 1, next(key for key in objects if key != sha): 2})
        self.assertEqual({item.name: item.read_bytes() for item in preview.iterdir()}, before)
        self.media_call("restore", target, *restore, succeeds=False)

    def test_media_companion_rejects_missing_pinned_edition(self):
        self.media_fixture(broken_pin=True)
        package = self.root / "media.zip"
        self.media_call("create", package, "--source", self.home, succeeds=False)
        self.assertFalse(package.exists())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work-dir", required=True, type=Path)
    opt = parser.parse_args()
    MaintenanceTest.work_dir = opt.work_dir
    os.umask(0o077)
    unittest.main(argv=[sys.argv[0]], verbosity=2)

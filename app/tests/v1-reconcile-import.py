"""Verify A29 checkpoint continuity through synthetic instance archives."""

import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
from requests_store import RequestStore
from v1_accounts import authorize, handle as accounts
from v1_core import Context, Problem, connect, digest
from v1_intake import handle as intake
from v1_maintenance import REQUESTS, handle as maintenance
from v1_reconcile import FOUNDER, reconcile


class ImportRecoveryTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(dir=self.work_dir)
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve()
        self.home = self.root / "source"
        self.home.mkdir(mode=0o700)
        self.db = connect(self.home)
        self.addCleanup(self.db.close)
        self.maintenance("O23", {"action": "install"})

    def maintenance(self, operation, data):
        return maintenance(Context(self.db, self.home, {"id": "local", "kind": "operator"}, operation), data)

    def archive(self, name):
        path = str(self.root / (name + ".zip"))
        receipt = self.maintenance("O24", {"scope": "instance", "destination": path})
        return {"backup": path, "sha256": receipt["sha256"]}

    def page(self, cursor, following, identities, *, actor=FOUNDER, domain="general", revision=1):
        items = [{
            "key": identity,
            "target": dict(identity=identity, predicate="date", qualifiers={}, language=None,
                           period=None, intendedUse=None),
        } for identity in identities]
        with closing(connect(self.home)) as db:
            db.execute("BEGIN IMMEDIATE")
            ctx = Context(db, self.home, actor, "A29", domain)
            receipt = intake(Context(db, self.home, authorize(ctx), "A29", domain), {
                "programme": "fixture", "revision": revision, "items": items,
                "cursor": cursor, "nextCursor": following,
            })
            db.commit()
        return receipt

    def approval(self, base, current):
        preview = self.root / (Path(base["backup"]).stem + "-preview")
        if not preview.exists():
            result = self.maintenance("O26", dict(base, target=str(preview), restricted=True, authority="fixture"))
            self.assertEqual(result["status"], "restricted")
        path = self.root / "approval.json"
        raw = json.dumps(dict(format="os-v1-reconciliation/1", authority="fixture", source=str(self.home),
                              preview=str(preview), backup=base["backup"], backupSha256=base["sha256"],
                              currentBackup=current["backup"], currentSha256=current["sha256"],
                              target=str(self.root / "successor"), actors=[])).encode()
        path.write_bytes(raw)
        return path, hashlib.sha256(raw).hexdigest()

    def test_refuses_checkpoint_before_first_import_page(self):
        before = self.archive("before")
        self.page(None, "next", ["first"])
        after = self.archive("after")
        approval = self.approval(after, before)
        with patch("v1_reconcile.prepare", side_effect=AssertionError("Older checkpoint reached restore")), \
                self.assertRaises(Problem) as failure:
            reconcile(*approval)
        self.assertEqual(failure.exception.status, 409)
        self.assertIn("import", str(failure.exception))
        self.assertFalse((self.root / "successor").exists())

    def test_accepts_same_checkpoint_and_contiguous_progress(self):
        first = self.page(None, "zé", ["first", "first"])
        base = self.archive("base")
        second = self.page("zé", "null", ["first", "second", "second"])
        advanced = self.archive("advanced")
        last = self.page("null", None, [])
        self.page(None, None, ["other"], domain="arts")
        self.page(None, None, [], revision=2)
        completed = self.archive("completed")
        self.assertEqual(first, {"nextCursor": "zé", "done": False, "added": 1, "skipped": 1})
        self.assertEqual(second, {"nextCursor": "null", "done": False, "added": 1, "skipped": 2})
        self.assertEqual(last, {"nextCursor": None, "done": True, "added": 0, "skipped": 0})
        self.assertEqual(self.page(None, "zé", ["first", "first"]), first)
        self.assertEqual(self.page("zé", "null", ["first", "second", "second"]), second)
        self.assertEqual(self.page("null", None, []), last)

        class Inspected(Exception):
            pass

        def inspect(stage, checkpoint, actors):
            with closing(sqlite3.connect(checkpoint / REQUESTS)) as db:
                scope = digest(["general", "fixture"])
                cursor, done = db.execute(
                    "SELECT next_cursor, done FROM imports WHERE programme=? AND revision='1'", (scope,)
                ).fetchone()
                self.assertEqual({"nextCursor": json.loads(cursor), "done": bool(done)}, expected)
            raise Inspected

        for current, expected in ((base, first), (advanced, second), (completed, last)):
            with self.subTest(current=current["backup"]):
                expected = {key: expected[key] for key in ("nextCursor", "done")}
                with patch("v1_reconcile.prepare", side_effect=inspect), self.assertRaises(Inspected):
                    reconcile(*self.approval(base, current))
        self.assertFalse((self.root / "successor").exists())

    def test_refuses_partial_import_loss_and_invalid_continuations(self):
        self.page(None, "second", ["first"])
        base = self.archive("base")
        self.page("second", "third", ["first", "second", "second"])
        request_db = RequestStore(self.home).path
        mutations = (
            ("cursor", "UPDATE imports SET next_cursor='null'"),
            ("completion", "UPDATE imports SET done=1"),
            ("binding", "DELETE FROM import_items WHERE item_key='first'"),
            ("new binding", "DELETE FROM import_items WHERE item_key='second'"),
            ("target", "UPDATE targets SET dimensions='{}' WHERE id IN "
                       "(SELECT target_id FROM import_items WHERE item_key='first')"),
            ("new target", "UPDATE targets SET dimensions='{}' WHERE id IN "
                           "(SELECT target_id FROM import_items WHERE item_key='second')"),
            ("disconnected page", """UPDATE import_pages SET cursor='"unreachable"' WHERE cursor='"second"'"""),
            ("cycle", """UPDATE import_pages SET next_cursor='"second"' WHERE cursor='"second"'"""),
            ("receipt", """UPDATE import_pages SET receipt='{}' WHERE cursor='null'"""),
            ("new empty receipt", """UPDATE import_pages SET receipt='{}' WHERE cursor='"second"'"""),
            ("new receipt added", """UPDATE import_pages SET receipt=json_set(receipt, '$.added', 2)
                                     WHERE cursor='"second"'"""),
            ("new receipt skipped", """UPDATE import_pages SET receipt=json_set(receipt, '$.skipped', 1)
                                       WHERE cursor='"second"'"""),
            ("new receipt cursor", """UPDATE import_pages SET receipt=json_set(receipt, '$.nextCursor', 'other')
                                      WHERE cursor='"second"'"""),
            ("new receipt completion", """UPDATE import_pages SET receipt=json_set(receipt, '$.done', json('true'))
                                          WHERE cursor='"second"'"""),
            ("new receipt completion type", """UPDATE import_pages SET receipt=json_set(receipt, '$.done', 0)
                                               WHERE cursor='"second"'"""),
        )
        for index, (case, sql) in enumerate(mutations):
            with self.subTest(case=case), closing(sqlite3.connect(request_db)) as db:
                # O24 must see each isolated mutation as a committed checkpoint.
                pristine = sqlite3.connect(":memory:")
                with closing(pristine):
                    db.backup(pristine)
                    db.execute(sql)
                    db.commit()
                    try:
                        approval = self.approval(base, self.archive(f"changed-{index}"))
                        with patch("v1_reconcile.prepare", side_effect=AssertionError(case)) as prepare, \
                                self.assertRaises(Problem) as failure:
                            reconcile(*approval)
                        self.assertEqual(failure.exception.status, 409)
                        self.assertIn("import", str(failure.exception).lower())
                        prepare.assert_not_called()
                    finally:
                        pristine.backup(db)

    def test_prepares_restored_author_checkpoint_and_preserves_actor_authority(self):
        identities = {}
        self.db.execute("BEGIN IMMEDIATE")
        for index, role in enumerate(("author", "verifier", "reviewer", "validator", "legacy"), 1):
            payload = dict(kind="agent", identityRef=f"fixture-{role}", fingerprint=f"{index:064x}")
            if role == "legacy":
                payload["controller"] = "founder"
            else:
                payload["editorialRole"] = role
            identities[role] = accounts(Context(self.db, self.home, FOUNDER, "O03"), payload)
        author = identities["author"]
        grant_ctx = Context(self.db, self.home, FOUNDER, "O07")
        accounts(grant_ctx, dict(principal=author["id"], actions=["A29"], ceiling=0,
                                 expires=grant_ctx.now + 600))
        self.db.commit()
        base = self.archive("before-author-import")
        first = self.page(None, "continue", ["first"], actor=author)
        current = self.archive("after-author-import")
        source_before = {path: path.read_bytes() for path in self.home.rglob("*") if path.is_file()}

        def legacy_php(stage, command, *args):
            if command == "init":
                stage.mkdir(mode=0o700)
                (stage / "data").mkdir(mode=0o700)
                (stage / "keys").mkdir(mode=0o700)
            else:
                self.assertEqual(command, "restore")
                shutil.copyfile(args[0], stage / "data/state.json")

        def inspect_stage(stage, target):
            self.assertEqual(target, self.root / "successor")
            with closing(connect(stage)) as db:
                for role, identity in identities.items():
                    restored = authorize(Context(db, stage, identity, "O01"))
                    self.assertEqual(restored["id"], identity["id"])
                    self.assertEqual(restored["controller"], "founder" if role == "legacy" else identity["id"])
                    if role == "legacy":
                        self.assertNotIn("editorialRole", restored)
                    else:
                        self.assertEqual(restored["editorialRole"], role)
                    if role == "author":
                        self.assertIn("A29", restored["actions"])
                    else:
                        self.assertNotIn("A29", restored["actions"])
            store = RequestStore(stage)
            scope = digest(["general", "fixture", author["id"]])
            self.assertEqual(store.import_checkpoint(scope, "1"), {"nextCursor": "continue", "done": False})
            replay = dict(key="first", target=dict(identity="first", predicate="date", qualifiers={},
                                                   language=None, period=None, intendedUse=None,
                                                   accessScope="general"))
            self.assertEqual(store.import_page(scope, "1", None, "continue", [replay]), first)
            self.assertEqual(len(store.list_targets()["targets"]), 1)

        with patch("v1_reconcile.php", side_effect=legacy_php), patch("v1_reconcile.pause_open_missions", return_value=0), \
                patch("v1_reconcile.publish_instance", side_effect=inspect_stage) as publish:
            result = reconcile(*self.approval(base, current))
        publish.assert_called_once()
        self.assertEqual(result["status"], "offline")
        self.assertEqual(result["keys"], {})
        self.assertEqual(source_before, {path: path.read_bytes() for path in self.home.rglob("*") if path.is_file()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work-dir", required=True, type=Path)
    options, remaining = parser.parse_known_args()
    ImportRecoveryTest.work_dir = options.work_dir
    os.umask(0o077)
    unittest.main(argv=[sys.argv[0], *remaining], verbosity=2)

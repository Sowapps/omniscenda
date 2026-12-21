"""Offline acceptance checks for the pinned storage rehearsal."""
import importlib.util
import json
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).absolute().parents[1] / "storage-trial.py"
SPEC = importlib.util.spec_from_file_location("storage_trial", SCRIPT)
trial = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(trial)


class StorageTrialTest(unittest.TestCase):
    def setUp(self):
        self.originals, self.records = trial.baseline()
        self.root = trial.new_root()
        self.addCleanup(shutil.rmtree, self.root)

    def tearDown(self):
        self.assertEqual(trial.baseline()[0], self.originals)

    def command(self, action, root=None, status=0):
        result = subprocess.run(
            [sys.executable, "-IB", SCRIPT, action, root or self.root],
            text=True, capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, status, result.stdout + result.stderr)
        return result

    def snapshot(self):
        return {path.relative_to(self.root): (path.read_bytes(), path.stat().st_ino,
                                             path.stat().st_mtime_ns)
                for path in self.root.rglob("*") if path.is_file()}

    def test_interruption_resume_repeat_and_restore_all_104(self):
        interrupt = """
import os
import runpy
import signal
import sys

module = runpy.run_path(sys.argv[1])
run = module["run"]
publish = module["publish_file"]
written = []

def stop_after_five(root, path, data):
    publish(root, path, data)
    written.append(path)
    if len(written) == 5:
        os.kill(os.getpid(), signal.SIGKILL)

run.__globals__["publish_file"] = stop_after_five
run("resume", sys.argv[2])
"""
        killed = subprocess.run([sys.executable, "-IB", "-c", interrupt, SCRIPT, self.root],
                                check=False)
        self.assertEqual(killed.returncode, -signal.SIGKILL)
        partial = self.snapshot()
        self.assertEqual(len(partial), 5)
        self.assertNotIn(trial.MANIFEST, partial)
        self.command("verify", status=2)
        argv = [sys.executable, "-IB", SCRIPT, "resume", self.root]
        with subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as first:
            second = self.command("resume")
            stdout, stderr = first.communicate(timeout=15)
            self.assertEqual(first.returncode, 0, stderr)
            self.assertEqual(stdout.decode(), second.stdout)

        complete = self.snapshot()
        self.assertEqual({path: complete[path] for path in partial}, partial)
        receipt = json.loads(self.command("verify").stdout)
        self.assertEqual(receipt["counts"], {
            "articles": 104, "revisions": 106, "historyEvents": 106,
            "currentCitations": 190, "currentRelations": 14,
            "historicalRevisionsWithMissingCurrentCitationIds": 2,
            "relationsWithoutBundledTarget": 0, "mediaReferences": 0,
        })
        self.assertEqual(receipt["exactSourceFiles"], 105)
        manifest = self.root / trial.MANIFEST
        self.assertEqual(receipt["manifestSha256"], trial.digest(manifest.read_bytes()))
        self.assertEqual(len(complete), 738)
        self.command("resume")
        self.assertEqual(self.snapshot(), complete)

        output, _ = self.command("restore").stdout.splitlines()
        restored = Path(output)
        self.addCleanup(shutil.rmtree, restored)
        self.assertEqual({path.relative_to(restored): path.read_bytes()
                          for path in restored.rglob("*") if path.is_file()}, self.originals)

    def test_conflict_missing_unexpected_and_symlinks(self):
        self.command("resume")
        manifest = self.root / trial.MANIFEST
        inventory = self.root / "reference" / trial.INVENTORY
        original = inventory.read_bytes()
        manifest_original = manifest.read_bytes()
        inventory.write_bytes(b"changed")
        forged = json.loads(manifest_original)
        forged["files"]["reference/knowledges.sha256"] = trial.digest(b"changed")
        manifest.write_bytes(trial.encode(forged))
        before = self.snapshot()
        self.command("resume", status=2)
        self.assertEqual(self.snapshot(), before)
        manifest.write_bytes(manifest_original)
        inventory.unlink()
        self.assertIn("Missing file", self.command("resume", status=2).stderr)
        inventory.write_bytes(original)

        for name in ("extra.json", "extra-directory", "link"):
            with self.subTest(name=name):
                unexpected = self.root / name
                if name == "extra-directory":
                    unexpected.mkdir()
                elif name == "link":
                    unexpected.symlink_to(inventory)
                else:
                    unexpected.touch()
                self.assertIn("Unexpected entry", self.command("verify", status=2).stderr)
                if unexpected.is_dir():
                    unexpected.rmdir()
                else:
                    unexpected.unlink()
        inventory.unlink()
        inventory.symlink_to(manifest)
        self.assertIn("Unexpected entry", self.command("verify", status=2).stderr)
        inventory.unlink()
        inventory.write_bytes(original)
        self.command("verify")

    def test_unsafe_destination(self):
        for value in ("/tmp", f"{self.root}/../{self.root.name}", str(self.root) + "/",
                      Path.cwd()):
            with self.subTest(value=value):
                self.assertIn("temporary directory", self.command("resume", value, status=2).stderr)
        self.root.rmdir()
        with tempfile.TemporaryDirectory(dir="/tmp") as outside:
            self.root.symlink_to(outside, target_is_directory=True)
            try:
                self.command("resume", status=2)
                self.assertEqual(list(Path(outside).iterdir()), [])
            finally:
                self.root.unlink()
                self.root.mkdir(mode=0o700)

    def test_source_inventory_and_bytes_fail_closed(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as scratch:
            copied = Path(scratch) / "catalogue"
            (copied / "knowledges").mkdir(parents=True)
            for relative, raw in self.originals.items():
                (copied / relative).write_bytes(raw)
            relative = next(path for path in self.originals if path != trial.INVENTORY)
            path = copied / relative
            with patch.object(trial, "CATALOGUE", copied):
                self.assertEqual(trial.baseline()[0], self.originals)
                path.write_bytes(b"modified")
                with self.assertRaisesRegex(ValueError, "fingerprint mismatch"):
                    trial.baseline()
                path.unlink()
                with self.assertRaisesRegex(ValueError, "membership"):
                    trial.baseline()
                path.symlink_to(copied / trial.INVENTORY)
                with self.assertRaises(OSError):
                    trial.baseline()
                path.unlink()
                path.write_bytes(self.originals[relative])
                extra = copied / "knowledges/extra.json"
                extra.touch()
                with self.assertRaisesRegex(ValueError, "membership"):
                    trial.baseline()
                extra.unlink()
                (copied / trial.INVENTORY).write_bytes(b"0" * 64 + b"  ../unsafe.json\n")
                with self.assertRaisesRegex(ValueError, "pinned baseline"):
                    trial.baseline()


if __name__ == "__main__":
    unittest.main(verbosity=2)

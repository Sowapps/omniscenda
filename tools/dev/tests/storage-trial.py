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

    def snapshot(self, root=None):
        root = root or self.root
        return {path.relative_to(root): (path.read_bytes(), path.stat().st_ino,
                                        path.stat().st_mtime_ns)
                for path in root.rglob("*") if path.is_file()}

    def interrupt(self, script, *args):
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
run(*sys.argv[2:])
"""
        result = subprocess.run([sys.executable, "-IB", "-c", interrupt, script, *args],
                                capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, -signal.SIGKILL, result.stderr)
        return result.stdout.strip()

    def test_interruption_resume_repeat_and_restore_all_124(self):
        self.interrupt(SCRIPT, "resume", self.root)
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
            "articles": 124, "revisions": 136, "historyEvents": 136,
            "currentCitations": 250, "currentRelations": 14,
            "historicalRevisionsWithMissingCurrentCitationIds": 2,
            "relationsWithoutBundledTarget": 0, "mediaReferences": 0,
        })
        self.assertEqual(receipt["exactSourceFiles"], 125)
        manifest = self.root / trial.MANIFEST
        self.assertEqual(receipt["manifestSha256"], trial.digest(manifest.read_bytes()))
        self.assertEqual(len(complete), 918)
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

    def test_offline_verify_and_interrupted_restore(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as scratch:
            workspace = Path(scratch)
            script = workspace / "tools/dev/storage-trial.py"
            script.parent.mkdir(parents=True)
            shutil.copyfile(SCRIPT, script)
            catalogue = workspace / "app/catalogue"
            (catalogue / "knowledges").mkdir(parents=True)
            for relative, raw in self.originals.items():
                (catalogue / relative).write_bytes(raw)

            def command(*args, status=0):
                result = subprocess.run([sys.executable, "-IB", script, *args],
                                        capture_output=True, text=True, check=False)
                self.assertEqual(result.returncode, status, result.stdout + result.stderr)
                return result.stdout if status == 0 else result.stderr

            location, receipt = command("start").splitlines()
            bundle = Path(location)
            self.addCleanup(shutil.rmtree, bundle)
            self.assertEqual(json.loads(receipt)["manifestSha256"], trial.MANIFEST_SHA256)
            (workspace / "app").rename(workspace / "disconnected")
            self.assertEqual(command("verify", bundle).strip(), receipt)

            # The interrupted command creates and prints its own output directory.
            output = Path(self.interrupt(script, "restore", bundle))
            self.addCleanup(shutil.rmtree, output)
            partial = self.snapshot(output)
            self.assertEqual(len(partial), 5)
            self.assertNotIn(trial.INVENTORY, partial)

            relative = next(iter(partial))
            conflict = output / relative
            conflict.write_bytes(b"conflict")
            conflicted = self.snapshot(output)
            self.assertIn("Conflicting file", command("restore", bundle, output, status=2))
            self.assertEqual(self.snapshot(output), conflicted)
            conflict.write_bytes(partial[relative][0])

            directory = output / "knowledges"
            moved = workspace / "partial"
            directory.rename(moved)
            directory.symlink_to(moved, target_is_directory=True)
            before = self.snapshot(moved)
            self.assertIn("Unexpected entry", command("restore", bundle, output, status=2))
            self.assertEqual(self.snapshot(moved), before)
            directory.unlink()
            moved.rename(directory)

            alias = trial.new_root()
            alias.rmdir()
            alias.symlink_to(output, target_is_directory=True)
            self.addCleanup(alias.unlink)
            partial = self.snapshot(output)
            command("restore", bundle, alias, status=2)
            command("restore", bundle, bundle, status=2)
            self.assertEqual(self.snapshot(output), partial)

            argv = [sys.executable, "-IB", script, "restore", bundle, output]
            with subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True) as first:
                second = command("restore", bundle, output)
                stdout, stderr = first.communicate(timeout=15)
                self.assertEqual(first.returncode, 0, stderr)
                self.assertEqual(stdout, second)
            self.assertEqual(second.splitlines(), [str(output), receipt])
            restored = self.snapshot(output)
            self.assertEqual({path: restored[path] for path in partial}, partial)
            self.assertEqual({path: data[0] for path, data in restored.items()}, self.originals)
            command("restore", bundle, output)
            self.assertEqual(self.snapshot(output), restored)

            manifest = bundle / trial.MANIFEST
            manifest_bytes = manifest.read_bytes()
            forged = json.loads(manifest_bytes)
            member_path = next(path for path in forged["files"] if path.endswith("content.md"))
            member = bundle / member_path
            member.write_bytes(b"changed")
            self.assertIn("Conflicting file", command("verify", bundle, status=2))
            forged["files"][member_path] = trial.digest(b"changed")
            forged["files"]["../escape"] = trial.digest(b"")
            manifest.write_bytes(trial.encode(forged))
            self.assertIn("Manifest differs", command("restore", bundle, output, status=2))
            self.assertEqual(self.snapshot(output), restored)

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

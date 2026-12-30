"""Exercise the integrity checker against disposable file and Git fixtures."""

import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


CHECKER = Path(__file__).resolve().parents[1] / "spec-integrity.py"
CURRENT = "README access acquisition application composition contributions decisions operations publication reader web"
TARGET = "README acquisition composition decisions publication qualification reader"
PATHS = (
    "README.md",
    *(f"current/{chapter}.md" for chapter in CURRENT.split()),
    *(f"target/{chapter}.md" for chapter in TARGET.split()),
)
READER = "current/reader.md"
MANIFEST = "baseline.sha256"
START = b"<!-- baseline:start -->\n"
END = b"<!-- baseline:end -->\n"
ACTIVE = b"# Current contract\n\n"
FENCE = b"\x60\x60\x60\x60markdown\n"
CLOSE = b"\x60\x60\x60\x60\n"


class IntegrityTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.specs = self.root / "docs/specifications"
        self.history = self.root / "notes/history/specifications"
        self.checker = self.root / "tools/dev/spec-integrity.py"
        self.checker.parent.mkdir(parents=True)
        shutil.copyfile(CHECKER, self.checker)
        self.env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        self.records = {}
        for name in PATHS:
            payload = name.encode() + b"\n\n\x60\x60\x60sh\nprintf historical\n\x60\x60\x60\n\n"
            self.records[name] = self.record(name, payload)
            (self.specs / name).parent.mkdir(parents=True, exist_ok=True)
            self.write(name, ACTIVE)
            (self.history / name).parent.mkdir(parents=True, exist_ok=True)
            (self.history / name).write_bytes(payload)
        self.manifest = b"".join(self.records.values())
        self.write(MANIFEST, self.manifest)
        self.original = (self.specs / READER).read_bytes()

    @staticmethod
    def record(name, payload):
        return f"{hashlib.sha256(payload).hexdigest()}  {name}\n".encode()

    def write(self, name, data):
        (self.specs / name).write_bytes(data)

    def verify(self, message=None, *, staged=False):
        command = [sys.executable, "-IB", self.checker]
        if staged:
            command.append("--staged")
        result = subprocess.run(command, cwd=self.root.parent, env=self.env, capture_output=True, text=True)
        if message is None:
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Verified 19 specification baselines.", result.stdout)
        else:
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn(message, result.stderr)

    def git(self, *args, **kwargs):
        return subprocess.run(
            ["git", "-c", "core.hooksPath=" + os.devnull, "-c", "core.autocrlf=false", *args],
            cwd=self.root,
            env=self.env,
            capture_output=True,
            check=True,
            **kwargs,
        ).stdout

    def init_git(self, *, commit_baseline=True):
        self.git("init", "--template=")
        self.git("add", "docs/specifications", "notes/history")
        if commit_baseline:
            self.commit()

    def commit(self):
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit", "-m", "Fixture")

    def test_worktree_without_git(self):
        self.env["PATH"] = ""
        self.verify()
        self.write(READER, self.original.replace(ACTIVE, b"# Updated active contract\n\n"))
        self.verify()

    def test_manifest_validation(self):
        records = (
            (self.manifest + self.records[READER], "duplicate path"),
            (self.manifest.replace(self.records[READER], b""), "missing paths: current/reader.md"),
            (self.manifest.replace(READER.encode(), b"../reader.md"), "unexpected path"),
            (b"invalid\n" + self.manifest, "invalid sha256sum record"),
            (self.manifest.rstrip(b"\n"), "final newline"),
        )
        for data, message in records:
            with self.subTest(message=message):
                self.write(MANIFEST, data)
                self.verify(message)
        self.write(MANIFEST, self.manifest.replace(b"  ", b" *"))
        self.verify()

    def test_missing_and_renamed_documents(self):
        path = self.specs / READER
        path.rename(path.with_suffix(".old"))
        self.verify("current/reader.md")
        path.with_suffix(".old").unlink()
        self.verify("current/reader.md")

    def test_worktree_symlink_is_rejected(self):
        page = self.specs / READER
        renamed = page.rename(page.with_suffix(".old"))
        page.symlink_to(renamed.name)
        self.verify("expected a regular file")

    def test_baseline_validation(self):
        invalid = (
            (ACTIVE + START, "historical material"),
            (ACTIVE + END, "historical material"),
            (ACTIVE + FENCE + START + END + CLOSE, "historical material"),
            (b"<!-- comment only -->\n", "active text"),
            (b"## Historical source abc\n", "historical material"),
            (ACTIVE + FENCE, "unclosed code block"),
            (self.original.replace(b"\n", b"\r\n"), "LF line endings"),
            (self.original.rstrip(b"\n"), "final newline"),
        )
        for data, message in invalid:
            with self.subTest(message=message, data=data):
                self.write(READER, data)
                self.verify(message)

    def test_archive_changes_and_removal(self):
        self.init_git()
        page = self.history / READER
        page.write_bytes(page.read_bytes() + b"extra")
        self.verify("SHA-256 mismatch")
        page.unlink()
        self.verify(READER)
        self.git("add", "notes/history")
        self.verify("missing from the index", staged=True)
        page.symlink_to(self.specs / READER)
        self.verify("expected a regular file")

    def test_staged_reads_only_index(self):
        self.init_git()
        page = self.history / READER
        original = page.read_bytes()
        page.write_bytes(original + b"extra\n")
        self.write(MANIFEST, b"broken in working tree\n")
        self.verify(staged=True)
        self.verify("invalid sha256sum record")
        self.git("add", f"notes/history/specifications/{READER}")
        page.write_bytes(original)
        self.write(MANIFEST, self.manifest)
        self.verify()
        self.verify("SHA-256 mismatch", staged=True)

    def test_staged_deletion_and_rename(self):
        self.init_git()
        page = f"docs/specifications/{READER}"
        self.git("mv", page, page + ".old")
        self.write(READER, self.original)
        self.verify()
        self.verify("current/reader.md: missing from the index", staged=True)
        self.git("reset", "-q", "HEAD")
        self.git("rm", "--cached", page)
        self.verify("current/reader.md: missing from the index", staged=True)

    def test_staged_manifest_protection(self):
        self.init_git()
        page = f"docs/specifications/{READER}"
        manifest = f"docs/specifications/{MANIFEST}"
        payload = b"Rewritten historical body\n"
        page = f"notes/history/specifications/{READER}"
        (self.history / READER).write_bytes(payload)
        self.write(MANIFEST, self.manifest.replace(self.records[READER], self.record(READER, payload)))
        self.git("add", page, manifest)
        self.verify()
        self.verify("index must preserve the manifest from HEAD", staged=True)
        self.git("reset", "-q", "HEAD", "--", manifest)
        self.git("update-index", "--chmod=+x", manifest)
        self.verify("index must preserve the manifest from HEAD", staged=True)
        self.git("reset", "-q", "HEAD", "--", manifest)
        self.git("rm", "-f", "--cached", manifest)
        self.verify("index must preserve the manifest from HEAD", staged=True)

    def test_first_manifest(self):
        self.init_git(commit_baseline=False)
        self.verify(staged=True)
        manifest = f"docs/specifications/{MANIFEST}"
        self.git("rm", "--cached", manifest)
        self.commit()
        self.verify("baseline.sha256: missing from the index", staged=True)
        self.git("add", manifest)
        self.verify(staged=True)

    def test_unmerged_and_nonregular_index_entries(self):
        self.init_git()
        page = f"docs/specifications/{READER}"
        oid = self.git("rev-parse", f":{page}").strip().decode()
        self.git("rm", "--cached", page)
        entry = f"100644 {oid} 2\t{page}\n".encode()
        self.git("update-index", "--index-info", input=entry)
        self.verify("unmerged index entry", staged=True)
        self.git("update-index", "--add", "--cacheinfo", f"120000,{oid},{page}")
        self.verify("expected a regular file in the index", staged=True)


if __name__ == "__main__":
    unittest.main()

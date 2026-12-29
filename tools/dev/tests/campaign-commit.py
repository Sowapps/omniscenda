"""Campaign transaction tests using disposable local Git repositories."""

import os
from pathlib import Path
import runpy
import select
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "campaign-commit.py"
SOURCE = SCRIPT.parents[2]
PUBLISH = runpy.run_path(str(SCRIPT))["publish"]
TITLE = "Deliver synthetic campaign"
BRANCH = "feat/campaign"
NEW = "knowledges/subject [one].json"
OLD = "knowledges/old.json"
CURRENT = "docs/specifications/current/campaign.md"
TARGET = "docs/specifications/target/campaign.md"
PROJECTION = "app/catalogue/knowledges/projection.json"
INVENTORY = "app/catalogue/knowledges.sha256"
MARKDOWN = "app/catalogue/markdown/item.md"
GUARD = "tools/dev/git/git-check.py"
CHANGES = {NEW: b"first\x00bytes\n", OLD: None, CURRENT: b"Current\n",
           TARGET: b"Target\n", PROJECTION: b"{}\n", INVENTORY: b"Inventory\n",
           MARKDOWN: b"Markdown\n"}


class CampaignCommitTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        git_env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
        git_env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                       GIT_ALLOW_PROTOCOL="")
        environment = patch.dict(os.environ, git_env, clear=True)
        environment.start()
        self.addCleanup(environment.stop)
        self.root = self.work / "repository"
        self.root.mkdir()
        self.journal = self.work / "local" / "campaign"
        self.git("init", "--initial-branch=develop", "--object-format=sha1")
        self.git("config", "user.name", "Campaign Test")
        self.git("config", "user.email", "campaign@example.invalid")
        self.write(OLD, b"old\n")
        self.write("README.md", b"repository\n")
        self.write(".gitignore", b"local/\nignored\n")
        self.write(GUARD, b"""import subprocess
import sys
from pathlib import Path

assert sys.argv[1:] == ["staged", "--chapters"]
names = subprocess.check_output(["git", "diff", "--cached", "--name-only"])
assert b"knowledges/" in names
assert b"docs/specifications/current/" in names
assert b"docs/specifications/target/" in names
with Path(".git").joinpath("guard-runs").open("a") as log:
    log.write("staged\\n")
""")
        self.git("add", ".")
        self.git("commit", "-m", "Create synthetic base")
        self.base = self.git("rev-parse", "HEAD").strip()
        self.git("switch", "-c", BRANCH)
        self.hook("pre-commit", "printf 'pre-commit\\n' >> .git/hooks-ran")
        self.hook("commit-msg", "printf 'commit-msg\\n' >> .git/hooks-ran")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.root, check=True,
                              capture_output=True, text=True).stdout

    def write(self, name, data):
        file = self.root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)
        return file

    def hook(self, name, body):
        self.write(".git/hooks/" + name, ("#!/bin/sh\n" + body + "\n").encode()).chmod(0o755)

    def publish(self, changes=CHANGES, checkpoint=None, **options):
        request = dict(root=self.root, journal=self.journal, branch=BRANCH, base=self.base,
                       changes=changes, message=TITLE, checkpoint=checkpoint)
        return PUBLISH(**(request | options))

    def worker(self, code, *args):
        program = """import os, runpy, sys
from pathlib import Path
publish = runpy.run_path(sys.argv[1])["publish"]
tests = runpy.run_path(sys.argv[2])
root, journal = map(Path, sys.argv[3:5])
base = sys.argv[5]
args = root, journal, tests["BRANCH"], base, tests["CHANGES"], tests["TITLE"]
""" + code
        return [sys.executable, "-IB", "-c", program, str(SCRIPT), str(Path(__file__).resolve()),
                str(self.root), str(self.journal), self.base, *args]

    def assert_commit(self, result):
        self.assertRegex(result, r"^[0-9a-f]{40}$")
        self.assertEqual(self.git("rev-parse", "HEAD").strip(), result)
        self.assertEqual(self.git("rev-list", "--count", self.base + "..HEAD").strip(), "1")
        self.assertEqual(self.git("log", "-1", "--format=%s").strip(), TITLE)
        self.assertEqual(self.git("status", "--porcelain"), "")
        for name, data in CHANGES.items():
            file = self.root / name
            if data is None:
                self.assertFalse(file.exists())
            else:
                self.assertEqual(file.read_bytes(), data)

    def test_commit_and_identical_retry(self):
        result = self.publish()
        self.assert_commit(result)
        self.assertEqual(self.publish(dict(reversed(list(CHANGES.items())))), result)
        self.assertEqual((self.root / ".git/guard-runs").read_text(), "staged\n")
        self.assertEqual((self.root / ".git/hooks-ran").read_text(), "pre-commit\ncommit-msg\n")
        with self.assertRaisesRegex(ValueError, "original campaign request"):
            self.publish(message="Different title")

    def test_noop_and_in_worktree_journal(self):
        self.journal = self.root / "local" / "campaign"
        self.assertEqual(self.publish({OLD: b"old\n", NEW: None}), self.base)
        self.assertEqual(self.publish({OLD: b"old\n", NEW: None}), self.base)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertFalse((self.root / ".git/guard-runs").exists())

    def test_process_exit_before_commit(self):
        self.interrupt("before_commit")
        self.assertEqual(self.git("rev-parse", "HEAD").strip(), self.base)
        self.assertIn(CURRENT, self.git("diff", "--cached", "--name-only"))
        self.assert_commit(self.publish())

    def test_process_exit_after_commit(self):
        self.interrupt("after_commit")
        committed = self.git("rev-parse", "HEAD").strip()
        self.assertNotEqual(committed, self.base)
        self.assertEqual(self.publish(), committed)
        self.assert_commit(committed)
        self.assertEqual((self.root / ".git/hooks-ran").read_text(), "pre-commit\ncommit-msg\n")

    def test_process_exit_after_isolated_commit_before_promotion(self):
        command = self.worker("""
import subprocess
run = subprocess.run
def interrupt(command, **kwargs):
    result = run(command, **kwargs)
    if "commit" in command:
        os._exit(73)
    return result
subprocess.run = interrupt
publish(*args)
""")
        run = subprocess.run(command, capture_output=True, text=True, timeout=10)
        self.assertEqual(run.returncode, 73, run.stderr)
        self.assertEqual(self.git("rev-parse", BRANCH).strip(), self.base)
        self.assert_commit(self.publish())

    def test_denied_authority_restores_original_files_and_releases_worktree(self):
        self.write(".gitattributes", f"{OLD} text eol=crlf\n".encode())
        self.git("add", ".gitattributes")
        self.git("commit", "-m", "Configure synthetic checkout conversion")
        self.base = self.git("rev-parse", "HEAD").strip()
        (self.root / ".git/hooks-ran").unlink()
        original = self.root / OLD
        original.unlink()
        self.git("checkout-index", "--index", "--", OLD)
        original.chmod(0o600)
        self.assertEqual(self.git("status", "--porcelain"), "")

        def deny(phase):
            if phase == "before_commit":
                raise ValueError("Authority denied")

        with self.assertRaisesRegex(ValueError, "Authority denied"):
            self.publish(checkpoint=deny)
        self.assertEqual(self.git("rev-parse", "HEAD").strip(), self.base)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(original.read_bytes(), b"old\r\n")
        self.assertEqual(original.stat().st_mode & 0o777, 0o600)
        self.assertFalse((self.journal / "campaign-commit.json").exists())
        self.assertFalse((self.root / ".git/hooks-ran").exists())
        self.assert_commit(self.publish(journal=self.journal.with_name("next-permit")))

    def test_denied_authority_preserves_foreign_file_and_index_edits(self):
        def deny(phase):
            if phase == "before_commit":
                self.write("README.md", b"foreign index\n")
                self.git("add", "README.md")
                self.write(CURRENT, b"foreign worktree\n")
                raise ValueError("Authority denied")

        with self.assertRaisesRegex(ValueError, "Authority denied"):
            self.publish(checkpoint=deny)
        self.assertEqual(self.git("rev-parse", "HEAD").strip(), self.base)
        self.assertEqual(self.git("show", ":README.md"), "foreign index\n")
        self.assertEqual((self.root / CURRENT).read_bytes(), b"foreign worktree\n")
        self.assertEqual(self.git("show", ":" + CURRENT), "Current\n")
        self.assertTrue((self.journal / "campaign-commit.json").exists())

    def test_denied_authority_preserves_permissions_changed_by_another_writer(self):
        def deny(phase):
            if phase == "before_commit":
                (self.root / CURRENT).chmod(0o600)
                raise ValueError("Authority denied")

        with self.assertRaisesRegex(ValueError, "Authority denied"):
            self.publish(checkpoint=deny)
        self.assertEqual(self.git("rev-parse", BRANCH).strip(), self.base)
        self.assertEqual((self.root / CURRENT).stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.git("show", ":" + CURRENT), "Current\n")
        self.assertTrue((self.journal / "campaign-commit.json").exists())

    def test_process_exit_during_authority_rollback(self):
        command = self.worker("""
replace = os.replace
def interrupt(source, dest, **kwargs):
    if dest == Path(tests["OLD"]).name:
        os._exit(73)
    return replace(source, dest, **kwargs)

def checkpoint(phase):
    if phase == "before_commit":
        os.replace = interrupt
        raise ValueError("Authority denied")

publish(*args, checkpoint=checkpoint)
""")
        run = subprocess.run(command, capture_output=True, text=True, timeout=10)
        self.assertEqual(run.returncode, 73, run.stderr)
        self.assertEqual(self.git("rev-parse", "HEAD").strip(), self.base)
        self.assertFalse((self.root / MARKDOWN).exists())
        self.assert_commit(self.publish())

    def interrupt(self, phase):
        command = self.worker("""
def checkpoint(phase):
    if phase == sys.argv[6]:
        os._exit(73)
publish(*args, checkpoint=checkpoint)
""", phase)
        run = subprocess.run(command, capture_output=True, text=True, timeout=10)
        self.assertEqual(run.returncode, 73, run.stderr)

    def test_interruption_during_atomic_file_replacement(self):
        replace = os.replace

        def interrupt(source, dest, **kwargs):
            if dest == Path(MARKDOWN).name:
                raise RuntimeError("interrupted during replacement")
            return replace(source, dest, **kwargs)

        with patch.object(os, "replace", interrupt):
            with self.assertRaisesRegex(RuntimeError, "interrupted during replacement"):
                self.publish()
        self.assert_commit(self.publish())

    def test_concurrent_process_with_same_or_different_journal(self):
        linked = self.work / "competing-worktree"
        self.git("worktree", "add", "--force", str(linked), BRANCH)
        command = self.worker("""
def checkpoint(phase):
    if phase == "prepared":
        print(phase, flush=True)
        assert sys.stdin.readline() == "continue\\n"
publish(*args, checkpoint=checkpoint)
""")
        child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True)
        try:
            self.assertTrue(select.select([child.stdout], [], [], 10)[0], "Worker never prepared")
            self.assertEqual(child.stdout.readline(), "prepared\n")
            for journal in (self.journal, self.journal.with_name("another")):
                with self.assertRaisesRegex(RuntimeError, "already running"):
                    self.publish(journal=journal)
            with self.assertRaisesRegex(RuntimeError, "already running"):
                self.publish(root=linked, journal=self.journal.with_name("linked"))
            _, stderr = child.communicate("continue\n", timeout=10)
            self.assertEqual(child.returncode, 0, stderr)
        finally:
            if child.poll() is None:
                child.kill()
                child.communicate()
        self.assert_commit(self.publish())

    def test_refuses_protected_wrong_or_divergent_branch(self):
        with self.assertRaisesRegex(ValueError, "Protected"):
            self.publish(branch="develop")
        with self.assertRaisesRegex(ValueError, "wrong branch"):
            self.publish(branch="feat/another")
        self.git("commit", "--allow-empty", "-m", "Advance independently")
        with self.assertRaisesRegex(ValueError, "expected campaign base"):
            self.publish()

    def test_supervisor_state_and_installed_dependencies_are_outside_delivery(self):
        for path in ("local/checks/log", "app/vendor/autoload.php"):
            self.write(path, b"private")
        self.publish()
        self.assertFalse(self.git("ls-files", "--", "local/", "app/vendor/"))

    def test_refuses_foreign_index_worktree_and_ignored_changes(self):
        self.write("README.md", b"foreign\n")
        with self.assertRaisesRegex(ValueError, "Foreign worktree"):
            self.publish()
        self.git("add", "README.md")
        with self.assertRaisesRegex(ValueError, "Foreign index"):
            self.publish()
        self.git("restore", "--source=HEAD", "--staged", "--worktree", "README.md")
        ignored = self.write("ignored", b"foreign\n")
        with self.assertRaisesRegex(ValueError, "Foreign worktree"):
            self.publish()
        self.assertEqual(ignored.read_bytes(), b"foreign\n")

    def test_refuses_foreign_campaign_path_during_recovery(self):
        self.interrupt("before_commit")
        self.write(CURRENT, b"foreign\n")
        with self.assertRaisesRegex(ValueError, "Foreign worktree"):
            self.publish()
        self.assertEqual((self.root / CURRENT).read_bytes(), b"foreign\n")

    def test_refuses_matching_foreign_commit_during_recovery(self):
        self.interrupt("before_commit")
        self.git("commit", "-m", TITLE)
        with self.assertRaisesRegex(ValueError, "HEAD diverged"):
            self.publish()

    def test_refuses_unsafe_paths_and_symlinks(self):
        for path in ("/knowledges/a", "knowledges/../a", "knowledges/./a", "knowledges//a",
                     "knowledges/.git/config", "docs/specifications/current/a.json", GUARD):
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.publish({path: b"data"})
        outside = self.work / "outside"
        outside.mkdir()
        link = self.root / "knowledges/link"
        link.symlink_to(outside, target_is_directory=True)
        self.git("add", "knowledges/link")
        self.git("commit", "-m", "Add synthetic symlink")
        self.base = self.git("rev-parse", "HEAD").strip()
        with self.assertRaises((ValueError, OSError)):
            self.publish({"knowledges/link/item": b"data"})
        with self.assertRaises((ValueError, OSError)):
            self.publish({"knowledges/link": None})
        self.assertEqual(list(outside.iterdir()), [])

    def test_refuses_gitlink_ancestor_and_hidden_index_changes(self):
        self.git("update-index", "--add", "--cacheinfo", "160000", self.base, "knowledges/link")
        self.git("commit", "-m", "Add synthetic Git link")
        self.base = self.git("rev-parse", "HEAD").strip()
        (self.root / "knowledges/link").mkdir()
        with self.assertRaisesRegex(ValueError, "crosses a tracked file or Git link"):
            self.publish({"knowledges/link/item": b"data"})
        self.assertFalse((self.root / "knowledges/link/item").exists())
        self.git("update-index", "--assume-unchanged", "README.md")
        self.write("README.md", b"hidden foreign change\n")
        with self.assertRaisesRegex(ValueError, "hidden or unmerged"):
            self.publish()

    def test_sha256_commit_and_retry(self):
        guard = (self.root / GUARD).read_bytes()
        self.root = self.work / "sha256"
        self.root.mkdir()
        self.git("init", "--initial-branch=" + BRANCH, "--object-format=sha256")
        self.git("config", "user.name", "Campaign Test")
        self.git("config", "user.email", "campaign@example.invalid")
        self.write(OLD, b"old\n")
        self.write(GUARD, guard)
        self.git("add", ".")
        self.git("commit", "-m", "Create SHA-256 base")
        self.base = self.git("rev-parse", "HEAD").strip()
        result = self.publish()
        self.assertRegex(result, r"^[0-9a-f]{64}$")
        self.assertEqual(self.git("rev-parse", "HEAD").strip(), result)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(self.publish(), result)

    def test_refuses_native_git_lock_without_removing_it(self):
        native_lock = self.write(".git/index.lock", b"native Git operation\n")
        with self.assertRaisesRegex(ValueError, "Git operation in progress"):
            self.publish()
        self.assertEqual(native_lock.read_bytes(), b"native Git operation\n")
        native_lock.unlink()
        self.assert_commit(self.publish())

    def test_real_guard_and_hooks_in_linked_worktree(self):
        validator = Path("app/src/PrivateV1/PageComposition.php")
        self.write(validator, (SOURCE / validator).read_bytes())
        for directory in ("docs/specifications", "knowledges", "app/catalogue"):
            shutil.copytree(SOURCE / directory, self.root / directory, dirs_exist_ok=True)
        for name in (GUARD, "git/pre-commit.py", "git/commit-msg.py", "git/metadata.py", "git/specifications.py", "git/pre-push.py", "progress.py",
                     "git/install.py", "spec-integrity.py", "knowledge.py",
                     "knowledge-navigation.py", "catalogue-delivery.py"):
            path = Path(name) if name == GUARD else Path("tools/dev") / name
            self.write(path, (SOURCE / path).read_bytes())
        for name in ("tree", "navigation", "delivery"):
            path = Path(f"app/bin/catalogue_{name}.py")
            self.write(path, (SOURCE / path).read_bytes())
        (self.root / OLD).unlink()
        for hook in ("pre-commit", "commit-msg"):
            (self.root / ".git/hooks" / hook).unlink()
        self.git("add", ".")
        self.git("commit", "-m", "Import the reference fixture")
        self.base = self.git("rev-parse", "HEAD").strip()
        self.git("switch", "develop")
        linked = self.work / "linked"
        self.git("worktree", "add", str(linked), BRANCH)
        self.root = linked
        subprocess.run(["python3", "-IB", "tools/dev/git/install.py", "--install"],
                       cwd=linked, check=True, capture_output=True)

        builder = runpy.run_path(str(linked / "tools/dev/knowledge.py"))
        source = builder["scan"](linked / "knowledges")
        entries, project, names, depth, groups, assets = builder["reference"](source)
        article = next(iter(entries.values()))[1]["article"]
        article["lead"] += " A synthetic revision for the transaction test."
        revised = builder["render"](entries, project, names, depth=depth, groups=groups, assets=assets)
        projection = builder["application_files"](revised)
        changes = {f"knowledges/{name}": data for name, data in revised.items()
                   if source.get(name) != data}
        changes.update({f"app/catalogue/{name}": data for name, data in projection.items()
                        if (linked / "app/catalogue" / name).read_bytes() != data})
        for spec in ("current", "target"):
            path = f"docs/specifications/{spec}/acquisition.md"
            changes[path] = (linked / path).read_bytes().replace(
                b"\n\n", b"\n\nSynthetic transaction test.\n\n", 1)

        result = self.publish(changes)
        self.assertEqual(self.publish(changes), result)
        self.assertEqual(self.git("rev-parse", "HEAD").strip(), result)
        self.assertEqual(self.git("rev-list", "--count", self.base + "..HEAD").strip(), "1")
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(set(self.git("diff", "--name-only", self.base, result).splitlines()),
                         changes.keys())

    def test_guard_and_hook_failure_leave_a_resumable_transaction(self):
        self.hook("pre-commit", "exit 5")
        with self.assertRaises(subprocess.CalledProcessError):
            self.publish()
        self.assertEqual(self.git("rev-parse", "HEAD").strip(), self.base)
        self.hook("pre-commit", "exit 0")
        self.assert_commit(self.publish())

    def test_hook_staging_an_extra_file_cannot_advance_branch(self):
        self.hook("pre-commit", "printf 'extra\\n' > extra.txt\ngit add extra.txt")
        self.hook("post-commit", "rm extra.txt")
        with self.assertRaisesRegex(ValueError, "Commit differs from the prepared"):
            self.publish()
        self.assertEqual(self.git("rev-parse", BRANCH).strip(), self.base)
        self.assertEqual(self.git("diff", "--cached", "--name-only", "--", "extra.txt"), "")
        self.hook("pre-commit", "exit 0")
        self.hook("post-commit", "exit 0")
        self.assert_commit(self.publish())

    def test_hook_changing_message_cannot_advance_branch(self):
        self.hook("commit-msg", "printf 'Different title\\n' > \"$1\"")
        with self.assertRaisesRegex(ValueError, "Commit differs from the prepared"):
            self.publish()
        self.assertEqual(self.git("rev-parse", BRANCH).strip(), self.base)
        self.hook("commit-msg", "exit 0")
        self.assert_commit(self.publish())

    def test_hook_changing_candidate_parent_cannot_advance_branch(self):
        self.hook("post-commit", """
set -e
git log -1 --format=%s > "$GIT_DIR/title"
candidate=$(git commit-tree "HEAD^{tree}" -F "$GIT_DIR/title")
git update-ref --no-deref HEAD "$candidate"
""")
        with self.assertRaisesRegex(ValueError, "Commit differs from the prepared"):
            self.publish()
        self.assertEqual(self.git("rev-parse", BRANCH).strip(), self.base)
        self.hook("post-commit", "exit 0")
        self.assert_commit(self.publish())

    def test_promotion_atomically_rejects_a_moved_branch(self):
        other = self.git("commit-tree", self.base + "^{tree}", "-p", self.base,
                         "-m", "Concurrent commit").strip()
        run = subprocess.run

        def move_before_update(command, **kwargs):
            if "update-ref" in command:
                run(["git", "update-ref", "refs/heads/" + BRANCH, other, self.base],
                    cwd=self.root, check=True)
            return run(command, **kwargs)

        with patch.object(subprocess, "run", move_before_update):
            with self.assertRaises(subprocess.CalledProcessError) as failure:
                self.publish()
        self.assertIn(b"but expected", failure.exception.stderr)
        self.assertEqual(self.git("rev-parse", BRANCH).strip(), other)

    def test_configured_hooks_and_worktree_config_are_used(self):
        self.git("config", "extensions.worktreeConfig", "true")
        self.git("config", "--worktree", "user.name", "Worktree Identity")
        self.git("config", "--worktree", "core.hooksPath", ".git/custom-hooks")
        self.git("update-index", "--split-index")
        hook = self.write(".git/custom-hooks/pre-commit", b"""#!/bin/sh
set -e
git diff --cached --name-only > .git/custom-hook-ran
""")
        hook.chmod(0o755)
        self.assert_commit(self.publish())
        self.assertIn(CURRENT, (self.root / ".git/custom-hook-ran").read_text())
        self.assertFalse((self.root / ".git/hooks-ran").exists())
        self.assertEqual(self.git("log", "-1", "--format=%an").strip(), "Worktree Identity")

    def test_isolation_refuses_to_drop_conditionally_included_config(self):
        config = self.write(".git/campaign-config", b"[user]\nname = Campaign Identity\n")
        self.git("config", f"includeIf.onbranch:{BRANCH}.path", str(config))
        with self.assertRaisesRegex(ValueError, "Git configuration differs"):
            self.publish()
        self.assertEqual(self.git("rev-parse", BRANCH).strip(), self.base)
        self.assertFalse((self.root / ".git/hooks-ran").exists())

    def test_staged_guard_failure_prevents_commit_and_hooks(self):
        self.git("rm", GUARD)
        self.write(GUARD, b"raise SystemExit(19)\n")
        self.git("add", GUARD)
        self.git("commit", "-m", "Install a rejecting staged guard")
        self.base = self.git("rev-parse", "HEAD").strip()
        hook_log = self.root / ".git/hooks-ran"
        hook_log.unlink()
        with self.assertRaises(subprocess.CalledProcessError) as failure:
            self.publish()
        self.assertEqual(failure.exception.returncode, 19)
        self.assertEqual(self.git("rev-parse", "HEAD").strip(), self.base)
        self.assertFalse(hook_log.exists())


if __name__ == "__main__":
    unittest.main()

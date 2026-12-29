"""The gate of a commit and of a push, on synthetic lists. No checkout is changed."""
from pathlib import Path
import runpy
import subprocess as sp
import sys
import tempfile
import unittest

DEV = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DEV / "git"))
import specifications as specs

CODE, TARGET, CURRENT = "app/public/office/requests.js", "docs/specifications/target/acquisition.md", "docs/specifications/current/acquisition.md"
HEAD = "| ID | Domain | Item | Version | Request |\n| --- | --- | --- | --- | --- |\n"


def row(key, title="Un point", version="1.6.0"):
    return f"| {key} | Lire | {title} | {version} | [a.md](a.md) |\n"


class Gate(unittest.TestCase):
    before = {"todo": HEAD + row("T01") + row("T02"), "done": HEAD + row("D01")}

    def refused(self, names, message="Change something", **after):
        return specs.problems(names, message, self.before, {**self.before, **after})

    def test_chapters(self):
        self.assertEqual(specs.chapters([CODE]), ["target", "current"])
        self.assertEqual(specs.chapters([CODE, CURRENT]), ["target"])
        self.assertEqual(specs.chapters([CODE, TARGET, CURRENT]), [])
        self.assertEqual(specs.chapters(["app/tests/example.py", "app/manual/example.md", "tools/dev/docs.py", TARGET]), [])
        self.assertEqual(specs.chapters(["scripts/dev/agents/launch-agent.py"]), ["target", "current"])
        self.assertEqual(specs.chapters(["knowledges/x.json"]), ["target", "current"])

    def test_the_two_lists_are_no_chapter(self):
        lists = ["docs/specifications/target/progress.md", "docs/specifications/current/progress.md"]
        self.assertEqual(specs.chapters([CODE, *lists]), ["target", "current"])

    def test_code_without_a_moved_item_is_refused(self):
        self.assertEqual(len(self.refused([CODE])), 2)
        self.assertIn("no item moved", self.refused([CODE, TARGET, CURRENT])[0])

    def test_a_delivered_a_new_or_a_changed_item_is_enough(self):
        both = [CODE, TARGET, CURRENT]
        self.assertEqual(self.refused(both, todo=HEAD + row("T02"), done=HEAD + row("D01") + row("T01")), [])
        self.assertEqual(self.refused(both, todo=self.before["todo"] + row("T03")), [])
        self.assertEqual(self.refused(both, todo=HEAD + row("T01", version="1.7.0") + row("T02")), [])
        # An item that leaves both lists, or that stands in both, is no delivery.
        self.assertIn("disappeared from both lists: T01", self.refused(both, todo=HEAD + row("T02"))[0])
        self.assertIn("disappeared from both lists: D01, T01, T02", self.refused(["docs/README.md"], todo="", done="")[0])
        # A reason that speaks of something else gives up nothing. One that names the item does.
        self.assertIn("disappeared from both lists: T01", self.refused([CODE], "Specs: up to date - part of T02", todo=HEAD + row("T02"))[0])
        self.assertEqual(self.refused([CODE], "Specs: up to date - the operator gives up T01", todo=HEAD + row("T02")), [])
        self.assertIn("written twice: T01", self.refused(both, "Fix\n\nSpecs: up to date - part of T01", done=HEAD + row("D01") + row("T01"))[0])
        # Another order or another sentence above the list moves nothing.
        self.assertEqual(len(self.refused(both, todo="Text\n\n" + HEAD + row("T02") + row("T01"))), 1)

    def test_the_way_out_needs_its_reason(self):
        self.assertEqual(self.refused([CODE], "Fix\n\nSpecs: up to date - part of T01, still open"), [])
        self.assertEqual(self.refused([CODE], "Specs: up to date - Part T01"), [])
        self.assertTrue(self.refused([CODE], "Specs: up to date - x          "))
        for message in ("Specs: up to date", "Specs: up to date - ", "Specs: up to date - ok", "the Specs: up to date - because it is so"):
            self.assertTrue(self.refused([CODE], message), message)

    def test_what_is_no_product_needs_nothing(self):
        for names in (["app/tests/x.py"], ["docs/project/README.md"], ["tools/dev/progress.py"], ["app/manual/x.md"], ["app/config/version.json"], ["scripts/dev/agents/README.md"], ["scripts/dev/tests/x.py"], ["scripts/dev/README.md"]):
            self.assertEqual(self.refused(names), [], names)
        for name in ("app/skills/self-review/SKILL.md", "app/config/guides/acquisition-author.md", "scripts/dev/agents/initial.md", "docker/runtime/php.ini", "scripts/dev/adp.sh"):  # What an agent follows is a source.
            self.assertTrue(self.refused([name]), name)

    def test_a_repository_without_lists_keeps_the_former_rule(self):
        self.assertEqual(specs.problems([CODE, TARGET, CURRENT], "Old", {"todo": "", "done": ""}, {"todo": "", "done": ""}), [])


class Repository(unittest.TestCase):
    """The same rule on real commits, with the hook of the push."""

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for name in ("git/specifications.py", "git/pre-push.py", "progress.py"):
            self.write("tools/dev/" + name, (DEV / name).read_text())
        self.lists = {"todo": "docs/specifications/target/progress.md", "done": "docs/specifications/current/progress.md"}
        self.git("init", "-qb", "main")
        self.write(self.lists["todo"], HEAD + row("T01") + row("T02"))
        self.write(self.lists["done"], HEAD + row("D01"))
        for name in (TARGET, CURRENT):
            self.write(name, "one\n")
            self.write(str(Path(name).parent / "a.md"), "request")
        self.commit("Start\n\nSpecs: up to date - first commit")
        self.specs = runpy.run_path(str(self.root / "tools/dev/git/specifications.py"))

    def git(self, *args, check=True):
        return sp.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.invalid", "-c", "core.hooksPath=/dev/null", *args], cwd=self.root, capture_output=True, text=True, check=check).stdout.strip()

    def write(self, name, text):
        (self.root / name).parent.mkdir(parents=True, exist_ok=True)
        (self.root / name).write_text(text)

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-qm", message)
        return self.git("rev-parse", "HEAD")

    def pushed(self, tip, known="0" * 40, remote="origin", address="https://example.invalid/x"):
        return sp.run([sys.executable, "-IB", "tools/dev/git/pre-push.py", remote, address], cwd=self.root, input=f"refs/heads/x {tip} refs/heads/x {known}\n", capture_output=True, text=True)

    def test_a_merge_answers_for_what_its_resolution_adds(self):
        start = self.git("rev-parse", "HEAD")
        self.git("checkout", "-qb", "side")
        self.write("a.txt", "side")
        self.commit("Side")
        self.git("checkout", "-q", "main")
        self.write("b.txt", "main")
        self.commit("Main")
        self.git("merge", "-q", "--no-commit", "side")
        self.assertEqual(self.specs["staged"]("Merge"), [])
        self.write("app/src/change.php", "code")
        self.git("add", "-A")
        self.assertEqual(len(self.specs["staged"]("Merge")), 2)
        self.git("commit", "-qm", "Merge")
        tip = self.git("rev-parse", "HEAD")
        self.assertEqual(len(self.specs["committed"](tip)), 2)
        self.assertEqual(self.pushed(tip, start).returncode, 1)

    def test_a_reason_does_not_leave_with_another_message(self):
        self.write(CODE, "code")
        self.commit("Fix\n\nSpecs: up to date - part of T01, still open")
        hook = self.root / "hooks/commit-msg"
        self.write("hooks/commit-msg", f"""#!/bin/sh
exec {sys.executable} -IB -c 'import sys; sys.path.insert(0, "tools/dev/git"); import specifications as s; sys.exit("; ".join(s.staged(open(sys.argv[1]).read())) or 0)' "$1"
""")
        hook.chmod(0o755)
        self.git("add", "-A")
        self.commit("Hook")
        self.git("reset", "-q", "--soft", "HEAD^")
        self.git("reset", "-q")

        def ask(*words):
            return sp.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.invalid", "-c", f"core.hooksPath={hook.parent}", "commit", "-q", *words], cwd=self.root, capture_output=True, text=True).returncode
        self.assertEqual(ask("--amend", "-m", "Fix"), 1)
        self.write("README.md", "x")
        self.git("add", "README.md")
        self.assertEqual(ask("--amend", "-m", "Fix"), 1)  # Another file with it hides nothing.
        self.assertEqual(ask("--amend", "-m", "Fix\n\nSpecs: up to date - part of T01, still open"), 0)
        self.assertEqual(ask("--allow-empty", "-m", "Nothing"), 0)  # It holds nothing of the commit before.

    def test_only_the_same_remote_vouches_for_a_commit(self):
        self.git("remote", "add", "origin", "https://example.invalid/x")
        self.git("remote", "add", "other", "https://example.invalid/y")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.write(CODE, "code")
        tip = self.commit("Fix")
        self.git("update-ref", "refs/remotes/other/develop", tip)
        self.git("update-ref", "refs/remotes/origin/removed", tip)  # The trace of a branch that the remote may have removed.
        self.assertEqual(self.pushed(tip).returncode, 1)
        self.assertEqual(self.pushed("0" * 64).returncode, 0)
        self.assertEqual(self.pushed(tip, remote="https://example.invalid/y", address="https://example.invalid/y").returncode, 0)
        self.git("update-ref", "refs/remotes/origin/develop", tip)
        self.assertEqual(self.pushed(tip).returncode, 0)

    def test_the_push_judges_no_commit_older_than_the_lists(self):
        for path in self.lists.values():
            self.git("rm", "-q", path)
        self.git("commit", "-qm", "Without lists")
        self.write(CODE, "code")
        self.assertEqual(self.pushed(self.commit("Old"), self.git("rev-parse", "HEAD^")).returncode, 0)

    def test_two_requests_with_one_number_both_stay_in_a_merge(self):
        self.git("checkout", "-qb", "side")
        self.write(self.lists["todo"], HEAD + row("T01") + row("T02") + row("T03", "Du côté"))
        self.commit("Side")
        self.git("checkout", "-q", "main")
        self.write(self.lists["todo"], HEAD + row("T01") + row("T02") + row("T03", "Du principal"))
        self.commit("Main")
        self.git("merge", "-q", "--no-commit", "side", check=False)
        self.write(self.lists["todo"], HEAD + row("T01") + row("T02") + row("T03", "Du principal"))
        self.git("add", "-A")
        self.assertEqual(self.specs["staged"]("Merge"), ["two requests bear one number and only one is kept: T03"])
        self.write(self.lists["todo"], HEAD + row("T01") + row("T02") + row("T03", "Du principal") + row("T04", "Du côté"))
        self.git("add", "-A")
        self.assertEqual(self.specs["staged"]("Merge"), [])
        # A resolution that adds code moves an item, and a sentence beside the list moves none.
        for name in (TARGET, CURRENT):
            self.write(name, "two\n")
        self.write("app/src/new.php", "code")
        self.write(self.lists["done"], "A sentence.\n\n" + HEAD + row("D01"))
        self.git("add", "-A")
        self.git("commit", "-qm", "Merge")
        self.assertEqual(self.specs["committed"]("HEAD"), [])  # T04 is new on both sides.
        self.git("reset", "-q", "--soft", "HEAD^")

    def test_a_program_without_hooks_can_ask_for_the_chapters(self):
        for name in ("git/git-check.py", "git/acceptance.py"):
            self.write("tools/dev/" + name, (DEV / name).read_text())
        for name in ("spec-integrity.py", "knowledge.py"):
            self.write("tools/dev/" + name, "")
        self.commit("Tools")
        self.write("knowledges/x.json", "{}")
        self.git("add", "-A")
        ask = lambda *words: sp.run([sys.executable, "-IB", "tools/dev/git/git-check.py", "staged", *words], cwd=self.root, capture_output=True, text=True)
        self.assertEqual(ask().returncode, 0)
        self.assertIn("target and current did not change", ask("--chapters").stderr)
        for name in (TARGET, CURRENT):
            self.write(name, "two\n")
        self.git("add", "-A")
        self.assertEqual(ask("--chapters").returncode, 0)

    def test_a_reason_given_on_a_branch_is_not_asked_again_by_its_merge(self):
        self.git("checkout", "-qb", "side")
        self.write(self.lists["todo"], HEAD + row("T02"))
        self.commit("Drop\n\nSpecs: up to date - operator drops T01")
        self.git("checkout", "-q", "main")
        self.write("b.txt", "main")
        self.commit("Main")
        self.git("merge", "-q", "--no-ff", "-m", "Merge", "side")
        self.assertEqual(self.specs["committed"]("HEAD"), [])
        # A former reason that only speaks of an item gives up nothing.
        self.git("checkout", "-qb", "other")
        self.write("c.txt", "other")
        self.commit("Other\n\nSpecs: up to date - part of T02, still open")
        self.git("checkout", "-q", "main")
        self.write("d.txt", "main")
        self.commit("Main again")
        self.git("merge", "-q", "--no-commit", "--no-ff", "other")
        self.write(self.lists["todo"], HEAD)
        self.git("add", "-A")
        self.assertIn("disappeared from both lists: T02", self.specs["staged"]("Merge")[0])

    def test_git_merges_two_checked_changes_of_one_file_alone(self):
        lines = [f"line {n}\n" for n in range(40)]
        self.write(CODE, "".join(lines))
        self.commit("Code\n\nSpecs: up to date - part of T01")
        for branch, at in (("side", 2), ("main", 35)):
            self.git("checkout", "-q", *(["-b"] if branch == "side" else []), branch)
            text = (self.root / CODE).read_text().replace(f"line {at}\n", f"changed {at}\n")
            self.write(CODE, text)
            self.commit("Change\n\nSpecs: up to date - part of T01")
        self.git("merge", "-q", "--no-commit", "side")
        self.assertEqual(self.specs["staged"]("Merge"), [])
        self.git("commit", "-qm", "Merge")
        self.assertEqual(self.specs["committed"]("HEAD"), [])
        (self.root / CODE).write_text("another\n")  # What the resolution itself writes answers for itself.
        self.git("add", "-A")
        self.git("commit", "-q", "--amend", "-m", "Merge")
        self.assertEqual(len(self.specs["committed"]("HEAD")), 2)

    def test_a_new_title_on_one_side_is_no_second_request(self):
        self.git("checkout", "-qb", "side")
        self.write(self.lists["todo"], HEAD + row("T01", "Un autre titre") + row("T02"))
        self.commit("Side")
        self.git("checkout", "-q", "main")
        self.write("b.txt", "main")
        self.commit("Main")
        self.git("merge", "-q", "--no-ff", "-m", "Merge", "side")
        self.assertEqual(self.specs["committed"]("HEAD"), [])

    def test_a_proof_that_the_repository_does_not_hold_is_refused(self):
        self.git("rm", "-q", "docs/specifications/current/a.md")
        self.assertIn("does not hold the file that these items name: D01", self.specs["staged"]("Clean")[0])
        self.git("reset", "-q", "--hard")
        self.write(self.lists["todo"], HEAD + row("T02"))
        self.write(self.lists["done"], HEAD + row("D01") + row("T01").replace("a.md", "proof.md"))
        self.git("add", "-A")
        self.write("docs/specifications/current/proof.md", "only here")
        self.assertIn("does not hold the file that these items name: T01", self.specs["staged"]("Deliver")[0])
        self.git("add", "-A")
        self.assertEqual(self.specs["staged"]("Deliver"), [])

    def test_a_mode_is_no_change_of_a_chapter_and_a_first_commit_counts(self):
        self.write(CODE, "code")
        self.write(self.lists["todo"], HEAD + row("T02"))
        self.write(self.lists["done"], HEAD + row("D01") + row("T01"))
        for name in (TARGET, CURRENT):
            (self.root / name).chmod(0o755)
        self.git("add", "-A")
        self.assertEqual(self.specs["staged"]("Deliver"), ["the chapters of target and current did not change"])
        self.git("checkout", "-q", "--orphan", "alone")
        self.git("rm", "-qr", "--cached", "docs")
        self.git("commit", "-qm", "Alone")
        self.assertTrue(self.specs["committed"]("HEAD"))
        with self.assertRaisesRegex(ValueError, "git diff failed"):
            self.specs["names"]("nowhere", "HEAD")


class Versions(unittest.TestCase):
    tool = runpy.run_path(str(DEV / "versions.py"))

    def test_the_next_number(self):
        for now, kind, expected in (("v1.6.0-r1", "candidate", "v1.6.0-r2"), ("v1.6.0-r3", "stable", "v1.6.0"), ("v1.6.0", "patch", "v1.6.1-r1"),
                                    ("v1.6.1", "minor", "v1.7.0-r1"), ("v1.7.2", "major", "v2.0.0-r1")):
            self.assertEqual(self.tool["following"](now, kind), expected)
        with self.assertRaises(ValueError):
            self.tool["following"]("v1.6.0", "candidate")

    def test_what_a_merge_changes_by_itself_counts(self):
        with tempfile.TemporaryDirectory() as folder:
            root, place = Path(folder), Path(folder, "app/config")
            place.mkdir(parents=True)
            git = lambda *args: sp.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.invalid", *args], cwd=root, capture_output=True, text=True, check=True).stdout.strip()

            def commit(name, text, message):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text(text)
                git("add", "-A")
                git("commit", "-qm", message)
            git("init", "-qb", "main")
            commit("app/config/version.json", '{"version": "v1.0.0"}', "Start")
            commit("docker/Dockerfile", "one", "Container")
            git("checkout", "-qb", "side")
            commit("docker/Dockerfile", "two", "Side")
            git("checkout", "-q", "main")
            commit("docker/Dockerfile", "three", "Main")
            sp.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.invalid", "merge", "-q", "side"], cwd=root, capture_output=True)
            (root / "docker/Dockerfile").write_text("resolved")
            git("add", "-A")
            git("commit", "-qm", "Merge")
            tool = runpy.run_path(str(DEV / "versions.py"))
            tool["components"].__globals__["ROOT"] = root
            self.assertEqual(tool["components"]("HEAD")["conteneur"]["commit"], git("rev-parse", "HEAD")[:8])
            # A side whose sources were put aside changed nothing of the present ones.
            kept = git("rev-parse", "HEAD")[:8]
            git("checkout", "-qb", "aside")
            commit("docker/Dockerfile", "dropped", "Aside")
            git("checkout", "-q", "main")
            commit("a.txt", "x", "Other")
            git("merge", "-q", "-s", "ours", "-m", "Keep ours", "aside")
            self.assertEqual(tool["components"]("HEAD")["conteneur"]["commit"], kept)
            self.assertEqual(tool["version_at"](git("rev-list", "--max-parents=0", "HEAD")), "v1.0.0")
            git("rm", "-q", "app/config/version.json")
            git("commit", "-qm", "No file")
            self.assertIsNone(tool["version_at"]("HEAD"))

    def test_git_follows_the_same_rule_as_the_owner_of_a_file(self):
        names = specs.git("ls-files", "-z").stdout.split("\0")[:-1]
        for name in ("échange", "site", "écriture", "conteneur", "outils"):
            listed = specs.git("ls-files", "-z", "--", *self.tool["places"](name)).stdout.split("\0")[:-1]
            self.assertEqual(listed, [p for p in names if self.tool["owner"](p) == name], name)

    def test_a_wrong_command_writes_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            tool, held = Path(folder, "tools/dev/versions.py"), Path(folder, "app/config/version.json")
            for path in (tool, held):
                path.parent.mkdir(parents=True)
            tool.write_bytes((DEV / "versions.py").read_bytes())
            held.write_text('{"version": "v1.6.0-r1"}')
            for words in (("candidate", "typo"), ("candidate", "--json"), ("nothing",)):
                self.assertEqual(sp.run([sys.executable, "-IB", str(tool), "next", *words], capture_output=True).returncode, 1, words)
                self.assertEqual(held.read_text(), '{"version": "v1.6.0-r1"}')
            self.assertEqual(sp.run([sys.executable, "-IB", str(tool), "next"], capture_output=True).returncode, 0)
            self.assertIn("v1.6.0-r2", held.read_text())

    def test_every_source_has_one_component(self):
        names = specs.git("ls-files").stdout.splitlines()
        self.assertGreater(len(names), 500)
        self.assertEqual([p for p in names if self.tool["owner"](p) == "sans composant"], [])
        for path, name in (("app/bin/knowledge_exchange.py", "échange"), ("app/src/PrivateV1/PageHttp.php", "site"), ("app/bin/catalogue.php", "site"),
                           ("app/skills/self-review/SKILL.md", "écriture"), ("app/config/version.json", None), ("docs/README.md", None), ("docker/Dockerfile", "conteneur")):
            self.assertEqual(self.tool["owner"](path), name, path)


class Lists(unittest.TestCase):
    def test_the_lists_of_the_project_are_whole(self):
        tool = runpy.run_path(str(DEV / "progress.py"))
        todo, done = tool["checked"]()
        self.assertGreater(len(done), 49)
        self.assertTrue(all(row["version"] for row in done))

    def test_a_cut_between_the_two_lists_is_finished_by_the_same_command(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name, text in (("a.md", "x"), ("target.md", HEAD + row("T01") + row("T02")), ("current.md", HEAD.replace("Request", "Proof") + row("D01") + row("T01"))):
                (root / name).write_text(text)
            tool = runpy.run_path(str(DEV / "progress.py"))
            tool["finished"].__globals__.update(ROOT=root, LISTS=dict(todo="target.md", done="current.md"))
            self.assertFalse(tool["finished"](["done", "T02", "a.md"]))
            self.assertFalse(tool["finished"](["done", "T01", "other.md"]))
            self.assertTrue(tool["finished"](["done", "T01", str(root / "a.md")]))
            todo, done = tool["checked"]()
            self.assertEqual(([r["id"] for r in todo], [r["id"] for r in done]), (["T02"], ["D01", "T01"]))

    def test_a_cut_is_not_mistaken_for_two_requests_with_one_number(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name, text in (("a.md", "x"), ("b.md", "x"), ("target.md", HEAD + row("T29", "Beta")), ("current.md", HEAD + row("T29", "Alpha"))):
                (root / name).write_text(text)
            tool = runpy.run_path(str(DEV / "progress.py"))
            tool["finished"].__globals__.update(ROOT=root, LISTS=dict(todo="target.md", done="current.md"))
            tool["finished"](["done", "T29", "a.md"])
            self.assertIn("Beta", (root / "target.md").read_text())
            with self.assertRaisesRegex(SystemExit, "written twice: T29"):
                tool["checked"]()
            # Both even bear one title: once committed, that is no cut.
            (root / "target.md").write_text(HEAD + row("T29", "Alpha").replace("(a.md)", "(b.md)"))
            for words in (("init", "-qb", "main"), ("add", "-A"), ("-c", "user.name=T", "-c", "user.email=t@example.invalid", "-c", "core.hooksPath=/dev/null", "commit", "-qm", "Both")):
                sp.run(["git", *words], cwd=root, check=True, capture_output=True)
            tool["finished"](["done", "T29", "a.md"])
            self.assertIn("b.md", (root / "target.md").read_text())

    def test_what_is_written_is_always_read_again(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ("tools/dev/progress.py", "app/config/version.json"):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_bytes((DEV.parents[1] / name).read_bytes())
            lists = [root / "docs/specifications/target/progress.md", root / "docs/specifications/current/progress.md"]
            for path, text in zip(lists, (HEAD + row("T01") + row("T02"), HEAD + row("D01"))):
                path.parent.mkdir(parents=True)
                path.write_text(text)
                (path.parent / "a.md").write_text("x")
            proof = root / "docs/proof (test) [é].md"
            proof.write_text("x")

            def ask(*args, cwd=root):
                return sp.run([sys.executable, "-IB", str(root / "tools/dev/progress.py"), *args], cwd=cwd, capture_output=True, text=True)
            self.assertEqual(ask("done", "T01", "docs/proof (test) [é].md").returncode, 0)
            self.assertIn("66 % · 2 faits + 1 à faire = 3", ask().stdout.splitlines()[0])
            self.assertEqual(ask("done", "T01", str(proof)).returncode, 0)  # Its answer was lost, so the same command says the same.
            for wrong in (("add", "Lire", " ", "docs/proof (test) [é].md"), ("add", "Lire", "a | b", "docs/proof (test) [é].md"), ("add", "Lire", "Un", "../x.md"), ("add", "Lire", "Un", "docs")):
                self.assertEqual(ask(*wrong).returncode, 1, wrong)
            self.assertEqual(ask("add", "Lire", "Deux\nlignes", str(proof), cwd=root / "docs").returncode, 0)
            self.assertIn("| T03 | Lire | Deux lignes | ", lists[0].read_text())
            # Several at the same time lose nothing.
            running = [sp.Popen([sys.executable, "-IB", str(root / "tools/dev/progress.py"), "add", "Lire", f"Point {n}", str(proof)], stdout=sp.DEVNULL, stderr=sp.DEVNULL) for n in range(6)]
            self.assertEqual([one.wait() for one in running], [0] * 6)
            self.assertEqual(sorted(line[2:5] for line in lists[0].read_text().splitlines() if line.startswith("| T")), [f"T{n:02}" for n in range(2, 10)])

    def test_an_unreadable_line_is_never_skipped(self):
        with self.assertRaisesRegex(ValueError, "unreadable line"):
            runpy.run_path(str(DEV / "progress.py"))["rows"](HEAD + "| T01 | Lire | Un point |\n", "todo")
        with self.assertRaisesRegex(ValueError, "unreadable line"):
            runpy.run_path(str(DEV / "progress.py"))["rows"](HEAD + row("T01").replace("| T01", "|  T01"), "todo")
        for wrong in (row("T01")[2:], row("t01"), row("T0l"), "A sentence after the list.\n", row("T01", version="1.6..0")):
            with self.assertRaisesRegex(ValueError, "unreadable line"):
                runpy.run_path(str(DEV / "progress.py"))["rows"](HEAD + wrong, "todo")
        with self.assertRaisesRegex(ValueError, "no version"):  # What is delivered always belongs to a version.
            runpy.run_path(str(DEV / "progress.py"))["rows"](HEAD + row("T01", version=""), "done")


if __name__ == "__main__":
    unittest.main()

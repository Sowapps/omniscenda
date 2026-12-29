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
        for names in (["app/tests/x.py"], ["docs/project/README.md"], ["tools/dev/progress.py"], ["app/manual/x.md"], ["app/config/version.json"]):
            self.assertEqual(self.refused(names), [], names)
        self.assertTrue(self.refused(["app/skills/self-review/SKILL.md"]))  # A skill is what an agent follows.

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
        self.assertTrue(self.specs["staged"]("Fix"))
        self.assertEqual(self.specs["staged"]("Fix\n\nSpecs: up to date - part of T01, still open"), [])

    def test_only_the_same_remote_vouches_for_a_commit(self):
        self.git("remote", "add", "origin", "https://example.invalid/x")
        self.git("remote", "add", "other", "https://example.invalid/y")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.write(CODE, "code")
        tip = self.commit("Fix")
        self.git("update-ref", "refs/remotes/other/topic", tip)
        self.assertEqual(self.pushed(tip).returncode, 1)
        self.assertEqual(self.pushed(tip, remote="https://example.invalid/y", address="https://example.invalid/y").returncode, 0)
        self.git("update-ref", "refs/remotes/origin/topic", tip)
        self.assertEqual(self.pushed(tip).returncode, 0)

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
        before = (DEV.parents[1] / "app/config/version.json").read_bytes()
        done = sp.run([sys.executable, "-IB", str(DEV / "versions.py"), "next", "candidate", "typo"], capture_output=True)
        self.assertEqual((done.returncode, (DEV.parents[1] / "app/config/version.json").read_bytes()), (1, before))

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
            self.assertIn("50 %", ask().stdout.splitlines()[0] + " 50 %")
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


if __name__ == "__main__":
    unittest.main()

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
        # Another order or another sentence above the list moves nothing.
        self.assertEqual(len(self.refused(both, todo="Text\n\n" + HEAD + row("T02") + row("T01"))), 1)

    def test_the_way_out_needs_its_reason(self):
        self.assertEqual(self.refused([CODE], "Fix\n\nSpecs: up to date - part of T01, still open"), [])
        for message in ("Specs: up to date", "Specs: up to date - ", "Specs: up to date - ok", "the Specs: up to date - because it is so"):
            self.assertTrue(self.refused([CODE], message), message)

    def test_what_is_no_product_needs_nothing(self):
        for names in (["app/tests/x.py"], ["docs/project/README.md"], ["tools/dev/progress.py"], ["app/manual/x.md"], ["app/config/version.json"]):
            self.assertEqual(self.refused(names), [], names)
        self.assertTrue(self.refused(["app/skills/self-review/SKILL.md"]))  # A skill is what an agent follows.

    def test_a_repository_without_lists_keeps_the_former_rule(self):
        self.assertEqual(specs.problems([CODE, TARGET, CURRENT], "Old", {"todo": "", "done": ""}, {"todo": "", "done": ""}), [])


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

    def test_every_source_has_one_component(self):
        names = specs.git("ls-files").stdout.splitlines()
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

    def test_an_unreadable_line_is_never_skipped(self):
        with self.assertRaisesRegex(ValueError, "unreadable line"):
            runpy.run_path(str(DEV / "progress.py"))["rows"](HEAD + "| T01 | Lire | Un point |\n", "todo")


if __name__ == "__main__":
    unittest.main()

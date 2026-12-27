"""Verify both catalogue formats, reversible CLI migration and staged reads."""
import os
import posixpath
import re
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[3]
TOOL = ROOT / "tools/dev/knowledge.py"
K = runpy.run_path(str(TOOL))
LUNE = "article-914d763e7e371008c1d8bc66"


def write_fixture(root, files):
    for name, value in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value)


def copy_tools(root):
    # The names of the domains come with the tools, or the same page would have another title.
    needed = ("app/src/PrivateV1/PageComposition.php", "app/catalogue/placements.tsv")
    write_fixture(root, {name: (ROOT / name).read_bytes() for name in needed})
    names = ("knowledge.py", "knowledge-navigation.py", "catalogue-delivery.py")
    write_fixture(root, {f"tools/dev/{name}": TOOL.with_name(name).read_bytes() for name in names})
    write_fixture(root, {f"app/bin/catalogue_{name}.py": (ROOT / f"app/bin/catalogue_{name}.py").read_bytes()
                         for name in ("tree", "navigation", "delivery")})


class Reference(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reference = K["scan"](ROOT / "knowledges")
        cls.app, cls.entries = K["read_catalogue"](ROOT / "app/catalogue")
        index = K["decode"](cls.reference["index.json"])
        names = {identity: name for name, identity, _, _ in index["entries"]}
        cls.data = K["render"](cls.entries, cls.app["omniscenda.json"], names)
        cls.index = K["decode"](cls.data["index.json"])["entries"]

    def run_cli(self, cwd, *args, success=True, env=None):
        result = subprocess.run([sys.executable, "-IB", "tools/dev/knowledge.py", *args],
                                cwd=cwd, env=env, capture_output=True, text=True)
        if success:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout)
        return result

    def test_roundtrip(self):
        self.assertEqual(K["compile_tree"](self.reference), self.app)
        self.assertEqual(K["decode"](self.data["index.json"])["format"], 1)
        self.assertEqual(K["compile_tree"](self.data), self.app)
        self.assertEqual(len(self.index) + 2, len(self.app))
        self.assertIn("omniscenda/README.en.md", self.data)
        self.assertIn("omniscenda/README.md", self.data)

    def test_article_headings_and_names(self):
        article = K["decode"](self.app["knowledges/" + self.index[0][2]])["article"]
        article["lead"] += "\n\n## Nested"
        article["sections"][0]["text"] += "\n\n## Another\n\n\\## Literal"
        self.assertEqual(K["join_article"](K["split_article"](article), ""), article)
        raw = self.app["omniscenda.json"]
        a, b = ("article-" + c * 24 for c in "ab")
        record = dict(article=article, versions=[], history=[])
        records = {a: ("a.json", record), b: ("b.json", record)}
        name = K["folder"](article["title"], b, set())
        output = K["render"](records, raw, {b: name})
        index = K["decode"](output["index.json"])
        self.assertEqual(index["format"], 1)
        self.assertEqual({i: n for n, i, _, _ in index["entries"]}, {b: name, a: name + "-" + a})

    def test_bilingual_closed_schema(self):
        for field in (None, "facts", "sections", "sources"):
            data = K["decode"](self.app["omniscenda.json"])
            target = data if not field else data[field] if field == "sources" else data[field][0]
            target["internal"] = "Excluded note"
            with self.assertRaises(ValueError):
                K["project_files"](K["encode"](data))

    def test_lost_parts(self):
        for suffix in ("metadata.json", "sources.json", "relations.json", "history.json", "README.md"):
            with self.subTest(suffix=suffix), self.assertRaises((ValueError, KeyError)):
                files = self.data.copy()
                del files[self.index[0][0] + "/" + suffix]
                K["compile_tree"](files)

    def test_corruption(self):
        for path, replacement in (("index.json", b'{"format": 1, "format": 1}'),
                                  ("omniscenda/README.en.md", b"Missing\n"),
                                  ("private.bin", b"unexpected")):
            with self.subTest(path=path), self.assertRaises(ValueError):
                K["compile_tree"]({**self.data, path: replacement})

    def test_relation_target(self):
        path = next(p for p, b in self.data.items()
                    if p.endswith("relations.json") and "/revisions/" not in p and K["decode"](b))
        rel = K["decode"](self.data[path])
        rel[0]["target"] = "article-" + "0" * 24
        with self.assertRaisesRegex(ValueError, "Missing current relation"):
            K["compile_tree"]({**self.data, path: K["encode"](rel)})

    def test_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "build"
            write = K["write_once"]
            write(out, {"omniscenda.json": self.app["omniscenda.json"]})
            inode = (out / "omniscenda.json").stat().st_ino
            write(out, self.app)
            write(out, self.app)
            self.assertEqual(inode, (out / "omniscenda.json").stat().st_ino)
            self.assertEqual(K["scan"](out), self.app)
            with self.assertRaises(ValueError):
                write(out, {**self.app, "omniscenda.json": b"changed"})
            (out / "extra").symlink_to(out / "omniscenda.json")
            with self.assertRaises(OSError):
                K["scan"](out)

    def test_dossier(self):
        dossier = K["dossier"]
        self.assertEqual(dossier(LUNE, 1), f"91/{LUNE}")
        self.assertEqual(dossier(LUNE, 4), f"91/4d/76/3e/{LUNE}")
        self.assertEqual(dossier(LUNE, 5), f"91/4d/76/3e/7e/{LUNE}")
        self.assertEqual(dossier(LUNE, 6), f"91/4d/76/3e/7e/37/{LUNE}")
        self.assertEqual(dossier(LUNE, 12), f"91/4d/76/3e/7e/37/10/08/c1/d8/bc/66/{LUNE}")

    def assert_format_two(self, files, depth):
        index = K["decode"](files["index.json"])
        self.assertEqual(index.keys(), {"format", "depth", "entries", "groups"})
        self.assertEqual(index["format"], 2)
        self.assertIs(type(index["depth"]), int)
        self.assertEqual(index["depth"], depth)
        self.assertIsInstance(index["entries"], list)
        self.assertEqual(len(index["entries"]), len(self.index))
        self.assertIsInstance(index["groups"], dict)
        self.assertEqual(index["groups"].keys(), self.entries.keys())
        self.assertNotIn(b'"title":', files["index.json"])
        self.assertEqual({identity: (filename, order) for _, identity, filename, order in index["entries"]},
                         {identity: (filename, order) for _, identity, filename, order in self.index})
        self.assertEqual(index["entries"], self.index)
        for _, identity, _, _ in index["entries"]:
            with self.subTest(identity=identity):
                path = K["dossier"](identity, depth)
                self.assertIn(f"{path}/record.json", files)
                self.assertIn(f"{path}/README.md", files)
                self.assertIn(f"{path}/history.json", files)
                for article in self.entries[identity][1]["versions"]:
                    revision = f"{path}/revisions/{article['revision']}"
                    self.assertIn(f"{revision}/record.json", files)
                    self.assertIn(f"{revision}/README.md", files)
        self.assertEqual({p: b for p, b in files.items() if p.startswith("omniscenda/")},
                         {p: b for p, b in self.data.items() if p.startswith("omniscenda/")})
        self.assertEqual(K["compile_tree"](files), self.app)
        return index["groups"]

    def test_migration_depths_and_legacy_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            copy_tools(cwd)
            write_fixture(cwd / "legacy", self.data)
            self.run_cli(cwd, "migrate", "--source", "legacy", "--output", "depth-4")
            depth_four = K["scan"](cwd / "depth-4")
            groups = self.assert_format_two(depth_four, 4)
            for before, after in ((4, 5), (5, 6), (6, 4)):
                source, output = f"depth-{before}", f"depth-{after}"
                with self.subTest(before=before, after=after):
                    self.run_cli(cwd, "migrate", "--source", source, "--output", output, "--depth", str(after))
                    migrated = K["scan"](cwd / output)
                    self.assertEqual(self.assert_format_two(migrated, after), groups)
            self.assertEqual(K["scan"](cwd / "depth-4"), depth_four)
            self.assertEqual(K["scan"](cwd / "legacy"), self.data)
            self.run_cli(cwd, "migrate", "--source", "depth-6", "--output", "rollback", "--legacy")
            rollback = K["scan"](cwd / "rollback")
            self.assertEqual(rollback, self.data)
            self.assertEqual(K["compile_tree"](rollback), self.app)
            self.run_cli(cwd, "build", "--source", "depth-6", "--output", "built")
            self.assertEqual(K["catalogue"](cwd / "built"), self.app)
            self.assertEqual(K["scan"](cwd / "built"), K["application_files"](K["scan"](cwd / "depth-6")))
            self.run_cli(cwd, "check", "--source", "depth-6", "--catalogue", "built")

    def test_migration_preserves_homonyms(self):
        _, template = self.entries[LUNE]
        a = "article-aaaaaaaaaaaaaaaaaaaaaaaa"
        b = "article-aaaaaaaaaaaabbbbbbbbbbbb"
        entries = {}
        for suffix, identity in (("a", a), ("b", b)):
            slug = f"homonym-{suffix}"
            article = dict(template["article"], id=identity, slug=slug, relations=[])
            event = dict(template["history"][-1], id=identity, op="publish")
            entries[identity] = slug + ".json", dict(article=article, versions=[], history=[event])
        legacy = K["render"](entries, self.app["omniscenda.json"])
        expected = K["compile_tree"](legacy)
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            copy_tools(cwd)
            write_fixture(cwd / "legacy", legacy)
            self.run_cli(cwd, "migrate", "--source", "legacy", "--output", "candidate")
            migrated = K["scan"](cwd / "candidate")
        rows = K["decode"](migrated["index.json"])["entries"]
        self.assertEqual(rows, K["decode"](legacy["index.json"])["entries"])
        for identity in (a, b):
            self.assertIn(f"aa/aa/aa/aa/{identity}/record.json", migrated)
        self.assertEqual(K["compile_tree"](migrated), expected)

    def test_migration_refuses_divergence(self):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            copy_tools(cwd)
            write_fixture(cwd / "legacy", self.data)
            for depth in ("0", "13", "4.0"):
                with self.subTest(depth=depth):
                    self.run_cli(cwd, "migrate", "--source", "legacy", "--output", "rejected",
                                 "--depth", depth, success=False)
                    self.assertFalse((cwd / "rejected").exists())
            divergent = {"index.json": b"Existing divergent output\n"}
            write_fixture(cwd / "divergent", divergent)
            self.run_cli(cwd, "migrate", "--source", "legacy", "--output", "divergent", success=False)
            self.assertEqual(K["scan"](cwd / "divergent"), divergent)
            self.run_cli(cwd, "migrate", "--source", "legacy", "--output", "candidate")
            candidate = K["scan"](cwd / "candidate")
            dossier = K["dossier"](LUNE, 4)
            index = K["decode"](candidate["index.json"])
            bad_fields = {"entries": [*index["entries"], index["entries"][0]],
                          "groups": {**index["groups"], LUNE: {"title": "Duplicate title"}},
                          "depth": 4.0}
            for field, value in bad_fields.items():
                with self.subTest(field=field), self.assertRaises(ValueError):
                    invalid = K["encode"]({**index, field: value})
                    K["compile_tree"]({**candidate, "index.json": invalid})
            for name in ("record.json", "history.json", "revisions/1/record.json", "revisions/1/README.md"):
                with self.subTest(missing=name), self.assertRaises((ValueError, KeyError)):
                    incomplete = candidate.copy()
                    del incomplete[f"{dossier}/{name}"]
                    K["compile_tree"](incomplete)
            path = cwd / "candidate" / dossier / "README.md"
            path.write_bytes(path.read_bytes() + b"Divergent generated Markdown\n")
            self.run_cli(cwd, "migrate", "--source", "candidate", "--output", "rejected",
                         "--legacy", success=False)
            self.assertFalse((cwd / "rejected").exists())

    def test_reading_journey(self):
        index = K["decode"](self.reference["index.json"])
        self.assertEqual((index["format"], index["depth"]), (2, K["DEFAULT_DEPTH"]))

        def links(page):
            body = self.reference[page].decode()
            result = set()
            for link in re.findall(r"(?<!\\)\]\(([^)]+)\)", body):
                target = posixpath.normpath(posixpath.join(posixpath.dirname(page), link))
                if target == "../tools/dev/knowledge.md":
                    self.assertTrue(TOOL.with_suffix(".md").is_file())
                else:
                    self.assertIn(target, self.reference, f"Broken link from {page}")
                    result.add(target)
            return result

        for name in self.reference:
            if name.endswith(".md"):
                links(name)
        domains = {p for p in links("README.md") if p.startswith("navigation/")}
        topics = {q for p in domains for q in links(p) if q.startswith("navigation/")}
        subjects = {q for p in topics for q in links(p) if not q.startswith("navigation/")}
        self.assertEqual(subjects, {K["dossier"](i, index["depth"]) + "/README.md" for i in self.entries})
        for identity, (_, row) in self.entries.items():
            path = K["dossier"](identity, index["depth"]) + "/README.md"
            body = self.reference[path].decode()
            self.assertIn("## Sources", body)
            self.assertIn("README.md", links(path))
            for previous in row["versions"]:
                old = K["revision_path"](posixpath.dirname(path) + "/", previous["revision"]) + "README.md"
                retained = {s["id"] for s in row["article"]["sources"]}
                earlier = {s["id"] for s in previous["sources"]}
                if earlier - retained:
                    self.assertNotIn(old, links(path))
                    self.assertIn("Historique (JSON)", body)
                    self.assertIn(old, self.reference)
                else:
                    self.assertIn(old, links(path))
                self.assertIn(path, links(old))
        moon = self.entries[LUNE][1]["article"]
        article = self.reference[K["dossier"](LUNE, index["depth"]) + "/README.md"].decode()
        previous = K["dossier"](LUNE, index["depth"]) + "/revisions/1/README.md"
        self.assertIn("1 737,4 km", self.reference[previous].decode())
        self.assertIn("Articles liés", self.reference[previous].decode())
        for alias in ("mercure", "washington-monument"):
            key = next(i for name, i, *_ in index["entries"] if name == alias)
            page = K["dossier"](key, index["depth"]) + "/revisions/1/README.md"
            self.assertIn("Référence remplacée", self.reference[page].decode())
        self.assertIn(moon["lead"], article)
        self.assertIn(moon["sections"][0]["text"], article)

    def test_reimport_and_targeted_correction(self):
        entries, project, names, depth, groups, assets = K["reference"](self.reference)
        filename, old = entries[LUNE]
        revision = old["article"]["revision"] + 1
        updated = dict(old, article=dict(old["article"], revision=revision, lead="Correction de démonstration."),
                       versions=[*old["versions"], old["article"]],
                       history=[*old["history"], dict(old["history"][-1], op="correct", revision=revision)])
        candidate = {**entries, LUNE: (filename, updated)}
        K["check_reimport"](entries, candidate)
        K["check_reimport"](candidate, candidate)
        with self.assertRaises(ValueError):
            K["check_reimport"](candidate, entries)
        with self.assertRaises(ValueError):
            K["check_reimport"](entries, {LUNE: ("other.json", old)})
        truncated = dict(updated, versions=updated["versions"][1:], history=updated["history"][1:])
        partial = {**entries, LUNE: (filename, truncated)}
        for declaration in (None, {LUNE: [2]}, {LUNE: [True]}):
            with self.assertRaisesRegex(ValueError, "omissions"):
                K["check_reimport"](entries, partial, declaration)
        K["check_reimport"](entries, partial, {LUNE: [1]})
        changed = K["render"](candidate, project, names, depth=depth, groups=groups, assets=assets)
        prefix = K["dossier"](LUNE, depth) + "/"
        delta = {key for key in changed.keys() | self.reference.keys() if changed.get(key) != self.reference.get(key)}
        self.assertTrue(delta and all(path.startswith(prefix) for path in delta))
        self.assertEqual(K["compile_tree"](changed), K["projection"](candidate, project))

    def test_optional_assets(self):
        data = bytes(range(256))
        assets = {LUNE: {"sample.bin": data, "index.json": K["encode"]({"sample.bin": K["DELIVERY"]["sha"](data)})}}
        entries, project, names, depth, groups, _ = K["reference"](self.reference)
        files = K["render"](entries, project, names, depth=depth, groups=groups, assets=assets)
        self.assertEqual(K["compile_tree"](files), self.app)
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            copy_tools(cwd)
            write_fixture(cwd / "before", files)
            self.run_cli(cwd, "migrate", "--source", "before", "--depth", "6", "--output", "after")
            self.assertEqual(K["reference"](K["scan"](cwd / "after"))[-1], assets)
            self.run_cli(cwd, "migrate", "--source", "before", "--legacy", "--output", "lost", success=False)
            self.assertFalse((cwd / "lost").exists())
        root = K["dossier"](LUNE, depth) + "/assets/"
        for name in ("extra.bin", "sample.bin"):
            with self.assertRaises(ValueError):
                K["compile_tree"]({**files, root + name: b"bad"})
        del files[root + "sample.bin"]
        with self.assertRaises(KeyError):
            K["compile_tree"](files)

    def test_index_only(self):
        for format_number in (1, 2):
            with self.subTest(format=format_number), tempfile.TemporaryDirectory() as tmp:
                self.assert_index_only(Path(tmp), format_number)

    def assert_index_only(self, cwd, format_number):
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)

        def git(*args):
            subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True)

        copy_tools(cwd)
        if format_number == 1:
            write_fixture(cwd / "knowledges", self.data)
        else:
            write_fixture(cwd / "legacy", self.data)
            self.run_cli(cwd, "migrate", "--source", "legacy", "--output", "knowledges")
        write_fixture(cwd / "app/catalogue", K["application_files"](K["scan"](cwd / "knowledges")))
        git("init", "--template=")
        git("add", "knowledges", "app/catalogue")

        source = cwd / "knowledges/index.json"
        installed = cwd / "app/catalogue/omniscenda.json"
        source_bytes, installed_bytes = source.read_bytes(), installed.read_bytes()
        source.write_bytes(b"Unstaged source\n")
        installed.write_bytes(b"Unstaged projection\n")
        self.run_cli(cwd, "check", "--staged", env=env)
        git("add", "app/catalogue/omniscenda.json")
        source.write_bytes(source_bytes)
        installed.write_bytes(installed_bytes)
        self.run_cli(cwd, "check", env=env)
        result = self.run_cli(cwd, "check", "--staged", env=env, success=False)
        self.assertIn("Projection differs at omniscenda.json", result.stderr)

        source.write_bytes(b"Invalid staged index\n")
        git("add", "knowledges/index.json", "app/catalogue/omniscenda.json")
        source.write_bytes(source_bytes)
        self.run_cli(cwd, "check", "--staged", env=env, success=False)


if __name__ == "__main__":
    unittest.main()

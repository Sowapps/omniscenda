"""Verify lossless source expansion, negative cases, replay and the Git index."""
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[3]
TOOL = ROOT / "tools/dev/knowledge.py"
K = runpy.run_path(str(TOOL))


class Reference(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = K["scan"](ROOT / "knowledges")
        cls.app = K["catalogue"](ROOT / "app/catalogue")
        cls.index = K["decode"](cls.data["index.json"])["entries"]

    def test_roundtrip(self):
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
        rows = K["decode"](output["index.json"])["entries"]
        self.assertEqual({i: n for n, i, _, _ in rows}, {b: name, a: name + "-" + a})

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

    def test_index_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            env = {k:v for k,v in os.environ.items() if not k.startswith("GIT_")}
            env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
            def git(*args):
                subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True)
            git("init", "--template=")
            for name in ("tools/dev/knowledge.py", "tools/dev/catalogue-delivery.py"):
                p = cwd / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes((ROOT / name).read_bytes())
            for base, files in (("knowledges", self.data), ("app/catalogue", self.app)):
                for name, value in files.items():
                    p = cwd / base / name
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_bytes(value)
            command = [sys.executable, "-IB", "tools/dev/knowledge.py", "check", "--staged"]
            git("add", "knowledges", "app/catalogue")
            path = cwd / "knowledges" / self.index[0][0] / "README.md"
            old = path.read_bytes()
            path.write_bytes(old.replace(b"\n\n", b"\n\nChanged ", 1))
            subprocess.run(command, cwd=cwd, env=env, check=True)
            git("add", str(path))
            path.write_bytes(old)
            result = subprocess.run(command, cwd=cwd, env=env, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"Projection differs", result.stderr)


if __name__ == "__main__":
    unittest.main()

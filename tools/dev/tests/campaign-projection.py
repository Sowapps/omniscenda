"""Exercise campaign projection on disposable copies of both catalogue trees."""

import base64
from copy import deepcopy
import os
from pathlib import Path
import runpy
from shutil import copytree
import subprocess
from tempfile import TemporaryDirectory
import unittest
import zlib
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[3]
PROJECTION = runpy.run_path(str(ROOT / "tools/dev/campaign-projection.py"))
FIXTURES = runpy.run_path(str(Path(__file__).with_name("catalogue-delivery.py")))
K = PROJECTION["KNOWLEDGE"]
D = PROJECTION["DELIVERY"]
project = PROJECTION["project"]
entry, snapshot = FIXTURES["entry"], FIXTURES["snapshot"]
FIRST, SECOND, THIRD = (FIXTURES[name] for name in ("FIRST", "SECOND", "THIRD"))
GROUP = "philosophy/epistemology"
FIRST_PATH = "knowledges/" + K["dossier"](FIRST, 4)
THIRD_PATH = "knowledges/" + K["dossier"](THIRD, 4)


def advance(previous, **changes):
    head = previous["article"]
    revision = head["revision"] + 1
    article = {**head, **changes, "revision": revision}
    event = dict(previous["history"][-1], revision=revision, op="correct")
    return dict(article=article, versions=[*previous["versions"], head],
                history=[*previous["history"], event])


def relation(target):
    return dict(kind="related", target=target, label="Related subject", refs=["source-1"])


class CampaignProjection(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.first = entry(FIRST)
        self.other = entry(SECOND)
        self.first["history"][0]["op"] = "publish"
        # Exercise noncanonical field order at both the entry and revision levels.
        self.first = dict(history=self.first["history"], article=self.first["article"], versions=[])
        self.generate()

    def generate(self, *, assets=None, project_raw=None):
        entries = {FIRST: ("first.json", self.first), SECOND: ("other.json", self.other)}
        if project_raw is None:
            project_raw = (ROOT / "app/catalogue/omniscenda.json").read_bytes()
        source = K["render"](entries, project_raw, {FIRST: "prior-alias", SECOND: "other"},
                             depth=4, groups={FIRST: GROUP, SECOND: "science/other"}, assets=assets)
        self.apply({"knowledges/" + name: raw for name, raw in source.items()})
        self.apply({"app/catalogue/" + name: raw for name, raw in K["application_files"](source).items()})
        self.apply({"app/catalogue/questions.tsv": b"Independent research backlog\n"})

    def apply(self, delta):
        for name, data in delta.items():
            path = self.root / name
            if data is None:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)

    def checked_project(self, public, scope, groups=None, omissions=None):
        before = K["scan"](self.root)
        args = (public, scope, {} if groups is None else groups, {} if omissions is None else omissions)
        original_args = deepcopy(args)
        try:
            delta = project(self.root, *args)
            self.assertEqual(delta, project(self.root, *args, mode="full"))
            return delta
        finally:
            self.assertEqual(K["scan"](self.root), before)
            self.assertEqual(args, original_args)

    def allow(self, action, filename="first.json"):
        raw = (self.root / "app/catalogue/knowledges" / filename).read_bytes()
        return dict(action=action, expected=D["sha"](raw))

    def verify_installation(self):
        source = K["scan"](self.root / "knowledges")
        installed = K["installed_files"](self.root / "app/catalogue")
        self.assertEqual(K["application_files"](source), installed)
        self.assertEqual((self.root / "app/catalogue/questions.tsv").read_bytes(),
                         b"Independent research backlog\n")
        return source, installed

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", *args],
            cwd=self.root, env={"PATH": os.environ["PATH"], "GIT_CONFIG_GLOBAL": os.devnull,
                                "GIT_CONFIG_NOSYSTEM": "1"}).decode().strip()

    def commit_baseline(self):
        self.git("add", ".")
        self.git("commit", "--quiet", "-m", "Disposable projection baseline")
        return self.git("rev-parse", "HEAD")

    def test_pinned_projection_validates_both_copies_and_ignores_worktree_edits(self):
        self.other["article"]["relations"] = [relation(FIRST)]
        self.other = advance(self.other, relations=[])
        attachment = b"Verified repository-only asset"
        self.generate(assets={FIRST: {"sample.bin": attachment,
                                     "index.json": K["encode"]({"sample.bin": D["sha"](attachment)})}})
        args = (snapshot(advance(self.first, title="Corrected title")), {FIRST: self.allow("upsert")}, {}, {})
        self.git("init", "--quiet", "--template=", "--initial-branch=benchmark")
        base = self.commit_baseline()
        installed = self.root / f"app/catalogue/markdown/{SECOND}.1.en.md"
        installed.write_bytes(installed.read_bytes() + b"Divergent working copy\n")
        project_commit = PROJECTION["project_commit"]
        expected = project_commit(self.root, base, *args, mode="full")
        self.assertEqual(project_commit(self.root, base, *args), expected)
        self.assertIn(b"Corrected title", expected[f"app/catalogue/markdown/{SECOND}.1.en.md"])
        self.assertFalse(any("/assets/" in path for path in expected))
        with self.assertRaisesRegex(ValueError, "Projection differs"):
            project_commit(self.root, self.commit_baseline(), *args)

        self.git("checkout", base, "--", str(installed.relative_to(self.root)))
        (self.root / FIRST_PATH / "assets/sample.bin").write_bytes(b"Divergent attachment")
        with self.assertRaisesRegex(ValueError, "Attachment checksum mismatch"):
            project_commit(self.root, self.commit_baseline(), *args)

    def test_parent_and_byte_conversion_parity(self):
        self.git("init", "--quiet", "--template=", "--initial-branch=benchmark")
        baseline = self.commit_baseline()
        tree = self.git("rev-parse", "HEAD^{tree}")
        args = (snapshot(advance(self.first)), {FIRST: self.allow("upsert")}, {}, {})

        def reject(base, message):
            for mode in ("full", "targeted"):
                with self.subTest(mode=mode), self.assertRaisesRegex(ValueError, message):
                    PROJECTION["project_commit"](self.root, base, *args, mode=mode)

        reject(tree, "parent commit")
        self.git("config", "core.autocrlf", "true")
        reject(baseline, "Repository inventory mismatch")
        self.git("config", "core.autocrlf", "false")
        self.apply({".gitattributes": b"app/catalogue/markdown/index.json text eol=crlf\n"})
        reject(self.commit_baseline(), "Projection differs")
        self.git("update-index", "--add", "--cacheinfo", "160000", baseline, "app/catalogue/independent")
        self.git("commit", "--quiet", "-m", "Unexpected gitlink")
        reject(self.git("rev-parse", "HEAD"), "file type")

    def test_pinned_projection_honors_archive_exclusions(self):
        self.apply({".gitattributes": b"app/catalogue/markdown export-ignore\n"})
        self.git("init", "--quiet", "--template=", "--initial-branch=benchmark")
        base = self.commit_baseline()
        args = (snapshot(advance(self.first)), {FIRST: self.allow("upsert")}, {}, {})
        for mode in ("full", "targeted"):
            with self.subTest(mode=mode), self.assertRaisesRegex(ValueError, "Projection differs"):
                PROJECTION["project_commit"](self.root, base, *args, mode=mode)

    def test_project_links_resolve_on_addition_without_rewriting_project_pages(self):
        project = K["decode"]((ROOT / "app/catalogue/omniscenda.json").read_bytes())
        link = "../" + THIRD_PATH.removeprefix("knowledges/") + "/README.md"
        project["lead"][0] += f" [New subject]({link})"
        self.generate(project_raw=K["encode"](project))
        delta = self.checked_project(snapshot(entry(THIRD)), {THIRD: dict(action="upsert", expected=None)},
                                     {THIRD: GROUP})
        self.assertNotIn("app/catalogue/markdown/omniscenda.1.fr.md", delta)
        metadata = K["decode"](delta["app/catalogue/markdown/index-a.json"])
        self.assertEqual(metadata["omniscenda"]["documents"]["1"]["fr"]["links"][link], ["article", THIRD])

    def test_inventory_rejects_missing_or_changed_parts(self):
        _, installed = self.verify_installation()
        part = "markdown/index-a.json"
        with self.assertRaisesRegex(ValueError, "Changed Markdown index part"):
            K["reading_index"]({**installed, part: installed[part] + b" "})
        header = "markdown/index.json"
        directory = K["decode"](installed[header])
        del directory["parts"]["index-a.json"]
        with self.assertRaisesRegex(ValueError, "Unsupported Markdown inventory"):
            K["reading_index"]({**installed, header: K["encode"](directory)})

    def test_scoped_addition_and_replay(self):
        new = entry(THIRD)
        new["article"]["relations"] = [relation(FIRST)]
        unscoped = entry(SECOND, 10)
        public = snapshot(new, unscoped)
        public["reservedPaths"]["private-marker"] = "excluded"
        public["legacyOverlays"][SECOND] = {"private-marker": "excluded"}
        scope, groups = {THIRD: dict(action="upsert", expected=None)}, {THIRD: GROUP}
        before, _ = self.verify_installation()
        delta = self.checked_project(public, scope, groups)
        self.assertEqual(self.checked_project(public, scope, groups), delta)
        self.assertEqual(delta[f"{THIRD_PATH}/record.json"], K["encode"](new["article"], sort_keys=True))
        self.assertIn(f"app/catalogue/knowledges/{THIRD}.json", delta)
        self.assertTrue(all(data is not None and b"private-marker" not in data for data in delta.values()))
        self.apply(delta)
        source, installed = self.verify_installation()
        self.assertEqual(source[FIRST_PATH.removeprefix("knowledges/") + "/record.json"],
                         before[FIRST_PATH.removeprefix("knowledges/") + "/record.json"])
        self.assertEqual(D["decode"](installed["knowledges/other.json"]), self.other)
        reading = K["reading_index"](installed)[THIRD]["documents"]["1"]["en"]
        self.assertIn(["article", FIRST], reading["links"].values())
        self.assertEqual(self.checked_project(public, scope, groups), {})
        with self.assertRaisesRegex(ValueError, "Only an added subject"):
            self.checked_project(public, scope, {THIRD: "science/other"})

    def test_group_scope_and_shape(self):
        public = snapshot(entry(THIRD))
        scope = {THIRD: dict(action="upsert", expected=None)}
        for groups, message in (
            ({}, "Missing group"),
            ({THIRD: GROUP, FIRST: GROUP}, "outside the delivery scope"),
            ({THIRD: "../unsafe"}, "domain/topic"),
        ):
            with self.subTest(groups=groups), self.assertRaisesRegex(ValueError, message):
                self.checked_project(public, scope, groups)
        current = advance(self.first)
        with self.assertRaisesRegex(ValueError, "Only an added subject"):
            self.checked_project(snapshot(current), {FIRST: self.allow("upsert")}, {FIRST: GROUP})

    def test_illustration_is_not_inherited_by_a_correction(self):
        image = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")
        labels = {"fr": "Essai", "en": "Test"}
        file = dict(mime="image/png", sha256=D["sha"](image), size=len(image), dimensions=dict(width=1, height=1),
                    credit=labels, license="Fixture", export=False)
        article = self.root / "app/catalogue/knowledges/first.json"
        placement = dict(id=FIRST, revision=1, digest=D["sha"](article.read_bytes()), asset="os-example",
                         alt=labels, caption=labels, file=file)
        pair = {"diagram.png": image, "diagram.json": K["encode"](placement)}
        pair["index.json"] = K["encode"]({key: D["sha"](value) for key, value in pair.items()})
        self.generate(assets={FIRST: pair})
        source, installed = self.verify_installation()
        issued = f"illustrations/{FIRST}.json"
        self.assertEqual(D["decode"](installed[issued])["file"]["bytes"], base64.b64encode(image).decode())
        # Recompute the file hash and CRC around an invalid deflate stream.
        data = b"IDAT" + b"x" * 11
        invalid = image[:37] + data + zlib.crc32(data).to_bytes(4, "big") + image[-12:]
        for raw, title in ((invalid, labels), (image, dict(labels, fr="<b>Essai</b>"))):
            info = dict(placement, caption=title, file=dict(file, size=len(raw), sha256=D["sha"](raw)))
            bad = {"diagram.png": raw, "diagram.json": K["encode"](info)}
            with self.assertRaisesRegex(ValueError, "Invalid diagram"):
                K["illustration_files"]({FIRST: ("first.json", self.first)}, {FIRST: bad},
                                        {"first.json": placement["digest"]})
        with self.assertRaisesRegex(ValueError, "Stale diagram"):
            K["illustration_files"]({FIRST: ("first.json", self.first)}, {FIRST: pair}, {"first.json": "0"*64})
        current = advance(self.first)
        delta = self.checked_project(snapshot(current), {FIRST: self.allow("upsert")})
        self.assertIsNone(delta["app/catalogue/" + issued])
        self.assertIsNone(delta["app/catalogue/illustrations.sha256"])
        withdrawn = self.checked_project(snapshot(hidden=[FIRST]), {FIRST: self.allow("withdraw")})
        for name in pair:
            self.assertIsNone(withdrawn[f"{FIRST_PATH}/assets/{name}"])
        self.assertIsNone(withdrawn["app/catalogue/" + issued])
        self.assertIsNone(withdrawn["app/catalogue/illustrations.sha256"])
        self.assertFalse(any("/assets/" in name for name in delta))
        self.apply(delta)
        self.verify_installation()

    def test_correction_retains_identity_history_and_assets(self):
        attachment = b"Reviewed asset\x00"
        assets = {FIRST: {"sample.bin": attachment,
                          "index.json": K["encode"]({"sample.bin": D["sha"](attachment)})}}
        self.generate(assets=assets)
        before, _ = self.verify_installation()
        current = advance(self.first, title="Corrected title", lead="Corrected text.")
        scope = {FIRST: self.allow("upsert")}
        delta = self.checked_project(snapshot(current), scope)
        old_record = (self.root / FIRST_PATH / "record.json").read_bytes()
        self.assertEqual(delta[f"{FIRST_PATH}/revisions/1/record.json"], old_record)
        self.assertFalse(any("/assets/" in name for name in delta))
        self.assertEqual(delta[f"app/catalogue/markdown/{FIRST}.1.en.md"],
                         delta[f"{FIRST_PATH}/revisions/1/README.md"])
        self.apply(delta)
        after, installed = self.verify_installation()
        self.assertEqual(after["index.json"], before["index.json"])
        self.assertEqual(D["decode"](installed["knowledges/first.json"]), current)
        self.assertEqual(self.checked_project(snapshot(current), scope), {})
        with self.assertRaisesRegex(ValueError, "attachment would lose its owner"):
            self.checked_project(snapshot(hidden=[FIRST]), {FIRST: self.allow("withdraw")})

    def test_withdrawal_and_restoration(self):
        self.other["article"]["relations"] = [relation(FIRST)]
        self.other = advance(self.other, relations=[])
        self.generate()
        withdraw = {FIRST: self.allow("withdraw")}
        hidden = snapshot(hidden=[FIRST])
        delta = self.checked_project(hidden, withdraw)
        for path in (f"{FIRST_PATH}/record.json", f"{FIRST_PATH}/README.md",
                     "app/catalogue/knowledges/first.json", f"app/catalogue/markdown/{FIRST}.1.en.md",
                     "knowledges/navigation/philosophy/README.md",
                     "knowledges/navigation/" + GROUP + ".md"):
            self.assertIsNone(delta[path])
        incoming = f"app/catalogue/markdown/{SECOND}.1.en.md"
        self.assertNotIn(FIRST.encode(), delta[incoming])
        self.apply(delta)
        self.verify_installation()
        self.assertEqual(self.checked_project(hidden, withdraw), {})

        restore = {FIRST: dict(action="restore", expected=None)}
        groups = {FIRST: GROUP}
        delta = self.checked_project(snapshot(self.first), restore, groups)
        self.assertIn(f"{FIRST_PATH}/record.json", delta)
        self.assertIn(f"app/catalogue/knowledges/{FIRST}.json", delta)
        self.assertIn(FIRST.encode(), delta[incoming])
        self.apply(delta)
        source, _ = self.verify_installation()
        self.assertEqual(K["reference"](source)[4][FIRST], GROUP)
        self.assertEqual(self.checked_project(snapshot(self.first), restore, groups), {})

    def test_title_collision_updates_incoming_archives_and_other_groups(self):
        self.other["article"]["relations"] = [relation(FIRST)]
        self.other = advance(self.other, relations=[])
        self.generate()
        revised = advance(self.first, title="Distinct title")
        rendered = []
        original = K["NAVIGATION"]["article_page"]

        def trace(article, *args, **kwargs):
            rendered.append((article["id"], article["revision"]))
            return original(article, *args, **kwargs)

        with patch.dict(K["NAVIGATION"], article_page=trace):
            delta = self.checked_project(snapshot(revised), {FIRST: self.allow("upsert")})
        self.assertCountEqual(rendered, [(FIRST, 1), (FIRST, 2), (SECOND, 1)])
        self.assertIn(b"Distinct title", delta[f"app/catalogue/markdown/{SECOND}.1.en.md"])
        self.assertNotIn(f"app/catalogue/markdown/{SECOND}.2.en.md", delta)
        self.assertNotIn(SECOND.encode() + b"]", delta["knowledges/navigation/science/other.md"])
        self.assertNotIn("knowledges/navigation/science/README.md", delta)
        self.apply(delta)
        self.verify_installation()

    def test_retained_archives_only_render_when_citation_visibility_changes(self):
        source = dict(self.first["article"]["sources"][0], id="source-2")
        self.first = advance(self.first, sources=[*self.first["article"]["sources"], source])
        self.first = advance(self.first)
        self.generate()
        revised = advance(self.first, sources=self.first["article"]["sources"][:1])
        rendered = []
        original = K["NAVIGATION"]["article_page"]

        def trace(article, *args, **kwargs):
            rendered.append(article["revision"])
            return original(article, *args, **kwargs)

        with patch.dict(K["NAVIGATION"], article_page=trace):
            delta = self.checked_project(snapshot(revised), {FIRST: self.allow("upsert")})
        self.assertCountEqual(rendered, [2, 3, 4])
        self.assertNotIn(f"{FIRST_PATH}/revisions/2/record.json", delta)
        self.assertIn("Référence remplacée".encode(), delta[f"{FIRST_PATH}/revisions/2/README.md"])
        self.apply(delta)
        self.verify_installation()

    def test_batch_does_not_transfer_an_alias_or_filename(self):
        new = entry(THIRD)
        new["article"]["title"] = "Prior alias"
        public = snapshot(new, hidden=[FIRST])
        scope = {FIRST: self.allow("withdraw"), THIRD: dict(action="upsert", expected=None)}
        delta = self.checked_project(public, scope, {THIRD: GROUP})
        rows = D["decode"](delta["knowledges/index.json"])["entries"]
        alias = next(name for name, identity, *_ in rows if identity == THIRD)
        self.assertEqual(alias, "prior-alias-" + THIRD)

        # A reviewed baseline filename can coincide with a different ID's default delivery filename.
        entries = {FIRST: (THIRD + ".json", self.first), SECOND: ("other.json", self.other)}
        project_raw = (self.root / "app/catalogue/omniscenda.json").read_bytes()
        source = K["render"](entries, project_raw, {FIRST: "prior-alias", SECOND: "other"},
                             depth=4, groups={FIRST: GROUP, SECOND: "science/other"})
        (self.root / "app/catalogue/knowledges/first.json").unlink()
        self.apply({"knowledges/" + name: raw for name, raw in source.items()})
        self.apply({"app/catalogue/" + name: raw for name, raw in K["application_files"](source).items()})
        scope[FIRST] = self.allow("withdraw", THIRD + ".json")
        with self.assertRaisesRegex(ValueError, "Repository filename collision"):
            self.checked_project(public, scope, {THIRD: GROUP})

    def test_divergence_and_stale_baseline(self):
        scope = {FIRST: self.allow("upsert")}
        revised = advance(self.first)
        stale = {FIRST: dict(action="upsert", expected="0" * 64)}
        with self.assertRaisesRegex(ValueError, "Baseline file hash differs"):
            self.checked_project(snapshot(revised), stale)
        divergent = deepcopy(revised)
        divergent["versions"][0]["lead"] = "Rewritten history."
        with self.assertRaisesRegex(ValueError, "Divergent historical revision"):
            self.checked_project(snapshot(divergent), scope)
        divergent = deepcopy(revised)
        divergent["history"][0]["op"] = "correct"
        with self.assertRaisesRegex(ValueError, "Divergent historical event"):
            self.checked_project(snapshot(divergent), scope)
        divergent = deepcopy(self.first)
        divergent["article"]["lead"] = "Same revision, different text."
        with self.assertRaisesRegex(ValueError, "Stale or divergent revision"):
            self.checked_project(snapshot(divergent), scope)

        untouched = self.root / "knowledges" / K["dossier"](SECOND, 4)
        page = untouched / "README.md"
        original = page.read_bytes()
        page.write_bytes(original + b"\nDivergent source copy.\n")
        with self.assertRaisesRegex(ValueError, "Projection differs"):
            self.checked_project(snapshot(revised), scope)
        page.write_bytes(original)
        reading = self.root / f"app/catalogue/markdown/{SECOND}.1.en.md"
        reading.write_bytes(reading.read_bytes() + b"\nDivergent installed copy.\n")
        with self.assertRaisesRegex(ValueError, "Projection differs"):
            self.checked_project(snapshot(revised), scope)

    def test_omissions_must_match_exactly(self):
        self.first = advance(self.first)
        self.generate()
        full = advance(self.first)
        partial = deepcopy(full)
        partial["versions"].pop(0)
        partial["history"].pop(0)
        scope = {FIRST: self.allow("upsert")}
        for declaration in ({}, {FIRST: [2]}, {FIRST: [1, 1]}, {FIRST: [True]},
                            {FIRST: (1,)}, {FIRST: [1], SECOND: []}):
            with self.subTest(declaration=declaration), self.assertRaisesRegex(ValueError, "omissions"):
                self.checked_project(snapshot(partial), scope, omissions=declaration)
        with self.assertRaisesRegex(ValueError, "omissions"):
            self.checked_project(snapshot(full), scope, omissions={FIRST: [1]})
        delta = self.checked_project(snapshot(partial), scope, omissions={FIRST: [1]})
        self.assertIsNone(delta[f"{FIRST_PATH}/revisions/1/record.json"])
        self.assertIsNone(delta[f"{FIRST_PATH}/revisions/1/README.md"])
        self.assertIsNone(delta[f"app/catalogue/markdown/{FIRST}.1.en.md"])
        self.apply(delta)
        _, installed = self.verify_installation()
        self.assertEqual(D["decode"](installed["knowledges/first.json"]), partial)
        self.assertEqual(self.checked_project(snapshot(partial), scope), {})

    def test_orphaned_current_relations_require_reviewed_corrections(self):
        self.other["article"]["relations"] = [relation(FIRST)]
        self.generate()
        scope = {FIRST: self.allow("withdraw")}
        corrected = advance(self.other, relations=[])
        public = snapshot(corrected, hidden=[FIRST])
        with self.assertRaisesRegex(ValueError, "Missing current relation target"):
            self.checked_project(public, scope)
        scope[SECOND] = self.allow("upsert", "other.json")
        delta = self.checked_project(public, scope)
        self.apply(delta)
        _, installed = self.verify_installation()
        self.assertEqual(D["decode"](installed["knowledges/other.json"]), corrected)
        links = K["reading_index"](installed)[SECOND]["documents"]["1"]["en"]["links"]
        self.assertNotIn(["article", FIRST], links.values())

    def test_delta_applies_to_a_copy_of_the_repository_catalogue(self):
        self.root = self.root / "repository-copy"
        copytree(ROOT / "knowledges", self.root / "knowledges")
        copytree(ROOT / "app/catalogue", self.root / "app/catalogue")
        public = snapshot(entry(THIRD))
        scope, groups = {THIRD: dict(action="upsert", expected=None)}, {THIRD: GROUP}
        before = K["scan"](self.root)
        delta = self.checked_project(public, scope, groups)
        self.apply(delta)
        after = K["scan"](self.root)
        self.assertEqual(delta, {name: after.get(name) for name in before.keys() | after.keys()
                                 if before.get(name) != after.get(name)})
        source = K["scan"](self.root / "knowledges")
        installed = K["installed_files"](self.root / "app/catalogue")
        self.assertEqual(K["application_files"](source), installed)
        self.assertEqual(self.checked_project(public, scope, groups), {})


if __name__ == "__main__":
    unittest.main()

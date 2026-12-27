"""The whole path on real private instances: a title becomes a readable knowledge on the other side. The model and the web are simulated."""
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import unittest
from unittest.mock import patch

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "bin"))
import install
import investigate
import knowledge_exchange as exchange
import title_acquisition
import v1_rules
from study_run import StudyRun
from v1_core import Problem

READ = r"""
require $argv[1] . '/vendor/autoload.php';
use App\PrivateV1\{Application, PageEdition, PageLibrary, WikiMarkdown};
$pages = PageEdition::read(getenv('OS_PRIVATE_HOME'), 'fr', false,
    static fn(array $state, string $edition, array $bundle): array => PageLibrary::build($state, 'fr', false));
echo json_encode(array_map(static fn(array $page): array => [$page['technical']['title'], $page['technical']['revision'], $page['technical']['lead']], $pages['pages']));
"""


def sealed(folder):
    """Every byte of the code, as an exchange must leave it."""
    names = sp.run(["git", "ls-files", "-co", "--exclude-standard", "app"], cwd=folder, capture_output=True, text=True, check=True).stdout.split("\n")
    return {name: sha256((folder / name).read_bytes()).hexdigest() for name in names if name and (folder / name).is_file() and "__pycache__" not in name}


class InProcess(StudyRun):
    """The study command runs here, so that the simulated model and web reach it."""

    def investigate(self, home, action, *extra):
        out, err = StringIO(), StringIO()
        args = ["investigate.py", action, "--home", str(home), "--id", self.subject, "--revision", str(self.article["revision"]),
                "--title", self.article["title"], "--budget", "1", *extra]
        code = 0
        with patch.object(sys, "argv", args), redirect_stdout(out), redirect_stderr(err):
            try:
                investigate.main()
            except (Problem, RuntimeError, ValueError) as error:
                code = 1
                err.write(str(error))
        return sp.CompletedProcess(args, code, out.getvalue(), err.getvalue())


class Rehearsal(unittest.TestCase):
    def setUp(self):
        if not (APP / "vendor/autoload.php").is_file():
            self.skipTest("The installed PHP packages are required.")
        work = tempfile.TemporaryDirectory(prefix="os-rehearsal-")
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.remote = self.root / "remote.git"
        sp.run(["git", "init", "-q", "--bare", str(self.remote)], check=True)

    def instance(self, name, origin):
        """A new installation, made from the application alone."""
        home = self.root / name / "instance"
        home.parent.mkdir(mode=0o700)
        self.assertTrue(install.initialize(install.preflight(), home))
        return exchange.Exchange(home, origin=origin, remote=str(self.remote)), home

    def shown(self, home):
        done = sp.run(["php", "-r", READ, "--", str(APP)], capture_output=True, text=True, timeout=60, env={"PATH": os.environ["PATH"], "OS_PRIVATE_HOME": str(home)})
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        return {title: (revision, lead) for title, revision, lead in json.loads(done.stdout).values()}

    def write(self, title, trade, home):
        def fetch(item, *, public):
            host, (url,), _ = item
            return [dict(url=url, document=sha256(url.encode()).hexdigest(), title=host, accessed="2026-01-01",
                         paragraphs=[("Intro", "Original field observations.")])], {}, []

        def model(prompt, schema, *rest, research=None, usage=None, telemetry=None, quota=None):
            data, _ = json.JSONDecoder().raw_decode(prompt)
            (usage if usage is not None else {}).update(requests=1, total_tokens=200)
            if "topics" in data:
                return dict(number=1, health="no")
            if research is None:
                raise RuntimeError("no layout in this rehearsal")
            if "article" in data:
                return dict(decision="approve", parts=dict(lead="Position vérifiée.", section1="Vérifié."), sources={k: "Données." for k in data["sources"]},
                            coverage="Contrôlé.", followup=[], corrections=[], limits=[])
            reads = [research.dispatch("os_read", dict(focus="land", document=f"https://{host}.example.org/")) for host in ("first", "second")]
            refs = [next(iter(row["passages"])) for row in reads]
            return dict(lead=dict(text=f"{title} est un sujet de répétition.", references=refs), limits=[], unsafe="",
                        sections=[dict(heading="Milieu naturel", body=dict(text="Observations locales.", references=refs))],
                        sources=[dict(source=row["source"], role="primary", assessment="Observations de terrain.") for row in reads])

        with patch.object(v1_rules, "opening", return_value=None), patch("v1_agent_research.load_host", side_effect=fetch), \
                patch("v1_scholar.index_site", side_effect=AssertionError), patch("model_adapter.invoke", side_effect=model):
            return title_acquisition.acquire(title, trade, home.parent, invoke=model, say=self.said.append, run=InProcess)

    def test_both_sides_acquire_send_and_read_each_other(self):
        self.said = []
        code = sealed(APP.parent)
        (forge, one), (production, two) = self.instance("forge", "forge"), self.instance("production", "production")
        present = self.shown(one)
        first = list(exchange.Catalogue(exchange.RELEASE).dossiers().values())
        with forge.held():
            forge.prepare()
            commit = forge.commit(None, first, "Start the branch of knowledges")
            forge.git("update-ref", exchange.LOCAL, commit)
            forge.switch(commit)
        self.assertEqual(forge.send(), len(first))
        self.assertEqual(self.shown(one), present)

        # Each side acquires on its own, then sends. Nothing is lost and nobody forces.
        self.write("Observatoire de la forge", forge, one)
        self.write("Observatoire de la prod", production, two)
        self.assertIn("Observatoire de la prod", self.shown(two))
        self.assertEqual(production.send(), 1)
        self.assertEqual(forge.send(), 1)
        self.assertTrue(production.receive())
        wanted = present.keys() | {"Observatoire de la forge", "Observatoire de la prod"}
        self.assertEqual(self.shown(one), self.shown(two))
        self.assertEqual(self.shown(two).keys(), wanted)
        self.assertEqual({t: v for t, v in self.shown(two).items() if t in present}, present)
        commits = sp.run(["git", "-C", str(self.remote), "log", "--format=%an %s", exchange.BRANCH], capture_output=True, text=True, check=True).stdout
        self.assertEqual(commits.count("Add article-"), 2, commits)

        # A new instance starts from the application and the branch alone, then acquires and sends too.
        third, three = self.instance("third", "production")
        third.receive()
        self.assertEqual(self.shown(three).keys(), wanted)
        self.write("Observatoire neuf", third, three)
        self.assertEqual(third.send(), 1)
        for trade, home in ((forge, one), (production, two)):
            self.assertTrue(trade.receive())
            self.assertEqual(self.shown(home), self.shown(three))
        self.assertEqual(sealed(APP.parent), code)


    def test_a_withdrawn_target_or_a_new_place_closes_no_page(self):
        library = r"""
require $argv[1] . '/vendor/autoload.php';
use App\\PrivateV1\\{PageEdition, PageLibrary, WikiMarkdown};
echo json_encode(PageEdition::read(getenv('OS_PRIVATE_HOME'), 'fr', false, static function (array $state, string $edition, array $bundle): array {
    $library = PageLibrary::build($state, 'fr', false);
    $grants = WikiMarkdown::grants($state, $library['pages'], 'fr', $bundle);
    return ['markdown' => array_keys($grants), 'places' => array_map(static fn(array $domain): array => $domain['ids'], WikiMarkdown::domains($grants))];
}));
""".replace("\\\\", "\\")
        trade, home = self.instance("reader", "forge")

        def read():
            done = sp.run(["php", "-r", library, "--", str(APP)], capture_output=True, text=True, timeout=60, env={"PATH": os.environ["PATH"], "OS_PRIVATE_HOME": str(home)})
            self.assertEqual(done.returncode, 0, done.stderr[-2000:])
            return json.loads(done.stdout)

        known = exchange.Catalogue(exchange.RELEASE).dossiers()
        source, target = next((key, edge["target"]) for key, d in known.items() for edge in d.entry["article"]["relations"] if edge["target"] in known and edge["target"] != key)
        self.assertIn(source, read()["markdown"])
        trade.accept(exchange.withdraw(known[target]))
        shown = read()["markdown"]
        self.assertIn(source, shown)
        self.assertNotIn(target, shown)
        # The same words in another domain: the cached page follows the edition.
        moved = known[source]
        trade.accept(exchange.pack(source, moved.entry, group="physique/optique", alias=moved.meta["alias"], filename=moved.meta["filename"], origin="forge", assets=moved.assets, layout=moved.layout))
        self.assertIn(source, read()["places"]["physique"])


if __name__ == "__main__":
    unittest.main()

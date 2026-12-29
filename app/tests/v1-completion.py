"""Complete a published knowledge in a disposable catalogue, without a model or a remote."""
import json
import os
from pathlib import Path
import runpy
import subprocess as sp
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "bin"))
import knowledge_exchange as exchange
import title_acquisition as writer
from study_run import Stop, StudyRun
from v1_core import Problem

fixture = runpy.run_path(str(Path(__file__).with_name("v1-exchange.py")))
KEY = fixture["identity"](1)
TITLE = "Système de balisage"
GROUP = "informatique/langages"


def edition(revision, previous=None):
    row = fixture["entry"](1, revision=revision, title=TITLE, previous=previous)
    row["article"].update(lang="fr", lead="Le texte décrit un exemple avec 12 éléments.")
    return row


class Completion(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="os-complete-")))
        self.home = self.root / "instance"
        self.home.mkdir(mode=0o700)
        self.enterContext(patch.dict(os.environ, {"OS_KNOWLEDGE_REMOTE": "", "OS_KNOWLEDGE_KEY": ""}))
        earlier = edition(1)
        earlier["article"]["lead"] = "Une première mesure compte 789 éléments."
        self.original = edition(2, earlier)
        self.result = edition(3, self.original)
        self.result["article"]["lead"] += " Il existe aussi une variante."
        self.release = self.root / "release"
        self.trade = exchange.Exchange(folder=self.root / "knowledge", release=self.release, origin="forge")
        self.article = None
        self.edits = 0
        self.reviews = 0
        self.layouts = 0
        outer = self

        class Draft(StudyRun):
            def edit(self, minutes, tokens):
                outer.edits += 1
                outer.article = self.article
                outer.assertIn("classification", self.article["outline"]["answers"])
                outer.assertEqual((minutes, tokens), (writer.MINUTES, writer.TOKENS))
                pinned = Path(os.environ["OS_KNOWLEDGE_HOME"])
                original = exchange.Exchange(folder=pinned, release=outer.release).current()
                outer.assertEqual(exchange.Catalogue(original).entries[KEY][1], outer.original)
                reader = APP / "src/PrivateV1/InstalledCatalogue.php"
                actual = sp.check_output(["php", "-r", r"require $argv[1]; echo App\PrivateV1\InstalledCatalogue::path();", str(reader)])
                outer.assertEqual(Path(actual.decode()), original)
                outer.assertEqual(json.loads(self.lost().read_bytes()), self.article["recover"])
                return outer.home, dict(outcome=dict(article=KEY, articleRevision=3))

            def usage(self):
                return dict(tokens=130, counted=130)

        self.draft = Draft

    def install(self, image=False):
        assets = None
        if image:
            catalogue = exchange.Catalogue(exchange.RELEASE)
            example = next((catalogue.path / "illustrations").glob("*.json")).stem
            diagram = catalogue.illustration(example)
            placement = exchange.tree.decode(diagram["diagram.json"])
            digest = exchange.tree.DELIVERY["sha"](exchange.tree.encode(self.original))
            placement.update(id=KEY, revision=2, digest=digest)
            assets = {"diagram.json": exchange.tree.encode(placement), "diagram.png": diagram["diagram.png"]}
            assets["index.json"] = exchange.tree.encode({name: exchange.tree.DELIVERY["sha"](raw) for name, raw in assets.items()})
        original = self.pack(self.original, mark="short", assets=assets)
        files, _ = exchange.assemble({KEY: original}, fixture["project"]())
        exchange.tree.write_once(self.release, files)
        return original

    def pack(self, entry, **fields):
        return exchange.pack(KEY, entry, group=GROUP, alias="balisage", filename="balisage.json", origin="forge",
                             extra={"clinical": True}, **fields)

    def invoke(self, prompt, schema, model, effort, seconds, *, usage, **options):
        self.reviews += 1
        self.assertIn("caption", json.loads(prompt))
        self.assertLessEqual(seconds, 60)
        usage["total_tokens"] = 25
        return dict(fits=True, keep=[1], reason="La première phrase reste lisible.")

    def layout(self, record, invoke, say, usage):
        self.layouts += 1
        usage["total_tokens"] = 10
        return b'{"texts":{}}\n'

    def acquire(self, *, invoke=None, layout=None, request="title-test", topics=()):
        def accepted(home, key, number):
            self.assertEqual((home, key, number), (self.home, KEY, 3))
            self.assertIn("catalogue", os.environ["OS_KNOWLEDGE_HOME"])
            return self.result

        def answered(prompt, schema, *rest, **options):
            if "topics" in schema["properties"]:
                data = json.loads(prompt)
                self.assertIn("existing", data["subject"])
                return dict(answers=dict.fromkeys(data["guide"], "À examiner."), topics=list(topics))
            # The mark of a text outside medicine is judged again before its completion. Here the agent keeps it.
            return dict(health="yes", reason="Le sujet reste suivi.") if "health" in schema["properties"] else (invoke or self.invoke)(prompt, schema, *rest, **options)

        with patch.object(writer, "accepted", accepted), patch.object(writer, "laid_out", layout or self.layout):
            return writer.acquire(TITLE, self.trade, self.root, complete=True, request=request, target=KEY,
                                  run=self.draft, invoke=answered, say=lambda text: None)

    def test_direct_completion_with_pending_reading_resumes_the_same_edition(self):
        self.install()
        calls = []

        def reader(prompt, schema, *args, **kw):
            self.assertIn("opinions", schema["properties"])
            calls.append("reading")
            if len(calls) == 1:
                raise RuntimeError("interruption")
            return dict(opinions=[])

        topic = dict(title="Une variante", kind="related", representation="within-subject", rationale="Un exemple.")
        first = self.acquire(request=None, invoke=reader, topics=[topic])
        second = self.acquire(request=None, invoke=reader, topics=[topic])
        self.assertEqual((self.edits, first["revision"], second["revision"], len(calls)), (1, 3, 3, 2))

    def test_completion_clears_the_mark_and_rebinds_the_same_image_after_acceptance(self):
        basis = self.install(image=True)
        done = self.acquire()
        shown = exchange.Catalogue(self.trade.current()).dossiers()[KEY]
        self.assertEqual(shown.entry, self.result)
        self.assertEqual((shown.meta["status"], shown.meta["group"], shown.meta["clinical"]), ("published", GROUP, True))
        self.assertEqual(shown.assets["diagram.png"], basis.assets["diagram.png"])
        placement = json.loads(shown.assets["diagram.json"])
        self.assertEqual((placement["revision"], placement["digest"]), (3, exchange.tree.DELIVERY["sha"](exchange.tree.encode(self.result))))
        self.assertEqual(shown.entry["versions"], [*self.original["versions"], self.original["article"]])
        self.assertEqual(json.loads((self.trade.current() / "to-complete.json").read_bytes()), {})
        self.assertEqual(self.trade.waiting().keys(), {KEY})
        self.assertEqual(self.article, dict(id=KEY, revision=2, title=TITLE, group=GROUP, clinical=True, reason="short",
                                           outline=dict(answers=dict.fromkeys(writer.scope.COMMON, "À examiner."), topics=[]),
                                           recover=[dict(statement="Une première mesure compte 789 éléments.", revision=1,
                                                         addresses=["https://example.invalid/register"])]))
        self.assertEqual((done["article"], done["revision"], done["tokens"]), (KEY, 3, 165))
        self.assertEqual(self.acquire()["revision"], 3)
        self.assertEqual((self.edits, self.reviews, self.layouts), (1, 1, 1))

    def test_loss_of_a_figure_stops_before_illustration_layout_or_exchange(self):
        self.install(image=True)
        self.result["article"]["lead"] = "Le texte décrit un exemple."
        with self.assertRaisesRegex(Stop, "would lose something, figure 12"):
            self.acquire()
        self.assertEqual((self.reviews, self.layouts), (0, 0))
        self.assertEqual(self.trade.current(), self.release)
        self.assertIn(KEY, json.loads((self.release / "to-complete.json").read_bytes()))
        self.assertFalse(self.trade.repository.exists())

    def test_an_illustration_refusal_keeps_the_edition_and_its_mark(self):
        self.install(image=True)
        with self.assertRaisesRegex(Stop, "the illustration.*Le contexte a changé"):
            self.acquire(invoke=lambda *a, **k: dict(fits=False, keep=[], reason="Le contexte a changé."))
        self.assertEqual(self.layouts, 0)
        self.assertEqual(self.trade.current(), self.release)
        self.assertIn(KEY, json.loads((self.release / "to-complete.json").read_bytes()))

    def test_loss_of_a_source_stops_before_layout(self):
        self.install()
        self.result["article"]["sources"][0]["url"] = "https://example.invalid/replacement"
        with self.assertRaisesRegex(Stop, "would lose something, source https://example.invalid/register"):
            self.acquire()
        self.assertEqual(self.layouts, 0)
        self.assertEqual(self.trade.current(), self.release)

    def test_site_refusal_keeps_the_mark_and_rolls_back_the_local_commit(self):
        self.install()
        with patch.object(self.trade, "read_by_the_site", side_effect=exchange.Refused("reader rejected the edition")):
            with self.assertRaisesRegex(exchange.Refused, "reader rejected the edition"):
                self.acquire()
        self.assertIsNone(self.trade.tip(exchange.LOCAL))
        self.assertEqual(self.trade.current(), self.release)
        self.assertIn(KEY, json.loads((self.release / "to-complete.json").read_bytes()))

    def test_temporary_handoff_failure_keeps_the_study_waiting(self):
        base = self.install()
        study = dict(outcome=dict(article=KEY, articleRevision=3))
        with patch.object(writer, "accepted", side_effect=Problem(503, "Catalogue unavailable.")):
            with self.assertRaisesRegex(exchange.Later, "handoff waits.*Catalogue unavailable"):
                writer.finish(self.trade, study, self.home, GROUP, self.invoke, print, self.root, base=base)
        self.assertEqual(self.trade.current(), self.release)
        self.assertEqual((self.reviews, self.layouts), (0, 0))

    def test_a_title_published_since_creation_started_blocks_its_acceptance(self):
        self.install()
        other = fixture["packed"](2, fixture["entry"](2, title=TITLE))
        renamed = edition(3, self.original)
        renamed["article"]["title"] = "Une autre désignation"
        for candidate in (other, self.pack(renamed)):
            with self.subTest(candidate=candidate.identity), self.assertRaisesRegex(exchange.Refused, "already published"):
                self.trade.accept(candidate, new_title=True)
        self.assertIsNone(self.trade.tip(exchange.LOCAL))
        self.assertEqual(self.trade.current(), self.release)

    def test_an_edition_changed_during_layout_cannot_be_replaced(self):
        self.install()
        new = edition(3, self.original)
        new["article"]["lead"] += " Une autre instance a complété ce passage."

        def layout(*args):
            self.trade.accept(self.pack(new, mark="short"))
            return self.layout(*args)

        with self.assertRaisesRegex(exchange.Refused, "published edition changed"):
            self.acquire(layout=layout)
        shown = exchange.Catalogue(self.trade.current()).dossiers()[KEY]
        self.assertEqual(shown.entry, new)
        self.assertEqual(shown.meta["status"], "to-complete")

    def test_a_lost_delivery_receipt_does_not_repeat_the_media_opinion(self):
        self.install(image=True)
        save = self.draft.save

        def no_receipt(study, **fields):
            if fields.get("delivered"):
                raise OSError("cut after the exchange accepted")
            save(study, **fields)

        with patch.object(self.draft, "save", no_receipt), self.assertRaisesRegex(OSError, "cut after"):
            self.acquire()
        commit = self.trade.tip(exchange.LOCAL)
        self.assertEqual(self.acquire()["tokens"], 165)
        self.assertEqual(self.trade.tip(exchange.LOCAL), commit)
        self.assertEqual((self.reviews, self.layouts), (1, 1))

    def test_study_passes_the_reason_recovery_clinical_and_creation_allowance(self):
        self.install()
        article = dict(id=KEY, revision=2, title=TITLE, group=GROUP, clinical=True, reason="short",
                       recover=[dict(statement="Une mesure compte 789 éléments.", revision=1, addresses=[])])
        folder = self.root / "study"
        run = StudyRun(article, time.time(), folder, self.root, lambda *args, **kwargs: None)
        state = {}

        def investigate(home, action, *extra):
            if action == "agent":
                self.assertIn("--review-original", extra)
                self.assertIn("--clinical", extra)
                self.assertIn("--completion-reason=short", extra)
                self.assertEqual(extra[extra.index("--tokens") + 1], str(writer.TOKENS))
                self.assertEqual(int(extra[extra.index("--deadline") + 1]), int(run.started + writer.MINUTES * 60 - 120))
                self.assertEqual(json.loads(Path(extra[extra.index("--recover") + 1]).read_bytes()), article["recover"])
                state.update(phase="published", turns=[dict(status="done")], editorial=dict(status="completed"))
            return sp.CompletedProcess([], 0, "", "")

        with patch.object(run, "home", return_value=self.home), patch.object(run, "study", side_effect=lambda home: state or None), patch.object(run, "investigate", investigate):
            self.assertIs(run.edit(writer.MINUTES, writer.TOKENS)[1], state)


if __name__ == "__main__":
    unittest.main()

"""One published knowledge: its sheet, a contested sentence from its request to its decision, and who may ask. No model, no network."""
from contextlib import closing
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
import unittest.mock

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "bin"))
import knowledge_exchange as exchange
import knowledge_service
import v1_titles
from v1_api import fingerprint, run
from v1_core import Problem, connect

FOUNDER, SUPERVISOR, READER = "11" * 32, "22" * 32, "33" * 32
KEY = "article-" + "a" * 24
POLICY = dict(attribution="Source", export=True, quote=False, read=True, reference=True, revoked=False)


def entry(key=KEY, title="Lac d'essai", **fields):
    article = dict(allowed=True, facts=[], id=key, kind="subject", lang="fr", lead="Le lac couvre 750 hectares. Il est ancien.", leadRefs=["source-1"], policy=dict(POLICY), published=True, relations=[], revision=1,
                   sections=[dict(heading="Histoire", text="Les travaux commencent en 1964.", refs=["source-1"])], slug=key,
                   sources=[dict(id="source-1", title="Un site · web-1 · 2026-12-01", edition="web-1", locator="https://un.example/lac", url="", policy=dict(POLICY))], title=title, type="Article") | fields
    return dict(article=article, versions=[], history=[dict(at="2026-12-01T00:00:00+00:00", id=key, op="publish", revision=article["revision"])])


def packed(key, row, **fields):
    return exchange.pack(key, row, group="geographie/lacs", alias=key[-6:], filename=key + ".json", origin="forge", **fields)


class Sheets(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(prefix="os-sheets-")
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.home = self.root / "instance"
        (self.home / "keys").mkdir(parents=True, mode=0o700)
        self.home.chmod(0o700)
        (self.home / "keys/founder.key").write_text(FOUNDER)
        (self.home / "keys/founder.key").chmod(0o600)
        with closing(connect(self.home)):
            pass
        self.dossiers = {KEY: packed(KEY, entry())}
        shown = unittest.mock.patch.object(v1_titles, "catalogue", lambda home: self.catalogue())
        shown.start()
        self.addCleanup(shown.stop)
        self.count = 0
        for name, key, actions in (("supervisor", SUPERVISOR, ["K01", "K02", "K03", "K06", "K07"]), ("reader", READER, ["K01", "K06", "K08", "K10", "K11"])):
            row = self.call("O03", FOUNDER, kind="agent", supervisor=True, identityRef=name, fingerprint=fingerprint(key))
            self.call("O07", FOUNDER, principal=row["id"], actions=actions, ceiling=10, expires=int(time.time()) + 3600)

    def catalogue(self):
        made = unittest.mock.Mock(withdrawn={}, registry=dict(rows={}))
        made.dossiers.side_effect = lambda only=None: {key: d for key, d in self.dossiers.items() if only in (None, key)}
        made.lights.side_effect = lambda: iter([dict(id=key, title=d.title, lang="fr", revision=d.revision) for key, d in self.dossiers.items()])
        made.registered.return_value = False
        made.optional.return_value = b"{}"
        return made

    def call(self, op, key=FOUNDER, **data):
        self.count += 1
        path = {"id": data["id"]} if "id" in data and op.startswith("K") and op not in ("K01", "K02", "K10", "K11") else {}
        return run(dict(op=op, key=key, home=str(self.home), body=json.dumps(data), path=path, public=False, cli=True, token=f"test-{self.count}"))

    def asked(self, key=FOUNDER, **data):
        return self.call("K07", key, **dict(dict(id=KEY, revision=1, number=1, sentence="Le lac couvre 750 hectares.", why="Il couvre 1 250 hectares."), **data))

    def test_a_sheet_gives_the_numbered_sentences_and_the_sources(self):
        found = self.call("K06", READER, id=KEY)
        self.assertEqual([row["text"] for row in found["sentences"]], ["Le lac couvre 750 hectares.", "Il est ancien.", "Les travaux commencent en 1964."])
        self.assertEqual((found["title"], found["revision"], found["sources"][0]["address"], found["sources"][0]["title"], found["requests"]), ("Lac d'essai", 1, "https://un.example/lac", "Un site", []))
        with self.assertRaises(Problem):
            self.call("K06", id="article-" + "f" * 24)

    def test_a_contested_sentence_becomes_one_request(self):
        with self.assertRaises(Problem):
            self.asked(READER)
        row = self.asked(SUPERVISOR)
        self.assertEqual((row["status"], row["target"], row["contest"]["number"]), ("queued", KEY, 1))
        self.assertEqual(self.call("K06", id=KEY)["requests"][0]["id"], row["id"])
        for wrong in (dict(), dict(sentence="Il est ancien.", number=2)):  # One change at a time on one knowledge.
            with self.assertRaises(Problem) as caught:
                self.asked(**wrong)
            self.assertEqual(caught.exception.status, 409)
        with self.assertRaises(Problem):
            self.call("K02", title="Lac d'essai", complete=True)
        self.call("K03", id=row["id"], revision=row["revision"])
        self.asked()

    def test_what_cannot_be_contested_is_refused_at_once(self):
        for wrong in (dict(revision=2), dict(sentence="Une phrase absente."), dict(why="Faux."), dict(why="x" * 1001), dict(sentence=""), dict(number="1"), dict(id="article-" + "f" * 24)):
            with self.assertRaises(Problem, msg=str(wrong)):
                self.asked(**wrong)
        self.dossiers = {KEY: packed(KEY, entry(lang="en"))}
        with self.assertRaises(Problem):
            self.asked()

    # Another title

    def another(self, letter, title, links=None, **fields):
        key = "article-" + letter * 24
        self.dossiers[key] = packed(key, entry(key, title, **fields), links=links)
        return key

    def test_the_effects_of_a_title_are_shown_before(self):
        mark = exchange.kept.__globals__["digest"]("Les travaux commencent en 1964.")
        opens = self.another("b", "Barrage", links=dict(texts={mark: [[4, 11, KEY]]}))
        self.another("c", "Étang", links=dict(names=dict(title="Étang", forms=["Lac de plaine"])))
        former = entry("article-" + "d" * 24, "Ancien titre")
        new = entry("article-" + "d" * 24, "Titre actuel", revision=2)
        new = dict(new, versions=[former["article"]], history=[*former["history"], dict(new["history"][0], op="correct")])
        self.dossiers["article-" + "d" * 24] = packed("article-" + "d" * 24, new, links=dict(names=dict(title="Titre actuel", forms=["Ancien titre"])))
        found = self.call("K08", READER, id=KEY, title="  Grand   lac ")
        self.assertEqual((found["title"], found["former"], found["taken"], found["bears"], found["count"], found["opens"]), ("Grand lac", "Lac d'essai", None, [], 1, [dict(id=opens, title="Barrage")]))
        self.assertEqual(self.call("K08", id=KEY, title="étang")["taken"]["title"], "Étang")
        self.assertEqual(self.call("K08", id=KEY, title="Lac de plaine")["bears"][0]["title"], "Étang")
        self.assertTrue(self.call("K08", id=KEY, title="ANCIEN TITRE")["taken"]["former"])  # Its address leads to the other knowledge.
        self.assertTrue(self.call("K08", id=KEY, title="Ancien-titre")["taken"]["former"])  # Another title with the same address.
        self.assertEqual((self.call("K08", id=KEY, title="Titre – actuel")["taken"]["title"], found["address"], found["formerAddress"]), ("Titre actuel", "/fr/wiki/grand-lac", "/fr/wiki/lac-d-essai"))
        for title in ("Lac d'essai", "", "x" * 201):
            with self.assertRaises(Problem):
                self.call("K08", id=KEY, title=title)

    def test_a_rename_is_asked_once_its_effects_are_known(self):
        self.another("c", "Étang", links=dict(names=dict(title="Étang", forms=["Lac de plaine"])))
        hyphen = self.another("e", "Lac-d'essai")
        with self.assertRaises(Problem) as caught:  # Both share one address, so the site gave each a longer one that no title can rebuild.
            self.call("K09", id=KEY, revision=1, title="Grand lac")
        self.assertEqual(caught.exception.status, 409)
        del self.dossiers[hyphen]
        for wrong in (dict(title="Étang"), dict(title="Lac de plaine"), dict(title="Grand lac", revision=2)):
            with self.assertRaises(Problem) as caught:
                self.call("K09", **(dict(id=KEY, revision=1) | wrong))
            self.assertEqual(caught.exception.status, 409)
        with self.assertRaises(Problem):
            self.call("K09", READER, id=KEY, revision=1, title="Grand lac")
        row = self.call("K09", id=KEY, revision=1, title="Lac de plaine", apart=True)
        self.assertEqual((row["move"]["title"], row["status"]), ("Lac de plaine", "queued"))
        for title in ("lac de plaine", "Lac-de-plaine"):  # Nobody writes a knowledge under the title that a rename waits for.
            with self.assertRaises(Problem):
                self.call("K02", title=title)
        service, seen = self.service("ACQUIRED " + json.dumps(dict(article=KEY, revision=2, seconds=1, tokens=0)))
        service.step_write()
        self.assertEqual((seen[0][3 + seen[0][3:].index("--move") + 1], "--title=Lac de plaine" in seen[0], "--group=geographie/lacs" in seen[0]), (KEY, True, True))
        self.dossiers[KEY] = packed(KEY, entry(variants={"title": [dict(lang="en", text="Test lake", revision=1, reviewed=True)]}))
        with self.assertRaises(Problem):
            self.call("K09", id=KEY, revision=1, title="Grand lac")

    # The pages that the texts cite

    def told(self, *visits):
        """What K10 gives after each visit. Each one is a day and what the page answers: paragraphs, or the name of an error."""
        import knowledge_sources as sources
        for day, answer in visits:
            page = (None, {answer}) if isinstance(answer, str) else (answer, set())
            sources.watch(self.home, self.dossiers, visit=lambda address: page, now=day * 86400)
        return self.call("K10")["items"]

    LONG = "Un long paragraphe qui explique la formation de la vallée et de ses roches rouges."

    def test_a_page_that_changed_is_told_after_two_visits(self):
        page = ["Le lac couvre 750 hectares depuis 1964.", self.LONG, "Nous sommes le 12 décembre."]
        other = ["Le lac couvre 1 250 hectares depuis 1964.", self.LONG, "Nous sommes le 3 janvier."]
        # What is not the same on two days in a row is no part of the page.
        self.assertEqual(self.told((100, page), (101, [*page[:2], "Nous sommes le 13 décembre."]), (132, [*page[:2], "Nous sommes le 9 janvier."])), [])
        self.assertEqual(self.told((163, other)), [])
        item, = self.told((165, other))
        self.assertEqual((item["state"], item["id"], [(row["number"], row["missing"]) for row in item["sentences"]]), ("changed", KEY, [(1, ["750"]), (2, []), (3, [])]))
        self.assertEqual(self.call("K10", READER)["visited"], 1)
        with unittest.mock.patch("v1_api.time.time", lambda: 166 * 86400):
            self.asked()  # Once a person asks for a check, the sentence leaves the list.
        self.assertEqual([row["number"] for row in self.told((197, other))[0]["sentences"]], [2, 3])
        # The page says something else again, so an old check says nothing of it. The doubt hides nothing told before.
        third = [other[0], self.LONG.replace("rouges", "grises")]
        self.assertEqual([row["number"] for row in self.told((228, third))[0]["sentences"]], [2, 3])
        self.assertEqual(sorted(row["number"] for row in self.told((230, third))[0]["sentences"]), [1, 2, 3])

    def test_what_moves_on_its_own_never_counts(self):
        def page(visits, late=()):
            return ["Le lac couvre 750 hectares.", self.LONG, f"Déjà {visits} visites en 1964 sur cette page.", *late]
        # The words around 1964 moved between the two first visits, so they never tell anything.
        self.assertEqual(self.told((100, page("cent")), (101, page("mille")), (132, page("deux mille")), (163, page("trois mille")), (164, page("quatre mille"))), [])
        # Two visits that each miss another part of the page confirm nothing.
        self.assertEqual(self.told((195, page("a")[1:]), (196, [page("a")[0]]), (197, page("a"))), [])
        # A figure that the text takes no more says nothing, and a new one is compared after two visits.
        self.dossiers = {KEY: packed(KEY, entry(lead="Le lac couvre 1 250 hectares."))}
        late = ["Un relevé donne 1 250 hectares."]
        self.assertEqual(self.told((228, page("b", late)), (229, page("b", late)), (260, page("b", late)), (291, page("b", late))), [])
        self.assertEqual(len(self.told((322, page("b")), (323, page("b")))), 1)

    def test_no_change_of_the_proof_is_hidden(self):
        first = ["Le lac couvre 750 hectares.", "La forêt en couvre 40.", self.LONG]
        for changed in (["Le lac couvre 700 hectares.", "La forêt en couvre 750.", self.LONG], [*first[:2], self.LONG.replace("rouges", "grises")]):
            with self.subTest(changed[0]):
                self.doCleanups()
                self.setUp()
                self.assertEqual(len(self.told((100, first), (101, first), (132, changed), (134, changed))), 1)

    def test_a_short_change_and_a_new_warning_are_told(self):
        open_, shut = "La réserve est ouverte au public pendant tout l’hiver.", "La réserve est fermée au public pendant tout l’hiver."
        first = ["Le lac couvre 750 hectares.", open_, self.LONG]
        for changed in ([first[0], shut, self.LONG], [first[0], "Attention, ce relevé est contesté.", open_, self.LONG], ["Cette page est périmée.", *first], [*first, "Ces chiffres sont retirés."]):
            with self.subTest(changed):
                self.doCleanups()
                self.setUp()
                self.assertEqual(self.told((100, first), (101, first), (132, changed)), [])
                self.assertEqual(len(self.told((134, changed))), 1)
        self.doCleanups()
        self.setUp()
        legal = [*first, "© 2026 Le site du lac. Tous droits réservés."]
        self.assertEqual(self.told((100, legal), (101, legal), (132, [*first, "© 2027 Le site du lac. Tous droits réservés."]), (134, [*first, "© 2027 Le site du lac. Tous droits réservés."])), [])

    def test_a_silent_site_says_nothing_and_a_lost_page_is_told(self):
        page = ["Le lac couvre 750 hectares depuis 1964.", self.LONG]
        self.assertEqual(self.told((100, page), (101, page), (132, "transport-timeout"), (163, "http-403"), (194, "http-503"), (225, "http-404")), [])
        self.assertEqual(self.told((227, page), (258, "http-404")), [])  # It had come back.
        item, = self.told((260, "http-404"))
        self.assertEqual((item["state"], [row["number"] for row in item["sentences"]]), ("gone", [1, 3, 2]))  # Those with a figure first, and no sentence is left out.
        self.dossiers = {KEY: packed(KEY, entry(lead="Le lac est vaste.", sections=[dict(heading="H", text="Rien de chiffré.", refs=["source-1"])]))}
        self.assertEqual([row["text"] for row in self.call("K10")["items"][0]["sentences"]], ["Le lac est vaste.", "Rien de chiffré."])

    def test_one_run_visits_each_site_once(self):
        import knowledge_sources as sources
        rows = {"https://a.example/1": (5, "ok"), "https://b.example/1": (0, "doubt-gone")}
        pages = dict.fromkeys(["https://a.example/1", "https://a.example/2", "https://a.example/3", "https://b.example/1", "https://c.example/1"])
        chosen, waiting = sources.due(rows, pages, 2 * 86400, 9)
        self.assertEqual((chosen, waiting), (["https://b.example/1", "https://a.example/2", "https://c.example/1"], 4))

    # Two texts of one knowledge

    def test_a_conflict_is_shown_side_by_side_and_settled_once(self):
        folder = self.root / "knowledge/conflicts"
        aside = packed(KEY, entry(lead="Le lac couvre 750 hectares. Il est récent."))
        name = f"{KEY}-r1-{'a' * 12}"
        for path, raw in aside.files.items():
            (folder / name / "files" / path).parent.mkdir(parents=True, exist_ok=True)
            (folder / name / "files" / path).write_bytes(raw)
        (folder / name / "conflict.json").write_text(json.dumps(dict(id=KEY, title="Lac d'essai", revision=1, origin="forge", reason="corrected on both sides", shown=KEY, at=5)))
        with unittest.mock.patch.object(exchange, "Catalogue", lambda *a, **k: self.catalogue()), unittest.mock.patch("knowledge_conflicts.Catalogue", lambda *a, **k: self.catalogue()):
            item, = self.call("K11")["items"]
            self.assertEqual((item["id"], item["choices"], [row["text"] for row in item["aside"]["sentences"] if row["alone"]]), (name, ["shown", "aside", "both"], ["Il est récent."]))
            self.assertEqual([row["text"] for row in item["shown"]["sentences"] if row["alone"]], ["Il est ancien."])
            for wrong in (dict(keep="none"), dict(keep="both"), dict(keep="both", title="Lac d'essai")):
                with self.assertRaises(Problem, msg=str(wrong)):
                    self.call("K12", id=name, **wrong)
            with self.assertRaises(Problem):
                self.call("K12", READER, id=name, keep="shown")
            row = self.call("K12", id=name, keep="both", title="Lac récent")
            self.assertEqual(row["settle"], dict(conflict=name, keep="both", title="Lac récent"))
            self.assertEqual(self.call("K11")["items"][0]["waiting"]["id"], row["id"])
        service, seen = self.service("ACQUIRED " + json.dumps(dict(article=KEY, revision=1, seconds=1, tokens=0)))
        service.step_write()
        self.assertIn("knowledge_conflicts.py", seen[0][2])
        self.assertIn("--title=Lac récent", seen[0])

    def service(self, answer):
        """The service with a writer that only prints its last line."""
        seen = []
        trade = unittest.mock.Mock(remote="", folder=self.root / "knowledge", origin="forge")
        trade.stale.return_value = False
        trade.status.side_effect = lambda **fields: fields or {}
        service = knowledge_service.Service(self.home, exchange=trade, probe=lambda: dict(available=True, blockers=[]), room=lambda *a: None)
        service.say = lambda text: None
        real = service.launch

        def launch(command, **options):
            seen.append(command)
            return real([sys.executable, "-c", "import sys; print(sys.argv[1])", answer], **options)
        service.launch = launch
        return service, seen

    def test_the_service_follows_a_contest_to_its_decision(self):
        self.call("K02", title="Un autre titre")
        row = self.asked()
        kept = dict(article=KEY, revision=1, kept=True, seconds=5, tokens=40, answer=dict(verdict="right", reason="La source le confirme.", addresses=["https://un.example/lac"]))
        service, seen = self.service("ACQUIRED " + json.dumps(kept))
        service.step_write()  # What a person waits for comes before the titles.
        self.assertIn("knowledge_correction.py", seen[0][2])
        self.assertNotIn("hectares", " ".join(seen[0]))
        folder = Path(seen[0][seen[0].index("--folder") + 1])
        self.assertEqual(json.loads((folder / "asked.json").read_text())["why"], "Il couvre 1 250 hectares.")
        done = self.call("K06", id=KEY)["requests"][0]
        self.assertEqual((done["id"], done["status"], done["answer"]["verdict"]), (row["id"], "refused", "right"))
        self.asked()
        service, _ = self.service("ACQUIRED " + json.dumps(dict(article=KEY, revision=2, seconds=5, tokens=90, answer=dict(verdict="wrong", reason="1 250 hectares.", addresses=[], changes=[dict(before="a", after="b")]))))
        service.step_write()
        done = self.call("K06", id=KEY)["requests"][0]
        self.assertEqual((done["status"], done["answer"]["changes"]), ("delivered", [dict(before="a", after="b")]))

    def test_two_changes_of_one_knowledge_never_run_together(self):
        def rows(ctx):
            for number, status in ((1, "running"), (2, "queued")):
                ctx.save(v1_titles.KIND, f"title-{number}", dict(status=status, title="T", at=0, target=KEY))
            ctx.save(v1_titles.KIND, "title-3", dict(status="queued", title="U", at=5))
        service, _ = self.service("")
        service.store(rows)
        self.assertEqual(service.store(lambda ctx: v1_titles.due(ctx, {"title-1"}), readonly=True)["id"], "title-3")
        self.assertEqual(service.store(lambda ctx: v1_titles.due(ctx, {"title-1", "title-3"}), readonly=True), None)


if __name__ == "__main__":
    unittest.main()

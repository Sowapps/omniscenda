"""A contested sentence changes only with a proof, and nothing else of the text moves. Synthetic works and answers. No model, no network."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
import unittest.mock

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "bin"))
import knowledge_correction as program
import knowledge_exchange as exchange
import v1_correction as correction
import v1_withdrawn as withdrawn
from v1_core import Problem
from v1_layout import digest

KEY = "article-" + "a" * 24
POLICY = dict(attribution="Source", export=True, quote=False, read=True, reference=True, revoked=False)
LEAD = "Le lac couvre 750 hectares. Il se trouve dans l'Hérault. Sa surface de 750 hectares varie peu."
TEXT = "Les travaux commencent en 1964. Le [barrage](article-" + "b" * 24 + ") mesure 60 m de haut. La ruffe colore l'eau."


def source(number, address):
    return dict(id=f"source-{number}", title=f"Source {number}", edition=f"web-{number} · 2026-12-01 · {'c' * 64}", locator=address, url="", policy=dict(POLICY))


def entry(**fields):
    article = dict(allowed=True, facts=[dict(id="surface", label="Surface", value="750 hectares", status="documented", reason="", refs=["source-1"])], id=KEY, kind="subject", lang="fr", lead=LEAD, leadRefs=["source-1"],
                   policy=dict(POLICY), published=True, relations=[], revision=1, sections=[dict(heading="Histoire", text=TEXT, refs=["source-2"])], slug=KEY,
                   sources=[source(1, "https://un.example/lac"), source(2, "https://deux.example/barrage")], title="Lac d'essai", type="Article") | fields
    return dict(article=article, versions=[], history=[dict(at="2026-12-01T00:00:00+00:00", id=KEY, op="publish", revision=1)])


PAGES = {
    "https://un.example/lac": ["The lake covers 1,250 hectares, not 750.", "It stands in Hérault."],
    "https://trois.example/etude": ["La surface atteint 1 250 hectares en 2024."],
    "https://deux.example/barrage": ["The dam is 62 m high."],
}


class Desk:
    """The works that the writer opens, with exact passage names."""

    def __init__(self):
        self.sent, self.documents, self.asked = {}, {}, []

    def dispatch(self, name, args, room=None):
        address = args["document"]
        self.asked.append(address)
        key = "web-" + f"{sorted(PAGES).index(address):016x}"
        self.documents[key] = dict(title="Titre de " + address[8:12], url=address, accessed="2026-12-28T20:00:00", document=key[4:] * 4, paragraphs=[(f"p{n}", text) for n, text in enumerate(PAGES[address])])
        self.sent |= {f"{key}-{n}": (key, n) for n in range(len(PAGES[address]))}
        return {}

    def ref(self, address, n=0):
        return f"web-{sorted(PAGES).index(address):016x}-{n}"


def answer(desk, verdict="wrong", changes=None, **fields):
    lake = desk.ref("https://un.example/lac")
    made = [dict(sentence=1, text="Le lac couvre 1 250 hectares.", references=[lake]), dict(sentence=3, text="Sa surface de 1 250 hectares varie peu.", references=[lake]),
            dict(sentence=7, text="1 250 hectares", references=[lake])] if changes is None else changes
    made = [dict(dropped=[]) | row for row in made]
    return dict(verdict=verdict, changes=made if verdict == "wrong" else [], evidence=[lake], reason="L'étude donne 1 250 hectares.") | fields


def agrees(prompt, **no):
    rows = json.loads(prompt)["changes"]
    return dict(rows=[dict(sentence=row["sentence"], proved="yes", complete="yes", consistent="yes") | no for row in rows], settles="yes", reason="")


class Correction(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(prefix="os-correction-")
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.record, self.desk = entry()["article"], Desk()
        self.desk.dispatch("os_read", dict(document="https://un.example/lac"))

    def passages(self):
        return program.opened(self.desk)

    def checked(self, reply, number=1):
        return correction.checked(self.record, number, reply, self.passages()[0])

    def test_sentences_and_facts_are_numbered_and_found_again(self):
        rows = correction.shown(self.record)
        self.assertEqual([row["number"] for row in rows], list(range(1, 8)))
        self.assertEqual((rows[3]["heading"], rows[3]["text"], rows[6]["fact"]), ("Histoire", "Les travaux commencent en 1964.", "Surface"))
        self.assertEqual(correction.find(self.record, "Il se trouve dans l'Hérault.", 1), 2)  # It moved, and stands once.
        self.assertIsNone(correction.find(self.record, "Absente."))
        self.assertEqual([(row["address"], row["here"]) for row in correction.cited(self.record, correction.rows(self.record)[3])], [("https://deux.example/barrage", True), ("https://un.example/lac", False)])

    def test_the_program_refuses_what_no_opened_passage_states(self):
        lake = self.desk.ref("https://un.example/lac")
        one = lambda text, refs=(lake,), n=1: [dict(sentence=n, text=text, references=list(refs))]
        self.assertEqual(len(self.checked(answer(self.desk))), 3)
        for changes in (one("Le lac couvre 1 300 hectares."), one("Le lac couvre 1 250 hectares.", ("web-0000000000000009-0",)), one("Le lac couvre 1 250 hectares.", ()), one("Le lac couvre 750 hectares."),
                        one("Il est dans l'Hérault.", n=2), one("Le lac, voir https://un.example."), one("Le barrage mesure 62 m de haut.", n=5) + one("Le lac couvre 1 250 hectares."), [], one("", n=7) + one("Le lac est grand."),
                        one("Le lac couvre 1 250 [hectares](article-" + "d" * 24 + ") hectares."), one("Le lac est grand.") * 2, one("Le lac est grand.", n=99) + one("Le lac est grand.")):
            with self.assertRaises(Problem, msg=str(changes)):
                self.checked(answer(self.desk, changes=changes))
        with self.assertRaises(Problem):
            self.checked(answer(self.desk, "right", evidence=[]))
        self.assertEqual(self.checked(answer(self.desk, "unproven", evidence=[])), [])

    def test_no_word_and_no_sign_leaves_without_its_account(self):
        self.record = entry(lead="Le lac couvre 750 hectares et abrite des hérons. La pièce est à -5 °C.")["article"]
        lake = self.desk.ref("https://un.example/lac")
        row = dict(sentence=1, text="Le lac couvre 1 250 hectares.", references=[lake])
        with self.assertRaisesRegex(Problem, "abrit, heron"):
            self.checked(answer(self.desk, changes=[row]))
        for wrong in (dict(words="et abrite des hérons", references=[]), dict(words="et abrite des cygnes", references=[lake]), dict(words="abrite", references=[lake])):
            with self.assertRaises(Problem, msg=str(wrong)):
                self.checked(answer(self.desk, changes=[dict(row, dropped=[wrong])]))
        ifs = dict(self.record, lead="Le site abrite 750 hérons et des ifs. La nuit, il fait −5 °C le matin et 5 °C le soir.")
        self.record = ifs
        with self.assertRaisesRegex(Problem, "ifs"):  # A short word says as much as a long one.
            self.checked(answer(self.desk, changes=[dict(sentence=1, text="Le site abrite 1 250 hérons.", references=[lake])]))
        with self.assertRaisesRegex(Problem, "stands with this sign"):
            self.checked(answer(self.desk, changes=[dict(sentence=2, text="La nuit, il fait 5 °C le matin et −5 °C le soir.", references=[lake])]), 2)
        self.record = entry(lead="Le lac couvre 750 hectares et abrite des hérons. La pièce est à -5 °C.")["article"]
        self.assertEqual(correction.spoken("Il n'abrite pas de hérons.") - correction.spoken("Il abrite des hérons."), {"n", "pas"})
        made = self.checked(answer(self.desk, changes=[dict(row, dropped=[dict(words="et abrite des hérons", references=[lake])])]))
        self.assertEqual(made[0]["dropped"][0]["words"], "et abrite des hérons")  # The reader judges these words with their passage.
        for text in ("Le lac couvre -1 250 hectares et abrite des hérons.", "Le lac couvre −750 hectares et abrite des hérons."):
            with self.assertRaisesRegex(Problem, "stands with this sign"):
                self.checked(answer(self.desk, changes=[dict(row, text=text)]))
        with self.assertRaisesRegex(Problem, "stands with this sign"):
            self.checked(answer(self.desk, changes=[dict(sentence=2, text="La pièce est à 5 °C.", references=[lake])]), 2)

    def test_a_figure_said_twice_keeps_its_place_and_its_sign(self):
        lake = self.desk.ref("https://un.example/lac")
        self.record = dict(self.record, lead="Le lac couvre 750 hectares, avec −5 °C sous abri le matin et 5 °C sous abri le soir.")
        with self.assertRaisesRegex(Problem, "stands with this sign"):
            self.checked(answer(self.desk, changes=[dict(sentence=1, text="Le lac couvre 1 250 hectares, avec 5 °C sous abri le matin et −5 °C sous abri le soir.", references=[lake])]))
        self.checked(answer(self.desk, changes=[dict(sentence=1, text="Le lac couvre 1 250 hectares, avec −5 °C sous abri le matin et 5 °C sous abri le soir.", references=[lake])]))

    def test_the_link_of_a_twin_sentence_stays(self):
        lead = "Le lac abrite 750 hérons. Il est calme. Le lac abrite 750 hérons."
        former = entry(lead=lead, facts=[])
        spot = lead.rindex("hérons")
        place = [len(lead[:spot].encode()), len(lead[:spot + 6].encode()), "article-" + "1" * 24]
        links = dict(texts={digest(lead): [place]}, refused={}, names=dict(title="Lac d'essai", forms=[]))
        new = deepcopy(former["article"])
        new["lead"] = "Le lac abrite 1 250 hérons. Il est calme. Le lac abrite 750 hérons."
        moved = correction.followed(former["article"], new, links, [dict(sentence=1, before="Le lac abrite 750 hérons.", after="Le lac abrite 1 250 hérons.")])
        (a, b, _), = moved["texts"][digest(new["lead"])]
        self.assertEqual((new["lead"].encode()[a:b].decode(), a > 40), ("hérons", True))

    def test_the_links_of_the_other_sentences_stay(self):
        lead = "Près d'Agde, le lac couvre 750 hectares. Il se trouve dans l'Hérault, près de Lodève. Sa surface de 750 hectares varie peu."
        former = entry(lead=lead, facts=[])
        self.record = former["article"]
        spot = lambda text, name, target: [len(text[:text.index(name)].encode()), len(text[:text.index(name) + len(name)].encode()), "article-" + target * 24]
        links = dict(texts={digest(lead): [spot(lead, "Agde", "1"), spot(lead, "Hérault", "2"), spot(lead, "Lodève", "3")]}, refused={digest(lead): [spot(lead, "surface", "4")]}, names=dict(title="Lac d'essai", forms=[]))
        lake = self.desk.ref("https://un.example/lac")
        changes = self.checked(answer(self.desk, changes=[dict(sentence=1, text="Près d'Agde, ce lac couvre 1 250 hectares.", references=[lake]), dict(sentence=3, text="Sa surface de 1 250 hectares varie peu.", references=[lake])]))
        new = correction.corrected(former, changes, self.passages()[1])["article"]
        moved = correction.followed(former["article"], new, links, changes)
        exchange.verified(KEY, new, exchange.kept(new, moved))
        self.assertEqual([new["lead"].encode()[a:b].decode() for a, b, _ in moved["texts"][digest(new["lead"])]], ["Agde", "Hérault", "Lodève"])
        self.assertEqual([new["lead"].encode()[a:b].decode() for a, b, _ in moved["refused"][digest(new["lead"])]], ["surface"])

    def made(self, changes=None, former=None):
        _, pages, _ = self.passages()
        former = former or entry()
        return former, correction.corrected(former, correction.checked(former["article"], 1, answer(self.desk, changes=changes), self.passages()[0]), pages, at="2026-12-28T21:00:00+00:00")

    def test_only_the_changed_sentences_move(self):
        former, new = self.made()
        article = new["article"]
        self.assertEqual(article["lead"], LEAD.replace("750", "1 250"))
        self.assertEqual((article["sections"], article["facts"][0]["value"], article["revision"]), (former["article"]["sections"], "1 250 hectares", 2))
        self.assertEqual((new["versions"], len(new["history"]), new["history"][1]["op"]), ([former["article"]], 2, "correct"))
        # The page was read again: the same source, with the edition that proves the new figure. The former version keeps its own.
        self.assertEqual([row["id"] for row in article["sources"]], ["source-1", "source-2"])
        self.assertNotEqual(article["sources"][0]["edition"], former["article"]["sources"][0]["edition"])
        exchange.tree.DELIVERY["entry_revisions"](new, KEY)

    def test_a_new_work_becomes_a_source_of_its_passage(self):
        self.desk.dispatch("os_read", dict(document="https://trois.example/etude"))
        _, new = self.made([dict(sentence=1, text="Le lac couvre 1 250 hectares en 2024.", references=[self.desk.ref("https://trois.example/etude")])])
        added = new["article"]["sources"][2]
        self.assertEqual((added["locator"], new["article"]["leadRefs"]), ("https://trois.example/etude", ["source-1", added["id"]]))
        self.assertEqual(new["article"]["sections"][0]["refs"], ["source-2"])

    def test_a_removed_sentence_leaves_the_others_whole(self):
        lake = self.desk.ref("https://un.example/lac")
        gone = [dict(words="Le lac couvre 750 hectares.", references=[lake])]
        _, new = self.made([dict(sentence=1, text="", references=[lake], dropped=gone)])
        self.assertEqual(new["article"]["lead"], "Il se trouve dans l'Hérault. Sa surface de 750 hectares varie peu.")
        alone = entry(lead="Une seule phrase fausse.", facts=[])
        with self.assertRaisesRegex(Problem, "would be empty"):
            self.record = alone["article"]
            self.made([dict(sentence=1, text="", references=[lake], dropped=[dict(words="Une seule phrase fausse.", references=[lake])])], alone)

    def test_any_other_loss_stops_the_correction(self):
        former, new = self.made()
        other = deepcopy(new["article"])
        other["sections"][0]["text"] = other["sections"][0]["text"].replace("60 m", "haut")
        changes = correction.checked(former["article"], 1, answer(self.desk), self.passages()[0])
        self.assertEqual(correction.losses(former["article"], new["article"], changes), [])
        self.assertEqual(correction.losses(former["article"], other, changes), ["figure 60"])
        with self.assertRaises(Problem):
            self.made(former=entry(variants={"lead": [dict(lang="en", text="The lake.", revision=1, reviewed=True)]}))

    def test_what_was_corrected_never_comes_back(self):
        gone = [withdrawn.statement("Le lac couvre 750 hectares.", "Le lac couvre 1 250 hectares."), withdrawn.statement("Le [barrage](article-x) est rouge.")]
        for text in ("Le lac couvre 750 hectares.", "La surface du lac est de 750 hectares.", "Le barrage est rouge."):
            self.assertTrue(withdrawn.brought_back(text, gone), text)
        for text in ("Les travaux commencent en 1964.", "Le lac couvre 1 250 hectares.", "Une forêt de 750 hectares entoure une ville plus au nord.", "Le barrage est haut."):
            self.assertFalse(withdrawn.brought_back(text, gone), text)
        # None is forgotten, however many came after it.
        many = {"withdrawn": gone}
        for n in range(100):
            many = withdrawn.joined(many, {"withdrawn": [withdrawn.statement(f"Une autre phrase numéro {n}.")]})
        self.assertTrue(withdrawn.brought_back("Le lac couvre 750 hectares.", withdrawn.verified(many)["withdrawn"]))
        with self.assertRaises(Problem):
            withdrawn.verified({"withdrawn": gone * 1001})

    def test_the_other_passages_keep_their_layout(self):
        digest = exchange.details.digest
        new = dict(self.record, lead=LEAD.replace("750", "1 250"), revision=2)
        base = SimpleNamespace(entry=dict(article=self.record), layout=json.dumps(dict(id=KEY, revision=1, texts={digest(LEAD): [1], digest(TEXT): [2]})).encode())
        made = json.dumps(dict(texts={digest(new["lead"]): [3], digest(TEXT): [4]}))
        self.assertEqual(json.loads(program.same_layout(base, made, new)), dict(id=KEY, revision=2, texts={digest(new["lead"]): [3], digest(TEXT): [2]}))
        self.assertEqual(json.loads(program.same_layout(base, None, new))["texts"], {digest(TEXT): [2]})
        base.layout = None
        self.assertEqual(json.loads(program.same_layout(base, made, new))["texts"], {digest(new["lead"]): [3]})
        self.assertIsNone(program.same_layout(base, None, new))

    # The whole run

    def run_with(self, replies, opinions=None, desk=None, clinical=False, links=None):
        """The published edition stands in a private exchange. `replies` are the answers of the writer, `opinions` those of the reader."""
        folder = self.root / "asked"
        folder.mkdir(exist_ok=True)
        (folder / "asked.json").write_text(json.dumps(dict(sentence="Le lac couvre 750 hectares.", number=1, why="Il couvre 1 250 hectares.")))
        base = SimpleNamespace(identity=KEY, withdrawn=False, revision=1, entry=entry(), assets={}, layout=None, title="Lac d'essai", files={},
                               decisions={}, links=links or {}, meta=dict(group="geographie/lacs", alias="lac-d-essai", filename=KEY + ".json", clinical=clinical, meaning="Un lac."))
        trade = unittest.mock.Mock(origin="forge")
        seen = []

        def invoke(prompt, schema, model, effort, seconds, *, usage, telemetry, research=None):
            usage.update(total_tokens=100)
            seen.append(json.loads(prompt))
            return replies.pop(0) if research is not None else (opinions.pop(0) if opinions else agrees(prompt))

        with unittest.mock.patch.object(program, "Catalogue") as catalogue, unittest.mock.patch("title_acquisition.layout_once", lambda *a: dict(layout=None, tokens=0)):
            catalogue.return_value.dossiers.return_value = {KEY: base}
            done = program.correct(trade, folder, KEY, 1, invoke, lambda text: None, desk or self.desk)
        return done, trade, seen, folder

    def test_a_proved_error_gives_a_new_edition_with_its_account(self):
        done, trade, seen, _ = self.run_with([answer(self.desk)])
        dossier = trade.accept.call_args.args[0]
        self.assertEqual((done["revision"], dossier.revision, len(done["answer"]["changes"]), done["tokens"]), (2, 2, 3, 200))
        self.assertEqual(done["answer"]["addresses"], ["https://un.example/lac"])
        self.assertEqual((dossier.decisions["withdrawn"][0], dossier.meta["meaning"], dossier.meta["clinical"]), (withdrawn.statement("Le lac couvre 750 hectares.", "Le lac couvre 1 250 hectares."), "Un lac.", False))
        # The reader sees the passages and never the thoughts of the writer.
        self.assertEqual(seen[1]["changes"][0]["passages"][0]["text"], PAGES["https://un.example/lac"][0])
        self.assertNotIn("reason", seen[1])

    def test_without_a_proof_the_text_stays(self):
        for verdict in ("right", "unproven"):
            with self.subTest(verdict):
                self.setUp()
                done, trade, seen, _ = self.run_with([answer(self.desk, verdict)])
                self.assertEqual((done["kept"], done["answer"]["verdict"], len(seen)), (True, verdict, 1))
                trade.accept.assert_not_called()

    def test_two_refusals_of_the_reader_keep_the_text(self):
        no = lambda: dict(rows=[dict(sentence=n, proved="no", complete="yes", consistent="yes") for n in (1, 3, 7)], settles="yes", reason="Le passage parle d'un autre lac.")
        done, trade, seen, _ = self.run_with([answer(self.desk), answer(self.desk)], [no(), no()])
        self.assertEqual((done["kept"], done["answer"]["verdict"]), (True, "unproven"))
        self.assertIn("autre lac", done["answer"]["reason"])
        self.assertEqual(seen[2]["refused"], "Le passage parle d'un autre lac.")  # The second answer knows why the first one was refused.
        trade.accept.assert_not_called()

    def test_a_clinical_statement_needs_a_recognized_work(self):
        done, trade, seen, _ = self.run_with([answer(self.desk), answer(self.desk)], clinical=True)
        self.assertEqual((done["kept"], len(seen)), (True, 2))  # The reader is not even asked.
        self.assertIn("health authority", seen[1]["refused"])
        self.assertEqual(done["answer"]["reason"], "La correction proposée n’a pas pu être prouvée.")  # A person never reads a message between programs.
        trade.accept.assert_not_called()

    def test_a_cut_never_pays_the_same_answer_twice(self):
        def cut(*args, **options):
            raise RuntimeError("quota")

        with unittest.mock.patch.object(correction, "judge", cut), self.assertRaises(RuntimeError):
            self.run_with([answer(self.desk)])
        desk = Desk()
        done, _, seen, folder = self.run_with([], desk=desk)
        self.assertEqual((desk.asked, len(seen), done["revision"], done["tokens"]), (["https://un.example/lac"], 1, 2, 200))
        self.assertNotIn("The lake covers", "".join(path.read_text() for path in folder.glob("*.json")))  # The words of a publisher are never kept.


if __name__ == "__main__":
    unittest.main()

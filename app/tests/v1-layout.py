"""A layout never changes a text. The program and the reader count words in the same way. No model, no network."""
import json
from pathlib import Path
import random
import subprocess
import sys
import unittest
import unittest.mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bin"))
import v1_layout as layout
from v1_core import Problem

TEXT = ("La valve se ferme mal. Le sang reflue alors vers l’oreillette. La revue énumère les contre-indications : un caillot, "
        "une fuite, des calcifications ou une autre maladie. Elle date de 2025.\n\nLe score est inférieur à 1,5 cm² selon M. Martin. "
        "Il dit : « Rien n’est établi. » Voir [la valve mitrale](subject-1), puis la suite.")


class Layout(unittest.TestCase):
    def numbers(self, *starts):
        """The number of the piece that begins with each text."""
        rows = layout.shown(TEXT)
        return [next(int(r.split("|")[0].strip("*")) for r in rows if r.split("| ", 1)[1].startswith(s)) for s in starts]

    def test_sentences_are_marked_and_clauses_only_numbered(self):
        rows = layout.shown(TEXT)
        self.assertEqual(" ".join(r.split("| ", 1)[1] for r in rows), " ".join(TEXT.split()))
        begins = [r.split("| ", 1)[1][:12] for r in rows if "*" in r.split("|")[0]]
        self.assertEqual(begins, ["La valve se ", "Le sang refl", "La revue énu", "Elle date de", "Le score est", "Il dit :", "Voir [la val"])

    def test_a_list_and_paragraphs_keep_every_word(self):
        first, items, after = self.numbers("Le sang")[0], self.numbers("un caillot", "une fuite", "des calc"), self.numbers("Elle date")[0]
        breaks = layout.faithful(TEXT, layout.chosen(TEXT, dict(paragraphs=[first], lists=[dict(items=items, after=after)])))
        self.assertEqual([kind for _, kind in breaks], ["p", "li", "li", "li", "p"])
        blocks = layout.rebuilt(TEXT, breaks)
        self.assertEqual(blocks[2:5], ["un caillot,", "une fuite,", "des calcifications ou une autre maladie."])
        self.assertEqual(" ".join(blocks).split(), TEXT.split())

    def test_the_last_two_items_can_be_separated_without_a_comma(self):
        text = "Huit signes : une organisation ordonnée, la croissance et le développement, la transformation de l'énergie et l'évolution. Rien et tout."
        rows = [r.split("| ", 1) for r in layout.shown(text)]
        self.assertEqual([r[1] for r in rows], ["Huit signes :", "une organisation ordonnée,", "la croissance et le développement,",
                                                "la transformation de l'énergie", "et l'évolution.", "Rien et tout."])
        self.assertEqual([r[0].endswith("*") for r in rows], [True, False, False, False, False, True])
        cut = layout.faithful(text, layout.chosen(text, dict(paragraphs=[], lists=[dict(items=[2, 3, 4, 5], after=6)])))
        self.assertEqual(layout.rebuilt(text, cut)[3:], ["la transformation de l'énergie", "et l'évolution.", "Rien et tout."])
        # One item stays whole when the model leaves the word where it is, and no paragraph can begin there.
        whole = layout.chosen(text, dict(paragraphs=[5], lists=[dict(items=[2, 3, 4], after=6)]))
        self.assertEqual(layout.rebuilt(text, whole)[3], "la transformation de l'énergie et l'évolution.")
        # Without an announced enumeration nothing more is offered.
        for plain in ("Le chat, le chien et la souris dorment.", "Il dit : le chat et la souris dorment."):
            self.assertFalse([r for r in layout.shown(plain) if r.split("| ", 1)[1].startswith("et ")], plain)

    def test_numbers_that_would_break_a_sentence_are_ignored(self):
        clause, items = self.numbers("une fuite")[0], self.numbers("un caillot", "une fuite", "des calc")
        for answer in (dict(paragraphs=[clause, 0, 1, 99, -3], lists=[]), dict(paragraphs=[], lists=[dict(items=items[:2], after=0)]),
                       dict(paragraphs=[], lists=[dict(items=items, after=0)]), dict(paragraphs=[], lists=[dict(items=items[::-1], after=0)]),
                       dict(paragraphs=[], lists=[dict(items=[1, 2, 3], after=0)]), dict(paragraphs=[], lists=[dict(items=items, after=clause)])):
            self.assertEqual(layout.chosen(TEXT, answer), [], answer)

    def test_a_long_block_is_cut_at_the_end_of_a_sentence(self):
        text = " ".join(f"La phrase numéro {i} dit une chose simple et courte." for i in range(40))
        breaks = layout.faithful(text, layout.chosen(text, dict(paragraphs=[], lists=[])))
        self.assertLessEqual(layout.longest(text, breaks), layout.LONGEST)
        self.assertTrue(all(block.startswith("La phrase") for block in layout.rebuilt(text, breaks)))

    def test_a_wrong_layout_is_refused(self):
        count = len(layout.words(TEXT))
        for breaks in ([[0, "p"]], [[count, "p"]], [[3, "h2"]], [[5, "p"], [3, "p"]], [[3, "p"], [3, "li"]], [["3", "p"]], [[True, "p"]]):
            with self.assertRaises(Problem, msg=breaks):
                layout.faithful(TEXT, breaks)
        record = dict(id="article-a", revision=1, lead=TEXT, sections=[])
        good = dict(id="article-a", revision=1, texts={layout.digest(TEXT): [[5, "p"]]})
        self.assertEqual(layout.verified(record, good), good)
        for change in (dict(id="article-b"), dict(revision=2), dict(texts={layout.digest("Autre."): [[1, "p"]]})):
            with self.assertRaises(Problem):
                layout.verified(record, {**good, **change})

    def test_a_link_is_never_cut(self):
        text = ("Causes : une fuite, l’[atteinte mitrale, aortique](subject-2), un caillot et [autre chose. Enfin](subject-3)! "
                "Voir (p. 12) et Martin et al. 2020. Il a dit : « C’est établi. » selon elle.")
        self.assertEqual([w for w, _, _ in layout.words(text)][4], "l’[atteinte mitrale, aortique](subject-2),")
        rows = [r.split("| ", 1) for r in layout.shown(text)]
        self.assertEqual([r[1] for r in rows if "*" in r[0]], ["Causes :", "Voir (p. 12) et Martin et al. 2020.", "Il a dit :"])
        count = len(layout.words(text))
        for place in range(1, count):
            layout.faithful(text, [[place, "li"]])
        with self.assertRaises(Problem), unittest.mock.patch.object(layout, "WORD", layout.re.compile(r"\S+")):
            layout.faithful(text, [[5, "p"]])
        script = r"""require $argv[1] . '/vendor/autoload.php'; $case = json_decode(stream_get_contents(STDIN), true);
            $page = static fn(array $breaks): string => (function (string $t, array $b): string { self::$layouts = [hash('sha256', $t) => $b];
                return self::prose($t, '', ['subject-2' => '/fr/wiki/a', 'subject-3' => '/fr/wiki/b']); })->bindTo(null, App\PrivateV1\WikiHtml::class)($case['text'], $breaks);
            $words = static fn(string $h): array => preg_split('/\s+/u', trim(preg_replace('/\s+/u', ' ', strip_tags(str_replace(['</p>', '</li>'], ' ', $h)))));
            $plain = $page([]);
            for ($i = 1; $i < $case['count']; ++$i) { $cut = $page([[$i, 'li']]);
                if ($words($cut) !== $words($plain) || substr_count($cut, '<a ') !== 2 || str_contains($cut, '](')) { exit("Cut $i"); } } echo 'OK';"""
        done = subprocess.run(["php", "-r", script, str(ROOT)], input=json.dumps(dict(text=text, count=count)), capture_output=True, text=True, timeout=30)
        self.assertEqual(done.stdout, "OK", done.stderr[-500:])

    def test_the_model_returns_numbers_and_never_text(self):
        def strings(part):
            return part["type"] == "string" or any(map(strings, part.get("properties", {}).values())) or "items" in part and strings(part["items"])
        self.assertFalse(strings(layout.SCHEMA))
        asked = []
        def invoke(prompt, schema, *args, usage, telemetry):
            asked.append(json.loads(prompt))
            return dict(parts=[dict(part=2, paragraphs=[2], lists=[]), dict(part=9, paragraphs=[1], lists=[])])
        record = dict(id="article-a", revision=3, title="Valve", lead="Une seule phrase.", sections=[dict(heading="A", text=TEXT)])
        result = layout.verified(record, layout.lay_out(record, invoke))
        self.assertEqual((len(asked), list(result["texts"])), (1, [layout.digest(TEXT)]))

    def test_the_reader_shows_the_same_words_as_the_program(self):
        """Every published text, with random positions, a damaged layout and none."""
        random.seed(5)
        folder = ROOT.parent / "knowledges"
        records = [json.loads(path.read_text(encoding="utf-8")) for path in folder.glob("*/*/*/*/article-*/record.json")]
        cases = []
        for text in [TEXT, *(text for record in records for text in layout.texts(record) if text.strip())]:
            count = len(layout.words(text))
            places = sorted(random.sample(range(1, count), min(5, count - 1))) if count > 1 else []
            breaks = [[p, random.choice(["p", "li"])] for p in places]
            cases.append(dict(text=text, breaks=layout.faithful(text, breaks), blocks=layout.rebuilt(text, breaks)))
        script = r"""require $argv[1] . '/vendor/autoload.php'; use App\PrivateV1\TextLayout;
            $flat = static fn(array $blocks): array => array_merge([], ...array_column($blocks, 1));
            foreach (json_decode(stream_get_contents(STDIN), true) as $n => $case) {
                $key = hash('sha256', trim($case['text']));
                if ($flat(TextLayout::blocks($case['text'], [$key => $case['breaks']])) !== $case['blocks']) { exit("Different text $n"); }
                $plain = TextLayout::blocks($case['text'], []);
                foreach ([[[1, 'script']], [[2, 'p'], [1, 'p']], [[1, 'p'], [1, 'li']], [[0, 'p']], [[99999, 'p']], [['1', 'p']], [[1]], ['p']] as $bad) {
                    if ($plain !== TextLayout::blocks($case['text'], [$key => $bad])) { exit("Damaged layout used $n"); }
                }
                if (array_unique(array_column($plain, 0)) !== ['p']) { exit("Invented list $n"); }
            } echo 'OK';"""
        done = subprocess.run(["php", "-r", script, str(ROOT)], input=json.dumps(cases), capture_output=True, text=True, timeout=60)
        self.assertEqual(done.stdout, "OK", done.stderr[-500:])
        self.assertGreater(len(cases), 100)

    def test_every_stored_layout_is_faithful(self):
        """A text corrected since then keeps its own paragraphs. It never blocks a delivery."""
        texts = {}
        for path in (ROOT.parent / "knowledges").glob("*/*/*/*/article-*/record.json"):
            record = json.loads(path.read_text(encoding="utf-8"))
            texts[record["id"]] = {layout.digest(text): text for text in layout.texts(record)}
        stored = list((ROOT / "catalogue/layouts").glob("*.json"))
        self.assertTrue(stored)
        for path in stored:
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["id"], path.stem)
            for key, breaks in data["texts"].items():
                if key in texts.get(path.stem, {}):
                    layout.faithful(texts[path.stem][key], breaks)


if __name__ == "__main__":
    unittest.main()

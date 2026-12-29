"""What a text states of its subject: found by two agents, placed by a program, kept beside the text. No model, no network."""
import json
from pathlib import Path
import sys
import unittest

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "bin"))
import knowledge_details as program
import v1_details as details
from v1_core import Problem

OTHER, SELF = "article-" + "b" * 24, "article-" + "a" * 24
LEAD = "Le lac est à environ 140 m d'altitude. Il se trouve dans l'Hérault. Un autre lac voisin fait 3 km."
TEXT = "Les travaux commencent le 12 avril 1964 et durent 5 ans. En 1964, 80 habitants partent, puis 80 autres. La ruffe colore l'eau."
RECORD = dict(id=SELF, title="Lac d'essai", lead=LEAD, sections=[dict(heading="Histoire", text=TEXT, refs=["s"])])
ABOUT = {OTHER: ("Hérault (département)", "Un département français.")}


def collected(**fields):
    return dict(dict(nature="lac artificiel", facts=[], relations=[], missing=[]), **fields)


class Agents:
    """The first answer comes from the collector, the second one from the verifier."""

    def __init__(self, first, good=None):
        self.first, self.good, self.asked = first, good, []

    def __call__(self, prompt, *rest, usage, **options):
        usage.update(requests=1, total_tokens=100)
        self.asked.append(json.loads(prompt))
        if len(self.asked) % 2:
            return self.first
        rows = self.asked[-1]["rows"]
        return dict(good=[row["number"] for row in rows] if self.good is None else self.good)


def values(found, record=RECORD):
    parts = {details.digest(t): t.strip().encode() for t in details.texts(record)}
    return [(label, parts[mark][a:b].decode()) for mark, a, b, label in found["facts"]]


class Details(unittest.TestCase):
    def read(self, first, good=None):
        agents, usage = Agents(first, good), {}
        found = details.described(RECORD, ABOUT, agents, usage)
        details.verified(SELF, RECORD, found)
        self.assertEqual(usage["total_tokens"], 100 * len(agents.asked))
        return found, agents

    def test_a_value_stands_word_for_word_with_what_qualifies_it(self):
        found, _ = self.read(collected(facts=[
            dict(sentence=1, value="140 m", label="altitude"), dict(sentence=4, value="12 avril 1964", label="Début des travaux"),
            dict(sentence=1, value="150 m", label="Une valeur absente"), dict(sentence=2, value="140 m", label="Une autre phrase"),
            dict(sentence=5, value="80", label="Deux fois dans la phrase"), dict(sentence=4, value="64", label="Un morceau de nombre"),
            dict(sentence=2, value="l'Hérault", label="Sans chiffre"), dict(sentence=99, value="1", label="Hors du texte")]))
        self.assertEqual(values(found), [("Altitude", "environ 140 m"), ("Début des travaux", "12 avril 1964")])
        self.assertEqual(found["nature"], [details.digest(LEAD), "Lac artificiel"])

    def test_a_doubt_of_the_second_agent_keeps_nothing(self):
        first = collected(facts=[dict(sentence=1, value="140 m", label="Altitude")], relations=[dict(subject=1, kind="located_in", sentence=2)], missing=[dict(sentence=6, name="ruffe")])
        found, agents = self.read(first, good=[3])
        self.assertEqual((found["facts"], found["missing"], found.get("nature")), ([], [], None))
        self.assertEqual([row[1:] for row in found["relations"]], [["located_in", OTHER]])
        # It sees each finding with its sentence, and never the instructions of the first one.
        self.assertIn("se trouve dans", agents.asked[1]["rows"][2]["finding"])
        self.assertNotIn("nature:", agents.asked[1]["task"][:80])

    def test_a_relation_binds_a_known_subject_once(self):
        found, _ = self.read(collected(relations=[dict(subject=2, kind="part_of", sentence=2), dict(subject=1, kind="located_in", sentence=2), dict(subject=1, kind="part_of", sentence=2)]))
        self.assertEqual([row[1:] for row in found["relations"]], [["located_in", OTHER]])

    def test_a_corrected_passage_loses_its_facts_and_is_read_again(self):
        found, _ = self.read(collected(facts=[dict(sentence=1, value="140 m", label="Altitude"), dict(sentence=4, value="5 ans", label="Durée des travaux")]))
        self.assertFalse(details.waiting(RECORD, found))
        changed = dict(RECORD, lead=LEAD.replace("140", "150"))
        kept = details.kept(changed, found)
        details.verified(SELF, changed, kept)
        self.assertEqual(values(kept, changed), [("Durée des travaux", "5 ans")])
        self.assertTrue(details.waiting(changed, kept))
        self.assertNotIn("nature", kept)  # The passage that said it is another one.
        self.assertEqual(details.kept(dict(RECORD, lead="Autre.", sections=[]), found), {})
        self.assertTrue(details.waiting(RECORD, dict(found, task=0)))

    def test_a_value_is_never_a_part_of_a_longer_one(self):
        text = "Le sommet est à 1 407 m, soit de 3 à 5 % de plus. Il fait −12 °C. Une eau à 5 g par litre et 1.250 pas. Entre 5 et 7 km séparent les deux."
        record = dict(id=SELF, title="Mont d'essai", lead=text, sections=[])
        for value in ("407 m", "5 %", "12 °C", "5 g", "250 pas", "7 km", "1"):
            a = text.index(value) if value != "1" else text.index("1 407")
            self.assertFalse(details.whole(text, a, a + len(value)), value)
            mark, start = details.digest(text), len(text[:a].encode())
            with self.assertRaises(Problem, msg=value):
                details.verified(SELF, record, dict(task=1, read=[mark], facts=[[mark, start, start + len(value.encode()), "Valeur"]], relations=[], missing=[]))
        for value in ("1 407 m", "de 3 à 5 %", "−12 °C", "5 g par litre", "Entre 5 et 7 km"):
            self.assertTrue(details.whole(text, text.index(value), text.index(value) + len(value)), value)

    def test_a_ceiling_a_range_and_a_rate_are_no_value(self):
        for text, value in (("Le niveau oscille de 5 m à 10 m.", "5 m"), ("Le niveau oscille de 5 m à 10 m.", "10 m"), ("Entre 1959 et 1970.", "1959"), ("La hauteur ne dépasse pas 10 m.", "10 m"), ("La voûte dépasse parfois 40 mètres.", "40 mètres"),
                            ("Un taux inférieur à 5 %.", "5 %"), ("Il faut 5 g pour un litre.", "5 g"), ("Il contient 5 g de sel par litre.", "5 g"), ("Il pèse 5 ou 6 kg.", "5"), ("Il descend sous 5 m.", "5 m"),
                            ("Il fait environ 15 millions de degrés Celsius.", "environ 15"), ("Il fait bien 15 millions de degrés.", "15 millions"), ("Il mesure 442 m.", "442"), ("Il couvre 5 km carrés.", "5 km"), ("Il dure 5 h 30.", "5 h"),
                            ("Il fait 15 degrés Celsius.", "15 degrés"), ("Une eau à 5 g de sel au litre.", "5 g"), ("Il coûte 5 € le kilo.", "5 €"), ("Il rend 80 kg l’hectare.", "80 kg"),
                            ("La hausse atteint +21,67 % en un an.", "21,67 %"), ("La constante vaut 73,04 ± 1,04 km/s.", "73,04"), ("Elle touche 6–9 % des adultes.", "6"), ("Il réunit 6 795 espèces.", "6 795"),
                            ("Il ouvre le 5 avril 2021.", "2021"), ("Il ouvre le 5 avril 2021.", "avril 2021"), ("Il ouvre le 5 avril 2021.", "5 avril"), ("Il ouvre le 5 avril 2021.", "5")):
            self.assertFalse(details.whole(text, text.index(value), text.index(value) + len(value)), (text, value))
        for text, value in (("Il culmine à 658 m, au nord.", "658 m"), ("Il atteint 658 m.", "658 m"), ("Créé en 1964 par le département.", "1964"), ("Il y a 80 habitants et 20 maisons.", "80 habitants"), ("Il passe à 5 m de la route.", "5 m"),
                            ("Les travaux durent 5 ans.", "5 ans"), ("Créé en 1964 par une loi.", "1964"), ("Il ouvre le 5 avril 2021.", "5 avril 2021"), ("Il réunit 6 795 espèces.", "6 795 espèces"), ("La hausse atteint +21,67 % en un an.", "+21,67 %"), ("En 1964 ouvre le barrage.", "1964"), ("Il fait environ 15 millions de degrés Celsius.", "environ 15 millions de degrés Celsius"), ("Il compte 15 millions d'habitants.", "15 millions d'habitants")):
            self.assertTrue(details.whole(text, text.index(value), text.index(value) + len(value)), (text, value))

    def test_a_passage_read_once_keeps_its_facts(self):
        old = dict(task=1, read=["a", "b"], facts=[["a", 0, 5, "Altitude"]], relations=[["a", "is_a", "t1"]], missing=[], nature=["a", "Lac"])
        new = dict(task=1, read=["a", "b", "c"], facts=[["c", 0, 4, "Année"]], relations=[["c", "uses", "t1"], ["c", "uses", "t2"]], missing=[["c", "Digue"]])
        made = details.merged(old, new)
        self.assertEqual((made["read"], made["facts"], made["relations"], made["missing"], made["nature"]),
                         (["a", "b", "c"], [["a", 0, 5, "Altitude"], ["c", 0, 4, "Année"]], [["a", "is_a", "t1"], ["c", "uses", "t2"]], [["c", "Digue"]], ["a", "Lac"]))
        self.assertEqual(details.merged({}, new), new)
        self.assertEqual(details.merged(old, dict(new, task=2)), dict(new, task=2))  # Other instructions read everything again.
        self.assertEqual(details.joined(new, old), details.joined(old, new))

    def test_a_space_that_never_breaks_hides_no_value(self):
        text = "Il atteint 1\u202f274\u00a0m au nord."
        a, b = details.placed(text, 0, len(text), "1 274 m")
        self.assertEqual(text[a:b], "1\u202f274\u00a0m")

    def test_a_missing_subject_leaves_with_its_passage(self):
        found, _ = self.read(collected(missing=[dict(sentence=1, name="lac"), dict(sentence=6, name="ruffe")]))
        self.assertEqual([name for _, name in found["missing"]], ["lac", "ruffe"])
        self.assertEqual([name for _, name in details.kept(dict(RECORD, lead="Autre début."), found)["missing"]], ["ruffe"])
        with self.assertRaises(Problem):
            details.verified(SELF, RECORD, dict(found, missing=[[found["missing"][0][0], "ruffe"]]))

    def test_what_travels_is_proved_again(self):
        found, _ = self.read(collected(facts=[dict(sentence=1, value="140 m", label="Altitude")], relations=[dict(subject=1, kind="located_in", sentence=2)]))
        mark, a, b, label = found["facts"][0]
        for wrong in (dict(found, facts=[[mark, a, b + 400, label]]), dict(found, facts=[["0" * 64, a, b, label]]), dict(found, facts=[[mark, a, b, "x" * 200]]),
                      dict(found, facts=[[mark, 0, 6, label]]), dict(found, relations=[[mark, "loves", OTHER]]), dict(found, relations=[[mark, "part_of", SELF]]),
                      dict(found, other=1), dict(found, read=["0" * 64])):
            with self.assertRaises(Problem):
                details.verified(SELF, RECORD, wrong)

    def test_dates_are_read_as_precisely_as_they_are_written(self):
        for text, expected in (("12 avril 1961", "1961-04-12"), ("1er août 2020", "2020-08-01"), ("mars 1969", "1969-03"), ("1964", "1964"), ("en 1964", "1964"),
                               ("années 1950", None), ("vers 1969", None), ("1200 m", None), ("45 avril 1961", None)):
            self.assertEqual(details.day(text), expected, text)


class Dossier:
    withdrawn = False

    def __init__(self, title, since, stated=None):
        self.title, self.since, self.details, self.links = title, since, stated or {}, {}
        self.entry = dict(article=dict(RECORD, title=title))


class Program(unittest.TestCase):
    def test_the_newest_come_first_and_a_run_is_bounded(self):
        shown = []
        reader = program.Reader({str(n): Dossier(f"T{n}", f"2026-12-{n:02}") for n in range(10, 23)}, Agents(collected()), lambda text: None)
        done = reader.run(7, lambda rows: shown.append(list(rows)))
        self.assertEqual(shown, [["22", "21", "20", "19", "18"], ["17", "16"]])
        self.assertEqual((done["read"], done["left"], done["tokens"]), (7, 6, 1400))

    def test_what_was_paid_is_shown_before_a_quota_stops_the_run(self):
        agents, shown = Agents(collected()), []

        def limited(*args, **options):
            if len(agents.asked) >= 4:
                raise RuntimeError("quota")
            return agents(*args, **options)

        reader = program.Reader({str(n): Dossier(f"T{n}", f"2026-12-{n:02}") for n in range(10, 15)}, limited, lambda text: None)
        with self.assertRaises(RuntimeError):
            reader.run(5, lambda rows: shown.append(list(rows)))
        reader.hand(lambda rows: shown.append(list(rows)))
        self.assertEqual(shown, [["14", "13"]])

    def test_answers_without_use_stop_the_run(self):
        reader = program.Reader({str(n): Dossier(f"T{n}", "2026-12-01") for n in range(5)}, lambda *a, usage, **o: {}, lambda text: None)
        self.assertEqual(reader.run(5, lambda rows: None)["read"], 0)
        self.assertEqual(reader.wrong, 2)


if __name__ == "__main__":
    unittest.main()

"""The numbered rules and the program validator. No model, no network."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bin"))
import v1_rules as standard
from v1_note_composition import WritingDefect

CHECKS = {f"P{n}": lambda: None for n in range(1, 8)}


def reply(names, **changes):
    return dict(dict(rules={k: dict(respected="yes", reason="Vérifié.") for k in names}, earlier={}, parts=dict(lead="Clair."),
                     sources=dict(a="Sûre."), coverage="Suffisante.", corrections=[], limits=[], followup=[]), **changes)


class Rules(unittest.TestCase):
    def test_the_manual_states_every_rule_word_for_word(self):
        manual = (ROOT / "manual/editorial-rules.md").read_text(encoding="utf-8")
        for name, text in {**standard.READING, **standard.REVISION, **standard.CLINICAL, **standard.PROGRAM}.items():
            self.assertIn(f"| {name} | {text} |", manual)

    def test_the_readers_and_rules_depend_on_the_kind_of_text_only(self):
        self.assertEqual((standard.readers({}), standard.readers(dict(clinical={"x": 1}))), (("reviewer",), ("reviewer", "validator")))
        self.assertEqual(list(standard.reading({}, None)), [f"R{n}" for n in range(1, 8)])
        self.assertEqual(list(standard.reading(dict(clinical={"x": 1}), dict(lead=""))), [f"R{n}" for n in range(1, 11)])

    def test_an_answer_without_its_rule_or_reason_is_not_an_opinion(self):
        rules = standard.reading({}, None)
        request = dict(rule="R3", place="lead", request="Préciser.")
        no = {**reply(rules)["rules"], "R3": dict(respected="no", reason="Trompeur.")}
        self.assertIsNone(standard.gap(reply(rules), rules))
        self.assertIsNone(standard.gap(reply(rules, rules=no, corrections=[request]), rules))
        for changes in (dict(rules=no), dict(rules={}), dict(corrections=[dict(request, request=" ")]), dict(coverage=" "),
                        dict(parts=dict(lead="")), dict(sources=dict(a=" ")), dict(earlier=dict(request1="unresolved")),
                        dict(rules={**no, "R3": dict(respected="yes", reason=" ")})):
            self.assertTrue(standard.gap(reply(rules, **changes), rules), changes)

    def test_the_same_text_and_answers_always_give_the_same_decision(self):
        rules = standard.reading({}, None)
        opinions = dict(reviewer=reply(rules))
        first = standard.validate(CHECKS, opinions, rules)
        self.assertEqual((first["decision"], set(first["results"])), ("approve", set(standard.PROGRAM)))
        self.assertTrue(all(standard.validate(CHECKS, deepcopy(opinions), rules) == first for _ in range(20)))

    def test_one_broken_rule_is_enough_to_refuse_and_is_named(self):
        rules = standard.reading({}, None)
        def broken():
            raise WritingDefect(409, "Figure missing.")
        for name in CHECKS:
            report = standard.validate({**CHECKS, name: broken}, dict(reviewer=reply(rules)), rules)
            self.assertEqual((report["decision"], [k for k, v in report["results"].items() if v]), ("refuse", [name]))
        for opinion, name in ((reply(rules, coverage=" "), "P8"), (reply(rules, corrections=[dict(rule="R1", place="lead", request="x")]), "P9")):
            report = standard.validate(CHECKS, dict(reviewer=opinion), rules)
            self.assertEqual((report["decision"], [k for k, v in report["results"].items() if v]), ("refuse", [name]))
        # The program never approves around an unexpected failure.
        with self.assertRaises(RuntimeError):
            standard.validate({**CHECKS, "P1": lambda: (_ for _ in ()).throw(RuntimeError())}, dict(reviewer=reply(rules)), rules)

    def test_the_reader_answers_and_the_program_decides(self):
        rules = standard.reading({}, None)
        self.assertEqual(standard.decided(reply(rules))["decision"], "approve")
        self.assertEqual(standard.decided(reply(rules, corrections=[dict(rule="R1", place="lead", request="x")]))["decision"], "revise")


if __name__ == "__main__":
    unittest.main()

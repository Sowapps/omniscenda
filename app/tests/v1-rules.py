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


def asked(names, earlier=()):
    """The exact names one reader has to answer."""
    return dict(rules=names, parts=["lead"], sources=["a"], earlier=earlier)


class Rules(unittest.TestCase):
    def test_shared_terminology_in_author_and_independent_reader_prompts(self):
        import json
        import v1_editorial as editorial
        guide = (ROOT / "manual/terminology.md").read_text(encoding="utf-8")
        self.assertIn(standard.TERMINOLOGY, guide)
        author = json.loads(editorial.research.assignment(None, "Jazz")[0])
        for role in ("reviewer", "validator"):
            prompt, _ = editorial.numbered({}, role, None, {"article": {"sections": []}},
                                            "", [], {"one": {}}, False, standard.PROMPT)
            self.assertEqual(json.loads(prompt)["rules"]["R7"], author["rules"]["R7"])
        self.assertIn(standard.TERMINOLOGY, author["rules"]["R7"])

    def test_old_terminology_and_corrections(self):
        self.assertEqual(standard.reading({}, None, 15)["R7"], standard.READING["R7"])
        self.assertIn(standard.TERMINOLOGY, standard.writing_rules({}, {})["R7"])

    def test_incomplete_reading_explains_the_specific_issue_only_to_its_reader(self):
        import v1_editorial as editorial
        from v1_core import digest
        values = reply(['R1'], earlier={'request1':'unresolved'})
        schema = {'properties':{k:{'properties':dict.fromkeys(v)} for k,v in asked(['R1'], ['request1']).items()}}
        turn = dict(role='reviewer', status='done', usage=dict(requests=1), transport='agent-tools',
                    reply=values, answerDigest=digest([values,None,None]))
        entry = dict(role='reviewer', candidate='a', promptVersion=standard.PROMPT, turns=[turn],
                     rejection='incomplete-findings')
        ledger = dict(retired=[entry])
        before = deepcopy(ledger)
        advice = editorial.reading_repair(ledger, 'reviewer', 'a', schema)
        self.assertIn('request1', advice)
        self.assertIn('correction', advice)
        self.assertIsNone(editorial.reading_repair(ledger, 'validator','a',schema))
        self.assertIsNone(editorial.reading_repair(ledger, 'reviewer','b',schema))
        self.assertEqual(before, ledger)
        self.assertTrue(editorial.opinion_gap(values, schema))
        self.assertIsNone(editorial.opinion_gap(dict(values, corrections=[dict(rule='R1',request='Préciser.')]), schema))

    def test_the_manual_states_every_rule_word_for_word(self):
        manual = (ROOT / "manual/editorial-rules.md").read_text(encoding="utf-8")
        for name, text in {**standard.READING, **standard.REVISION, **standard.CLINICAL, **standard.PROGRAM}.items():
            self.assertIn(f"| {name} | {text} |", manual)

    def test_the_review_is_plain_text_for_any_client(self):
        text = standard.self_review()
        self.assertTrue(text.startswith("# Challenge your own text"))
        self.assertIn("Without this tool", text)
        ignored = ROOT.parent / "docker/Dockerfile.dockerignore"
        if ignored.exists():  # The delivered image must carry it.
            self.assertIn("!app/skills/", ignored.read_text(encoding="utf-8").splitlines())
        for name in ("claude", "codex", "anthropic", "openai", "gpt"):
            self.assertNotIn(name, standard.SKILL.read_text(encoding="utf-8").casefold())

    def test_the_readers_and_rules_depend_on_the_kind_of_text_only(self):
        self.assertEqual((standard.readers({}), standard.readers(dict(clinical={"x": 1}))), (("reviewer",), ("reviewer", "validator")))
        self.assertEqual(list(standard.reading({}, None)), [f"R{n}" for n in range(1, 8)])
        self.assertEqual(list(standard.reading(dict(clinical={"x": 1}), dict(lead=""))), [f"R{n}" for n in range(1, 11)])

    def test_an_answer_without_its_rule_or_reason_is_not_an_opinion(self):
        rules = standard.reading({}, None)
        request = dict(rule="R3", place="lead", request="Préciser.")
        no = {**reply(rules)["rules"], "R3": dict(respected="no", reason="Trompeur.")}
        self.assertIsNone(standard.gap(reply(rules), asked(rules)))
        self.assertIsNone(standard.gap(reply(rules, rules=no, corrections=[request]), asked(rules)))
        self.assertIsNone(standard.gap(reply(rules, earlier=dict(request1="resolved")), asked(rules, ["request1"])))
        for changes in (dict(rules=no), dict(rules={}), dict(corrections=[dict(request, request=" ")]), dict(coverage=" "),
                        dict(parts=dict(lead="")), dict(sources=dict(a=" ")), dict(earlier=dict(request1="unresolved")),
                        dict(rules={**no, "R3": dict(respected="yes", reason=" ")})):
            self.assertTrue(standard.gap(reply(rules, **changes), asked(rules, changes.get("earlier", ()))), changes)
        # A part, a source or a request left out, or one nobody asked about, is not an opinion either.
        for changes in (dict(parts={}), dict(sources={}), dict(parts=dict(lead="Clair.", section1="Clair.")),
                        dict(sources=dict(b="Sûre.")), dict(earlier=dict(request1="resolved"))):
            self.assertIn("nothing else", standard.gap(reply(rules, **changes), asked(rules)), changes)
        self.assertIn("nothing else", standard.gap(reply(rules), asked(rules, ["request1"])))

    def test_the_same_text_and_answers_always_give_the_same_decision(self):
        rules = standard.reading({}, None)
        opinions = dict(reviewer=reply(rules))
        names = dict(reviewer=asked(rules))
        first = standard.validate(CHECKS, opinions, names)
        self.assertEqual((first["decision"], set(first["results"])), ("approve", set(standard.PROGRAM)))
        self.assertTrue(all(standard.validate(CHECKS, deepcopy(opinions), names) == first for _ in range(20)))

    def test_one_broken_rule_is_enough_to_refuse_and_is_named(self):
        rules = standard.reading({}, None)
        names = dict(reviewer=asked(rules))
        def broken():
            raise WritingDefect(409, "Figure missing.")
        for name in CHECKS:
            report = standard.validate({**CHECKS, name: broken}, dict(reviewer=reply(rules)), names)
            self.assertEqual((report["decision"], [k for k, v in report["results"].items() if v]), ("refuse", [name]))
            # The author receives the wording of the rule. What readers did or received is not theirs to correct.
            self.assertEqual(standard.defect(report), None if name == "P7" else f"{name}: {standard.PROGRAM[name]} Figure missing.")
        both = standard.defect(standard.validate({**CHECKS, "P2": broken, "P5": broken}, dict(reviewer=reply(rules)), names))
        self.assertEqual([part[:3] for part in both.split(" / ")], ["P2:", "P5:"])
        for opinion, name in ((reply(rules, coverage=" "), "P8"), (reply(rules, corrections=[dict(rule="R1", place="lead", request="x")]), "P9")):
            report = standard.validate(CHECKS, dict(reviewer=opinion), names)
            self.assertEqual((report["decision"], [k for k, v in report["results"].items() if v]), ("refuse", [name]))
        # The program never approves around an unexpected failure.
        with self.assertRaises(RuntimeError):
            standard.validate({**CHECKS, "P1": lambda: (_ for _ in ()).throw(RuntimeError())}, dict(reviewer=reply(rules)), names)

    def test_the_reader_answers_and_the_program_decides(self):
        rules = standard.reading({}, None)
        self.assertEqual(standard.decided(reply(rules))["decision"], "approve")
        self.assertEqual(standard.decided(reply(rules, corrections=[dict(rule="R1", place="lead", request="x")]))["decision"], "revise")


if __name__ == "__main__":
    unittest.main()

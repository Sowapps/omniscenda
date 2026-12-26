"""Statements to bring back reach the writer and every reader, and nobody else's request changes."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import investigate
import v1_agent_research as research
import v1_editorial as editorial
import v1_recovery_leads as recovery
from v1_core import Problem

ROW = dict(statement="Asséché il y a 17 300 ans.", revision=1, addresses=["https://a.example/lac"])


class Study:
    def __init__(self, **state):
        self.state = dict(turns=[]) | state

    def save(self, **fields):
        self.state.update(fields)


class Recovery(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory(dir="/tmp"))).resolve() / "recover.json"

    def arguments(self, rows, revision=2):
        if rows is not None:
            self.path.write_text(json.dumps(rows))
            self.path.chmod(0o600)
        return argparse.Namespace(recover=None if rows is None else self.path, revision=revision)

    def test_the_writer_and_each_reader_receive_them(self):
        original = dict(lead="Un lac.", sections=[])
        plain, _ = research.assignment(original, "Lac")
        asked, _ = research.assignment(original, "Lac", recover=[ROW])
        self.assertNotIn("recover", plain)
        self.assertEqual(json.loads(asked)["recover"], [ROW])
        self.assertIn("Never leave one out silently", json.loads(asked)["task"])
        view = dict(title="Lac", agentDocuments=[], turns=[dict(reply=dict(lead={}, sections=[]))])
        for role, words in (("author", "Never leave one out silently"), ("reviewer", "Check each one"), ("validator", "Check each one")):
            options = dict(feedback=dict(mechanical="", opinions=[])) if role == "author" else {}
            before, _ = editorial.brief(view, role, original, version=13, **options)
            after, _ = editorial.brief(dict(view, recover=[ROW]), role, original, version=13, **options)
            self.assertNotIn("recover", before)
            self.assertEqual(json.loads(after)["recover"], [ROW])
            self.assertIn(words, json.loads(after)["task"])

    def test_they_are_bound_once_to_a_published_subject(self):
        study = Study()
        investigate.recover_statements(study, self.arguments([ROW]))
        self.assertEqual(study.state["recover"], [ROW])
        study.state["turns"].append({})
        investigate.recover_statements(study, self.arguments([ROW]))
        for rows, revision in (([dict(ROW, revision=3)], 2), (None, 2), ([ROW], 0)):
            with self.subTest(rows=rows, revision=revision), self.assertRaises(Problem):
                investigate.recover_statements(study, self.arguments(rows, revision))
        with self.assertRaises(Problem):
            investigate.recover_statements(Study(turns=[{}]), self.arguments([ROW]))

    def test_only_well_formed_statements_are_accepted(self):
        for rows in ([], {}, [dict(ROW, statement="")], [dict(ROW, addresses=["http://a.example"])], [dict(ROW, more=1)], [dict(ROW, revision=0)], [ROW] * 41):
            with self.subTest(rows=str(rows)[:60]), self.assertRaises(Problem):
                recovery.binding(rows)


if __name__ == "__main__":
    unittest.main()

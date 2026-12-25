"""Missing facts: alternatives first, then a visible explanation that never blocks the supported article."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import v1_deferred as gaps
import v1_editorial as editorial
from v1_note_composition import WritingDefect

OFFICIAL = "https://hydrology.example.org/levels"
PRESS = "https://news.example.org/lake-2025"
NOTICE = ("Les témoignages décrivent une baisse du niveau du lac. Ils ne permettent pas, à eux seuls, "
          "de dire si elle était inhabituelle pour la saison.")


def read(address, ok):
    return dict(tool="os_read", requested=address, document="web-" + address[-4:], ok=ok)


class Deferred(unittest.TestCase):
    def setUp(self):
        self.answer = dict(lead=dict(text="Le lac fictif.", references=["a"]), limits=[],
                           sections=[dict(heading="Variations du niveau",
                                          body=dict(text="Une enquête a été menée. " + NOTICE, references=["a"]))],
                           deferred=[dict(section="Variations du niveau", missing="Cote mesurée pendant l’enquête",
                                          sources=[OFFICIAL, PRESS], notice=NOTICE)])
        self.actions = [read(OFFICIAL, False), read(PRESS, True)]

    def refused(self, reason, **changes):
        answer = deepcopy(self.answer)
        answer["deferred"][0].update(changes)
        with self.assertRaisesRegex(WritingDefect, reason):
            gaps.check(answer, self.actions)

    def test_a_fact_missing_after_real_attempts_is_accepted(self):
        gaps.check(self.answer, self.actions)
        self.answer["deferred"][0]["notice"] = "  ".join(NOTICE.split())
        gaps.check(self.answer, self.actions)

    def test_a_found_alternative_needs_no_notice(self):
        self.answer["sections"][0]["body"]["text"] = "La cote relevée était de 2,68 m."
        self.answer["deferred"] = []
        gaps.check(self.answer, self.actions)
        del self.answer["deferred"]  # Answers recorded before this rule stay valid.
        gaps.check(self.answer, self.actions)
        self.assertEqual(gaps.open_facts(self.answer), [])

    def test_one_failed_site_or_an_invented_attempt_is_returned_to_the_author(self):
        self.refused("two different sources", sources=[OFFICIAL])
        self.refused("two different sources", sources=[OFFICIAL, OFFICIAL])
        self.refused("two different sources", sources=[OFFICIAL, "https://never.example.org/opened"])
        self.refused("two different sources", sources=[OFFICIAL, "web-" + OFFICIAL[-4:]])

    def test_the_reader_must_find_the_explanation_in_the_named_section(self):
        self.refused("must appear", notice="Une phrase absente de l’article.")
        self.refused("must appear", section="")
        self.refused("exact section heading", section="Niveau")
        self.refused("once", missing=" ")
        self.answer["deferred"].append(dict(self.answer["deferred"][0], missing="COTE mesurée  pendant l’enquête"))
        with self.assertRaisesRegex(WritingDefect, "once"):
            gaps.check(self.answer, self.actions)

    def test_a_correction_keeps_attempts_of_earlier_turns(self):
        """The failed reads belong to two different turns. Neither document was retained."""
        from unittest.mock import patch
        view = dict(turns=[dict(reply=self.answer)], agentDocuments=[], agentActions=[], notes=[], assessedNotes=[])
        def turn(actions):
            return dict(role="author", candidate="same", agentActions=actions)
        with patch.object(editorial, "signature", return_value="same"), \
                patch.object(editorial, "settled", side_effect=lambda step: dict(reply=step["reply"])), \
                patch.object(editorial.research, "selected_documents", return_value=[]), \
                patch.object(editorial, "evidence_package", return_value=([], None, [], None, None)):
            first = editorial.revised(view, dict(turn(self.actions[:1]), reply=dict(self.answer, deferred=[])))
            second = editorial.revised(first, dict(turn(self.actions[1:]), reply=self.answer))
            self.assertEqual(second["attempts"], self.actions)
            with self.assertRaises(WritingDefect):
                editorial.revised(view, dict(turn(self.actions[1:]), reply=self.answer))

    def test_followup_is_kept_without_blocking(self):
        opinions = [dict(followup=["Relevé de 2009 à la source"]), dict(followup=["relevé de 2009  à la source", " "])]
        self.assertEqual(gaps.open_facts(self.answer, opinions), [
            dict(section="Variations du niveau", missing="Cote mesurée pendant l’enquête", sources=[OFFICIAL, PRESS]),
            dict(section=None, missing="Relevé de 2009 à la source", sources=[])])

    def test_roles_receive_the_rule_and_recorded_turns_keep_their_request(self):
        view = dict(title="Lac fictif", turns=[dict(reply=self.answer)], agentDocuments=[])
        for role in ("author", "reviewer", "validator"):
            old, before = editorial.request(view, role, None, {}, follow_up=True, issues=[], classify=True)
            new, after = editorial.request(view, role, None, {}, follow_up=True, issues=[], classify=True, deferral=True)
            field = "deferred" if role == "author" else "followup"
            self.assertNotIn(field, before["properties"])
            self.assertIn(field, after["required"])
            task = json.loads(new)["task"]
            self.assertTrue(task.startswith(json.loads(old)["task"]))
            self.assertIn("never" if role != "author" else "Never", task)
        self.assertIn("deferred", json.loads(new)["article"])


if __name__ == "__main__":
    unittest.main()

"""Replay commissions with writer, reviewer, approved entry and layout doubles. No live service."""
import json
from pathlib import Path
import runpy
import subprocess as sp
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
fixtures = runpy.run_path(str(HERE / "v1-titles.py"))
trade_api = fixtures["exchange"]
flow = fixtures["title_acquisition"]
cases = {
    "Abeille domestique": ("Apis mellifera appartient à la classe des insectes.", "insecte social", "social insect", "Western honey bee"),
    "Acoustique appliquée": ("Dans une salle, les surfaces modifient le son.", "discipline", "discipline", "Applied acoustics"),
    "Jazz": ("Issu de traditions diverses, le jazz est un genre musical.", "genre musical", "musical genre", "Jazz"),
}


class Commission(unittest.TestCase):
    def replay(self, order, letters):
        # The provider fixture supplies its response at writing time only.
        client = fixtures["Titles"]()
        client.setUp()
        self.addCleanup(client.doCleanups)
        trade = client.trade()
        keys = {}
        for title, letter in zip(order, letters, strict=True):
            lead, fr, en, name = cases[title]
            identity = "article-" + letter * 24
            run, published = client.fake_run(identity, title, [])
            published["article"].update(lead=lead, type="Article", lang="fr")
            original = fixtures["model"]()

            def invoke(prompt, schema, *args, **kw):
                result = original(prompt, schema, *args, **kw)
                if "expected" in json.loads(prompt):
                    self.assertIn("naming", schema["properties"])
                    result["naming"] = dict(identity="yes", classification="yes", distinction="yes",
                                            usage="yes", reason="Reviewed public usage.")
                return result

            class Writer(run):
                def edit(self, minutes, tokens):
                    home, study = super().edit(minutes, tokens)
                    draft = dict(lead=dict(text=lead, references=["p"]),
                                 naming=[dict(fr=fr, en=en, title=name, reason="Classification", reference="p")])
                    study.update(turns=[dict(reply=draft)], agentDocuments=[dict(title="Reference",
                                 passages={"p": [1, lead]})])
                    return home, study

            with patch.object(flow, "accepted", return_value=published), patch.object(flow, "laid_out", return_value=None):
                outcome = flow.acquire(title, trade, client.root, invoke=invoke, run=Writer, say=lambda text: None)
            self.assertEqual(outcome["article"], identity)
            keys[title] = identity
        edition = trade.current()
        installed = trade_api.Catalogue(edition)
        dossiers = installed.dossiers()
        rows = []
        for title, key in keys.items():
            value = dossiers[key]
            self.assertIn("naming", value.meta)
            self.assertEqual(value.meta["naming"]["title"], cases[title][3])
            self.assertEqual(value.meta["naming"], trade_api.unpack(key, value.files).meta["naming"])
            page = value.entry["article"]
            rows.append(dict(id=key, title=title, type=page["type"], lead=page["lead"], _leadRefs=page["leadRefs"]))
        return json.loads(sp.check_output(["php", HERE / "slug-commission.php", edition],
                                         input=json.dumps(rows).encode(), timeout=20))

    def test_same_terms_two_instances(self):
        east = self.replay(cases, "cde")
        west = self.replay(reversed(cases), "fba")
        self.assertEqual(east, west)
        self.assertEqual(east["Abeille domestique"][0], "abeille-domestique-insecte")
        self.assertEqual(east["Abeille domestique"][1], "western-honey-bee-insect")
        self.assertEqual(east["Acoustique appliquée"], ["acoustique-appliquee-discipline", "applied-acoustics-discipline"])
        self.assertEqual(east["Jazz"], ["jazz-genre-musical", "jazz-musical-genre"])


if __name__ == "__main__":
    unittest.main()

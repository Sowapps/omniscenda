"""Functional tests of commissioned waves using the OS queue and a disposable catalogue."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'bin'))
from knowledge_service import Service
from v1_core import connect, Problem
import v1_titles as titles
import title_campaign as campaign
import host_room
import v1_subjects


class Campaign(unittest.TestCase):
    def setUp(self):
        area = tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        home = Path(area.name)
        connect(home).close()
        self.now = 100
        self.service = Service(home, clock=lambda:self.now, exchange=object())
        self.store = self.service.store
        self.spec = dict(name="test-campaign", until=900, recover=[], waves=[["X","Y"],["Z"]])
        library = patch.object(titles,"catalogue")
        library.start().lights.return_value = []
        self.addCleanup(library.stop)

    def register(self):
        return self.store(lambda ctx:campaign.register(ctx,self.spec))

    def refill(self, capacity=3, windows=None):
        return self.store(lambda ctx:campaign.advance(ctx, capacity, windows, titles.waiting(ctx)[1], 0))

    def test_expiry_duplicate_and_pressure(self):
        self.register()
        self.assertEqual(self.refill(0), "pressure")
        self.assertEqual(self.refill(windows={"5":dict(used=100,renews=500)}),"quota")
        self.assertEqual(self.refill(), "supplied-wave")
        self.assertEqual(len(self.register()["ids"]),2)
        self.assertEqual(self.refill(1),"buffered")
        self.now=901
        self.assertEqual(self.refill(),"expired")
        self.assertEqual(self.refill(),"finite")
        self.assertEqual(len(self.register()["ids"]),2)

    def test_recover_selected_subject_only(self):
        choice = dict(status="choice", title="Term", at=12, choices=[dict(meaning="a"),dict(meaning="b")])
        self.store(lambda ctx:ctx.save(titles.KIND,"chosen",choice))
        self.store(lambda ctx:ctx.save(titles.KIND,"unrelated",dict(choice,title="Other")))
        self.spec["recover"]=[dict(id="chosen", revision=2, title="Term")]
        with self.assertRaises(Problem):
            self.register()
        self.spec["recover"][0]["revision"]=1
        self.register()
        self.assertEqual(self.store(lambda ctx:ctx.get(titles.KIND,"unrelated"))["status"],"choice")
        row = self.store(lambda ctx:ctx.get(titles.KIND,"chosen"))
        self.assertNotIn("meaning",row)
        self.assertEqual(row["priorChoices"],choice["choices"])
        self.assertEqual(self.register()["ids"],["chosen"])

    def test_restore_and_replenish(self):
        self.register()
        self.assertEqual(self.refill(),"supplied-wave")
        self.assertEqual(self.refill(),"supplied-wave")
        self.assertEqual(self.refill(),"finite")
        report=self.store(lambda ctx:campaign.summarize(ctx,self.spec["name"]))
        self.assertEqual(report["counts"],{"queued":3})
        self.assertEqual(report["status"],"supplied")
        with self.assertRaises(Problem):
            self.store(lambda ctx:campaign.register(ctx,dict(self.spec,waves=[["other"]])))

    def test_new_conflict_does_not_repeat_or_lose_the_other_subject(self):
        self.register()
        self.store(lambda ctx:ctx.save(titles.KIND,"other",dict(title="X",status="queued",at=99)))
        self.assertEqual(self.refill(),"supplied-wave")
        status = self.store(lambda ctx:campaign.summarize(ctx,self.spec["name"]))
        self.assertEqual([row["title"] for row in status["rows"]], ["Y"])
        self.assertEqual(status["excluded"],[dict(title="X",reason="Already open")])

    def test_spacing_needs_headroom(self):
        sample=dict(load=.5, cpuLimit=2, freeMiB=3000, disk=4, quotaUsed=20,reserve=10)
        self.assertEqual(host_room.spacing(sample,30,60),30)
        for change in (dict(load=1.6),dict(disk=None),dict(disk=18),dict(freeMiB=1200),dict(quotaUsed=81)):
            self.assertEqual(host_room.spacing(dict(sample,**change),30,60),60)

    def test_partial_wave_resumes_at_first_unsupplied_item(self):
        self.register()
        with patch.object(titles,"WAITING",1):
            self.assertEqual(self.refill(),"supplied-wave")
            self.assertEqual(self.refill(),"queue-full")
        # Restore normal capacity before resuming the partial wave.
        self.assertEqual(self.refill(),"supplied-wave")
        status = self.store(lambda ctx:campaign.summarize(ctx,self.spec["name"]))
        self.assertEqual([row["title"] for row in status["rows"]],["X","Y"])

    def test_precise_request_preserves_its_meaning(self):
        titles.catalogue.return_value.lights.return_value = [dict(title="Name",lang="fr")]
        self.store(lambda ctx:ctx.save(titles.KIND,"given",dict(
            status="interrupted", at=12, title="Name", meaning="A particular subject")))
        self.spec["recover"]=[dict(id="given",title="Name",revision=1)]
        self.register()
        self.assertEqual(self.store(lambda ctx:ctx.get(titles.KIND,"given"))["meaning"],"A particular subject")

    def test_outage_is_not_authority_to_replace_a_draft(self):
        row = self.store(lambda ctx:ctx.save(titles.KIND,"draft",dict(
            status="running",holder=self.service.holder,title="Draft",at=12)))
        self.service.probe = lambda:dict(available=False)
        self.service.pulse = lambda:None
        self.service.refuse(row,"the first draft was interrupted (timeout). Inspect the receipt before resuming")
        self.assertEqual(self.store(lambda ctx:ctx.get(titles.KIND,"draft"))["status"],"interrupted")

    def test_reconsidering_is_not_a_choice(self):
        alternatives=[dict(meaning="Premier sens.",qualifier="rivière"),
                      dict(meaning="Autre sens.",qualifier="commune")]
        def undecided(prompt,*args,**kwargs):
            self.assertIn("previousAlternatives",prompt)
            return dict(chosen=0,meanings=[dict(a,forms=[]) for a in alternatives])
        with self.assertRaises(v1_subjects.Choose):
            v1_subjects.senses("Titre",undecided,{},previous=alternatives)


if __name__ == "__main__":
    unittest.main()

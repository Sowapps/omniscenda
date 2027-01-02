"""Isolated acquisition from live tool requests to application delivery. No network or provider."""
from copy import deepcopy
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"bin"))
import investigate
import model_adapter as adapter
import v1_agent_research as research
from v1_campaign import deliver
from v1_core import Problem, digest
from v1_investigation import Investigation
from v1_study_diagnostics import diagnose

fixture = runpy.run_path(str(Path(__file__).with_name("v1-study.py")))


class Connector(unittest.TestCase):
    def test_recover_editorial_attempts(self):
        from v1_editorial import recover_turn, spent
        for status, sent in (("failed",False), ("running",True), ("failed",True), ("running",None)):
            turn=dict(status=status, attempt="attempt-one")
            ledger=dict(steps=[dict(turns=[turn], sent=sent)], limit=1)
            study=SimpleNamespace(state=dict(editorial=ledger),save=lambda:None)
            if sent is not False:
                with self.assertRaises(Problem):
                    recover_turn(study)
                study.replace_attempt="attempt-one"
                with self.assertRaises(Problem):
                    recover_turn(study)
                ledger["limit"]=2
            recover_turn(study)
            self.assertEqual(ledger["steps"], [])
            self.assertEqual(spent(ledger), int(sent is not False))
            self.assertEqual(ledger["unsent" if sent is False else "retired"][0]["turns"],[turn])
            recover_turn(study)
            self.assertEqual(spent(ledger), int(sent is not False))

    def test_two_interrupted_opinions_and_a_reasoned_refusal(self):
        from v1_editorial import exhausted, recover_turn, verdict_of
        def opinion(role, **turn):
            return dict(role=role, candidate="same", sent=True, turns=[dict(attempt="attempt-"+role, **turn)])
        done = dict(status="done", usage=dict(requests=1))
        for steps, kept in (([opinion("reviewer",status="failed"),opinion("validator",**done)],["validator"]),
                            ([opinion("reviewer",status="running"),opinion("validator",status="failed")],[]),
                            ([opinion("reviewer",status="failed"),dict(role="validator",candidate="same",turns=[])],["validator"])):
            ledger=dict(steps=steps,limit=9)
            study=SimpleNamespace(state=dict(editorial=ledger,turns=[]),save=lambda:None,replace_attempt="any")
            recover_turn(study)
            self.assertEqual([s["role"] for s in ledger["steps"]],kept)
            self.assertEqual(len(ledger["retired"]),2-len(kept))
        study=SimpleNamespace(state=dict(turns=[dict(status="running")]),tokens=250_000)
        self.assertEqual(exhausted(study,1),"token-limit")
        study.state["turns"]=[]
        self.assertIsNone(exhausted(study,1))
        from unittest.mock import patch
        study.deadline = 100
        with patch("v1_editorial.time", return_value=99):
            self.assertIsNone(exhausted(study,1))
        with patch("v1_editorial.time", return_value=100):
            self.assertEqual(exhausted(study,1),"time-limit")
        study.deadline=None
        study.tokens=71_056
        self.assertIsNone(exhausted(study,1))
        self.assertIn("71056", study.guide)
        # A costly first text counts as spent and never predicts the price of an opinion.
        done=lambda n: dict(status="done",usage=dict(requests=1,total_tokens=n))
        study=SimpleNamespace(state=dict(turns=[done(290_000)],editorial=dict(steps=[dict(turns=[done(97_000)])],
                              retired=[dict(rejection="selection",turns=[done(383_000)])])),tokens=1_100_000)
        self.assertIsNone(exhausted(study,2))
        # Its own repair keeps the prudent price: 770,000 spent and 383,000 to come.
        self.assertIsNone(exhausted(study,1,first=True))
        self.assertIn("330000",study.guide)
        study.tokens=1_000_000
        self.assertIsNone(exhausted(study,2))
        study.tokens=1_100_000
        study.state["editorial"]["retired"][0]["rejection"]="author-rejected"
        self.assertIsNone(exhausted(study,2))
        # A costly correction does not price a reading. The readings already measured do, with a margin.
        study=SimpleNamespace(state=dict(turns=[done(130_000)],editorial=dict(steps=[dict(role="reviewer",turns=[done(60_000)]),
                              dict(role="author",turns=[done(200_000)]),dict(role="validator",turns=[])])),tokens=570_000)
        self.assertIsNone(exhausted(study,2,reading=True))
        self.assertEqual((exhausted(study,2),exhausted(study,1)),(None,None))
        study.tokens=569_999
        self.assertIsNone(exhausted(study,2,reading=True))
        study.tokens=509_999
        self.assertIsNone(exhausted(study,2,reading=True))
        self.assertIn("59999",study.guide)
        study.tokens=390_000
        self.assertEqual(exhausted(study,2,reading=True),"token-limit")
        self.assertEqual(study.state["allowanceStop"]["remaining"],0)
        # A missing prior reading does not impose a price. A lost charge stays prudent.
        study.tokens,study.state["editorial"]["steps"][0]["turns"]=570_000,[]
        self.assertIsNone(exhausted(study,2,reading=True))
        study.state["editorial"]["steps"][0]["turns"]=[dict(status="failed",usage=dict(requests=1))]
        self.assertEqual(exhausted(study,1,reading=True),"token-limit")
        # A refusal with a blank heading stands. An approval with one does not.
        prompt,schema="p",dict(properties=dict(parts=dict(properties=dict(lead={}))))
        for decision, requests, expected in (("revise",["Corriger la date."],True),("approve",[],False),("revise",[" "],False)):
            reply=dict(decision=decision,corrections=requests,sources={},parts=dict(lead=" "),coverage="x")
            turn=dict(role="reviewer",status="done",usage=dict(requests=1),transport="agent-tools",reply=reply,answerDigest=digest([reply,None,None]),
                      fingerprint=digest(["editorial-reviewer","reviewer",False,prompt,schema,"provider-default","medium"]))
            step=dict(role="reviewer",turns=[turn])
            self.assertEqual(verdict_of(step,dict(agentDocuments=[]),prompt,schema) is not None,expected)
            self.assertEqual("incomplete" in step,not expected)

    def test_limit_between_opinions_preserves_the_completed_reader(self):
        from v1_editorial import exhausted, opinions
        reader = dict(role="reviewer", turns=[])
        validator = dict(role="validator", turns=[])
        steps = {step["role"]: step for step in (reader, validator)}
        state = dict(turns=[dict(status="done", usage=dict(total_tokens=60_000))], editorial=dict(steps=list(steps.values())))
        notices, ran = [], []
        study = SimpleNamespace(state=state, tokens=131_056, deadline=900, save=lambda:None,
                                allowance_notice=notices.append)

        def finish_reader(_, view, step, prompt, schema, invoke):
            self.assertTrue(notices)
            ran.append(step["role"])
            step["turns"].append(dict(status="done", usage=dict(total_tokens=71_056)))

        roles = tuple(steps)
        with (patch("v1_editorial.time", return_value=850),
              patch("v1_editorial.assignment", side_effect=lambda _, view, role, original: (steps[role], None, None)),
              patch("v1_editorial.answer", side_effect=finish_reader),
              patch("v1_editorial.verdict_of", side_effect=lambda step, *_: step["role"])):
            self.assertIsNone(exhausted(study, 2, reading=True, stage="opinions"))
            self.assertEqual(notices[0]["time"]["remaining"], 50)
            self.assertEqual(notices[0]["tokens"]["remaining"], 71_056)
            with self.assertRaisesRegex(research.AllowanceReached, "token-limit"):
                opinions(study, state, roles, None, self.fail)
            self.assertEqual(ran, ["reviewer"])
            study.tokens += 80_000  # An explicit allowance for the resumed run.
            study.deadline = 850
            with self.assertRaisesRegex(research.AllowanceReached, "time-limit"):
                opinions(study, state, roles, None, self.fail)
            self.assertEqual(ran, ["reviewer"])
            study.deadline = 1750
            self.assertEqual(opinions(study, state, roles, None, self.fail), dict(reviewer="reviewer",validator="validator"))
            self.assertEqual(ran, ["reviewer", "validator"])

    def test_checked_first_draft_survives_timeout_on_the_same_study(self):
        from study_run import StudyRun
        from v1_editorial import UNMEASURED, volume
        place = Path(self.enterContext(tempfile.TemporaryDirectory()))
        identity = dict(target=dict(id="title-sample", revision=0), title="Sample", limit=1)
        run = StudyRun(dict(id="title-sample", title="Sample", revision=0), 0, place / "run", place)
        home = run.home()
        home.mkdir(mode=0o700)
        reply = dict(text="Submitted working draft")
        with Investigation(home, **identity) as study:
            desk = research.ResearchDesk(study)
            schema = research.obj(text=research.TEXT)
            desk.offer(schema, lambda draft: ([], []), whole=True)

            def timed_out(*args, usage, research, **kwargs):
                usage.update(requests=1)
                research.check_draft(dict(draft=reply, weaknesses=[]))
                raise TimeoutError

            with self.assertRaises(TimeoutError):
                study.turn("editorial-live-research", "author", "Draft", schema, invoke=timed_out, research=desk)
        self.assertEqual(run.home(), home)
        with Investigation(home, **identity) as study, patch("v1_editorial.principals", return_value={"author": "author"}):
            with self.assertRaisesRegex(Problem, "Reconcile the writing attempt"):
                research.resume_first_draft(study, None, 2)
            study.replace_attempt = "any"
            previous = research.resume_first_draft(study, None, 2)
            self.assertEqual(previous["draftCheckpoint"]["text"], reply)
            self.assertEqual(previous["turns"][0]["status"], "failed")
            self.assertEqual(volume(previous["turns"][0]), UNMEASURED)
            self.assertEqual(study.state["turns"], [])
            study.deadline = 900
            with (patch("v1_agent_research.time", return_value=900),
                  self.assertRaisesRegex(research.AllowanceReached, "time-limit")):
                study.turn("editorial-live-research", "author", "Draft", schema, invoke=self.fail, research=desk)
            self.assertEqual(study.state["turns"], [])
        with Investigation(home, **identity) as study:
            self.assertEqual(research.recoverable_draft(study.state)["draftCheckpoint"]["text"], reply)
            self.assertEqual(run.usage()["counted"], UNMEASURED)

    def test_a_correction_changes_only_the_named_parts(self):
        from v1_editorial import applied
        part=lambda text,*refs: dict(text=text,references=list(refs))
        article=dict(lead=part("Tête","a-1"),limits=["x"],deferred=[],unsafe="",
                     sections=[dict(heading=h,body=part(h,ref)) for h,ref in (("Un","a-2"),("Deux","b-1"),("Trois","c-1"))],
                     sources=[dict(source=s,role="primary",assessment=s) for s in "abc"])
        none=dict(lead=[],sections=[],removed=[],sources=[],limits=["y"],deferred=[],unsafe="")
        self.assertEqual(applied(article,none),dict(article,limits=["y"]))
        result=applied(article,dict(none,removed=["Trois"],sources=[dict(source="d",role="synthesis",assessment="d")],sections=[
            dict(replaces="Deux",heading="Deux bis",body=part("Neuf","d-1")),dict(replaces="",heading="Quatre",body=part("Q","a-1"))]))
        self.assertEqual([s["heading"] for s in result["sections"]],["Un","Deux bis","Quatre"])
        self.assertEqual((result["sections"][0],result["lead"]),(article["sections"][0],article["lead"]))
        self.assertEqual([s["source"] for s in result["sources"]],["a","d"])
        section=lambda name: dict(replaces=name,heading="H",body=part("t","a-1"))
        for bad in (dict(sections=[section("Absent")]),dict(removed=["Absent"]),dict(lead=[part("a"),part("b")]),
                    dict(sections=[section("Un"),section("Un")]),dict(sections=[section("Un")],removed=["Un"]),
                    dict(sections=[dict(section(""),heading="deux")]),dict(sections=[dict(section("Un"),heading="Trois")])):
            with self.assertRaises(research.WritingDefect):
                applied(article,dict(none,**bad))

    def test_the_year_and_title_of_a_cited_work_are_not_missing_figures(self):
        from v1_note_composition import project, review
        doc=dict(title="Bulletin 1954, type 7",bibliography=dict(key="sample",publicationYears=[2019]),passages={"p":["intro","10"]})
        answer=dict(lead=dict(text="En 2019, 10 relevés du bulletin 1954.",references=["p"]),sections=[])
        state=dict(agentReceipt=True,agentDocuments=[doc],turns=[dict(reply=answer)],evidence=["e"],notes=[dict(passage="10")])
        review(state,project(state,answer),[dict(evidenceId="e",text="10")])
        for text, figure in (("En 2018, 10 relevés.","2018"),("Une dose de 7 mg.","7")):
            answer["lead"]["text"]=text
            with self.assertRaisesRegex(Problem,figure):
                review(state,project(state,answer),[dict(evidenceId="e",text="10")])

    def test_repeated_rejected_response_retains_both_attempts(self):
        from v1_editorial import retire_draft, spent
        ledger = dict(steps=[], limit=2)
        study = SimpleNamespace(state=dict(editorial=ledger), save=lambda:None)
        for repeated in (False,True):
            reply = {"unsafe":"unsupported"}
            turn = dict(role="author", status="done", usage={"requests":1}, reply=reply,
                        transport="agent-tools", answerDigest=digest([reply,None,None]))
            ledger["steps"].append(dict(role="author",candidate="same",turns=[turn]))
            self.assertEqual(retire_draft(study,"Repeated manuscript."), repeated)
        self.assertEqual(spent(ledger),2)
        self.assertEqual(ledger["reason"],"no-progress")
        self.assertFalse(ledger["steps"])

    def test_two_different_corrections_refused_for_one_reason_are_not_the_same_text(self):
        from v1_editorial import repeated, retire_draft
        ledger = dict(steps=[], limit=9)
        study = SimpleNamespace(state=dict(editorial=ledger), save=lambda:None)
        kept = dict(lead="The earlier text", unsafe="One lead.")  # What OS records in place of a refused correction.
        for changes, same in (("first",False),("second",False),("second",True)):
            turn = dict(role="author", status="done", usage={"requests":1}, reply=kept,
                        transport="agent-tools", answerDigest=digest([kept,None,None]))
            ledger["steps"].append(dict(role="author",candidate="same",changes=dict(lead=[changes]),turns=[turn]))
            self.assertEqual((retire_draft(study,"One lead."),repeated(ledger)), (same,same))
            self.assertEqual(ledger["reason"],"no-progress" if same else "correction-required")

    def test_a_lead_in_pieces_is_named_as_such(self):
        from v1_editorial import applied
        part = dict(text="t",references=["a-1"])
        article = dict(lead=part,sections=[],sources=[],limits=[])
        changes = dict(lead=[part,part],sections=[],removed=[],sources=[],limits=[],deferred=[],unsafe="")
        with self.assertRaisesRegex(research.WritingDefect,"one single part"):
            applied(article,changes)

    def test_all_unsupported_figures_return_together(self):
        from v1_note_composition import project, review
        doc = dict(bibliography=dict(key="sample"),passages={"p":["intro","10"]})
        answer = dict(lead=dict(text="10 et 12",references=["p"]),
                      sections=[dict(heading="Repère",body=dict(text="20 et 23",references=["p"]))])
        state = dict(agentReceipt=True,agentDocuments=[doc],turns=[dict(reply=answer)],
                     evidence=["e"],notes=[dict(passage="10")])
        claims = project(state, answer)
        with self.assertRaisesRegex(Problem, r"part-1 \(12\) / part-2 \(20, 23\)"):
            review(state, claims, [dict(evidenceId="e",text="10")])

    def test_neighbouring_passages_never_join_their_figures(self):
        from v1_note_composition import project, review
        passages = {"p":["t","17 | 500"],"q":["t","342 | 1,122 | 1994"]}
        answer = dict(lead=dict(text="500 personnes, 342 m et 1 122 pieds en 1994.",references=["p","q"]),
                      sections=[dict(heading="Repère",body=dict(text="Joint : 500 342.",references=["p","q"]))])
        text = "17 | 500\n342 | 1,122 | 1994"
        state = dict(agentReceipt=True,agentDocuments=[dict(bibliography=dict(key="sample"),passages=passages)],
                     turns=[dict(reply=answer)],evidence=["e"],notes=[dict(passage=text)])
        with self.assertRaises(Problem) as refused:
            review(state, project(state, answer), [dict(evidenceId="e",text=text)])
        self.assertIn("part-2 (500342)", str(refused.exception))
        self.assertNotIn("part-1", str(refused.exception))

    def test_a_conversion_beside_its_source_figure_is_verified(self):
        from v1_note_composition import converted
        right = {"4 200 pieds (environ 1 280 m)":"1 280","24,5 pouces (62 cm)":"62","35 pieds (11 m)":"11","300 pieds (90 mètres)":"90",
                 "60 miles par heure (97 km/h)":"97","3 pieds carrés (0,28 m²)":"0,28","3 pieds carrés (0,28 mètre carré)":"0,28",
                 "29 032 pieds (8 849 m)":"8 849","29 032 pieds (8 850 m)":"8 850","300 pieds (91,4 m)":"91,4","2 miles carrés (5,2 km²)":"5,2",
                 "En 1994, 300 pieds (soit environ 91 m) de haut":"91","5 miles (8 km) de route":"8 km","100 tonnes courtes (91 tonnes)":"91"}
        for text, hidden in right.items():
            masked = converted(text)
            self.assertNotIn(hidden,masked,text)
            self.assertEqual(masked.partition(" (")[0],text.partition(" (")[0])  # The source figure is still checked.
        for text in ("300 pieds (80 m)","12 livres (5 kg)","300 pieds et 91 m","91 m (300 pieds)","300 pieds (91 km)","300 pieds (91 mois)",
                     "5 pieds 6 pouces (15 cm)","5 pieds, 6 pouces (15 cm)","5 1/2 pouces (5 cm)","3⁄4 pouces (10 cm)","5 ½ pouces (13 cm)",
                     "5 à 6 pieds (1,8 m)","-40 pieds (12 m)","300 pieds (91 m/s)","300 pieds (91 m par seconde)","300 pieds (91 mètres à la seconde)",
                     "300 pieds (91 mètres carrés par seconde)","3 pieds (0,91 mètre carré)","100 tonnes courtes (91 tonnes courtes)",
                     "300 pieds (91 m et demi)","300 pieds (91 m) et demi","5 miles, soit 8 km et demi","300 pieds, soit 91 m","300 pieds (91 m au carré)",
                     "300 pieds (91 m) carrés","29 032 pieds (8 999 m)","29 032 pieds (8 848 m)","300 pieds (91,5 m)","300 pieds (moins de 92 m)","plus de 300 pieds (moins de 92 m)","1 mile 300 pieds (91 m)","1 yard 2 pieds (0,61 m)","2 milles 300 pieds (91 m)",
                     "5 miles et 300 pieds (91 m)","3 milles carrés (7,8 km²)",
                     "300 pieds (plus de 90 m)","5 milles (8 km)","300 pieds (91 m, 40 m)"):
            self.assertEqual(converted(text),text)

    def test_a_draft_check_never_costs_the_turn(self):
        from v1_editorial import changes_schema, unchanged
        saved = {}
        desk = research.ResearchDesk(SimpleNamespace(identity=dict(title="Sample"),save=saved.update))
        self.assertIn("error", desk.dispatch("os_check",dict(draft={},weaknesses=[])))  # A reader has no draft.
        def examine(draft):
            raise KeyError("lead")
        draft = dict(lead=[],sections=[],removed=[],sources=[],limits=[],deferred=[],unsafe="",
                     answers=dict(request2=dict(outcome="done",explanation="Section 1.")))
        desk.offer(changes_schema(["request2"]), examine)
        self.assertEqual([spec["name"] for spec in desk.specs],["os_search","os_read","os_check"])
        self.assertEqual(len(research.TOOLS),2)
        self.assertIn("exact form", desk.dispatch("os_check",dict(draft=dict(draft,lead=3),weaknesses=[]))["error"])
        for _ in range(research.DRAFTS):
            self.assertIn("cannot be checked", desk.dispatch("os_check",dict(draft=draft,weaknesses=[]))["defects"][0])
        self.assertIn("Return your final answer", desk.dispatch("os_check",dict(draft=draft,weaknesses=[]))["error"])
        self.assertEqual((len(saved["selfChecks"]),desk.history),(research.DRAFTS,[]))
        def full(**kw):
            raise OSError("disk")
        desk = research.ResearchDesk(SimpleNamespace(identity=dict(title="Sample"),save=full))
        desk.offer(changes_schema(["request2"]), lambda draft: ([],["request2 did not change"]))
        reply = desk.dispatch("os_check",dict(draft=draft,weaknesses=[]))
        self.assertEqual((reply["defects"],reply["notices"]),([],["request2 did not change"]))
        self.assertIn("settle every notice",reply["next"])
        # A closing answer names its draft. A lost name keeps the last one, a new text always wins.
        blank = dict(draft,answers=dict(request2=dict(outcome="done",explanation="")))
        desk.drafts = dict(draft1=dict(draft,limits=["1"]),draft2=dict(draft,limits=["2"]))
        for name, kept in (("draft1",["1"]),("draft2",["2"]),("draft3",["2"]),("none",["2"])):
            self.assertEqual(desk.final(dict(blank,checked=name))["limits"],kept)
        self.assertEqual(desk.final(dict(draft,checked="draft1",removed=["A"],limits=["n"]))["limits"],["n"])
        # Without a name even a correction of the limits alone is an answer. With one, leftovers change nothing.
        self.assertEqual(desk.final(dict(draft,checked="none",limits=["n"]))["limits"],["n"])
        self.assertEqual(desk.final(dict(blank,checked="draft1",limits=["n"]))["limits"],["1"])
        self.assertEqual(desk.final(dict(blank,checked="none"))["limits"],["2"])
        desk.offer(changes_schema(["request2"]), lambda draft: ([],[]), closes=False)
        self.assertNotIn("checked set", desk.dispatch("os_check",dict(draft=draft,weaknesses=[]))["next"])
        desk.drafts = {}
        self.assertEqual(desk.final(dict(draft,checked="draft1")),draft)
        article = dict(lead={},limits=[],sections=[dict(heading="A",body={}),dict(heading="B",body={})])
        places = dict(request2="section2")
        self.assertIn("section2 did not change", unchanged(article,draft,places)[0])
        self.assertEqual(unchanged(article,dict(draft,sections=[dict(replaces="B")]),places),[])
        self.assertEqual(unchanged(article,dict(draft,answers=dict(request2=dict(outcome="impossible",explanation="x"))),places),[])

    def test_calibrated_intervals_require_exact_units_and_both_endpoints(self):
        from v1_note_composition import checked_intervals
        prose = "16 personnes il y a entre 7 200 et 4 000 ans, puis 5 900 habitants."
        self.assertEqual(checked_intervals(prose, ["dated 7.2–4.0 cal. ka"]),
                         "16 personnes  , puis 5 900 habitants.")
        for invalid in (["7.2–4.0 km"], ["7.2–4.1 cal. ka"], ["7.2–", "4.0 cal. ka"],
                        ["7.2001–4.0 cal. ka"], ["4.0–7.2 cal. ka"]):
            self.assertEqual(checked_intervals(prose, invalid), prose)

    def test_search_terms_and_failed_reads(self):
        from urllib.parse import unquote
        desk = research.ResearchDesk(SimpleNamespace(identity=dict(title="Sample"),save=lambda **kw:None))
        with patch.object(research.literature, "index_site", return_value=SimpleNamespace(deadline=float("inf"))) as site, \
             patch.object(research.literature, "index_data", return_value=b'{"resultList":{"result":[]}}') as get:
            for phrase in ("Sample habitat water", "Other subject"):
                self.assertEqual(desk.dispatch("os_search",dict(focus=phrase))["results"],[])
            self.assertEqual(site.call_count,1)
            self.assertIn('TITLE_ABS:"Sample" AND (TITLE_ABS:"habitat" OR TITLE_ABS:"water")',
                          unquote(get.call_args_list[0].args[1]))
            self.assertIn('TITLE_ABS:"Other subject"',unquote(get.call_args_list[1].args[1]))
        desk.tried.update(str(i) for i in range(10))
        with patch.object(research,"load_host",return_value=([],{},[])) as load:
            desk.dispatch("os_read",dict(document="https://another.example.org/",focus="habitat"))
            load.assert_called_once()

    def test_ten_works_cited_at_length_fit_the_publication_job(self):
        import v1_runner
        def job(count, size):
            refs = [dict(id=f"evidence-{n}", revision=1, digest="a" * 64) for n in range(count)]
            fake = SimpleNamespace(sources=refs, mode="fixture", expires=2, now=lambda: 1, binding=dict, authorized_until=lambda row: 2,
                                   call=lambda op, data: dict(authorized=True, uses=data["uses"], grantId="grant-1",
                                                              source=dict(data["source"], text="a" * size)))
            with patch.object(v1_runner, "source_ref", side_effect=lambda row: {k: v for k, v in row.items() if k != "text"}):
                return v1_runner.Runner.sources_for_use(fake)
        self.assertEqual(len(job(10, 60_000)), 10)
        self.assertEqual(len(job(32, 16_384)), 32)
        with self.assertRaisesRegex(Problem, "total limit"):
            job(11, 65_536)

    def test_the_second_address_serves_only_an_unreachable_archive(self):
        for error, calls in (("http-404", 1), ("archive-ineligible", 1), ("article-license", 1),
                             ("transport-timeout", 2), ("http-503", 2)):
            desk = research.ResearchDesk(SimpleNamespace(identity=dict(title="Sample"), save=lambda **kw: None))
            with patch.object(research, "load_host", return_value=([], {error: 1}, [])) as load:
                self.assertIn("error", desk.dispatch("os_read", dict(document="PMC12", focus="habitat")))
                self.assertEqual(load.call_count, calls, error)

    def test_everything_an_author_may_cite_of_one_work_can_be_stored(self):
        import os, tempfile
        from hashlib import sha256
        from v1_broker import passage
        with tempfile.TemporaryDirectory() as home:
            folder = Path(home) / "passages"
            folder.mkdir(mode=0o700)
            for size, accepted in ((60_000, True), (70_000, False)):
                raw = b"a" * size
                path = folder / sha256(raw).hexdigest()
                with open(os.open(path, os.O_CREAT | os.O_WRONLY, 0o600), "wb") as out:
                    out.write(raw)
                ctx, item = SimpleNamespace(home=Path(home)), dict(digest=path.name)
                if accepted:
                    self.assertEqual(len(passage(ctx, item)), size)
                else:
                    self.assertRaises(Problem, passage, ctx, item)

    def test_numeric_bibliography_boundaries(self):
        xml = research.literature
        node = xml.ElementTree.fromstring(
            '<p>1995–2019<sup><xref ref-type="bibr">30</xref></sup>, 2 km<sup>2</sup>.</p>')
        before = xml.xml_text(node)
        corrected = xml.paragraph_text(node)
        self.assertEqual(corrected, "1995–2019⟦30⟧, 2 km2.")
        self.assertEqual(xml.xml_text(node), before)
        url = xml.object_address("PMC33")
        state = dict(agentDocuments=[dict(url=url,document="same",passages={"ref":["p",before]})])
        study = SimpleNamespace(state=state, identity={"title":"Test"}, save=state.update)
        page = dict(url=url, document="other", paragraphs=[("p",corrected)])
        with patch.object(research, "load_host", return_value=([page],{},[])) as fetch:
            with self.assertRaises(Problem):
                research.citation_layout(study)
            page["document"] = "same"
            research.citation_layout(study)
            research.citation_layout(study)
            self.assertEqual(fetch.call_count, 2)
            self.assertEqual(state["citationLayout"], {"ref":corrected})

    def test_assigned_citations_beyond_discovery_allowance(self):
        desk=research.ResearchDesk(SimpleNamespace(identity={"title":"Test"}))
        desk.documents={str(i):{} for i in range(10)}
        desk.priority={"PMC11":{"PMC11-0"},"PMC12":{"PMC12-0"}}
        with patch.object(desk,"obtain",return_value=None) as obtain:
            for name in desk.priority:
                event={"attempts":[]}
                desk.read(name,"study",event)
                obtain.assert_called_with(name,event)
            self.assertIn("limit",desk.read("PMC13","study",{})["error"])
            self.assertEqual(obtain.call_count,2)

    def test_every_cited_passage_is_supplied(self):
        study=SimpleNamespace(identity=dict(title="Test"),save=lambda **kw:None,library=research.Library())
        study.library.pages["PMC1"]=dict(url="u",document="d",accessed="2026",title="T",license=["l"],bibliography=dict(pmc="PMC1"),
                                         paragraphs=[(f"p{i}","word "*300) for i in range(30)])
        desk=research.ResearchDesk(study)
        cited={f"PMC1-{i}":["p","t"] for i in range(20)}
        self.assertEqual(research.CITED,65_536)  # The limit of a publication. A cited passage never stops before its reader.
        desk.assign({"PMC1":dict(url="u",passages=cited)})
        row,=json.loads(desk.supplement.partition("\n[")[2].join(("[","")))
        self.assertLessEqual(set(cited),set(row["passages"]))
        self.assertLess(len(row["passages"]),24)
        self.assertTrue(desk.history[0]["ok"])

    def test_isolated_rpc(self):
        desk = SimpleNamespace(dispatch=lambda tool,args: {"results":[]}, specs=research.TOOLS)
        turn = adapter._Turn("t", research=desk)
        call = dict(threadId="t", turnId="r", tool="os_search", arguments=dict(focus="land"),
                    callId="c")
        message = dict(method="item/tool/call",id=4,params=call)
        server = object.__new__(adapter._Stdio)
        server._message = lambda:message
        with self.assertRaises(adapter._Unavailable):
            server.read()
        server.research_handler = turn.research_call
        seen = []
        server.send = seen.append
        seq = iter([message,message,dict(method="item/completed")])
        server._message = lambda:next(seq)
        self.assertEqual(server.read(),dict(method="item/completed"))
        self.assertEqual(seen,[dict(id=4,result=dict(success=True,contentItems=[
            dict(type="inputText",text='{"results": []}')]))]*2)
        for override in [dict(threadId="x"),dict(turnId="y"),dict(tool="shell"),dict(tool="os_check"),
                         dict(namespace="other"),dict(arguments=dict(focus="changed"))]:
            with self.assertRaises(adapter._Unavailable):
                turn.research_call(call|override)
        server._message = lambda:dict(message,method="item/commandExecution/requestApproval")
        with self.assertRaises(adapter._Unavailable):
            server.read()

    def test_no_arbitrary_fetch_or_fabricated_reference(self):
        desk = research.ResearchDesk(SimpleNamespace(identity=dict(title="Sample"),save=lambda **kw:None))
        with patch.object(research,"load_host",side_effect=AssertionError):
            for bad in ("https://localhost/", "https://127.0.0.1/", "https://169.254.169.254/",
                        "https://user@sample.org/", "https://sample.org:8040/", "https://forge.sowapps.com/",
                        "../", "file:///"):
                self.assertIn("error",desk.dispatch("os_read",dict(document=bad,focus="test")))
        part = dict(text="Sample",references=["PMC3-0"])
        with self.assertRaises(Problem):
            research.selected_documents(desk.reads,dict(lead=part,sections=[dict(body=part)],unsafe=""))


def changed(before, after):
    """Answer as a correcting author does, with the changed parts only."""
    kept={row["heading"]:row for row in before["sections"]}
    return dict(lead=[after["lead"]] if after["lead"]!=before["lead"] else [],
                sections=[dict(row,replaces=row["heading"]) for row in after["sections"] if kept.get(row["heading"])!=row],
                removed=[],sources=[],limits=after["limits"],deferred=after.get("deferred",[]),unsafe=after["unsafe"])


def named(schema, name):
    """Close a turn with the name of a checked draft and nothing else."""
    def blank(part):
        return ({k:blank(v) for k,v in part["properties"].items()} if part["type"]=="object" else
                [] if part["type"]=="array" else part["enum"][0] if "enum" in part else "")
    return dict(blank(schema),checked=name)


def split(prompt):
    """Separate the recorded request from the works OS opened for this turn."""
    data, end = json.JSONDecoder().raw_decode(prompt)
    context, marker, guidance = prompt[end:].partition("\nAcquisition allowance: ")
    if marker:
        assert "Remaining across roles:" in guidance and "seconds. Reuse opened evidence." in guidance
    attached = context.partition("\n[")[2]
    return data, json.loads("[" + attached) if attached else []


class Agent(fixture["StudyFixture"]):
    def setUp(self):
        super().setUp()
        # These tests call the editorial functions directly, skipping investigate.main().
        # Exercise its catalogue allowance and keep cold shelves off the shared instance.
        cache = self.temp / "reading"
        cache.mkdir(mode=0o700)
        self.enterContext(patch.dict(os.environ, OS_CATALOGUE_SECONDS="60", OS_PAGE_CACHE=str(cache)))

    def test_agent_to_publication(self):
        self.exercise(self.article["title"], self.article["id"], self.article["revision"])

    def test_index_outage_with_agent_chosen_sources(self):
        self.exercise("Lac des essais", "new-lake", 0, direct=True)

    def test_connection_pins_checked_address_and_rejects_mixed_dns(self):
        import socket
        from collections import Counter
        from v1_library import PublicSite
        site = PublicSite("public.example.org", Counter())
        def row(ip):
            return socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip,443)
        with patch.object(socket, "getaddrinfo", return_value=[row("8.8.8.8")]) as lookup:
            con = site.connection(5)
            self.assertEqual(con.host, site.host)
            lookup.return_value.append(row("10.0.0.1"))
            with patch.object(socket, "socket") as sock:
                con._create_connection((site.host,443),5,None)
                sock.return_value.connect.assert_called_once_with(("8.8.8.8",443))
            self.assertEqual(lookup.call_count,1)
            with self.assertRaises(research._Refusal):
                site.connection(5)
            lookup.return_value = [(socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("64:ff9b::7f00:1",443,0,0))]
            with self.assertRaises(research._Refusal):
                site.connection(5)
        from discovery import _publisher_url
        self.assertIsNone(_publisher_url(site.host,site.root,"https://other.example.org/"))
        self.assertIsNone(_publisher_url(site.host,site.root,"//127.0.0.1/"))

    def test_inaccessible_full_text_costs_no_turn(self):
        scope = dict(title="Lac des essais", target=dict(id="new-lake", revision=0), limit=1)
        investigate.prepare(self.home, scope)
        team, config = investigate.authorize(self.home, scope)
        study = self.enterContext(Investigation(self.home, **scope))
        raw = json.dumps(dict(resultList=dict(result=[
            dict(pmcid=f"PMC{i}",isOpenAccess="Y",title=f"Survey {i}") for i in [3,4]]))).encode()
        with patch.object(research.literature, "index_site", return_value=None), \
             patch.object(research.literature, "index_data", return_value=raw), \
             patch.object(research, "load_host", return_value=([],{"article-license":1},[])):
            self.assertFalse(research.acquire(study,team,config,check=True)["ready"])
        self.assertEqual(study.remaining(), 1)
        self.assertEqual(diagnose(study.state)["probe"]["errors"], {"document/article-license":2})
        self.assertNotIn("agentActions", study.state)

    def test_title_only_to_publication(self):
        self.exercise("Lac des essais", "new-lake", 0)

    def test_a_work_cited_at_length_reaches_publication(self):
        self.exercise("Lac des essais", "new-lake", 0, filler=9000)

    def test_return_incorrect_initial_reference_to_author(self):
        self.exercise("Lac des essais","new-lake",0,malformed=True)

    def test_numbered_rules_from_a_refusal_to_publication(self):
        self.exercise("Lac des essais", "new-lake", 0, refuse=True)

    def test_a_clinical_text_keeps_a_second_reader(self):
        self.exercise("Lac des essais", "new-lake", 0, refuse=True, clinical=True)

    def test_lost_statements_reach_the_writer_and_the_reader(self):
        self.exercise("Lac des essais", "new-lake", 0, refuse=True, recover=[dict(statement="Asséché il y a 17 300 ans.", revision=1, addresses=["https://a.example.org/lac"])])

    def test_a_refusal_of_the_validator_goes_back_to_the_author(self):
        self.exercise("Lac des essais", "new-lake", 0, program=True)

    def test_both_readers_answer_again_after_a_refusal_of_the_validator(self):
        self.exercise("Lac des essais", "new-lake", 0, program=True, clinical=True)

    def judged(self, study, asked, refuse, clinical, program):
        """One reader, a second for a clinical text, then a program that always gives the same answer."""
        from v1_editorial import approvals, manuscript, received, touched, validation
        rounds = [0, 1] if refuse else [0, 0] if program else [0]
        self.assertEqual(sorted(asked), sorted((role, n) for role in (("reviewer", "validator") if clinical else ("reviewer",)) for n in rounds))
        state = study.state
        ledger, view = state["editorial"], manuscript(state)
        again = json.loads(json.dumps(state))
        first = validation(state, view)
        self.assertEqual(first, validation(state, view))
        self.assertEqual(first, validation(again, manuscript(again)))
        self.assertEqual((first, first["decision"]), (ledger["validation"], "approve"))
        self.assertEqual(set(first["results"]), {f"P{n}" for n in range(1, 10)})
        self.assertIn("P1 à P9", approvals(state, view)["validator"]["reasons"][0])
        if (refuse or program) and not clinical:
            # The judgment of the part that nobody changed comes from its own reading.
            self.assertEqual(approvals(state, view)["reviewer"]["reasons"], ["Verified.", "Verified once."])
            last = ledger["steps"][-1]
            with patch.dict(last, touched=["lead", "section1"]), self.assertRaisesRegex(Problem, "Changed scope"):
                validation(state, view)
            # A part left without a judgment, or whose passage changed on its page, is judged again although its text is the same.
            self.assertEqual(touched(state, view), (last["touched"], last["attached"]))
            whole = (["lead", "section1"], [research.key(doc) for doc in view["agentDocuments"]])
            with patch("v1_editorial.judgments", return_value={None:"Verified."}):
                self.assertEqual(touched(state, view), whole)
            with patch("v1_editorial.proofs", side_effect=lambda text: {ref:text["turns"][0]["reply"]["lead"]["text"] for doc in text["agentDocuments"] for ref in doc["passages"]}):
                self.assertEqual(touched(state, view), whole)
            self.assertEqual(len({step["promptVersion"] for step in ledger["steps"]}), 1)
            self.assertTrue(received(state, last, view))
            # Neither its own passages nor those of the earlier reading can be missing.
            for step in (last, next(s for s in ledger["steps"] if s["role"] == "reviewer")):
                with patch.dict(step, agentReads={}):
                    self.assertFalse(received(state, last, view))
        # The text cannot change after its validation, nor the validation without its text.
        with patch.dict(ledger["validation"], decision="refuse"), self.assertRaises(Problem):
            approvals(state, view)
        with patch.dict(view["turns"][0]["reply"]["lead"], text="Une étude portant sur 9 999 échantillons."), self.assertRaises(Problem):
            approvals(state, view)

    def exercise(self, title, identifier, revision, direct=False, malformed=False, filler=0, refuse=False, clinical=False, program=False, recover=None):
        import v1_rules
        # A ledger opened before the numbered rules goes on with its two opinions.
        legacy = direct or malformed
        if legacy:
            self.enterContext(patch.object(v1_rules, "opening", return_value=None))
        scope=dict(title=title,target=dict(id=identifier,revision=revision),limit=1)
        investigate.prepare(self.home,scope)
        team, config = investigate.authorize(self.home,scope)
        study=self.enterContext(Investigation(self.home,**scope))
        if clinical:
            import v1_clinical
            study.save(clinical=v1_clinical.standing())
        if recover:
            study.save(recover=recover)
        def fake_index(*args):
            if direct:
                raise research._Refusal("transport-timeout")
            self.assertIn("observation", args[-1])
            return json.dumps(dict(resultList=dict(result=[
                dict(pmcid=f"PMC{i}",isOpenAccess="Y",title=f"{title} - Survey {i}")
                for i in [3,4]]))).encode()
        def fake_load(args, *, public=False):
            url=args[1][0]
            if direct:
                self.assertTrue(public)
                return [dict(url=url,document=digest(url),title=args[0],accessed="2026-01-01",
                             paragraphs=[("Intro","Private web words with 3,500 samples."),
                                         ("Findings","Private web words with results.")])],{},[]
            key=research.literature.accession(url)
            return [dict(url=url,document=digest(url),license=["https://creativecommons.org/licenses/by/4.0/"],
                         title=f"Survey {key}",accessed="2026-01-01",bibliography=dict(pmc=key,doi=f"10.1111/{key}"),
                         paragraphs=[("Methods",f"{title} study of 3,500 samples for {key}." + " Field notes."*(filler//13)),
                                     ("Results",f"Results of the survey for {key}." + " Measured values."*(filler//17))])],{},[]
        study.authorize=lambda:investigate.authorize(self.home,scope)
        def opinion(prompt,schema,model,effort,seconds,*,research,usage,telemetry):
            data,opened=split(prompt)
            self.assertEqual((data.get("recover"),"recover lists" in data["task"]),(recover,bool(recover)))
            if revision:
                self.assertIsNotNone(data["original"])
            # The reviewer opens nothing itself and still receives every full cited passage.
            self.assertEqual({row["source"] for row in opened},set(data["sources"]))
            for row in opened:
                self.assertLessEqual(set(data["sources"][row["source"]]["cited"]),set(row["passages"]))
            usage.update(requests=1,total_tokens=200)
            if not legacy:
                role=research.study.state["role"]
                answers=schema["properties"]
                self.assertNotIn("decision",answers)
                rules=answers["rules"]["properties"]
                self.assertEqual("R10" in rules,clinical)
                self.assertEqual("R8" in rules,bool(revision))
                self.assertEqual(set(data["rules"]),set(rules))
                # Only the changed introduction and its work come back. A clinical text is read whole again.
                again=(role,len(data["checklist"])) in asked or bool(data["checklist"])
                self.assertEqual(data.get("touched"),["lead"] if again and not clinical else None)
                self.assertEqual((len(data["sources"]),set(answers["parts"]["properties"])),(1,{"lead"}) if again and not clinical else (2,{"lead","section1"}))
                self.assertEqual(len(data["article"]["sections"]),1)
                broken=refuse and not data["checklist"] and role=="reviewer"
                asked.append((role,len(data["checklist"])))
                self.assertEqual(data.get("answers"),dict(request1=dict(outcome="done",explanation="Introduction.")) if data["checklist"] else None)
                self.assertNotIn("os_check",[spec["name"] for spec in research.specs])
                reply=dict(rules={k:dict(respected="no" if broken and k=="R3" else "yes",reason="Vérifié.") for k in rules},
                           **(dict(earlier={k:"resolved" for k in data["checklist"]}) if data["checklist"] else {}),
                           parts={name:"Verified." if name=="lead" else "Verified once." for name in answers["parts"]["properties"]},sources={name:"Verified." for name in data["sources"]},
                           coverage="Sufficient.",limits=[],followup=[],
                           corrections=[dict(rule="R3",place="lead",request="Préciser le lieu.")] if broken else [])
                self.assertTrue(adapter._matches(reply,schema))
                return reply
            return dict(decision="approve",parts={"lead":"Verified.","section1":"Verified."},
                        sources={name:"Verified." for name in data["sources"]},
                        coverage="Sufficient.",corrections=[],limits=[],followup=[])
        asked=[]
        def cycle_turn(prompt,schema,*args,**kwargs):
            if "removed" not in schema["properties"]:
                return opinion(prompt,schema,*args,**kwargs)
            data,opened=split(prompt)
            self.assertEqual(data.get("recover"),recover)
            # A defect found by the program gets every work, a request gets those of its part.
            self.assertEqual((len(opened),len(data["sources"])),(1 if refuse and not clinical else 2,2))
            self.assertEqual(data["checklist"],["R3 · lead : Préciser le lieu."] if refuse else [])
            # The author reads the rules word for word, and the one the validator found broken.
            self.assertEqual(data["rules"]["R3"],v1_rules.READING["R3"])
            self.assertEqual(set(v1_rules.PROGRAM) & set(data["rules"]),set(v1_rules.TEXT))
            self.assertEqual("R10" in data["rules"],clinical)
            self.assertEqual(data["findings"]["mechanical"],f'P5: {v1_rules.PROGRAM["P5"]} Sought once.' if program else None)
            self.assertNotIn("rules",str(data["findings"]))
            kwargs["usage"].update(requests=1,total_tokens=200)
            candidate=deepcopy(data["article"])
            candidate["lead"]["text"]="Une étude de terrain portant sur 3 500 échantillons."
            result=changed(data["article"],candidate)
            desk=kwargs["research"]
            self.assertEqual("Challenge your own text" in data["task"],refuse)
            self.assertEqual("answers" in schema["properties"],refuse)
            if refuse:
                self.assertEqual(data["requests"],dict(request1="R3 · lead : Préciser le lieu."))
                result["answers"]=dict(request1=dict(outcome="done",explanation="Introduction."))
                # A program answers inside the turn: a wrong figure, then a request said to be done and left as it was.
                wrong=deepcopy(result)
                wrong["lead"][0]["text"]="Une étude portant sur 77 échantillons."
                self.assertIn("77",desk.dispatch("os_check",dict(draft=wrong,weaknesses=[]))["defects"][0])
                self.assertIsNone(desk.accepted)
                idle=desk.dispatch("os_check",dict(draft=dict(result,lead=[]),weaknesses=[]))
                self.assertEqual((idle["defects"],"lead did not change" in idle["notices"][0]),([],True))
            checked=desk.dispatch("os_check",dict(draft=result,weaknesses=[dict(place="lead",words="étude",risk="Lieu inconnu.",repair="Terrain.")]))
            self.assertEqual((checked["defects"],checked["notices"],checked["name"]),([],[],"draft3" if refuse else "draft1"))
            # The draft in order becomes the answer. Nothing is written twice.
            closed=named(schema,checked["name"])
            self.assertEqual((desk.accepted,desk.closed(schema)),(checked["name"],closed))  # What OS answers for the writer when it stops there.
            self.assertTrue(adapter._matches(closed,schema))
            self.assertIn(checked["name"],checked["next"])
            return closed
        def invoke(prompt,schema,model,effort,seconds,*,research,usage,telemetry):
            data, opened = split(prompt)
            self.assertNotIn("notes",data)
            correcting = "assignment" in data
            if correcting:
                self.assertIn("assessments must match",data["issue"])
                self.assertEqual(len(data["previous"]["sources"]),1)
                data=json.loads(data["assignment"])
            if revision == 0:
                self.assertEqual(set(data), {"task","title","rules"} | ({"leads"} if clinical else set()) | ({"recover"} if recover else set()))
                self.assertEqual("R10" in data["rules"],clinical)
                self.assertIn("Challenge your own text",data["task"])
                self.assertEqual(data["title"],title)
            adapter._request(prompt,schema,model,effort,seconds)
            if correcting:
                self.assertEqual(len(opened),2)
            else:
                self.assertEqual((opened,research.sent,research.documents,research.history),([],{},{},[]))
            result=research.dispatch("os_search",dict(focus="observation"))
            if direct:
                self.assertEqual(result["error"],"transport-timeout")
                addresses=["https://a.example.org/field?id=1", "https://a.example.org/field?id=2"]
            else:
                addresses=[r["document"] for r in result["results"]]
            refs=[]
            sources=[]
            for address in addresses:
                reply=research.dispatch("os_read",dict(document=address,focus="samples" if filler else "observation"))
                if filler:
                    # Two reads of one work add up to more than either of them returns.
                    reply["passages"].update(research.dispatch("os_read",dict(document=address,focus="survey"))["passages"])
                    self.assertGreater(sum(map(len,reply["passages"].values())),16384)
                sources.append(dict(source=reply["source"],role="primary",assessment="Étude de terrain."))
                refs.extend(sorted(reply["passages"],reverse=True))
            usage.update(requests=1,total_tokens=200)
            result=dict(lead=dict(text="Une étude portant sur 3 500 échantillons.",references=refs[:2]),
                        sections=[dict(heading="Résultat observé",
                                       body=dict(text="Observation vérifiable et précise.",references=refs[2:]))],
                        sources=sources,limits=[],unsafe="",deferred=[])
            if direct:
                # The author will choose one further passage on correction.
                result["lead"]["references"] = refs[1:2]
            if malformed and not correcting:
                result["sources"].pop()
            if correcting:
                # Only what changes comes back. OS keeps the lead and the section as written.
                result=dict(lead=[],sections=[],removed=[],sources=sources,limits=[],deferred=[],unsafe="")
            self.assertTrue(adapter._matches(dict(result,checked="none"),schema))
            final=research.dispatch("os_check",dict(draft=result,weaknesses=[]))
            self.assertEqual("defects" in final and not final["defects"],not malformed or correcting,final)
            if not malformed:
                wrong=deepcopy(result)
                wrong["lead"]["text"]="Une étude portant sur 77 échantillons."
                wrong["sections"][0]["heading"]="Résultat 2"
                found=research.dispatch("os_check",dict(draft=wrong,weaknesses=[]))["defects"]
                self.assertEqual(("77" in found[0],found[1:]),(True,["Invalid or repeated section."]))
            return named(schema,"draft1") if filler else dict(result,checked="none")
        with patch.object(research.literature,"index_site",return_value=None), \
             patch.object(research.literature,"index_data",side_effect=fake_index), \
             patch.object(research,"load_host",side_effect=fake_load), \
             patch.object(adapter,"invoke",side_effect=AssertionError):
            self.assertEqual(research.acquire(study,team,config,preview=True)["remaining"],1)
            if direct:
                self.assertFalse(research.acquire(study,team,config,check=True)["ready"])
                from v1_investigation import public_status
                self.assertNotIn("research-unavailable",public_status(study.state)["blockers"])
            if malformed:
                paused=research.acquire(study,team,config,invoke=invoke)
                self.assertEqual(paused["reason"],"correction-required")
                original=study.state["turns"][0]
                self.assertEqual(research.acquire(study,team,config,invoke=self.fail),paused)
                # A repair cut short keeps the text and its evidence. Its replacement needs an explicit choice.
                def cut(*args,**kwargs):
                    raise TimeoutError
                before=deepcopy({k:study.state.get(k) for k in ("agentReads","agentDocuments","turns")})
                with self.assertRaises(TimeoutError):
                    research.acquire(study,team,config,invoke=cut,editorial_budget=2)
                self.assertEqual(study.state["turns"][0]["status"],"failed")
                study.state=json.loads(study.path.read_bytes())
                with self.assertRaisesRegex(Problem,"Reconcile the writing attempt"):
                    research.acquire(study,team,config,invoke=self.fail,editorial_budget=2)
                research.restore(SimpleNamespace(state=(copy:=deepcopy(study.state)),replace_attempt="any",save=lambda:None))
                self.assertEqual({k:copy.get(k) for k in before},before)
                # Stopped while the works were being opened: no charge, no choice to make, same text.
                opening=deepcopy(study.state)
                opening.update(turns=[],agentActions=[],agentReads={})
                research.restore(SimpleNamespace(state=opening,save=lambda:None))
                self.assertEqual({k:opening.get(k) for k in before},before)
                study.replace_attempt="any"
                pending=research.acquire(study,team,config,invoke=invoke,editorial_budget=2)
                study.replace_attempt=None
                self.assertEqual(pending["reason"],"review-pending")
                self.assertEqual(pending["calls"],2)
                self.assertEqual([r["rejection"] for r in study.state["editorial"]["retired"]],["interrupted","selection"])
                self.assertEqual(study.state["editorial"]["retired"][1]["turns"],[original])
                self.assertEqual(study.state["turns"][0]["reply"]["sections"],original["reply"]["sections"])
                study.state=json.loads(study.path.read_bytes())
                result=research.acquire(study,team,config,invoke=opinion,editorial_budget=4)
                self.assertEqual(result["status"],"published")
                self.assertEqual(research.acquire(study,team,config,invoke=self.fail),result)
                return
            with patch.object(research, "capture", side_effect=InterruptedError):
                with self.assertRaises(InterruptedError):
                    research.acquire(study,team,config,invoke=invoke)
            study.state = json.loads(study.path.read_bytes())
            self.assertTrue(study.state["agentReads"])
            self.assertNotIn("Private web words",str(study.state))
            turn = study.state["turns"][0]
            with patch.dict(turn["reply"]["lead"], text="Changed"):
                with self.assertRaises(Problem):
                    research.acquire(study,team,config,invoke=self.fail)
            with patch.object(research,"load_host",side_effect=AssertionError):
                pending=research.acquire(study,team,config,invoke=self.fail)
                self.assertEqual(pending["status"],"pending")
                self.assertNotIn("plan",study.state)
            if program:
                # A rule that only the validator finds broken, on the first text and not on the corrected one.
                from v1_editorial import manuscript
                real=v1_rules.validate
                def strict(checks,*rest):
                    def sought():
                        if "terrain" not in manuscript(study.state)["turns"][0]["reply"]["lead"]["text"]:
                            raise research.WritingDefect(409,"Sought once.")
                        checks["P5"]()
                    return real({**checks,"P5":sought},*rest)
                self.enterContext(patch.object(v1_rules,"validate",side_effect=strict))
                def stopped(prompt,schema,*args,**kwargs):
                    if "removed" in schema["properties"]:
                        raise InterruptedError
                    return opinion(prompt,schema,*args,**kwargs)
                # Without a turn left the refusal waits. Nothing is published and the readings are not asked again.
                paused=research.acquire(study,team,config,invoke=stopped,editorial_budget=2 if clinical else 1)
                self.assertEqual((paused["status"],paused["reason"]),("pending","correction-required"))
                study.state=json.loads(study.path.read_bytes())
                self.assertNotIn("plan",study.state)
                # Cut while the author corrects: nothing is validated or read again, the same request is sent again.
                readings=len(asked)
                with self.assertRaises(InterruptedError):
                    research.acquire(study,team,config,invoke=stopped,editorial_budget=9)
                study.state=json.loads(study.path.read_bytes())
                self.assertEqual(study.state["editorial"]["steps"][-1]["role"],"author")
                before=study.state["editorial"]["steps"][-1]["input"]
                study.replace_attempt="any"
                turn=study.state["turns"][0]
                self.assertEqual(len(asked),readings)
            with patch("v1_study_campaign.publish",side_effect=InterruptedError):
                with self.assertRaises(InterruptedError):
                    research.acquire(study,team,config,invoke=opinion if legacy else cycle_turn,editorial_budget=9)
            if program:
                study.replace_attempt=None
                self.assertEqual([s["input"] for s in study.state["editorial"]["steps"] if s["role"]=="author"],[before])
            if not legacy:
                self.judged(study,asked,refuse,clinical,program)
            self.assertIsNone(study.state["agentReads"])
            passages = study.state["agentDocuments"][0]["passages"]
            for target, change in [(passages, {next(iter(passages)):["Results","Changed"]}),
                                   (turn["reply"]["lead"], {"text":"Changed"}),
                                   (study.state["agentActions"][1], {"address":"https://other.example.org/"})]:
                with patch.dict(target,change), self.assertRaises(Problem):
                    research.verified(study)
            study.state = json.loads(study.path.read_bytes())
            self.assertTrue(research.verified(study))
            # The publication stops before any job. The same approved text is published next time, without a new request.
            with patch("v1_study_campaign.run_next",side_effect=Problem(503,"Reading projection unavailable.")), self.assertRaises(Problem):
                research.acquire(study,team,config,invoke=self.fail,editorial_budget=9)
            study.state=json.loads(study.path.read_bytes())
            self.assertEqual((study.state["phase"],study.state["editorial"]["status"],study.state.get("outcome")),("review","approved",None))
            approved=(study.state["plan"],deepcopy(study.state["turns"]))
            for change in (dict(outcome=dict(status="reconcile")),dict(editorial=dict(study.state["editorial"],status="pending")),dict(phase="reconcile")):
                with patch.dict(study.state,change), self.assertRaisesRegex(Problem,"Dedicated one-turn"):
                    research.acquire(study,team,config,invoke=self.fail,editorial_budget=9)
            result=research.acquire(study,team,config,invoke=self.fail,editorial_budget=9)
            self.assertEqual((study.state["plan"],study.state["turns"]),approved)
            self.assertEqual(result["status"],"published",result)
            self.assertEqual(research.acquire(study,team,config,invoke=self.fail),result)
        self.assertEqual(result["actual"],1)
        if revision == 0:
            self.assertEqual(result["articleRevision"], 1)
            self.assertNotEqual(result["article"], identifier)
            self.assertNotIn("enrich", study.state["plan"])
        self.assertEqual(len(study.state["turns"]),1)
        info=diagnose(study.state)
        from v1_investigation import public_status
        summary = public_status(study.state, local=True)
        self.assertTrue(summary["editorialCoverage"]["published"])
        self.assertIsNone(summary["editorialCoverage"]["reviewer"])
        self.assertEqual(summary["articleRevision"], result["articleRevision"])
        self.assertEqual(summary["liveResearch"],info["liveResearch"])
        self.assertEqual(summary["composition"]["audit"],"completed")
        self.assertEqual(summary["liveResearch"]["opened"],2)
        self.assertEqual(summary["questionsWithBasis"],2)
        self.assertEqual(info["observedSearches"],0 if direct else 1)
        if direct:
            self.assertNotIn("Private web words",str(study.state))
            self.assertEqual(info["probe"]["errors"], {"index/transport-timeout":2})
            self.assertEqual({doc["url"] for doc in study.state["agentDocuments"]},
                             {"https://a.example.org/field?id=1","https://a.example.org/field?id=2"})
        self.assertEqual(summary["liveResearch"]["toolCalls"],5 if filler else 3)
        self.assertEqual(info["documents"]["opened"],2)
        for k in ("out","receipts"):
            (self.temp/k).mkdir()
        self.assertEqual(deliver(self.home,result,"disposable",self.temp/"out",
                                 self.temp/"receipts")["status"],"exported")


        if direct:
            # Reproduce a pending pilot from an actual local decision on synthetic text.
            from v1_editorial import cycle, approvals, manuscript
            study.state.pop("editorial")
            study.state["compositionChecks"]["audit"]="pending"
            study.authorize=lambda:investigate.authorize(self.home,scope,audit=True)
            # A settled draft with a mechanical defect goes straight to its author.
            original_state = deepcopy(study.state)
            def mechanical(prompt,schema,model,effort,seconds,**kwargs):
                self.assertEqual(kwargs["research"].study.state["role"],"author")
                data,_=split(prompt)
                self.assertIn("part-1",data["findings"]["mechanical"])
                self.assertIn("nothing else, without opening any work",data["task"])
                kwargs["usage"].update(requests=1)
                candidate=deepcopy(data["article"])
                candidate["lead"]["text"]="Un constat vérifié."
                return changed(data["article"],candidate)
            with patch("v1_editorial.checked_claims",side_effect=Problem(409,"Changed evidence")):
                with self.assertRaisesRegex(Problem,"Changed evidence"):
                    cycle(study,team,config,1,invoke=self.fail,existing=True)
            with patch("v1_editorial.checked_claims",side_effect=[research.WritingDefect(409,"Figure missing from the cited passages. part-1 (10)"), []]):
                paused=cycle(study,team,config,1,invoke=mechanical,existing=True)
                self.assertEqual(paused["roles"],["author"])
                self.assertEqual(paused["reason"],"review-pending")
            study.state=original_state
            study.save()
            steps=[]
            def repair(prompt,schema,model,effort,seconds,**kwargs):
                step=kwargs["research"].study.state
                role=step["role"]
                data,opened=split(prompt)
                if role=="author":
                    steps.append(role)
                    second="Détailler les limites." in str(data["checklist"])
                    self.assertEqual(data["checklist"],["Préciser le constat.","Dater le relevé."]
                                     +["unresolved : Détailler les limites."]*second)
                    self.assertEqual(set(data["findings"]["opinions"]),{"reviewer","validator"})
                    self.assertNotIn("corrections",str(data["findings"]))
                    kwargs["usage"].update(requests=1,total_tokens=200)
                    q=deepcopy(data["article"])
                    if second:
                        # One further passage of the attached work can be cited without another read.
                        reread=next(row for row in opened if row["url"]=="https://a.example.org/field?id=1")
                        addition=reread["source"] + "-1"
                        self.assertIn(addition,reread["passages"])
                        self.assertNotIn(addition,data["sources"][reread["source"]]["cited"])
                        q["lead"]["references"].append(addition)
                    q["sections"][0]["body"]["text"]=("Un constat de terrain plus précis." if second else "Un premier constat.")
                    return changed(data["article"],q)
                response=opinion(prompt,schema,model,effort,seconds,**kwargs)
                requests=schema["properties"]["corrections"]["items"]
                if not data["checklist"]:
                    self.assertEqual(requests["type"],"string")
                    response.update(decision="revise",corrections=["Préciser le constat." if role=="reviewer" else "Dater le relevé."])
                else:
                    # After the complete round a new omission has no place among the blocking problems.
                    self.assertEqual(requests["properties"]["problem"]["enum"],["error","unsupported","unresolved","introduced"])
                    if len(data["checklist"])==2 and role=="reviewer":
                        response.update(decision="revise",corrections=[dict(problem="unresolved",request="Détailler les limites.")])
                    response["followup"]=["Relevé plus récent"]
                with lock:
                    steps.append(role)
                return response
            from threading import Lock
            lock=Lock()
            study.library=research.Library()
            loads=[]
            def counted(args,*,public=False):
                loads.append(args[1][0])
                return fake_load(args,public=public)
            with patch.object(research,"load_host",side_effect=counted):
                self.assertEqual(cycle(study,team,config,1,invoke=self.fail,existing=True)["reason"],"review-pending")
                prior=cycle(study,team,config,2,invoke=repair,existing=True)
                self.assertEqual(prior["reason"],"correction-required")
                self.assertEqual(sorted(steps),["reviewer","validator"])
                with self.assertRaises(Problem):
                    approvals(study.state,study.state)
                with patch.dict(study.state["editorial"],actors={}):
                    with self.assertRaises(Problem):
                        cycle(study,team,config,3,invoke=self.fail,existing=True)
                self.assertEqual(study.state["outcome"],result)
                study.state=json.loads(study.path.read_bytes())
                from v1_study_renewal import check_settled
                from v1_editorial import verify_article
                with patch.object(study,"authorize",side_effect=Problem(403,"Commission expired.")):
                    with self.assertRaisesRegex(Problem,"Commission expired"):
                        cycle(study,team,config,3,invoke=self.fail,existing=True)
                study.state=json.loads(study.path.read_bytes())
                ledger=study.state["editorial"]
                self.assertEqual(ledger["steps"][-1]["turns"],[])
                def check_renewal(ctx):
                    check_settled(ctx,study)
                    verify_article(ctx,study.state,renewing=True)
                team["author"]("O01",{},precondition=check_renewal)
                with patch.dict(ledger["steps"][-1],turns=[{"status":"running"}],sent=True):
                    with self.assertRaises(Problem):
                        team["author"]("O01",{},precondition=check_renewal)
                waiting=cycle(study,team,config,3,invoke=repair,existing=True)
                self.assertEqual(waiting["reason"],"review-pending")
                self.assertEqual(steps[2:],["author"])
                self.assertEqual(cycle(study,team,config,3,invoke=self.fail,existing=True),waiting)
                # Actual exhaustion keeps the answers. A prediction from the previous
                # turn is no longer a reason to block the following opinions.
                from v1_editorial import volume
                current = study.state["editorial"]
                spent = sum(map(volume, study.state["turns"])) + sum(
                    volume(turn) for step in current["steps"] + current.get("retired", []) for turn in step["turns"])
                self.assertGreater(spent, 0)
                for limits,reason in ((dict(deadline=0,tokens=None),"time-limit"),(dict(deadline=None,tokens=spent),"token-limit")):
                    with patch.multiple(study,create=True,**limits):
                        self.assertEqual(cycle(study,team,config,5,invoke=self.fail,existing=True)["reason"],reason)
                again=cycle(study,team,config,5,invoke=repair,existing=True)
                self.assertEqual(again["reason"],"correction-required")
                self.assertEqual(sorted(steps[3:]),["reviewer","validator"])
                study.save(export=dict(status="exported"))
                with patch("v1_editorial.finish", side_effect=InterruptedError):
                    with self.assertRaises(InterruptedError):
                        cycle(study,team,config,8,invoke=repair,existing=True)
                study.state=json.loads(study.path.read_bytes())
                team["author"]("O01",{},precondition=check_renewal)
                application=study.state["editorial"]["application"]
                with patch.dict(application["params"],decisionId="different"):
                    with self.assertRaises(Problem):
                        team["author"]("O01",{},precondition=check_renewal)
                updated=cycle(study,team,config,8,invoke=self.fail,existing=True)
                self.assertNotIn("export",study.state)
                self.assertEqual(study.state["editorial"]["previousExport"]["status"],"exported")
                self.assertEqual((len(steps),steps[5],sorted(steps[6:])),(8,"author",["reviewer","validator"]))
                # Five readers, two works, one network read each.
                self.assertEqual(sorted(loads),["https://a.example.org/field?id=1","https://a.example.org/field?id=2"])
                self.assertIn("Relevé plus récent",str(study.state["openFacts"]))
                self.assertEqual(updated["article"],result["article"])
                self.assertEqual(updated["articleRevision"],2)
                self.assertEqual(cycle(study,team,config,4,invoke=self.fail,existing=True),updated)
                from v1_editorial import inspected
                opinion_step = study.state["editorial"]["steps"][-1]
                view = manuscript(study.state)
                self.assertTrue(inspected(opinion_step,view))
                event=opinion_step["agentActions"][0]
                seen=opinion_step["agentReads"][event["document"]]
                with patch.dict(seen,document="different"), patch.dict(event,sha256="different"):
                    self.assertTrue(inspected(opinion_step,view))
                    # Same numerical witnesses alone are never a text match.
                    with patch.dict(event["segments"], {k:digest("different words") for k in event["segments"]}):
                        self.assertFalse(inspected(opinion_step,view))
                    with patch.dict(seen,title="Different source"):
                        self.assertFalse(inspected(opinion_step,view))
                    with patch.dict(event["segments"],clear=True):
                        self.assertFalse(inspected(opinion_step,view))
                with patch.dict(opinion_step["agentReads"],clear=True):
                    self.assertFalse(inspected(opinion_step,view))
                with patch.dict(opinion_step["agentActions"][0],sha256="wrong"):
                    self.assertFalse(inspected(opinion_step,view))
                with patch.dict(study.state["editorial"]["steps"][-1],candidate="stale"):
                    with self.assertRaises(Problem):
                        approvals(study.state,manuscript(study.state))


if __name__=="__main__":
    unittest.main()

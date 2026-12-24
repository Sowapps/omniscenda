"""Isolated acquisition from live tool requests to application delivery. No network or provider."""
import json
from pathlib import Path
import runpy
import sys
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

    def test_isolated_rpc(self):
        desk = SimpleNamespace(dispatch=lambda tool,args: {"results":[]})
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
        for override in [dict(threadId="x"),dict(turnId="y"),dict(tool="shell"),
                         dict(namespace="other"),dict(arguments=dict(focus="changed"))]:
            with self.assertRaises(adapter._Unavailable):
                turn.research_call(call|override)
        server._message = lambda:dict(message,method="item/commandExecution/requestApproval")
        with self.assertRaises(adapter._Unavailable):
            server.read()

    def test_no_arbitrary_fetch_or_fabricated_reference(self):
        desk = research.ResearchDesk(SimpleNamespace(identity=dict(title="Sample"),save=lambda **kw:None))
        with patch.object(research,"load_host",side_effect=AssertionError):
            for bad in ("https://localhost/", "PMC3", "../", "file:///"):
                self.assertIn("error",desk.dispatch("os_read",dict(document=bad,focus="test")))
        part = dict(text="Sample",references=["PMC3-0"])
        with self.assertRaises(Problem):
            research.selected_documents(desk,dict(lead=part,sections=[dict(body=part)],unsafe=""))


class Agent(fixture["StudyFixture"]):
    def test_agent_to_publication(self):
        self.exercise(self.article["title"], self.article["id"], self.article["revision"])

    def test_failed_index_does_not_consume_author(self):
        scope = dict(title="Lac des essais", target=dict(id="new-lake", revision=0), limit=1)
        investigate.prepare(self.home, scope)
        team, config = investigate.authorize(self.home, scope)
        study = self.enterContext(Investigation(self.home, **scope))
        with patch.object(research.literature, "index_site", side_effect=research._Refusal("transport-timeout")) as get:
            with self.assertRaisesRegex(Problem, "before dispatch"):
                research.acquire(study,team,config,invoke=self.fail)
            self.assertEqual(get.call_count, 2)
        self.assertEqual(diagnose(study.state)["readiness"]["errors"], {"index/transport-timeout":2})
        self.assertEqual(study.remaining(), 1)
        self.assertNotIn("agentActions", study.state)
        with patch.object(research.literature, "index_site", side_effect=research._Refusal("robots-disallow")) as get:
            self.assertFalse(research.acquire(study,team,config,check=True)["ready"])
            self.assertEqual(get.call_count, 1)
        self.assertEqual(study.state["turns"], [])
        info = diagnose(study.state)
        self.assertEqual(info["probe"]["errors"], {"index/robots-disallow":1})
        self.assertEqual(info["readiness"]["errors"], {"index/transport-timeout":2})
        from v1_investigation import public_status
        self.assertIn("research-unavailable", public_status(study.state)["blockers"])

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
            with self.assertRaisesRegex(Problem, "before dispatch"):
                research.acquire(study,team,config,invoke=self.fail)
        self.assertEqual(study.remaining(), 1)
        self.assertEqual(diagnose(study.state)["readiness"]["errors"], {"document/article-license":4})
        self.assertNotIn("agentActions", study.state)

    def test_title_only_to_publication(self):
        self.exercise("Lac des essais", "new-lake", 0)

    def exercise(self, title, identifier, revision):
        scope=dict(title=title,target=dict(id=identifier,revision=revision),limit=1)
        investigate.prepare(self.home,scope)
        team, config = investigate.authorize(self.home,scope)
        study=self.enterContext(Investigation(self.home,**scope))
        def fake_index(*args):
            return json.dumps(dict(resultList=dict(result=[
                dict(pmcid=f"PMC{i}",isOpenAccess="Y",title=f"{title} - Survey {i}")
                for i in [3,4]]))).encode()
        def fake_load(args):
            url=args[1][0]
            key=research.literature.accession(url)
            return [dict(url=url,document=digest(url),license=["https://creativecommons.org/licenses/by/4.0/"],
                         title=f"Survey {key}",accessed="2026-01-01",bibliography=dict(pmc=key,doi=f"10.1111/{key}"),
                         paragraphs=[("Methods",f"{title} study of 3,500 samples for {key}."),
                                     ("Results",f"Results of the survey for {key}.")])],{},[]
        def invoke(prompt,schema,model,effort,seconds,*,research,usage,telemetry):
            data = json.loads(prompt)
            self.assertNotIn("notes",data)
            if revision == 0:
                self.assertEqual(set(data), {"task","title"})
                self.assertEqual(data["title"],title)
            adapter._request(prompt,schema,model,effort,seconds)
            self.assertFalse(research.listed)
            self.assertFalse(research.sent)
            self.assertEqual(len(research.documents),2)
            self.assertEqual(research.history,[])
            rows=research.dispatch("os_search",dict(focus="observation"))["results"]
            refs=[]
            for row in rows:
                reply=research.dispatch("os_read",dict(document=row["document"],focus="observation"))
                refs.extend(sorted(reply["passages"],reverse=True))
            usage.update(requests=1,total_tokens=200)
            result=dict(lead=dict(text="Une étude portant sur 3 500 échantillons.",references=refs[:2]),
                        sections=[dict(heading="Résultat observé",
                                       body=dict(text="Observation vérifiable et précise.",references=refs[2:]))],
                        limits=[],unsafe="")
            self.assertTrue(adapter._matches(result,schema))
            return result
        with patch.object(research.literature,"index_site",return_value=None), \
             patch.object(research.literature,"index_data",side_effect=fake_index), \
             patch.object(research,"load_host",side_effect=fake_load), \
             patch.object(adapter,"invoke",side_effect=AssertionError):
            self.assertEqual(research.acquire(study,team,config,preview=True)["remaining"],1)
            with patch("v1_study_campaign.publish",side_effect=InterruptedError):
                with self.assertRaises(InterruptedError):
                    research.acquire(study,team,config,invoke=invoke)
            with patch.dict(study.state["agentDocuments"][0]["passages"],{"PMC3-0":["Results","Changed"]}):
                with self.assertRaises(Problem):
                    research.verified(study)
            study.state = json.loads(study.path.read_bytes())
            self.assertTrue(research.verified(study))
            result=research.acquire(study,team,config,invoke=self.fail)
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
        self.assertEqual(summary["composition"]["audit"],"pending")
        self.assertEqual(summary["liveResearch"]["opened"],2)
        self.assertEqual(summary["questionsWithBasis"],2)
        self.assertEqual(info["observedSearches"],1)
        self.assertEqual(info["readiness"]["accessible"],2)
        self.assertEqual(summary["liveResearch"]["toolCalls"],3)
        self.assertEqual(info["documents"]["opened"],2)
        for k in ("out","receipts"):
            (self.temp/k).mkdir()
        self.assertEqual(deliver(self.home,result,"disposable",self.temp/"out",
                                 self.temp/"receipts")["status"],"exported")


if __name__=="__main__":
    unittest.main()

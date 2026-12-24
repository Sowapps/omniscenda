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
        title=self.article["title"]
        scope=dict(title=title,target=dict(id=self.article["id"],revision=self.article["revision"]),limit=1)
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
                         paragraphs=[("Results",f"{title} study of 3,500 samples for {key}.")])],{},[]
        def invoke(prompt,schema,model,effort,seconds,*,research,usage,telemetry):
            self.assertNotIn("notes",json.loads(prompt))
            adapter._request(prompt,schema,model,effort,seconds)
            rows=research.dispatch("os_search",dict(focus="observation"))["results"]
            refs=[]
            for row in rows:
                reply=research.dispatch("os_read",dict(document=row["document"],focus="observation"))
                refs.append(next(iter(reply["passages"])))
            usage.update(requests=1,total_tokens=200)
            result=dict(lead=dict(text="Une étude portant sur 3 500 échantillons.",references=refs[:1]),
                        sections=[dict(heading="Résultat observé",
                                       body=dict(text="Observation vérifiable et précise.",references=refs[1:]))],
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
            result=research.acquire(study,team,config,invoke=self.fail)
            self.assertEqual(result["status"],"published",result)
            self.assertEqual(research.acquire(study,team,config,invoke=self.fail),result)
        self.assertEqual(result["actual"],1)
        self.assertEqual(len(study.state["turns"]),1)
        info=diagnose(study.state)
        self.assertEqual(info["observedSearches"],1)
        self.assertEqual(info["documents"]["opened"],2)
        for k in ("out","receipts"):
            (self.temp/k).mkdir()
        self.assertEqual(deliver(self.home,result,"disposable",self.temp/"out",
                                 self.temp/"receipts")["status"],"exported")


if __name__=="__main__":
    unittest.main()

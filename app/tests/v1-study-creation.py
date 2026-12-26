"""Exercise the creation workflow independently of the enrichment suite."""
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

StudyFixture = runpy.run_path(str(Path(__file__).with_name("v1-study.py")))["StudyFixture"]
import investigate
from v1_core import Problem


class CreationStudy(StudyFixture):
    def setUp(self):
        super().setUp()
        self.scope = dict(title="Observatoire fictif de la vallée", target=dict(id="creation-test", revision=0), limit=8)

    def cli(self, action, *options, title=None, revision=0):
        args = ["investigate.py", action, "--home", str(self.home), "--id", self.scope["target"]["id"],
                "--revision", str(revision), "--title", title or self.scope["title"],
                "--budget", str(self.scope["limit"]), *options]
        with patch.object(sys, "argv", args), redirect_stdout(StringIO()) as output:
            investigate.main()
        return json.loads(output.getvalue())

    def handoff_options(self):
        for name in ("out", "receipts"):
            (self.temp / name).mkdir()
        return ("--source", "disposable", "--outbox", str(self.temp / "out"),
                "--receipts", str(self.temp / "receipts"))

    def test_incident_replay_and_independent_delivery(self):
        from v1_study_incidents import monitor, pending, acknowledge
        self.cli("prepare")
        for _ in range(2):
            with self.assertRaises(RuntimeError), monitor(self.home, "run"):
                raise RuntimeError("untrusted exception text")
        with patch("v1_study_incidents.report",side_effect=OSError):
            with self.assertRaisesRegex(RuntimeError, "original") as caught, monitor(self.home, "run"):
                raise RuntimeError("original")
            self.assertIn("storage unavailable",caught.exception.__notes__[0])
        first, = pending(self.home, "supervisor")
        self.assertNotIn("untrusted", str(first))
        acknowledge(self.home, "supervisor", first["id"])
        acknowledge(self.home, "supervisor", first["id"])
        self.assertEqual(pending(self.home, "supervisor"), [])
        self.assertEqual(pending(self.home, "operator"), [first])
        with monitor(self.home, "run"):
            pass
        delayed, = pending(self.home, "operator")
        self.assertTrue(delayed["resolved"])
        self.assertEqual(delayed["id"], first["id"])
        acknowledge(self.home, "operator", first["id"])
        self.assertFalse(pending(self.home, "operator"))
        with monitor(self.home, "run") as result:
            result["reason"] = "incomplete-inspection"
        for recipient in ("supervisor", "operator"):
            event, = pending(self.home, recipient)
            self.assertNotEqual(event["id"], first["id"])

    def test_single_request_run(self):
        import v1_rules
        # A ledger opened before the numbered rules goes on with its two opinions.
        self.enterContext(patch.object(v1_rules, "opening", return_value=None))
        from v1_investigation import read_private, study_path
        self.scope["limit"] = 1
        self.assertEqual(self.cli("prepare")["calls"],0)

        def fetch(item, *, public):
            host, (url,), _ = item
            self.assertTrue(public)
            return [dict(url=url,document=sha256(url.encode()).hexdigest(),title=host,accessed="2026-01-01",
                         paragraphs=[("Intro","Original field observations.")])],{},[]

        def author(prompt,schema,model,effort,seconds,*,research,usage,telemetry,quota):
            data,end=json.JSONDecoder().raw_decode(prompt)
            if "article" in data:
                usage.update(requests=1,total_tokens=200)
                if research.study.state["role"]=="author":
                    self.assertTrue(data["findings"])
                    self.assertEqual(data["checklist"],["Préciser la position."])
                    if research.study.parent.state["editorial"].get("retired", [])[-1]["role"]=="author":
                        self.assertIn("technicalRejection",data)
                    revised=dict(lead=[data["article"]["lead"]],sections=[],removed=[],sources=[],limits=[],deferred=[],unsafe="")
                    extra=research.dispatch("os_read",dict(focus="land",document="https://new.example.org/"))
                    revised["lead"][0]["references"].append(next(iter(extra["passages"])))
                    revised["sources"].append(dict(source=extra["source"],role="primary",
                                                   assessment="Additional observations."))
                    revised["lead"][0]["text"]="Un observatoire au fond de la vallée."
                    return revised
                self.assertIn("Original field observations.",prompt[end:])
                revise=(research.study.state["role"]=="validator" and
                        data["article"]["lead"]["text"]=="Un observatoire de vallée.")
                return dict(decision="revise" if revise else "approve",
                            parts=dict(lead="Position vérifiée.",section1="Vérifié."),
                            sources={k:"Données." for k in data["sources"]},coverage="Contrôlé.",followup=[],
                            corrections=["Préciser la position."] if revise else [],limits=[])
            self.assertEqual(set(data), {"task","title","rules"})
            reads = [research.dispatch("os_read",dict(focus="land",document="https://"+h+".example.org/"))
                     for h in ("first","second")]
            refs = [next(iter(row["passages"])) for row in reads]
            usage.update(requests=1,total_tokens=200)
            return dict(lead=dict(text="Un observatoire de vallée.",references=refs),
                        sections=[dict(heading="Milieu naturel",
                                       body=dict(text="Observations locales.",references=refs))],
                        sources=[dict(source=row["source"],role="primary",assessment="Observations de terrain.")
                                 for row in reads],limits=[],unsafe="")

        with patch("v1_agent_research.load_host",side_effect=fetch), \
             patch("v1_scholar.index_site",side_effect=AssertionError), \
             patch("model_adapter.invoke",side_effect=author) as invoke:
            draft = self.cli("run")
            self.assertEqual(draft["phase"],"review")
            self.assertEqual(draft["editorial"]["calls"],0)
            # Exercise the actual dispatch hook against a disposable server boundary.
            import model_adapter
            from types import SimpleNamespace
            path = study_path(self.home, "general", self.scope["target"])
            def broken(prompt, schema, model, effort, seconds, *, research, **kwargs):
                def refused(method, params, notify):
                    self.assertEqual(method,"turn/start")
                    role=research.study.state["role"]
                    self.assertTrue([s for s in read_private(path)["editorial"]["steps"] if s["role"]==role][-1]["sent"])
                    raise InterruptedError
                model_adapter._Turn("fixture",research=research).run(
                    SimpleNamespace(request=refused),prompt,schema,effort)
            waiting = self.cli("run","--editorial-budget","1")
            self.assertEqual((waiting["editorial"]["reason"],waiting["editorial"]["calls"]),("review-pending",0))
            with patch("model_adapter.invoke",side_effect=InterruptedError):
                with self.assertRaises(InterruptedError):
                    self.cli("run","--editorial-budget","2")
            self.assertEqual(self.cli("status")["editorial"]["calls"],0)
            # Both opinions are sent together. Both losses are kept, and replaced only on demand.
            with patch("model_adapter.invoke",side_effect=broken):
                with self.assertRaises(InterruptedError):
                    self.cli("run","--editorial-budget","2")
            failed = self.cli("status")["editorial"]
            self.assertEqual(failed["calls"],2)
            with self.assertRaises(Problem):
                self.cli("run","--editorial-budget","4")
            held = self.cli("run","--editorial-budget","4","--replace-attempt","any")
            self.assertEqual([a["disposition"] for a in held["editorial"]["attempts"]],
                             ["unsent"]*2+["replaced"]*2+["current"]*2)
            self.assertEqual([o["role"] for o in held["editorial"]["opinions"]],["reviewer","validator"])
            self.assertEqual(held["editorial"]["reason"],"correction-required")
            self.assertNotIn("outcome",held)
            with self.assertRaises(Problem):
                self.cli("run","--editorial-budget","1")
            def invalid(*args, **kwargs):
                response=author(*args,**kwargs)
                response["removed"]=["Section absente"]
                return response
            with patch("model_adapter.invoke",side_effect=invalid):
                invalidated = self.cli("run","--editorial-budget","5")
            self.assertEqual(invalidated["editorial"]["reason"],"correction-required")
            self.assertNotIn("outcome",invalidated)
            self.assertEqual(invalidated["editorial"]["calls"],5)
            self.assertEqual(self.cli("run","--editorial-budget","5"),invalidated)
            # A settled invalid answer returns automatically. An interrupted send never does.
            with patch("model_adapter.invoke",side_effect=broken):
                with self.assertRaises(InterruptedError):
                    self.cli("run","--editorial-budget","8")
            interrupted = self.cli("status")["editorial"]
            self.assertEqual(interrupted["calls"],6)
            with self.assertRaises(Problem):
                self.cli("run","--editorial-budget","8")
            def blank(desk, documents, **_):
                """OS supplies the text without any recorded reading."""
                desk.supplement = "\n[Original field observations.]"
            from v1_agent_research import ResearchDesk
            real = ResearchDesk.assign
            def skip(desk, documents, **options):
                return (real if desk.study.state["role"]=="author" else blank)(desk, documents, **options)
            with patch.object(ResearchDesk,"assign",skip):
                incomplete = self.cli("run","--editorial-budget","9","--replace-attempt",
                                      interrupted["attempt"])
            self.assertEqual(incomplete["editorial"]["reason"],"incomplete-inspection")
            self.assertNotIn("outcome",incomplete)
            result = self.cli("run","--editorial-budget","11","--replace-attempt","any")
            self.assertEqual(result["editorial"]["calls"],11)
            self.assertEqual(result["editorial"]["roles"],["reviewer","validator","author","reviewer","validator"])
            self.assertEqual((result["phase"],result["calls"]), ("published",1))
            self.assertEqual(self.cli("run"),result)
            self.assertEqual(self.cli("agent"),result)
            with self.assertRaises(Problem):
                self.cli("run", title="Different commission")
            self.assertEqual(invoke.call_count,8)
        data = read_private(study_path(self.home, "general", self.scope["target"]))
        self.assertEqual(len(data["agentDocuments"]),2)
        self.assertEqual(len(data["evidence"]),3)
        self.assertEqual(self.cli("handoff", *self.handoff_options())["phase"],"published")

    def test_creation_through_cli_and_handoff(self):
        from v1_investigation import read_private, study_path
        from v1_public import snapshot

        self.assertEqual(self.cli("prepare")["calls"], 0)
        team, _ = investigate.authorize(self.home, self.scope)
        with self.offline_research(), patch("v1_study_campaign.incumbent", side_effect=AssertionError):
            status = self.cli("run")
        self.assertEqual((status["mode"], status["phase"], status["calls"]), ("creation", "published", 8), status)
        self.assertEqual((status["pending"], status["questions"], status["sources"], status["origins"]), (0, 1, 2, 2))
        self.assertEqual(self.cli("status"), status)
        state = read_private(study_path(self.home, "general", self.scope["target"]))
        self.assertNotIn("authorizedOriginal", state)
        plan = team["author"]("A03", dict(id=state["plan"]["id"]))
        self.assertNotIn("enrich", plan["plan"])
        self.assertEqual(plan["research"], {key: value for key, value in status.items() if key != "outcome"})
        self.assertEqual(self.cli("metrics")["totals"]["requests"], dict(observed=8, missing=0))

        outcome = status["outcome"]
        article = outcome["article"]
        self.assertNotEqual(article, self.scope["target"]["id"])
        self.assertEqual(outcome["articleRevision"], 1)
        projection = snapshot(self.home)
        current = projection["catalog"][article]
        self.assertEqual(current["title"], self.scope["title"])
        self.assertEqual(current["lead"], "Cet observatoire fictif sert de cas de vérification.")
        self.assertIn("Objet du test", [section["heading"] for section in current["sections"]])
        self.assertEqual(len(current["sources"]), 2)
        self.assertEqual(projection["catalogVersions"][article], [])
        decision = team["author"]("D09", dict(id=outcome["decisionId"]))
        self.assertEqual(decision["article"], dict(id=article, revision=1))
        self.assertTrue(decision["producedCurrentArticle"])
        with self.assertRaisesRegex(Problem, "existing title"):
            self.cli("run")
        self.assertEqual(self.cli("status"), status)

        options = self.handoff_options()
        self.assertEqual(self.cli("handoff", *options), dict(status, handoff="exported"))
        out = (self.temp / "out" / (article + ".json")).read_bytes()
        receipt = json.loads((self.temp / "receipts" / (article + ".json")).read_text())
        self.assertEqual(receipt["sha256"], sha256(out).hexdigest())
        handoff = json.loads(out)
        self.assertEqual(handoff["projection"]["catalog"], {article: current})
        self.assertEqual(handoff["events"][0]["decisionId"], outcome["decisionId"])
        self.assertEqual(handoff["decisions"][outcome["decisionId"]]["article"], dict(id=article, revision=1))
        with self.assertRaisesRegex(Problem, "repeated transfer"):
            self.cli("handoff", *options)

    def test_creation_collision_prevents_dispatch(self):
        title = "  " + self.article["title"].upper() + "  "
        with patch("model_adapter.invoke", side_effect=AssertionError) as provider, \
                self.assertRaisesRegex(Problem, "existing title") as refusal:
            self.cli("prepare", title=title)
        self.assertEqual(refusal.exception.status, 409)
        provider.assert_not_called()
        self.assertFalse((self.home / "research").exists())

    def test_creation_rejects_invalid_revision_and_original_permission(self):
        with self.assertRaisesRegex(Problem, "Invalid commission"):
            self.cli("prepare", revision=-1)
        with self.assertRaisesRegex(Problem, "has no original edition"):
            self.cli("prepare", "--review-original")
        self.assertFalse(self.home.exists())

    def test_creation_refusal_prevents_article_and_handoff(self):
        from v1_public import snapshot

        def refuse(prompt, *args, **kwargs):
            result = self.provider(prompt, *args, **kwargs)
            if json.loads(prompt).get("role") == "validator":
                result["articleReview"]["sufficient"] = False
            return result

        self.cli("prepare")
        with self.offline_research(refuse):
            status = self.cli("run")
        self.assertEqual((status["phase"], status["calls"]), ("held", 8), status)
        self.assertNotIn("outcome", status)
        self.assertEqual(snapshot(self.home)["localArticleIds"], [])
        options = self.handoff_options()
        with self.assertRaisesRegex(Problem, "Unconfirmed"):
            self.cli("handoff", *options)
        self.assertEqual(list((self.temp / "out").iterdir()), [])

    def test_creation_collision_after_review_prevents_publication(self):
        from v1_public import snapshot
        from v1_requests import articles

        collision = False

        def reader(ctx, locale):
            rows = articles(ctx, locale)
            return [*rows, dict(self.article, title=self.scope["title"].upper())] if collision else rows

        def validate(prompt, *args, **kwargs):
            nonlocal collision
            result = self.provider(prompt, *args, **kwargs)
            if json.loads(prompt).get("role") == "validator":
                collision = True
            return result

        self.cli("prepare")
        with self.offline_research(validate), patch("v1_requests.articles", side_effect=reader):
            status = self.cli("run")
        self.assertTrue(collision)
        self.assertEqual((status["phase"], status["calls"]), ("reconcile", 8), status)
        self.assertNotIn("outcome", status)
        self.assertEqual(snapshot(self.home)["localArticleIds"], [])


if __name__ == "__main__":
    unittest.main()

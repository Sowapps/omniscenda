"""Reproduce blocked acquisition boundaries without user files or live dispatch."""
import json
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import discovery
from v1_core import Problem
from v1_investigation import Investigation, public_status, live_status, private_json
from v1_library import load_host, repair_selection
from v1_research import prospect, correction_requests, REASSESS
from v1_study_diagnostics import diagnose

Response = runpy.run_path(str(Path(__file__).with_name("v1-report-pdf.py")))["Response"]
ROOT = "https://agency.org/"


class Diagnostic(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.study = self.enterContext(Investigation(self.home, target=dict(id="example", revision=0),
                                                    title="Sample", limit=8))
        self.study.save(phase="held", pending=[dict(leads=[], questions=["Private question"])],
                        questions=["A?"], essential=["A?"], completed=1, assessment={"questions": []})
        private_json(self.home/"commission.json", dict(commission=self.study.identity))

    def test_queue_does_not_infer_a_cause_from_a_counter(self):
        import acquisition_report as queue
        from v1_study_diagnostics import failure
        early = dict(id="old", title="A", status="refused", started=1, updated=5)
        rows = [early, dict(early, id="new", status="delivered", started=6, updated=10),
                dict(early, title="B", id="deadline", reason="time limit reached"),
                dict(early, title="C", id="tokens", reason="token limit reached"),
                dict(early, title="D", id="unknown", reason="a private detail"),
                dict(early, title="E", id="tools", status="interrupted",
                     reason="the first draft was interrupted (codex_search_limit). Inspect the receipt before resuming")]
        self.assertEqual(failure(RuntimeError("Provider unavailable (codex_search_limit).")), "codex_search_limit")
        def observe(place, row):
            return dict(attempts=[dict(actions=20, opened=5, failure="codex_search_limit")])
        for key, explanation in (("token-limit", "token limit reached before title selection"),
                                 ("time-limit", "time limit reached during the illustration review")):
            self.assertEqual(queue.explain(dict(early, reason=explanation), {}, 11)["cause"], key)
        with patch.object(queue, "observation", side_effect=observe), patch("model_adapter.invoke") as dispatch:
            data = dict(items=rows, service=dict(running=True))
            for _ in range(2):
                result = queue.report(None, data, now=11)
                self.assertEqual({r["id"]:r["cause"] for r in result["rows"]},
                                 dict(deadline="time-limit", tokens="token-limit", tools="codex_search_limit", unknown="unclassified"))
                self.assertNotIn("private detail", json.dumps(result))
                self.assertEqual(queue.report(None, data, ["A"])["rows"][0]["id"], "new")
            dispatch.assert_not_called()

    def test_an_earlier_study_is_context_and_never_the_queue_failure(self):
        import acquisition_report as queue
        place = self.home / "service"
        subject = queue.title_id("Example")
        folder = place / "studies" / subject
        folder.mkdir(parents=True)
        home = place / "revise-example-r0-1"
        home.mkdir(mode=0o700)
        path = queue.study_path(home, "general", dict(id=subject, revision=0))
        path.parent.mkdir(parents=True)
        private_json(folder / "state.json", dict(homes=[str(home)]))
        private_json(path, dict(self.study.state, phase="held", turns=[
            dict(status="failed", stage="study-write", role="author", failure="codex_timeout", started=1, usage={})]))
        row = dict(id="retry", title="Example", status="queued", at=32, reason="connection lost")
        data = dict(items=[row], service=dict(running=True))
        result = queue.report(place, data)["rows"][0]
        self.assertEqual((result["cause"], result["receiptScope"]), ("unclassified", "subject-history"))
        self.assertEqual(result["attempts"][0]["failure"], "codex_timeout")
        self.assertEqual(result["next"], "wait-for-scheduled-retry")

    def test_a_published_synonym_does_not_need_another_acquisition(self):
        from acquisition_report import explain
        from v1_titles import already, readable, view
        row = dict(id="old", title="A", status="refused", reason=readable(already("Géothermie")))
        result = explain(row, {}, 0)
        self.assertEqual((result["cause"], result["existing"], result["next"]),
                         ("already-published", "Géothermie", "read-existing-knowledge"))
        masked = explain(dict(row, reason=readable(already("TCP/IP/OSI"))), {}, 0)
        self.assertIsNone(masked["existing"])
        self.assertEqual(masked["next"], "check-catalogue")
        self.assertEqual(already("Et après…"), readable(already("Et après…")))
        moved = view(dict(row, title="Chaleur", move=dict(title="Énergie : géothermie"),
                          status="queued", reason="géothermie: " + row["reason"]))
        self.assertNotIn("move", moved)
        self.assertEqual(explain(moved, {}, 0)["existing"], "Géothermie")
        tail = "a" * 140 + " /a/b"
        clipped = view(dict(row, title="Chaleur", move=dict(title="Énergie : " + tail),
                            status="queued", reason=readable(tail + ": " + already("b" * 170))))
        result = explain(clipped, {}, 0)
        self.assertEqual((result["cause"], result["existing"], result["next"]),
                         ("possible-duplicate", None, "check-catalogue"))
        self.assertIsNone(explain(dict(row, reason=row["reason"] + " more"), {}, 0)["existing"])
        self.assertIsNone(explain(dict(row, status="delivered"), {}, 0)["existing"])

    def test_discovery_guide_never_kills_a_draft_check(self):
        from model_adapter import _Turn
        from types import SimpleNamespace
        calls = []
        desk = SimpleNamespace(specs=[dict(name=n) for n in ("os_read", "os_check")],
                               dispatch=lambda name, args: calls.append(name) or dict(ok=True))
        turn = _Turn("thread", research=desk)
        for i in range(22):
            params = dict(threadId="thread", turnId="turn", tool="os_read" if i < 21 else "os_check",
                          arguments={}, callId=str(i))
            self.assertTrue(turn.research_call(params)["success"])
        self.assertTrue(turn.research_call(params)["success"])
        self.assertEqual(calls, ["os_read"]*21 + ["os_check"])

    def test_read_only_offline_and_no_false_completion(self):
        study = self.study
        url = ROOT+"private/path"
        event = dict(status="completed", action="publisherRead", urls=[url])
        coverage = [dict(question="A?", status="essential", reason="Private objection")]
        def opinion(role, revision):
            return dict(status="done", role=role, stage=f"editorial-{role}-{revision}",
                        reply=dict(coverage=coverage))
        study.save(consultations=[dict(host="agency.org", errors={"http-404": 1}, pages=[dict(url=url)])],
                   turns=[dict(stage="study-blind", status="failed", events=[event]),
                          dict(stage="study-map", status="done", events=[event], transport="collector"),
                          opinion("author",1), opinion("reviewer",1), opinion("author",2)])
        before = study.path.read_bytes()
        result = live_status(self.home, study.identity, diagnose=True)
        self.assertEqual(study.path.read_bytes(), before)
        self.assertNotIn("private", json.dumps(result).lower())
        self.assertEqual(result["observedSearches"], 0)
        self.assertEqual(result["client"]["failed"], 1)
        self.assertEqual(result["documents"], dict(opened=1, supplied=1, retained=0))
        self.assertEqual(result["hosts"]["agency.org"]["legacyBatches"], 1)
        self.assertEqual(result["revisions"], [dict(requested=1, writerResponse=dict(essential=1))])
        self.assertEqual(result["coverage"], dict(required=1, author=0, reviewer=None,
                                                   validator=None, published=False))
        self.assertEqual(public_status(study.state)["questionsWithBasis"], 1)
        with self.assertRaises(Problem):
            live_status(self.home, dict(study.identity, title="Other"), diagnose=True)

    def test_search_is_scoped_and_uses_only_observed_admissible_urls(self):
        def answer(prompt, schema, model, effort, seconds, *, web, usage, searches, **options):
            self.assertTrue(web)
            self.assertNotIn("Private", prompt)
            usage.update(requests=1)
            searches.append(dict(action="search", status="completed", queries=["Sample"],
                                 urls=[ROOT+"sample", ROOT, "https://other.org/unknown", ROOT+"q?data=1"]))
            searches.append(dict(action="openPage", status="started", urls=[ROOT+"unfinished"]))
            return dict(signal="none")
        with patch("v1_research.seeds",return_value=dict(publishers=["agency.org"])), \
                patch("model_adapter.invoke", side_effect=answer) as send, \
                patch("v1_library.research_pages", return_value=[dict(url=ROOT+"sample")]) as collect:
            result = prospect(self.study)
            collect.assert_called_once_with(self.study, [ROOT+"sample"])
            self.assertEqual(result["newDocuments"], 1)
            self.assertEqual(prospect(self.study), result)
            send.assert_called_once()
            self.assertEqual(diagnose(self.study.state)["observedSearches"], 1)
            self.assertNotIn("notes", self.study.state)

    def test_no_search_receipt_no_leads(self):
        def answer(*args, usage, **kwargs):
            usage.update(requests=1)
            return dict(signal="none")
        with patch("model_adapter.invoke", side_effect=answer) as send:
            for _ in range(2):
                with self.assertRaisesRegex(Problem, "No observed search"):
                    prospect(self.study)
            send.assert_called_once()

    def test_no_redispatch_on_transport_failure(self):
        with patch("model_adapter.invoke", side_effect=RuntimeError("test")) as send:
            with self.assertRaises(RuntimeError):
                prospect(self.study)
            with self.assertRaisesRegex(Problem, "previous search failure"):
                prospect(self.study)
            send.assert_called_once()

    def test_known_failure_and_unknown_details(self):
        from v1_study_diagnostics import failure
        self.assertEqual(failure(RuntimeError("private")), "unclassified")
        with patch("model_adapter.invoke", side_effect=RuntimeError(
                "Provider unavailable (codex_live_search_missing).")), self.assertRaises(RuntimeError):
            prospect(self.study)
        self.assertEqual(diagnose(self.study.state)["failures"], {"codex_live_search_missing": 1})

    def test_staged_verification_requires_a_closed_round(self):
        from v1_research import consolidate
        study = self.study
        study.save(turns=[dict(stage="study-"+str(i),status="done") for i in range(6)])
        with patch("v1_library.repair_pages") as collect:
            with self.assertRaises(Problem):
                consolidate(study, evidence_only=True)
            study.save(blocked="further-research", rounds=[dict(notes=[])], editorialNeeds={"gaps":["A?"]})
            with self.assertRaises(Problem):
                consolidate(study)
            collect.assert_not_called()
            collect.return_value = ([], [])
            self.assertFalse(consolidate(study, evidence_only=True))
            self.assertEqual(study.remaining(), 2)

    def test_staged_correction_can_resume_without_repeating_assessment(self):
        self.verify_objection(staged=True)

    def test_reassess_objection_with_new_basis_without_approval(self):
        self.verify_objection(staged=False)

    def verify_objection(self, staged):
        from v1_research import assess
        study = self.study
        old = dict(passage="passage: Existing fact", url=ROOT)
        notes = [dict(passage=text, url=url, title="Title", origin=url, lens="primary", edition="v1")
                 for text, url in [("Existing fact", ROOT), ("New observation", "https://second.org/fact")]]
        study.save(blind={}, discovery={}, outline={}, notes=[old], rounds=[dict(notes=[old])],
                   priorAssessments=[dict(questions=[dict(question="A?", essential=False,
                                                          basis=["test-obsolete-id"])])],
                   editorialNeeds=dict(findings=[dict(role="validator", question="A?", reason="Uncertain",
                                                      claimIds=["test-obsolete-id"])]),
                   consolidated=dict(notes=notes, excluded=[], omissions=[], conflicts=[]))
        sources = [dict(index=i, retain=True, sameSubject=True, currentForUse=True, reliableForUse=True,
                        permitted=True, safe=True, primaryForUse=True, circular=False, independentOrigin=n["url"],
                        assessment="Reviewed") for i, n in enumerate(notes)]
        reply = dict(reviewScope="writing-evidence", sources=sources, signal="none", repairs=[],
                     questions=[dict(question="A?", essential=True, basis=[1], reason="Uncertainty recorded",
                                     resolution="documented-limit")],
                     draftingDecision="approve", draftingReason="For writing only")
        if staged:
            study.state["consolidated"]["batch"] = "case-one"
            study.save(evidenceStep="case-one")
        def verify(worker, stage, role, data, schema, **options):
            self.assertIs(schema, REASSESS)
            self.assertEqual(role, "validator")
            self.assertEqual(data["changedNoteIndices"], [1])
            self.assertEqual(data["priorEssential"], [False])
            self.assertNotIn("test-obsolete-id", json.dumps(data))
            prior = [dict(stage="study-old", status="done") for i in range(7)] if staged else []
            worker.save(turns=prior+[dict(stage=stage, role=role, status="done", attempt="new", reply=reply)])
            return reply, []
        with patch("v1_library.recheck", return_value=None), patch("v1_research.consult", side_effect=verify):
            self.assertEqual(assess(study), not staged)
        if staged:
            from v1_research import settle
            self.assertFalse(settle(study))
            self.assertIn("capacity", public_status(study.state)["blockers"])
            study.authorize = lambda: None
            study.amend("more", 11)
            self.assertIn("resume-review", public_status(study.state)["blockers"])
            self.assertTrue(settle(study))
            self.assertTrue(settle(study))
            self.assertEqual(study.remaining(), 3)
        result = diagnose(study.state)
        self.assertFalse(result["coverage"]["published"])
        self.assertEqual(result["questions"][0]["resolution"], "documented-limit")
        self.assertEqual(result["questions"][0]["changedBasis"], 1)
        study.save(assessedNotes=notes[:1])
        self.assertIsNone(diagnose(study.state)["questions"][0]["changedBasis"])
        sources[1]["permitted"] = False
        self.assertEqual(public_status(study.state)["questionsWithBasis"], 0)

    def test_scope_transition_requires_same_question(self):
        old = [dict(question=q, essential=v) for q,v in [("A?",False),("B?",True),("C?",True)]]
        current = [dict(question=q, essential=v, basis=[]) for q,v in [
            ("B?",False), ("A?",True), ("C revised?",True), ("C?",True)]]
        self.study.save(priorAssessments=[dict(questions=old)], assessment=dict(questions=current))
        rows = diagnose(self.study.state)["questions"]
        self.assertEqual([r["previousEssential"] for r in rows], [True, False, None, True])
        self.assertEqual([r["scopeChanged"] for r in rows], [True, True, None, False])
        self.assertFalse(diagnose(self.study.state)["coverage"]["published"])

    def test_preserve_editorial_budget(self):
        self.study.save(turns=[dict(stage="study-"+str(i),status="done") for i in range(3)])
        with patch("model_adapter.invoke") as send, self.assertRaises(Problem):
            prospect(self.study)
        send.assert_not_called()

    def test_check_consumes_only_one_stranded_slot_without_retry(self):
        def answer(*args, usage, searches, **kwargs):
            usage.update(requests=1)
            searches.append(dict(action="search", status="completed", queries=["Sample"], urls=[]))
            return dict(signal="none")
        turns = [dict(stage="study-"+str(i), status="done") for i in range(3)]
        self.study.save(turns=turns, blocked="further-research", rounds=[dict(notes=[])])
        with patch("model_adapter.invoke", side_effect=answer) as send:
            with self.assertRaises(Problem):
                prospect(self.study, check=True)
            send.assert_not_called()
            self.study.save(turns=turns+[dict(stage="study-old", status="done")])
            with self.assertRaises(Problem):
                prospect(self.study)
            saved = prospect(self.study, check=True)
            self.assertEqual(prospect(self.study, check=True), saved)
            self.assertEqual(prospect(self.study), saved)
            self.assertEqual(self.study.remaining(), 3)
            send.assert_called_once()

    def test_separate_sitemap_and_page_failure(self):
        with patch.object(discovery, "HTTPSConnection") as https:
            https.return_value.getresponse.side_effect = [
                Response(b"User-agent: *", "text/plain"),
                Response(b'<html><body><a href="/reference">Guidelines</a></body></html>', "text/html"),
                Response(b"", "text/xml", status=404),
                Response(b'<a href="/sample">Sample data</a>', "text/html"),
                Response(b'<p>Sample text for a sufficiently long public and visible paragraph.</p>', "text/html")]
            pages, errors, checks = load_host(("agency.org", [ROOT], "Sample"))
        self.assertEqual(errors, {"http-404":1})
        self.assertEqual([p["url"] for p in pages], [ROOT+"sample"])
        self.assertEqual([a["result"] for a in checks if a["step"]=="sitemap"], ["http-404"])
        self.assertEqual(checks[-1]["step"], "document")
        self.assertEqual(checks[-1]["result"], "received")

    def test_normalized_root_is_fetched_once_across_repair_steps(self):
        from v1_library import research_pages
        with patch("v1_library.load_host", return_value=([], {"http-404": 1}, [])) as fetch, \
                patch("v1_library.starters",return_value=[ROOT]), \
                patch("v1_library.region", return_value={}), \
                patch("v1_library.seeds",return_value={"publishers":["agency.org"]}):
            research_pages(self.study, [ROOT.rstrip("/")])
            research_pages(self.study, [ROOT.rstrip("/")])
            fetch.assert_called_once()

    def test_fresh_referral_after_full_archive_batch(self):
        from v1_library import repair_pages
        study = self.study
        old = [ROOT + str(i) for i in range(6)]
        study.save(assessedNotes=[dict(url=u) for u in old],
                   pending=[dict(leads=["See " + ROOT + "new", ROOT+"new", ROOT+"tried",
                                        "https://other.org/private"])],
                   consultations=[dict(host="agency.org", requests=[ROOT+"tried"], pages=[])])
        calls = []
        def read(item):
            calls.append(item[1])
            return [], {}, []
        with patch("v1_library.load_host", side_effect=read), patch("v1_library.starters",return_value=[]), \
                patch("v1_library.region", return_value={}), \
                patch("v1_library.seeds",return_value={"publishers":["agency.org"]}):
            repair_pages(study)
        self.assertEqual(calls, [old[:4], [*old[4:], ROOT+"new"]])

    def test_single_generic_term_cannot_displace_a_specific_reference(self):
        from v1_library import Focus
        study = self.study
        study.identity["title"] = "Lac Exemple"
        study.save(questions=["Analyse des niveaux de référence", "Comparaison des périodes"],
                   editorialNeeds=dict(findings=[dict(question="Analyse des niveaux de référence",
                                                        reason="Bulletins hydrologiques originaux")]))
        focus = Focus(study)
        self.assertEqual(focus.rank({"lake", "menu"}), 0)
        self.assertEqual(focus.matches({"comparaison", "periode"}), [])
        self.assertTrue(focus.subject({"lake", "exemple"}))
        self.assertEqual(focus.matches({"bulletin", "hydrologique"}), [0])

    def test_forecast_matches_new_passages_only(self):
        from v1_library import index, digest
        study = self.study
        study.identity["title"] = "Lac Exemple"
        question = "Dates des périodes glaciaires"
        old = ("1", "Lake Exemple glaciaires périodes")
        note = dict(url=ROOT, segments=[0], segmentDigests=[digest(list(old))])
        event = dict(segments={"0":digest(list(old))}, urls=[ROOT])
        study.save(turns=[dict(events=[event])], questions=[question], assessedNotes=[note],
                   pending=[dict(questions=[question])], editorialNeeds=dict(findings=[
                     dict(question=question, reason="Chronologie des périodes glaciaires")]))
        page = dict(url=ROOT, title="Lake Exemple", rows=0, links={},
                    paragraphs=[old, ("2", "Chronologie des périodes glaciaires du lac Exemple")])
        other = dict(page,url=ROOT+"noise",title="Menu",paragraphs=[("1","Lake navigation menu")])
        with patch("v1_library.repair_pages", return_value=([],[page, other])):
            result = index(study)
        self.assertEqual(result["newTopicalDocuments"], 1)
        self.assertEqual(result["candidateMatches"], [dict(question=0, address=digest(ROOT),count=1)])
        self.assertNotIn("glaciaires",json.dumps(result))
        material,_ = repair_selection(study,[page,other])
        self.assertEqual(material[0]["candidateSegments"], {"0":[1]})
        self.assertIn((0,*old),material[0]["passages"])

    def test_no_url_order_bias_or_already_seen_priority(self):
        from v1_library import repair_pages
        study = self.study
        urls = [ROOT+k for k in ("z","a","b")]
        titles = ["Sample", "Menu", "Sample"]
        pages = [dict(url=u,title=t) for u,t in zip(urls,titles)]
        study.save(consultations=[dict(pages=pages)], linked=dict.fromkeys(urls, "digest"),
                   turns=[dict(events=[dict(urls=[urls[0]])])])
        with patch("v1_library.research_pages") as search:
            repair_pages(study)
        self.assertEqual(search.call_args.args[1], [urls[2],urls[1],urls[0]])

    def test_forecast_does_not_demote_its_own_links(self):
        from v1_library import next_links
        study = self.study
        old, fresh, other = (ROOT + str(i) for i in range(3))
        study.save(consultations=[dict(requests=[old])])
        ordered = [old, fresh, other]
        self.assertEqual(next_links(study,ordered), [fresh, other, old])
        study.save(consultations=study.state["consultations"]+[dict(requests=[fresh])])
        self.assertEqual(next_links(study,ordered), [fresh, other, old])
        study.save(pending=[dict(questions=["Other?"],leads=[])])
        self.assertEqual(next_links(study,ordered), [other, old, fresh])

    def test_only_approved_existing_title_reaches_unrouted_literature_search(self):
        from v1_library import research_pages
        study = self.study
        study.identity["title"] = "Lac Exemple"
        study.save(editorialNeeds={"gaps":["private objection"]})
        with patch("v1_scholar.distribution",return_value=[]) as search, \
                patch("v1_library.starters",return_value=[]), patch("v1_library.region", return_value={}):
            research_pages(study)
            search.assert_not_called()
            study.identity["target"]["revision"] = 1
            research_pages(study)
            search.assert_not_called()
            study.save(authorizedOriginal="existing")
            research_pages(study)
            self.assertEqual(search.call_count,2)
            for call in search.call_args_list:
                self.assertEqual(call.args[1], {"english":"Lake Exemple"})
            self.assertNotIn("brief", study.state)

    def test_named_document_prioritizes_local_links_without_inventing_coverage(self):
        from v1_library import reference_candidates, Focus, _terms
        study = self.study
        study.save(assessment=dict(repairs=[dict(questions=["Original Coastal Atlas"],
                                                 leads=["Find Glacier Survey", ROOT+"foreign/report"])]))
        links = {ROOT+str(i):name for i,name in enumerate(
            ["Glacier Survey","Coastal Atlas","Glacier Atlas","Foreign Report","Survey"])}
        self.assertEqual(list(reference_candidates(study,[dict(links=links)],set())),
                         [ROOT+"0", ROOT+"1"])
        self.assertEqual(Focus(study).matches(_terms("Glacier Survey")), [])

    def test_useful_citation_after_navigation_and_prose(self):
        from v1_library import reference_candidates
        study = self.study
        old, attempted, fresh = (ROOT+x for x in ("old", "unavailable", "new"))
        entries = ["Find the original", "See "+old, attempted, fresh, fresh]
        study.save(assessment=dict(repairs=[dict(leads=entries)]),
                   consultations=[dict(host="agency.org", requests=[attempted], pages=[dict(url=old)])])
        links = {ROOT+str(i):"Navigation" for i in range(20)}
        links.update({old:"Sample",attempted:"Sample",fresh:"Sample original"})
        self.assertEqual(reference_candidates(study,[dict(links=links)],set()),{fresh:"Sample original"})
        with patch("v1_library.seeds",return_value={"publishers":["agency.org"]}):
            report = diagnose(study.state)["repairLeads"]
        self.assertEqual(report,dict(entries=5,withoutAddress=1,eligible=3,untried=1,opened=1,
                                     attemptedWithoutDocument=1))
        self.assertNotIn("original",json.dumps(report))

    def test_bad_policy_is_not_a_missing_publication(self):
        with patch.object(discovery, "HTTPSConnection") as https:
            https.return_value.getresponse.return_value = Response(b"<html></html>", "text/html")
            pages, errors, checks = load_host(("agency.org", [ROOT], "Sample"))
            self.assertFalse(pages)
            self.assertEqual([(a["step"],a["result"]) for a in checks], [("policy","response-type")])
            self.assertEqual(https.return_value.request.call_count, 1)

    def test_no_prior_ids_in_research_questions(self):
        needs = dict(findings=[dict(question="A?", reason="What changed?", role="reviewer", claimIds=["stale"])])
        self.assertNotIn("stale", json.dumps(correction_requests(dict(editorialNeeds=needs))))
        self.assertIn("resolution", REASSESS["properties"]["questions"]["items"]["required"])

    def test_off_topic_documents_do_not_starve_evidence(self):
        page = dict(url=ROOT, title="Sample", paragraphs=[("1","Sample "*690)], links={})
        unrelated = [dict(url=ROOT+str(i), title="Other", paragraphs=[("1","Other item")], links={})
                     for i in range(60)]
        material, new = repair_selection(self.study, [page, *unrelated])
        self.assertEqual(new, {ROOT})
        self.assertEqual(len(material), 1)


if __name__ == "__main__":
    unittest.main()

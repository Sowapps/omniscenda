"""Qualify six isolated OS publication origins on disposable Git branches."""

from pathlib import Path
import runpy
import unittest


FIXTURE = runpy.run_path(str(Path(__file__).with_name("publication-sync.py")))
SYNC = FIXTURE["S"]


class PublicationOrigins(unittest.TestCase):
    setUp = FIXTURE["PublicationSync"].setUp
    sync = FIXTURE["PublicationSync"].sync

    def qualify(self, draft, *origins):
        os = self.os
        catalogue = self.root / "app/catalogue"
        _, _, before = SYNC["D"]["load_inventory"](catalogue)
        self.assertEqual(os.signals(), [])
        self.assertIsNone(self.sync())
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)

        approved = os.publish(draft)
        decision_id = approved["decisionId"]
        detail = os.call(os.curator, "D09", id=decision_id)
        decision = detail["decision"]
        self.assertEqual(decision["status"], "applied")
        self.assertEqual(decision["subjectId"], draft["id"])
        self.assertIs(detail["producedCurrentArticle"], True)
        applied = dict(id=decision_id, subjectRevision=approved["revision"] - 1,
                       appliedRevision=approved["revision"], outcome="approve",
                       appliedAt=decision["appliedAt"], controlling=True, effective=True,
                       wikiStatus="completed")
        trace = os.trace(approved)
        self.assertEqual(trace["appliedDecisions"], [applied])
        self.assertCountEqual(trace["origins"], [
            {"proposalRevision": draft["revision"], **origin, "proposalId": draft["id"],
             "appliedDecisions": [applied]} for origin in origins
        ])

        article = detail["article"]
        key, revision = article["id"], article["revision"]
        self.assertEqual(revision, 1)
        self.assertEqual(os.signals(), [dict(decisionId=decision_id, article=article, withdrawn=False)])
        public = self.instance.projection()["catalog"]
        self.assertEqual(set(public), {key})
        self.assertEqual(public[key]["title"], draft["title"])

        commit = self.sync()
        self.assertIsNotNone(commit)
        self.assertEqual(self.git("rev-parse", "HEAD"), commit)
        self.assertEqual(self.git("rev-list", f"{self.base}..HEAD").splitlines(), [commit])
        self.assertEqual(self.git("rev-parse", "HEAD^"), self.base)

        _, _, after = SYNC["D"]["load_inventory"](catalogue)
        self.assertNotIn(key, before)
        filename, entry = after.pop(key)
        self.assertEqual(after, before)
        self.assertEqual(entry["article"], public[key])

        knowledge = SYNC["K"]
        reference = knowledge["scan"](self.root / "knowledges")
        installed = knowledge["installed_files"](catalogue)
        knowledge["compare"](knowledge["application_files"](reference), installed)
        source = knowledge["dossier"](key, 4) + "/README.md"
        markdown = f"markdown/{key}.{revision}.{public[key]['lang']}.md"
        self.assertEqual(reference[source], installed[markdown])
        changed = self.git("diff-tree", "--no-commit-id", "--name-only", "-r", commit).splitlines()
        for path in (f"knowledges/{source}", f"app/catalogue/{markdown}",
                     f"app/catalogue/knowledges/{filename}", "app/catalogue/markdown/index.json"):
            self.assertIn(path, changed)
        parts = [path for path in changed if path.startswith("app/catalogue/markdown/index-")]
        self.assertEqual(parts, [f"app/catalogue/markdown/index-{key[-1]}.json"])

        self.assertIsNone(self.sync())
        self.assertEqual(self.git("rev-parse", "HEAD"), commit)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def qualify_result(self, channel, result, title, **coordinates):
        os = self.os
        claim, = result["claims"]
        item, = os.call(os.curator, "A13", id=result["id"], revision=result["revision"],
                        claimIds=[claim["id"]])["proposals"]
        draft = item["receipt"]
        # A13 repeats the finding in the lead. Give it its own section by changing the lead.
        revised = os.call(os.curator, "P06", id=draft["id"], revision=draft["revision"],
                          title=title, statement=f"The fictional register includes {title}.", locale="en",
                          claims=draft["claims"], reason="Give the finding a separate section.")["proposal"]
        self.qualify(revised, dict(channel=channel, proposalRevision=draft["revision"],
                                   resultId=result["id"], resultRevision=result["revision"],
                                   claimId=claim["id"], resultDecisionId=result["decisionId"], **coordinates))

    def contribution(self, title):
        os = self.os
        return os.call(os.curator, "P03", cli=False, title=title, locale="en",
                       statement=f"The fictional register includes {title}.",
                       claims=[dict(id="register", text=f"The register has a separate entry for {title}.",
                                    evidence=[os.evidence])])

    def request_origin(self, receipt, draft):
        self.os.link_request(receipt, draft)
        assessment = next(event["assessment"] for event in reversed(receipt["history"]) if "assessment" in event)
        part, = [part for part in assessment["parts"] if part["disposition"] == "gap"]
        return dict(channel="request", requestId=receipt["id"], requestRevision=receipt["revision"],
                    assessmentId=assessment["id"], partId=part["id"], targetId=part["targetId"])

    def test_programme(self):
        os = self.os
        result, review = os.manual_programme(os.evidence)
        result = os.approve(review, result["claims"])
        job, = os.call(os.curator, "A09")["items"]
        self.qualify_result("programme", result, "Fictional Lantern Inventory",
                            jobId=job["id"], attemptId=result["attemptId"],
                            planId=job["planId"], planRevision=job["planRevision"])

    def test_import(self):
        os = self.os
        result = os.import_result()
        stage = os.call(os.curator, "A15", id=result["importId"])["job"]
        self.qualify_result("import", result, "Fictional Blue Shade",
                            stageId=stage["id"], itemKey=result["itemKey"],
                            packageId=stage["binding"]["packageId"],
                            packageRevision=stage["binding"]["packageRevision"])

    def test_incidental_result(self):
        os = self.os
        claims = [dict(id="bell", text="The fictional bell was returned to the register.",
                       evidence=[os.evidence])]
        found = os.call(os.curator, "A10", origin="incidental", edition="Synthetic edition 1",
                        accessBasis=os.evidence, claims=claims, gaps=[])
        result = os.approve(found["review"], found["result"]["claims"])
        self.qualify_result("incidental-result", result, "Fictional Bell")

    def test_request(self):
        os = self.os
        receipt = os.call(os.curator, "A19", text="Fictional Clock: height", locale="en")
        draft = self.contribution("Fictional Clock")
        self.qualify(draft, dict(channel="contribution", operation="P03"), self.request_origin(receipt, draft))

    def test_discovery(self):
        os = self.os
        receipt = os.discovery_request()
        context = receipt["payload"]["context"]
        source = os.call(os.curator, "L01", id=context["proposalId"])
        draft = self.contribution("Fictional Lantern")
        request = self.request_origin(receipt, draft)
        discovery = dict(request, channel="discovery", sourceProposalId=source["proposalId"],
                         sourceProposalRevision=source["revision"], findingId=context["findingId"])
        self.qualify(draft, dict(channel="contribution", operation="P03"), request, discovery)

    def test_contribution(self):
        self.qualify(self.contribution("Fictional Compass"), dict(channel="contribution", operation="P03"))


if __name__ == "__main__":
    unittest.main(verbosity=2)

"""Scoped reconciliation using real exchange dossiers and offline editorial receipts."""
from pathlib import Path
import json
import runpy
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import knowledge_exchange as ex
from knowledge_destinations import graph, identity, pending
from knowledge_reconcile import reconcile

fixtures = runpy.run_path(str(Path(__file__).with_name("v1-exchange.py")))
inventory = runpy.run_path(str(Path(__file__).with_name("knowledge-inventory.py")))
topic = inventory["topic"]


def record(i, title, lead):
    return fixtures["packed"](i, fixtures["entry"](i, title=title, text=lead))


class Reconciliation(unittest.TestCase):
    study = inventory["Inventory"].study

    def setUp(self):
        inventory["Inventory"].setUp(self)
        self.studies = self.studies / "studies"
        self.studies.mkdir()
        self.a = record(7, "Instrument", "This is a musical instrument")
        self.b = record(8, "Violin", "The violin is a musical instrument")
        self.target = record(9, "Musical instrument", "Device for making music")
        self.invocations = 0

    def proposal(self, source, title="Musical instrument", kind="is_a", **fields):
        self.study(source.identity, source, (topic(title, kind),
                   dict(status="supported", passage=1, quote=source.entry["article"]["lead"],
                        refs=["register"], **fields)))

    def review(self, prompt, schema, *args, **kwargs):
        self.invocations += 1
        kwargs["usage"]["total_tokens"] = 123
        data = json.loads(prompt)
        def quote(row):
            if "candidate" in row:
                return row["candidate"]["introduction"]
            return next((data["alternatives"][key]["introduction"] for key in row.get("alternatives", [])
                         if data["alternatives"][key]["title"] == row["title"]), "")
        return dict(answers=[dict(number=row["number"], verdict="same", quote=quote(row),
                                 sense=row["title"] + " (music)") for row in data["cases"]])

    def evaluate(self, *rows, review=None):
        shelf = {d.identity: d for d in rows}
        return reconcile(shelf, self.studies, set(shelf), review)

    def test_apply_requires_fresh_approval_and_replay_uses_no_model(self):
        from knowledge_references import run
        world = fixtures["ExchangeTests"]()
        world.setUp()
        self.addCleanup(world.doCleanups)
        self.addCleanup(world.tearDown)
        world.connect()
        for d in (self.a, self.target):
            world.operation(world.forge.accept, d)
        self.proposal(self.a)
        selected = {self.a.identity, self.target.identity}
        check = lambda **kwargs: run(world.forge, self.studies, selected=selected, **kwargs)
        before = check(invoke=self.review)
        self.assertEqual(len(before["changes"]), 2)
        with self.assertRaises(ValueError):
            check(approval="stale")
        self.assertTrue(check(approval=before["approval"])["applied"])
        self.assertFalse(check(approval=before["approval"])["applied"])
        self.assertEqual(self.invocations, 1)
        world.operation(world.forge.send)
        link = world.remote_git("show", "HEAD:" + fixtures["address"](7) + "/README.md")
        self.assertIn(b"Musical instrument", link)

    def test_group_replay_reworded_binding_and_conflict(self):
        self.proposal(self.a)
        self.proposal(self.b)
        updates, subjects, first = self.evaluate(self.a, self.b, review=self.review)
        sid = identity("Musical instrument (music)")
        self.assertEqual(subjects[sid]["incoming"], [self.a.identity, self.b.identity])
        self.assertEqual(first["tokens"], 123)
        self.assertNotIn("target", subjects[sid])
        self.assertIsNone(pending(updates, "Different meaning", "Musical instrument"))
        self.assertEqual(pending(updates, "Musical instrument (music)", "Musical instrument"),
                         "Musical instrument (music)")
        self.assertEqual(self.evaluate(self.a, self.b)[1], subjects)
        self.assertFalse(self.evaluate(*updates.values(), review=self.review)[0])
        self.assertEqual(self.invocations, 1)
        result, bound, _ = self.evaluate(*updates.values(), self.target, review=self.review)
        self.assertEqual(set(result), {self.target.identity})
        self.assertEqual(bound[sid]["target"], self.target.identity)
        self.assertEqual(self.target.entry, result[self.target.identity].entry)
        self.assertIsNone(pending(updates | result, "Musical instrument (music)"))
        self.assertFalse(self.evaluate(*updates.values(), *result.values(), review=self.review)[0])
        self.assertEqual(self.invocations, 2)
        another = ex.navigated(self.target, dict(binding=identity("other")))
        self.assertTrue(self.evaluate(*updates.values(), another)[2]["pending"])

    def test_placement_keeps_the_requested_public_sense(self):
        import title_acquisition as acquire
        from unittest.mock import Mock, patch
        self.proposal(self.a)
        shelf, _, _ = self.evaluate(self.a, review=self.review)
        catalogue = Mock(withdrawn={})
        catalogue.dossiers.return_value = shelf
        found = dict(group="catalogue/fixtures", clinical=False, forms=[], meaning="A paraphrase")
        with patch.object(acquire, "Programme") as programme, patch.object(acquire, "published", return_value=[]):
            programme.return_value.place.return_value = found
            placed = acquire.choose(catalogue, None, "Musical instrument", self.studies, self.review,
                                    precision="Musical instrument (music)")
        self.assertEqual(placed["meaning"], "Musical instrument (music)")

    def test_other_name_needs_a_unique_verified_introduction(self):
        self.proposal(self.a)
        updates, subjects, _ = self.evaluate(self.a, review=self.review)
        renamed = record(9, "Music maker", "Device for making music")
        self.assertTrue(self.evaluate(*updates.values(), renamed)[2]["pending"])
        def match(*a, **k):
            reply = self.review(*a, **k)
            reply["answers"][0]["quote"] = "Device for making music"
            return reply
        homonym = record(10, "Musical instrument", "Different subject")
        changed, bound, _ = self.evaluate(*updates.values(), renamed, homonym, review=match)
        self.assertEqual(bound[next(iter(subjects))]["target"], renamed.identity)
        self.assertEqual(list(changed), [renamed.identity])

    def test_confirmed_homonyms_are_distinct(self):
        one, two = record(9, "String (music)", "A musical string"), record(10, "String (computing)", "A sequence of characters")
        for source, target in [(self.a, one), (self.b, two)]:
            self.proposal(source, "String", resolution="candidate", target=target.identity, revision=1,
                          identity=target.entry["article"]["lead"])
        updates, subjects, _ = self.evaluate(self.a, self.b, one, two, review=self.review)
        self.assertEqual({s["target"] for s in subjects.values()}, {one.identity, two.identity})
        self.assertFalse(self.evaluate(*updates.values(), review=self.review)[0])
        self.assertEqual(self.invocations, 0)

    def test_a_previous_label_is_not_the_verified_homonym(self):
        from knowledge_references import reference
        from v1_layout import digest
        sid = identity("Musical sense")
        proof = dict(digest=digest(self.a.entry["article"]["lead"]), refs=["register"])
        ref = reference("String (music)", "Musical sense", "related", proof)
        ref.update(original_title="String", generation=2)
        source = ex.navigated(self.a, dict(references={sid: ref}))
        one = ex.navigated(record(9, "String (music)", "A musical string"), dict(binding=sid))
        two = record(10, "String (computing)", "A sequence of characters")
        self.proposal(source, "String", resolution="candidate", target=two.identity, revision=1,
                      identity=two.entry["article"]["lead"])
        updates, subjects, _ = self.evaluate(source, one, two, review=self.review)
        self.assertEqual({s["target"] for s in subjects.values()}, {one.identity, two.identity})
        self.assertEqual(len(updates[source.identity].meta["navigation"]["references"]), 2)
        self.assertEqual(self.invocations, 0)

    def test_relation_changed_after_review(self):
        self.proposal(self.a)
        path = self.studies / self.a.identity / "outline.json"
        path.write_text(path.read_text().replace("is_a", "has_part"))
        changed, _, report = self.evaluate(self.a, self.target, review=self.review)
        self.assertFalse(changed)
        self.assertEqual(report["issues"][0]["reason"], "unverified-outline")
        self.assertEqual(self.invocations, 0)

    def test_replay_with_unrelated_selection_recovers_the_reviewed_sense(self):
        self.proposal(self.a)
        updates, _, _ = self.evaluate(self.a, self.b, review=self.review)
        self.assertIn(self.a.identity, updates)
        changes, _, report = self.evaluate(*updates.values(), self.b, review=self.review)
        self.assertEqual(self.invocations, 1)
        self.assertFalse(changes)
        self.assertEqual(report["pending"][0]["reason"], "no confirmed publication in selection")

    def test_legacy_open_target_does_not_invalidate_unrelated_evidence(self):
        from v1_granularity import review_stamp
        from knowledge_reconcile import candidate
        topics = [topic("Music-making device"), topic("Orchestra")]
        self.study(self.a.identity, self.a, (topics[0], dict(resolution="candidate")),
                   (topics[1], dict(status="supported", passage=1, quote=self.a.entry["article"]["lead"],
                                    refs=["register"])))
        path = self.studies / self.a.identity / "outline-review.json"
        receipt = json.loads(path.read_text())
        del receipt["topics"]
        rows = [dict(number=1, topic=topics[0], resolution="candidate",
                     candidate=candidate({self.target.identity: self.target}, self.target.identity)),
                dict(number=2, topic=topics[1], resolution="missing")]
        receipt["stamp"] = review_stamp(self.a.entry["article"], rows, legacy=True)
        path.write_text(json.dumps(receipt))
        _, subjects, report = self.evaluate(self.a, self.target, review=self.review)
        self.assertFalse(report["issues"])
        self.assertEqual([s["title"] for s in subjects.values()], ["Orchestra"])
        later = fixtures["packed"](9, fixtures["entry"](9, title=self.target.title, revision=2,
                                   text="Changed meaning", previous=self.target.entry))
        _, subjects, report = self.evaluate(self.a, later, review=self.review)
        self.assertFalse(report["issues"])
        self.assertEqual([s["title"] for s in subjects.values()], ["Orchestra"])
        renamed = fixtures["packed"](9, fixtures["entry"](9, title="Music maker", revision=2,
                                      text="Changed title", previous=self.target.entry))
        homonym = record(10, "Musical instrument", "Different meaning")
        _, subjects, report = self.evaluate(self.a, renamed, homonym, review=self.review)
        self.assertFalse(report["issues"])
        self.assertEqual([s["title"] for s in subjects.values()], ["Orchestra"])
        receipt["stamp"] = "changed"
        path.write_text(json.dumps(receipt))
        self.assertTrue(self.evaluate(self.a, self.target)[2]["issues"])

    def test_unrelated_pending_homonym_does_not_redirect_verified_candidate(self):
        self.proposal(self.a)
        updates, subjects, _ = self.evaluate(self.a, review=self.review)
        pending_sid = next(iter(subjects))
        other = record(10, "Musical instrument", "An unrelated legal instrument")
        self.proposal(self.b, resolution="candidate", target=other.identity, revision=1,
                      identity="An unrelated legal instrument")
        result, bound, _ = self.evaluate(*updates.values(), self.b, other)
        self.assertEqual(set(result), {self.b.identity, other.identity})
        self.assertNotIn("target", bound[pending_sid])
        self.assertNotEqual(pending_sid, result[other.identity].meta["navigation"]["binding"])

    def test_renamed_public_sense_from_another_source(self):
        from knowledge_references import reference
        from v1_layout import digest
        sid = identity("Musical instrument (music)")
        proof = dict(digest=digest(self.a.entry["article"]["lead"]), refs=["register"])
        ref = reference("Music maker", "Musical instrument (music)", "is_a", proof)
        ref.update(original_title="Other spelling", generation=2)
        source = ex.navigated(self.a, dict(references={sid: ref}))
        target = ex.pack(self.target.identity, self.target.entry, group="catalogue/fixtures",
                         alias="subject-9", filename="subject-9.json", origin="forge",
                         extra={"meaning": ref["sense"]})
        self.proposal(self.b, resolution="candidate", target=target.identity, revision=1,
                      identity="Device for making music")
        result, bound, _ = self.evaluate(source, self.b, target, review=self.review)
        self.assertEqual(list(bound), [sid])
        self.assertEqual(bound[sid]["target"], target.identity)
        self.assertEqual(len(bound[sid]["incoming"]), 2)
        self.assertEqual(self.invocations, 0)
        self.assertFalse(self.evaluate(source, *result.values(), review=self.review)[0])

    def test_existing_confirmed_target_needs_no_model(self):
        self.proposal(self.a, resolution="candidate", target=self.target.identity, revision=1,
                      identity="Device for making music")
        updates, subjects, report = self.evaluate(self.a, self.target, review=self.review)
        self.assertEqual(set(updates), {self.a.identity, self.target.identity})
        self.assertEqual(next(iter(subjects.values()))["target"], self.target.identity)
        self.assertEqual(self.invocations, 0)
        self.assertFalse(report["pending"])

    def test_stale_review_and_homonyms_are_not_resolved_by_name(self):
        self.proposal(self.a, resolution="candidate", target=self.target.identity, revision=2,
                      identity="Device for making music")
        self.proposal(self.b)
        other = record(10, "Musical instrument", "Another meaning")
        changed, _, report = self.evaluate(self.a, self.b, self.target, other, review=self.review)
        self.assertFalse(changed)
        self.assertTrue(report["pending"])
        self.assertEqual(self.invocations, 0)

    def test_parent_cycle_does_not_remove_other_decisions(self):
        self.proposal(self.a)
        self.proposal(self.target, "Instrument")
        changes, _, report = self.evaluate(self.a, self.target, review=self.review)
        self.assertTrue(changes)
        self.assertIn("Cyclic parentage", str(report))
        graph(changes)

    def test_invalid_identity_and_revisions(self):
        self.proposal(self.a)
        def wrong(*a, **k):
            row = self.review(*a, **k)
            row["answers"][0]["quote"] = "Not in the introduction"
            return row
        changed, _, report = self.evaluate(self.a, self.target, review=wrong)
        self.assertFalse(changed)
        self.assertTrue(report["pending"])
        updated = record(9, "Musical instrument", "New evidence of the meaning")
        self.assertFalse(self.evaluate(self.a, updated)[0])

    def test_without_review_no_decision_and_no_cache_created(self):
        self.proposal(self.a)
        changed, _, report = self.evaluate(self.a, self.target)
        self.assertFalse(changed)
        self.assertTrue(report["pending"])
        self.assertFalse((self.studies.parent / "reference-reviews").exists())


if __name__ == "__main__":
    unittest.main()

"""Use normal OS editorial effects and a disposable Git branch for delivery."""
from contextlib import contextmanager
from pathlib import Path
import runpy
import sqlite3
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
S = runpy.run_path(str(HERE.parent / "publication-sync.py"))
G = runpy.run_path(str(HERE / "campaign.py"))
O = runpy.run_path(str(HERE.parents[2] / "app/tests/v1-origins.py"))


class PublicationSync(unittest.TestCase):
    def setUp(self):
        self.repo = G["Campaign"]()
        self.repo.setUp()
        self.addCleanup(self.repo.doCleanups)
        self.root, self.git = self.repo.root, self.repo.git
        for area, label in (("current", "Last synchronized change"), ("target", "Regression baseline")):
            path = self.root / f"docs/specifications/{area}/acquisition.md"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(label + " · initial.\n")
        self.git("add", "docs")
        self.git("commit", "-m", "Initialize contracts")
        self.base = self.git("rev-parse", "HEAD")
        self.os = O["OriginsTests"]()
        self.os.setUp()
        self.addCleanup(self.os.doCleanups)
        self.instance = S["Instance"](self.os.home)

    def sync(self):
        return S["step"](self.root, self.instance, "feat/delivery", self.base, [], G["F"]["GROUP"])

    def journey(self, test, expected):
        signals = self.os.signals
        commits = []

        def observe():
            events = signals()
            while commit := self.sync():
                self.assertEqual(self.git("rev-parse", "HEAD"), commit)
                commits.append(commit)
                self.assertEqual(self.git("status", "--porcelain"), "")
                knowledge = S["K"]
                reference = knowledge["scan"](self.root / "knowledges")
                knowledge["compare"](knowledge["application_files"](reference),
                                     knowledge["installed_files"](self.root / "app/catalogue"))
            self.assertIsNone(self.sync())
            return events

        with patch.object(self.os, "signals", observe):
            test()
        self.assertEqual(len(commits), expected)
        self.assertEqual(len(set(commits)), expected)

    def test_programme_import_request_discovery_contribution(self):
        self.journey(self.os.test_five_channels_application_and_recovery, 2)

    def test_incidental_and_distinct_producers(self):
        actor = self.os
        claims = [dict(id="lamp", text="The lantern was returned to the register.", evidence=[actor.evidence])]
        found = actor.call(actor.curator, "A10", origin="incidental", edition="Synthetic edition 1",
                           accessBasis=actor.evidence, claims=claims, gaps=[])
        result = actor.approve(found["review"], found["result"]["claims"])
        draft = actor.call(actor.curator, "P03", title="Fictional Lantern", statement="A lamp.",
                           claims=result["claims"], locale="en")
        actor.call(actor.curator, "A31", id=draft["id"], revision=draft["revision"],
                   resultId=result["id"], resultRevision=result["revision"], claimId=claims[0]["id"])
        approved = actor.publish(draft)
        self.assertIn("incidental-result", [item["channel"] for item in actor.trace(approved)["origins"]])
        self.assertIsNotNone(self.sync())
        self.assertIsNone(self.sync())

    def test_withdraw_restore(self):
        first = self.publish()
        self.assertIsNotNone(self.sync())
        for kind, field in (("withdrawal", "target"), ("correction", "base")):
            first = self.publish(type=kind, **{field: first["article"]})
            self.assertIsNotNone(self.sync())
            self.assertIsNone(self.sync())
        key = first["article"]["id"]
        _, _, entries = S["D"]["load_inventory"](self.root / "app/catalogue")
        self.assertEqual([e["revision"] for e in entries[key][1]["history"]], [1, 3])

    def publish(self, title="Fictional Lantern", **params):
        draft = self.os.call(self.os.curator, "P03", title=title, statement="Recorded.",
                             locale="en", claims=[dict(id="lamp", text="First entry.", evidence=[self.os.evidence])],
                             **params)
        return self.os.signal_of(self.os.publish(draft))

    def test_incomplete_predecessor_does_not_block_independent_article(self):
        draft = self.os.call(self.os.curator, "P03", title="Lead only", statement="Intro.",
                             locale="en", sources=[self.os.evidence])
        self.os.publish(draft)
        with self.assertRaises(S['Deferred']):
            self.sync()
        complete = self.publish()
        self.assertIsNotNone(self.sync())
        _, _, entries = S["D"]["load_inventory"](self.root / "app/catalogue")
        self.assertIn(complete["article"]["id"], entries)
        self.assertEqual(len(entries), 3)
        with self.assertRaises(S['Deferred']):
            self.sync()

    def test_visibility_loss_or_changed_projection_is_not_an_authorized_withdrawal(self):
        key = self.publish()["article"]["id"]
        self.sync()
        data = self.instance.projection()
        data["catalog"][key]["lead"] = "Silently changed"
        with patch.object(self.instance, "projection", return_value=data):
            with self.assertRaisesRegex(ValueError, "Quarantine"):
                self.sync()
        hidden = G["F"]["snapshot"](hidden=[key])
        with patch.object(self.instance, "projection", return_value=hidden), \
                patch.object(self.instance, "events", return_value=[]):
            with self.assertRaisesRegex(ValueError, "Quarantine"):
                self.sync()

    def test_installed_visibility_is_checked_before_inventory(self):
        f = G["F"]
        key = f["SECOND"]
        snapshot = f["snapshot"](f["entry"](key))
        snapshot["catalog"][key]["relations"] = [dict(kind="part", target="related")]
        with patch.object(self.instance, "events", return_value=[dict(article=dict(id=key))]), \
                patch.dict(S["HANDOFF"], delivery_snapshot=lambda home, ids: snapshot):
            snapshot["visibleTargets"] = {key: set()}
            with self.assertRaisesRegex(ValueError, "not visible"):
                self.instance.projection()
            snapshot["visibleTargets"][key].add("related")
            result = self.instance.projection()
            self.assertNotIn("visibleTargets", result)
            S["D"]["projection"](result)

    def test_installed_edition_must_survive_a_successor(self):
        f = G["F"]
        key = f["SECOND"]
        first = f["entry"](key)
        successor = f["advance"](first)
        entries = {key: ("old.json", first)}
        events = {key: dict(withdrawn=False, article=dict(revision=2))}
        check = S["release_check"]
        check(entries, [], f["snapshot"](successor), events)
        for hidden in (dict(versions=[], history=successor["history"][1:]),
                       dict(versions=[dict(first["article"], lead="Edited")]),
                       dict(history=[dict(first["history"][0], at="2020-12-01T10:00:00Z"),
                                     successor["history"][-1]])):
            with self.assertRaisesRegex(ValueError, "Quarantine"):
                check(entries, [], f["snapshot"](successor | hidden), events)

    def test_concurrent_publication_defers_poll_then_drains_once(self):
        original = self.instance.projection
        def interleave():
            data = original()
            self.publish()
            return data
        with patch.object(self.instance, "projection", interleave), self.assertRaises(S["Deferred"]):
            self.sync()
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)
        self.assertIsNotNone(self.sync())
        self.assertIsNone(self.sync())

    def test_reserved_alias_does_not_starve_an_independent_subject(self):
        first = self.publish()
        self.sync()
        key = first["article"]["id"]
        withdrawn = self.publish(type="withdrawal", target=first["article"])
        self.sync()
        self.publish(type="correction", base=withdrawn["article"])
        guard = S["restore_guard"]

        def conflict(root, parent, identity, *args):
            result = guard(root, parent, identity, *args)
            return dict(result, alias="omniscenda") if identity == key else result

        with patch.dict(S["select"].__globals__, restore_guard=conflict):
            with self.assertRaisesRegex(S["Deferred"], "Historical alias"):
                self.sync()
            independent = self.publish(title="Mountain Road")["article"]["id"]
            self.assertIsNotNone(self.sync())
            _, _, entries = S["D"]["load_inventory"](self.root / "app/catalogue")
            self.assertNotIn(key, entries)
            self.assertIn(independent, entries)
        self.assertIsNotNone(self.sync())
        self.assertIsNone(self.sync())

    def test_withdrawal_closes_over_incoming_reference(self):
        fixture = G["F"]
        a, b = fixture["FIRST"], fixture["SECOND"]
        first = fixture["entry"](a)
        first["history"][0]["op"] = "publish"
        second = fixture["entry"](b)
        second["article"]["relations"] = [fixture["relation"](a)]
        tree = fixture["CampaignProjection"]()
        tree.root, tree.first, tree.other = self.root, first, second
        tree.generate()
        self.git("add", "knowledges", "app/catalogue")
        self.git("commit", "-m", "Record incoming link")
        self.base = self.git("rev-parse", "HEAD")
        data = fixture["snapshot"](fixture["advance"](second, relations=[]), hidden=[a])
        events = [dict(article=dict(id=k, revision=2), withdrawn=k == a, decisionId="d-" + k)
                  for k in (a, b)]

        def decision(key):
            row = self.repo.current
            return dict(row, decision=dict(row["decision"], id=key),
                        article=dict(id=key[2:], revision=2),
                        controllingDecisionId=key, effectiveDecisionId=key)

        with patch.object(self.instance, "projection", return_value=data), \
                patch.object(self.instance, "events", return_value=events), \
                patch.object(self.instance, "decision", decision):
            self.assertIsNotNone(self.sync())
            self.assertIsNone(self.sync())
            self.assertEqual(self.git("rev-parse", "HEAD^"), self.base)
            _, _, entries = S["D"]["load_inventory"](self.root / "app/catalogue")
            self.assertNotIn(a, entries)
            self.assertEqual(entries[b][1]["article"]["relations"], [])

    def test_changed_projection_discards_pending_candidate(self):
        key = self.publish()["article"]["id"]
        original = self.instance.projection
        def projection():
            data = original()
            if self.instance.lock.in_transaction:
                data["catalog"][key]["lead"] = "Changed after preparation."
            return data

        with patch.object(self.instance, "projection", projection), self.assertRaises(ValueError):
            self.sync()
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)
        self.assertIsNotNone(self.sync())
        self.assertIsNone(self.sync())

    def test_concurrent_supervisor(self):
        reserve = self.instance.reserve

        @contextmanager
        def interleave():
            with reserve():
                with self.assertRaises(BlockingIOError):
                    self.sync()
                yield

        self.publish()
        with patch.object(self.instance, "reserve", interleave):
            self.assertIsNotNone(self.sync())
        self.assertIsNone(self.sync())

    def test_writes_available_until_final_authority_check(self):
        self.publish()
        original = self.instance.guard_promotion
        seen = []

        def guard():
            with sqlite3.connect(self.os.home / "application.sqlite", timeout=0) as writer:
                writer.execute("BEGIN IMMEDIATE")
                writer.rollback()
                original()
                with self.assertRaisesRegex(sqlite3.OperationalError, "locked"):
                    writer.execute("BEGIN IMMEDIATE")
                seen.append(True)
            writer.close()

        with patch.object(self.instance, "guard_promotion", guard):
            self.assertIsNotNone(self.sync())
        self.assertEqual(seen, [True])

    def test_crash_after_ref_update(self):
        self.publish()
        write = S["write_state"]

        def crash(path, state):
            if not state["pending"]:
                raise InterruptedError
            write(path, state)

        with patch.dict(S["step"].__globals__, write_state=crash):
            with self.assertRaises(InterruptedError):
                self.sync()
        commit = self.git("rev-parse", "HEAD")
        self.assertNotEqual(commit, self.base)
        with patch.object(self.instance, "reserve", side_effect=AssertionError("Unnecessary DB access")):
            self.assertEqual(self.sync(), commit)
        self.assertIsNone(self.sync())


if __name__ == "__main__":
    unittest.main()

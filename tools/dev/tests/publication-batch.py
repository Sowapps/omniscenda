"""Exercise the application and a disposable origin. Never contact an external service."""
from pathlib import Path
import runpy
import shutil
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
B = runpy.run_path(str(HERE.parent / "publication-batch.py"))
P = runpy.run_path(str(HERE / "publication-sync.py"))
Batch = B["Batch"]
S = B["S"]


class Delivery(unittest.TestCase):
    def setUp(self):
        self.fixture = P["PublicationSync"]()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root, self.git = self.fixture.root, self.fixture.git
        self.base = self.fixture.base
        self.origin = self.root / "local/origin.git"
        self.git("init", "--bare", "--initial-branch=develop", str(self.origin))
        self.git("remote", "add", "origin", str(self.origin))
        self.git("push", "-q", "origin", "HEAD:develop")

    def article(self, *args, **kwargs):
        return self.fixture.publish(*args, **kwargs)["article"]

    def batch(self, *subjects, name="feat/first", instance=None, **kw):
        return Batch(self.root, instance or self.fixture.instance, name, self.base, subjects,
                     P["G"]["F"]["GROUP"], **kw)

    def remote(self, branch="feat/first"):
        return self.git("ls-remote", "--refs", "origin", "refs/heads/" + branch).split("\t")[0]

    def test_push_once(self):
        a, b = self.article()["id"], self.article("Fog bow")["id"]
        batch = self.batch(a, b)
        result = batch.run()
        self.assertEqual(result["conflicts"], {})
        self.assertEqual(result["confirmed"], self.remote())
        self.assertEqual(self.git("rev-list", "--count", self.base + ".." + self.remote()), "2")
        self.assertEqual(self.batch(b, a).run(), result)
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_recover_uncertain_send(self):
        key = self.article()["id"]
        batch = self.batch(key)
        network = B["network"]

        def interrupted(*args, **kwargs):
            result = network(*args, **kwargs)
            if args[1] == "push":
                raise InterruptedError
            return result

        with patch.dict(Batch.flush.__globals__, network=interrupted), self.assertRaises(InterruptedError):
            batch.run()
        sent = self.remote()
        self.assertTrue(sent)
        with patch.dict(Batch.flush.__globals__, network=interrupted):
            self.assertEqual(self.batch(key).run()["confirmed"], sent)

    def promote(self, branch):
        self.git("push", "-q", "origin", self.remote(branch) + ":refs/heads/develop")

    def test_base_moves_during_selection(self):
        a = self.article()["id"]
        b = self.article("Fog bow")["id"]
        self.batch(a).run()
        batch = self.batch(b, name="feat/second")
        step = S["step"]

        def advance(*args, **kwargs):
            result = step(*args, **kwargs)
            if result and not self.remote("develop") == self.remote():
                self.promote("feat/first")
            return result

        with patch.dict(S, step=advance):
            result = batch.run()
        self.assertEqual(len(result["previous"]), 1)
        self.assertEqual(result["confirmed"], self.remote(result["branch"]))
        self.assertEqual(self.git("rev-parse", result["confirmed"] + "^"), self.remote())
        _, _, entries = S["D"]["load_inventory"](batch.work / "app/catalogue")
        self.assertTrue({a, b} <= set(entries))
        self.assertEqual(batch.run(), result)

    def test_refuse_foreign_branch_or_code(self):
        a = self.article()["id"]
        self.git("push", "-q", "origin", "HEAD:feat/first")
        with self.assertRaisesRegex(ValueError, "Unexpected remote"):
            self.batch(a).run()
        (self.root / "example.py").write_text("print('unrelated')\n")
        self.git("add", "example.py")
        self.git("commit", "-m", "Unrelated change")
        self.git("push", "-q", "origin", "HEAD:develop")
        with self.assertRaisesRegex(ValueError, "outside the campaign"):
            self.batch(a, name="feat/other").run()
        self.assertFalse(self.remote("feat/other"))

    def test_stop_before_push_and_withdraw(self):
        first = self.article()
        key = first["id"]
        batch = self.batch(key)
        with patch.object(batch, "flush", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            batch.run()
        self.assertFalse(self.remote())
        self.article(type="withdrawal", target=first)
        result = self.batch(key).run()
        self.assertFalse(result["confirmed"])
        self.assertFalse(self.remote())

    def test_protect_pending_history(self):
        key = self.article()["id"]
        batch = self.batch(key)
        with patch.object(batch, "flush", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            batch.run()
        (batch.work / "extra").write_text("foreign\n")
        S["git"](batch.work, "add", "extra")
        S["git"](batch.work, "commit", "-m", "Unexpected branch advance")
        with self.assertRaisesRegex(ValueError, "Unexpected branch"):
            batch.run()
        self.assertFalse(self.remote())

    def test_lost_request_rechecked(self):
        key = self.article()["id"]
        batch = self.batch(key)
        network = B["network"]

        def reject(*args, **kwargs):
            if args[1] == "push":
                raise TimeoutError
            return network(*args, **kwargs)

        with patch.dict(Batch.flush.__globals__, network=reject), self.assertRaises(TimeoutError):
            batch.run()
        self.assertFalse(self.remote())
        pending = batch.state["sending"]
        self.assertEqual(self.batch(key).run()["confirmed"], pending)
        self.assertEqual(self.remote(), pending)

    def test_exclusive_writer(self):
        batch = self.batch(self.article()["id"])
        with B["writer"](self.root), self.assertRaises(BlockingIOError):
            batch.run()
        self.assertFalse(self.remote())

    def fork_instance(self):
        # Closed synthetic SQLite files. Neither this test nor the exporter reads a real instance.
        home = self.fixture.os.home
        copy = home.with_name("second-instance")
        shutil.copytree(home, copy)
        return copy

    def test_isolate_different_editions(self):
        first = self.article()
        key = first["id"]
        start = self.batch(key)
        start.run()
        self.promote("feat/first")
        self.base = self.remote("develop")
        other = self.fork_instance()
        with patch.object(self.fixture.os, "home", other):
            self.article("Alternative edition", type="correction", base=first)
        self.article("Current edition", type="correction", base=first)
        self.batch(key, name="feat/current").run()
        self.promote("feat/current")
        with patch.object(self.fixture.os, "home", other):
            independent = self.article("Solar halo")["id"]
        batch = self.batch(key, independent, name="feat/across", instance=S["Instance"](other))
        result = batch.run()
        self.assertEqual(set(result["conflicts"]), {key})
        self.assertEqual(result["confirmed"], self.remote("feat/across"))
        _, _, entries = S["D"]["load_inventory"](batch.work / "app/catalogue")
        self.assertEqual(entries[key][1]["article"]["title"], "Current edition")
        self.assertIn(independent, entries)

    def test_new_withdrawal_survives_stale_sender(self):
        first = self.article()
        key = first["id"]
        self.batch(key).run()
        self.promote("feat/first")
        self.base = self.remote("develop")
        other = self.fork_instance()
        self.article(type="withdrawal", target=first)
        self.batch(key, name="feat/withdraw").run()
        self.promote("feat/withdraw")
        with patch.object(self.fixture.os, "home", other):
            self.article("Old fork", type="correction", base=first)
        result = self.batch(key, name="feat/stale", instance=S["Instance"](other)).run()
        self.assertIn(key, result["conflicts"])
        self.assertFalse(self.remote("feat/stale"))

    def test_watch_pushes_then_idles_without_replay(self):
        batch = self.batch(self.article()["id"])
        clock = [0]
        events = []
        def sleep(seconds):
            clock[0] += 1800
        def flush(rows, reason):
            events.append(reason)
            return Batch.flush(batch, rows, reason)
        with patch.object(batch, "flush", flush), patch.dict(Batch.supervise.__globals__,
                time=SimpleNamespace(monotonic=lambda: clock[0], sleep=sleep)):
            batch.run(3600)
        self.assertEqual(events, ["interval"])

    def test_unsafe_scope_and_changed_origin(self):
        first = self.article()["id"]
        with self.assertRaises(ValueError):
            self.batch(first, name="main")
        with self.assertRaises(ValueError):
            self.batch()
        batch = self.batch(first)
        batch.run()
        with self.assertRaisesRegex(ValueError, "Batch scope changed"):
            self.batch(self.article("Unrelated")["id"]).run()
        self.git("remote", "set-url", "--push", "origin", str(self.root / "other.git"))
        with self.assertRaisesRegex(ValueError, "one origin"):
            batch.run()

    def test_two_instances_handoff_and_repeated_delivery(self):
        # The second producer has independent storage and no Git checkout.
        peer = P["O"]["OriginsTests"]()
        peer.setUp()
        self.addCleanup(peer.doCleanups)
        key = self.article()["id"]
        self.batch(key).run()
        self.promote("feat/first")
        with patch.object(self.fixture, "os", peer):
            remote = self.article("Fog bow")["id"]
            private = self.article("Unrelated submission")["id"]
        source = runpy.run_path(str(HERE.parent / "publication-source.py"))
        packet = peer.root / "handoff"
        digest = source["H"]["export"](peer.home, [remote], "peer", packet)
        evidence = source["Handoff"](packet, digest, "peer")
        self.assertNotIn(private.encode(), packet.read_bytes())
        batch = self.batch(remote, name="feat/peer", instance=evidence,
                           binding={"source": "peer", "sha256": digest})
        result = batch.run()
        self.assertEqual(result["conflicts"], {})
        self.assertEqual(result["confirmed"], self.remote("feat/peer"))
        self.assertEqual(result, batch.run())
        _, _, entries = S["D"]["load_inventory"](batch.work / "app/catalogue")
        self.assertTrue({key, remote} <= set(entries))
        self.assertNotIn(private, entries)
        self.assertFalse(self.git("ls-tree", "-r", result["confirmed"], "--", "local"))
        self.assertEqual(self.git("rev-parse", result["confirmed"] + "^"), self.remote())
        knowledge = S["K"]
        reference = knowledge["scan"](batch.work / "knowledges")
        knowledge["compare"](knowledge["application_files"](reference),
                             knowledge["installed_files"](batch.work / "app/catalogue"))

    def test_explicit_restoration_on_reviewed_base(self):
        first = self.article()
        key = first["id"]
        self.batch(key).run()
        self.promote("feat/first")
        self.base = self.remote("develop")
        hidden = self.article(type="withdrawal", target=first)
        self.batch(key, name="feat/withdraw").run()
        self.promote("feat/withdraw")
        self.base = self.remote("develop")
        self.article(type="correction", base=hidden)
        self.assertIn(key, self.batch(key, name="feat/old").run()["conflicts"])
        restored = self.batch(key, name="feat/restore", restore=[key]).run()
        self.assertTrue(restored["confirmed"])
        self.assertFalse(restored["conflicts"])

    def test_actual_count_triggers_intermediate_push(self):
        keys = [self.article(f"Test number {i}")["id"] for i in range(11)]
        batch = self.batch(*keys)
        deliveries = []
        def check(rows, reason):
            ok = Batch.flush(batch, rows, reason)
            deliveries.append((reason, len(rows), self.remote()))
            return ok
        with patch.object(batch, "flush", check):
            result = batch.run()
        self.assertEqual([(why, n) for why, n, _ in deliveries], [("limit", 10), ("flush", 1)])
        self.assertEqual(result["confirmed"], deliveries[-1][-1])
        self.assertEqual(self.git("rev-parse", result["confirmed"] + "^"), deliveries[0][-1])

    def test_remote_deleted_during_push(self):
        article = self.article()
        batch = self.batch(article["id"])
        before = batch.run()["confirmed"]
        self.article(type="correction", base=article)
        send = B["send"]

        def deleted(root, target, ref, expected):
            self.assertEqual(root, self.root)
            self.assertEqual(before, expected)
            self.git("--git-dir=" + str(self.origin), "update-ref", "-d", ref, expected)
            send(root, target, ref, expected)

        with patch.dict(Batch.flush.__globals__, send=deleted), self.assertRaisesRegex(ValueError, "push failed"):
            batch.run()
        self.assertFalse(self.remote())

    def test_existing_pre_push_veto_is_preserved(self):
        hooks = self.root / "local/test-hooks"
        hooks.mkdir()
        original = hooks / "pre-push"
        original.write_text("#!/bin/sh\ncat > local/ref-check\nexit 1\n")
        original.chmod(0o700)
        self.git("config", "core.hooksPath", str(hooks))
        batch = self.batch(self.article()["id"])
        with self.assertRaisesRegex(ValueError, "push failed"):
            batch.run()
        self.assertFalse(self.remote())
        self.assertIn("refs/heads/feat/first", (self.root / "local/ref-check").read_text())
        self.assertEqual(self.git("config", "--get", "core.hooksPath"), str(hooks))

    def test_prior_publication_no_longer_visible(self):
        a, b = self.article()["id"], self.article("Fog bow")["id"]
        batch = self.batch(a, b)
        source = self.fixture.instance
        events = source.events
        projection = source.projection
        def omit(key):
            return [e for e in events() if e["article"]["id"] != key]
        def restrict():
            data = projection()
            del data["catalog"][a], data["catalogVersions"][a]
            data["history"] = [event for event in data["history"] if event["id"] != a]
            return data
        with patch.object(source, "events", lambda: omit(b)):
            first = batch.run()["confirmed"]
        with patch.object(source, "projection", restrict), patch.object(source, "events", lambda: omit(a)):
            result = batch.run()
        self.assertEqual(result["previous"][0]["confirmed"], first)
        self.assertIn(a, result["conflicts"])
        _, _, entries = S["D"]["load_inventory"](batch.work / "app/catalogue")
        self.assertNotIn(a, entries)
        self.assertIn(b, entries)
        self.assertEqual(self.remote(), first)
        self.assertEqual(self.remote(result["branch"]), result["confirmed"])

    def test_withdrawal_from_different_lineage(self):
        article = self.article()
        key = article["id"]
        other = self.fork_instance()
        with patch.object(self.fixture.os, "home", other):
            fork = self.article("Other edition", type="correction", base=article)
            self.article(type="withdrawal", target=fork)
        self.article("Delivered edition", type="correction", base=article)
        self.batch(key).run()
        self.promote("feat/first")
        self.base = self.remote("develop")
        packet = other.parent / "withdrawal"
        source = runpy.run_path(str(HERE.parent / "publication-source.py"))
        digest = source["H"]["export"](other, [key], "peer", packet)
        for label, instance in (("transfer", source["Handoff"](packet, digest, "peer")),
                                ("local", S["Instance"](other))):
            batch = self.batch(key, name="feat/" + label, instance=instance)
            result = batch.run()
            self.assertIn(key, result["conflicts"])
            self.assertFalse(self.remote(result["branch"]))

    def test_stale_links_in_current_or_previous_edition(self):
        f = P["G"]["F"]
        a, b = f["FIRST"], f["SECOND"]
        first = f["entry"](a)
        first["article"]["relations"] = [f["relation"](b)]
        for row in (first, f["advance"](first, relations=[])):
            data = f["snapshot"](row, hidden=[b])
            with self.assertRaisesRegex(ValueError, "relation target"):
                S["HANDOFF"]["public_scope"](data, {a})
            with self.assertRaisesRegex(ValueError, "dependency"):
                S["validate_links"](data, a, {a, b}, {})

    def test_expired_handoff_can_reconcile_a_lost_ack(self):
        key = self.article()["id"]
        source = runpy.run_path(str(HERE.parent / "publication-source.py"))
        path = self.fixture.os.root / "handoff"
        digest = source["H"]["export"](self.fixture.os.home, [key], "peer", path)
        instance = source["Handoff"](path, digest, "peer")
        batch = self.batch(key, instance=instance, binding={"sha256": digest, "source": "peer"})
        original = B["send"]
        def interrupt(*args):
            original(*args)
            raise InterruptedError
        with patch.dict(Batch.flush.__globals__, send=interrupt), self.assertRaises(InterruptedError):
            batch.run()
        with patch.object(source["time"], "time", return_value=instance._expires):
            with self.assertRaisesRegex(ValueError, "expired"):
                instance.projection()
            status = B["receipt"](self.root, "feat/first")
            self.assertIsNone(status["sending"])
            self.assertEqual(status["confirmed"], self.remote())

    def test_local_ref_updated_before_cursor_and_develop_advanced(self):
        a, b = self.article()["id"], self.article("Fog bow")["id"]
        self.batch(a).run()
        batch = self.batch(b, name="feat/second")
        write = S["write_state"]
        def interrupt(path, state):
            if not state["pending"]:
                raise InterruptedError
            write(path, state)
        with patch.dict(S["step"].__globals__, write_state=interrupt), self.assertRaises(InterruptedError):
            batch.run()
        original = batch.work
        self.promote("feat/first")
        result = batch.run()
        previous = B["read"](S["journal_path"](original, "feat/second") / "cursor.json")
        self.assertIsNone(previous["pending"])
        self.assertEqual(previous["head"], B["head"](original))
        self.assertEqual(self.git("rev-parse", result["confirmed"] + "^"), self.remote())

    def test_supervisor_thresholds(self):
        due = B["due"]
        self.assertIsNone(due(0, 1800, True))
        self.assertIsNone(due(9, 1799, False))
        self.assertEqual(due(1, 1800, False), "interval")
        self.assertEqual(due(10, 0, False), "limit")
        self.assertEqual(due(1, 0, True), "flush")


if __name__ == "__main__":
    unittest.main()

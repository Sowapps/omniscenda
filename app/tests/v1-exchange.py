"""Offline knowledge exchange acceptance tests.

Run with python3 -IB app/tests/v1-exchange.py -v.
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from copy import deepcopy
import errno
import hashlib
import json
import os
from pathlib import Path
import selectors
import signal
import shutil
import stat
import subprocess
import sys
import tempfile
from threading import Barrier, Event
import unittest
from unittest.mock import patch


APP = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(APP / "bin"))
import knowledge_exchange as exchange
import knowledge_service as service

tree = exchange.tree
CODE = (
    "bin/knowledge-hooks/pre-push",
    *(f"bin/{path.name}" for path in sorted((APP / "bin").glob("*.py"))), "bin/check-edition.php",
    # The reader checks every edition, in its own process, before it is shown.
    *(str(path.relative_to(APP)) for folder in ("src/PrivateV1", "packages/php-service/src")
      for path in sorted((APP / folder).rglob("*.php"))),
)
BASE_IDS = (1, 2, 3)


def identity(number):
    return f"article-{number:08x}{0:016x}"


def address(number):
    parts = f"{number:08x}"
    return "knowledges/" + "/".join(parts[pos:pos + 2] for pos in range(0, 8, 2)) + "/" + identity(number)


def snapshot(root):
    """Include code, not instance storage, with metadata, links and exact regular file bytes."""
    result = {}
    def paths(folder):
        yield folder
        if folder.is_dir() and not folder.is_symlink():
            for child in sorted(folder.iterdir()):
                if child != APP / "var":
                    yield from paths(child)
    for path in paths(root):
        meta = path.lstat()
        payload = None
        if stat.S_ISREG(meta.st_mode):
            payload = path.read_bytes()
        elif stat.S_ISLNK(meta.st_mode):
            payload = os.readlink(path)
        result[str(path.relative_to(root))] = (
            meta.st_mode, meta.st_uid, meta.st_gid, meta.st_mtime_ns, payload,
        )
    return result


def entry(number, *, revision=1, text="Original", title=None, previous=None, target=None):
    """A synthetic published record and its complete editorial history."""
    key = identity(number)
    policy = dict(read=True, reference=True, quote=True, export=True, attribution="Test register", revoked=False)
    current = dict(
        id=key, slug=f"subject-{number}", title=title or f"Subject {number}", revision=revision,
        lead=f"{text} lead for subject {number}.", lang="en", kind="subject", type="Test subject",
        published=True, allowed=True,
        sections=[dict(id="detail", heading="Details", text=f"{text} body for subject {number}.", refs=["register"])],
        facts=[], relations=[] if target is None else [
            dict(kind="related", target=identity(target), label="Related subject", refs=["register"]),
        ],
        sources=[dict(id="register", title="Synthetic register", url="https://example.invalid/register",
                      locator="Entry 1", edition="Fixture", policy=policy)],
        policy=policy, leadRefs=["register"],
    )
    versions = [*previous["versions"], previous["article"]] if previous else []
    history = list(previous["history"]) if previous else []
    history.append(dict(id=key, revision=revision, op="correct" if previous else "publish",
                        at="2026-01-01T00:00:00+00:00"))
    return dict(article=current, versions=versions, history=history)


def packed(number, row, origin="forge"):
    name = f"subject-{number}"
    return exchange.pack(identity(number), row, group="catalogue/fixtures", alias=name,
                         filename=f"{name}.json", origin=origin)


def wire(number, dossier):
    return {f"{address(number)}/{name}": (b"100644", raw) for name, raw in dossier.files.items()}


def project():
    return tree.encode(dict(
        id="omniscenda", title="OmniScenda", lead=["Catalogue de test.", "Test catalogue."],
        type=["Projet", "Project"], sources={"manual": "README.md"},
        facts=[dict(id="name", label=["Nom", "Name"], value="OmniScenda", refs=["manual"])],
        sections=[dict(heading=["Catalogue", "Catalogue"], text=["Exemple.", "Example."], refs=["manual"])],
    ))


LOCKED_RECEIVE = r"""
import os
import sys
sys.path.insert(0, "bin")
import knowledge_exchange as exchange

os.sync = lambda: None

class PausedExchange(exchange.Exchange):
    def git(self, *args, **kwargs):
        if args[0] == "fetch":
            print("FETCH WITH LOCK", flush=True)
            if sys.stdin.readline() != "resume\n":
                raise RuntimeError("parent did not resume the reception")
        return super().git(*args, **kwargs)

PausedExchange().receive()
"""

CLI = r"""
import os
import runpy
os.sync = lambda: None
runpy.run_path("bin/knowledge_exchange.py", run_name="__main__")
"""


class ExchangeTests(unittest.TestCase):
    maxDiff = 5000

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="os-exchange-test-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        home = self.root / "git-home"
        home.mkdir()
        (home / ".gitconfig").write_text(
            "[protocol]\n\tallow = never\n[protocol \"file\"]\n\tallow = always\n"
            "[core]\n\thooksPath = /dev/null\n", encoding="utf-8",
        )
        self.enterContext(patch.dict(os.environ, {
            "PATH": os.defpath, "HOME": str(home), "XDG_CONFIG_HOME": str(home / "xdg"),
            "LANG": "C.UTF-8", "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0",
            "GIT_ALLOW_PROTOCOL": "file",
        }, clear=True))
        self.enterContext(patch.object(exchange, "NETWORK", 5))
        # The whole host is never asked to write.
        self.enterContext(patch.object(exchange.os, "sync", side_effect=AssertionError))
        self.remote = self.root / "remote.git"
        self.git("init", "--quiet", "--bare", "--initial-branch=knowledges", str(self.remote))
        self.base = {number: entry(number) for number in BASE_IDS}
        self.code = {}
        self.forge = self.instance("forge", self.base)
        self.production = self.instance("production", self.base)

    def tearDown(self):
        self.assert_code_unchanged()

    def instance(self, name, rows, *, folder=None, origin=None):
        code = self.root / name / "app"
        for relative in CODE:
            destination = code / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(APP / relative, destination)
        release = code / "catalogue"
        dossiers = {identity(n): packed(n, row) for n, row in rows.items()}
        files, _ = exchange.assemble(dossiers, project())
        tree.write_once(release, files)
        self.code[code] = snapshot(code)
        return exchange.Exchange(folder=folder or self.root / name / "knowledge",
                                 release=release, origin=origin or name, remote=str(self.remote))

    def assert_code_unchanged(self):
        for code, before in self.code.items():
            after = snapshot(code)
            self.assertEqual(before.keys(), after.keys(), f"Code tree paths changed at {code}")
            changed = [path for path in before if before[path] != after[path]]
            self.assertEqual([], changed, f"Code tree changed at {code}")

    def operation(self, action, *args):
        try:
            return action(*args)
        finally:
            self.assert_code_unchanged()

    def git(self, *args, data=None):
        result = subprocess.run(["git", *args], input=data, capture_output=True,
                                cwd=self.root, timeout=5)
        self.assertEqual(0, result.returncode, result.stderr.decode(errors="replace"))
        return result.stdout

    def remote_git(self, *args, data=None):
        return self.git(f"--git-dir={self.remote}", *args, data=data)

    def remote_tip(self):
        return self.remote_git("for-each-ref", "--format=%(objectname)", exchange.LOCAL).decode().strip() or None

    def remote_commit(self, changes, *, rewrite=False):
        """Create an independent incoming Git tree, including inputs the writer would never send."""
        former = self.remote_tip()
        parts = [b"commit refs/fixture/next\ncommitter Fixture <fixture@example.invalid> 1 +0000\ndata 7\nFixture\n"]
        if former and not rewrite:
            parts.append(f"from {former}\n".encode())
        for path, item in sorted(changes.items()):
            if item is None:
                parts.append(f"D {path}\n".encode())
                continue
            mode, raw = item
            parts.extend((b"M " + mode + f" inline {path}\ndata {len(raw)}\n".encode(), raw, b"\n"))
        self.remote_git("fast-import", "--quiet", data=b"".join(parts))
        tip = self.remote_git("rev-parse", "refs/fixture/next").decode().strip()
        self.remote_git("update-ref", exchange.LOCAL, tip, former or "0" * 40)
        self.remote_git("update-ref", "-d", "refs/fixture/next", tip)
        return tip

    def remote_dossier(self, number, commit=None):
        rev = commit or self.remote_tip()
        prefix = address(number) + "/"
        paths = self.remote_git("ls-tree", "-r", "--name-only", "-z", rev, "--", prefix)
        # The pages to browse are no part of a knowledge. The forge alone computes them.
        return {name.removeprefix(prefix): self.remote_git("show", f"{rev}:{name}")
                for name in paths.decode().split("\0") if name and not exchange.PAGE.fullmatch(name.removeprefix("knowledges/"))}

    def additions(self, since, ref=None):
        """Commits that carry knowledges, without those that refresh the pages."""
        subjects = self.remote_git("log", "--format=%s", f"{since}..{ref or exchange.LOCAL}").decode().splitlines()
        return [subject for subject in subjects if subject != "Refresh the pages to browse"]

    def test_an_edition_written_from_the_former_one_is_the_same_as_a_whole_one(self):
        def whole(side):
            """The edition in use holds what one built from nothing would hold."""
            shown = exchange.Catalogue(side.current())
            files, _ = exchange.assemble({**shown.dossiers(), **shown.withdrawn}, project())
            self.assertEqual(files, tree.scan(side.current()))
            return side.current()

        self.accept(self.forge, 4, entry(4, target=1))
        first = whole(self.forge)
        before = tree.scan(first)
        self.accept(self.forge, 5, entry(5, target=4))
        second = whole(self.forge)
        kept = "markdown/" + identity(1) + ".1.en.md"
        self.assertEqual((first / kept).stat().st_ino, (second / kept).stat().st_ino)  # Shared on the disk.
        # Another title changes the copies of the knowledges that name it.
        self.accept(self.forge, 4, entry(4, revision=2, title="Another title", previous=entry(4, target=1)))
        whole(self.forge)
        self.assertEqual(before, tree.scan(first))
        # A damaged copy, a lost one and a damaged index are written again and never shared.
        now = self.forge.current()
        for damage in (lambda: (now / kept).unlink(), lambda: (now / kept).write_bytes(b"x")), (lambda: (now / "markdown/index-0.json").write_bytes(b"{}"),):
            for step in damage:
                step()
            number = 6 if len(damage) == 2 else 7
            self.accept(self.forge, number, entry(number))
            now = whole(self.forge)
        self.forge.accept(exchange.withdraw(exchange.Catalogue(now).dossiers()[identity(5)]))
        whole(self.forge)

    def assert_wire(self, number, dossier, *, commit=None):
        self.assertEqual(dossier.files, self.remote_dossier(number, commit), identity(number))

    def assert_reading(self, instance, rows):
        path = instance.current()
        installed = exchange.Catalogue(path).entries
        expected = {identity(number): row for number, row in rows.items()}
        self.assertEqual(expected.keys(), installed.keys())
        for key, row in expected.items():
            self.assertEqual(row, installed[key][1], key)
            for record in [*row["versions"], row["article"]]:
                page = path / f"markdown/{key}.{record['revision']}.{record['lang']}.md"
                text = page.read_text(encoding="utf-8")
                self.assertIn(record["title"], text)
                self.assertIn(record["lead"], text)
                for section in record["sections"]:
                    self.assertIn(section["text"], text)

    def reading_snapshot(self, instance):
        return (
            instance.current(), snapshot(instance.current()),
            instance.tip(exchange.LOCAL), instance.tip(exchange.REMOTE),
        )

    def assert_unchanged(self, instance, before):
        after = self.reading_snapshot(instance)
        self.assertEqual(before[0], after[0], "Reader pointer changed")
        self.assertEqual(before[1], after[1], "Reader files changed")
        self.assertEqual(before[2:], after[2:], "Accepted or confirmed history changed")

    def connect(self, *, rows=None):
        changes = {}
        for number, row in (rows if rows is not None else self.base).items():
            changes.update(wire(number, packed(number, row)))
        tip = self.remote_commit(changes)
        for instance in (self.forge, self.production):
            self.operation(instance.receive)
            self.assertEqual(tip, instance.tip(exchange.REMOTE))
            if rows is None:
                self.assert_reading(instance, self.base)
        return tip

    def accept(self, instance, number, row):
        dossier = packed(number, row, instance.origin)
        self.operation(instance.accept, dossier)
        local, _ = instance.knowledges(instance.tip(exchange.LOCAL))
        self.assertEqual(dossier.files, local[identity(number)].files)
        return dossier

    def assert_conflict(self, instance, losing, shown, reason):
        receipts = sorted((instance.folder / "conflicts").glob("*/conflict.json"))
        self.assertEqual(1, len(receipts))
        receipt = json.loads(receipts[0].read_bytes())
        self.assertEqual(losing.identity, receipt["id"])
        self.assertEqual(losing.revision, receipt["revision"])
        self.assertEqual(losing.meta["origin"], receipt["origin"])
        self.assertEqual(shown, receipt["shown"])
        self.assertIn(reason, receipt["reason"])
        self.assertEqual(losing.files, tree.scan(receipts[0].parent / "files"))

    def test_real_catalogue_migration(self):
        release = APP / "catalogue"
        original = snapshot(APP)
        source = APP.parent / "knowledges"
        source_before = snapshot(source)
        try:
            expected = tree.installed_files(release)
            self.assertEqual(len(tree.decode(tree.read(source / "index.json"))["entries"]), len(exchange.Catalogue(release).entries))
            rebuilt = tree.application_files(tree.scan(source))
            self.assertEqual(expected.keys(), rebuilt.keys())
            self.assertEqual([], [name for name in expected if expected[name] != rebuilt[name]])
            expected.update(tree.optional_directory(release, "layouts"))
            expected["to-complete.json"] = tree.read(release / "to-complete.json")
            installed = exchange.Exchange(folder=self.root / "migration", release=release, origin="forge")
            self.assertTrue(self.operation(installed.build))
            actual = tree.scan(installed.current())
            expected.update(exchange.destinations.projections(exchange.Catalogue(release).dossiers()))
            self.assertEqual(expected.keys(), actual.keys())
            with self.subTest(check="mark content"):
                self.assertEqual(json.loads(expected["to-complete.json"]), json.loads(actual["to-complete.json"]))
            with self.subTest(check="every installed file"):
                self.assertEqual([], [name for name in expected if expected[name] != actual[name]])
        finally:
            self.assertEqual(original, snapshot(APP))
            self.assertEqual(source_before, snapshot(source))

    def stop_service(self, during, role="both"):
        """Stop the real service loop at its first turn, without starting a model."""
        worker = service.Service(self.root, exchange=self.forge)
        def terminate():
            during()
            signal.raise_signal(signal.SIGTERM)
            self.fail("service kept taking titles after SIGTERM")
        previous = signal.getsignal(signal.SIGTERM)
        try:
            with patch.object(sys, "argv", ["knowledge_service.py", role, "--home", str(self.root)]), \
                    patch.object(service, "Service", return_value=worker), \
                    patch.object(worker, "step_question", terminate), patch.object(worker, "step_exchange", terminate), \
                    patch.object(worker, "next", side_effect=AssertionError("queue consulted")), self.assertRaises(SystemExit) as stopped:
                service.main()
            self.assertEqual(stopped.exception.code, 0)
        finally:
            signal.signal(signal.SIGTERM, previous)

    def test_normal_stop_ends_a_short_batch_with_titles_still_queued(self):
        self.connect()
        def deliver():
            self.accept(self.forge, 4, entry(4))
            self.assertFalse(self.forge.due())
        self.stop_service(deliver)
        self.assert_wire(4, packed(4, entry(4)))
        self.assertEqual(self.remote_tip(), self.forge.status()["sentCommit"])
        sign = service.titles.last_sign(self.root)
        self.assertTrue(sign["stopped"])
        self.assertEqual("publication confirmed", sign["exchange"]["publication"])

    def test_a_failed_final_send_is_reported_then_recovered_before_work(self):
        self.connect()
        self.forge.send()  # Publish the generated pages before measuring the offline batch.
        before = self.remote_tip()
        remote = self.forge.remote
        def offline():
            self.accept(self.forge, 4, entry(4))
            self.forge.remote = str(self.root / "offline.git")
        self.stop_service(offline)
        self.assertEqual(before, self.remote_tip())
        status = service.titles.last_sign(self.root)["exchange"]
        self.assertIn("unconfirmed", status["publication"])
        self.assertTrue(status["problem"])
        self.assertTrue(self.forge.outstanding())
        self.forge.remote = remote
        self.stop_service(lambda: self.assert_wire(4, packed(4, entry(4))))
        self.assertFalse(self.forge.outstanding())
        self.assertFalse(service.titles.last_sign(self.root)["exchange"]["problem"])
        tip = self.remote_tip()
        self.stop_service(lambda: None)
        self.assertEqual(tip, self.remote_tip())

    def test_writer_and_disabled_exchange_never_publish_the_pending_batch(self):
        before = self.connect()
        self.accept(self.forge, 4, entry(4))
        with patch.object(self.forge, "send", side_effect=AssertionError("unexpected sending")):
            self.stop_service(lambda: None, "write")
            with patch.dict(os.environ, OS_KNOWLEDGE_EXCHANGE="off"):
                self.stop_service(lambda: None)
        self.assertEqual(before, self.remote_tip())
        self.assertTrue(self.forge.outstanding())

    def test_transfers_share_the_shutdown_budget_with_writers(self):
        worker = service.Service(self.root, exchange=self.forge)
        deadlines = []

        def inspect():
            deadlines.append(self.forge.deadline)
            return False

        with patch.object(self.forge, "outstanding", inspect), patch.object(service.time, "monotonic", return_value=100):
            worker.finish_batch()
            worker.finish_batch(stop_by=100 + service.SHUTDOWN)
            worker.finish_batch(stop_by=100 + service.SHUTDOWN - service.CLOSE)
        self.assertEqual(deadlines, [140, 140, 125])
        self.assertIsNone(self.forge.deadline)

    def test_a_deadline_defers_the_final_batch_without_discarding_it(self):
        before = self.connect()
        self.accept(self.forge, 4, entry(4))
        with patch.object(service, "FINAL_SEND", 0):
            self.stop_service(lambda: None)
        self.assertIn("unconfirmed", service.titles.last_sign(self.root)["exchange"]["publication"])
        self.assertEqual(before, self.remote_tip())
        self.assertTrue(self.forge.outstanding())
        self.stop_service(lambda: self.assert_wire(4, packed(4, entry(4))), "exchange")

    def test_restart_after_lost_reply_confirms_before_the_first_title(self):
        self.connect()
        self.forge.send()
        with self.lost_push_reply() as pushes:
            self.stop_service(lambda: self.accept(self.forge, 4, entry(4)))
            accepted = self.remote_tip()
            self.assertEqual(accepted, self.forge.status()["sending"])
            self.stop_service(lambda: self.assertEqual(accepted, self.forge.status()["observedCommit"]))
        self.assertEqual(len(pushes), 1)
        self.assertEqual(self.remote_tip(), accepted)
        self.assertIsNone(self.forge.status()["sending"])

    def test_service_keeps_the_other_revision_and_reports_the_conflict(self):
        self.connect()
        first = self.accept(self.production, 1, entry(1, revision=2, previous=self.base[1], text="Remote"))
        second = self.accept(self.forge, 1, entry(1, revision=2, previous=self.base[1], text="Local"))
        self.production.send()
        self.stop_service(lambda: None)
        self.assert_wire(1, first)
        self.assert_conflict(self.forge, second, identity(1), "corrected on both sides")
        self.assertIn("conflict", service.titles.last_sign(self.root)["exchange"]["publication"])

    def test_a_missing_confirmed_branch_is_not_recreated_at_shutdown(self):
        self.connect()
        self.forge.send()
        self.remote_git("update-ref", "-d", exchange.LOCAL)
        self.forge.status(pagesOf=None)  # Only the generated pages need checking.
        self.stop_service(lambda: None)
        status = service.titles.last_sign(self.root)["exchange"]
        self.assertIn("unconfirmed", status["publication"])
        self.assertIn("branch is missing", status["problem"])
        self.assertIsNone(self.remote_tip())

    def test_removal_between_receive_and_push_never_recreates_the_branch(self):
        self.connect()
        self.forge.send()
        git = self.forge.git

        def remove_before_push(*args, **kwargs):
            if args[0] == "push":
                self.remote_git("update-ref", "-d", exchange.LOCAL)
            return git(*args, **kwargs)

        with patch.object(self.forge, "git", side_effect=remove_before_push):
            self.stop_service(lambda: self.accept(self.forge, 4, entry(4)))
        self.assertIsNone(self.remote_tip())
        self.assertIn("unconfirmed", service.titles.last_sign(self.root)["exchange"]["publication"])
        self.assertIn(identity(4), self.forge.waiting())

    def test_failed_detection_survives_the_next_pulse_and_reception(self):
        self.connect()
        worker = service.Service(self.root, exchange=self.forge)
        with patch.object(self.forge, "outstanding", side_effect=exchange.Later("cannot inspect batch")):
            self.assertIn("unconfirmed", worker.finish_batch())
        self.forge.receive()
        worker.pulse()
        self.assertEqual(service.titles.last_sign(self.root)["exchange"]["problem"], "cannot inspect batch")
        worker.finish_batch()
        worker.pulse()
        self.assertIsNone(service.titles.last_sign(self.root)["exchange"]["problem"])

    def test_writer_keeps_its_lock_until_the_transaction_closes(self):
        worker = service.Service(self.root, exchange=self.forge)
        other = service.Service(self.root, exchange=self.forge)
        with worker.alone("both") as locks, patch.object(service.signal, "signal"), patch.object(worker, "finish_batch", return_value="nothing to send") as send:
            def close_transaction(timeout):
                self.assertGreater(timeout, 0)
                self.assertLessEqual(timeout, service.CLOSE)
                writer.is_alive.return_value = False
                self.assertTrue(worker.closing.is_set())
                send.assert_not_called()
                self.assertFalse(service.titles.last_sign(self.root).get("stopped"))
                with self.assertRaises(SystemExit), other.alone("write"):
                    self.fail("writer admitted during closure")
            writer = unittest.mock.Mock()
            writer.join.side_effect = close_transaction
            worker.working["closing"] = writer
            worker.shutdown("both", locks)
            writer.join.assert_called_once()
            send.assert_called_once()
            self.assertTrue(service.titles.last_sign(self.root)["stopped"])

    def test_slow_transaction_defers_sending_and_holds_both_locks(self):
        worker = service.Service(self.root, exchange=self.forge)
        other = service.Service(self.root, exchange=self.forge)
        writer = unittest.mock.Mock()
        worker.working["closing"] = writer
        with patch.object(service.signal, "signal"), patch.object(service, "CLOSE", 0), \
                patch.object(service.atexit, "register") as late, patch.object(worker, "finish_batch") as send:
            with worker.alone("both") as locks:
                worker.shutdown("both", locks)
            writer.join.assert_called_once_with(0)
            send.assert_not_called()
            self.assertFalse(service.titles.last_sign(self.root).get("stopped"))
            for role in ("write", "exchange"):
                with self.assertRaises(SystemExit), other.alone(role):
                    self.fail("role admitted during closure")
            late.call_args.args[0]()  # Python calls this after its non-daemon threads exit.
        with other.alone("both"):
            self.assertIn("deferred", service.titles.last_sign(self.root)["exchange"]["publication"])

    def test_first_boot_then_send_and_receive_in_both_directions(self):
        for instance in (self.forge, self.production):
            self.assertEqual(instance.release, instance.current())
            self.assert_reading(instance, self.base)
        forge_row = entry(4, text="Created on the forge")
        forge_copy = self.accept(self.forge, 4, forge_row)
        local = self.forge.tip(exchange.LOCAL)
        self.assertIsNone(self.remote_tip())
        self.assertEqual(1, self.operation(self.forge.send))
        self.assertEqual(local, self.remote_git("merge-base", local, self.remote_tip()).decode().strip())
        self.assert_wire(4, forge_copy)
        self.assertTrue(self.operation(self.production.receive))
        self.assert_reading(self.production, self.base | {4: forge_row})
        prod_row = entry(5, text="Created in production")
        prod_copy = self.accept(self.production, 5, prod_row)
        self.assertEqual(1, self.operation(self.production.send))
        self.assertEqual(self.remote_tip(), self.production.tip(exchange.REMOTE))
        self.assertTrue(self.operation(self.forge.receive))
        for instance in (self.forge, self.production):
            self.assert_reading(instance, self.base | {4: forge_row, 5: prod_row})
        self.assert_wire(4, forge_copy)
        self.assert_wire(5, prod_copy)
        self.assertEqual(["knowledges"], self.remote_git("for-each-ref", "--format=%(refname:short)").decode().splitlines())

    def test_simultaneous_push_rejected_then_replayed_without_force_or_duplicates(self):
        start = self.connect()
        rows = {4: entry(4, text="Forge delivery"), 5: entry(5, text="Production delivery")}
        copies = {4: self.accept(self.forge, 4, rows[4]), 5: self.accept(self.production, 5, rows[5])}
        gate, first_pushed = Barrier(2, timeout=8), Event()
        pushes, refused = {"forge": [], "production": []}, []
        diagnostics = []
        run = subprocess.run

        def capture_git_rejection(command, **kwargs):
            result = run(command, **kwargs)
            if "push" in command and result.returncode:
                diagnostics.append(result.stderr.decode(errors="replace"))
            return result

        def intercept(instance):
            git = instance.git

            def call(*args, **kwargs):
                if args[0] != "push":
                    return git(*args, **kwargs)
                calls = pushes[instance.origin]
                calls.append(args)
                if len(calls) == 1:
                    gate.wait()
                    if instance is self.production and not first_pushed.wait(8):
                        raise AssertionError("the first writer did not reach the remote")
                try:
                    return git(*args, **kwargs)
                except exchange.Refused as error:
                    refused.append((instance.origin, str(error)))
                    raise
            return call

        def send_first():
            try:
                return self.forge.send()
            finally:
                # Let the first sender finish remote confirmation before the stale push.
                first_pushed.set()

        with patch.object(self.forge, "git", side_effect=intercept(self.forge)), \
                patch.object(self.production, "git", side_effect=intercept(self.production)), \
                patch.object(exchange.sp, "run", side_effect=capture_git_rejection), \
                ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(send_first)
            second = pool.submit(self.production.send)
            self.assertEqual(1, first.result(timeout=15))
            error = second.exception(timeout=15)
            with self.subTest(replay="automatic"):
                self.assertIsNone(error, str(error))
                self.assertEqual(1, second.result())
            if isinstance(error, exchange.Refused):
                self.assertEqual(1, self.operation(self.production.send))
        self.assert_code_unchanged()
        self.assertEqual(["production"], [origin for origin, _ in refused])
        self.assertEqual(1, len(diagnostics))
        self.assertRegex(diagnostics[0], r"\[rejected\].*(fetch first|non-fast-forward)|knowledge branch disappeared or changed")
        self.assertEqual([1, 2], [len(calls) for calls in pushes.values()])
        for args in [*pushes["forge"], *pushes["production"]]:
            self.assertEqual(("push", "-q", "--", str(self.remote)), args[:-1])
            self.assertRegex(args[-1], r"^[0-9a-f]{40}:refs/heads/knowledges$")
        self.assertEqual(2, len(self.additions(start)))
        for number, dossier in copies.items():
            self.assert_wire(number, dossier)
        for instance in (self.forge, self.production):
            self.operation(instance.receive)
            self.assert_reading(instance, self.base | rows)

    def test_same_revision_corrected_on_both_sides(self):
        self.connect()
        forge_row = entry(1, revision=2, previous=self.base[1], text="Forge correction")
        prod_row = entry(1, revision=2, previous=self.base[1], text="Production correction")
        first = self.accept(self.forge, 1, forge_row)
        second = self.accept(self.production, 1, prod_row)
        self.assert_reading(self.production, self.base | {1: prod_row})
        self.assertEqual(1, self.operation(self.forge.send))
        tip = self.remote_tip()
        self.assertEqual(0, self.operation(self.production.send))
        self.assertEqual(tip, self.remote_tip())
        self.assert_wire(1, first)
        self.assert_conflict(self.production, second, identity(1), "corrected on both sides")
        for instance in (self.forge, self.production):
            self.operation(instance.receive)
            self.assert_reading(instance, self.base | {1: forge_row})

    def test_one_subject_under_two_names_stays_one_and_two_homonyms_stay_two(self):
        self.connect()

        def named(instance, number, title, forms):
            dossier = exchange.linked(packed(number, entry(number, title=title), instance.origin), dict(names=dict(title=title, forms=forms)))
            self.operation(instance.accept, dossier)
            return dossier

        named(self.forge, 4, "Domain Name System", ["DNS"])
        named(self.forge, 5, "Overseas department", ["DOM"])
        named(self.forge, 8, "IA", ["AI"])
        named(self.production, 9, "AI", ["IA"])
        twin = named(self.production, 6, "DNS", ["Domain Name System"])
        named(self.production, 7, "DOM (web)", ["DOM", "Document Object Model"])
        self.assertEqual(3, self.operation(self.forge.send))
        self.assertEqual(2, self.operation(self.production.send))
        self.assert_conflict(self.production, twin, identity(4), "same subject")
        shown = exchange.Catalogue(self.production.current()).entries.keys()
        self.assertTrue({identity(n) for n in (4, 5, 7, 8, 9)} <= shown)
        self.assertNotIn(identity(6), shown)

    def test_same_title_created_with_distinct_identities(self):
        self.connect()
        first_row = entry(4, title="Shared title", text="Forge text")
        second_row = entry(5, title="Shared title", text="Production text")
        first = self.accept(self.forge, 4, first_row)
        second = self.accept(self.production, 5, second_row)
        self.assertEqual(1, self.operation(self.forge.send))
        tip = self.remote_tip()
        self.assertEqual(0, self.operation(self.production.send))
        self.assertEqual(tip, self.remote_tip())
        self.assert_wire(4, first)
        self.assertEqual({}, self.remote_dossier(5))
        self.assert_conflict(self.production, second, identity(4), "same title")
        for instance in (self.forge, self.production):
            self.operation(instance.receive)
            with self.subTest(origin=instance.origin):
                self.assert_reading(instance, self.base | {4: first_row})
        with self.subTest(surface="operator status"):
            status = json.dumps(self.production.status())
            for key in (first.identity, second.identity):
                self.assertIn(key, status)

    def test_pending_destinations_two_instances_and_fresh_reader(self):
        from knowledge_destinations import identity as subject_id, graph
        from knowledge_references import run
        from v1_links import digest

        self.connect()
        sid = subject_id("One precise sense")
        key = identity(1)
        reference = dict(title="Future topic", sense="One precise sense", kind="is_a", generation=1, name="",
                         proof=dict(digest=digest(self.base[1]["article"]["lead"]), refs=["register"]),
                         anchor=[digest(self.base[1]["article"]["lead"]), 0, 8])
        first = packed(1, self.base[1])
        # Both exchange the same source revision with independent decisions.
        self.operation(self.forge.accept, exchange.navigated(first, {"references": {sid: reference}}))
        self.operation(self.production.accept, exchange.navigated(first, {"trails": {"register": {"year": "2024"}}}))
        self.operation(self.production.send)
        self.operation(self.forge.send)
        snapshot = exchange.Catalogue(self.forge.current()).dossiers()
        self.assertIn("trails", snapshot[key].meta["navigation"])
        self.assertIn(sid, graph(snapshot)[1])
        page = self.remote_git("show", "HEAD:" + address(1) + "/README.md").decode()
        self.assertIn("extensions/subjects/", page)
        self.assertIn("[Original]", page)
        paths = self.remote_git("ls-tree", "-r", "--name-only", "HEAD").decode().splitlines()
        bridge, = [name for name in paths if sid in name]
        self.assertIn("Fiche à venir", self.remote_git("show", "HEAD:" + bridge).decode())
        rename = [dict(op="rename", subject=sid, title="Renamed topic")]
        preview = run(self.forge, self.root, rename)
        with self.assertRaises(ValueError):
            run(self.forge, self.root, rename, "wrong")
        self.assertTrue(run(self.forge, self.root, rename, preview["approval"])["applied"])
        self.assertFalse(run(self.forge, self.root, rename, preview["approval"])["applied"])
        second = exchange.navigated(packed(4, entry(4, title="Renamed topic")), {"binding": sid})
        self.operation(self.forge.accept, second)
        self.operation(self.forge.send)
        self.assertIn("Lire la fiche", self.remote_git("show", "HEAD:" + bridge).decode())
        installed = self.instance("restored", self.base, origin="production")
        self.operation(installed.receive)
        restored = exchange.Catalogue(installed.current()).dossiers()
        self.assertEqual(identity(4), graph(restored)[1][sid]["target"])
        self.assertEqual(first.entry, restored[key].entry)
        self.operation(self.forge.accept, exchange.withdraw(restored[key]))
        self.operation(self.forge.send)
        self.assertIn("Lire la fiche", self.remote_git("show", "HEAD:" + bridge).decode())
        self.assertEqual(graph(exchange.Catalogue(self.forge.current()).dossiers())[1][sid]["incoming"], [])
        self.operation(self.forge.accept, exchange.withdraw(second))
        self.operation(self.forge.send)
        self.operation(installed.receive)
        self.assertNotIn(sid, self.remote_git("ls-tree", "-r", "--name-only", "HEAD").decode())
        current = exchange.Catalogue(installed.current())
        self.assertNotIn(sid, graph(current.dossiers() | current.withdrawn)[1])

    def test_reject_cyclic_or_corrupt_subjects(self):
        from knowledge_destinations import identity as subject_id, graph
        a, b = subject_id("A"), subject_id("B")
        self.assertNotEqual(a, b)
        ref = dict(title="Same", name="", sense="B", kind="is_a", anchor=None, generation=1)
        first, second = [packed(i, self.base[i]) for i in (1, 2)]
        from v1_links import digest
        def proof(d):
            return dict(digest=digest(d.entry["article"]["lead"]), refs=["register"])
        left = exchange.navigated(first, dict(binding=a, references={b: dict(ref, proof=proof(first))}))
        right = exchange.navigated(second, dict(binding=b, references={a: dict(ref, sense="A", proof=proof(second))}))
        with self.assertRaisesRegex(ValueError, "Cyclic"):
            graph({left.identity: left, right.identity: right})
        with self.assertRaises(exchange.Refused):
            exchange.navigated(first, dict(references={a: ref}))
        with self.assertRaises(exchange.Refused):
            exchange.navigated(first, dict(trails={"register": {"query": "private"}}))
        for field in ({"passage": "internal query"}, {"passage": "PMC123 body 1", "pmc": "PMC999"},
                      {"passage": "#private"}, {"passage": "PMC123 body 1", "pmc": "PMC123", "via": "europepmc"},
                      {"journal": "https://private.invalid/"}, {"doi": "10.1234/https://private"}):
            with self.assertRaises(exchange.Refused):
                exchange.navigated(first, dict(trails={"register": field}))

    def test_label_rename_and_layout_break(self):
        import knowledge_destinations as dest
        first = packed(1, self.base[1])
        body = first.entry["article"]["lead"]
        stamp = dest.links.digest(body)
        sid = dest.identity("Subject")
        initial = dict(title="Subject", sense="Subject", kind="related", generation=1, name="",
                       proof=dict(digest=stamp, refs=["register"]), anchor=[stamp, 0, len(b"Original lead")])
        a = dict(initial, name="Label", label_generation=1)
        b = dict(initial, title="New name", generation=2)
        both = dest.combined_reference(sid, a, b)
        with self.assertRaisesRegex(ValueError, "Conflicting decisions"):
            dest.combined_reference(sid, initial, dict(initial, anchor=None))
        self.assertEqual(both, dest.combined_reference(sid, b, a))
        self.assertEqual((both["title"], both["name"]), ("New name", "Label"))
        first = exchange.navigated(first, {"references": {sid: both}})
        retained = dest.retained(first, first.entry["article"])
        self.assertEqual(retained["references"][sid], both)
        split = exchange.pack(first.identity, first.entry, group=first.meta["group"], alias=first.meta["alias"],
                              filename=first.meta["filename"], origin="forge",
                              layout=json.dumps({"texts": {stamp: [[1, "p"]]}}).encode())
        hidden = exchange.together(split, first)
        self.assertEqual(hidden.meta["navigation"], retained)
        self.assertFalse(dest.graph({hidden.identity: hidden})[0][hidden.identity]["links"])
        shown = exchange.together(first, hidden)
        self.assertEqual(shown.meta["navigation"], retained)
        self.assertTrue(dest.graph({shown.identity: shown})[0][shown.identity]["links"])
        with self.assertRaises(exchange.Refused):
            exchange.pack(first.identity, first.entry, group=first.meta["group"], alias=first.meta["alias"],
                          filename=first.meta["filename"], origin="forge", extra={"navigation": retained},
                          layout=json.dumps({"texts": {stamp: [[999, "p"]]}}).encode())

    def test_withdrawal_from_before_a_binding_keeps_the_address_hidden(self):
        from knowledge_destinations import identity as subject_id, graph
        self.connect()
        sid = subject_id("One destination")
        item = packed(1, self.base[1])
        self.operation(self.forge.accept, exchange.navigated(item, {"binding": sid}))
        self.operation(self.forge.send)
        self.operation(self.production.accept, exchange.withdraw(item))
        self.operation(self.production.send)
        self.operation(self.forge.receive)
        for side in (self.forge, self.production):
            catalogue = exchange.Catalogue(side.current())
            gone = catalogue.withdrawn[item.identity]
            self.assertEqual(gone.meta["navigation"]["binding"], sid)
            self.assertNotIn(sid, graph(catalogue.dossiers() | catalogue.withdrawn)[1])

    def test_competing_bindings_are_reported(self):
        from knowledge_destinations import identity as subject_id, graph
        self.connect()
        sid = subject_id("One destination")
        for n, side in ((1, self.forge), (2, self.production)):
            self.operation(side.accept, exchange.navigated(packed(n, self.base[n]), {"binding": sid}))
        self.operation(self.production.send)
        self.operation(self.forge.receive)
        self.assertIn("different publications", self.forge.conflicts()[0]["reason"])
        self.assertEqual(graph(exchange.Catalogue(self.forge.current()).dossiers())[1][sid]["target"], identity(2))

    def test_sender_publishes_withdrawal_of_previously_sent_knowledge(self):
        earlier = self.connect()
        known = packed(1, self.base[1])
        removed = exchange.withdraw(known)
        self.operation(self.forge.accept, removed)
        self.assert_reading(self.forge, {n: row for n, row in self.base.items() if n != 1})
        sent = self.operation(self.forge.send)
        self.operation(self.production.receive)
        with self.subTest(surface="remote"):
            self.assertEqual(1, sent)
            self.assert_wire(1, removed)
        with self.subTest(surface="receiving reader"):
            self.assert_reading(self.production, {n: row for n, row in self.base.items() if n != 1})
        self.assert_wire(1, known, commit=earlier)

    def test_a_release_changed_without_its_dates_gets_its_own_registry(self):
        self.accept(self.forge, 4, entry(4))
        first = self.forge.released().registry
        path, dates = self.forge.release / "meanings.json", self.forge.release.stat()
        path.write_bytes(tree.encode({identity(1): "one"}))
        before = self.forge.released().registry["rows"][identity(1)]["meta"]
        info = path.stat()
        path.write_bytes(tree.encode({identity(1): "two"}))
        os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns))
        after = self.forge.released().registry["rows"][identity(1)]["meta"]
        path.unlink()
        os.utime(self.forge.release, ns=(dates.st_atime_ns, dates.st_mtime_ns))
        self.assertEqual(("one", "two"), (before["meaning"], after["meaning"]))
        self.assertEqual(first, self.forge.released().registry)

    def test_two_knowledges_with_the_same_file_name_both_stay(self):
        """Two instances can choose the same name. The one read first takes it, and the other one gets its own."""
        def accept(number, name):
            self.operation(self.forge.accept, exchange.pack(identity(number), entry(number), group="catalogue/fixtures", alias=f"subject-{number}", filename=name, origin="production"))

        # An ordinary name, then the one that another knowledge has from its identity.
        for installed, incoming, name in ((5, 4, "subject-5.json"), (7, 6, f"{identity(7)}.json")):
            accept(installed, name)
            accept(incoming, name)
            now = self.forge.current()
            shown = exchange.Catalogue(now)
            self.assertLessEqual({identity(installed), identity(incoming)}, shown.dossiers().keys())
            files, _ = exchange.assemble({**shown.dossiers(), **shown.withdrawn}, project())
            stored = tree.scan(now)
            self.assertEqual(files.keys(), stored.keys())
            for name in files:
                self.assertEqual(files[name], stored[name], name)

    def test_another_code_reads_the_present_edition_again(self):
        self.accept(self.forge, 4, entry(4, target=1))
        now = self.forge.current()
        with patch.object(exchange.Exchange, "read_by_the_site") as read:
            self.operation(self.forge.build)
            read.assert_not_called()  # Nothing changed, neither the knowledges nor the code.
            for name in ("read_by", "written_by", "judged_by"):
                with patch.object(exchange, name, return_value=name):
                    read.reset_mock()
                    self.operation(self.forge.build)
                    if name != "judged_by":
                        read.assert_called_once()
                self.assertEqual(self.forge.current(), now)
        refused = exchange.Refused("this code refuses the edition")
        with patch.object(exchange, "read_by", return_value="stricter"), patch.object(exchange.Exchange, "read_by_the_site", side_effect=refused):
            with self.assertRaisesRegex(exchange.Refused, "this code refuses"):
                self.operation(self.forge.build)

    def test_received_withdrawal_overrides_the_release_and_survives_rebuild(self):
        former = self.connect()
        known = packed(1, self.base[1])
        removed = exchange.withdraw(known)
        self.remote_commit({address(1): None} | wire(1, removed))
        rows = {n: row for n, row in self.base.items() if n != 1}
        for instance in (self.forge, self.production):
            self.assertTrue(self.operation(instance.receive))
            self.assert_reading(instance, rows)
            self.operation(instance.build)
            self.assert_reading(instance, rows)
        self.assert_wire(1, removed)
        self.assert_wire(1, known, commit=former)

    def test_offline_correction_replayed_after_remote_withdrawal(self):
        former = self.connect()
        original = packed(1, self.base[1])
        correction = entry(1, revision=2, previous=self.base[1], text="Offline correction")
        losing = self.accept(self.production, 1, correction)
        self.assert_reading(self.production, self.base | {1: correction})
        removed = exchange.withdraw(original)
        tip = self.remote_commit({address(1): None} | wire(1, removed))
        self.assertEqual(0, self.operation(self.production.send))
        self.assertEqual(tip, self.remote_tip())
        self.assert_wire(1, removed)
        self.assert_wire(1, original, commit=former)
        self.assert_conflict(self.production, losing, identity(1), "withdrawn")
        self.assert_reading(self.production, {n: row for n, row in self.base.items() if n != 1})

    def test_explicit_republication_after_withdrawal_restores_the_full_history(self):
        first = self.connect()
        original = packed(1, self.base[1])
        removed = exchange.withdraw(original)
        withdrawn = self.remote_commit({address(1): None} | wire(1, removed))
        self.operation(self.production.receive)
        self.assert_reading(self.production, {n: row for n, row in self.base.items() if n != 1})
        restored = packed(1, entry(1, revision=2, previous=self.base[1], text="Explicitly republished upstream"))
        self.remote_commit(wire(1, restored))
        for instance in (self.forge, self.production):
            self.operation(instance.receive)
            self.assert_reading(instance, self.base | {1: restored.entry})
        self.assert_wire(1, original, commit=first)
        self.assert_wire(1, removed, commit=withdrawn)
        self.assert_wire(1, restored)

    def test_a_new_publication_after_a_withdrawal_keeps_every_accepted_revision(self):
        self.connect()
        second = entry(1, revision=2, text="Second", previous=self.base[1])
        self.accept(self.forge, 1, second)
        self.operation(self.forge.accept, exchange.withdraw(packed(1, second)))
        self.assertNotIn(identity(1), exchange.Catalogue(self.forge.current()).entries)
        with self.assertRaisesRegex(exchange.Refused, "accepted revision would change"):
            self.operation(self.forge.accept, packed(1, entry(1, revision=3, text="Alone")))
        self.operation(self.forge.send)
        self.operation(self.production.receive)
        self.remote_commit(wire(1, packed(1, entry(1, revision=3, text="Alone"))))
        self.operation(self.production.receive)
        self.assertNotIn(identity(1), exchange.Catalogue(self.production.current()).entries)
        self.assertIn("accepted revision", self.production.status()["aside"][identity(1)])
        self.remote_commit(wire(1, packed(1, entry(1, revision=3, text="Complete", previous=second))))
        self.operation(self.production.receive)
        self.assertEqual(3, exchange.Catalogue(self.production.current()).entries[identity(1)][1]["article"]["revision"])

    def test_a_correction_received_keeps_our_links_on_the_texts_it_left_alone(self):
        self.connect()
        article = self.base[1]["article"]
        lead, body = article["lead"], article["sections"][0]["text"]
        mark = lambda text: exchange.kept.__globals__["digest"](text)
        from knowledge_destinations import identity as subject_id
        sid = subject_id("Persistent mention")
        ref = dict(title="Persistent mention", sense="Persistent mention", kind="related", generation=1,
                   name="", proof=dict(digest=mark(body), refs=["register"]), anchor=None)
        self.operation(self.forge.accept, exchange.navigated(packed(1, self.base[1]), {"references": {sid: ref}}))
        self.operation(self.forge.link, {identity(1): dict(texts={mark(lead): [[0, 4, identity(2)]], mark(body): [[0, 4, identity(3)]]})})
        self.operation(self.forge.send)
        # The other side corrected the lead of an edition that it knew without links.
        row = entry(1, revision=2, text="Original", previous=self.base[1])
        row["article"]["lead"] = "Another lead."
        self.remote_commit({f"{address(1)}/links.json": None} | wire(1, packed(1, row)))
        self.operation(self.forge.send)
        for side in (self.forge, self.production):
            self.operation(side.receive)
            read = exchange.Catalogue(side.current()).dossiers()[identity(1)]
            self.assertEqual((read.revision, list(read.links["texts"])), (2, [mark(body)]))
            self.assertEqual(read.meta["navigation"]["references"][sid], ref)

    def test_a_withdrawal_without_its_proof_hides_nothing(self):
        self.connect()
        second = entry(1, revision=2, text="Second", previous=self.base[1])
        self.accept(self.forge, 1, second)
        self.operation(self.forge.send)
        honest = json.loads(exchange.withdraw(packed(1, second)).files["exchange.json"])
        for accepted in (None, {"2": "0" * 64}, {"2": honest["accepted"]["2"]}):
            meta = {key: value for key, value in dict(honest, accepted=accepted).items() if value is not None}
            changes = {name: None for name in wire(1, packed(1, second))}
            changes[f"{address(1)}/exchange.json"] = (b"100644", tree.encode(meta))
            former = self.remote_tip()
            self.remote_commit(changes)
            self.operation(self.forge.receive)
            self.assertIn(identity(1), exchange.Catalogue(self.forge.current()).entries, accepted)
            self.assertIn("proof", self.forge.status()["aside"][identity(1)])
            self.remote_commit(wire(1, packed(1, second)))
            self.assertNotEqual(former, self.remote_tip())

    def test_an_edition_refused_by_the_forge_changes_no_page(self):
        self.connect()
        self.accept(self.forge, 1, entry(1, revision=2, text="Second", previous=self.base[1]))
        self.operation(self.forge.send)
        names = self.remote_git("ls-tree", "-r", "--name-only", exchange.LOCAL, "--", address(1)).decode().split()
        pages = {name: self.remote_git("show", f"{exchange.LOCAL}:{name}") for name in names if name.endswith("README.md")}
        self.assertEqual(2, len(pages))
        self.remote_commit(wire(1, packed(1, entry(1, revision=3, text="Alone"))))
        self.accept(self.forge, 4, entry(4))
        self.operation(self.forge.send)
        self.assertEqual(pages, {name: self.remote_git("show", f"{exchange.LOCAL}:{name}") for name in pages})

    def test_a_withdrawal_installed_without_proof_is_never_ended(self):
        gone = exchange.withdraw(packed(1, self.base[1]))
        bare = exchange.Dossier(gone.identity, {key: value for key, value in gone.meta.items() if key != "accepted"})
        self.assertFalse(exchange.continues(bare, packed(1, entry(1, revision=3, text="Alone"))))
        self.assertTrue(exchange.continues(gone, packed(1, entry(1, revision=2, previous=self.base[1]))))

    def test_a_correction_made_elsewhere_never_breaks_the_page_to_browse(self):
        self.connect()
        self.operation(self.forge.send)
        page = f"{address(1)}/README.md"
        before = self.remote_git("show", f"{exchange.LOCAL}:{page}")
        self.operation(self.production.receive)
        self.accept(self.production, 1, entry(1, revision=2, text="Second", previous=self.base[1]))
        self.operation(self.production.send)
        self.assertEqual(before, self.remote_git("show", f"{exchange.LOCAL}:{page}"))
        self.operation(self.forge.send)
        self.assertIn(b"Second", self.remote_git("show", f"{exchange.LOCAL}:{page}"))

    def test_a_cut_after_the_change_keeps_the_hour_of_the_former_edition(self):
        self.connect()
        self.accept(self.forge, 4, entry(4))
        former = self.forge.current()
        os.utime(former, (1, 1))
        real = exchange.write

        def cut(path, data):
            real(path, data)
            if path.name == "current":
                raise KeyboardInterrupt

        with patch.object(exchange, "write", cut), self.assertRaises(KeyboardInterrupt):
            self.forge.accept(packed(5, entry(5)))
        self.assertNotEqual(former, self.forge.current())
        self.operation(self.forge.accept, packed(6, entry(6)))
        self.assertTrue(former.is_dir())
        self.assertEqual({identity(4), identity(5), identity(6)}, self.forge.waiting().keys())

    def test_a_text_already_shown_never_leaves_the_queue(self):
        self.connect()
        shown, real = self.forge.current(), self.forge.status

        def full(**fields):
            if fields and self.forge.current() != shown:
                raise OSError(errno.ENOSPC, "full")
            return real(**fields)

        with patch.object(self.forge, "status", full):
            self.forge.accept(packed(4, entry(4)))
        self.assertIn(identity(4), exchange.Catalogue(self.forge.current()).entries)
        self.assertEqual({identity(4)}, self.forge.waiting().keys())

    def test_a_knowledge_of_a_later_format_keeps_its_page_and_its_place(self):
        self.connect()
        self.operation(self.forge.send)
        self.assertFalse(self.forge.stale())
        page = f"{address(1)}/README.md"
        before = self.remote_git("show", f"{exchange.LOCAL}:{page}")
        later = json.loads(packed(1, self.base[1]).files["exchange.json"])
        self.remote_commit({f"{address(1)}/exchange.json": (b"100644", tree.encode(dict(later, format=2)))})
        self.operation(self.forge.receive)
        self.assertTrue(self.forge.stale())
        self.accept(self.forge, 4, entry(4))
        self.operation(self.forge.send)
        self.assertEqual(before, self.remote_git("show", f"{exchange.LOCAL}:{page}"))
        lists = b"".join(self.remote_git("show", f"{exchange.LOCAL}:{name}") for name in
                         self.remote_git("ls-tree", "-r", "--name-only", exchange.LOCAL, "--", "knowledges/navigation").decode().split())
        self.assertIn(identity(1).encode(), lists)
        # Even when the other side removed the page while it rewrote the folder.
        self.remote_commit({page: None})
        self.accept(self.forge, 5, entry(5))
        self.operation(self.forge.send)
        self.assertEqual(before, self.remote_git("show", f"{exchange.LOCAL}:{page}"))
        self.assertIn(identity(4).encode(), lists)

    def test_a_source_file_never_travels_and_an_unknown_addition_does(self):
        base = "knowledges/00/article-" + "0" * 24
        for name in ("index.php", "tool.PY", "page.html", "run.sh", "a.phar", "notes.c"):
            self.assertIsNone(exchange.PATH.fullmatch(f"{base}/{name}"), name)
        for name in ("record.json", "extension.bin", "README.md", "assets/diagram.png"):
            self.assertIsNotNone(exchange.PATH.fullmatch(f"{base}/{name}"), name)

        for path in ("knowledges/notes.c", "knowledges/notes.txt", "knowledges/navigation/x.json", "app/index.md"):
            self.assertIsNone(exchange.PATH.fullmatch(path), path)
        for path in ("knowledges/README.md", "knowledges/navigation/catalogue/README.md", "knowledges/omniscenda/README.en.md", "knowledges/extensions/audio/a.ogg"):
            self.assertIsNotNone(exchange.PATH.fullmatch(path), path)

    def test_an_address_with_a_login_is_refused(self):
        with self.assertRaisesRegex(exchange.Refused, "must not hold a login"):
            exchange.Exchange(folder=self.root / "elsewhere", origin="forge", remote="https://name:word@example.invalid/x.git")

    def test_unknown_manifest_field_and_listed_file_survive_a_round_trip(self):
        self.connect()
        row = entry(4, text="Text carrying an extension")
        dossier = packed(4, row)
        files = dict(dossier.files, **{"extension.bin": b"\x00\xffopaque extension\n"})
        meta = deepcopy(dossier.meta)
        meta["futureField"] = {"encoding": 7, "values": [False, "opaque"]}
        meta["files"]["extension.bin"] = hashlib.sha256(files["extension.bin"]).hexdigest()
        files["exchange.json"] = tree.encode(meta)
        tip = self.remote_commit(wire(4, exchange.Dossier(identity(4), meta, files=files)))
        self.operation(self.production.receive)
        self.assert_reading(self.production, self.base | {4: row})
        prod_row = entry(5, text="Independent addition in the next push")
        prod_copy = self.accept(self.production, 5, prod_row)
        self.assertEqual(1, self.operation(self.production.send))
        self.assertNotEqual(tip, self.remote_tip())
        self.assertEqual(files, self.remote_dossier(4))
        self.assert_wire(5, prod_copy)
        self.operation(self.forge.receive)
        self.assert_reading(self.forge, self.base | {4: row, 5: prod_row})

    def test_unknown_field_and_file_survive_a_correction_by_an_older_reader(self):
        self.connect()
        old = packed(1, self.base[1])
        files = dict(old.files, **{"extension.bin": b"\x00\xffmust survive the edit\n"})
        meta = deepcopy(old.meta)
        meta["futureField"] = {"rendering": "extended"}
        meta["files"]["extension.bin"] = hashlib.sha256(files["extension.bin"]).hexdigest()
        files["exchange.json"] = tree.encode(meta)
        self.remote_commit(wire(1, exchange.Dossier(identity(1), meta, files=files)))
        self.operation(self.production.receive)
        self.assert_reading(self.production, self.base)
        corrected = entry(1, revision=2, previous=self.base[1], text="Corrected without changing the extension")
        # Carry forward the manifest from the accepted dossier, just as pack's extra argument documents.
        readable, _ = self.production.knowledges(self.production.tip(exchange.LOCAL))
        previous = readable[identity(1)]
        edited = exchange.pack(identity(1), corrected, group=meta["group"], alias=meta["alias"],
                               filename=meta["filename"], origin="production", extra=previous.meta)
        self.operation(self.production.accept, edited)
        self.assertEqual(1, self.operation(self.production.send))
        self.operation(self.forge.receive)
        self.assert_reading(self.forge, self.base | {1: corrected})
        arrived = self.remote_dossier(1)
        self.assertEqual(meta["futureField"], json.loads(arrived["exchange.json"])["futureField"])
        self.assertEqual(files["extension.bin"], arrived.get("extension.bin"), "Unknown file bytes lost")
        self.assertEqual(meta["files"]["extension.bin"],
                         json.loads(arrived["exchange.json"])["files"].get("extension.bin"))

    def test_newer_format_keeps_last_readable_revision_and_reports_the_id(self):
        self.connect()
        revised = packed(1, entry(1, revision=2, previous=self.base[1], text="Future record"))
        updated = dict(revised.meta, format=exchange.FORMAT + 1)
        files = dict(revised.files, **{"exchange.json": tree.encode(updated)})
        other_row = entry(4, text="Readable record in the same commit")
        other = packed(4, other_row)
        self.remote_commit(wire(1, exchange.Dossier(identity(1), updated, files=files)) | wire(4, other))
        self.assertTrue(self.operation(self.production.receive))
        self.assert_reading(self.production, self.base | {4: other_row})
        self.assertRegex(self.production.status()["aside"][identity(1)], "later application")
        self.assertEqual(files, self.remote_dossier(1))
        self.assert_wire(4, other)
        with patch.object(exchange, "FORMAT", updated["format"]):
            self.assertTrue(self.operation(self.production.build))
        self.assert_reading(self.production, self.base | {1: revised.entry, 4: other_row})

    def test_invalid_knowledge_is_set_aside_alone(self):
        self.connect()
        invalid = packed(1, entry(1, revision=2, previous=self.base[1], text="Broken on the wire"))
        incoming = wire(1, invalid)
        incoming[f"{address(1)}/record.json"] = (b"100644", b"{}\n")
        other_row = entry(4, text="Independent valid record")
        other = packed(4, other_row)
        self.remote_commit(incoming | wire(4, other))
        self.assertTrue(self.operation(self.production.receive))
        self.assert_reading(self.production, self.base | {4: other_row})
        self.assertEqual({identity(1)}, set(self.production.status()["aside"]))
        self.assertRegex(self.production.status()["aside"][identity(1)], "changed|invalid")
        self.assert_wire(4, other)
        self.assertEqual(b"{}\n", self.remote_dossier(1)["record.json"])

    def test_invalid_illustration_does_not_block_an_independent_knowledge(self):
        self.connect()
        base = packed(4, entry(4, text="Record with a malformed illustration placement"))
        assets = {"diagram.json": b"{}\n", "diagram.png": b"invalid image"}
        assets["index.json"] = tree.encode({name: hashlib.sha256(raw).hexdigest() for name, raw in assets.items()})
        files = base.files | {f"assets/{name}": raw for name, raw in assets.items()}
        meta = dict(base.meta, files={name: hashlib.sha256(raw).hexdigest()
                                     for name, raw in files.items() if name != "exchange.json"})
        files["exchange.json"] = tree.encode(meta)
        invalid = exchange.Dossier(identity(4), meta, files=files)
        valid = packed(5, entry(5, text="Valid neighbour of an invalid illustration"))
        self.remote_commit(wire(4, invalid) | wire(5, valid))
        self.assert_wire(4, invalid)
        self.assert_wire(5, valid)
        self.assertTrue(self.operation(self.production.receive))
        self.assert_reading(self.production, self.base | {5: valid.entry})
        self.assertIn(identity(4), self.production.status()["aside"])

    def assert_unsafe_branch_refused(self, path, mode, raw):
        start = self.connect()
        before = self.reading_snapshot(self.production)
        added = packed(4, entry(4, text="Valid neighbour on the unsafe branch"))
        bad = self.remote_commit(wire(4, added) | {path: (mode, raw)})
        with self.assertRaisesRegex(exchange.Refused, "something else than knowledges"):
            self.operation(self.production.receive)
        self.assert_unchanged(self.production, before)
        self.assert_reading(self.production, self.base)
        self.assertEqual(bad, self.remote_tip())
        expected = dict(added.files)
        if path.startswith(address(4) + "/"):
            expected[path.removeprefix(address(4) + "/")] = raw
        self.assertEqual(expected, self.remote_dossier(4))
        self.assertTrue(self.remote_git("ls-tree", "-r", bad, "--", path).startswith(mode + b" blob "))
        self.assert_wire(1, packed(1, self.base[1]), commit=start)

    def test_branch_containing_code_is_refused_entirely(self):
        self.assert_unsafe_branch_refused("app/bin/unexpected.py", b"100644", b"# Inert test file\n")

    def test_branch_containing_a_symlink_is_refused_entirely(self):
        self.assert_unsafe_branch_refused(f"{address(4)}/link", b"120000", b"record.json")

    def test_branch_containing_an_executable_is_refused_entirely(self):
        self.assert_unsafe_branch_refused(f"{address(4)}/executable", b"100755", b"fixture only\n")

    def test_rewritten_branch_is_refused(self):
        start = self.connect()
        published = packed(4, entry(4, text="Already received"))
        self.remote_commit(wire(4, published))
        self.operation(self.production.receive)
        before = self.reading_snapshot(self.production)
        fork = packed(5, entry(5, text="Unrelated replacement root"))
        rewritten = self.remote_commit(wire(5, fork), rewrite=True)
        with self.assertRaises(exchange.Refused):
            self.operation(self.production.receive)
        self.assert_unchanged(self.production, before)
        self.assert_reading(self.production, self.base | {4: published.entry})
        self.assertEqual(rewritten, self.remote_tip())
        self.assert_wire(5, fork)
        self.assert_wire(1, packed(1, self.base[1]), commit=start)

    def test_interrupted_reception_keeps_old_edition_and_can_be_replayed(self):
        self.connect()
        before = self.reading_snapshot(self.production)
        added = packed(4, entry(4, text="Received after retry"))
        incoming = self.remote_commit(wire(4, added))
        run = subprocess.run

        def run_with_timeout(command, **kwargs):
            if "fetch" in command:
                raise subprocess.TimeoutExpired(command, 5)
            return run(command, **kwargs)

        with patch.object(exchange.sp, "run", side_effect=run_with_timeout):
            with self.assertRaisesRegex(exchange.Refused, r"git fetch: TimeoutExpired"):
                self.operation(self.production.receive)
        self.assert_unchanged(self.production, before)
        self.assertEqual(incoming, self.remote_tip())
        self.assertTrue(self.operation(self.production.receive))
        self.assert_reading(self.production, self.base | {4: added.entry})
        self.assert_wire(4, added)

    def test_interrupted_push_keeps_unsent_text_and_can_be_replayed(self):
        start = self.connect()
        row = entry(4, text="Retained despite interrupted push")
        added = self.accept(self.forge, 4, row)
        before = tree.scan(self.forge.current())
        run = subprocess.run

        def broken_pipe(command, **kwargs):
            if "push" in command:
                raise BrokenPipeError(errno.EPIPE, "simulated interrupted Git transport")
            return run(command, **kwargs)

        with patch.object(exchange.sp, "run", side_effect=broken_pipe):
            with self.assertRaisesRegex(exchange.Refused, r"git push: BrokenPipeError"):
                self.operation(self.forge.send)
        # Rejoining can recreate an equivalent local commit at a different timestamp.
        self.assertEqual(before, tree.scan(self.forge.current()))
        self.assertEqual(start, self.remote_tip())
        self.assertEqual(start, self.forge.tip(exchange.REMOTE))
        pending, _ = self.forge.knowledges(self.forge.tip(exchange.LOCAL))
        self.assertEqual(added.files, pending[identity(4)].files)
        self.assert_reading(self.production, self.base)
        self.assertEqual(1, self.operation(self.forge.send))
        self.assert_wire(4, added)
        self.assertEqual(1, len(self.additions(start)))
        self.operation(self.production.receive)
        self.assert_reading(self.production, self.base | {4: row})

    @contextmanager
    def lost_push_reply(self):
        run = subprocess.run
        pushes = []

        def lost_reply(command, **kwargs):
            completed = run(command, **kwargs)
            if "push" in command:
                pushes.append(command)
                self.assertEqual(0, completed.returncode, completed.stderr)
                raise subprocess.TimeoutExpired(command, 5)
            return completed

        with patch.object(exchange.sp, "run", side_effect=lost_reply):
            yield pushes

    def test_push_applied_but_response_lost_is_confirmed_without_a_duplicate(self):
        start = self.connect()
        self.forge.observer = "first"
        row = entry(4, text="Applied before transport failure")
        added = self.accept(self.forge, 4, row)
        with self.lost_push_reply() as pushes:
            with self.assertRaisesRegex(exchange.Refused, r"git push: TimeoutExpired"):
                self.operation(self.forge.send)
            accepted = self.remote_tip()
            self.assertNotEqual(start, accepted)
            self.assert_wire(4, added)
            self.assert_reading(self.forge, self.base | {4: row})
            pending = self.forge.status()
            clone = self.root / "clone.git"
            self.git("clone", "--bare", str(self.remote), str(clone))
            for field, value in (("remote", str(clone)), ("observer", "second")):
                with patch.object(self.forge, field, value):
                    for action in (self.forge.receive, self.forge.send):
                        with self.assertRaisesRegex(exchange.Refused, "original instance and remote"):
                            self.operation(action)
                    self.assertEqual(self.forge.status(), pending)
            # A different repository at the very same address also contains
            # this commit. Its presence does not identify who pushed it.
            self.remote.rename(self.root / "original.git")
            clone.rename(self.remote)
            self.assertEqual(0, self.operation(self.forge.send))
            after = self.forge.status()
            self.assertEqual(after["observedAtSource"], ["first", self.forge.source()])
            for key in ("sent", "sentCommit", "sentAtSource"):
                self.assertEqual(pending.get(key), after.get(key))
        self.assertEqual(1, len(pushes))
        self.assertEqual(accepted, self.remote_tip())
        self.assertEqual(accepted, self.forge.tip(exchange.REMOTE))
        self.assertEqual(1, len(self.additions(start)))
        self.operation(self.production.receive)
        self.assert_reading(self.production, self.base | {4: row})
        self.assertEqual(accepted, self.forge.status().get("observedCommit"))

    def fail_edition_write(self, instance):
        original = Path.write_bytes
        writes = []
        editions = instance.folder / "editions"

        def no_space(path, data):
            if path.is_relative_to(editions) and path.relative_to(editions).parts[0].endswith(".pending"):
                writes.append(path)
                if len(writes) == 2:
                    raise OSError(errno.ENOSPC, "simulated full edition volume", path)
            return original(path, data)

        return patch.object(Path, "write_bytes", no_space)

    def test_full_disk_during_receive_keeps_the_edition_and_retry_recovers(self):
        self.connect()
        before = self.reading_snapshot(self.production)
        row = entry(4, text="Readable after disk space returns")
        added = packed(4, row)
        tip = self.remote_commit(wire(4, added))
        with self.fail_edition_write(self.production):
            with self.assertRaisesRegex(OSError, "simulated full edition volume"):
                self.operation(self.production.receive)
        self.assert_unchanged(self.production, before)
        self.assertEqual(tip, self.remote_tip())
        self.assert_wire(4, added)
        self.assertTrue(self.operation(self.production.receive))
        self.assert_reading(self.production, self.base | {4: row})
        self.assertEqual(tip, self.production.tip(exchange.REMOTE))

    def test_full_disk_during_accept_can_retry_the_same_knowledge(self):
        tip = self.connect()
        before_path = self.forge.current()
        before = snapshot(before_path)
        row = entry(1, revision=2, previous=self.base[1], text="Correction retried after ENOSPC")
        changed = packed(1, row)
        with self.fail_edition_write(self.forge):
            with self.assertRaisesRegex(OSError, "simulated full edition volume"):
                self.operation(self.forge.accept, changed)
        self.assertEqual(before_path, self.forge.current())
        self.assertEqual(before, snapshot(self.forge.current()))
        self.assertEqual(tip, self.remote_tip())
        self.operation(self.forge.accept, changed)
        with self.subTest(retry="identical acceptance"):
            self.assert_reading(self.forge, self.base | {1: row})
        self.operation(self.forge.build)
        self.assert_reading(self.forge, self.base | {1: row})
        self.assertEqual(tip, self.remote_tip())
        self.assertEqual(b"1\n", self.forge.git("rev-list", "--count", f"{tip}..{exchange.LOCAL}"))

    def test_deploy_older_and_newer_releases_preserving_data_and_tombstones(self):
        self.connect()
        remote_row = entry(1, revision=2, previous=self.base[1], text="Received revision")
        remote_copy = packed(1, remote_row)
        removed = exchange.withdraw(packed(2, self.base[2]))
        tip = self.remote_commit(wire(1, remote_copy) | {address(2): None} | wire(2, removed))
        self.operation(self.production.receive)
        expected = {1: remote_row, 3: self.base[3]}
        self.assert_reading(self.production, expected)

        older = self.instance("older-release", self.base, folder=self.production.folder, origin="production")
        self.operation(older.build)
        self.assert_reading(older, expected)
        new_row = entry(1, revision=3, previous=remote_row, text="Newer bundled revision")
        newer = self.instance("newer-release", self.base | {1: new_row}, folder=self.production.folder,
                              origin="production")
        with patch.object(exchange, "BUILD", exchange.BUILD + 1):
            self.assertTrue(self.operation(newer.build))
        self.assert_reading(newer, expected | {1: new_row})
        self.operation(older.build)
        with self.subTest(stage="rollback"):
            self.assert_reading(older, expected | {1: new_row})
        self.assertEqual(tip, older.tip(exchange.REMOTE))
        self.assertEqual(tip, self.remote_tip())
        self.assert_wire(1, remote_copy)
        self.assert_wire(2, removed)

    def test_disappearance_without_withdrawal_does_not_remove_a_received_knowledge(self):
        self.connect()
        retained = packed(4, entry(4, text="Must survive an unexplained disappearance"))
        former = self.remote_commit(wire(4, retained))
        self.operation(self.production.receive)
        self.assert_reading(self.production, self.base | {4: retained.entry})
        missing = self.remote_commit({address(4): None})
        self.operation(self.production.receive)
        self.assert_reading(self.production, self.base | {4: retained.entry})
        self.assertEqual(missing, self.remote_tip())
        self.assert_wire(4, retained, commit=former)
        self.assertEqual({}, self.remote_dossier(4))

    def test_new_head_cannot_erase_or_rewrite_earlier_revisions(self):
        self.connect()
        r2 = entry(1, revision=2, previous=self.base[1], text="The second approved revision")
        self.remote_commit(wire(1, packed(1, r2)))
        self.operation(self.production.receive)
        self.assert_reading(self.production, self.base | {1: r2})
        before = self.reading_snapshot(self.production)
        rewritten = entry(1, text="Replacement for the first approved revision")
        r3 = packed(1, entry(1, revision=3, previous=rewritten, text="New head omitting revision two"))
        self.remote_commit({address(1): None} | wire(1, r3))
        try:
            self.operation(self.production.receive)
        except exchange.Refused:
            self.assert_unchanged(self.production, before)
        self.assert_reading(self.production, self.base | {1: r2})

    def test_relations_to_absent_then_withdrawn_knowledge_stay_in_records(self):
        self.connect()
        source = packed(4, entry(4, text="Contains a typed relation", target=5))
        self.remote_commit(wire(4, source))
        self.operation(self.production.receive)
        self.assert_reading(self.production, self.base | {4: source.entry})

        def related_links():
            files = tree.scan(self.production.current())
            docs = tree.reading_index(files)[identity(4)]["documents"]
            return list(docs["1"]["en"]["links"].values())

        self.assertNotIn(["article", identity(5)], related_links())
        target = packed(5, entry(5, text="Target that arrives later"))
        before_withdrawal = self.remote_commit(wire(5, target))
        self.operation(self.production.receive)
        self.assert_reading(self.production, self.base | {4: source.entry, 5: target.entry})
        self.assertIn(["article", identity(5)], related_links())
        removed = exchange.withdraw(target)
        self.remote_commit({address(5): None} | wire(5, removed))
        self.operation(self.production.receive)
        self.assert_reading(self.production, self.base | {4: source.entry})
        self.assertNotIn(["article", identity(5)], related_links())
        self.assert_wire(4, source)
        self.assert_wire(5, removed)
        self.assert_wire(5, target, commit=before_withdrawal)

    def test_two_processes_contending_for_one_instance(self):
        self.connect()
        before = self.reading_snapshot(self.production)
        row = entry(4, text="Only the lock holder applies this knowledge")
        added = packed(4, row)
        tip = self.remote_commit(wire(4, added))
        bundled = entry(3, revision=2, previous=self.base[3], text="New release during receipt")
        deploying = self.instance("deploy-during-receive", self.base | {3: bundled},
                                  folder=self.production.folder, origin="production")
        env = dict(os.environ, OS_KNOWLEDGE_HOME=str(self.production.folder),
                   OS_KNOWLEDGE_REMOTE=str(self.remote), OS_KNOWLEDGE_ORIGIN="production")
        cwd = self.production.release.parent

        def cli(instance, action):
            return subprocess.run([sys.executable, "-IB", "-c", CLI, action],
                                  cwd=instance.release.parent, env=env, capture_output=True, timeout=6)

        with subprocess.Popen([sys.executable, "-IB", "-c", LOCKED_RECEIVE], cwd=cwd, env=env,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as holder:
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(holder.stdout, selectors.EVENT_READ)
                    self.assertTrue(selector.select(timeout=6), "First process did not reach fetch")
                    self.assertEqual(b"FETCH WITH LOCK\n", holder.stdout.readline())
                for instance, action in ((self.production, "receive"), (deploying, "build")):
                    second = cli(instance, action)
                    self.assertEqual(1, second.returncode)
                    self.assertIn(b"another exchange is running", second.stderr)
                    self.assert_unchanged(self.production, before)
                    self.assert_code_unchanged()
                _, error = holder.communicate(b"resume\n", timeout=8)
                self.assertEqual(0, holder.returncode, error.decode())
            finally:
                if holder.poll() is None:
                    holder.kill()
                    holder.communicate(timeout=5)
        self.assert_code_unchanged()
        self.assert_reading(self.production, self.base | {4: row})
        self.assertEqual(tip, self.production.tip(exchange.REMOTE))
        self.assert_wire(4, added)
        deployed = self.operation(cli, deploying, "build")
        self.assertEqual(0, deployed.returncode, deployed.stderr)
        self.assert_reading(deploying, self.base | {3: bundled, 4: row})

    def test_the_forge_starts_the_branch_once_with_exact_addresses_and_pages(self):
        index = dict(entries=[[f"chosen-{n}", identity(n), f"subject-{n}.json", ["article", "versions", "history"]] for n in BASE_IDS])
        with self.assertRaisesRegex(exchange.Refused, "only the forge"):
            self.operation(self.production.start, index)
        self.assertEqual(3, self.operation(self.forge.start, index))
        tip = self.remote_tip()
        names = self.remote_git("ls-tree", "-r", "--name-only", tip).decode().split()
        self.assertTrue(all(name.startswith("knowledges/") for name in names))
        self.assertTrue({"knowledges/README.md", "knowledges/navigation/catalogue/README.md", f"{address(1)}/README.md"} <= set(names))
        self.assertNotIn(b"tools/dev", self.remote_git("show", f"{tip}:knowledges/README.md"))
        self.assertEqual("chosen-1", json.loads(self.remote_dossier(1)["exchange.json"])["alias"])
        self.operation(self.production.receive)
        self.assert_reading(self.production, self.base)
        for again in (self.forge, self.instance("second-forge", self.base, origin="forge")):
            with self.assertRaisesRegex(exchange.Refused, "already"):
                self.operation(again.start, index)
        self.assertEqual(tip, self.remote_tip())

    def test_the_forge_refreshes_the_pages_of_a_knowledge_made_elsewhere(self):
        self.operation(self.forge.start)
        self.operation(self.production.receive)
        self.accept(self.production, 4, entry(4, title="Made in production"))
        self.operation(self.production.send)
        self.operation(self.forge.receive)
        self.assertTrue(self.forge.stale())
        self.assertEqual(0, self.operation(self.forge.send))
        self.assertIn(b"Made in production", self.remote_git("show", f"{self.remote_tip()}:{address(4)}/README.md"))
        self.assertFalse(self.forge.stale())
        before = self.remote_tip()
        self.operation(self.forge.send)
        self.assertEqual(before, self.remote_tip())

    # Faults shown by the second independent review.

    def test_first_reception_cannot_rewrite_a_released_revision(self):
        rewritten = entry(1, text="Replacement for the released text")
        incoming = packed(1, entry(1, revision=2, previous=rewritten, text="New head on a rewritten base"))
        self.remote_commit(wire(1, incoming))
        self.operation(self.production.receive)
        self.assert_reading(self.production, self.base)
        self.assertIn("accepted revision", self.production.status()["aside"][identity(1)])

    def test_a_release_cannot_omit_a_revision_already_read(self):
        self.connect()
        second = entry(1, revision=2, previous=self.base[1], text="Read here")
        self.remote_commit(wire(1, packed(1, second)))
        self.operation(self.production.receive)
        third = entry(1, revision=3, previous=self.base[1], text="Released without revision two")
        newer = self.instance("omitting-release", self.base | {1: third}, folder=self.production.folder, origin="production")
        self.operation(newer.build)
        self.assert_reading(newer, self.base | {1: second})
        self.assertIn("release", newer.status()["aside"][identity(1)])

    def test_a_withdrawal_survives_a_cut_a_restart_and_a_silent_branch(self):
        self.connect()
        removed = exchange.withdraw(packed(1, self.base[1]))
        self.remote_commit({address(1): None} | wire(1, removed))
        rows = {n: row for n, row in self.base.items() if n != 1}
        git = self.production.git

        def cut(*args, **options):
            if args[0] == "update-ref":
                raise exchange.Refused("cut before the local reference")
            return git(*args, **options)

        with patch.object(self.production, "git", side_effect=cut), self.assertRaises(exchange.Refused):
            self.operation(self.production.receive)
        self.operation(self.production.build)
        self.assert_reading(self.production, rows)
        self.operation(self.production.receive)
        self.remote_commit({address(1): None})
        self.operation(self.production.receive)
        self.assert_reading(self.production, rows)

    def test_code_that_came_and_left_still_refuses_the_branch(self):
        self.connect()
        before = self.reading_snapshot(self.production)
        self.remote_commit({"app/bin/unexpected.py": (b"100644", b"# Inert test file\n")})
        self.remote_commit({"app/bin/unexpected.py": None})
        with self.assertRaisesRegex(exchange.Refused, "history of the branch"):
            self.operation(self.production.receive)
        self.assert_unchanged(self.production, before)

    def test_a_knowledge_folder_behind_a_link_is_refused(self):
        code = self.production.release.parent
        link = self.root / "elsewhere"
        link.symlink_to(code)
        self.addCleanup(link.unlink)
        with self.assertRaisesRegex(exchange.Refused, "link"):
            exchange.Exchange(folder=link / "knowledge", release=self.production.release, origin="production")
        self.assertFalse((code / "knowledge").exists())

    def test_the_edition_of_a_running_visit_stays_an_hour_after_its_replacement(self):
        self.connect()
        former = self.production.current()
        os.utime(former, (1, 1))
        self.remote_commit(wire(4, packed(4, entry(4))))
        self.operation(self.production.receive)
        self.assertNotEqual(former, self.production.current())
        self.assertTrue(former.is_dir())

    def test_the_loser_of_a_title_stays_hidden_even_when_a_release_holds_it(self):
        self.connect()
        first = packed(4, entry(4, title="Shared title", text="First on the branch"))
        self.accept(self.production, 5, entry(5, title="Shared title", text="Second"))
        self.remote_commit(wire(4, first))
        self.operation(self.production.receive)
        shipped = self.instance("release-with-loser", self.base | {5: entry(5, title="Shared title", text="Second")}, folder=self.production.folder, origin="production")
        self.operation(shipped.build)
        self.assert_reading(shipped, self.base | {4: first.entry})

    def test_a_place_too_long_is_set_aside_alone(self):
        self.connect()
        good = packed(4, entry(4))
        bad = packed(5, entry(5))
        meta = dict(bad.meta, group="catalogue/" + "a" * 145)
        files = dict(bad.files, **{"exchange.json": tree.encode(meta)})
        self.remote_commit(wire(4, good) | wire(5, exchange.Dossier(identity(5), meta, files=files)))
        self.operation(self.production.receive)
        self.assert_reading(self.production, self.base | {4: good.entry})
        self.assertIn(identity(5), self.production.status()["aside"])

    def test_an_unknown_file_beside_an_earlier_revision_survives_a_correction(self):
        self.connect()
        second = packed(1, entry(1, revision=2, previous=self.base[1], text="Second"))
        files = dict(second.files, **{"revisions/1/reading-note.txt": b"kept\n"})
        meta = dict(second.meta, files=dict(second.meta["files"], **{"revisions/1/reading-note.txt": hashlib.sha256(b"kept\n").hexdigest()}))
        files["exchange.json"] = tree.encode(meta)
        self.remote_commit(wire(1, exchange.Dossier(identity(1), meta, files=files)))
        self.operation(self.production.receive)
        self.operation(self.production.accept, packed(1, entry(1, revision=3, previous=second.entry, text="Third"), "production"))
        self.operation(self.production.send)
        self.assertEqual(b"kept\n", self.remote_dossier(1)["revisions/1/reading-note.txt"])

    def test_waiting_knowledges_leave_on_time_after_a_cut(self):
        self.connect()
        self.accept(self.production, 4, entry(4))
        self.production.status(waitingSince=None)
        self.assertFalse(self.production.due())
        with patch.object(exchange.time, "time", return_value=exchange.time.time() + 7200):
            self.assertTrue(self.production.due())

    def test_a_lost_answer_then_a_correction_elsewhere_is_no_conflict(self):
        self.connect()
        row = entry(4, text="Arrived, answer lost")
        self.accept(self.forge, 4, row)
        run = subprocess.run

        def lost(command, **kwargs):
            done = run(command, **kwargs)
            if "push" in command:
                raise subprocess.TimeoutExpired(command, 5)
            return done

        with patch.object(exchange.sp, "run", side_effect=lost), self.assertRaises(exchange.Refused):
            self.operation(self.forge.send)
        self.operation(self.production.receive)
        corrected = entry(4, revision=2, previous=row, text="Corrected elsewhere")
        self.accept(self.production, 4, corrected)
        self.operation(self.production.send)
        self.operation(self.forge.receive)
        self.assertEqual([], self.forge.conflicts())
        self.assert_reading(self.forge, self.base | {4: corrected})

    def test_a_withdrawal_never_hides_a_later_correction(self):
        self.connect()
        self.operation(self.forge.accept, exchange.withdraw(packed(1, self.base[1])))
        corrected = entry(1, revision=2, previous=self.base[1], text="Corrected before the withdrawal arrived")
        self.accept(self.production, 1, corrected)
        self.operation(self.production.send)
        self.operation(self.forge.send)
        self.assertEqual("corrected on the other side after this withdrawal", self.forge.conflicts()[0]["reason"])
        self.assert_reading(self.forge, self.base | {1: corrected})

    def test_off_refuses_receive_and_send_with_pending_work_on_both_sides(self):
        self.connect()
        row = entry(4, text="Pending while exchange is off")
        added = self.accept(self.production, 4, row)
        other = packed(5, entry(5, text="Available remotely while disabled"))
        tip = self.remote_commit(wire(5, other))
        before = self.reading_snapshot(self.production)
        status = self.production.status()
        with patch.dict(os.environ, {"OS_KNOWLEDGE_EXCHANGE": "off"}):
            for operation in (self.production.receive, self.production.send):
                with self.subTest(operation=operation.__name__):
                    with self.assertRaisesRegex(exchange.Refused, "switched off"):
                        self.operation(operation)
                    self.assert_unchanged(self.production, before)
                    self.assertEqual(status, self.production.status())
                    self.assertEqual(tip, self.remote_tip())
        self.assert_reading(self.production, self.base | {4: row})
        self.assertEqual({}, self.remote_dossier(4))
        self.assert_wire(5, other)
        self.assertEqual(1, self.operation(self.production.send))
        self.assert_wire(4, added)
        self.assert_wire(5, other)
        self.assert_reading(self.production, self.base | {4: row, 5: other.entry})


if __name__ == "__main__":
    unittest.main()

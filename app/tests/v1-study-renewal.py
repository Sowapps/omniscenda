"""Exercise study grant continuation with disposable SQLite and synthetic keys."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import sys
import tempfile
from threading import Barrier
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import install
import investigate
import investigate_batch
from v1_campaign import call
from v1_core import Context, Problem, connect, digest
from v1_investigation import Investigation, private_json, read_private, study_path
from v1_study_renewal import HEAD, MAX_EXTENSION, RENEWAL_NOTICE


def store_fixture(_, home):
    """Supply only the application store and a synthetic founder to prepare."""
    home.mkdir(mode=0o700)
    keys = home / "keys"
    keys.mkdir(mode=0o700)
    (keys / "founder.key").write_text(digest(str(home)))
    with closing(connect(home)):
        return True


class Renewal(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.umask, os.umask(0o077))
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.home = self.root / "study"
        self.commission = dict(title="Synthetic observatory", target=dict(id="observatory", revision=0), limit=12)
        self.now = 1800000000
        self.enterContext(patch("time.time", side_effect=lambda: self.now))
        self.enterContext(patch.dict(os.environ, {"OS_READER_MODE": "public"}))
        self.enterContext(patch("v1_requests.articles", return_value=[]))
        self.enterContext(patch("model_adapter.invoke", side_effect=AssertionError("Unexpected provider call")))
        self.enterContext(patch("v1_library.load_host", side_effect=AssertionError("Unexpected source read")))
        self.prior = self.prepare(self.home, self.commission)
        self.now = self.prior
        self.admin = investigate.LocalAPI(self.home, self.home / "keys/founder.key")

    def prepare(self, home, commission, **state):
        with patch.object(install, "preflight", return_value=None), patch.object(install, "initialize", store_fixture):
            investigate.prepare(home, commission)
        with Investigation(home, **commission) as study:
            if state:
                study.save(**state)
        (home / "renewals").mkdir(mode=0o700)
        marker = read_private(home / "commission.json")
        self.assertEqual(set(marker), {"commission", "roles", "expires"})
        return marker["expires"]

    def test_interrupted_provision_can_reuse_the_same_reservation(self):
        target = self.root / "other"
        issued = []
        def interrupt(admin, domain, operation, **args):
            value = call(admin, domain, operation, **args)
            if operation == "O03":
                issued.append(value["id"])
                if len(issued) == 2:
                    raise RuntimeError("interrupted")
            return value
        with patch.object(investigate, "call", side_effect=interrupt):
            with self.assertRaisesRegex(RuntimeError, "interrupted"):
                self.prepare(target, self.commission)
        self.assertFalse(target.exists())
        self.prepare(target, self.commission)
        investigate.prepare(target, self.commission)
        self.assertEqual(len(self.records("grant", home=target)), 5)
        investigate.authorize(target, self.commission)

    def decision(self, reference="owner-1", *, home=None, commission=None, prior=None, expiry=None, approved=None):
        home = self.home if home is None else home
        commission = self.commission if commission is None else commission
        prior = self.prior if prior is None else prior
        expiry = self.prior + 1800 if expiry is None else expiry
        approved = self.now if approved is None else approved
        path = home / "renewals" / (reference + ".json")
        private_json(path, dict(home=str(home), commission=commission, approvedAt=approved,
                                previousExpires=prior, expires=expiry))
        return path

    def records(self, kind, *, home=None):
        with closing(connect(home or self.home, readonly=True)) as db:
            rows = db.execute("SELECT id,content FROM records WHERE kind=? ORDER BY id", (kind,))
            return {key: json.loads(content) for key, content in rows}

    def receipt_rows(self):
        with closing(connect(self.home, readonly=True)) as db:
            return [tuple(row) for row in db.execute("SELECT * FROM receipts ORDER BY actor,token")]

    def cli(self, reference, *options):
        args = ["investigate.py", "renew", "--home", str(self.home), "--id", "observatory",
                "--revision", "0", "--title", self.commission["title"], "--budget", "12", *options]
        if reference is not None:
            args.extend(["--authorization", reference])
        with patch.object(sys, "argv", args), redirect_stdout(StringIO()) as output:
            investigate.main()
        return json.loads(output.getvalue())

    def renew(self, reference="owner-1"):
        return investigate.renew(self.home, self.commission, reference)

    def refused(self, message, reference="owner-1"):
        grants, receipts = self.records("grant"), self.receipt_rows()
        with self.assertRaisesRegex(Problem, message):
            self.renew(reference)
        self.assertEqual(grants, self.records("grant"))
        self.assertEqual(receipts, self.receipt_rows())

    def test_expired_legacy_commission_through_cli(self):
        self.now += 60
        self.decision()
        with Investigation(self.home, **self.commission) as study:
            study.save(phase="held", turns=[dict(status="done", stage="study-assess", role="validator")],
                       budgetAmendments=[dict(reference="other-decision", authorizedTotal=18, prior=12, consumed=1)])
        path = study_path(self.home, "general", self.commission["target"])
        marker = self.home / "commission.json"
        files = [path, marker, *(self.home / "keys").iterdir()]
        before = {p: p.read_bytes() for p in files}
        grants = self.records("grant")
        actors = self.records("actor")
        role_settings = self.records("role_settings")
        policy = self.records("policy")
        with self.assertRaisesRegex(Problem, "Commission expired"):
            investigate.authorize(self.home, self.commission)
        result = self.cli("owner-1")
        self.assertEqual(result, dict(reference="owner-1", authority="founder", previousExpires=self.prior,
                                      expires=self.prior + 1800, recordedAt=self.now))
        self.assertEqual(self.cli("owner-1"), result)
        _, config = investigate.authorize(self.home, self.commission)
        self.assertEqual(config["expires"], result["expires"])
        self.assertEqual(self.records("grant"), {
            key: dict(row, expires=result["expires"], issuedAt=self.now, updated=self.now, revision=2)
            for key, row in grants.items()})
        self.assertEqual(self.records("actor"), actors)
        self.assertEqual(self.records("role_settings"), role_settings)
        self.assertEqual(self.records("policy"), policy)
        self.assertEqual({p: p.read_bytes() for p in files}, before)
        with closing(connect(self.home, readonly=True)) as db:
            ctx = Context(db, self.home, {}, "test")
            for key, row in grants.items():
                self.assertEqual(ctx.get("grant", key, 1), row)
            self.assertEqual(db.execute("SELECT count(*) FROM history WHERE operation='study:renew'").fetchone()[0], 5)

    def test_near_expiry_and_second_absolute_decision(self):
        self.now -= RENEWAL_NOTICE + 1
        self.decision()
        self.refused("near or expired")
        self.now += 1
        self.refused("near or expired")
        self.decision()
        first = self.renew()
        self.now = first["expires"]
        self.decision("owner-2", prior=first["expires"], expiry=self.now + MAX_EXTENSION)
        second = self.renew("owner-2")
        self.assertEqual(second["expires"], self.now + MAX_EXTENSION)
        self.refused("superseded")
        self.decision("owner-3", expiry=self.now + MAX_EXTENSION)
        self.refused("Stale", "owner-3")

    def test_conflicting_replay_and_absolute_upper_bound(self):
        self.decision(expiry=self.now + MAX_EXTENSION + 1)
        self.refused("bounded")
        self.decision(expiry=self.now + MAX_EXTENSION, approved=self.now - 1)
        self.refused("bounded")
        self.decision(approved=self.now + 1)
        self.refused("bounded")
        self.decision(expiry=self.now)
        self.refused("bounded")
        self.decision()
        self.renew()
        self.decision(expiry=self.prior + 120)
        self.refused("Conflicting study receipt")

    def test_missing_or_unproven_preparation(self):
        self.decision()
        with closing(connect(self.home, initialize=False)) as db:
            db.execute("DELETE FROM receipts WHERE json_extract(result,'$.status')='active'")
        self.refused("preparation receipt unavailable")

    def test_initialized_marker_requires_original_study_journal(self):
        self.decision()
        study_path(self.home, "general", self.commission["target"]).unlink()
        self.refused("Completed study preparation")
        self.assertFalse(study_path(self.home, "general", self.commission["target"]).exists())

    def test_approval_scope_owner_and_file_permissions(self):
        with self.assertRaisesRegex(Problem, "Invalid identifier"):
            self.cli(None)
        self.refused("owner renewal decision")
        path = self.decision(commission=dict(self.commission, limit=13))
        self.refused("does not match")
        self.decision()
        with self.assertRaisesRegex(Problem, "separate explicit amendment"):
            self.cli("owner-1", "--authorized-total", "13")
        path.chmod(0o644)
        self.refused("Private study required")
        path.chmod(0o600)
        with patch("v1_study_renewal.identity", return_value=({"id": "named-user"}, None)):
            self.refused("Study owner required")

    def test_scheduled_revocation_blocks_entire_study(self):
        self.now -= 600
        self.decision()
        grant = next(iter(self.records("grant").values()))
        call(self.admin, "general", "O08", id=grant["id"], revision=1, effectiveAt=self.now + 300,
             reason="Synthetic scheduled withdrawal")
        self.refused("changed or revoked")
        self.now = self.prior + 1
        self.refused("changed or revoked")

    def test_revocation_after_renewal_blocks_replay_and_next_generation(self):
        self.decision()
        result = self.renew()
        grant = next(iter(self.records("grant").values()))
        call(self.admin, "general", "O08", id=grant["id"], revision=2, reason="Synthetic withdrawal")
        self.refused("changed or revoked")
        self.now = result["expires"]
        self.decision("owner-2", prior=self.now, expiry=self.now + 100)
        self.refused("changed or revoked", "owner-2")

    def test_unrelated_domain_delegation(self):
        self.decision()
        grant = next(iter(self.records("grant").values()))
        call(self.admin, "other", "O07", principal=grant["principal"], actions=grant["actions"],
             ceiling=grant["ceiling"], expires=self.now + 100)
        self.refused("different accounts or grants")

    def test_altered_actions_and_history(self):
        self.decision()
        with closing(connect(self.home, initialize=False)) as db, db:
            db.execute("BEGIN")
            ctx = Context(db, self.home, {"id": "founder"}, "test")
            row = next(ctx.scan("grant"))[1]
            ctx.save("grant", row["id"], dict(row, actions=row["actions"][:-1]), row["revision"])
        self.refused("changed or revoked")

    def test_stale_subject_rolls_back(self):
        self.decision()
        with patch("v1_requests.articles", return_value=[dict(title=self.commission["title"])]):
            self.refused("existing title")

    def test_pinned_revision_is_checked_with_original_author(self):
        home = self.root / "revision"
        commission = dict(self.commission, target=dict(id="existing-article", revision=7))
        deadline = self.prepare(home, commission)
        self.now = deadline
        self.decision(home=home, commission=commission, prior=deadline, expiry=deadline + 100)
        article = dict(commission["target"], title=commission["title"], lang="fr")
        with patch("v1_requests.articles", return_value=[dict(article, revision=8)]):
            with self.assertRaisesRegex(Problem, "stale enrichment"):
                investigate.renew(home, commission, "owner-1")
        with patch("v1_requests.articles", return_value=[article]), \
                patch("v1_legacy.check_enrichment", return_value="fr") as current:
            investigate.renew(home, commission, "owner-1")
            ctx, target = current.call_args.args
            self.assertEqual(target, commission["target"])
            self.assertEqual(ctx.actor["editorialRole"], "author")

    def test_dispatch_still_obeys_absolute_deadline_and_single_charge(self):
        self.decision()
        result = self.renew()
        with Investigation(self.home, **self.commission) as study:
            study.authorize = lambda: investigate.authorize(self.home, self.commission)
            calls = []

            def synthetic(*args, usage, **kwargs):
                calls.append(args[0])
                usage.update(requests=1)
                return {"signal": "none"}

            for _ in range(2):
                study.turn("study-synthetic", "author", "Fixture", {}, invoke=synthetic)
            self.assertEqual(calls, ["Fixture"])
            self.assertEqual(len(study.state["turns"]), 1)
            self.now = result["expires"]
            with self.assertRaisesRegex(Problem, "Commission expired"):
                study.turn("study-next", "author", "Another turn", {}, invoke=synthetic)
            self.assertEqual(len(study.state["turns"]), 1)

    def test_unsettled_turn_and_job_block_writes(self):
        self.decision()
        with Investigation(self.home, **self.commission) as study:
            study.save(turns=[dict(status="running")])
        self.refused("reconcile")
        with Investigation(self.home, **self.commission) as study:
            study.save(turns=[])
        with closing(connect(self.home, initialize=False)) as db:
            ctx = Context(db, self.home, {"id": "founder"}, "test")
            ctx.save("job", "job-unsettled", dict(kind="acquisition", status="failed",
                                                attempts=[dict(id="attempt-unsettled", status="failed")]))
        self.refused("Reservation binding unavailable")

    def test_settled_failed_attempt_survives_renewal(self):
        self.decision()
        with closing(connect(self.home, initialize=False)) as db:
            ctx = Context(db, self.home, {"id": "founder"}, "test")
            attempt = dict(id="attempt-closed", status="stopped", effectState="none", reservationId="hold-closed")
            ctx.save("job", "job-closed", dict(kind="acquisition", status="stopped", attempts=[attempt]))
            ctx.save("capacityReservation", "hold-closed", dict(jobId="job-closed", attemptId="attempt-closed",
                                                               status="settled", amount=5, actual=2))
        jobs, reservations = self.records("job"), self.records("capacityReservation")
        self.renew()
        self.assertEqual(self.records("job"), jobs)
        self.assertEqual(self.records("capacityReservation"), reservations)

    def test_interruption_rolls_back_and_lost_reply_is_replayable(self):
        self.decision()
        grants, receipts = self.records("grant"), self.receipt_rows()
        original_save = Context.save

        def interrupt(ctx, kind, *args, **kwargs):
            original_save(ctx, kind, *args, **kwargs)
            if kind == "grant":
                raise KeyboardInterrupt

        with patch.object(Context, "save", interrupt), self.assertRaises(KeyboardInterrupt):
            self.renew()
        self.assertEqual(grants, self.records("grant"))
        self.assertEqual(receipts, self.receipt_rows())
        with patch("builtins.print", side_effect=BrokenPipeError), self.assertRaises(BrokenPipeError):
            self.cli("owner-1")
        prior = self.receipt_rows()
        self.assertTrue(any(row[1] == HEAD for row in prior))
        self.assertEqual(self.cli("owner-1")["expires"], self.prior + 1800)
        self.assertEqual(prior, self.receipt_rows())

    def test_competing_decisions_and_dispatch_lock(self):
        self.decision()
        self.decision("owner-2")
        with Investigation(self.home, **self.commission):
            self.refused("dispatch is busy")
        ready = Barrier(2)

        def compete(ref):
            ready.wait(timeout=3)
            try:
                return self.renew(ref)
            except Problem as error:
                self.assertEqual(error.status, 409)
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(compete, ("owner-1", "owner-2")))
        self.assertEqual(sum(row is not None for row in results), 1)
        self.assertEqual({row["revision"] for row in self.records("grant").values()}, {2})

    def test_batch_parent_and_child_preserve_separate_ledgers(self):
        parent = self.root / "batch"
        parent_commission = investigate_batch.commission("Synthetic batch", 60, 25)
        child = self.root / "child"
        child_commission = dict(self.commission, limit=8)
        parent_deadline = self.prepare(parent, parent_commission, phase="routed", pilot=25,
                                       reservations={"1": 8}, allocations={"1": 12})
        child_deadline = self.prepare(child, child_commission, phase="held", batchAllocation=12,
                                      brief=dict(request="Synthetic batch"))
        self.now = parent_deadline
        parent_path = study_path(parent, "general", parent_commission["target"])
        child_path = study_path(child, "general", child_commission["target"])
        prior = [p.read_bytes() for p in (parent_path, child_path)]
        parent_decision = self.decision(home=parent, commission=parent_commission, prior=parent_deadline,
                                        expiry=self.now + 300)
        private_json(child / "renewals/owner-1.json", read_private(parent_decision))
        with self.assertRaisesRegex(Problem, "does not match"):
            investigate.renew(child, child_commission, "owner-1")
        self.decision(home=child, commission=child_commission, prior=child_deadline, expiry=self.now + 300)
        investigate.renew(parent, parent_commission, "owner-1")
        self.assertEqual({row["revision"] for row in self.records("grant", home=child).values()}, {1})
        investigate.renew(child, child_commission, "owner-1")
        self.assertEqual([p.read_bytes() for p in (parent_path, child_path)], prior)


if __name__ == "__main__":
    unittest.main()

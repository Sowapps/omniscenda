"""Planned subjects and their chain: place, twins, order, refusals, cuts, stop and limits. No model, no network."""
import contextlib
import csv
import importlib.util
import io
import json
from pathlib import Path
import signal
import subprocess as sp
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

DEV = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DEV))
import planned
spec = importlib.util.spec_from_file_location("acquire", DEV / "acquire.py")
acquire = importlib.util.module_from_spec(spec)
spec.loader.exec_module(acquire)

# The stand-in follows one line of a plan at each call, so a test decides every outcome.
REVISE = """import json, pathlib, sys
assert sys.argv[2:] == ["--new"]
root = pathlib.Path(__file__).resolve().parents[2]
plan = json.loads((root / "plan.json").read_text())
with (root / "calls.txt").open("a") as out: out.write(sys.argv[1] + "\\n")
seen = (root / "calls.txt").read_text().splitlines().count(sys.argv[1])
outcome = plan.get(sys.argv[1], ["ok"])[min(seen, len(plan.get(sys.argv[1], ["ok"]))) - 1]
if outcome == "stop": (root / "local/state/acquire/STOP").touch()
if outcome == "silent": sys.exit(1)
if outcome == "deaf":
    import signal, time; signal.signal(signal.SIGINT, signal.SIG_IGN); time.sleep(60)
if outcome == "slow":
    import fcntl, time
    done = root / "published"
    lock = (root / "run.lock").open("a")
    try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError: sys.exit("NOT DELIVERED " + sys.argv[1] + ": this article is already being revised. Nothing was published.")
    if done.exists(): sys.exit("NOT DELIVERED " + sys.argv[1] + ": this subject is already published as « " + sys.argv[1] + " ». Nothing was published.")
    time.sleep(2); done.touch()
if outcome == "endless":
    import subprocess, time
    subprocess.Popen([sys.executable, "-c", f"import signal,time,pathlib; signal.signal(signal.SIGINT, signal.SIG_IGN); time.sleep(3); pathlib.Path({str(root / 'survivor')!r}).touch()"]); time.sleep(60)
print("Tokens 1,000, new 500")
if outcome in ("ok", "stop", "slow"): print("DELIVERED", sys.argv[1])
else: sys.exit("NOT DELIVERED " + sys.argv[1] + ": " + outcome)
"""

# The command is closed to the supervisor. The code it shares stays covered here.
acquire.retired = lambda: None

class Catalogue(unittest.TestCase):
    """The real programme and the real places."""
    def test_every_planned_group_has_one_named_place(self):
        root = planned.ROOT
        places = planned.table(root, "placements.tsv")
        with (root / "app/catalogue/questions.tsv").open(encoding="utf-8", newline="") as stream:
            groups = [row["group"] for row in csv.DictReader(stream, delimiter="\t")]
        self.assertEqual(sorted(row["group"] for row in places), sorted(groups))
        names = {}
        for row in places:
            self.assertRegex(row["placement"], r"^[a-z][a-z0-9-]*/[a-z][a-z0-9-]*$")
            for slug, name in zip(row["placement"].split("/"), (row["domain_fr"], row["topic_fr"])):
                self.assertEqual(names.setdefault(slug, name), name, "One slug, one name")
        # A reader of the English pages sees every domain in English.
        page = (root / "app/src/PrivateV1/WikiHtml.php").read_text(encoding="utf-8")
        for row in places:
            self.assertIn(f"'{row['placement'].split('/')[0]}'=>'", page)

    def test_no_two_planned_subjects_are_the_same_one(self):
        programme = planned.Programme()
        seen = {}
        for row in programme.subjects:
            name, told = planned.split(row["subject_fr"])
            for other, place in seen.setdefault(name, []):
                self.assertTrue(told and other and told != other or place != programme.places[row["group"]].split("/")[0], row["subject_fr"])
            seen[name].append((told, programme.places[row["group"]].split("/")[0]))

    def test_a_published_subject_is_never_missing(self):
        programme = planned.Programme()
        titles = {planned.plain(title) for title, _ in programme.published.values()}
        missing = programme.missing()
        self.assertFalse([r["subject_fr"] for r in missing if planned.plain(r["subject_fr"]) in titles])
        self.assertEqual(len(missing) + sum(programme.twin(r) is not None for r in programme.subjects), len(programme.subjects))


class Chain(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(dir="/tmp"))).resolve()
        for folder in ("app/catalogue", "scripts/dev/agents", "knowledges/01/article-0123456789abcdef01234567"):
            (self.root / folder).mkdir(parents=True)
        self.subjects = [("space.solar.01", "space.solar", "Mercure (planète)"), ("space.solar.02", "space.solar", "Soleil"), ("water.potable.01", "water.potable", "Eau"),
                         ("water.potable.02", "water.potable", "Pluie"), ("computing.networks.01", "computing.networks", "Mercure (logiciel)"), ("health.anatomy.01", "health.anatomy", "Rein")]
        (self.root / "app/catalogue/subjects.tsv").write_text("key\tgroup\tbatch\tsubject_fr\n" + "".join(f"{k}\t{g}\t1\t{t}\n" for k, g, t in self.subjects))
        (self.root / "app/catalogue/placements.tsv").write_text("group\tplacement\tdomain_fr\ttopic_fr\nspace.solar\tastronomie/systeme-solaire\tA\tS\n"
            "water.potable\teau/eau-potable\tE\tP\ncomputing.networks\tinformatique/reseaux\tI\tR\nhealth.anatomy\tmedecine/anatomie\tM\tN\n")
        key = "article-0123456789abcdef01234567"
        (self.root / f"knowledges/01/{key}/record.json").write_text(json.dumps(dict(id=key, revision=2, title="Mercure")))
        (self.root / "knowledges/index.json").write_text(json.dumps(dict(groups={key: "astronomie/systeme-solaire"})))
        (self.root / "scripts/dev/revise.py").write_text(REVISE)
        self.plan({})
        self.windows([10])
        for name, value in (("ROOT", self.root), ("HOME", self.root / "local/state/acquire"), ("PAUSE", 0.05), ("GRACE", 2)):
            self.enterContext(patch.object(acquire, name, value))
        self.enterContext(patch.dict(acquire.os.environ, OS_ACQUIRE_NEXT="1", OS_ACQUIRE_CODEX="1"))

    def plan(self, outcomes):
        (self.root / "plan.json").write_text(json.dumps(outcomes))

    def windows(self, shares):
        """One reading after the other, the last one for good. None is a reading that fails."""
        (self.root / "scripts/dev/agents/quota.py").write_text(f"""import json, pathlib, sys
path = pathlib.Path({str(self.root / "readings.txt")!r}); path.open("a").write("x")
shares = {shares!r}; share = shares[min(len(path.read_text()), len(shares)) - 1]
print("no answer" if share is None else json.dumps(dict(windows=[dict(minutes=300, used_percent=share), dict(minutes=10080, used_percent=5)])))
""")
        (self.root / "readings.txt").unlink(missing_ok=True)

    def launch(self, *args):
        out = io.StringIO()
        with patch.object(sys, "argv", ["acquire.py", *args]), contextlib.redirect_stdout(out):
            try:
                acquire.main()
                code = 0
            except SystemExit as stop:
                code = stop.code
        return code, out.getvalue()

    def calls(self):
        path = self.root / "calls.txt"
        return path.read_text().splitlines() if path.exists() else []

    def test_a_place_an_identity_and_a_twin(self):
        programme = planned.Programme(self.root)
        self.assertEqual([r["subject_fr"] for r in programme.missing()], ["Mercure (logiciel)", "Rein", "Soleil", "Eau", "Pluie"])
        self.assertEqual([r["subject_fr"] for r in programme.missing("water")], ["Eau", "Pluie"])
        article = programme.article(programme.find("rein"))
        self.assertEqual((article["group"], article["revision"], article["title"]), ("medecine/anatomie", 0, "Rein"))
        self.assertRegex(article["id"], r"^planned-[0-9a-f]{24}$")
        self.assertEqual(programme.twin(programme.find("Mercure (planète)")), "Mercure")
        self.assertIsNone(programme.find("Inconnu"))

    def test_the_next_subjects_are_taken_once(self):
        code, out = self.launch("--next", "3", "--claude", "2", "--codex", "1")
        self.assertEqual((code, sorted(self.calls())), (0, ["Mercure (logiciel)", "Rein", "Soleil"]), out)
        self.assertIn("Delivered 3, refused 0, left 0, tokens 3,000", out)

    def test_os_chooses_no_subject_and_no_other_client_by_itself(self):
        for value in ("", "0", "yes", None):
            with self.subTest(value=value), patch.dict(acquire.os.environ), contextlib.redirect_stderr(io.StringIO()) as told:
                acquire.os.environ.pop("OS_ACQUIRE_NEXT")
                if value is not None:
                    acquire.os.environ["OS_ACQUIRE_NEXT"] = value
                self.assertEqual(self.launch("--next", "2")[0], 2)
                self.assertIn("only the subjects that are named", told.getvalue())
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.launch()[0], 2, "A request without a title is refused")
        self.assertEqual(self.calls(), [])
        def clients():
            return {row["client"] for row in json.loads((acquire.HOME / "state.json").read_text())["done"].values()}
        for value in ("", "0", "many", "-1", None):
            with self.subTest(codex=value), patch.dict(acquire.os.environ), contextlib.redirect_stderr(io.StringIO()):
                acquire.os.environ.pop("OS_ACQUIRE_CODEX")
                if value is not None:
                    acquire.os.environ["OS_ACQUIRE_CODEX"] = value
                # Without a place for Codex nobody is left to work, and the command line cannot give one.
                self.assertEqual(self.launch("--titles", "Eau", "--claude", "0")[0], 2)
                self.assertEqual(self.launch("--titles", "Eau", "--codex", "1")[0], 2)
                self.assertEqual(self.launch("--status")[0], 0)
        self.assertEqual(self.calls(), [])
        with patch.dict(acquire.os.environ, OS_ACQUIRE_CODEX=""):
            self.assertEqual((self.launch("--titles", "Eau", "Pluie", "Rein")[0], clients()), (0, {"claude"}))
        self.assertEqual((self.launch("--titles", "Soleil", "--claude", "0")[0], clients()), (0, {"codex"}))
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.launch("--titles", "Mercure (logiciel)", "--codex", "2")[0], 2)

    def test_a_refusal_is_noted_tried_once_more_and_holds_nothing(self):
        self.plan({"Eau": ["no source answers"], "Pluie": ["token limit reached", "ok"]})
        code, out = self.launch("--titles", "Eau", "Pluie", "Rein", "--claude", "1", "--codex", "0")
        self.assertEqual((code, self.calls()), (1, ["Eau", "Pluie", "Rein", "Eau", "Pluie"]), out)
        self.assertIn("Delivered 2, refused 1", out)
        self.assertIn("Refused Eau: NOT DELIVERED Eau: no source answers", self.launch("--status")[1])

    def test_a_stop_and_a_cut_lose_nothing(self):
        self.plan({"Eau": ["stop"]})
        code, out = self.launch("--titles", "Eau", "Pluie", "Rein", "--claude", "1", "--codex", "0")
        self.assertEqual((code, self.calls()), (1, ["Eau"]), out)
        self.assertIn("still chosen", str(self.launch("--next", "1")[0]))
        # A killed run leaves its subject in the queue, since only an outcome removes it.
        code, out = self.launch("--resume", "--claude", "1", "--codex", "0")
        self.assertEqual((code, self.calls()), (0, ["Eau", "Pluie", "Rein"]), out)

    def test_a_full_window_is_waited_for_and_costs_no_try(self):
        self.windows([100, 100, 40])
        code, out = self.launch("--titles", "Eau", "--claude", "1", "--codex", "0")
        self.assertEqual(code, 0, out)
        self.assertEqual(out.count("waits for the renewal"), 1)
        self.plan({"Pluie": ["window", "ok"]})
        self.windows([40, 100, 40])
        code, out = self.launch("--titles", "Pluie", "--claude", "1", "--codex", "0")
        self.assertEqual(code, 0, out)
        self.assertIn("put back, Pluie", out)
        self.assertEqual(json.loads((acquire.HOME / "state.json").read_text())["done"]["Pluie"]["tries"], 1)

    def test_an_unreadable_quota_never_holds_the_work(self):
        self.windows([None])
        self.assertEqual(self.launch("--titles", "Eau", "--claude", "1", "--codex", "0")[0], 0)

    def test_the_volume_granted_is_respected(self):
        code, out = self.launch("--titles", "Eau", "Pluie", "Rein", "--tokens", "1500", "--claude", "1", "--codex", "0")
        self.assertEqual((code, self.calls()), (1, ["Eau", "Pluie"]), out)

    def test_a_volume_already_spent_is_never_forgotten(self):
        def spent():
            return json.loads((acquire.HOME / "state.json").read_text())["spent"]
        # Cut by a full window, then no other subject may start on a volume that is gone.
        self.plan({"Eau": ["window", "ok"]})
        self.windows([40, 100, 40])
        code, out = self.launch("--titles", "Eau", "Pluie", "--tokens", "1000", "--claude", "1", "--codex", "0")
        self.assertEqual((code, self.calls(), spent()), (1, ["Eau"], {"Eau": 1000}), out)
        self.assertIn("is reached. Go on with --resume --tokens N", out)
        # The operator grants more, and the same list goes on.
        code, out = self.launch("--resume", "--tokens", "5000", "--claude", "1", "--codex", "0")
        self.assertEqual((code, self.calls()), (0, ["Eau", "Eau", "Pluie"]), out)
        # A refusal, then a run that reports nothing: both count.
        self.plan({"Rein": ["refused", "silent"]})
        self.launch("--titles", "Rein", "--claude", "1", "--codex", "0")
        self.assertEqual(spent(), {"Rein": 1000 + acquire.UNKNOWN})

    def driver(self, pause, *args):
        return f"""import importlib.util, pathlib, sys
sys.path.insert(0, {str(DEV)!r})
spec = importlib.util.spec_from_file_location("acquire", {str(DEV / "acquire.py")!r}); a = importlib.util.module_from_spec(spec); spec.loader.exec_module(a); a.retired = lambda: None
a.ROOT, a.HOME, a.PAUSE, a.GRACE = pathlib.Path({str(self.root)!r}), pathlib.Path({str(acquire.HOME)!r}), {pause}, 2
sys.argv = ["acquire.py", *{list(args)!r}]; a.main()"""

    def chain(self, *args):
        """A chain in a process of its own, to interrupt or kill it for real."""
        work = sp.Popen([sys.executable, "-IB", "-c", self.driver(0.2, *args)], stdout=sp.PIPE, stderr=sp.STDOUT, text=True)
        limit = time.monotonic() + 10
        while not self.calls() and time.monotonic() < limit:
            time.sleep(0.05)
        time.sleep(0.4)
        return work

    def test_an_interrupted_chain_ends_its_runs_before_it_frees_the_lock(self):
        for stop in (signal.SIGINT, signal.SIGTERM):
            with self.subTest(stop=stop):
                self.plan({"Eau": ["slow"]})
                work = self.chain("--titles", "Eau", "Pluie", "--claude", "1", "--codex", "0")
                work.send_signal(stop)
                out = work.communicate(timeout=20)[0]
                state = json.loads((acquire.HOME / "state.json").read_text())
                self.assertEqual((work.returncode, state["queue"], state["done"]), (1, ["Eau", "Pluie"], {}), out)
                time.sleep(2)
                self.assertFalse((self.root / "published").exists(), "The run was still at work")
                self.launch("--forget")
                (self.root / "calls.txt").unlink()

    def test_a_killed_chain_loses_no_subject(self):
        self.plan({"Eau": ["slow"]})
        work = self.chain("--titles", "Eau", "--claude", "1", "--codex", "0")
        work.kill(); work.communicate()
        # Its run survives and publishes. The next chain waits for it and recognizes the result.
        code, out = self.launch("--resume", "--claude", "1", "--codex", "0")
        self.assertEqual(code, 0, out)
        self.assertIn("an earlier run is at work", out)
        state = json.loads((acquire.HOME / "state.json").read_text())
        self.assertEqual((state["done"]["Eau"]["tries"], state["spent"]), (1, {"Eau": 1000}), "The volume of the surviving run counts")

    def test_a_run_that_ignores_the_interruption_does_not_hold_the_chain(self):
        self.plan({"Eau": ["deaf"]})
        work = self.chain("--titles", "Eau", "--claude", "1", "--codex", "0")
        start = time.monotonic()
        work.send_signal(signal.SIGTERM)
        out = work.communicate(timeout=20)[0]
        self.assertLess(time.monotonic() - start, 6, out)

    def test_a_chain_that_waits_ends_at_once(self):
        self.windows([100])
        code = sp.Popen([sys.executable, "-IB", "-c", self.driver(60, "--titles", "Eau", "--claude", "1", "--codex", "0")], stdout=sp.PIPE, stderr=sp.STDOUT, text=True)
        time.sleep(1.5)
        code.send_signal(signal.SIGTERM)
        self.assertIn("waits for the renewal", code.communicate(timeout=8)[0])

    def test_what_is_left_can_be_given_up(self):
        self.launch("--titles", "Eau", "Pluie", "--tokens", "1000", "--claude", "1", "--codex", "0")
        self.assertIn("left 0", self.launch("--forget")[1])
        self.assertEqual(self.launch("--titles", "Rein", "--claude", "1", "--codex", "0")[0], 0)

    def test_a_subject_named_twice_is_taken_once(self):
        code, out = self.launch("--titles", "Eau", "eau", "--claude", "1", "--codex", "0")
        self.assertEqual((code, self.calls()), (0, ["Eau"]), out)

    def test_a_run_that_never_ends_leaves_nothing_behind(self):
        self.plan({"Eau": ["endless", "ok"]})
        with patch.object(acquire, "RUN", 1):
            code, out = self.launch("--titles", "Eau", "--claude", "1", "--codex", "0")
        self.assertEqual(code, 0, out)
        time.sleep(3)
        self.assertFalse((self.root / "survivor").exists())

    def test_refused_choices(self):
        for value in ("-1", "0"):
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(self.launch("--next", value)[0], 2)
        for args, message in ((("--titles", "Inconnu"), "Not a planned subject"), (("--titles", "Mercure (planète)"), "Already published"), (("--next", "2", "--group", "zzz"), "No planned subject")):
            self.assertIn(message, str(self.launch(*args)[0]))
        self.assertEqual(self.calls(), [])

    def test_one_chain_at_a_time(self):
        import fcntl
        acquire.HOME.mkdir(parents=True)
        with (acquire.HOME / "run.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertIn("Another chain", str(self.launch("--next", "1")[0]))



class Retired(unittest.TestCase):
    def test_the_command_sends_to_os_and_starts_nothing(self):
        for command in (["acquire.py", "--titles", "Eau"], ["acquire.py", "--resume"], ["acquire.py", "--next", "2"], ["revise.py", "Eau", "--new"], ["revise.py", "Lune"]):
            done = sp.run([sys.executable, "-IB", str(DEV / command[0]), *command[1:]], capture_output=True, text=True, timeout=20)
            self.assertEqual(done.returncode, 1, command)
            self.assertIn("OS acquires knowledges itself", done.stderr)


if __name__ == "__main__":
    unittest.main()

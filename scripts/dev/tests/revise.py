"""One command per article: selection, limits, resumption, refusal and exact delivery. No model, no network."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / "revise.py"
spec = importlib.util.spec_from_file_location("revise", SOURCE)
revise = importlib.util.module_from_spec(spec)
spec.loader.exec_module(revise)
KEY = "article-0123456789abcdef01234567"

# Merge through the real repository, as the hosting service does.
GH = r'''#!/usr/bin/env python3
import json, os, subprocess as sp, sys
remote, args = os.environ["REMOTE"], sys.argv[1:]
option = lambda name: args[args.index(name) + 1]
git = lambda *a: sp.check_output(["git", "-C", remote, *a], text=True).strip()
log = open(os.environ["GH_LOG"], "a"); print(" ".join(args[:2]), file=log)
if args[1] == "list": print("[]")
elif args[1] == "create": print(option("--head") + ">" + option("--base"))
elif args[1] == "view": print(json.dumps(dict(mergeable=os.environ.get("MERGEABLE", "MERGEABLE"), headRefOid=git("rev-parse", args[2].split(">")[0]))))
elif args[1] == "merge":
    head, base = args[2].split(">")
    assert git("rev-parse", head) == option("--match-head-commit")
    commit = git("commit-tree", head + "^{tree}", "-p", base, "-p", head, "-m", "Merge")
    git("update-ref", "refs/heads/" + base, commit)
'''


def record(revision, title="Lac Fictif", identifier=KEY):
    return dict(id=identifier, revision=revision, title=title)


def turn(status="done", tokens=100, **extra):
    return dict(status=status, usage=dict(total_tokens=tokens, cached_input_tokens=tokens // 2), **extra)

# The command is closed to the supervisor. The code it shares stays covered here.
revise.retired = lambda: None

class Selection(unittest.TestCase):
    def test_exact_title_and_current_revision(self):
        rows = [record(1), record(2), record(1, "Lac Autre", "article-b")]
        self.assertEqual(revise.find("  lac   FICTIF ", rows)["revision"], 2)
        with self.assertRaisesRegex(revise.Stop, "Close titles: Lac Autre, Lac Fictif"):
            revise.find("Lac", rows)
        with self.assertRaisesRegex(revise.Stop, "several"):
            revise.find("Lac Fictif", [record(1), record(1, identifier="article-b")])


class Command(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory(dir="/tmp"))).resolve()
        self.root, self.remote = self.base / "project", self.base / "remote.git"
        env = dict(GIT_AUTHOR_NAME="T", GIT_AUTHOR_EMAIL="t@example.org", GIT_COMMITTER_NAME="T", GIT_COMMITTER_EMAIL="t@example.org",
                   REMOTE=str(self.remote), GH_LOG=str(self.base / "gh.log"), GIT_CONFIG_GLOBAL="/dev/null",
                   PATH=str(self.base) + ":" + os.environ["PATH"])
        self.enterContext(patch.dict(os.environ, env))
        (self.base / "gh").write_text(GH)
        (self.base / "gh").chmod(0o755)
        sp.run(["git", "init", "-q", "--bare", "-b", "main", self.remote], check=True)
        self.git("init", "-q", "-b", "main", self.root, cwd=self.base)
        self.file = self.root / "knowledges/01" / KEY / "record.json"
        self.file.parent.mkdir(parents=True)
        self.file.write_text(json.dumps(record(1)))
        (self.root / "knowledges/index.json").write_text(json.dumps(dict(depth=1, groups={KEY: "geographie/lacs"})))
        (self.root / ".gitignore").write_text("/local/\n/app/*\n!/app/catalogue/\n")
        self.git("add", "."); self.git("commit", "-qm", "Start"); self.git("remote", "add", "origin", self.remote)
        self.git("push", "-q", "origin", "main", "main:develop"); self.git("fetch", "-q")
        self.enterContext(patch.object(revise, "ROOT", self.root))
        self.studies, self.calls = {}, []
        self.enterContext(patch.object(revise.Revision, "study", lambda s, home: self.studies.get(str(home))))
        self.enterContext(patch.object(revise.Revision, "investigate", self.investigate))
        self.real_synchronize = revise.Revision.synchronize
        self.enterContext(patch.object(revise.Revision, "synchronize", self.synchronize))
        self.check = revise.Revision.check
        self.enterContext(patch.object(revise.Revision, "check", lambda s, checkout: None))
        self.enterContext(patch.object(revise.Revision, "keep", lambda s, checkout, commit: commit))  # Covered by losses.py.
        self.answers, self.refused = [], 0

    def git(self, *args, cwd=None):
        return sp.check_output(["git", *map(str, args)], cwd=cwd or self.root, text=True).strip()

    def investigate(self, home, action, *extra):
        self.calls.append((home.name, action, extra))
        if action == "prepare":
            home.mkdir(parents=True, exist_ok=True)
            self.mandate(home, time.time() + 6 * 3600)
        elif action == "renew":
            return sp.CompletedProcess([], self.refused, "", "Unsettled study job." if self.refused else "")
        else:
            self.studies[str(home)] = self.answers.pop(0)
            if not self.studies[str(home)]["turns"]:
                return sp.CompletedProcess([], 1, "", "The operator workspace is reserved.")
        return sp.CompletedProcess([], 0, "", "")

    def mandate(self, home, expires):
        path = home / "commission.json"
        path.write_text(json.dumps(dict(commission=dict(title="Lac Fictif"), expires=int(expires))))
        path.chmod(0o600)

    def synchronize(self, home, checkout, branch, identifier):
        self.git("worktree", "add", "-q", "-B", branch, checkout, "origin/develop")
        (checkout / self.file.relative_to(self.root)).write_text(json.dumps(record(2)))
        self.git("commit", "-qam", "Synchronize", cwd=checkout)
        return self.git("rev-parse", "HEAD", cwd=checkout)

    def accepted(self):
        steps = [dict(role=r, turns=[turn()]) for r in ("reviewer", "validator")]
        return dict(phase="published", turns=[turn()], openFacts=[dict(missing="Niveau de 2009")],
                    outcome=dict(article=KEY, articleRevision=2), editorial=dict(status="completed", steps=steps))

    def pending(self, reason, *turns):
        return dict(phase="review", turns=[turn()], editorial=dict(status="pending", reason=reason, steps=[dict(role="reviewer", turns=list(turns))]))

    def launch(self, *args):
        out = io.StringIO()
        with patch.object(sys, "argv", ["revise.py", "Lac fictif", *args]), contextlib.redirect_stdout(out):
            try:
                revise.main()
                code = 0
            except SystemExit as stop:
                code = stop.code
        return code, out.getvalue()

    def shown(self, reference):
        return json.loads(self.git("show", f"{reference}:{self.file.relative_to(self.root)}"))["revision"]

    def test_one_command_delivers_and_reports_measured_volumes(self):
        self.answers = [self.pending("correction-required", turn()), self.accepted()]
        code, out = self.launch()
        self.assertEqual(code, 0, out)
        self.assertIn("DELIVERED Lac Fictif, revision 2 on main", out)
        self.assertIn("Tokens 300, new 150", out)
        self.assertIn("Facts to complete later 1", out)
        self.assertEqual((self.shown("origin/main"), self.shown("HEAD")), (2, 2))
        self.assertEqual(self.git("rev-parse", "origin/main^{tree}"), self.git("rev-parse", "origin/develop^{tree}"))
        self.assertEqual(self.git("worktree", "list").count("\n"), 0)
        options = dict(zip(self.calls[1][2][1::2], self.calls[1][2][2::2]))
        self.assertLessEqual(int(options["--deadline"]), time.time() + revise.MINUTES * 60 - revise.DELIVERY)
        self.assertEqual(options["--tokens"], str(revise.TOKENS))

    def test_a_granted_allowance_replaces_the_usual_one_within_a_bound(self):
        self.answers = [self.accepted()]
        out = io.StringIO()
        with contextlib.redirect_stdout(out), patch.object(sys, "argv", ["revise.py", "Lac fictif", "--tokens", "2000000"]):
            revise.main()
        self.assertEqual(self.calls[-1][2][self.calls[-1][2].index("--tokens") + 1], "2000000")
        for value in ("100", "4000000"):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), patch.object(sys, "argv", ["revise.py", "Lac fictif", "--tokens", value]), \
                    self.assertRaises(SystemExit):
                revise.main()
            self.assertIn("grant between", out.getvalue())

    def test_a_refusal_or_a_limit_keeps_the_published_edition(self):
        for reason, message in (("token-limit", "token limit reached"), ("time-limit", "time limit reached"), ("no-progress", "same text again")):
            self.answers = [self.pending(reason, turn())]
            code, out = self.launch()
            self.assertEqual(code, 1)
            self.assertRegex(out, "NOT DELIVERED Lac fictif: .*" + message + ".*unchanged")
        self.assertEqual(self.shown("origin/main"), 1)
        self.assertFalse((self.base / "gh.log").exists())

    def test_a_review_that_never_advances_stops(self):
        self.answers = [self.pending("incomplete-findings", turn()) for _ in range(9)]
        code, out = self.launch()
        self.assertEqual((code, len(self.answers)), (1, 6))
        self.assertIn("OS stopped: incomplete-findings", out)

    def test_an_interrupted_first_draft_restarts_and_still_counts(self):
        self.answers = [dict(phase="research", turns=[turn("failed", 1000, failure="timeout")])]
        code, out = self.launch()
        self.assertRegex(out, "first draft was interrupted.*Run the same command again")
        self.answers = [self.accepted()]
        code, out = self.launch()
        self.assertEqual(code, 0, out)
        self.assertNotEqual(self.calls[0][0], self.calls[-1][0])
        self.assertIn(str(revise.TOKENS - 1000), self.calls[-1][2])
        self.assertIn("Tokens 1,300", out)

    def test_an_expired_mandate_is_renewed_and_keeps_the_text(self):
        def names(action):
            return [name for name, done, _ in self.calls if done == action]
        self.answers = [self.pending("token-limit", turn())]
        self.launch()
        home = self.root / "app/var" / self.calls[0][0]
        self.assertEqual(names("renew"), [])  # A current mandate needs nothing.
        self.mandate(home, time.time() - 3600)
        self.answers = [self.pending("token-limit", turn())]
        self.launch()
        first = json.loads((home / "renewals/resume-1.json").read_text())
        self.assertEqual((first["commission"], first["home"]), (dict(title="Lac Fictif"), str(home)))
        self.assertLessEqual(first["previousExpires"], first["approvedAt"])
        self.assertEqual(first["expires"] - first["approvedAt"], 6 * 3600)
        # The next run finds the renewed mandate still current. Once it has expired too, a second one follows it.
        self.answers = [self.pending("token-limit", turn())]
        self.launch()
        self.assertEqual([p.name for p in (home / "renewals").iterdir()], ["resume-1.json"])
        (home / "renewals/resume-1.json").write_text(json.dumps(dict(first, expires=int(time.time()) - 60)))
        self.answers = [self.accepted()]
        code, out = self.launch()
        self.assertEqual(code, 0, out)
        second = json.loads((home / "renewals/resume-2.json").read_text())
        self.assertLess(second["previousExpires"], second["approvedAt"])
        self.assertEqual((set(names("prepare")), set(names("agent")), len(names("renew"))), ({home.name}, {home.name}, 3))

    def test_a_refused_renewal_starts_again_and_says_so(self):
        self.answers = [self.pending("token-limit", turn())]
        self.launch()
        home = self.root / "app/var" / self.calls[0][0]
        self.mandate(home, time.time() - 3600)
        self.refused, self.answers = 1, [self.accepted()]
        code, out = self.launch()
        self.assertEqual(code, 0, out)
        self.assertIn("mandate not renewed, a new text starts: Unsettled study job.", out)
        self.assertNotEqual(self.calls[-1][0], home.name)
        self.assertEqual(list((home / "renewals").iterdir()), [])

    def test_the_layout_travels_with_the_edition_or_is_left_out(self):
        tool, proof = self.root / "scripts/dev/format.py", self.root / "app/tests/v1-layout.py"
        tool.parent.mkdir(parents=True, exist_ok=True); proof.parent.mkdir(parents=True)
        path = f"app/catalogue/layouts/{KEY}.json"
        closed = self.root / "local-model-closed"
        write = "import pathlib,sys\nassert sys.argv[1:3] == ['Lac Fictif', '--output']\npathlib.Path(sys.argv[3]).write_text('{}')\nprint('Lac Fictif: 3 new paragraphs. Tokens 9')"
        late = f"import pathlib,signal,sys,time\nsignal.signal(signal.SIGTERM, lambda *_: sys.exit(1))\ntry:\n    time.sleep(60)\nfinally:\n    pathlib.Path({str(closed)!r}).touch()"
        # A failed or late proof, a refusal, a missing or silent answer and a model that never ends leave the checked edition as it was.
        cases = [(write, "import sys; sys.exit('changes the text')", "changes the text"), (write, "import time; time.sleep(60)", "timed out"), ("raise SystemExit('quota')", "", "quota"),
                 ("print('x')", "", "layout.json"), ("", "", "layout.json"), (late, "", "timed out"), (write, "", None)]
        for number, (layout, check, reason) in enumerate(cases):
            with self.subTest(reason=reason, number=number), patch.object(revise, "LAYOUT", 1):
                tool.write_text(layout); proof.write_text(check)
                self.file.write_text(json.dumps(record(1)))
                self.git("add", "-A"); self.git("add", "-f", "app/tests"); self.git("commit", "-q", "--allow-empty", "-m", f"Case {number}")
                self.git("push", "-q", "-f", "origin", "main", "main:develop"); self.git("fetch", "-q")
                sp.run(["rm", "-rf", self.root / "local"], check=True); self.git("worktree", "prune"); self.studies.clear()
                base, self.answers = self.git("rev-parse", "origin/develop"), [self.accepted()]
                start = time.monotonic()
                code, out = self.launch()
                self.assertEqual((code, self.shown("origin/main")), (0, 2), out)
                self.assertLess(time.monotonic() - start, 8)
                # The edition stays one commit on the revision it was checked against, with or without its layout.
                self.assertEqual(self.git("rev-parse", "origin/develop^2^"), base)
                files = self.git("show", "--name-only", "--format=", "origin/develop^2").splitlines()
                self.assertEqual(path in files, not reason, out)
                self.assertRegex(out, "delivered with its own paragraphs, no layout: .*" + reason if reason else "laid out, 3 new paragraphs. Tokens 9")
        self.assertTrue(closed.exists())

    def test_a_cut_publication_does_not_block_the_command(self):
        self.answers = [dict(self.pending("", turn()), phase="reconcile", outcome=dict(status="reconcile", code=503))] * 3
        self.assertIn("NOT DELIVERED", self.launch()[1])
        first, self.answers = self.calls[0][0], [self.accepted()]
        code, out = self.launch()
        self.assertEqual(code, 0, out)
        self.assertIn("the earlier publication was cut, a new text starts", out)
        self.assertNotEqual(self.calls[-1][0], first)
        self.assertTrue((self.root / "app/var" / first).exists())

    def test_a_text_goes_on_with_the_client_that_began_it(self):
        seen, real = [], self.investigate
        def watch(s, home, action, *extra):
            seen.append((home.name, os.environ.get("OS_MODEL_PROVIDER"), os.environ.get("OS_MODEL_NAME")))
            return real(home, action, *extra)
        with patch.object(revise.Revision, "investigate", watch):
            for provider, model, answer in (("codex", "m", self.pending("token-limit", turn())), ("claude", None, dict(self.pending("", turn()), phase="reconcile")), ("claude", None, self.accepted())):
                self.answers = [answer] * 3
                with patch.dict(os.environ, OS_MODEL_PROVIDER=provider, **(dict(OS_MODEL_NAME=model) if model else {})):
                    if not model:
                        os.environ.pop("OS_MODEL_NAME", None)
                    out = self.launch()[1]
                self.assertEqual("goes on with codex, which began this text" in out, answer["phase"] == "reconcile", out)
        first, last = seen[0][0], seen[-1][0]
        self.assertEqual({row[1:] for row in seen if row[0] == first}, {("codex", "m")})
        # A new text takes the client asked for.
        self.assertNotEqual(first, last)
        self.assertEqual({row[1:] for row in seen if row[0] == last}, {("claude", "opus")})  # The default of the command.

    def test_an_interrupted_repair_resumes_the_same_text(self):
        self.answers = [dict(phase="research", turns=[turn("failed", 1000, failure="timeout")],
                             editorial=dict(steps=[], retired=[dict(role="author", rejection="selection", turns=[turn()])]))]
        self.assertIn("NOT DELIVERED", self.launch()[1])
        self.answers = [self.accepted()]
        code, out = self.launch()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.calls[0][0], self.calls[-1][0])

    def test_an_interrupted_delivery_resumes_without_writing_again(self):
        self.answers = [self.accepted()]
        with patch.object(revise.Revision, "check", side_effect=revise.Stop("reader checks failed, wiki")):
            code, out = self.launch()
        self.assertEqual((code, self.shown("origin/main")), (1, 1))
        with patch.dict(os.environ, MERGEABLE="CONFLICTING"), patch.object(revise.time, "sleep"):
            self.assertEqual(self.launch()[0], 1)
        count = len(self.calls)
        code, out = self.launch()
        self.assertEqual((code, len(self.calls), self.shown("origin/main")), (0, count, 2), out)

    def test_nothing_else_travels_to_main(self):
        self.git("checkout", "-q", "-b", "other", "origin/develop")
        (self.root / "unrelated").write_text("x")
        self.git("add", "."); self.git("commit", "-qm", "Other work"); self.git("push", "-q", "origin", "other:develop")
        self.git("checkout", "-q", "main")
        self.answers = [self.accepted()]
        code, out = self.launch()
        self.assertEqual((code, self.shown("origin/main")), (1, 1))
        self.assertIn("develop holds another change", out)

    def test_a_change_merged_during_an_interruption_does_not_travel(self):
        self.answers = [self.accepted()]
        real = revise.Revision.merge
        with patch.object(revise.Revision, "merge", lambda s, head, base, *rest: real(s, head, base, *rest) if base == "develop" else revise.need(False, "stopped")):
            self.assertIn("stopped", self.launch()[1])
        self.git("fetch", "-q")
        self.git("checkout", "-q", "-b", "other", "origin/develop")
        (self.root / "unrelated").write_text("x")
        self.git("add", "."); self.git("commit", "-qm", "Other work"); self.git("push", "-q", "origin", "other:develop")
        self.git("checkout", "-q", "main")
        self.assertIn("develop holds another change", self.launch()[1])
        self.assertEqual(self.shown("origin/main"), 1)
        # The same refusal applies to a file this article could have changed.
        self.git("checkout", "-q", "-b", "same", "other~1")
        self.file.write_text(json.dumps(dict(record(2), lead="Changed")))
        self.git("commit", "-qam", "Other text"); self.git("push", "-q", "-f", "origin", "same:develop")
        self.git("checkout", "-q", "main")
        self.assertIn("develop holds another change", self.launch()[1])
        self.assertEqual(self.shown("origin/main"), 1)
        self.git("push", "-q", "-f", "origin", "other~1:develop")
        self.assertEqual(self.launch()[0], 0)
        self.assertEqual(self.shown("origin/main"), 2)

    def test_lost_and_unmeasured_drafts_use_the_same_allowance(self):
        for _ in range(6):
            self.answers = [dict(phase="research", turns=[dict(status="running", usage={})])]
            code, out = self.launch()
        self.assertIn("6 turn(s) not measured", out)
        self.answers = []
        self.assertIn("token limit reached", self.launch()[1])

    def test_a_stopped_clinical_study_is_published_as_a_new_article(self):
        new = "article-aaaaaaaaaaaaaaaaaaaaaaaa"
        prior = self.root / "app/var/forge-old/research/study-1.json"
        prior.parent.mkdir(parents=True)
        prior.write_text(json.dumps(dict(title="Lombalgie fictive", phase="held", brief=dict(commission=dict(domain="health")), target=dict(id="request-0011", revision=0), turns=[turn()])))
        prior.chmod(0o600)
        done = self.accepted()
        done["outcome"] = dict(article=new, articleRevision=1)
        self.answers = [done]
        def add(revision, home, checkout, branch, identifier):
            self.assertEqual((identifier, revision.article["group"]), (new, "medecine/rhumatologie"))
            self.git("worktree", "add", "-q", "-B", branch, checkout, "origin/develop")
            path = checkout / revision.record_path()
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(record(1, "Lombalgie fictive", new)))
            self.git("add", ".", cwd=checkout); self.git("commit", "-qm", "Synchronize", cwd=checkout)
            return self.git("rev-parse", "HEAD", cwd=checkout)
        out = io.StringIO()
        with patch.object(revise.Revision, "synchronize", add), contextlib.redirect_stdout(out), \
                patch.object(sys, "argv", ["revise.py", "Lombalgie fictive", "--group", "medecine/rhumatologie"]):
            revise.main()
        self.assertIn("DELIVERED Lombalgie fictive, revision 1 on main", out.getvalue())
        self.assertIn("Tokens 300, new 150", out.getvalue())
        options = self.calls[-1][2]
        self.assertNotIn("--review-original", options)
        self.assertEqual((options[options.index("--dossier") + 1], options[options.index("--tokens") + 1]), (str(prior), str(revise.TOKENS)))
        self.assertEqual(json.loads(self.git("show", f"origin/main:knowledges/aa/{new}/record.json"))["revision"], 1)
        # Its stopped study still exists. The published title can no longer be created again.
        def refused(*args):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), patch.object(sys, "argv", ["revise.py", *args]), self.assertRaises(SystemExit):
                revise.main()
            return out.getvalue()
        self.assertIn("already published", refused("Lombalgie fictive", "--group", "medecine/rhumatologie"))
        self.assertIn("medecine/topic", refused("Lac Neuf", "--group", "geographie/lacs"))
        prior.write_text(prior.read_text().replace("Lombalgie fictive", "Lac Neuf").replace("health", "geography"))
        self.assertIn("no stopped clinical study", refused("Lac Neuf", "--group", "medecine/lacs"))

    def test_a_planned_subject_is_created_in_its_domain(self):
        new = "article-aaaaaaaaaaaaaaaaaaaaaaaa"
        catalogue = self.root / "app/catalogue"
        catalogue.mkdir(parents=True)
        (catalogue / "subjects.tsv").write_text("key\tgroup\tbatch\tsubject_fr\nwater.a.01\twater.a\t1\tEau fictive\nhealth.a.01\thealth.a\t1\tRein fictif\nplaces.a.01\tplaces.a\t1\tLac Fictif (lac)\n")
        (catalogue / "placements.tsv").write_text("group\tplacement\tdomain_fr\ttopic_fr\nwater.a\teau/essai\tEau\tEssai\nhealth.a\tmedecine/essai\tM\tE\nplaces.a\tgeographie/lacs\tG\tL\n")
        self.git("add", "."); self.git("commit", "-qm", "Programme"); self.git("push", "-q", "origin", "main", "main:develop"); self.git("fetch", "-q")

        def add(revision, home, checkout, branch, identifier):
            self.assertEqual((identifier, revision.article["group"]), (new, "eau/essai"))
            self.git("worktree", "add", "-q", "-B", branch, checkout, "origin/develop")
            path = checkout / revision.record_path()
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(record(1, "Eau fictive", new)))
            self.git("add", ".", cwd=checkout); self.git("commit", "-qm", "Synchronize", cwd=checkout)
            return self.git("rev-parse", "HEAD", cwd=checkout)

        def create(title, *options):
            out = io.StringIO()
            with patch.object(revise.Revision, "synchronize", add), contextlib.redirect_stdout(out), patch.object(sys, "argv", ["revise.py", title, "--new", *options]):
                try:
                    revise.main()
                except SystemExit:
                    pass
            return out.getvalue()
        done = self.accepted()
        done["outcome"] = dict(article=new, articleRevision=1)
        self.answers = [done]
        self.assertIn("DELIVERED Eau fictive, revision 1 on main", create("Eau fictive"))
        options = self.calls[-1][2]
        self.assertFalse({"--review-original", "--clinical", "--dossier"} & set(options))
        self.assertEqual(json.loads(self.git("show", f"origin/main:knowledges/aa/{new}/record.json"))["revision"], 1)
        self.assertRegex(create("Eau fictive"), "NOT DELIVERED Eau fictive: this subject is already published as « Eau fictive ». Nothing was published")
        self.assertIn("already published as « Lac Fictif »", create("Lac Fictif (lac)"))
        self.assertIn("not in app/catalogue/subjects.tsv", create("Lac Neuf"))
        self.assertIn("finds the group", create("Eau fictive", "--group", "medecine/essai"))
        self.answers = [self.pending("token-limit", turn())]
        self.assertIn("Nothing was published", create("Rein fictif"))
        self.assertIn("--clinical", self.calls[-1][2])

    def test_a_statement_lost_since_an_earlier_edition_is_asked_again(self):
        def edition(revision, text):
            return dict(record(revision), lead="Un lac.", facts=[], relations=[], sources=[dict(id="a", url="https://a.example/", locator="")], sections=[dict(heading="H", text=text, refs=["a"])])
        old = self.file.parent / "revisions/1/record.json"
        old.parent.mkdir(parents=True)
        old.write_text(json.dumps(edition(1, "Asséché il y a 17 300 ans.")))
        self.file.write_text(json.dumps(edition(2, "Un texte neuf.")))
        self.git("add", "."); self.git("commit", "-qm", "Rewritten"); self.git("push", "-q", "origin", "main", "main:develop"); self.git("fetch", "-q")
        self.answers = [self.pending("token-limit", turn())]
        code, out = self.launch()
        self.assertIn("1 earlier statement to bring back", out)
        options = self.calls[-1][2]
        path = Path(options[options.index("--recover") + 1])
        self.assertEqual((json.loads(path.read_text())[0]["statement"], path.stat().st_mode & 0o777), ("Asséché il y a 17 300 ans.", 0o600))
        # The real rule of the application accepts it, and refuses the operator workspace.
        import storage_path
        with patch.object(storage_path, "OPERATOR_LOCAL", self.root / "local"):
            self.assertEqual(storage_path.storage_path(path), path)
            with self.assertRaises(ValueError):
                storage_path.storage_path(revise.Revision(record(2), time.time(), say=lambda *a, **k: None).lost())
        self.file.write_text(json.dumps(edition(2, "Asséché il y a 17 300 ans, il est neuf.")))
        self.answers = [self.pending("token-limit", turn())]
        self.launch()
        self.assertNotIn("--recover", self.calls[-1][2])
        # A study begun without them goes on as it was.
        self.file.write_text(json.dumps(edition(2, "Un texte neuf.")))
        self.answers = [self.pending("token-limit", turn())]
        self.launch()
        self.assertNotIn("--recover", self.calls[-1][2])
        # One begun with them receives them again.
        self.studies[str(self.root / "app/var" / self.calls[-1][0])]["recover"] = [1]
        self.answers = [self.pending("token-limit", turn())]
        self.launch()
        self.assertIn("--recover", self.calls[-1][2])
        # Once an edition has treated them, the next one does not ask again.
        revision = revise.Revision(record(3), time.time(), say=lambda *a, **k: None)
        self.assertIsNotNone(revision.lost())
        done = revision.folder.with_name(KEY + "-r2")
        (done / "state.json").write_text(json.dumps(dict(homes=[], delivered=dict(revision=3))))
        self.assertIsNone(revision.lost())

    def test_a_refusal_before_the_first_draft_says_why(self):
        self.answers = [dict(phase="research", turns=[])]
        code, out = self.launch()
        self.assertNotEqual(code, 0)
        self.assertIn("OS refused to start: The operator workspace is reserved.", str(code) + out)
        self.assertNotIn("interrupted", str(code) + out)

    def test_a_published_medical_article_keeps_the_clinical_rules(self):
        (self.root / "knowledges/index.json").write_text(json.dumps(dict(depth=1, groups={KEY: "medecine/cardiologie"})))
        self.answers = [self.accepted()]
        self.launch()
        options = self.calls[-1][2]
        self.assertIn("--clinical", options)
        self.assertEqual(options[options.index("--tokens") + 1], str(revise.TOKENS))

    def test_no_delivered_record_vanishes_or_goes_back(self):
        spec = importlib.util.spec_from_file_location("continuity", SOURCE.parent / "agents/continuity.py")
        continuity = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(continuity)
        # The delivered catalogue is the reference. Its size is never written down.
        folder = self.root / "knowledges/aa/bb/cc/dd/article-aabbccdd0000000000000000"
        folder.mkdir(parents=True)
        path = folder / "record.json"
        path.write_text(json.dumps(record(5)))
        self.git("add", "."); self.git("commit", "-qm", "Deliver a later record")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        for revision, passes in ((5, True), (6, True), (3, False), (None, False)):
            path.write_text(json.dumps(record(revision))) if revision else path.unlink()
            with contextlib.nullcontext() if passes else self.assertRaises(ValueError):
                self.assertTrue(continuity.preserved(self.root))
        self.git("commit", "-qam", "Remove it")
        with self.assertRaises(ValueError):
            continuity.preserved(self.root)

    def test_the_publication_tool_finds_the_installed_packages(self):
        """The real step on a real checkout. Only the publication tool itself is a stand-in."""
        (self.root / "app/vendor").mkdir(parents=True)
        (self.root / "app/vendor/autoload.php").write_text("installed")
        tool = self.root / "tools/dev/publication-sync.py"
        tool.parent.mkdir(parents=True)
        tool.write_text("""import json, pathlib, subprocess, sys
assert pathlib.Path("app/vendor/autoload.php").read_text() == "installed"
path = next(pathlib.Path("knowledges").glob("**/record.json"))
path.write_text(json.dumps(dict(json.loads(path.read_text()), revision=2)))
subprocess.run(["git", "commit", "-qam", "Synchronize"], check=True)
""")
        (self.root / "app/composer.json").write_text("{}")
        self.git("add", "tools"); self.git("add", "-f", "app/composer.json"); self.git("commit", "-qm", "Tool"); self.git("push", "-q", "origin", "main", "main:develop"); self.git("fetch", "-q")
        revision = revise.Revision(record(1), time.time(), say=lambda *a, **k: None)
        commit = self.real_synchronize(revision, self.root, revision.folder / "checkout", "feat/revise-x-r2", KEY)
        self.assertIn('"revision": 2', self.git("show", f"{commit}:{self.file.relative_to(self.root)}"))

    def test_a_blocked_check_is_a_failure(self):
        revision = revise.Revision(record(1), time.time(), say=lambda *a, **k: None)
        (self.root / "tools/dev").mkdir(parents=True); (self.root / "app/tests").mkdir(parents=True)
        scripts = ["tools/dev/docs.py", "tools/dev/knowledge.py", *(f"app/tests/v1-{name}.py" for name in revise.SUITES)]
        for name in scripts:
            (self.root / name).write_text("pass")
        with patch.object(revise, "git", return_value=""), patch.object(revise, "CHECKS", 2):
            self.check(revision, self.root)
            (self.root / scripts[-1]).write_text("import time; time.sleep(60)")
            with self.assertRaisesRegex(revise.Stop, "timed out"):
                self.check(revision, self.root)
            (self.root / scripts[-1]).write_text("raise SystemExit('broken')")
            with self.assertRaisesRegex(revise.Stop, "broken"):
                self.check(revision, self.root)

    def test_one_run_per_article(self):
        folder = self.root / "local/state/revisions" / (KEY + "-r1")
        folder.mkdir(parents=True)
        with revise.lock(folder / "run.lock", "busy"):
            self.assertIn("already being revised", self.launch()[1])


if __name__ == "__main__":
    unittest.main()

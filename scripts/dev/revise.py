"""Have OS revise one published article and deliver the accepted edition on main.

python3 -IB scripts/dev/revise.py "Lac Huron"
Only the title is needed. The same command resumes after an interruption. OS alone
writes, reviews and validates. A refusal keeps the published edition and names the reason.
For a planned subject never published, listed in app/catalogue/subjects.tsv, ask for a new one:
python3 -IB scripts/dev/revise.py "Eau potable" --new
For a clinical subject never published, whose earlier study stopped, add its catalogue group:
python3 -IB scripts/dev/revise.py "Lombalgie" --group medecine/rhumatologie
"""
import argparse
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import time
import unicodedata

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app/bin"))

MINUTES, TOKENS, GRANTED = 15, 1_500_000, 3_000_000  # The last one needs the operator's agreement each time.
DELIVERY = 120  # Seconds kept for the checks, the layout and the two merges, measured between 40 and 60.
CHECKS = 150    # Seconds for every reader check together.
IMAGE = 180     # Seconds for the independent reader of an illustration. A knowledge without one needs none.
LAYOUT = 60     # Seconds left to the layout and its proof once the reader checks have passed. It is never a reason to refuse.
MANDATE, EXTENSION = 900, 6 * 3600  # Renew a mandate that ends within a run, for as long as a new one lasts.
ROUNDS = 40     # Technical ceiling of the ledger. Time and tokens are the real limits.
RETRY = {"correction-required", "review-pending", "validation-pending", "incomplete-inspection", "incomplete-findings"}
SUITES = ("wiki", "overlay-citations", "enrichment-intro", "project")
REASONS = {"time-limit": "time limit reached", "token-limit": "token limit reached",
           "no-progress": "the author returned the same text again", "validation-refused": "the validator refused the text"}


class Stop(Exception):
    """A clear reason not to deliver. The published edition stays in place."""

CLIENT = ("OS_MODEL_PROVIDER", "OS_MODEL_NAME")


def need(condition, reason):
    if not condition:
        raise Stop(reason)


def run(*args, cwd=None, **options):
    done = sp.run(list(map(str, args)), cwd=cwd or ROOT, text=True, capture_output=True, **options)
    if done.returncode:
        lines = (done.stderr.strip() or done.stdout.strip()).splitlines()
        raise Stop(Path(str(args[0])).name + " " + " ".join(map(str, args[1:3])) + ": " + (lines[-1] if lines else "failed")[:300])
    return done.stdout.strip()


def git(*args, cwd=None):
    return run("git", *args, cwd=cwd)


def plain(title):
    return " ".join(unicodedata.normalize("NFC", title).casefold().split())


def find(title, records):
    """Match one exact published title and its current revision."""
    current = {}
    for record in records:
        if record["revision"] > current.get(record["id"], {"revision": 0})["revision"]:
            current[record["id"]] = record
    found = [r for r in current.values() if plain(r["title"]) == plain(title)]
    if not found:
        near = sorted(r["title"] for r in current.values() if plain(title) in plain(r["title"]))[:5]
        raise Stop("no published article has this exact title" + (". Close titles: " + ", ".join(near) if near else ""))
    need(len(found) == 1, "several articles share this title")
    return found[0]


def catalogue():
    return [json.loads(path.read_bytes()) for path in (ROOT / "knowledges").glob("**/record.json")]


def group(identifier):
    return json.loads((ROOT / "knowledges/index.json").read_bytes()).get("groups", {}).get(identifier, "catalogue/non-classe")


def stopped(title):
    """Find the earlier private study of a clinical subject that never reached publication."""
    from v1_clinical import COMMISSIONS
    from v1_investigation import read_private
    need(all(plain(row["title"]) != plain(title) for row in catalogue()), "this article is already published, name its title alone")
    found = []
    for path in (ROOT / "app/var").glob("*/research/study-*.json"):
        study = read_private(path)
        if plain(study["title"]) == plain(title) and study["target"]["revision"] == 0 and study["phase"] == "held" \
                and ((study.get("brief") or {}).get("commission") or {}).get("domain") in COMMISSIONS:
            found.append((len(study["turns"]), str(path), study))
    need(found, "no published article and no stopped clinical study has this exact title")
    _, path, study = max(found, key=lambda row: row[:2])
    return dict(id=study["target"]["id"], revision=0, title=study["title"], dossier=path)


def planned(title):
    """Open a subject of the programme that has no published edition. OS knows its place in the catalogue."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from planned import Programme
    programme = Programme(ROOT)
    row = programme.find(title)
    need(row, "this subject is not in app/catalogue/subjects.tsv")
    twin = programme.twin(row)
    need(twin is None, f"this subject is already published as « {twin} »")
    return programme.article(row)


def private(path, value):
    """Replace one owner-only record after flushing it."""
    pending = path.with_suffix(".pending")
    with open(os.open(pending, os.O_CREAT | os.O_WRONLY | os.O_TRUNC | os.O_NOFOLLOW, 0o600), "w") as out:
        json.dump(value, out)
        out.flush()
        os.fsync(out.fileno())
    os.replace(pending, path)


@contextmanager
def lock(path, busy=None):
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "a") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | (fcntl.LOCK_NB if busy else 0))
        except BlockingIOError:
            raise Stop(busy) from None
        yield


class Revision:
    def __init__(self, article, started, say=print):
        self.article, self.started, self.say = article, started, say
        self.subject = article["id"]  # Private study identity. A first article receives another one at delivery.
        self.folder = ROOT / "local/state/revisions" / f'{article["id"]}-r{article["revision"]}'
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = self.folder / "state.json"
        self.state = json.loads(self.path.read_bytes()) if self.path.exists() else dict(homes=[], delivered=None)

    def save(self, **fields):
        self.state.update(fields)
        private(self.path, self.state)

    def progress(self, text):
        self.say(f"{int(time.time() - self.started) // 60:02}:{int(time.time() - self.started) % 60:02} {text}", flush=True)

    def study(self, home):
        from v1_investigation import read_private, study_path
        path = study_path(home, "general", dict(id=self.subject, revision=self.article["revision"]))
        return read_private(path) if path.exists() else None

    def turns(self):
        """Every recorded turn, including replaced ones and earlier interrupted instances."""
        for home in self.state["homes"]:
            study = self.study(Path(home)) if Path(home).exists() else None
            if study:
                ledger = study.get("editorial", {})
                yield from study["turns"]
                for bucket in ("steps", "retired"):
                    for step in ledger.get(bucket, []):
                        yield from step["turns"]

    def usage(self):
        from v1_editorial import volume
        turns = list(self.turns())
        rows = [t.get("usage", {}) for t in turns]
        total = sum(r.get("total_tokens") or 0 for r in rows)
        return dict(tokens=total, fresh=total - sum(r.get("cached_input_tokens") or 0 for r in rows),
                    unmeasured=sum(not r.get("total_tokens") for r in rows), counted=sum(map(volume, turns)))

    def home(self):
        """Resume the last instance, unless its first draft was interrupted or its mandate cannot be renewed."""
        from v1_investigation import read_private
        if self.state["homes"]:
            last = Path(self.state["homes"][-1])
            study = self.study(last) if last.exists() else None
            # OS itself goes back to the last complete text when only its repair was interrupted.
            kept = study and any(s.get("rejection") == "selection" for s in study.get("editorial", {}).get("retired", []))
            lost = study and study["turns"] and study["turns"][0]["status"] != "done" and not kept
            # A publication cut before its receipt is never replayed. Keep it for inspection and start again.
            stuck = study and study["phase"] == "reconcile"
            if stuck:
                self.progress("the earlier publication was cut, a new text starts")
            if not lost and not stuck and (study and study["phase"] == "published" or self.current_mandate(last, bool(study and study["turns"]))):
                self.same_client(last)
                return last
        name = f'revise-{self.article["id"].rpartition("-")[2][:12]}-r{self.article["revision"]}-{len(self.state["homes"]) + 1}'
        home = ROOT / "app/var" / name
        self.save(homes=[*self.state["homes"], str(home)], clients=self.state.get("clients", {}) | {str(home): {name: os.environ.get(name) for name in CLIENT}})
        return home

    def same_client(self, home):
        """OS freezes the client of a study and refuses to publish it with another one. Go on with the client that began it."""
        began = self.state.get("clients", {}).get(str(home))
        if began is None or began == {name: os.environ.get(name) for name in CLIENT}:
            return
        for name, value in began.items():
            os.environ.pop(name, None)
            if value is not None:
                os.environ[name] = value
        self.progress(f'goes on with {began[CLIENT[0]] or "codex"}, which began this text')

    def current_mandate(self, home, written):
        """An expired mandate does not cost a text already written. The same command extends it for the same subject and limits."""
        from v1_investigation import private_json, read_private
        marker = home / "commission.json"
        if not marker.exists():
            return True
        record, folder = read_private(marker), home / "renewals"
        done = sorted(folder.glob("resume-*.json"), key=lambda path: int(path.stem.rpartition("-")[2])) if folder.exists() else []
        expires = read_private(done[-1])["expires"] if done else record["expires"]
        now, fresh = int(time.time()), False
        if expires < now + MANDATE:
            if not written:
                return False
            folder.mkdir(mode=0o700, exist_ok=True)
            fresh = True
            done.append(folder / f"resume-{len(done) + 1}.json")
            private_json(done[-1], dict(home=str(home), commission=record["commission"], approvedAt=now, previousExpires=expires, expires=now + EXTENSION))
        if done:
            # OS checks the original mandate and its settled work, and answers a repeated renewal with its receipt.
            renewed = self.investigate(home, "renew", "--authorization", done[-1].stem)
            if renewed.returncode:
                if fresh:
                    done[-1].unlink()
                self.progress("mandate not renewed, a new text starts: " + renewed.stderr.strip()[-200:])
                return False
        return True

    def investigate(self, home, action, *extra):
        return sp.run([sys.executable, "-IB", "app/bin/investigate.py", action, "--home", str(home), "--id", self.subject,
                       "--revision", str(self.article["revision"]), "--title", self.article["title"], "--budget", "1", *extra],
                      cwd=ROOT, text=True, capture_output=True)

    def edit(self, minutes, tokens):
        """OS writes, reviews and validates until both opinions agree or a limit stops it."""
        home = self.home()
        study = self.study(home) if home.exists() else None
        # A study already begun keeps exactly what it was asked.
        lost = None if study and study["turns"] and "recover" not in study else self.lost()
        if not study or study["phase"] != "published":
            self.progress("preparing")
            prepared = self.investigate(home, "prepare")
            need(not prepared.returncode, "preparation refused: " + prepared.stderr.strip()[-300:])
            if lost:
                # The application never reads the operator workspace. The study receives its own copy.
                private(home / "recover.json", json.loads(lost.read_bytes()))
                lost = home / "recover.json"
            deadline = int(self.started + minutes * 60 - DELIVERY)
            before, stalled = None, 0
            while True:
                from v1_editorial import volume
                spent = self.usage()
                # Interrupted instances of the same revision use the same allowance.
                allowance = tokens - (spent["counted"] - sum(map(volume, self.current(home))))
                need(allowance > 0, "token limit reached")
                self.progress(f'OS at work, {spent["tokens"]:,} tokens so far')
                done = self.investigate(home, "agent", *(["--review-original"] if self.article["revision"] else []), "--editorial-budget", str(ROUNDS),
                                        *(["--dossier", self.article["dossier"]] if "dossier" in self.article else
                                          ["--clinical"] if self.clinical() else []), *(["--recover", str(lost)] if lost else []),
                                        "--deadline", str(deadline), "--tokens", str(allowance), "--replace-attempt", "any")
                study = self.study(home)
                need(study, "OS refused to start: " + done.stderr.strip()[-300:])
                if study["phase"] == "published":
                    break
                if "within the allowance: " in done.stderr:
                    raise Stop(REASONS.get(done.stderr.strip().rpartition(" ")[2].strip("."), "allowance reached"))
                reason = study.get("editorial", {}).get("reason")
                failure = next((t.get("failure") for t in reversed(list(self.current(home))) if t["status"] == "failed"), None)
                seen = (reason, len(list(self.current(home))))
                stalled = stalled + 1 if seen == before else 0
                before = seen
                need(time.time() + 60 < deadline, "time limit reached")
                need(reason not in REASONS, REASONS.get(reason))
                need(study["turns"] or not done.returncode, "OS refused to start: " + done.stderr.strip()[-300:])
                need(study["turns"] and study["turns"][0]["status"] == "done",
                     "the first draft was interrupted" + (f" ({failure})" if failure else "") + ". Run the same command again")
                need(stalled < 2 and (reason in RETRY or done.returncode),
                     f"OS stopped: {reason or done.stderr.strip()[-300:] or failure}")
        need(study["editorial"]["status"] == "completed", "both opinions are not recorded")
        self.progress("accepted")
        return home, study

    def lost(self):
        """Statements of earlier editions that the published one no longer holds. OS brings them back or says why not."""
        if not self.article["revision"]:
            return None
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from losses import forgotten
        path, treated = self.folder / "recover.json", set()
        # A delivered edition already brought them back, corrected them or said why not. They are asked once.
        for folder in self.folder.parent.glob(self.article["id"] + "-r*"):
            if folder != self.folder and (folder / "recover.json").exists() and json.loads((folder / "state.json").read_bytes()).get("delivered"):
                treated |= {row["statement"] for row in json.loads((folder / "recover.json").read_bytes())}
        rows = [row for row in forgotten((ROOT / self.record_path()).parent) if row["statement"] not in treated]
        if len(rows) > 40:
            self.progress(f"{len(rows) - 40} more earlier statements wait for the next edition")
            rows = rows[:40]
        if rows:
            private(path, rows)
            self.progress(f"{len(rows)} earlier statement{'s' if len(rows) > 1 else ''} to bring back")
        return path if rows else None

    def current(self, home):
        study = self.study(home)
        if not study:
            return []
        ledger = study.get("editorial", {})
        return study["turns"] + [t for b in ("steps", "retired") for s in ledger.get(b, []) for t in s["turns"]]

    def clinical(self):
        return (self.article.get("group") or group(self.article["id"])).startswith("medecine/")

    def deliver(self, home, study):
        """Promote exactly the accepted edition. Nothing else may travel with it."""
        number = study["outcome"]["articleRevision"]
        identifier = study["outcome"]["article"]
        need((identifier == self.article["id"] or not self.article["revision"]) and number == self.article["revision"] + 1, "unexpected edition")
        self.article["id"] = identifier  # A new subject receives its public identity from OS.
        branch = f"feat/revise-{identifier.removeprefix('article-')[:12]}-r{number}"
        title = f'Publish revision {number} of {self.article["title"]}'
        body = ("Edition approved inside OS by its independent reviewer and validator. The earlier revision stays in the "
                "history. Catalogue files only.")
        checkout = self.folder / "checkout"
        with lock(self.folder.parent / "delivery.lock"):
            git("fetch", "-q", "origin")
            if self.published("origin/main", number):
                return self.finish(checkout, number)
            merged = self.published("origin/develop", number)
            waiting = git("diff", "--name-only", "origin/main", "origin/develop").splitlines()
            # A resumed delivery promotes only the exact tree that passed the checks.
            exact = merged and self.state.get("checked") == git("rev-parse", "origin/develop^{tree}")
            need(exact or not waiting, "develop holds another change that is not on main yet")
            if not merged:
                self.clean(checkout, branch)
                commit = self.synchronize(home, checkout, branch, identifier)
                commit = self.keep(checkout, commit)
                laying = self.start_layout(checkout)
                try:
                    self.check(checkout)
                    commit = self.lay_out(checkout, commit, laying)
                finally:
                    self.stop_layout(laying)
                self.save(checked=git("rev-parse", commit + "^{tree}"))
                git("push", "-q", "--force-with-lease", "-u", "origin", branch, cwd=checkout)
                self.merge(branch, "develop", commit, title, body)
            head = git("rev-parse", "origin/develop")
            self.merge("develop", "main", head, title, "Promote the previous pull request after verification of the identical tree.")
            need(self.published("origin/main", number), "the edition is not visible on main after the merge")
            return self.finish(checkout, number)

    def belongs(self, paths):
        """Catalogue files of this article, the shared indexes and the two markers. Nothing else."""
        return all((re.match(r"(knowledges|app/catalogue)/", path) and set(re.findall(r"article-[0-9a-f]{24}", path)) <= {self.article["id"]})
                   or re.fullmatch(r"docs/specifications/(current|target)/acquisition\.md", path) for path in paths)

    def published(self, reference, number):
        path = self.record_path()
        shown = sp.run(["git", "show", f"{reference}:{path}"], cwd=ROOT, capture_output=True)
        return not shown.returncode and json.loads(shown.stdout)["revision"] >= number

    def record_path(self):
        key = self.article["id"].removeprefix("article-")
        depth = json.loads((ROOT / "knowledges/index.json").read_bytes()).get("depth", 0)
        return "/".join(["knowledges", *(key[2 * i:2 * i + 2] for i in range(depth)), self.article["id"], "record.json"])

    def synchronize(self, home, checkout, branch, identifier):
        """Start again from the current develop. The publication tool itself refuses any unapproved content."""
        base = git("rev-parse", "origin/develop")
        git("worktree", "add", "-q", "-f", "-B", branch, checkout, base)
        # The publication tool and the reader checks both need the installed PHP packages.
        run("cp", "-r", ROOT / "app/vendor", checkout / "app/vendor")
        run(sys.executable, "-IB", "tools/dev/publication-sync.py", "--home", home, "--branch", branch, "--base", base,
            "--subject", identifier, "--group", self.article.get("group") or group(identifier), cwd=checkout)
        commit = git("rev-parse", "HEAD", cwd=checkout)
        need(commit != base and not git("status", "--porcelain", cwd=checkout), "no edition was synchronized")
        changed = git("diff", "--name-only", base, commit, cwd=checkout).splitlines()
        need(self.belongs(changed), "unexpected files in the edition")
        self.progress(f"synchronized, {len(changed)} files")
        return commit

    def keep(self, checkout, commit):
        """The edition gets its illustration back, then a program compares it with the one a reader has now. A loss stops the delivery."""
        key = self.article["id"]
        try:
            done = sp.run([sys.executable, "-IB", "scripts/dev/illustrate.py", "--write", "--only", key], cwd=checkout, capture_output=True, text=True, timeout=IMAGE)
            image = next((line for line in done.stdout.splitlines() if line.startswith("WAITS")), "") or (done.stderr.strip().splitlines() or ["no answer"])[-1][:200] if done.returncode else ""
        except sp.TimeoutExpired:
            image = "the reader of the illustration did not answer in time"
        if git("status", "--porcelain", cwd=checkout):
            git("add", "--", "knowledges", "app/catalogue", cwd=checkout)
            need(self.belongs(git("diff", "--cached", "--name-only", cwd=checkout).splitlines()), "unexpected files with the illustration")
            message = git("log", "-1", "--format=%B", commit, cwd=checkout)
            git("reset", "-q", "--soft", commit + "~1", cwd=checkout)
            git("commit", "-q", "-m", message, cwd=checkout)
            need(not git("status", "--porcelain", cwd=checkout), "the illustration left other files")
            commit = git("rev-parse", "HEAD", cwd=checkout)
            self.progress("illustration kept")
        done = sp.run([sys.executable, "-IB", "scripts/dev/losses.py", "--since", commit + "~1", "--only", key], cwd=checkout, capture_output=True, text=True, timeout=60)
        lost = next((line for line in done.stdout.splitlines() if line.startswith("LOST")), None)
        # An illustration that already waited is not lost by this edition. One that a reader sees now is.
        need(not done.returncode, f"a reader would lose something, {lost}" + (f" ({image})" if image else "") if lost else "the comparison with the earlier edition failed: " + done.stderr.strip()[-200:])
        self.progress("nothing lost")
        return commit

    def check(self, checkout):
        """Run the reader checks side by side on the exact commit."""
        commands = {"documents": [sys.executable, "-IB", "tools/dev/docs.py", "check"],
                    "catalogue": [sys.executable, "-IB", "tools/dev/knowledge.py", "check"],
                    **{name: [sys.executable, "-IB", f"app/tests/v1-{name}.py"] for name in SUITES}}
        running = {name: sp.Popen(command, cwd=checkout, stdout=sp.PIPE, stderr=sp.STDOUT, text=True)
                   for name, command in commands.items()}
        failed, limit = [], time.monotonic() + CHECKS
        for name, process in running.items():
            try:
                output, _ = process.communicate(timeout=max(1, limit - time.monotonic()))
            except sp.TimeoutExpired:
                process.kill()
                process.communicate()
                failed.append(name + ": timed out")
                continue
            if process.returncode:
                failed.append(name + ": " + (output.strip().splitlines() or ["failed"])[-1][:200])
        need(not failed, "reader checks failed, " + "; ".join(failed))
        need(not git("status", "--porcelain", cwd=checkout), "a check changed the edition")
        self.progress("reader checks passed")

    def start_layout(self, checkout):
        """Choose where paragraphs and lists start while the reader checks run. The text itself is final."""
        self.layout_file().unlink(missing_ok=True)
        return sp.Popen([sys.executable, "-IB", "scripts/dev/format.py", self.article["title"], "--output", self.layout_file()], cwd=checkout,
                        stdout=sp.PIPE, stderr=sp.STDOUT, text=True)

    def stop_layout(self, laying):
        """Let a late layout close its model client, then leave. Nothing here may hold the delivery."""
        for stop in (laying.terminate, laying.kill):
            if laying.poll() is None:
                stop()
                try:
                    laying.wait(timeout=5)
                except sp.TimeoutExpired:
                    pass
        laying.stdout.close()

    def layout_file(self):
        return self.folder / "layout.json"

    def lay_out(self, checkout, commit, laying):
        """Add the layout to the checked edition. Whatever fails, the accepted edition is delivered as it was checked."""
        path = f'app/catalogue/layouts/{self.article["id"]}.json'
        limit = time.monotonic() + LAYOUT
        try:
            output, _ = laying.communicate(timeout=LAYOUT)
            lines = output.strip().splitlines() or ["no answer"]
            need(not laying.returncode, lines[-1][:200])
            (checkout / path).parent.mkdir(parents=True, exist_ok=True)
            (checkout / path).write_bytes(self.layout_file().read_bytes())
            run(sys.executable, "-IB", "app/tests/v1-layout.py", cwd=checkout, timeout=max(1, limit - time.monotonic()))
            git("add", "--", path, cwd=checkout)
            need(git("diff", "--cached", "--name-only", cwd=checkout) == path and self.belongs([path]), "unexpected files in the layout")
            # One commit holds the edition and its layout, with the message of the publication tool.
            message = git("log", "-1", "--format=%B", commit, cwd=checkout)
            git("reset", "-q", "--soft", commit + "~1", cwd=checkout)
            git("commit", "-q", "-m", message, cwd=checkout)
            laid = git("rev-parse", "HEAD", cwd=checkout)
            need(git("diff", "--name-only", commit, laid, cwd=checkout) == path and not git("status", "--porcelain", cwd=checkout), "the layout changed the edition")
            self.progress("laid out, " + lines[0].split(": ", 1)[-1])
            return laid
        except (Stop, OSError, sp.SubprocessError) as reason:
            git("reset", "-q", "--hard", commit, cwd=checkout)
            git("clean", "-q", "-f", "--", "app/catalogue/layouts", cwd=checkout)
            reason = "timed out" if isinstance(reason, sp.TimeoutExpired) else str(reason)[:200]
            self.progress(f"delivered with its own paragraphs, no layout: {reason}")
            return commit

    def merge(self, head, base, commit, title, body):
        opened = json.loads(run("gh", "pr", "list", "--head", head, "--base", base, "--state", "open", "--json", "url"))
        url = opened[0]["url"] if opened else run("gh", "pr", "create", "--base", base, "--head", head, "--title", title, "--body", body)
        for _ in range(20):
            state = json.loads(run("gh", "pr", "view", url, "--json", "mergeable,headRefOid"))
            if state["mergeable"] == "MERGEABLE" and state["headRefOid"] == commit:
                break
            time.sleep(1.5)
        else:
            raise Stop("the pull request cannot be merged: " + url)
        tree = git("rev-parse", commit + "^{tree}")
        run("gh", "pr", "merge", url, "--merge", "--match-head-commit", commit)
        git("fetch", "-q", "origin")
        need(git("rev-parse", f"origin/{base}^{{tree}}") == tree, f"{base} differs from the checked edition")
        self.progress(f"merged into {base}")

    def clean(self, checkout, branch=None):
        if checkout.exists():
            git("worktree", "remove", "--force", checkout)
        if branch:
            # The journal of an earlier attempt belongs to its removed checkout.
            sp.run(["git", "branch", "-q", "-D", branch], cwd=ROOT, capture_output=True)

    def finish(self, checkout, number):
        self.clean(checkout)
        if git("branch", "--show-current") == "main" and not git("status", "--porcelain"):
            git("merge", "-q", "--ff-only", "origin/main")
        self.save(delivered=dict(revision=number, commit=git("rev-parse", "origin/main")))
        return number


def summary(revision, study):
    """Volumes are measured by the provider client. Never guess a missing one."""
    used = revision.usage()
    lines = [f'Duration {int(time.time() - revision.started) // 60} min {int(time.time() - revision.started) % 60:02} s',
             f'Tokens {used["tokens"]:,}, new {used["fresh"]:,}' + (f', {used["unmeasured"]} turn(s) not measured' if used["unmeasured"] else "")]
    if study and study.get("editorial"):
        steps = study["editorial"]["steps"]
        lines.append(f'Texts written {1 + sum(s["role"] == "author" for s in steps)}, opinions {sum(s["role"] != "author" for s in steps)}')
        facts = study.get("openFacts", [])
        if facts:
            lines.append(f"Facts to complete later {len(facts)}, kept in the private study")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("title")
    parser.add_argument("--group", help="Catalogue domain/topic of a clinical subject never published")
    parser.add_argument("--new", action="store_true", help="Create a planned subject that has no published edition")
    parser.add_argument("--minutes", type=int, default=MINUTES, choices=range(5, MINUTES + 1), metavar=f"5-{MINUTES}")
    parser.add_argument("--tokens", type=int, default=TOKENS, help="Total the operator granted to this knowledge, earlier attempts included")
    args = parser.parse_args()
    os.umask(0o077)
    started = time.time()
    for name, value in dict(OS_MODEL_PROVIDER="claude", OS_MODEL_LOGIN="native", OS_MODEL_NAME="opus").items():
        os.environ.setdefault(name, value)
    revision = study = None
    try:
        need(TOKENS <= args.tokens <= GRANTED, f"grant between {TOKENS:,} and {GRANTED:,} tokens")
        need(not args.group or re.fullmatch(r"medecine/[a-z0-9-]+", args.group), "write the clinical group as medecine/topic")
        need(not (args.new and args.group), "--new finds the group of a planned subject itself")
        article = planned(args.title) if args.new else dict(stopped(args.title), group=args.group) if args.group else find(args.title, catalogue())
        revision = Revision(article, started)
        with lock(revision.folder / "run.lock", "this article is already being revised"):
            revision.progress(f'{article["title"]}, revision {article["revision"]}')
            home, study = revision.edit(args.minutes, args.tokens)
            number = revision.deliver(home, study)
            late = time.time() - started > args.minutes * 60
            print(f'DELIVERED {article["title"]}, revision {number} on main' + (f", AFTER the limit of {args.minutes} minutes" if late else ""))
            print(summary(revision, study))
    except Stop as reason:
        print(f"NOT DELIVERED {args.title}: {reason}. {'Nothing was published' if args.group or args.new else 'The published edition is unchanged'}.")
        if revision:
            print(summary(revision, study))
        sys.exit(1)


if __name__ == "__main__":
    main()

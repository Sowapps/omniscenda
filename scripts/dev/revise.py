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
from study_run import DELIVERY, Stop, StudyRun, lock, need, private  # noqa: E402,F401

MINUTES, TOKENS, GRANTED = 15, 1_500_000, 3_000_000  # The last one needs the operator's agreement each time.
CHECKS = 150    # Seconds for every reader check together.
IMAGE = 180     # Seconds for the independent reader of an illustration. A knowledge without one needs none.
LAYOUT = 60     # Seconds left to the layout and its proof once the reader checks have passed. It is never a reason to refuse.
SUITES = ("wiki", "overlay-citations", "enrichment-intro", "project")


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


class Revision(StudyRun):
    def __init__(self, article, started, say=print):
        super().__init__(article, started, ROOT / "local/state/revisions" / f'{article["id"]}-r{article["revision"]}', ROOT / "app/var", say)

    def group(self):
        return self.article.get("group") or group(self.article["id"])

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


def retired():
    """The operator ordered that knowledges come from the process of OS alone. See the exchange chapter."""
    sys.exit("OS acquires knowledges itself. Ask for the title at /admin/knowledges, or with knowledge:acquire. Nothing was started.")


def main():
    retired()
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

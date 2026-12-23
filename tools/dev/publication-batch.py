"""Publish scoped decisions from one instance through a supervised FORGE checkout."""
import argparse
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
S = runpy.run_path(str(HERE / "publication-sync.py"))
C, D = S["C"], S["D"]
require, encode, decode, sha, git = (S[k] for k in ("require", "encode", "decode", "sha", "git"))
validate_changes = runpy.run_path(str(HERE / "campaign-commit.py"))["validate_changes"]
INTERVAL = 1800
LIMIT = 10
DEVELOP = "refs/heads/develop"
COMMIT = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
MARKERS = {f"docs/specifications/{area}/acquisition.md" for area in ("current", "target")}


def head(root):
    return git(root, "rev-parse", "--verify", "HEAD").decode().strip()


def remote_id(root):
    # Do not log addresses or store connection details in the journal.
    urls = git(root, "remote", "get-url", "--all", "origin").splitlines()
    require(len(urls) == 1 and urls == git(root, "remote", "get-url", "--push", "--all", "origin").splitlines(),
            "Use one origin for fetch and push")
    mirror = git(root, "config", "--type=bool", "--default=false", "remote.origin.mirror")
    require(mirror.strip() == b"false", "Mirror remotes cannot be used")
    return sha(urls[0])


def network(root, *args):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    result = subprocess.run(["git", "--no-replace-objects", *args], cwd=root, env=env,
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
    require(result.returncode == 0, f"Git {args[0]} failed. Reconcile remote refs before retrying.")
    return result.stdout


def tips(root, branch):
    ref = "refs/heads/" + branch
    lines = network(root, "ls-remote", "--refs", "origin", DEVELOP, ref).decode().splitlines()
    refs = {name: oid for oid, name in (line.split("\t") for line in lines)}
    require(DEVELOP in refs and all(COMMIT.fullmatch(v) for v in refs.values()), "Missing remote base")
    return refs[DEVELOP], refs.get(ref)


def changed_paths(root, parent, commit):
    raw = git(root, "diff", "--no-renames", "--name-only", "-z", parent, commit, "--")
    return {p.decode() for p in raw.split(b"\0") if p}


def refresh(root, previous, branch):
    """Only incorporate fast-forward catalogue updates into the reviewed execution base."""
    develop, remote = tips(root, branch)
    network(root, "fetch", "--no-tags", "--no-recurse-submodules", "--no-write-fetch-head",
            "origin", DEVELOP)
    require(git(root, "merge-base", previous, develop).decode().strip() == previous,
            "Divergent develop history. Review the base.")
    if previous != develop:
        paths = changed_paths(root, previous, develop)
        validate_changes(dict.fromkeys(paths))
        require(all(p in MARKERS or not p.startswith("docs/") for p in paths),
                "Review unrelated specification changes before refreshing")
        for record in git(root, "diff", "--raw", "--no-renames", "-z", previous, develop).split(b"\0")[::2]:
            if record:
                require(record.split()[1] in (b"100644", b"000000"), "Unexpected catalogue file mode")
    return develop, remote


def due(count, elapsed, finish):
    if count:
        if count >= LIMIT:
            return "limit"
        if elapsed >= INTERVAL:
            return "interval"
        if finish:
            return "flush"
    return None


@contextmanager
def writer(root):
    common = git(root, "rev-parse", "--path-format=absolute", "--git-common-dir").decode().strip()
    fd = os.open(common, os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def read(path):
    return decode(D["read_regular"](path))


def transactions(cursor, parent):
    rows = cursor.get("transactions", [])
    if parent == cursor["head"]:
        return []
    for i, row in enumerate(rows):
        if row["parent"] == parent:
            return rows[i:]
    raise ValueError("Unrecognized outgoing history")


def outgoing(work, rows, parent, target):
    """Reject any commit outside the local publisher's verified chain."""
    for row in rows:
        oid = row["commit"]
        require(row["parent"] == parent and git(work, "show", "-s", "--format=%P", oid).decode().strip() == parent,
                "Unexpected publication parent")
        paths = changed_paths(work, parent, oid)
        validate_changes(dict.fromkeys(paths))
        require({p for p in paths if p.startswith("docs/")} == MARKERS,
                "Unexpected publication contracts")
        parent = oid
    require(parent == target, "Unreviewed branch change")


def current(instance, rows):
    """Recheck the public bytes and effective decisions including all linked changes."""
    with instance.reserve():
        instance.guard_promotion()
        live = {s["article"]["id"]: s for s in instance.events()}
        projection = instance.projection()
        for row in rows:
            for key, permit in row["permits"].items():
                signal = live.get(key)
                if (not signal or signal["decisionId"] != permit["decision"]
                        or signal["article"]["revision"] != permit["revision"]
                        or signal["withdrawn"] != (permit["action"] == "withdraw")
                        or C["revision_digest"](projection, key) != permit["digest"]):
                    return False
                C["confirm"](key, permit, instance.decision(permit["decision"]), projection)
    return True

class Batch:
    """Own only generated feature worktrees. Never switch the caller's checkout."""

    def __init__(self, root, instance, branch, base, subjects, group, *, binding=None, restore=()):
        self.root, self.instance = root, instance
        require(re.fullmatch(r"feat/[a-z0-9][a-z0-9-]{0,62}", branch) and COMMIT.fullmatch(base),
                "Specify a dedicated feat/ branch and full base")
        require(subjects and all(D["matches"](D["ARTICLE_ID"], key) for key in subjects),
                "Supply an explicit publication scope")
        S["K"]["check_groups"]({"new": group}, {"new"})
        require(set(restore) <= set(subjects), "Restoration outside batch scope")
        self.scope = dict(branch=branch, base=base, home=str(instance.home), subjects=sorted(set(subjects)),
                          restore=sorted(set(restore)),
                          group=group, origin=remote_id(root), binding=binding)
        self.folder = root / "local" / ("batch-" + sha(encode(branch)))
        self.path = self.folder / "delivery.json"

    def save(self):
        S["write_state"](self.path, self.state)

    def start(self):
        require(self.folder.resolve() == self.folder, "Unsafe batch directory")
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        info = self.folder.stat()
        require(info.st_uid == os.getuid() and not info.st_mode & 0o077, "Private journal required")
        if self.path.exists():
            self.state = read(self.path)
            require(self.state["scope"] == self.scope, "Batch scope changed")
        else:
            self.state = dict(scope=self.scope, previous=[])
            self.generation(self.scope["base"])

    def generation(self, base):
        state = self.state
        if "branch" in state:
            state["previous"].append({k: state[k] for k in ("branch", "base", "confirmed")})
        index = len(state["previous"])
        branch = self.scope["branch"] + (f"-r{index}" if index else "")
        state.update(branch=branch, base=base, confirmed=None, sending=None, initialized=False)
        self.save()

    @property
    def work(self):
        return self.folder / str(len(self.state["previous"]))

    def cursor(self):
        path = S["journal_path"](self.work, self.state["branch"]) / "cursor.json"
        return read(path) if path.exists() else dict(head=self.state["base"])

    def open_work(self):
        state = self.state
        branch = state["branch"]
        if not state["initialized"]:
            if not self.work.exists():
                git(self.root, "worktree", "add", "--quiet", "-b", branch, str(self.work), state["base"])
            require(self.work.resolve() == self.work and head(self.work) == state["base"]
                    and git(self.work, "rev-parse", "--show-toplevel").decode().strip() == str(self.work)
                    and not git(self.work, "status", "--porcelain"), "Unexpected initial checkout")
            state["initialized"] = True
            self.save()
        require(git(self.work, "branch", "--show-current").decode().strip() == branch, "Branch changed")

    def confirm(self, remote):
        state = self.state
        if state["sending"] and remote == state["sending"]:
            state.update(confirmed=remote, sending=None)
            self.save()
        require(remote == state["confirmed"], "Unexpected remote publication branch. Reconcile without force.")

    def update(self):
        """Reconcile a lost acknowledgement first. Regenerate on a new base, retaining old work."""
        state = self.state
        require(remote_id(self.root) == self.scope["origin"], "Origin changed")
        develop, remote = refresh(self.root, state["base"], state["branch"])
        self.confirm(remote)
        if develop != state["base"]:
            if not state["initialized"]:
                state["base"] = develop
                self.save()
            else:
                self.regenerate(develop)
        self.open_work()

    def regenerate(self, base):
        cursor = self.cursor()
        require(not cursor.get("pending") and head(self.work) == cursor["head"]
                and not git(self.work, "status", "--porcelain"),
                "Reconcile interrupted or foreign local changes before updating the base")
        self.generation(base)
        self.confirm(tips(self.root, self.state["branch"])[1])
        self.open_work()

    def flush(self, rows, reason):
        state = self.state
        parent = state["confirmed"] or state["base"]
        target = self.cursor()["head"]
        require(head(self.work) == target and not git(self.work, "status", "--porcelain"),
                "Foreign work in the publication checkout")
        outgoing(self.work, rows, parent, target)
        if not current(self.instance, rows):
            self.regenerate(state["base"])
            return False
        state["sending"] = target
        self.save()
        ref = "refs/heads/" + state["branch"]
        network(self.root, "push", "--porcelain", "--no-follow-tags", "--recurse-submodules=no",
                "origin", target + ":" + ref)
        remote = tips(self.root, state["branch"])[1]
        self.confirm(remote)
        require(state["confirmed"] == target, "Remote publication is unconfirmed")
        print(json.dumps(dict(branch=state["branch"], confirmed=target, reason=reason)), flush=True)
        return True

    def run(self, watch=0):
        require(0 <= watch <= 3600, "Watch duration must be between zero and one hour")
        with writer(self.root):
            self.start()
            return self.supervise(watch)

    def supervise(self, watch):
        started = time.monotonic()
        end = started + watch
        self.update()
        state = self.state
        conflicts = {}
        rebuilds = 0
        while True:
            conflicts.clear()
            result = S["step"](self.work, self.instance, state["branch"], state["base"],
                               self.scope["subjects"], self.scope["group"], conflicts=conflicts,
                               restore=self.scope["restore"], reviewed=self.scope["base"])
            cursor = self.cursor()
            rows = transactions(cursor, state["confirmed"] or state["base"])
            count = sum(len(row["permits"]) for row in rows)
            now = time.monotonic()
            finish = now >= end if watch else not result
            reason = due(count, now - started, finish)
            if reason or now - started >= INTERVAL:
                branch = state["branch"]
                self.update()
                if branch != state["branch"] or (reason and not self.flush(rows, reason)):
                    rebuilds += 1
                    require(rebuilds <= 3, "Source or develop keeps changing. Retry this batch later.")
                    continue
                started = time.monotonic()
            if finish:
                return dict(branch=state["branch"], confirmed=state["confirmed"],
                            conflicts=conflicts, previous=state["previous"])
            if not result:
                time.sleep(min(2, max(0, end - time.monotonic())))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--home", type=Path)
    source.add_argument("--handoff", type=Path)
    parser.add_argument("--sha256")
    parser.add_argument("--source")
    parser.add_argument("--branch", required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--subject", action="append", required=True)
    parser.add_argument("--restore", action="append", default=[], help="Reviewed restoration subject")
    parser.add_argument("--group", default="catalogue/non-classe")
    parser.add_argument("--watch", type=int, default=0)
    args = parser.parse_args()
    binding = None
    if args.handoff:
        require(args.sha256 and args.source, "Specify the independent digest and source")
        adapter = runpy.run_path(str(HERE / "publication-source.py"))["Handoff"]
        instance = adapter(args.handoff, args.sha256, args.source)
        binding = dict(sha256=args.sha256, source=args.source)
    else:
        require(not args.sha256 and not args.source, "Unexpected handoff options")
        instance = S["Instance"](args.home)
    result = Batch(S["ROOT"], instance, args.branch, args.base, args.subject, args.group,
                   binding=binding, restore=args.restore).run(args.watch)
    print(json.dumps(result, sort_keys=True))
    return 2 if result["conflicts"] else 0


if __name__ == "__main__":
    os.umask(0o077)
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(str(error) if isinstance(error, ValueError) else "Batch interrupted. Inspect the private journal.")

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
import tempfile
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


def network(root, *args, hooks=None):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    options = ["-c", "core.hooksPath=" + hooks] if hooks else []
    result = subprocess.run(["git", "--no-replace-objects", *options, *args], cwd=root, env=env,
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
    require(result.returncode == 0, f"Git {args[0]} failed. Reconcile remote refs before retrying.")
    return result.stdout


def guard_ref(expected, original, arguments):
    """Check Git's actual advertisement and preserve any existing repository hook."""
    lines = sys.stdin.buffer.read()
    fields = lines.splitlines()
    if fields:
        if len(fields) != 1 or fields[0].split()[1:] != [item.encode() for item in expected]:
            sys.exit("Publication branch changed before push")
    # Keep the caller's original hook environment for nested Git operations.
    if original:
        env = os.environ.copy()
        env.pop("GIT_CONFIG_PARAMETERS", None)
        sys.exit(subprocess.run([original, *arguments], input=lines, env=env).returncode)


def send(root, target, ref, expected):
    """Use a normal fast-forward push, checking the old object on Git's own connection."""
    original = git(root, "rev-parse", "--path-format=absolute", "--git-path", "hooks/pre-push")
    path = Path(os.fsdecode(original).rstrip("\n"))
    hook = str(path) if path.is_file() and os.access(path, os.X_OK) else None
    with tempfile.TemporaryDirectory(prefix="publication-") as directory:
        guard = Path(directory) / "pre-push"
        fields = [target, ref, expected or "0" * len(target)]
        with os.fdopen(os.open(guard, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o700), "w") as out:
            out.write(f"#!{sys.executable} -IB\nimport runpy, sys\n"
                      f"runpy.run_path({__file__!r})['guard_ref']({fields!r}, {hook!r}, sys.argv[1:])\n")
        require(os.access(guard, os.X_OK), "Unavailable push guard")
        network(root, "push", "--porcelain", "--no-follow-tags", "--recurse-submodules=no",
                "origin", target + ":" + ref, hooks=directory)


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


def current(instance, rows, available, conflicts):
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
                if not signal["withdrawn"]:
                    try:
                        S["validate_links"](projection, key, available, conflicts)
                    except ValueError:
                        return False
                C["confirm"](key, permit, instance.decision(permit["decision"]), projection)
    return True

def delivery_folder(root, branch):
    require(re.fullmatch(r"feat/[a-z0-9][a-z0-9-]{0,62}", branch), "Use a dedicated feat/ branch")
    folder = root / "local" / ("batch-" + sha(encode(branch)))
    require(folder.resolve() == folder, "Unsafe batch directory")
    return folder


def confirm(path, state, remote):
    if state["sending"] and remote == state["sending"]:
        state.update(confirmed=remote, sending=None)
        S["write_state"](path, state)
    require(remote == state["confirmed"], "Unexpected remote publication branch. Reconcile without force.")


def receipt(root, branch, *, pending_only=False):
    """Observe an existing transaction without granting another send."""
    with writer(root):
        path = delivery_folder(root, branch) / "delivery.json"
        if pending_only and not path.exists():
            return None
        state = read(path)
        require(state["scope"]["branch"] == branch and state["scope"]["origin"] == remote_id(root),
                "Unknown batch or origin")
        if pending_only and not state["sending"]:
            return None
        confirm(path, state, tips(root, state["branch"])[1])
        return {key: state[key] for key in ("branch", "confirmed", "sending", "previous")}


class Batch:
    """Own only generated feature worktrees. Never switch the caller's checkout."""

    def __init__(self, root, instance, branch, base, subjects, group, *, binding=None, restore=()):
        self.root, self.instance = root, instance
        require(COMMIT.fullmatch(base), "Specify a full base")
        require(subjects and all(D["matches"](D["ARTICLE_ID"], key) for key in subjects),
                "Supply an explicit publication scope")
        S["K"]["check_groups"]({"new": group}, {"new"})
        require(set(restore) <= set(subjects), "Restoration outside batch scope")
        self.scope = dict(branch=branch, base=base, home=str(instance.home), subjects=sorted(set(subjects)),
                          restore=sorted(set(restore)),
                          group=group, origin=remote_id(root), binding=binding)
        self.folder = delivery_folder(root, branch)
        self.path = self.folder / "delivery.json"

    def save(self):
        S["write_state"](self.path, self.state)

    def start(self):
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

    def step(self, conflicts):
        return S["step"](self.work, self.instance, self.state["branch"], self.state["base"],
                         self.scope["subjects"], self.scope["group"], conflicts=conflicts,
                         restore=self.scope["restore"], reviewed=self.scope["base"])

    def update(self):
        """Reconcile a lost acknowledgement first. Regenerate on a new base, retaining old work."""
        state = self.state
        require(remote_id(self.root) == self.scope["origin"], "Origin changed")
        develop, remote = refresh(self.root, state["base"], state["branch"])
        confirm(self.path, state, remote)
        if state["initialized"]:
            cursor = self.cursor()
            if cursor.get("pending") and head(self.work) != cursor["head"]:
                # Finish the sealed local commit before deciding whether to replay on a newer base.
                self.step({})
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
        confirm(self.path, self.state, tips(self.root, self.state["branch"])[1])
        self.open_work()

    def flush(self, rows, reason):
        state = self.state
        parent = state["confirmed"] or state["base"]
        target = self.cursor()["head"]
        require(head(self.work) == target and not git(self.work, "status", "--porcelain"),
                "Foreign work in the publication checkout")
        outgoing(self.work, rows, parent, target)
        cursor = self.cursor()
        # A previous send of this branch may still be outside develop. Check the
        # whole candidate, including prior additions whose visibility has changed.
        latest = {k: v for row in cursor["transactions"] for k, v in row["permits"].items()}
        _, _, available = D["load_inventory"](self.work / "app/catalogue")
        if not current(self.instance, [*rows, {"permits": latest}], available.keys(), self.conflicts):
            self.regenerate(state["base"])
            return False
        state["sending"] = target
        self.save()
        ref = "refs/heads/" + state["branch"]
        send(self.root, target, ref, state["confirmed"])
        remote = tips(self.root, state["branch"])[1]
        confirm(self.path, state, remote)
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
        self.conflicts = {}
        rebuilds = 0
        while True:
            self.conflicts.clear()
            result = self.step(self.conflicts)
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
                            conflicts=self.conflicts, previous=state["previous"])
            if not result:
                time.sleep(min(2, max(0, end - time.monotonic())))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--receipt", action="store_true", help="Only reconcile the pending remote commit")
    source.add_argument("--home", type=Path)
    source.add_argument("--handoff", type=Path)
    parser.add_argument("--sha256")
    parser.add_argument("--source")
    parser.add_argument("--branch", required=True)
    parser.add_argument("--base")
    parser.add_argument("--subject", action="append")
    parser.add_argument("--restore", action="append", default=[], help="Reviewed restoration subject")
    parser.add_argument("--group", default="catalogue/non-classe")
    parser.add_argument("--watch", type=int, default=0)
    args = parser.parse_args()
    if args.receipt:
        result = receipt(S["ROOT"], args.branch)
        print(json.dumps(result, sort_keys=True))
        return 2 if result["sending"] else 0
    require(args.base and args.subject, "A reviewed base and explicit subjects are required")
    binding = None
    if args.handoff:
        recovered = receipt(S["ROOT"], args.branch, pending_only=True)
        if recovered:
            print(json.dumps(recovered, sort_keys=True), flush=True)
        require(not args.watch, "Use immediate delivery for a short-lived source packet")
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

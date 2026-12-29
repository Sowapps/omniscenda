"""Resumable local Git commits for a dedicated campaign worktree."""

from contextlib import contextmanager, ExitStack
import base64
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import uuid


DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
READ_FILE = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
MANIFEST = "campaign-commit.json"
PREFIXES = ("knowledges/", "app/catalogue/knowledges/", "app/catalogue/markdown/", "app/catalogue/illustrations/")
SPECIFICATIONS = ("docs/specifications/current/", "docs/specifications/target/")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


@contextmanager
def directory_at(start, parts, create=False, mode=0o755):
    fd = os.dup(start)
    try:
        for part in parts:
            try:
                child = os.open(part, DIRECTORY, dir_fd=fd)
            except FileNotFoundError:
                if not create:
                    yield None
                    return
                try:
                    os.mkdir(part, mode, dir_fd=fd)
                except FileExistsError:
                    pass
                os.fsync(fd)
                child = os.open(part, DIRECTORY, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def read_file(directory, name):
    if directory is None:
        return None, None
    try:
        fd = os.open(name, READ_FILE, dir_fd=directory)
    except FileNotFoundError:
        return None, None
    with os.fdopen(fd, "rb") as stream:
        mode = os.fstat(stream.fileno()).st_mode
        require(stat.S_ISREG(mode), f"Expected a regular file: {name}")
        return stream.read(), stat.S_IMODE(mode)


def fingerprint(data, permissions, exact=False):
    if data is None:
        return None
    mode = "100755" if permissions & stat.S_IXUSR else "100644"
    result = [mode, digest(data)]
    if exact:
        result.append(permissions)
    return result


def clear_pending(directory, name):
    try:
        mode = os.stat(name, dir_fd=directory, follow_symlinks=False).st_mode
    except FileNotFoundError:
        return
    require(stat.S_ISREG(mode), f"Invalid pending file: {name}")
    os.unlink(name, dir_fd=directory)
    os.fsync(directory)


def replace_file(directory, name, pending, data, mode):
    clear_pending(directory, pending)
    fd = os.open(pending, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                 0o600, dir_fd=directory)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fchmod(stream.fileno(), mode)
        os.fsync(stream.fileno())
    os.replace(pending, name, src_dir_fd=directory, dst_dir_fd=directory)
    os.fsync(directory)


@contextmanager
def lock(directory, name):
    fd = os.open(name, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK,
                 0o600, dir_fd=directory)
    try:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "Invalid campaign lock")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError("Campaign transaction is already running") from error
        os.fsync(directory)
        yield fd
    finally:
        os.close(fd)


def validate_changes(changes):
    require(isinstance(changes, dict), "Expected a dictionary of campaign changes")
    for path, data in changes.items():
        require(isinstance(path, str) and "\\" not in path and "\x00" not in path,
                "Invalid campaign path")
        parts = path.split("/")
        require(all(part and part.lower() not in {".", "..", ".git"} for part in parts),
                f"Invalid campaign path: {path!r}")
        require(path in ("app/catalogue/knowledges.sha256", "app/catalogue/illustrations.sha256") or path.startswith(PREFIXES)
                or (path.startswith(SPECIFICATIONS) and path.endswith(".md")),
                f"Path is outside the campaign scope: {path!r}")
        require(data is None or isinstance(data, bytes), f"Expected bytes or None: {path!r}")
        require(not any("/".join(parts[:index]) in changes for index in range(1, len(parts))),
                f"Overlapping campaign paths: {path!r}")
        path.encode("utf-8")
    return dict(sorted(changes.items()))


def git_records(output):
    return output.removesuffix(b"\0").split(b"\0") if output else ()


class Transaction:
    def __init__(self, root, root_fd, journal, journal_fd, branch, base, changes, message):
        self.root = root
        self.root_fd = root_fd
        self.journal = journal
        self.journal_fd = journal_fd
        self.ref = "refs/heads/" + branch
        self.base = base
        self.changes = changes
        self.message = message
        self.lock_fds = ()
        config = {"GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM"}
        self.env = {name: value for name, value in os.environ.items()
                    if not name.startswith("GIT_") or name in config}
        self.env.update(GIT_OPTIONAL_LOCKS="0", GIT_NO_LAZY_FETCH="1",
                        GIT_TERMINAL_PROMPT="0", GIT_NO_REPLACE_OBJECTS="1",
                        GIT_ALLOW_PROTOCOL="")
        self.request = {
            "root": str(root), "ref": self.ref, "base": base, "message": message,
            "changes": {path: None if data is None else digest(data)
                        for path, data in changes.items()},
        }

    def git(self, *args, data=None, env=None):
        return subprocess.run(
            ["git", "-c", "core.fsmonitor=false", "-c", "core.fsync=all",
             "-c", "core.fsyncMethod=fsync", "-c", "core.logAllRefUpdates=true",
             "-c", "maintenance.auto=false", "-c", "gc.auto=0", *args],
            cwd=self.root, env=self.env if env is None else env, input=data, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, check=True, pass_fds=self.lock_fds,
        ).stdout

    def head(self):
        require(self.git("symbolic-ref", "-q", "HEAD").decode().rstrip("\n") == self.ref,
                "HEAD is on the wrong branch")
        return self.git("rev-parse", "--verify", "HEAD").decode().strip()

    def tree(self):
        entries = {}
        for record in git_records(self.git("ls-tree", "-r", "-z", self.base)):
            metadata, name = record.split(b"\t", 1)
            mode, _, object_id = metadata.decode().split()
            entries[os.fsdecode(name)] = (mode, object_id)
        return entries

    def index(self):
        entries = {}
        for record in git_records(self.git("ls-files", "-v", "--stage", "-z")):
            metadata, name = record.split(b"\t", 1)
            flag, mode, object_id, stage = metadata.decode().split()
            require(flag == "H" and stage == "0", "Index has hidden or unmerged entries")
            entries[os.fsdecode(name)] = (mode, object_id)
        return entries

    def status(self, permitted=(), pending=()):
        # OS supervision and installed dependencies are never campaign inputs.
        private = ("local/", "app/vendor/")
        require(not self.git("ls-files", "-z", "--", *private), "Tracked private or dependency files")
        excluded = [":(top,exclude)" + path for path in private]
        output = self.git("status", "--porcelain=v1", "-z", "--no-renames",
                          "--untracked-files=all", "--ignored=traditional", "--ignore-submodules=none",
                          "--", ".", *excluded)
        for record in git_records(output):
            flags, path = record[:2], os.fsdecode(record[3:])
            if flags in (b"??", b"!!"):
                if path in pending:
                    continue
            require(path in permitted, f"Foreign worktree or index change: {path!r}")

    def contents(self, path):
        parts = path.split("/")
        with directory_at(self.root_fd, parts[:-1]) as parent:
            return read_file(parent, parts[-1])

    def save(self, plan):
        data = json.dumps(plan, sort_keys=True).encode("utf-8") + b"\n"
        replace_file(self.journal_fd, MANIFEST, MANIFEST + ".pending", data, 0o600)

    def destinations(self, plan, expected):
        destinations = {}
        for path, checksum in self.request["changes"].items():
            target = None
            if checksum is not None:
                mode = expected[path][0]
                target = [mode, checksum]
                if "original_data" in plan:
                    original = plan["original"][path]
                    permissions = 0o755 if mode == "100755" else 0o644
                    target.append(original[2] if original and original[:2] == target else permissions)
            destinations[path] = target
        return destinations

    def verify_progress(self, plan, before, expected, scratch, destinations):
        index = self.index()
        require(index == before or index == expected, "Foreign index changes")
        pending = {str(Path(path).with_name(scratch)) for path in self.changes}
        self.status(self.changes, pending)
        for path, target in destinations.items():
            actual = fingerprint(*self.contents(path), exact="original_data" in plan)
            require(actual == plan["original"][path] or actual == target,
                    f"Foreign worktree change: {path!r}")

    def apply(self, scratch, changes, previous, desired):
        for path, data in changes.items():
            old, new = previous[path], desired[path]
            parts = path.split("/")
            with directory_at(self.root_fd, parts[:-1], create=data is not None) as parent:
                exact = any(value and len(value) == 3 for value in (old, new))
                current = fingerprint(*read_file(parent, parts[-1]), exact=exact)
                require(current == old or current == new, f"Foreign worktree change: {path!r}")
                if parent is None:
                    continue
                if current == new:
                    clear_pending(parent, scratch)
                elif data is None:
                    os.unlink(parts[-1], dir_fd=parent)
                    os.fsync(parent)
                else:
                    mode = 0o755 if new[0] == "100755" else 0o644
                    if exact:
                        mode = new[2]
                    replace_file(parent, parts[-1], scratch, data, mode)

    def candidate(self, before):
        expected = before.copy()
        for path, data in self.changes.items():
            require(not any(parent.as_posix() in before for parent in Path(path).parents),
                    f"Campaign path crosses a tracked file or Git link: {path!r}")
            previous = before.get(path)
            require(previous is None or previous[0] in ("100644", "100755"),
                    f"Campaign path is not a regular Git file: {path!r}")
            if data is None:
                expected.pop(path, None)
            else:
                mode = "100644" if previous is None else previous[0]
                object_id = self.git("hash-object", "-w", "--stdin", data=data).decode().strip()
                expected[path] = mode, object_id
        return expected

    def stage(self, before, expected):
        records = []
        for path in self.changes:
            if before.get(path) == expected.get(path):
                continue
            mode, object_id = expected.get(path, ("0", "0" * len(self.base)))
            records.append(f"{mode} {object_id}\t".encode() + path.encode() + b"\0")
        if records:
            self.git("update-index", "-z", "--index-info", data=b"".join(records))

    def verify_staged(self, expected, destinations):
        require(self.index() == expected, "Staged tree differs from the campaign")
        require(not self.git("diff-files", "--raw", "--no-renames", "-z"),
                "Worktree differs from the campaign index")
        self.status(self.changes)
        for path, target in destinations.items():
            exact = target is not None and len(target) == 3
            require(fingerprint(*self.contents(path), exact=exact) == target,
                    f"Worktree differs from campaign: {path!r}")

    def verify_destination(self, path, index):
        checksum = self.request["changes"][path]
        target = None if checksum is None else [index[path][0], checksum]
        require(fingerprint(*self.contents(path)) == target,
                f"Worktree differs from campaign: {path!r}")

    def rollback_data(self, plan):
        data = {}
        saved = plan.get("original_data", {})
        for path, original in plan["original"].items():
            if original is None:
                data[path] = None
                continue
            if path in saved:
                content = base64.b64decode(saved[path], validate=True)
            else:
                # Older journals only recorded the fingerprint of the original bytes.
                content = self.git("cat-file", "--filters", f"{self.base}:{path}")
            require(digest(content) == original[1], f"Cannot restore original bytes: {path!r}")
            data[path] = content
        return data

    def rollback(self, plan, before, expected, scratch, destinations):
        data = self.rollback_data(plan)
        require(self.head() == self.base, "HEAD moved during campaign rollback")
        self.verify_progress(plan, before, expected, scratch, destinations)
        self.apply(scratch, data, destinations, plan["original"])
        require(self.head() == self.base, "HEAD moved during campaign rollback")
        self.verify_progress(plan, before, expected, scratch, destinations)
        self.stage(expected, before)
        self.git("update-index", "--really-refresh")
        require(self.index() == before, "Foreign index changes during campaign rollback")
        self.status()
        for path, original in plan["original"].items():
            require(fingerprint(*self.contents(path), exact="original_data" in plan) == original,
                    f"Foreign worktree change during campaign rollback: {path!r}")
        clear_pending(self.journal_fd, MANIFEST)

    def matches_commit(self, plan, commit):
        headers, separator, body = self.git("cat-file", "commit", commit).partition(b"\n\n")
        parents = [line for line in headers.splitlines() if line.startswith(b"parent ")]
        trees = [line for line in headers.splitlines() if line.startswith(b"tree ")]
        return (separator and parents == [b"parent " + self.base.encode()]
                and trees == [f"tree {plan.get('tree')}".encode()]
                and body == self.message.encode() + b"\n")

    def commit(self, plan, expected, destinations, verify):
        action = "campaign-commit " + plan["id"]
        # Native hooks share the worktree and object store, with a private HEAD and index.
        with tempfile.TemporaryDirectory(prefix="candidate-", dir=self.journal) as temporary:
            isolated = Path(temporary)
            (isolated / "HEAD").write_text(self.base + "\n", encoding="ascii")
            (isolated / "commondir").write_text(str(self.common_dir) + "\n", encoding="utf-8")
            (isolated / "config.worktree").symlink_to(self.git_dir / "config.worktree")
            shutil.copyfile(self.git_dir / "index", isolated / "index")
            shared = os.fsdecode(self.git("rev-parse", "--path-format=absolute",
                                          "--shared-index-path")).rstrip("\n")
            if shared:
                shutil.copyfile(shared, isolated / Path(shared).name)
            env = dict(self.env, GIT_DIR=str(isolated), GIT_WORK_TREE=str(self.root))
            ref_storage = self.git("config", "--default=files", "--get", "extensions.refStorage")
            if ref_storage == b"reftable\n":
                # The reftable backend stores the detached HEAD in its own local stack.
                (isolated / "reftable").mkdir()
                self.git("update-ref", "--no-deref", "HEAD", self.base, env=env)
            config = ("config", "--list", "--name-only", "--null", "--includes")
            require(self.git(*config) == self.git(*config, env=env),
                    "Git configuration differs under the isolated HEAD")
            hooks = ("rev-parse", "--path-format=absolute", "--git-path", "hooks")
            require(self.git(*hooks) == self.git(*hooks, env=env),
                    "Git hooks differ under the isolated HEAD")
            self.git("commit", "--cleanup=verbatim", "-m", self.message,
                     env=dict(env, GIT_REFLOG_ACTION=action))
            commit = self.git("rev-parse", "--verify", "HEAD", env=env).decode().strip()
        require(self.matches_commit(plan, commit),
                "Commit differs from the prepared campaign tree, parent or message")
        self.verify_staged(expected, destinations)
        verify("before_promotion")
        self.verify_staged(expected, destinations)
        require(self.head() == self.base, "HEAD moved before promotion")
        self.git("update-ref", "--no-deref", "-m", f"{action}: {self.message}",
                 self.ref, commit, self.base)

    def finish(self, plan, head):
        result = plan.get("result")
        if result is None:
            action = "campaign-commit " + plan["id"]
            reflog = self.git("reflog", "show", "-1", "--format=%H%x00%gs", self.ref)
            require(self.matches_commit(plan, head)
                    and reflog.startswith(f"{head}\0{action}: ".encode()),
                    "HEAD diverged from the campaign transaction")
        else:
            require(result == head, "HEAD diverged from the completed campaign transaction")
        self.status()
        index = self.index()
        for path in self.changes:
            self.verify_destination(path, index)
        if result is None:
            plan["result"] = head
            self.save(plan)
        return head

    def run(self, checkpoint):
        raw, _ = read_file(self.journal_fd, MANIFEST)
        plan = json.loads(raw) if raw is not None else None
        head = self.head()
        if plan is not None:
            require(plan["request"] == self.request, "Resume with the original campaign request")
            require(re.fullmatch(r"[a-f0-9]{32}", plan["id"]), "Invalid campaign journal")
            if head != self.base or "result" in plan:
                return self.finish(plan, head)
        require(head == self.base, "HEAD differs from the expected campaign base")
        before = self.tree()
        if plan is None:
            require(self.index() == before, "Foreign index changes")
            self.status()
            contents = {path: self.contents(path) for path in self.changes}
            original = {path: fingerprint(*content, exact=True)
                        for path, content in contents.items()}
            require(all((value is not None) == (path in before)
                        for path, value in original.items()),
                    "Campaign destinations differ from the base index")
            plan = {"request": self.request, "id": uuid.uuid4().hex,
                    "original": original, "original_data": {
                        path: base64.b64encode(data).decode("ascii")
                        for path, (data, _) in contents.items() if data is not None}}
            # Check every destination before making the request durable.
            expected = self.candidate(before)
            plan["entries"] = {p: expected.get(p) for p in self.changes}
            self.save(plan)
            checkpoint("prepared")
        else:
            expected = self.candidate(before)
        scratch = ".campaign-commit-" + plan["id"] + ".pending"
        destinations = self.destinations(plan, expected)
        if plan.get("rollback"):
            self.rollback(plan, before, expected, scratch, destinations)
            return self.run(checkpoint)
        self.verify_progress(plan, before, expected, scratch, destinations)
        require(self.head() == self.base, "HEAD moved during the campaign")
        self.apply(scratch, self.changes, plan["original"], destinations)
        self.stage(before, expected)
        # Refresh stat data before diff-files so raw index updates do not look dirty.
        self.git("update-index", "--really-refresh")
        self.verify_staged(expected, destinations)
        if expected == before:
            require(self.head() == self.base, "HEAD moved during the campaign")
            self.status()
            plan["result"] = self.base
            self.save(plan)
            return self.base
        guard = self.root / "tools/dev/git/git-check.py"
        with directory_at(self.root_fd, ("tools", "dev", "git")) as guard_dir:
            held = read_file(guard_dir, guard.name)[0]
            require(held is not None and guard_dir is not None, "The staged Git guard is missing")
        subprocess.run(["python3", "-IB", str(guard), "staged", *(["--chapters"] if b'"--chapters"' in held else [])], cwd=self.root,  # An older one looks at them by itself.
                       env=self.env, pass_fds=self.lock_fds, check=True)
        self.verify_staged(expected, destinations)
        tree = self.git("write-tree").decode().strip()
        require(plan.get("tree", tree) == tree, "Staged tree differs from the prepared commit")
        plan["tree"] = tree
        self.save(plan)

        def verify(phase):
            try:
                checkpoint(phase)
            except ValueError as refusal:
                try:
                    require(self.head() == self.base, "HEAD moved before campaign rollback")
                    self.verify_staged(expected, destinations)
                    plan["rollback"] = True
                    self.save(plan)
                    self.rollback(plan, before, expected, scratch, destinations)
                except (ValueError, OSError, subprocess.CalledProcessError) as error:
                    refusal.add_note(f"Campaign rollback incomplete: {error}")
                raise

        verify("before_commit")
        require(self.head() == self.base, "HEAD moved before commit")
        self.verify_staged(expected, destinations)
        self.commit(plan, expected, destinations, verify)
        checkpoint("after_commit")
        return self.finish(plan, self.head())


def publish(root, journal, branch, base, changes, message, checkpoint=None, *, recover_only=False, cancel=False):
    """Commit campaign changes locally and return the full commit ID.

    To resume after an exception or process exit, call again with the same root,
    journal, branch, base, changes and message. Keep the journal after success.
    With recover_only, pass just the reviewed specification bytes. This mode
    only verifies an existing commit against the original request and receipt.
    With cancel, restore an interrupted preparation that lost approval.
    A no-op returns base. An optional checkpoint callback accepts a phase name:
    "prepared", "before_commit", "before_promotion" or "after_commit". The locks remain held while
    it runs. A ValueError at "before_commit" rolls back verified campaign changes.
    Other exceptions and process exits leave the journal available for replay.
    The worktree and journal must be dedicated to the campaign. Ordinary Git
    lock files left by an interrupted Git process require separate inspection.
    """
    require(isinstance(branch, str) and branch.startswith("feat/"), "Protected or invalid branch")
    require(isinstance(base, str) and re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", base),
            "Expected a full base commit ID")
    require(isinstance(message, str) and message and message == message.strip()
            and message.isprintable(), "Expected a single-line commit title")
    changes = validate_changes(changes)
    root, journal = Path(root).absolute(), Path(journal).absolute()
    require(".." not in root.parts and ".." not in journal.parts, "Invalid directory traversal")
    require("local" in journal.parts[1:-1] and root != journal and not root.is_relative_to(journal),
            "Expected a private campaign journal below local/")
    require(not journal.is_relative_to(root) or journal.relative_to(root).parts[0] == "local",
            "A worktree journal must be below top-level local/")
    with ExitStack() as stack:
        anchor = os.open("/", DIRECTORY)
        stack.callback(os.close, anchor)
        root_fd = stack.enter_context(directory_at(anchor, root.parts[1:]))
        require(root_fd is not None, "Worktree is missing")
        git_entry = os.stat(".git", dir_fd=root_fd, follow_symlinks=False).st_mode
        require(stat.S_ISDIR(git_entry) or stat.S_ISREG(git_entry), "Invalid worktree Git entry")
        transaction = Transaction(root, root_fd, journal, None, branch, base, changes, message)
        transaction.git("check-ref-format", transaction.ref)
        top = transaction.git("rev-parse", "--show-toplevel").decode().rstrip("\n")
        require(Path(top) == root, "Expected the root of the dedicated worktree")
        location = transaction.git("rev-parse", "--path-format=absolute",
                                   "--git-dir", "--git-common-dir")
        git_dir, common_dir = map(Path, os.fsdecode(location).rstrip("\n").split("\n"))
        transaction.git_dir, transaction.common_dir = git_dir, common_dir
        git_fd = stack.enter_context(directory_at(anchor, git_dir.parts[1:]))
        common_fd = stack.enter_context(directory_at(anchor, common_dir.parts[1:]))
        require(git_fd is not None and common_fd is not None, "Git directory is missing")
        git_lock = stack.enter_context(lock(git_fd, "campaign-commit.lock"))
        branch_lock = stack.enter_context(lock(
            common_fd, "campaign-commit-" + digest(transaction.ref.encode()) + ".lock"))
        transaction.lock_fds = (git_lock, branch_lock)
        for marker in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge",
                       "rebase-apply", "sequencer", "index.lock", "HEAD.lock"):
            require(not os.path.lexists(git_dir / marker), f"Git operation in progress: {marker}")
        if journal.is_relative_to(root):
            require(not transaction.git("ls-files", "-z", "--", "local"),
                    "The private directory contains tracked files")
        journal_fd = stack.enter_context(directory_at(anchor, journal.parts[1:], create=True, mode=0o700))
        info = os.fstat(journal_fd)
        require(info.st_uid == os.getuid() and not info.st_mode & 0o022, "Journal is not private")
        journal_lock = stack.enter_context(lock(journal_fd, "campaign-commit.lock"))
        transaction.journal_fd = journal_fd
        transaction.lock_fds = (git_lock, branch_lock, journal_lock)
        if recover_only or cancel:
            raw, _ = read_file(journal_fd, MANIFEST)
            require(raw is not None, "Missing campaign journal")
            plan = json.loads(raw)
            recorded = plan["request"]["changes"]
            docs = {p: d for p, d in recorded.items() if p.startswith(SPECIFICATIONS)}
            require(docs == transaction.request["changes"], "Different campaign specifications")
            transaction.changes = validate_changes(dict.fromkeys(recorded))
            transaction.request["changes"] = recorded
            require(plan["request"] == transaction.request and re.fullmatch(r"[a-f0-9]{32}", plan["id"]),
                    "Different campaign request")
            head = transaction.head()
            if cancel:
                require(head == base and "result" not in plan and set(plan["entries"]) == set(recorded),
                        "Cannot cancel an advanced or foreign campaign")
                before = transaction.tree()
                expected = before.copy()
                for path, entry in plan["entries"].items():
                    if entry is None:
                        expected.pop(path, None)
                    else:
                        expected[path] = tuple(entry)
                scratch = ".campaign-commit-" + plan["id"] + ".pending"
                targets = transaction.destinations(plan, expected)
                transaction.verify_progress(plan, before, expected, scratch, targets)
                plan["rollback"] = True
                transaction.save(plan)
                transaction.rollback(plan, before, expected, scratch, targets)
                return base
            require(head != base, "No campaign commit to recover")
            return transaction.finish(plan, head)
        return transaction.run(checkpoint if checkpoint is not None else lambda phase: None)

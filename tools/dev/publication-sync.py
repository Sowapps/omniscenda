"""Supervised local publication for one reviewed branch and one private instance."""
import argparse
from contextlib import closing, contextmanager
import fcntl
import os
from pathlib import Path
import re
import runpy
import sqlite3
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
C = runpy.run_path(str(HERE / "campaign.py"))
D = C["DELIVERY"]
K = C["PROJECTION"]["KNOWLEDGE"]
require, encode, decode, sha = (D[k] for k in ("require", "encode", "decode", "sha"))
SIGNALS = runpy.run_path(str(ROOT / "app/bin/publication-signals.py"))
from v1_decisions import decision_show
from v1_public import snapshot


class Instance:
    """Hold the normal SQLite writer reservation through final promotion."""

    def __init__(self, home):
        self.home = home

    @contextmanager
    def reserve(self):
        with closing(SIGNALS["connect"](self.home, readonly=True)) as reader:
            location = (self.home / "application.sqlite").as_uri()
            with closing(sqlite3.connect(location + "?mode=rw", uri=True, timeout=4)) as lock:
                lock.execute("BEGIN IMMEDIATE")
                self.reader = reader
                try:
                    yield
                finally:
                    self.reader = None

    def context(self):
        return SIGNALS["Context"](self.reader, self.home, {"id": "local"},
                                  "publication:signals", domain="general")

    def events(self):
        return list(SIGNALS["current_signals"](self.context()))

    def decision(self, key):
        return decision_show(self.context(), {"id": key})

    def projection(self):
        return snapshot(self.home)


def git(root, *args):
    return subprocess.check_output(["git", "--no-replace-objects", *args], cwd=root)


def write_state(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        out.write(encode(data))
        out.flush()
        os.fsync(out.fileno())
    os.replace(out.name, path)
    fd = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def contracts(root, base, key, permit, totals):
    """Update both reviewed markers. Never insert an editorial string into the contracts."""
    require(D["matches"](D["ARTICLE_ID"], key), "Unexpected article identifier")
    label = f"{key} revision {permit['revision']} ({permit['action']})"
    changes = {}
    for area, prefix in (("target", "Regression baseline"), ("current", "Last synchronized change")):
        path = f"docs/specifications/{area}/acquisition.md"
        text = git(root, "show", f"{base}:{path}").decode()
        line = f"{prefix} · {label}."
        if area == "current":
            line += " {} subjects, {} public revisions, {} current citations and {} relations.".format(*totals)
        updated, n = re.subn(rf"^{prefix} · .+$", line, text, flags=re.MULTILINE)
        require(n == 1 and updated != text, "Missing, duplicate or stale specification marker")
        changes[path] = updated.encode()
    return changes


def counts(article, revisions):
    return (1, revisions, len(article["sources"]), len(article["relations"]))


def select(root, instance, state):
    _, files, entries = D["load_inventory"](root / "app/catalogue")
    scope = state["scope"]["subjects"]
    snapshot_ = None
    for event in instance.events():
        key = event["article"]["id"]
        if scope and key not in scope:
            continue
        revision = event["article"]["revision"]
        previous = state["latest"].get(key)
        name, entry = entries.get(key, (None, None))
        last = max(entry["article"]["revision"] if entry else 0,
                   previous["revision"] if previous else 0)
        if revision <= last or (event["withdrawn"] and not entry):
            continue
        if snapshot_ is None:
            snapshot_ = instance.projection()
        if not event["withdrawn"]:
            article = snapshot_["catalog"][key]
            try:
                D["public_article"](article, key)
            except D["Conflict"] as error:
                print(f"Deferred {key} ({error})", file=sys.stderr)
                continue
        group = None
        action = "withdraw" if event["withdrawn"] else "upsert"
        if entry is None:
            group = state["scope"]["group"]
            if previous and previous["action"] == "withdraw":
                action = "restore"
                group = previous["group"]
        elif event["withdrawn"]:
            group = K["reference"](K["scan"](root / "knowledges"))[4][key]
        permit = dict(action=action, expected=sha(files[name]) if name else None,
                      decision=event["decisionId"], revision=revision,
                      digest=C["revision_digest"](snapshot_, key),
                      group=group if not entry else None, omittedRevisions=[])
        C["confirm"](key, permit, instance.decision(permit["decision"]), snapshot_)
        rows = [counts(row["article"], len(row["history"]))
                for identity, (_, row) in entries.items() if identity != key]
        if not event["withdrawn"]:
            rows.append(counts(article, 1 + len(snapshot_["catalogVersions"][key])))
        return dict(key=key, permit=permit, group=group, totals=list(map(sum, zip(*rows))))
    return None


def step(root, instance, branch, base, subjects, group):
    """Drain one item. The fixed cursor survives a stop anywhere in campaign.deliver."""
    root = Path(root).resolve()
    require(branch.startswith("feat/") and re.fullmatch("[a-f0-9]{40}|[a-f0-9]{64}", base),
            "Use a dedicated feature branch and full reviewed commit")
    require(git(root, "branch", "--show-current").decode().strip() == branch, "Wrong branch")
    require(all(D["matches"](D["ARTICLE_ID"], key) for key in subjects), "Invalid subject")
    K["check_groups"]({"new": group}, {"new"})
    journal = root / "local" / ("sync-" + sha(encode(branch)))
    require(journal.resolve() == journal, "Unsafe journal")
    journal.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(not journal.stat().st_mode & 0o077, "Private journal required")
    settings = dict(branch=branch, home=str(instance.home), base=base,
                    subjects=sorted(set(subjects)), group=group)
    path = journal / "cursor.json"
    fd = os.open(journal / "sync.lock", os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state = decode(D["read_regular"](path)) if path.exists() else dict(
            scope=settings, head=base, latest={}, pending=None)
        require(state["scope"] == settings, "Scope changed. Review the existing journal.")
        parent = state["head"]
        head = git(root, "rev-parse", "HEAD").decode().strip()
        with instance.reserve():
            if not state["pending"]:
                require(head == parent, "Unexpected branch advance")
                state["pending"] = select(root, instance, state)
                if state["pending"] is None:
                    if not path.exists():
                        write_state(path, state)
                    return None
                write_state(path, state)
            pending = state["pending"]
            key, permit = pending["key"], pending["permit"]
            docs = contracts(root, parent, key, permit, pending['totals'])
            message = f"Synchronize {key} revision {permit['revision']}"
            def decision(decision_id):
                require(any(e["decisionId"] == decision_id and e["article"]["id"] == key
                            and e["article"]["revision"] == permit["revision"]
                            and e["withdrawn"] == (permit["action"] == "withdraw")
                            for e in instance.events()), "Signal superseded")
                return instance.decision(decision_id)

            try:
                commit = C["deliver"](root, journal, branch, parent, {key: permit}, docs,
                                      message, instance.projection, decision)
            except ValueError:
                # A superseded preparation can be retired only after verified rollback.
                if (head == parent and git(root, "rev-parse", "HEAD").decode().strip() == parent
                        and not git(root, "status", "--porcelain")
                        and not any(e["decisionId"] == permit["decision"] for e in instance.events())):
                    state["pending"] = None
                    write_state(path, state)
                raise
            state["latest"][key] = dict(revision=permit["revision"], action=permit["action"],
                                        group=pending["group"], commit=commit)
            state.update(head=commit, pending=None)
            write_state(path, state)
            return commit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", required=True, type=Path)
    parser.add_argument("--branch", required=True)
    parser.add_argument("--base", required=True)
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--subject", action="append")
    scope.add_argument("--all-current", action="store_true")
    parser.add_argument("--group", default="catalogue/non-classe")
    parser.add_argument("--watch", type=int, default=0, help="Poll for this many seconds, up to 3600")
    args = parser.parse_args()
    require(0 <= args.watch <= 3600, "Invalid watch interval")
    instance = Instance(args.home)
    end = time.monotonic() + args.watch
    while True:
        result = step(ROOT, instance, args.branch, args.base, args.subject or [], args.group)
        if result:
            print(result, flush=True)
        if args.watch and time.monotonic() >= end:
            break
        if not result:
            if not args.watch:
                break
            time.sleep(min(2, max(0, end - time.monotonic())))


if __name__ == "__main__":
    os.umask(0o077)
    main()

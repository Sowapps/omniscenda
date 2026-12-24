"""Supervised local publication for one reviewed branch and one private instance."""
import argparse
from contextlib import closing, contextmanager, nullcontext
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
HANDOFF = runpy.run_path(str(ROOT / 'app/bin/publication-handoff.py'))


class Instance:
    """Hold the normal SQLite writer reservation through final promotion."""

    def __init__(self, home):
        self.home = home

    @contextmanager
    def reserve(self):
        with closing(SIGNALS["connect"](self.home, readonly=True)) as reader:
            location = (self.home / "application.sqlite").as_uri()
            with closing(sqlite3.connect(location + "?mode=rw", uri=True, timeout=4)) as lock:
                self.reader, self.lock = reader, lock
                self.inode = (self.home / "application.sqlite").stat()
                try:
                    yield
                finally:
                    self.reader = self.lock = None

    def guard_promotion(self):
        # Do not keep D09 audit or unrelated editorial writers behind Git hooks.
        self.lock.execute("BEGIN IMMEDIATE")
        require(os.path.samestat(self.inode, (self.home / "application.sqlite").stat()),
                "Instance changed during publication")

    def context(self):
        return SIGNALS["Context"](self.reader, self.home, {"id": "local"},
                                  "publication:signals", domain="general")

    def events(self):
        return list(SIGNALS["current_signals"](self.context()))

    def decision(self, key):
        return decision_show(self.context(), {"id": key})

    def predecessor(self, article):
        return HANDOFF['predecessor'](self.context(), article)

    def projection(self):
        events = (self.events() if getattr(self, "reader", None) is not None
                  else SIGNALS["read_signals"](self.home)["items"])
        data = HANDOFF["delivery_snapshot"](self.home, {e["article"]["id"] for e in events})
        if "visibleTargets" in data:
            # Check every expanded installed edition before returning the strict
            # six-field inventory. Keep unrelated local records and reservations.
            HANDOFF["public_scope"](data, set(data["visibleTargets"]))
            del data["visibleTargets"]
        return data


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


def contracts(root, base, permits, totals):
    """Update both reviewed markers. Never insert an editorial string into the contracts."""
    require(all(D["matches"](D["ARTICLE_ID"], key) for key in permits), "Unexpected article identifier")
    label = ", ".join(f"{key} revision {permit['revision']} ({permit['action']})"
                      for key, permit in sorted(permits.items()))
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


restore_guard = runpy.run_path(str(HERE / "restore-guard.py"))["validate"]


class Deferred(ValueError):
    """No eligible complete batch is ready yet."""


def release_check(entries, scope, snapshot_, events):
    """Missing authority is a stop, never permission to erase a repository identity."""
    local = set(snapshot_["localArticleIds"])
    history = D["projection"](snapshot_)
    for key in entries.keys() & local:
        if not scope or key in scope:
            check_entry(key, entries[key][1], snapshot_, history, events.get(key))
    return history


def check_entry(key, entry, snapshot_, history, signal):
    rev = entry["article"]["revision"]
    if key not in snapshot_["catalog"]:
        require(signal and signal["withdrawn"] and signal["article"]["revision"] > rev,
                f"Quarantine {key}. Public visibility lost without an authorized withdrawal.")
        return
    current = D["projected_entry"](snapshot_, history, key)
    if current["article"]["revision"] == rev:
        require(encode(current) == encode(entry),
                f"Quarantine {key}. Public projection changed without a new revision.")
    else:
        # The next revision may be incomplete. It cannot authorize retention
        # of an edition or event that is no longer in the public history.
        prior = {a["revision"]: a for a in current["versions"]}
        events_by_rev = {e["revision"]: e for e in current["history"]}
        for revision, (article, event) in D["entry_revisions"](entry, key).items():
            require(encode(prior.get(revision)) == encode(article)
                    and encode(events_by_rev.get(revision)) == encode(event),
                    f"Quarantine {key}. Installed public history changed.")
        require(signal and not signal["withdrawn"] and signal["article"]["revision"] > rev,
                f"Quarantine {key}. No current authority for a revision change.")


def dependencies(key, events, entries, snapshot_):
    """Close over new targets and dependants of withdrawals, including cycles."""
    required, pending = set(), [key]
    while pending:
        item = pending.pop()
        if item in required:
            continue
        require(item in events, f"Missing related approval for {item}")
        required.add(item)
        if events[item]["withdrawn"]:
            pending.extend(source for source, (_, row) in entries.items()
                           if any(r["target"] == item for r in row["article"]["relations"]))
        else:
            projected = snapshot_["catalog"].get(item)
            require(projected and projected["revision"] == events[item]["article"]["revision"],
                    "Approval changed during selection")
            for edge in projected["relations"]:
                target = edge["target"]
                if target != "omniscenda" and target not in entries:
                    pending.append(target)
    return sorted(required)


def prepare(root, parent, instance, files, entries, snapshot_, history, events, keys, default_group):
    permits, restores = {}, {}
    for key in keys:
        event = events[key]
        revision = event["article"]["revision"]
        name, entry = entries.get(key, (None, None))
        action = "withdraw" if event["withdrawn"] else "upsert"
        group = None
        if entry is None and not event["withdrawn"]:
            previous = restore_guard(root, parent, key, snapshot_, D)
            group = default_group
            if previous:
                restores[key] = previous
                group, action = previous["group"], "restore"
        permit = dict(action=action, expected=sha(files[name]) if name else None,
                      decision=event["decisionId"], revision=revision,
                      digest=C["revision_digest"](snapshot_, key), group=group, omittedRevisions=[])
        C["confirm"](key, permit, instance.decision(permit["decision"]), snapshot_)
        permits[key] = permit
    scope = {k: {"action": p["action"], "expected": p["expected"]} for k, p in permits.items()}
    _, changes = D["plan"](snapshot_, scope, files, entries, restored=restores)
    require(not any(item.get("omittedRevisions") for item in changes),
            "Revision omissions need independent reconciliation")
    if restores:
        # Use the same alias allocator and collision checks as final delivery.
        groups = {k: v["group"] for k, v in permits.items() if v["group"] is not None}
        C["PROJECTION"]["project"](root, snapshot_, scope, groups, {}, restored=restores)
    rows = [counts(row["article"], len(row["history"]))
            for identity, (_, row) in entries.items() if identity not in permits]
    rows.extend(counts(snapshot_["catalog"][key], len(history[key]))
                for key in keys if not events[key]["withdrawn"])
    return dict(permits=permits, restores=restores, totals=list(map(sum, zip(*rows))))


def validate_links(data, key, available, conflicts):
    links = HANDOFF["targets"](data, key)
    hidden = set(data["localArticleIds"]) - data["catalog"].keys()
    require(links <= available and links.isdisjoint(hidden) and links.isdisjoint(conflicts),
            "Hidden or conflicting dependency in current or historical relations")


def select(root, instance, state, conflicts=None):
    _, files, entries = D["load_inventory"](root / "app/catalogue")
    scope = state["scope"]["subjects"]
    snapshot_ = instance.projection()
    events = {e["article"]["id"]: e for e in instance.events()}
    for key, event in events.items():
        if scope and key not in scope:
            continue
        article = snapshot_["catalog"].get(key)
        if ((article is None) != event["withdrawn"]
                or (article and article["revision"] != event["article"]["revision"])):
            raise Deferred("Publication changed between projection and approval reads")
    require(state["latest"].keys() <= set(snapshot_["localArticleIds"]),
            "Quarantine. A previously delivered subject disappeared from the instance.")
    if conflicts is None:
        history = release_check(entries, scope, snapshot_, events)
    else:
        history = D["projection"](snapshot_)
        local = set(snapshot_["localArticleIds"])
        for key in scope:
            if key not in local or key not in events:
                conflicts[key] = "No current approval at source"
            elif key in entries:
                try:
                    check_entry(key, entries[key][1], snapshot_, history, events.get(key))
                    if events[key]["withdrawn"]:
                        require(instance.predecessor(events[key]["article"]) == HANDOFF["digest"](entries[key][1]),
                                "Withdrawal belongs to another edition")
                except ValueError:
                    conflicts[key] = "Incompatible history, visibility or authority"
    ready = {}
    for key, event in events.items():
        if scope and key not in scope:
            continue
        if conflicts is not None and key in conflicts:
            continue
        previous = state["latest"].get(key)
        entry = entries.get(key)
        last = max(entry[1]["article"]["revision"] if entry else 0,
                   previous["revision"] if previous else 0)
        if event["article"]["revision"] > last and (entry or not event["withdrawn"]):
            ready[key] = event
    deferred = []
    for key in sorted(ready, key=lambda k: not ready[k]["withdrawn"]):
        try:
            keys = dependencies(key, ready, entries, snapshot_)
            if conflicts is not None:
                for identity in keys:
                    if not ready[identity]["withdrawn"]:
                        available = entries.keys() | set(keys)
                        validate_links(snapshot_, identity, available, conflicts)
            proposal = prepare(root, state["head"], instance, files, entries, snapshot_, history,
                               ready, keys, state["scope"]["group"])
            if conflicts is not None:
                for identity, permit in proposal["permits"].items():
                    if permit["action"] == "restore":
                        require(identity in state["scope"]["restore"], "Restoration needs an explicit scope")
                    if permit["action"] in ("restore", "withdraw"):
                        path = "knowledges/" + K["dossier"](identity, K["DEFAULT_DEPTH"])
                        original = state["scope"]["reviewed"]
                        require(not git(root, "diff", "--name-only", original, state["scope"]["base"], "--", path),
                                "Reviewed subject changed upstream")
            return proposal
        except ValueError as error:
            if conflicts is not None:
                conflicts[key] = "Deferred publication or dependency"
            else:
                deferred.append(f"Deferred {key} ({error})")
    if deferred:
        raise Deferred("\n".join(deferred))
    return None


def journal_path(root, branch):
    return root / "local" / ("sync-" + sha(encode(branch)))


def step(root, instance, branch, base, subjects, group, *, conflicts=None, restore=(), reviewed=None):
    """Drain one item. The fixed cursor survives a stop anywhere in campaign.deliver."""
    root = Path(root).resolve()
    require(branch.startswith("feat/") and re.fullmatch("[a-f0-9]{40}|[a-f0-9]{64}", base),
            "Use a dedicated feature branch and full reviewed commit")
    require(git(root, "branch", "--show-current").decode().strip() == branch, "Wrong branch")
    require(all(D["matches"](D["ARTICLE_ID"], key) for key in subjects), "Invalid subject")
    K["check_groups"]({"new": group}, {"new"})
    journal = journal_path(root, branch)
    require(journal.resolve() == journal, "Unsafe journal")
    journal.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(not journal.stat().st_mode & 0o077, "Private journal required")
    settings = dict(branch=branch, home=str(instance.home), base=base,
                    subjects=sorted(set(subjects)), group=group)
    if conflicts is not None:
        settings.update(restore=sorted(restore), reviewed=reviewed or base)
    path = journal / "cursor.json"
    fd = os.open(journal / "sync.lock", os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state = decode(D["read_regular"](path)) if path.exists() else dict(
            scope=settings, head=base, latest={}, pending=None)
        require(state["scope"] == settings, "Scope changed. Review the existing journal.")
        parent = state["head"]
        head = git(root, "rev-parse", "HEAD").decode().strip()
        with instance.reserve() if head == parent else nullcontext():
            if not state["pending"]:
                require(head == parent, "Unexpected branch advance")
                state["pending"] = select(root, instance, state, conflicts)
                if state["pending"] is None:
                    if not path.exists():
                        write_state(path, state)
                    return None
                write_state(path, state)
            pending = state["pending"]
            permits = pending["permits"]
            docs = contracts(root, parent, permits, pending["totals"])
            key = next(iter(permits))
            message = (f"Synchronize {key} revision {permits[key]['revision']}" if len(permits) == 1
                       else f"Synchronize {len(permits)} linked editorial decisions")

            def verified_projection():
                data = instance.projection()
                live = {e["article"]["id"]: e for e in instance.events()}
                if instance.lock.in_transaction:
                    _, _, candidate = D["load_inventory"](root / "app/catalogue")
                    scope = permits if conflicts is not None else settings["subjects"]
                    release_check(candidate, scope, data, live)
                for identity, permit in permits.items():
                    event = live.get(identity)
                    require(event and event["decisionId"] == permit["decision"]
                            and event["article"]["revision"] == permit["revision"]
                            and event["withdrawn"] == (permit["action"] == "withdraw"),
                            "Signal superseded")
                return data

            try:
                commit = C["deliver"](root, journal, branch, parent, permits, docs,
                                      message, verified_projection, instance.decision,
                                      guard_promotion=instance.guard_promotion, restored=pending["restores"])
            except ValueError:
                # A changed projection can be reconsidered only after a proven rollback.
                if (head == parent and git(root, "rev-parse", "HEAD").decode().strip() == parent
                        and not git(root, "status", "--porcelain")):
                    state["pending"] = None
                    write_state(path, state)
                raise
            for identity, permit in permits.items():
                state["latest"][identity] = dict(revision=permit["revision"], action=permit["action"],
                                                 commit=commit, decision=permit["decision"], digest=permit["digest"])
            if conflicts is not None:
                state.setdefault("transactions", []).append({"parent": parent, "commit": commit, "permits": permits})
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
        try:
            result = step(ROOT, instance, args.branch, args.base, args.subject or [], args.group)
        except Deferred as error:
            if time.monotonic() >= end:
                raise
            print(error, file=sys.stderr)
            time.sleep(2)
            continue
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

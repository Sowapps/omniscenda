"""Verify a restored public subject against its committed reference history."""

import os
from pathlib import Path
import re
import runpy
import subprocess


KNOWLEDGE = runpy.run_path(str(Path(__file__).with_name("knowledge.py")))
COMMIT = re.compile(r"[a-f0-9]{40}|[a-f0-9]{64}")
INDEX = "knowledges/index.json"


def metadata(index, identity, delivery):
    if type(index["format"]) is not int or index["format"] != 2:
        raise ValueError("Expected a format 2 historical reference index.")
    if KNOWLEDGE["check_depth"](index["depth"]) != KNOWLEDGE["DEFAULT_DEPTH"]:
        raise ValueError("Historical index uses a different subject path.")
    rows = [row for row in index["entries"] if row[1] == identity]
    if len(rows) != 1:
        raise ValueError("Historical index must identify the subject exactly once.")
    alias, _, filename, _ = rows[0]
    group = index["groups"][identity]
    if not (delivery["matches"](KNOWLEDGE["NAME"], alias) and alias != "omniscenda"
            and delivery["matches"](delivery["FILENAME"], filename)):
        raise ValueError("Invalid historical subject alias or filename.")
    KNOWLEDGE["check_groups"]({identity: group}, {identity})
    return {"filename": filename, "alias": alias, "group": group}


def historical_entry(read_json):
    events = read_json("history.json")
    if not isinstance(events, list) or not events:
        raise ValueError("Missing historical subject events.")
    versions = [read_json(KNOWLEDGE["revision_path"]("", event["revision"]) + "record.json")
                for event in events[:-1]]
    return {"article": read_json("record.json"), "versions": versions, "history": events}


def validate(root: Path, parent: str, identity: str, snapshot: dict, delivery: dict) -> dict | None:
    """Require a newer public revision retaining every committed version and event.

    Prefer the latest metadata on the parent commit's first-parent line. If the
    subject existed only on merged branches, use the first occurrence in Git's
    topological walk. Always validate content from all reachable branches.
    """
    if not isinstance(parent, str) or not COMMIT.fullmatch(parent):
        raise ValueError("Expected a full parent commit ID.")
    if not delivery["matches"](delivery["ARTICLE_ID"], identity):
        raise ValueError("Invalid subject ID.")
    path = "knowledges/" + KNOWLEDGE["dossier"](identity, KNOWLEDGE["DEFAULT_DEPTH"])
    env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    env.update(GIT_ALLOW_PROTOCOL="", GIT_NO_LAZY_FETCH="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_CONFIG_NOSYSTEM="1", GIT_GRAFT_FILE=os.devnull,
               GIT_CEILING_DIRECTORIES=str(root.resolve().parent))

    def git(*args):
        try:
            return subprocess.check_output(
                ["git", "--no-optional-locks", "--no-replace-objects", "--literal-pathspecs", *args],
                cwd=root, env=env, stderr=subprocess.PIPE,
            )
        except (OSError, subprocess.CalledProcessError) as exc:
            raise ValueError(f"Cannot read Git restoration history with {args[0]}.") from exc

    if git("rev-parse", "--is-shallow-repository").strip() != b"false":
        raise ValueError("Restoration requires complete Git history.")
    if git("cat-file", "-t", parent).strip() != b"commit":
        raise ValueError("Expected a parent commit.")

    log_args = ("--format=%H %P", parent, "--", path)
    history = git("log", "--full-history", "--topo-order", *log_args).decode("ascii").split()
    if not history:
        return None
    latest = git("log", "--first-parent", "-1", *log_args).decode("ascii").split()
    # A parent of a path-changing commit can have newer index-only metadata.
    commits = dict.fromkeys([parent, *latest[:2], *history])
    decode = delivery["decode"]
    entry_revisions = delivery["entry_revisions"]
    retained = None
    checked = set()
    try:
        for commit in commits:
            item = git("ls-tree", "-z", commit, "--", path)
            if not item:
                continue
            mode, kind, tree = item.split(b"\t", 1)[0].decode("ascii").split()
            if mode != "040000" or kind != "tree":
                raise ValueError("Expected a committed historical subject directory.")
            if tree in checked:
                continue
            if retained is None:
                retained = metadata(decode(git("cat-file", "blob", f"{commit}:{INDEX}")),
                                    identity, delivery)
                events = delivery["projection"](snapshot)
                if identity not in snapshot["catalog"]:
                    raise ValueError("Restored subject has no public projection.")
                restored = entry_revisions(delivery["projected_entry"](snapshot, events, identity), identity)

            old = historical_entry(lambda name: decode(git("cat-file", "blob", f"{tree}:{name}")))
            omitted = delivery["check_revision_advance"](entry_revisions(old, identity), restored)
            if omitted:
                raise ValueError(f"Restoration omits historical revisions {omitted}.")
            checked.add(tree)
    except (IndexError, KeyError, TypeError) as exc:
        raise ValueError("Invalid historical subject, index or public snapshot.") from exc
    if retained is None:
        raise ValueError("Cannot recover the subject directory from its Git history.")
    return retained

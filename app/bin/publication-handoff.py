"""Export an explicitly scoped public handoff from an owner-only OS instance."""
import argparse
from contextlib import closing
import os
from pathlib import Path
import re
import runpy
import sqlite3
import sys
import time

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
from repository import atomic_write, encode, require, sha256
from storage_path import instance_path, storage_path
from v1_core import Context, Problem, connect, digest, identifier
from v1_decisions import decision_show
from v1_public import catalogue_projection, project, public_editions, snapshot

current_signals = runpy.run_path(str(BIN / "publication-signals.py"))["current_signals"]
ARTICLE_ID = re.compile(r"article-[0-9a-f]{24}")
VERSION = 1
VALID_SECONDS = 300
MAX_BYTES = 32 * 1024 * 1024


def minimal_decision(detail):
    result = {key: detail[key] for key in (
        "article", "producedCurrentArticle", "appliedRevision", "currentSubjectRevision",
        "controllingDecisionId", "effectiveDecisionId",
    )}
    result["article"] = {key: detail["article"][key] for key in ("id", "revision")}
    result["decision"] = {key: detail["decision"][key] for key in (
        "id", "kind", "status", "outcome", "appliedRevision",
    )}
    result["effects"] = [{key: effect[key] for key in ("target", "status")}
                         for effect in detail["effects"]]
    return result


def predecessor(ctx, article):
    """Bind the immediately preceding public edition without exporting withdrawn text."""
    number = article["revision"] - 1
    require(number > 0, "Missing withdrawal predecessor.")
    previous = ctx.get("article", article["id"], number)
    projected = project(ctx, previous)
    require(projected is not None, "Withdrawal needs an independently verifiable predecessor.")
    return digest(public_editions(ctx, previous, projected))


def targets(data, key):
    rows = [data["catalog"][key], *data["catalogVersions"][key]]
    return {link["target"] for row in rows for link in row["relations"]} - {"omniscenda"}


def delivery_snapshot(home, scope):
    """Expand only approved installed additions, using the same renderer as the live reader."""
    data = snapshot(home)
    keys = sorted(key for key in scope if key in data["legacyOverlays"]
                  and data["legacyOverlays"][key]["current"].get("enrichment"))
    if keys:
        require(set(keys).isdisjoint(data["localArticleIds"]), "Ambiguous delivery identity.")
        entries = catalogue_projection(home, "delivery", dict(data, deliver=keys))
        require(isinstance(entries, dict) and entries.keys() == set(keys), "Incomplete installed projection.")
        for key, entry in entries.items():
            del data["legacyOverlays"][key]
            data["localArticleIds"].append(key)
            data["catalog"][key] = entry["article"]
            data["catalogVersions"][key] = entry["versions"]
            data["history"].extend(entry["history"])
            data.setdefault("visibleTargets", {})[key] = set(entry["visibleTargets"])
        data["localArticleIds"].sort()
    return data


def public_scope(data, subjects):
    require(subjects <= set(data["localArticleIds"]), "A scoped article is missing from the projection.")
    require(subjects.isdisjoint(data["legacyOverlays"]), "A scoped legacy overlay needs reconciliation.")
    catalog = {key: data["catalog"][key] for key in sorted(subjects & data["catalog"].keys())}
    versions = {key: data["catalogVersions"][key] for key in catalog}
    for key, row in catalog.items():
        visible = data.get("visibleTargets", {}).get(key, data["catalog"].keys())
        require(targets(data, key) <= visible, "A relation target is not visible.")
        revisions = [row, *versions[key]]
        require(all("_composition" not in revision for revision in revisions),
                "Composed revisions need a separate delivery contract.")
        require(all(revision["sections"] for revision in revisions),
                "Each public revision needs supported sections.")
    return dict(catalog=catalog, catalogVersions=versions, localArticleIds=sorted(subjects),
                history=[event for event in data["history"] if event["id"] in catalog],
                legacyOverlays={}, reservedPaths={})


def export(home, subjects, source, destination, *, expected=None):
    """Create a fresh private file and return the SHA-256 to record independently."""
    identifier(source)
    home = instance_path(home)
    destination = storage_path(destination, relative=True)
    subjects = tuple(subjects)
    require(subjects and all(isinstance(key, str) and ARTICLE_ID.fullmatch(key) for key in subjects)
            and len(set(subjects)) == len(subjects), "Supply distinct explicit article IDs.")
    scope = set(subjects)
    parent = destination.parent
    require(parent.is_dir(), "Use a real handoff directory.")
    info = parent.stat()
    require(info.st_uid == os.geteuid() and not info.st_mode & 0o022,
            "The handoff directory must be owner-controlled.")

    database = home / "application.sqlite"
    inode = database.lstat()
    with closing(connect(home, readonly=True)) as db:
        version = db.execute("PRAGMA data_version").fetchone()[0]
        issued = int(time.time())
        db.execute("BEGIN")
        ctx = Context(db, home, {"id": "local"}, "publication:signals", domain="general", now=issued)
        events = sorted((event for event in current_signals(ctx) if event["article"]["id"] in scope),
                        key=lambda event: event["article"]["id"])
        require({event["article"]["id"] for event in events} == scope,
                "Every requested subject needs a current publication signal.")
        if expected is not None and (len(events) != 1 or events[0]["withdrawn"]
                or expected != (events[0]["article"]["revision"], events[0]["decisionId"])):
            raise Problem(409, "The reviewed publication changed.")
        projection = public_scope(delivery_snapshot(home, scope), scope)
        decisions, withdrawals = {}, {}
        for event in events:
            article = event["article"]
            visible = projection["catalog"].get(article["id"])
            require((visible is None and event["withdrawn"]) or
                    (visible is not None and not event["withdrawn"] and visible["revision"] == article["revision"]),
                    "Publication changed between approval and projection.")
            if event["withdrawn"]:
                withdrawals[article["id"]] = predecessor(ctx, article)
            key = event["decisionId"]
            decisions[key] = minimal_decision(decision_show(ctx, {"id": key}))
        expires = issued + VALID_SECONDS
        data = encode(dict(version=VERSION, source=source, issuedAt=issued, expiresAt=expires,
                           projection=projection, events=events, decisions=decisions, withdrawals=withdrawals))
        db.execute("ROLLBACK")
        # The public snapshot opens its own read connection. Refuse an export
        # assembled across any intervening commit or store replacement.
        require(version == db.execute("PRAGMA data_version").fetchone()[0]
                and os.path.samestat(inode, database.lstat()), "Instance changed during handoff export.")
    require(len(data) <= MAX_BYTES and issued <= time.time() < expires,
            "Handoff exceeds the size or time limit.")
    atomic_write(destination, data)
    return sha256(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog=(
        "Confirm the source and SHA-256 through a separate trusted channel before using the file."
    ))
    parser.add_argument("--home", required=True, type=Path)
    parser.add_argument("--subject", required=True, action="append")
    parser.add_argument("--source", required=True, help="Recognized source identifier")
    parser.add_argument("--destination", required=True, type=Path, help="New local handoff file")
    args = parser.parse_args()
    try:
        print(export(args.home, args.subject, args.source, args.destination))
    except ValueError as error:
        sys.exit(str(error))
    except (OSError, sqlite3.Error, Problem):
        sys.exit("Cannot read the private store or create the handoff.")


if __name__ == "__main__":
    main()

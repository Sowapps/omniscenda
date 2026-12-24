"""Check explicit reuse grants against a verified page package, offline.

Run with Python 3.10+ and the platform's trusted bin/page-package.py beside
this script. The operator supplies two local UTF-8 JSON files and the
inventory's exact-byte SHA-256 from an independently trusted decision record.
OS read permissions apply. This tool writes only its JSON result to stdout.

Inventory schema 1 (synthetic excerpt; replace both digest placeholders with
64 lowercase hexadecimal digits and supply a record for every component):

{
  "schema_version": 1,
  "package_sha256": "<verified page package payload digest>",
  "edition": "synthetic-edition",
  "as_of": "2030-01-01T00:00:00Z",
  "expires_at": "2030-01-02T00:00:00Z",
  "components": [{
    "component": ["metadata", "synthetic-page", "page"],
    "revision": 1,
    "authority": "synthetic reviewer",
    "evidence": [{
      "id": "synthetic-decision", "revision": "review-1",
      "sha256": "<digest of the synthetic decision record>"
    }],
    "uses": ["commercial_integration"],
    "starts_at": "2030-01-01T00:00:00Z",
    "expires_at": null,
    "withdrawn_at": null
  }]
}

    python3 -B bin/clearance.py PACKAGE.json RIGHTS.json \
      --inventory-sha256 TRUSTED_SHA256 --use commercial_integration

The package digest binds the exact semantic payload, including selection and
order. A component's revision has the same JSON type and value as in the
package. Component keys are:

  ["metadata", page_id, "page" | "technical" | "credits"]
  ["reference", page_id, "parent", parent_index]
  ["reference", page_id, "source", source_id]
  [category, page_id, "node", node_key, ...]
    metadata: no suffix for node structure, or "item", item_index for
              item metadata, or "placement" for the rendition descriptor
              and credit
    author:   no suffix for heading, prose and author credits, or "item",
              item_index for context and reason, or "placement", field for
              each nonempty alt, caption or transcript
    reference: "target" for a node target, or "item", item_index, "target"
  ["asset", media_index]

Indexes start at zero. Page-scoped records use the host page revision,
including on extracts; assets use the rendition revision. Citation records
cover their occurrences within the page. Omitted media and empty packages
block clearance. Historical v1 packages still require explicit author grants
for their prose.

At the reported UTC time the inventory and each grant must be effective.
Start times are inclusive. Expiry and withdrawal times are exclusive upper
bounds. Null means no expiry or withdrawal is recorded for that grant. Empty
uses deny all uses. Pass --use once per action the intended use entails.
Redistribution, commercial integration, derivation and resale each require
their own grant. A commercial integration that redistributes the package needs
both grants. Grants cover this input only and do not clear a resulting
derivative, its sources, or subsequent resale.

For retained packages include --repository DIRECTORY --expected-index SHA256
to require membership and no notice on the pinned local repository as well.
Without them the check covers only the supplied inventory. Both resources
are snapshots and can fall behind later decisions.
Evidence IDs, revisions and digests are decision references. Verify authority,
provenance, operative terms, obligations and current withdrawals independently.
The tool checks the supplied inventory's digest and freshness window. It does
not open evidence or detect withdrawals issued after the inventory snapshot.
The example is synthetic and provides no permission. Exit 0 means the supplied
decision record clears all requested uses, 1 means denied, 2 means CLI error.
"""

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import stat
import sys
from types import SimpleNamespace


USES = ("redistribution", "commercial_integration", "derivation", "resale")
HEX_DIGEST = re.compile(r"[0-9a-f]{64}")
UTC_TIMESTAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
GRANT_FIELDS = {
    "component", "revision", "authority", "evidence", "uses", "starts_at",
    "expires_at", "withdrawn_at",
}


@dataclass(frozen=True)
class Grant:
    revision: int | str
    uses: frozenset[str]
    starts_at: datetime
    expires_at: datetime | None
    withdrawn_at: datetime | None


def read_local(path):
    def open_nonblocking(filename, flags):
        return os.open(filename, flags | os.O_NONBLOCK)

    with open(path, "rb", opener=open_nonblocking) as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            raise OSError("expected a regular file")
        return handle.read()


def is_text(value):
    return isinstance(value, str) and bool(value.strip())


def is_digest(value):
    return isinstance(value, str) and HEX_DIGEST.fullmatch(value) is not None


def utc(value):
    if not isinstance(value, str) or not UTC_TIMESTAMP.fullmatch(value):
        raise ValueError("expected a UTC timestamp")
    return datetime.fromisoformat(value[:-1] + "+00:00")


def read_grants(inventory, validator):
    fields = ("schema_version", "package_sha256", "edition", "as_of", "expires_at", "components")
    validator["object_fields"](inventory, fields)
    if (type(inventory["schema_version"]) is not int or inventory["schema_version"] != 1
            or not is_digest(inventory["package_sha256"]) or not is_text(inventory["edition"])):
        raise ValueError("invalid inventory header")
    as_of = utc(inventory["as_of"])
    expires_at = utc(inventory["expires_at"])
    if as_of >= expires_at:
        raise ValueError("invalid inventory window")
    grants = {}
    for row in validator["sequence"](inventory["components"]):
        validator["object_fields"](row, GRANT_FIELDS)
        parts = validator["sequence"](row["component"])
        if (not parts or not all(isinstance(part, str) or type(part) is int for part in parts)):
            raise ValueError("invalid component key")
        key = tuple(parts)
        if key in grants or not is_text(row["authority"]):
            raise ValueError("duplicate component or missing authority")
        validator["revision"](row["revision"])
        proofs = validator["sequence"](row["evidence"])
        if not proofs:
            raise ValueError("missing evidence")
        for proof in proofs:
            validator["object_fields"](proof, ("id", "revision", "sha256"))
            validator["revision"](proof["revision"])
            if not is_text(proof["id"]) or not is_digest(proof["sha256"]):
                raise ValueError("invalid evidence reference")
        uses = validator["strings"](row["uses"])
        if len(set(uses)) != len(uses) or not set(uses) <= set(USES):
            raise ValueError("invalid reuse action")
        start = utc(row["starts_at"])
        end = utc(row["expires_at"]) if row["expires_at"] is not None else None
        withdrawn = utc(row["withdrawn_at"]) if row["withdrawn_at"] is not None else None
        if end is not None and end <= start:
            raise ValueError("invalid grant window")
        grants[key] = Grant(row["revision"], frozenset(uses), start, end, withdrawn)
    return as_of, expires_at, grants


def components(package, walk_nodes):
    for page in package["pages"]:
        page_id = page["id"]
        revision = page["revision"]
        yield ("metadata", page_id, "page"), revision
        if page.get("technical") is not None:
            yield ("metadata", page_id, "technical"), revision
        if page["credits"]:
            yield ("metadata", page_id, "credits"), revision
        for index, _ in enumerate(page.get("parents", [])):
            yield ("reference", page_id, "parent", index), revision
        for source in page["sources"]:
            yield ("reference", page_id, "source", source["id"]), revision
        for _, node in walk_nodes(page["body"]):
            location = (page_id, "node", node["key"])
            yield ("metadata", *location), revision
            if any(node.get(field) for field in ("heading", "text", "author_credits")):
                yield ("author", *location), revision
            if node.get("target"):
                yield ("reference", *location, "target"), revision
            for index, item in enumerate(node.get("items", [])):
                item_location = (*location, "item", index)
                yield ("metadata", *item_location), revision
                if item.get("context") or item.get("reason"):
                    yield ("author", *item_location), revision
                if item.get("target"):
                    yield ("reference", *item_location, "target"), revision
            if "media" in node:
                yield ("metadata", *location, "placement"), revision
                for field in ("alt", "caption", "transcript"):
                    if node["media"].get(field):
                        yield ("author", *location, "placement", field), revision
    for index, entry in enumerate(package["media"]):
        yield ("asset", index), entry["revision"]


def check_components(package, grants, validator, uses, now):
    if not package["pages"]:
        yield {"code": "empty_package"}
    for omission in package["omissions"]:
        yield {"code": "component_omitted",
               "component": ["metadata", omission["page_id"], "node", omission["node_key"]]}
    for key, revision in components(package, validator["walk_nodes"]):
        grant = grants.pop(key, None)
        if grant is None:
            yield {"component": key, "code": "missing_grant"}
            continue
        if type(grant.revision) is not type(revision) or grant.revision != revision:
            yield {"component": key, "code": "revision_mismatch"}
            continue
        if grant.withdrawn_at is not None and now >= grant.withdrawn_at:
            yield {"component": key, "code": "withdrawn"}
        if grant.expires_at is not None and now >= grant.expires_at:
            yield {"component": key, "code": "grant_expired"}
        if now < grant.starts_at:
            yield {"component": key, "code": "grant_not_yet_effective"}
        for use in uses:
            if use not in grant.uses:
                yield {"component": key, "code": "use_not_granted", "use": use}
    for key in grants:
        yield {"component": key, "code": "unexpected_component"}


def evaluate(args, now):
    try:
        validator = runpy.run_path(str(Path(__file__).with_name("page-package.py")))
    except (OSError, ImportError, SyntaxError):
        return [{"code": "package_verifier_unavailable"}]
    try:
        package_bytes = read_local(args.package)
    except OSError:
        return [{"code": "package_unreadable"}]
    try:
        decoder = {"object_pairs_hook": validator["unique_object"],
                   "parse_constant": validator["invalid_number"]}
        package = json.loads(package_bytes.decode("utf-8"), **decoder)
        validator["verify"](package)
    except (TypeError, ValueError, RecursionError):
        return [{"code": "package_invalid"}]
    try:
        inventory_bytes = read_local(args.inventory)
    except OSError:
        return [{"code": "inventory_unreadable"}]
    if hashlib.sha256(inventory_bytes).hexdigest() != args.inventory_sha256:
        return [{"code": "inventory_digest_mismatch"}]
    try:
        inventory = json.loads(inventory_bytes.decode("utf-8"), **decoder)
        as_of, expires_at, grants = read_grants(inventory, validator)
    except (TypeError, ValueError, RecursionError):
        return [{"code": "inventory_invalid"}]
    if (inventory["package_sha256"] != package["manifest"]["sha256"]
            or inventory["edition"] != package["edition"]):
        return [{"code": "package_binding_mismatch"}]
    if now < as_of:
        return [{"code": "inventory_not_yet_effective"}]
    if now >= expires_at:
        return [{"code": "inventory_expired"}]
    if args.repository is not None:
        try:
            repository = runpy.run_path(str(Path(__file__).with_name("repository.py")))
            with repository["locked_repository"](args.repository):
                state, packages, _ = repository["load_repository"](
                    SimpleNamespace(**validator), args.repository, args.expected_index)
                key = package["manifest"]["sha256"]
                if key not in packages:
                    return [{"code": "package_not_in_repository"}]
                if key in state["notices"]:
                    return [{"code": "repository_notice", "status": state["notices"][key][-1]["status"]}]
        except (OSError, ValueError, TypeError, ImportError, SyntaxError, KeyError, RecursionError):
            return [{"code": "repository_unverified"}]
    return list(check_components(package, grants, validator, args.use, now))


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from storage_path import storage_path

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("package", type=Path, help="page-package JSON")
    parser.add_argument("inventory", type=Path, help="rights inventory JSON")
    parser.add_argument("--inventory-sha256", required=True, help="trusted exact-byte inventory digest")
    parser.add_argument("--repository", type=Path)
    parser.add_argument("--expected-index", help="trusted current repository index digest")
    parser.add_argument("--use", action="append", choices=USES, required=True,
                        help="requested action (repeat to require every action)")
    args = parser.parse_args()
    if (args.repository is None) != (args.expected_index is None):
        parser.error("--repository and --expected-index must be supplied together")
    if not is_digest(args.inventory_sha256):
        parser.error("--inventory-sha256 must be 64 lowercase hexadecimal digits")
    try:
        args.package = storage_path(args.package, relative=True)
        args.inventory = storage_path(args.inventory, relative=True)
        if args.repository is not None:
            args.repository = storage_path(args.repository, relative=True)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    args.use = list(dict.fromkeys(args.use))
    now = datetime.now(timezone.utc).replace(microsecond=0)
    reasons = evaluate(args, now)
    print(json.dumps({"evaluated_at": now.isoformat().replace("+00:00", "Z"),
                      "scope": "inventory_only" if args.repository is None else "inventory_and_repository",
                      "inventory_sha256": args.inventory_sha256, "expected_index": args.expected_index,
                      "uses": args.use, "decision": "deny" if reasons else "allow",
                      "reasons": reasons}))
    return int(bool(reasons))


if __name__ == "__main__":
    raise SystemExit(main())

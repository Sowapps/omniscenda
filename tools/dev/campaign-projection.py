"""Build a read-only campaign delta from an authorized public snapshot."""

import io
import os
from pathlib import Path
import re
import runpy
import subprocess
import tarfile
from tempfile import TemporaryDirectory


KNOWLEDGE = runpy.run_path(str(Path(__file__).with_name("knowledge.py")))
regenerate = runpy.run_path(str(Path(__file__).with_name("knowledge-targeted.py")))["regenerate"]
DELIVERY = KNOWLEDGE["DELIVERY"]
require = DELIVERY["require"]


def retain_record_order(entry, old):
    """Keep the original serialization of revisions verified by delivery.plan."""
    retained = DELIVERY["entry_revisions"](old, old["article"]["id"])
    versions, history = [], []
    for article, event in zip(entry["versions"], entry["history"][:-1]):
        previous, original_event = retained.get(article["revision"], (article, event))
        versions.append(previous)
        history.append(original_event)
    parts = dict(article=entry["article"], versions=versions,
                 history=[*history, entry["history"][-1]])
    return {key: parts[key] for key in old}


def update_groups(groups, previous_groups, entries, changes, scope):
    """Require a reviewed group for each new entry and allow identical addition retries."""
    require(isinstance(groups, dict), "Expected an explicit map of new subject groups.")
    added = entries.keys() - previous_groups.keys()
    require(added <= groups.keys(), "Missing group for an added subject.")
    for change in changes:
        identity = change["id"]
        if identity in groups and identity not in added:
            require(change["operation"] == "unchanged"
                    and scope[identity]["expected"] is None
                    and change["file"] == f"{identity}.json"
                    and previous_groups[identity] == groups[identity],
                    "Only an added subject may be assigned a group.")
    require(groups.keys() <= scope.keys(), "Group supplied for a subject outside the delivery scope.")
    return {identity: (groups[identity] if identity in added else previous_groups[identity])
            for identity in entries}


def project(root: Path, snapshot: dict, scope: dict, groups: dict,
            omissions: dict, *, mode: str = "targeted", restored=None) -> dict[str, bytes | None]:
    """Return repository-relative byte replacements and deletions without writing files."""
    require(mode in ("targeted", "full"), "Unknown projection mode.")
    for directory in (root, root / "app"):
        require(not directory.is_symlink() and directory.is_dir(), "Expected a real repository directory.")
    source = KNOWLEDGE["scan"](root / "knowledges")
    installed = KNOWLEDGE["installed_files"](root / "app/catalogue")
    return project_files(source, installed, snapshot, scope, groups, omissions, mode=mode, restored=restored)


def commit_files(git, base, mode):
    """Load catalogue blobs once per object, while retaining every managed path."""
    tree = git("ls-tree", "-rz", "--full-tree", base, "--", "knowledges", "app/catalogue")
    records = [record.split(b"\t", 1) for record in tree.split(b"\0")[:-1]]
    for metadata, _ in records:
        bits, kind, _ = metadata.split()
        require(kind == b"blob" and bits in (b"100644", b"100755"), "Unexpected catalogue file type.")
    if mode == "full" or git("config", "--default", "false", "--get", "core.autocrlf").strip().lower() != b"false":
        return None
    paths = {b"app", b"app/catalogue", b"knowledges"}
    for _, raw_path in records:
        paths.add(raw_path)
        parent = raw_path.rpartition(b"/")[0]
        while parent and parent not in paths:
            paths.add(parent)
            parent = parent.rpartition(b"/")[0]

    # Archive attributes may exclude paths or substitute bytes. Keep the existing
    # archive path when those rules apply or Git cannot query the pinned attributes.
    try:
        attributes = git("check-attr", "--source=" + base, "-z", "--stdin", "-a",
                         data=b"".join(path + b"\0" for path in sorted(paths))).split(b"\0")
    except subprocess.CalledProcessError:
        return None
    conversions = {b"export-ignore", b"export-subst", b"eol", b"text", b"crlf",
                   b"working-tree-encoding", b"ident", b"filter"}
    if conversions.intersection(attributes[1::3]):
        return None

    source, installed = {}, {}
    for metadata, raw_path in records:
        object_id = metadata.split()[2]
        path = raw_path.decode()
        if path.startswith("knowledges/"):
            source[path.removeprefix("knowledges/")] = object_id
        elif path.startswith("app/catalogue/"):
            name = path.removeprefix("app/catalogue/")
            if (name in (KNOWLEDGE["MANIFEST"], KNOWLEDGE["PROJECT"]) or KNOWLEDGE["is_illustration"](name)
                    or name.startswith(("knowledges/", "markdown/"))):
                installed[name] = object_id
            else:
                require(name not in ("knowledges", "markdown", "illustrations"), "Expected a real catalogue directory.")

    require("index.json" in source and KNOWLEDGE["MANIFEST"] in installed
            and KNOWLEDGE["PROJECT"] in installed, "Incomplete pinned catalogue.")
    objects = dict.fromkeys([*source.values(), *installed.values()])
    raw = git("cat-file", "--batch", data=b"".join(object_id + b"\n" for object_id in objects))
    offset = 0
    for object_id in objects:
        end = raw.index(b"\n", offset)
        header = raw[offset:end].split()
        require(len(header) == 3 and header[:2] == [object_id, b"blob"], "Missing pinned catalogue blob.")
        start = end + 1
        offset = start + int(header[2]) + 1
        require(raw[offset - 1:offset] == b"\n", "Incomplete pinned catalogue blob.")
        objects[object_id] = raw[start:offset - 1]
    require(offset == len(raw), "Unexpected pinned catalogue data.")
    return ({path: objects[object_id] for path, object_id in source.items()},
            {path: objects[object_id] for path, object_id in installed.items()})


def project_commit(root: Path, base: str, snapshot: dict, scope: dict, groups: dict,
                   omissions: dict, *, mode: str = "targeted", restored=None) -> dict[str, bytes | None]:
    """Project a pinned local Git tree without relying on the working catalogue."""
    require(mode in ("targeted", "full"), "Unknown projection mode.")
    require(re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", base), "Use a full parent commit ID.")

    def git(*args, data=None):
        return subprocess.check_output(["git", "--no-replace-objects", *args], cwd=root, input=data,
                                       env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": ""})

    require(git("cat-file", "-t", base) == b"commit\n", "Expected a parent commit.")
    files = commit_files(git, base, mode)
    if files is not None:
        return project_files(*files, snapshot, scope, groups, omissions, mode=mode, restored=restored)

    with TemporaryDirectory() as directory:
        parent = Path(directory)
        archive = git("archive", base, "--", "knowledges", "app/catalogue")
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            require(all(member.isdir() or member.isfile() for member in tar), "Unexpected catalogue file type.")
            tar.extractall(parent, filter="data")
        return project(parent, snapshot, scope, groups, omissions, mode=mode, restored=restored)


def project_files(source, installed, snapshot, scope, groups, omissions, *, mode, restored):
    require(isinstance(omissions, dict)
            and all(isinstance(revisions, list) and all(type(rev) is int for rev in revisions)
                    for revisions in omissions.values()),
            "Expected an explicit map of revision omissions.")
    before, raw_project, names, depth, previous_groups, assets = KNOWLEDGE["reference"](source)
    require(depth == KNOWLEDGE["DEFAULT_DEPTH"], "Expected the four-level reference catalogue.")
    KNOWLEDGE["compare"](KNOWLEDGE["package_verified"](source, before, raw_project, names, depth, assets), installed)

    files = {filename: installed["knowledges/" + filename] for filename, _ in before.values()}
    planned, changes = DELIVERY["plan"](snapshot, scope, files, before, restored=restored)
    removed = {}
    entries = before.copy()
    for change in changes:
        identity, filename = change["id"], change["file"]
        if change["operation"] == "withdraw":
            if identity in assets:
                pair = assets.pop(identity)
                require(set(pair) == {"index.json", "diagram.png", "diagram.json"},
                        "An attachment would lose its owner.")
                prefix = KNOWLEDGE["dossier"](identity, depth) + "/assets/"
                removed.update({prefix + name: None for name in pair})
            del entries[identity]
        elif change["operation"] != "unchanged":
            entry = DELIVERY["decode"](planned[filename])
            if identity in before:
                entry = retain_record_order(entry, before[identity][1])
                require(DELIVERY["encode"](entry) == planned[filename],
                        "Retained serialization changed the planned entry.")
                planned[filename] = KNOWLEDGE["encode"](entry)
            entries[identity] = filename, entry

    KNOWLEDGE["check_reimport"](before, entries, omissions)
    next_groups = update_groups(groups, previous_groups, entries, changes, scope)
    # Reserve the original aliases for the entire batch, including withdrawn subjects.
    taken = {"omniscenda", *names.values()}
    for identity in sorted(entries.keys() - before.keys()):
        if restored and identity in restored:
            alias = restored[identity]["alias"]
            require(KNOWLEDGE["NAME"].fullmatch(alias) and alias not in taken,
                    "Historical alias is unavailable.")
        else:
            alias = KNOWLEDGE["folder"](entries[identity][1]["article"]["title"], identity, taken)
        names[identity] = alias
        taken.add(alias)

    if mode == "full":
        next_source = KNOWLEDGE["render"](entries, raw_project, names, depth=depth,
                                          groups=next_groups, assets=assets)
        next_installed = KNOWLEDGE["application_files"](next_source)
        expected = KNOWLEDGE["catalogue_files"](planned, DELIVERY["inventory"](planned), raw_project)
        KNOWLEDGE["compare"](expected,
                             {name: raw for name, raw in next_installed.items()
                              if not name.startswith("markdown/") and not KNOWLEDGE["is_illustration"](name)})
    else:
        next_source, next_installed = regenerate(
            KNOWLEDGE, installed, before, entries, names, depth, previous_groups, next_groups,
            assets, planned, changes)
        next_source.update(removed)

    delta = {}
    for prefix, old, new in (("knowledges/", source, next_source),
                             ("app/catalogue/", installed, next_installed)):
        candidates = old.keys() | new.keys() if mode == "full" else new
        for name in sorted(candidates):
            if old.get(name) != new.get(name):
                delta[prefix + name] = new.get(name)
    return delta

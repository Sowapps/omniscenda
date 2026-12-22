"""Build a read-only campaign delta from an authorized public snapshot."""

from pathlib import Path
import runpy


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
    require(isinstance(omissions, dict)
            and all(isinstance(revisions, list) and all(type(rev) is int for rev in revisions)
                    for revisions in omissions.values()),
            "Expected an explicit map of revision omissions.")
    for directory in (root, root / "app"):
        require(not directory.is_symlink() and directory.is_dir(), "Expected a real repository directory.")
    source = KNOWLEDGE["scan"](root / "knowledges")
    installed = KNOWLEDGE["installed_files"](root / "app/catalogue")
    before, raw_project, names, depth, previous_groups, assets = KNOWLEDGE["reference"](source)
    require(depth == KNOWLEDGE["DEFAULT_DEPTH"], "Expected the four-level reference catalogue.")
    KNOWLEDGE["compare"](KNOWLEDGE["package_verified"](source, before, raw_project, names, depth), installed)

    files = {filename: installed["knowledges/" + filename] for filename, _ in before.values()}
    planned, changes = DELIVERY["plan"](snapshot, scope, files, before, restored=restored)
    entries = before.copy()
    for change in changes:
        identity, filename = change["id"], change["file"]
        if change["operation"] == "withdraw":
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
                              if not name.startswith("markdown/")})
    else:
        next_source, next_installed = regenerate(
            KNOWLEDGE, installed, before, entries, names, depth, previous_groups, next_groups,
            assets, planned, changes)

    delta = {}
    for prefix, old, new in (("knowledges/", source, next_source),
                             ("app/catalogue/", installed, next_installed)):
        candidates = old.keys() | new.keys() if mode == "full" else new
        for name in sorted(candidates):
            if old.get(name) != new.get(name):
                delta[prefix + name] = new.get(name)
    return delta

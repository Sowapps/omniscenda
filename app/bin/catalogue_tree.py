"""Import a reviewed delivery, verify the reference tree or build the application projection."""
import argparse
import base64
from copy import deepcopy
from functools import partial
import os
import posixpath
from pathlib import Path
import re
import runpy
import stat
import subprocess
import sys
import tempfile
import unicodedata


ROOT = Path(__file__).resolve().parents[2]
DELIVERY = runpy.run_path(str(Path(__file__).with_name("catalogue_delivery.py")))
require = DELIVERY["require"]
decode = DELIVERY["decode"]
read = DELIVERY["read_regular"]
MANIFEST = DELIVERY["MANIFEST"]
encode = partial(DELIVERY["encode"], sort_keys=False)
NAVIGATION = runpy.run_path(str(Path(__file__).with_name("catalogue_navigation.py")))
render_navigation = NAVIGATION["render_navigation"]
DEFAULT_DEPTH = 4
GROUP = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*/[a-z0-9]+(?:-[a-z0-9]+)*")
PROJECT = "omniscenda.json"
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,149}")


def check_depth(depth):
    limit = DELIVERY["ID_DIGITS"] // 2
    require(type(depth) is int and 1 <= depth <= limit, f"Depth must be between 1 and {limit}.")
    return depth


def dossier(identity, depth):
    """The sole address rule for a partitioned subject. Names and groupings are display metadata."""
    match = DELIVERY["ARTICLE_ID"].fullmatch(identity)
    require(match, "Invalid subject ID.")
    return partitioned(identity, match[1], depth)


def partitioned(identity, suffix, depth):
    """Partition a validated stable identity independently of its display name."""
    require(re.fullmatch(r"[a-z]+-[0-9a-f]{24}", identity) and identity.endswith("-" + suffix), "Invalid identity.")
    return "/".join([*(suffix[n:n + 2] for n in range(0, 2 * check_depth(depth), 2)), identity])


def source_path(identity, alias, depth):
    return alias if depth is None else dossier(identity, depth)


def revision_path(prefix, revision):
    require(type(revision) is int and revision > 0, "Invalid historical revision.")
    return f"{prefix}revisions/{revision}/"


def folder(title, identity, taken):
    plain = unicodedata.normalize("NFKD", re.sub("[’‘–—]", "-", title.casefold()).replace("œ", "oe"))
    stem = re.sub("[^a-z0-9]+", "-", plain.encode("ascii", "ignore").decode())[:110].strip("-")
    stem = stem or identity
    if stem not in taken:
        return stem
    base = stem + "-" + identity
    candidate = base
    number = 1
    while candidate in taken:
        number += 1
        candidate = f"{base}-{number}"
    return candidate


def escape_body(text):
    return re.sub(r"(?m)^(?=\\*## )", lambda _: "\\", text)


def unescape_body(text):
    return re.sub(r"(?m)^\\(?=\\*## )", "", text)


def document(title, lead, sections):
    lead = escape_body(lead)
    return ("# " + title + "\n\n" + lead +
            "".join("\n\n## " + section["heading"] + "\n\n" + escape_body(section["text"])
                    for section in sections) + "\n").encode()


def project_files(raw):
    record = decode(raw)
    def text(value):
        return isinstance(value, str) and bool(value.strip())

    def pair(values):
        return isinstance(values, list) and len(values) == 2 and all(map(text, values))

    require(isinstance(record, dict) and record.keys() == {
        "id", "title", "lead", "type", "sections", "facts", "sources"}
        and record["id"] == "omniscenda" and text(record["title"])
        and pair(record["type"]) and pair(record["lead"]), "Invalid project metadata.")
    sources = record["sources"]
    require(isinstance(sources, dict) and sources and all(
        re.fullmatch(r"[a-z0-9-]+", key) and text(path)
        and re.fullmatch(r"README\.md|app/manual/[a-z0-9-]+\.md", path)
        for key, path in sources.items()), "Invalid project source.")
    seen = set()
    for field in ("facts", "sections"):
        require(isinstance(record[field], list) and record[field], "Invalid project collection.")
        for row in record[field]:
            require(isinstance(row, dict) and isinstance(row.get("refs"), list) and row["refs"]
                    and all(text(ref) and ref in sources for ref in row["refs"]),
                    "Invalid project reference.")
            if field == "facts":
                require(row.keys() == {"id", "label", "value", "refs"} and text(row["id"])
                        and row["id"] not in seen and pair(row["label"]) and text(row["value"]),
                        "Invalid project fact.")
                seen.add(row["id"])
            else:
                require(row.keys() == {"heading", "text", "refs"} and pair(row["heading"])
                        and pair(row["text"]), "Invalid project section.")
    result = {"omniscenda/metadata.json": raw}
    for i, name in enumerate(("README.md", "README.en.md")):
        result["omniscenda/" + name] = document(record["title"], record["lead"][i], [
            {key: item[key][i] for key in ("heading", "text")} for item in record["sections"]])
    return result


def split_article(article):
    data = deepcopy(article)
    title, lead = data.pop("title"), data.pop("lead")
    content = document(title, lead, data["sections"])
    for item in data["sections"]:
        del item["heading"], item["text"]
    return {"README.md": content, "sources.json": encode(data.pop("sources")),
            "relations.json": encode(data.pop("relations")), "metadata.json": encode(data)}


def join_article(files, prefix):
    data = decode(files[prefix + "metadata.json"])
    require("title" not in data and "lead" not in data, "Duplicated article text.")
    body = files[prefix + "README.md"].decode()
    require(body.startswith("# ") and body.endswith("\n"), "Invalid Markdown title or terminator.")
    chunks = body[2:-1].split("\n\n## ")
    data["title"], data["lead"] = chunks[0].split("\n\n", 1)
    data["lead"] = unescape_body(data["lead"])
    require(len(chunks) == len(data["sections"]) + 1, "Section count mismatch.")
    for item, text in zip(data["sections"], chunks[1:]):
        item["heading"], item["text"] = text.split("\n\n", 1)
        item["text"] = unescape_body(item["text"])
    for field in ("sources", "relations"):
        data[field] = decode(files[prefix + field + ".json"])
    return decode(DELIVERY["encode"](data))


def legacy_index(index, entries):
    lines = ["# Knowledge catalogue", "",
             "Browse the approved French articles below. The [project article](omniscenda/README.md) "
             "is also available [in English](omniscenda/README.en.md).", "",
             "Each subject has stable metadata, cited sources, typed relations and version history. "
             "Earlier editions are under the subject’s revisions directory when present. "
             "Use the [build and review guide](../tools/dev/knowledge.md) before updating the catalogue.", "",
             "| Article | Revision | Sources | Relations |", "|---|---:|---:|---:|"]
    for folder_name, identity, _, _ in sorted(index):
        article = entries[identity][1]["article"]
        link = re.sub(r"([\\|\[\]<>])", r"\\\1", article["title"])
        lines.append(f"| [{link}]({folder_name}/README.md) | {article['revision']} | "
                     f"{len(article['sources'])} | {len(article['relations'])} |")
    return ("\n".join(lines) + "\n").encode()


def subject_paths(entries, names, depth):
    reserved = {names[key] for key in entries if key in names}
    used = {"omniscenda"}
    paths = {"omniscenda": "omniscenda"}
    index = []
    for identity, (filename, record) in sorted(entries.items()):
        alias = names.get(identity) or folder(record["article"]["title"], identity, used | reserved)
        require(NAME.fullmatch(alias) and alias not in used, "Duplicate or unsafe folder.")
        used.add(alias)
        paths[identity] = source_path(identity, alias, depth)
        index.append([alias, identity, filename, list(record)])
    return paths, sorted(index)


def subject_files(prefix, record, legacy, *, previous=None):
    files = {prefix + "history.json": encode(record["history"])}
    retained = {article["revision"]: article for article in previous["versions"]} if previous else {}
    for article in [*record["versions"], record["article"]]:
        archived = article is not record["article"]
        if archived and retained.get(article["revision"]) is article:
            continue
        path = revision_path(prefix, article["revision"]) if archived else prefix
        parts = split_article(article) if legacy else {"record.json": encode(article)}
        for rel, data in parts.items():
            files[path + rel] = data
    return files


def check_groups(groups, identities):
    require(isinstance(groups, dict) and groups.keys() == set(identities)
            and all(isinstance(name, str) and len(name) <= 150 and GROUP.fullmatch(name)
                    for name in groups.values()), "Expected a domain/topic for each subject.")


def reference_index(index, depth, groups):
    if depth is None:
        return encode({"format": 1, "entries": index})
    return encode({"format": 2, "depth": depth, "entries": index, "groups": dict(sorted(groups.items()))})


def render(entries, raw_project, names=None, *, depth=None, groups=None, assets=None, contribution_link=True):
    """Expand a delivery. A missing depth requests the original reversible split format."""
    legacy = depth is None
    files = project_files(raw_project)
    paths, index = subject_paths(entries, names or {}, depth)
    for identity, (_, row) in entries.items():
        prefix = paths[identity] + "/"
        files.update(subject_files(prefix, row, legacy))
    if legacy:
        require(not assets and groups is None, "Legacy output cannot retain groups or attachments.")
        files["README.md"] = legacy_index(index, entries)
    else:
        check_groups(groups, entries)
        files.update(render_navigation(entries, paths, groups, document, revision_path, contribution_link))
        for identity, attachments in (assets or {}).items():
            require(identity in entries, "An attachment would lose its owner.")
            for name, data in attachments.items():
                files[paths[identity] + "/assets/" + name] = data
    files["index.json"] = reference_index(index, depth, groups)
    return files


def read_assets(files, prefix):
    """Only listed, checksum-bound repository attachments travel with their subject."""
    root = prefix + "assets/"
    manifest = root + "index.json"
    if manifest not in files:
        return {}
    raw = files[manifest]
    inventory = decode(raw)
    require(isinstance(inventory, dict) and inventory and encode(inventory) == raw,
            "Invalid attachment inventory.")
    parts = {"index.json": raw}
    for name, digest in inventory.items():
        require(re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,127}", name) and name != "index.json",
                "Invalid attachment name.")
        data = files[root + name]
        require(DELIVERY["sha"](data) == digest, "Attachment checksum mismatch.")
        parts[name] = data
    return parts


def read_subject(files, prefix, order, legacy):
    def article(path):
        return join_article(files, path) if legacy else decode(files[path + "record.json"])

    events = decode(files[prefix + "history.json"])
    previous = [article(revision_path(prefix, e["revision"])) for e in events[:-1]]
    parts = dict(article=article(prefix), versions=previous, history=events)
    return {key: parts[key] for key in order}


def reference(files):
    """Validate all inputs and derived files once before changing formats or publishing."""
    index = decode(files["index.json"])
    version = index["format"]
    require(type(version) is int and version in (1, 2), "Unsupported reference format.")
    legacy = version == 1
    depth = None if legacy else check_depth(index["depth"])
    groups = None if legacy else index["groups"]
    entries, filenames, names, assets = {}, set(), {}, {}
    for name, identity, filename, order in index["entries"]:
        require(NAME.fullmatch(name) and DELIVERY["ARTICLE_ID"].fullmatch(identity)
                and DELIVERY["FILENAME"].fullmatch(filename), "Invalid address or file name.")
        require(identity not in entries and filename not in filenames, "Duplicate identity or file.")
        require(sorted(order) == ["article", "history", "versions"], "Invalid record order.")
        prefix = source_path(identity, name, depth) + "/"
        row = read_subject(files, prefix, order, legacy)
        DELIVERY["entry_revisions"](row, identity)
        entries[identity] = filename, row
        filenames.add(filename)
        names[identity] = name
        if not legacy and (items := read_assets(files, prefix)):
            assets[identity] = items
    require(entries, "No reference articles.")
    DELIVERY["check_targets"]([row["article"] for _, row in entries.values()])
    raw = files["omniscenda/metadata.json"]
    compare(render(entries, raw, names, depth=depth, groups=groups, assets=assets), files)
    return entries, raw, names, depth, groups, assets


def catalogue_files(files, manifest, project):
    return {**{"knowledges/" + name: raw for name, raw in files.items()}, MANIFEST: manifest, PROJECT: project}


def projection(entries, raw_project):
    outputs = {filename: encode(row) for filename, row in entries.values()}
    return catalogue_files(outputs, DELIVERY["inventory"](outputs), raw_project)


def compile_tree(files):
    entries, raw, *_ = reference(files)
    return projection(entries, raw)


def scan(path):
    require(stat.S_ISDIR(path.lstat().st_mode), "Expected a real directory.")
    result = {}
    for item in sorted(path.iterdir()):
        if stat.S_ISDIR(item.lstat().st_mode):
            result.update({item.name + "/" + k: v for k, v in scan(item).items()})
        else:
            result[item.name] = read(item)
    return result


def read_catalogue(path):
    manifest, files, entries = DELIVERY["load_inventory"](path)
    return catalogue_files(files, manifest, read(path / PROJECT)), entries


def catalogue(path):
    return read_catalogue(path)[0]


def reading_documents(path, row):
    if row is None:
        return [(path + "/README.md", 1, "fr"), (path + "/README.en.md", 1, "en")]
    return [(path + "/README.md", row["article"]["revision"], row["article"]["lang"]),
            *((revision_path(path + "/", old["revision"]) + "README.md", old["revision"], old["lang"])
              for old in row["versions"])]


def reading_addresses(entries, paths):
    addresses = {"README.md": ["catalogue"]}
    for identity, path in paths.items():
        addresses[path + "/README.md"] = ["article", identity]
        if identity == "omniscenda":
            continue
        addresses[path + "/history.json"] = ["history", identity]
        addresses[path + "/record.json"] = ["technical", identity]
        for article in entries[identity][1]["versions"]:
            revision = article["revision"]
            archive = revision_path(path + "/", revision) + "README.md"
            addresses[archive] = ["revision", identity, revision]
    return addresses


def reading_metadata(path, source, lang, addresses):
    require(lang in ("fr", "en"), "Unsupported Markdown language.")
    links = {}
    for link in re.findall(r"(?<!\\)\]\(([^)]+)\)", source.decode()):
        target = posixpath.normpath(posixpath.join(posixpath.dirname(path), link))
        if target in addresses:
            links[link] = addresses[target]
    return {"sha256": DELIVERY["sha"](source), "links": links}


def reading_indexes(manifest):
    """Bound each Markdown metadata change to deterministic delivery parts."""
    parts = {digit: {} for digit in "0123456789abcdef"}
    for identity, item in manifest.items():
        parts[identity[-1]][identity] = item
    blobs = {f"index-{digit}.json": encode(part) for digit, part in parts.items()}
    directory = {name: DELIVERY["sha"](data) for name, data in blobs.items()}
    blobs["index.json"] = encode({"format": 2, "parts": directory})
    return {"markdown/" + name: raw for name, raw in blobs.items()}


def reading_index(installed):
    directory = decode(installed["markdown/index.json"])
    require(directory.get("format") == 2 and isinstance(directory.get("parts"), dict)
            and set(directory["parts"]) == {f"index-{d}.json" for d in "0123456789abcdef"},
            "Unsupported Markdown inventory")
    items = {}
    for filename, digest in directory["parts"].items():
        raw = installed["markdown/" + filename]
        require(DELIVERY["sha"](raw) == digest, "Changed Markdown index part")
        part = decode(raw)
        require(all(filename == f"index-{key[-1]}.json" for key in part), "Misplaced reading")
        items.update(part)
    return items


def illustration_files(entries, assets, digests):
    """Issue only the reviewed pair for the exact installed article."""
    payloads = {}
    for identity, files in assets.items():
        if "diagram.json" not in files:
            continue
        placement = decode(files["diagram.json"])
        require(isinstance(placement, dict) and set(placement) ==
                {"id", "revision", "digest", "asset", "alt", "caption", "file"}
                and encode(placement) == files["diagram.json"] and placement["id"] == identity
                and type(placement["revision"]) is int and placement["revision"] > 0, "Invalid diagram placement.")
        file = placement["file"]
        image = files.get("diagram.png", b"")
        require(isinstance(file, dict) and "bytes" not in file and 0 < len(image) <= 16 * 1024 * 1024,
                "Invalid diagram file.")
        name, row = entries[identity]
        if placement["revision"] != row["article"]["revision"]:
            continue
        require(placement["digest"] == digests[name], "Stale diagram binding.")
        file["bytes"] = base64.b64encode(image).decode("ascii")
        raw = encode(placement)
        command = (r'require $argv[1]; try { $item = json_decode(stream_get_contents(STDIN), true, 9, JSON_THROW_ON_ERROR);'
                   r'$valid = App\PrivateV1\PageComposition::validBundledIllustration($item); } catch (Throwable) { $valid = false; }'
                   r'exit($valid ? 0 : 1);')
        result = subprocess.run(["php", "-r", command, ROOT / "app/src/PrivateV1/PageComposition.php"],
                                input=raw, timeout=30)
        if result.returncode not in (0, 1):
            raise subprocess.CalledProcessError(result.returncode, "php")  # Cut by the host, it judged nothing.
        require(result.returncode == 0, "Invalid diagram file or placement.")
        payloads[identity + ".json"] = raw
    if not payloads:
        return {}
    result = {"illustrations/" + name: raw for name, raw in payloads.items()}
    result["illustrations.sha256"] = DELIVERY["inventory"](payloads)
    return result


def is_illustration(name):
    return name == "illustrations.sha256" or name.startswith("illustrations/")


def package_verified(files, entries, project, names, depth, assets):
    """Package a reference tree that has already passed reference()."""
    installed = projection(entries, project)
    if depth is None:
        return installed
    paths, _ = subject_paths(entries, names, depth)
    addresses = reading_addresses(entries, paths)
    manifest = {}
    for identity, path in paths.items():
        if identity == "omniscenda":
            key, row = PROJECT, None
        else:
            filename, row = entries[identity]
            key = "knowledges/" + filename
        documents = {}
        for page, revision, lang in reading_documents(path, row):
            source = files[page]
            installed[f"markdown/{identity}.{revision}.{lang}.md"] = source
            documents.setdefault(str(revision), {})[lang] = reading_metadata(page, source, lang, addresses)
        manifest[identity] = {"digest": DELIVERY["sha"](installed[key]), "documents": documents}
    installed.update(reading_indexes(manifest))
    digests = {name: manifest[key]["digest"] for key, (name, _) in entries.items()}
    installed.update(illustration_files(entries, assets, digests))
    return installed


def application_files(files):
    """Package verified Markdown bytes. Local destinations use identities, never file paths at runtime."""
    entries, project, names, depth, _, assets = reference(files)
    return package_verified(files, entries, project, names, depth, assets)


def optional_directory(path, name):
    directory = path / name
    if not directory.exists() and not directory.is_symlink():
        return {}
    return {name + "/" + key: data for key, data in scan(directory).items()}


def installed_illustrations(path):
    files = optional_directory(path, "illustrations")
    inventory = path / "illustrations.sha256"
    if inventory.exists() or inventory.is_symlink():
        files[inventory.name] = read(inventory)
    return files


def installed_files(path):
    return catalogue(path) | optional_directory(path, "markdown") | installed_illustrations(path)


def staged():
    """Read the actual index including deletions, independently of unstaged edits."""
    def git(*args, data=None):
        return subprocess.check_output(["git", "--no-replace-objects", *args], cwd=ROOT, input=data)
    paths = {}
    for item in git("ls-files", "--stage", "-z", "--", "knowledges/", "app/catalogue/knowledges/", "app/catalogue/markdown/",
                    "app/catalogue/illustrations/", "app/catalogue/illustrations.sha256",
                    "app/catalogue/" + MANIFEST, "app/catalogue/" + PROJECT).split(b"\0"):
        if not item:
            continue
        meta, name = item.split(b"\t", 1)
        mode, digest, stage = meta.split()
        require(mode == b"100644" and stage == b"0", "Invalid staged entry.")
        paths[name.decode()] = digest
    raw = git("cat-file", "--batch", data=b"".join(v + b"\n" for v in paths.values()))
    source, installed = {}, {}
    offset = 0
    for name, digest in paths.items():
        end = raw.index(b"\n", offset)
        actual, kind, size = raw[offset:end].split()
        require(actual == digest and kind == b"blob", "Missing staged blob.")
        offset = end + 1 + int(size)
        dest, prefix = (source, "knowledges/") if name.startswith("knowledges/") else (installed, "app/catalogue/")
        dest[name.removeprefix(prefix)] = raw[end + 1:offset]
        offset += 1
    return source, installed


def compare(expected, actual):
    changed = sorted(k for k in expected.keys() | actual.keys() if expected.get(k) != actual.get(k))
    require(not changed, "Projection differs at " + ", ".join(changed[:3]))


def write_once(path, files):
    """Resume a partial new output without overwriting a divergent file."""
    path.mkdir(exist_ok=True)
    found = scan(path)
    require(all(files.get(k) == v for k, v in found.items()), "Conflicting output.")
    for name, data in sorted(files.items(), key=lambda item: item[0] in ("index.json", MANIFEST)):
        if name in found:
            continue
        dest = path / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent) as tmp:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
            try:
                os.link(tmp.name, dest)
            except FileExistsError:
                require(read(dest) == data, "Output changed concurrently.")
    compare(files, scan(path))


def check_reimport(before, after, omissions=None):
    """Do not transfer a reserved filename or rewrite a retained revision during expansion."""
    missing = {}
    owners = {name: key for key, (name, _) in before.items()}
    for key, (name, row) in after.items():
        require(owners.get(name, key) == key, "Repository filename changed owner.")
        if key in before:
            previous_name, old = before[key]
            require(name == previous_name, "Repository identity changed filename.")
            if old is not row and DELIVERY["encode"](old) != DELIVERY["encode"](row):
                revisions = DELIVERY["entry_revisions"]
                omitted = DELIVERY["check_revision_advance"](revisions(old, key), revisions(row, key))
                if omitted:
                    missing[key] = omitted
    declared = {} if omissions is None else omissions
    require(DELIVERY["encode"](missing) == DELIVERY["encode"](declared),
            "Revision omissions differ from review. Check delivery records before expanding.")


def convert(args):
    expanding = args.action == "expand"
    if args.fresh:
        names, groups, assets, depth, entries = {}, {}, {}, None, {}
    else:
        entries, project, names, depth, groups, assets = reference(scan(args.source))
    if expanding:
        expected, candidate = read_catalogue(args.catalogue)
        check_reimport(entries, candidate, decode(read(args.omissions)) if args.omissions else None)
        entries = candidate
        project = expected[PROJECT]
    else:
        expected = projection(entries, project)
    if args.legacy:
        groups, depth = None, None
    else:
        depth = args.depth if args.depth is not None else depth or DEFAULT_DEPTH
        if args.groups:
            groups = decode(read(args.groups))
        else:
            groups = {identity: (groups or {}).get(identity, "catalogue/non-classe") for identity in entries}
    files = render(entries, project, names, depth=depth, groups=groups, assets=assets)
    built = compile_tree(files)
    compare(built, expected)
    if expanding:
        digests = {name: DELIVERY["sha"](built["knowledges/" + name]) for name, _ in entries.values()}
        compare(illustration_files(entries, assets, digests), installed_illustrations(args.catalogue))
    write_once(args.output, files)
    return built


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "expand", "build", "migrate"))
    parser.add_argument("--staged", action="store_true")
    parser.add_argument("--source", type=Path, default=ROOT / "knowledges")
    parser.add_argument("--catalogue", type=Path, default=ROOT / "app/catalogue")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--omissions", type=Path, help="Exact reviewed ID to omitted revision list for expansion")
    parser.add_argument("--fresh", action="store_true", help="Expand without a source tree or prior aliases")
    parser.add_argument("--depth", type=int, help="Number of two-digit ID partitions")
    parser.add_argument("--groups", type=Path, help="Complete reviewed ID to domain/topic mapping")
    parser.add_argument("--legacy", action="store_true", help="Produce a separate original-format copy")
    args = parser.parse_args()
    conversion = args.action in ("expand", "migrate")
    if args.omissions and (args.action != "expand" or args.fresh):
        parser.error("Revision comparison requires expand with a prior source")
    if args.fresh and args.action != "expand":
        parser.error("Only expand accepts --fresh")
    if args.legacy and (args.depth is not None or args.groups):
        parser.error("Legacy output has no depth or topic groups")
    if not conversion and (args.depth is not None or args.groups or args.legacy):
        parser.error("Format options require expand or migrate")
    if args.staged and args.action != "check":
        parser.error("Staging is read only")
    if (args.action == "check") != (args.output is None):
        parser.error("Specify --output for expand, migrate or build only")
    try:
        if args.output and any(args.output.resolve().is_relative_to(base.resolve())
                               or base.resolve().is_relative_to(args.output.resolve())
                               for base in (args.catalogue, args.source)):
            raise ValueError("Choose a separate output directory.")
        if conversion:
            built = convert(args)
        elif args.action == "build":
            built = application_files(scan(args.source))
            write_once(args.output, built)
        else:
            source, installed = staged() if args.staged else (scan(args.source), installed_files(args.catalogue))
            built = application_files(source)
            compare(built, installed)
        count = sum(name.startswith("knowledges/") for name in built)
        print(f"Verified {count} approved subjects, their histories and the bilingual project article.")
    except (OSError, KeyError, TypeError, IndexError, ValueError, AttributeError, subprocess.SubprocessError) as e:
        sys.exit(f"Knowledge check failed: {e}")


if __name__ == "__main__":
    main()

"""Import a reviewed delivery, verify the reference tree or build the application projection."""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import re
import runpy
import stat
import subprocess
import sys
import tempfile
import unicodedata


ROOT = Path(__file__).resolve().parents[2]
DELIVERY = runpy.run_path(str(Path(__file__).with_name("catalogue-delivery.py")))
require = DELIVERY["require"]
decode = DELIVERY["decode"]
read = DELIVERY["read_regular"]
MANIFEST = "knowledges.sha256"
PROJECT = "omniscenda.json"
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,149}")


def encode(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()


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


def render(entries, raw_project, names=None):
    """Expand every revision. Folder names are display labels, never identities."""
    files = project_files(raw_project)
    names = names or {}
    reserved = {names[key] for key in entries if key in names}
    used = {"omniscenda"}
    index = []
    for identity, (filename, record) in sorted(entries.items()):
        article = record["article"]
        name = names.get(identity) or folder(article["title"], identity, used | reserved)
        require(NAME.fullmatch(name) and name not in used, "Duplicate or unsafe folder.")
        used.add(name)
        prefix = name + "/"
        index.append([name, identity, filename, list(record)])
        files[prefix + "history.json"] = encode(record["history"])
        for rev in [*record["versions"], article]:
            location = prefix if rev is article else prefix + "revisions/" + str(rev["revision"]) + "/"
            for rel, data in split_article(rev).items():
                files[location + rel] = data
    files["index.json"] = encode({"format": 1, "entries": sorted(index)})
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
    files["README.md"] = ("\n".join(lines) + "\n").encode()
    return files


def compile_tree(files):
    index = decode(files["index.json"])
    require(index["format"] == 1, "Unsupported reference format.")
    entries, outputs, names = {}, {}, {}
    for name, identity, filename, order in index["entries"]:
        require(NAME.fullmatch(name) and DELIVERY["ARTICLE_ID"].fullmatch(identity)
                and DELIVERY["FILENAME"].fullmatch(filename), "Invalid address or file name.")
        require(identity not in entries and filename not in outputs, "Duplicate identity or file.")
        require(sorted(order) == ["article", "history", "versions"], "Invalid record order.")
        prefix = name + "/"
        events = decode(files[prefix + "history.json"])
        previous = [join_article(files, prefix + "revisions/" + str(e["revision"]) + "/")
                    for e in events[:-1]]
        article = join_article(files, prefix)
        row = dict(article=article, versions=previous, history=events)
        row = {k: row[k] for k in order}
        DELIVERY["entry_revisions"](row, identity)
        entries[identity] = filename, row
        names[identity] = name
        outputs[filename] = encode(row)
    require(entries, "No reference articles.")
    for _, row in entries.values():
        article = row["article"]
        for relation in article["relations"]:
            require(relation["target"] in entries or relation["target"] == "omniscenda",
                    "Missing current relation target in " + article["id"])
    raw = files["omniscenda/metadata.json"]
    require(render(entries, raw, names) == files, "Unexpected file, missing part or inconsistent source.")
    return {**{"knowledges/" + k: v for k, v in outputs.items()},
            MANIFEST: DELIVERY["inventory"](outputs), PROJECT: raw}


def scan(path):
    require(stat.S_ISDIR(path.lstat().st_mode), "Expected a real directory.")
    result = {}
    for item in sorted(path.iterdir()):
        if stat.S_ISDIR(item.lstat().st_mode):
            result.update({item.name + "/" + k: v for k, v in scan(item).items()})
        else:
            result[item.name] = read(item)
    return result


def catalogue(path):
    require(stat.S_ISDIR(path.lstat().st_mode), "Invalid catalogue directory.")
    return {**{"knowledges/" + p: b for p, b in scan(path / "knowledges").items()},
            MANIFEST: read(path / MANIFEST), PROJECT: read(path / PROJECT)}


def staged():
    """Read the actual index including deletions, independently of unstaged edits."""
    def git(*args, data=None):
        return subprocess.check_output(["git", "--no-replace-objects", *args], cwd=ROOT, input=data)
    paths = {}
    for item in git("ls-files", "--stage", "-z", "--", "knowledges/", "app/catalogue/knowledges/",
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "expand", "build"))
    parser.add_argument("--staged", action="store_true")
    parser.add_argument("--source", type=Path, default=ROOT / "knowledges")
    parser.add_argument("--catalogue", type=Path, default=ROOT / "app/catalogue")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.staged and args.action != "check":
        parser.error("Staging is read only")
    if (args.action == "check") != (args.output is None):
        parser.error("Specify --output only for expand or build")
    try:
        if args.output and any(args.output.resolve().is_relative_to(base.resolve())
                               or base.resolve().is_relative_to(args.output.resolve())
                               for base in (args.catalogue, args.source)):
            raise ValueError("Choose a separate output directory.")
        if args.action == "expand":
            _, _, entries = DELIVERY["load_inventory"](args.catalogue)
            names = {}
            if (args.source / "index.json").exists():
                names = {i: n for n, i, _, _ in decode(read(args.source / "index.json"))["entries"]}
            source = render(entries, read(args.catalogue / PROJECT), names)
            built = compile_tree(source)
            compare(built, catalogue(args.catalogue))
            write_once(args.output, source)
        elif args.action == "build":
            built = compile_tree(scan(args.source))
            write_once(args.output, built)
        else:
            source, installed = staged() if args.staged else (scan(args.source), catalogue(args.catalogue))
            built = compile_tree(source)
            compare(built, installed)
        print(f"Verified {len(built) - 2} approved subjects, their histories and the bilingual project article.")
    except (OSError, KeyError, TypeError, IndexError, ValueError, AttributeError, subprocess.SubprocessError) as e:
        sys.exit(f"Knowledge check failed: {e}")


if __name__ == "__main__":
    main()

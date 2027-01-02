"""Exchange knowledges between instances through a branch that holds no code.

python3 -IB bin/knowledge_exchange.py start|receive|send|build|status [--home INSTANCE]
The code folder is never written. Everything lives in the knowledge folder, beside the private instance.
"""
import argparse
from contextlib import closing, contextmanager
import ctypes
import fcntl
from functools import cache
import hashlib
from itertools import chain
import json
import os
from pathlib import Path
import posixpath
import re
import shutil
import sqlite3
import subprocess as sp
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalogue_tree as tree  # noqa: E402
import knowledge_destinations as destinations  # noqa: E402
import knowledge_naming  # noqa: E402
from v1_layout import faithful, texts, digest as layout_digest  # noqa: E402
from knowledge_edition import (compact, compose, content, described, digests_of, Dossier, few, folded, Light, read_by, readable, Reading,  # noqa: E402
                               named, REGISTRY, SIDE, sha, Shelf, stored, written_by)
from v1_core import Problem  # noqa: E402
from catalogue_navigation import _plain as written  # noqa: E402
from v1_links import browsed, joined, kept, verified  # noqa: E402

FORMAT = 1       # Highest format of a knowledge that this application reads.
BUILD = 1        # Change it when the same knowledges must give other files.
BRANCH = "knowledges"
LOCAL, REMOTE = f"refs/heads/{BRANCH}", f"refs/remotes/origin/{BRANCH}"
RELEASE = Path(__file__).resolve().parents[1] / "catalogue"
ORIGINS = ("forge", "production")
# A knowledge, a page to browse, or the place kept for later formats. Any addition goes on there, except a source or a program.
PATH = re.compile(r"(?!(?i:.*\.(?:php\d?|phtml|phar|py[cw]?|[cm]?js|ts|sh|bash|pl|rb|html?|css|sql|twig|ya?ml|exe|dll|so|jar|wasm|htaccess|c|h|cc|cpp|hpp|cs|java|kt|go|rs|swift|lua|ps1|bat|cmd|vbs|[jt]sx|vue|scala|sass|scss|ini|service)$))"
                  r"knowledges/(?:README\.md|navigation/(?:[a-z0-9-]+/)*[A-Za-z0-9-]+\.md|omniscenda/README(?:\.[a-z]{2})?\.md|"
                  r"(?:extensions|(?:[0-9a-f]{2}/){1,12}article-[0-9a-f]{24})/(?:[A-Za-z0-9][A-Za-z0-9._-]*/)*[A-Za-z0-9][A-Za-z0-9._-]*)")
DOSSIER = re.compile(r"knowledges/(?:[0-9a-f]{2}/){1,12}(article-[0-9a-f]{24})/(.+)")
EDITION = re.compile(r"[0-9a-f]{24}")
KNOWN = re.compile(r"(?:record|history|layout|links|exchange)\.json|revisions/[0-9]+/record\.json|assets/index\.json")
PAGE = re.compile(r"README\.md|navigation/.+\.md|omniscenda/README(?:\.en)?\.md|(?:[0-9a-f]{2}/)+article-[0-9a-f]{24}/(?:revisions/[0-9]+/)?README\.md"
                  r"|extensions/subjects/(?:[0-9a-f]{2}/){1,12}subject-[0-9a-f]{24}/README\.md")
NETWORK = 120    # Seconds for one exchange with the remote repository.
KEPT = 3600      # Seconds a former edition stays, for the visits that began on it.
TOGETHER = 32    # Knowledges of the branch read at the same time.
SENDING, WAITING = 10, 1800  # Knowledges, or seconds, after which waiting knowledges leave without being asked.


class Refused(Exception):
    """A reason to change nothing."""


class Later(Refused):
    """Nothing is wrong, the same request works a little later."""


class Newer(Refused):
    """This knowledge needs a later application."""


def need(condition, reason):
    if not condition:
        raise Refused(reason)


def write(path, data):
    """Replace one file in a single operation, after its bytes reached the disk."""
    pending = path.with_name(f".{path.name}.pending")
    with open(pending, "wb") as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())
    os.replace(pending, path)


def settle(folder):
    """Put a new edition on its disk before it is shown. Only its own file system is asked, never the whole host."""
    handle = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        if ctypes.CDLL(None, use_errno=True).syncfs(handle):
            raise OSError(ctypes.get_errno(), "the new edition did not reach the disk")
    finally:
        os.close(handle)


def plain(title):
    return " ".join(title.replace("’", "'").casefold().split())


def pack(identity, entry, *, group, alias, filename, origin, assets=None, layout=None, mark=None, extra=None, links=None):
    """Files of a knowledge, relative to its folder. Unknown fields and files of an earlier edition go on with it."""
    need(origin in ORIGINS, "unknown origin")
    files = tree.subject_files("", entry, False)
    files |= {"assets/" + name: raw for name, raw in (assets or {}).items()}
    if layout is not None:
        files["layout.json"] = layout
    if links:
        files["links.json"] = tree.encode(kept(entry["article"], links))
    meta = dict(extra or {}, format=FORMAT, origin=origin, revision=entry["article"]["revision"], group=group, alias=alias,
                filename=filename, order=list(entry), status="to-complete" if mark else "published",
                files={name: tree.DELIVERY["sha"](raw) for name, raw in sorted(files.items())})
    meta.pop("reason", None)
    if mark:
        meta["reason"] = mark
    files["exchange.json"] = tree.encode(meta)
    return unpack(identity, files)


def withdraw(dossier):
    """A withdrawal travels as a statement. An absence never means one."""
    meta = {key: value for key, value in dossier.meta.items() if key not in ("files", "reason", "naming")}
    if not dossier.withdrawn:
        meta["accepted"] = seals(dossier)
    meta = dict(meta, status="withdrawn", files={})
    if "navigation" in meta:
        meta["navigation"] = {k: v for k, v in meta["navigation"].items() if k == "binding"}
    return Dossier(dossier.identity, meta, files={"exchange.json": tree.encode(meta)})


def unpack(identity, files):
    """Check one knowledge alone, so that a fault never reaches another one."""
    try:
        meta = tree.decode(files["exchange.json"])
        need(isinstance(meta, dict) and type(meta.get("format")) is int and meta["format"] > 0, "no usable format")
        if meta["format"] > FORMAT:
            raise Newer(f"format {meta['format']} needs a later application")
        need(meta.get("origin") in ORIGINS and type(meta.get("revision")) is int and meta["revision"] > 0, "invalid origin or revision")
        need(meta.get("status") in ("published", "to-complete", "withdrawn"), "unknown status")
        need("clinical" not in meta or type(meta["clinical"]) is bool, "invalid clinical level")
        need("meaning" not in meta or isinstance(meta["meaning"], str) and 0 < len(meta["meaning"]) <= 300, "invalid meaning")
        if meta["status"] == "withdrawn":
            need("naming" not in meta, "withdrawn naming evidence")
            nav = meta.get("navigation", {})
            need(isinstance(nav, dict) and nav.keys() <= {"binding"} and (
                "binding" not in nav or destinations.ID.fullmatch(nav["binding"])), "invalid withdrawal")
            need(isinstance(meta.get("accepted"), dict) and str(meta["revision"]) in meta["accepted"], "a withdrawal without the proof of what was accepted")
            return Dossier(identity, meta, files={"exchange.json": files["exchange.json"]})
        need(isinstance(meta["files"], dict) and all(tree.DELIVERY["sha"](files[name]) == digest for name, digest in meta["files"].items()),
             "a file is missing or was changed")
        need({"record.json", "history.json"} <= meta["files"].keys(), "no record or history")
        listed = {name: files[name] for name in meta["files"]}
        tree.check_groups({identity: meta["group"]}, {identity})
        need(tree.NAME.fullmatch(meta["alias"])
             and tree.DELIVERY["FILENAME"].fullmatch(meta["filename"]) and sorted(meta["order"]) == ["article", "history", "versions"],
             "invalid place or address")
        entry = tree.read_subject(listed, "", meta["order"], False)
        tree.DELIVERY["entry_revisions"](entry, identity)
        need(entry["article"]["revision"] == meta["revision"], "the revision differs from its record")
        layout = listed.get("layout.json")
        if layout is not None:
            breaks = json.loads(layout).get("texts")
            need(isinstance(breaks, dict), "invalid layout")
            if breaks:
                try:
                    for text in texts(entry["article"]):
                        stamp = layout_digest(text.strip())
                        if stamp in breaks:
                            need(isinstance(breaks[stamp], list), "invalid layout")
                            faithful(text.strip(), breaks[stamp])
                except Problem as error:
                    raise Refused("invalid layout positions") from error
        if "navigation" in meta:
            destinations.validate(meta["navigation"], entry["article"])
        if "naming" in meta:
            knowledge_naming.validate(meta["naming"], entry["article"])
        if "links.json" in listed:
            try:
                verified(identity, entry["article"], json.loads(listed["links.json"]))
            except Problem as error:
                raise Refused(f"invalid links: {error}") from None
        assets = tree.read_assets(listed, "")
        tree.illustration_files({identity: (meta["filename"], entry)}, {identity: assets}, {meta["filename"]: tree.DELIVERY["sha"](tree.encode(entry))})
        return Dossier(identity, meta, entry, assets, layout, listed | {"exchange.json": files["exchange.json"]})
    except Refused:
        raise
    except sp.SubprocessError as error:
        raise Later(f"the check of a knowledge was cut ({type(error).__name__})") from None
    except (KeyError, TypeError, ValueError, AttributeError, IndexError, RecursionError) as error:
        raise Refused(f"invalid knowledge ({type(error).__name__}: {str(error)[:120]})") from None


def reciprocal(one, other):
    """Each title is one of the names of the other knowledge, and one of them is written in several words: one subject written twice.

    Two short names prove nothing: « AI » and « IA » both name two different subjects. Then both texts stay readable.
    """
    def names(d):
        return {plain(name) for name in [d.title, *d.links.get("names", {}).get("forms", [])]}
    return max(len(re.findall(r"\w{2,}", d.title)) for d in (one, other)) > 1 and plain(one.title) in names(other) and plain(other.title) in names(one)


def same(one, other):
    return one.stamp == other.stamp


def linked(dossier, links):
    """The same knowledge with other links. Its text, its revision and its marks stay."""
    files = {name: raw for name, raw in dossier.files.items() if name not in ("exchange.json", "links.json")}
    links = kept(dossier.entry["article"], links)
    if any(links.values()):
        files["links.json"] = tree.encode(links)
    meta = dict(dossier.meta, files={name: tree.DELIVERY["sha"](raw) for name, raw in sorted(files.items())})
    return unpack(dossier.identity, files | {"exchange.json": tree.encode(meta)})


def navigated(dossier, navigation):
    meta = dict(dossier.meta, navigation=navigation)
    return unpack(dossier.identity, dossier.files | {"exchange.json": tree.encode(meta)})


def together(one, other, say=lambda text: None):
    """Two copies of one edition, whose links were found on two sides. Nothing else may differ between them."""
    if one.withdrawn or other.withdrawn or one.entry != other.entry:
        return one
    result = linked(one, joined(one.links, other.links)) if one.links != other.links else one
    if "naming" in other.meta:
        if one.meta.get("naming", other.meta["naming"]) != other.meta["naming"]:
            say(f"Different navigation terms for {one.identity}. Kept the published branch decision.")
        if "naming" not in result.meta:
            meta = dict(result.meta, naming=other.meta["naming"])
            result = unpack(one.identity, result.files | {"exchange.json": tree.encode(meta)})
    before = one.meta.get("navigation", {})
    nav = destinations.merged(before, other.meta.get("navigation", {}))
    return navigated(result, nav) if nav != before else result


def unchanged(one, other):
    """The same edition for a reader who corrects it. Its links and its layout can move meanwhile."""
    return one.entry == other.entry and one.assets == other.assets and all(one.meta.get(field) == other.meta.get(field) for field in ("status", "reason", "group"))


def carried(former, dossier):
    """Fields and files that this application does not know stay with their knowledge through a correction."""
    binding = former.meta.get("navigation", {}).get("binding")
    if binding and dossier.withdrawn:
        dest = dossier.meta.get("navigation", {})
        destinations.check(dest.get("binding", binding) == binding, "Conflicting withdrawal identity")
        return navigated(dossier, {"binding": binding}) if not dest else dossier
    if former.withdrawn or dossier.withdrawn:
        return dossier
    if former.links and former.title == dossier.title:
        # The links of the texts that did not change stay, and so do the names of the title.
        dossier = linked(dossier, joined(dossier.links, kept(dossier.entry["article"], former.links)))
    unknown = {name: raw for name, raw in former.files.items()
               if not KNOWN.fullmatch(name) and name.removeprefix("assets/") not in former.assets and name not in dossier.files}
    fields = {key: value for key, value in former.meta.items() if key not in dossier.meta and key not in ("reason", "navigation")}
    if "naming" in fields and former.entry != dossier.entry:
        old, new = former.entry["article"], dossier.entry["article"]
        refs = old.get("leadRefs", [])
        try:
            knowledge_naming.validate(fields["naming"], new)
        except ValueError:
            fields.pop("naming")
        else:
            if new.get("leadRefs") != refs or old.get("sources") != new.get("sources"):
                fields.pop("naming")
    if former.meta.get("navigation"):
        retained = destinations.retained(former, dossier.entry["article"])
        if retained:
            fields["navigation"] = destinations.merged(retained, dossier.meta.get("navigation", {}))
    if not unknown and not fields:
        return dossier
    files = {name: raw for name, raw in dossier.files.items() if name != "exchange.json"} | unknown
    meta = dict(dossier.meta, **fields)
    meta["files"] = {name: tree.DELIVERY["sha"](raw) for name, raw in sorted(files.items())}
    return unpack(dossier.identity, files | {"exchange.json": tree.encode(meta)})


def seals(dossier):
    """A digest of each accepted revision. A withdrawal carries them."""
    if isinstance(dossier, Light):
        return dossier.row["seals"]
    if dossier.withdrawn:
        return dossier.meta.get("accepted", {})
    rows = tree.DELIVERY["entry_revisions"](dossier.entry, dossier.identity)
    return {str(number): tree.DELIVERY["sha"](tree.encode(list(row))) for number, row in rows.items()}


def continues(former, dossier):
    """Every accepted revision stays, word for word, in the edition that replaces it, through a withdrawal too."""
    if former.withdrawn and not seals(former):
        return False  # Nothing tells what was accepted, so nothing may replace it silently.
    new = seals(dossier)
    return all(new.get(number) == digest for number, digest in seals(former).items())


class Catalogue:
    """An installed catalogue folder, from the release or from an edition. Its registry lists what it holds, and a text is read when it is used."""

    def __init__(self, path, origin="forge", *, registry=None):
        self.path, self.origin = path, origin
        self._registry, self._named = registry, None
        self._entry, self._whole = few(self.read_entry), few(self.read_whole)
        tree.require(path.is_dir() and not path.is_symlink() and (path / "knowledges").is_dir(), "Expected a catalogue directory with a real knowledges directory.")
        self.listed = {name: digest for digest, name in (line.split("  ", 1) for line in tree.read(path / tree.MANIFEST).decode("ascii").splitlines())}
        self.withdrawn = {key: Dossier(key, meta, files={"exchange.json": tree.encode(meta)})
                          for key, meta in json.loads(self.optional("withdrawn.json") or b"{}").items()}

    # The registry

    @property
    def registry(self):
        """Read beside an edition, which is named by its content. Computed again when it is missing or older than this code."""
        if not self.registered():
            self._registry = self.described({}, ())
            self.keep(self._registry)
        return self._registry

    def registered(self):
        """Whether the registry stands ready. Without it a list of titles only reads the texts, and computes nothing."""
        if self._registry is None:
            place = self.place()
            found = stored(place) if place else {}
            if (found.get("registry"), found.get("folder")) == (REGISTRY, self.path.name):
                self._registry = found
        return self._registry is not None

    def place(self):
        return self.path.parent.parent / "registry" / f"{self.path.name}.json.z" if EDITION.fullmatch(self.path.name) and self.path.parent.name == "editions" else None

    def keep(self, registry):
        """A reader without the right to write there computes it again. Nothing else depends on it."""
        place = self.place()
        try:
            if place:
                place.parent.mkdir(mode=0o700, exist_ok=True)
                pending = place.with_name(f".{place.name}.{os.getpid()}")
                pending.write_bytes(folded(registry))
                os.replace(pending, place)
        except OSError:
            pass

    def described(self, known, changed, *, files=None, site=None):
        """One row for each knowledge, in order. A row already `known` serves again unless its knowledge changed."""
        side = {name: json.loads(self.optional(f"{name}.json") or b"{}") for name in ("to-complete", *SIDE)}
        used, rows, owners = {"omniscenda"}, {}, {row["meta"]["filename"]: key for key, row in known.items() if key not in changed}
        for name in self.listed:
            if name not in owners:
                key = self.decoded(name)["article"]["id"]
                tree.require(key not in owners.values(), "Invalid or duplicate repository identity.")
                owners[name] = key
        for name, key in sorted(owners.items(), key=lambda row: row[1]):
            if name not in self.listed:
                continue
            if key in known and key not in changed:
                rows[key] = known[key]
                used.add(rows[key]["meta"]["alias"])
                continue
            entry = self.decoded(name)
            tree.DELIVERY["entry_revisions"](entry, key)
            article, alias = entry["article"], name.removesuffix(".json")
            # The place of each one is at the head of its reading copy.
            copy = self.optional(f"markdown/{key}.{article['revision']}.{article['lang']}.md") or b""
            place = re.search(rb"\]\((?:\.\./)+navigation/([a-z0-9-]+/[a-z0-9-]+)\.md\)", copy[:2000])
            if alias == key or alias in used:
                alias = tree.folder(article["title"], key, used)
            used.add(alias)
            mark = side["to-complete"].get(key, {})
            rows[key] = described(self.packed(key, entry, group=place[1].decode() if place else "catalogue/non-classe", alias=alias, filename=name,
                                              mark=mark.get("reason") if mark.get("revision") == article["revision"] else None,
                                              extra={field: side[of][key] for of, field in SIDE.items() if key in side[of]}), seals)
        tree.require(rows and len(rows) == len(self.listed), "Repository inventory mismatch.")
        return dict(registry=REGISTRY, folder=self.path.name, by=written_by() if files is not None else "", site=site, files=digests_of(self.path) if files is None else files, rows=rows)

    def packed(self, key, entry, **fields):
        return pack(key, entry, origin="forge", assets=self.illustration(key), layout=self.optional(f"layouts/{key}.json"),
                    links=json.loads(self.optional(f"links/{key}.json") or b"{}"), **fields)

    # The texts

    def decoded(self, name):
        tree.require(tree.DELIVERY["FILENAME"].fullmatch(name), "Invalid repository filename.")
        raw = tree.read(self.path / "knowledges" / name)
        tree.require(sha(raw) == self.listed[name], "Repository inventory mismatch.")
        return tree.decode(raw)

    def read_entry(self, key):
        meta = self.registry["rows"][key]["meta"]
        entry = self.decoded(meta["filename"])
        return {name: entry[name] for name in meta["order"]}

    def read_whole(self, key):
        meta = self.registry["rows"][key]["meta"]
        dossier = self.packed(key, self._entry(key), group=meta["group"], alias=meta["alias"], filename=meta["filename"], mark=meta.get("reason"),
                              extra={name: meta[name] for name in SIDE.values() if name in meta})
        meta = dict(dossier.meta, origin=self.origin)
        return Dossier(key, meta, dossier.entry, dossier.assets, dossier.layout, dossier.files | {"exchange.json": tree.encode(meta)})

    @property
    def entries(self):
        """File name and text of each knowledge."""
        if self.registered():
            rows = self.registry["rows"]
            return Shelf(rows, lambda key: (rows[key]["meta"]["filename"], self._entry(key)))
        names = self.named()
        return Shelf(names, lambda key: (names[key], self.decoded(names[key])))

    def named(self):
        """The file of each knowledge."""
        if self._named is None:
            self._named = dict(sorted((self.decoded(name)["article"]["id"], name) for name in self.listed))
        return self._named

    def lights(self, *, verify=False):
        """What a list shows of the knowledges that readers can open, without their text."""
        if verify:
            directory = self.path / "knowledges"
            manifest = tree.read(self.path / tree.MANIFEST)
            need(not directory.is_symlink() and set(self.listed) == set(os.listdir(directory))
                 and manifest == tree.DELIVERY["inventory_from_digests"](self.listed), "incomplete catalogue")
            if self.place():
                files = self.registry["files"]
                need(sha(tree.DELIVERY["inventory_from_digests"](files))[:24] == self.path.name
                     and files.get(tree.MANIFEST) == sha(manifest), "edition inventory mismatch")
        if not verify and self.registered():
            for key, row in self.registry["rows"].items():
                if key not in self.withdrawn and row["readable"]:
                    yield dict(id=key, title=row["title"], lang=row["lang"], revision=row["meta"]["revision"])
            return
        found = {}
        for name in self.listed:
            article = self.decoded(name)["article"]
            if article["id"] not in self.withdrawn and readable(article):
                need(article["id"] not in found, "duplicate knowledge in catalogue")
                found[article["id"]] = dict(id=article["id"], title=article["title"], lang=article["lang"], revision=article["revision"])
                if verify:
                    found[article["id"]]["sha256"] = self.listed[name]
        yield from (found[key] for key in sorted(found))

    def dossiers(self, index=None, *, only=None):
        """Read it back as knowledges.

        The forge gives the index of its reference once, to start the branch with the exact addresses.
        """
        rows, exact = self.registry["rows"], {key: (alias, order) for alias, key, _, order in (index or {}).get("entries", [])}
        if exact:
            used = {"omniscenda"}
            for key, row in rows.items():
                alias, order = exact.get(key) or (row["meta"]["alias"], row["meta"]["order"])
                alias = alias if key in exact or alias not in used else tree.folder(row["title"], key, used)
                used.add(alias)
                row["meta"] = dict(row["meta"], alias=alias, order=list(order))

        def light(key):
            row = {name: value for name, value in rows[key].items() if name != "stamp"}  # It names the origin too.
            return Light(key, row, dict(row["meta"], origin=self.origin), self._whole, self._entry)
        return Shelf(rows if only is None else [only] if only in rows else [], light)

    def optional(self, name):
        path = self.path / name
        return tree.read(path) if path.is_file() and not path.is_symlink() else None

    def illustration(self, identity):
        import base64
        raw = self.optional(f"illustrations/{identity}.json")
        if raw is None:
            return {}
        placement = tree.decode(raw)
        image = base64.b64decode(placement["file"].pop("bytes"))
        parts = {"diagram.json": tree.encode(placement), "diagram.png": image}
        return parts | {"index.json": tree.encode({name: tree.DELIVERY["sha"](data) for name, data in parts.items()})}


@cache
def judged_by():
    """The code that accepts a knowledge of the branch. What it said of the same bytes stays true while it does not change."""
    names = ("knowledge_exchange.py", "knowledge_edition.py", "knowledge_destinations.py", "knowledge_naming.py", "catalogue_tree.py", "catalogue_delivery.py", "v1_links.py")
    return sha(b"\0".join((Path(__file__).with_name(name)).read_bytes() for name in names))


def marks_file(marks):
    """The same bytes as in a release, so that nothing seems to change."""
    return (json.dumps(marks, indent=1, sort_keys=True) + "\n").encode()


def assemble(dossiers, project, *, contribution_link=True):
    """Every file of an edition, from checked knowledges."""
    shown = {key: d for key, d in sorted(dossiers.items()) if not d.withdrawn}
    need(shown, "no knowledge to read")
    entries, names, filenames, aliases = {}, {}, set(), {"omniscenda"}
    for key, dossier in shown.items():
        filename, alias = dossier.meta["filename"], dossier.meta["alias"]
        filename = named(filename, key, filenames, shown)
        alias = alias if alias not in aliases else tree.folder(dossier.title, key, aliases)
        filenames.add(filename)
        aliases.add(alias)
        entries[key], names[key] = (filename, dossier.entry), alias
    groups = {key: d.meta["group"] for key, d in shown.items()}
    assets = {key: d.assets for key, d in shown.items() if d.assets}
    try:
        source = tree.render(entries, project, names, depth=tree.DEFAULT_DEPTH, groups=groups, assets=assets, contribution_link=contribution_link)
        files = tree.package_verified(source, entries, project, names, tree.DEFAULT_DEPTH, assets)
    except sp.SubprocessError as error:
        raise Later(f"the check of the edition was cut ({type(error).__name__})") from None
    files |= {f"layouts/{key}.json": d.layout for key, d in shown.items() if d.layout is not None}
    files |= {f"links/{key}.json": d.files["links.json"] for key, d in shown.items() if "links.json" in d.files}
    marks = {key: dict(revision=d.revision, reason=d.meta["reason"]) for key, d in shown.items() if d.meta["status"] == "to-complete" and d.meta.get("reason")}
    files["to-complete.json"] = marks_file(marks)
    for stem, field in SIDE.items():
        rows = {key: d.meta[field] for key, d in shown.items() if field in d.meta}
        if rows:
            files[stem + ".json"] = tree.encode(rows)
    files.update(destinations.projections(dossiers))
    gone = {key: d.meta for key, d in sorted(dossiers.items()) if d.withdrawn}
    if gone:
        files["withdrawn.json"] = tree.encode(gone)
    return files, source


class Exchange:
    def __init__(self, home=None, *, folder=None, release=RELEASE, origin=None, remote=None, say=lambda text: None):
        folder = folder or os.environ.get("OS_KNOWLEDGE_HOME") or (Path(home or os.environ["OS_PRIVATE_HOME"]).parent / "knowledge")
        self.folder, self.release = Path(folder), Path(release)
        need(self.folder.is_absolute() and ".." not in self.folder.parts, "give an absolute knowledge folder")
        need(self.folder.resolve() == self.folder, "the knowledge folder must not pass through a link")
        code = RELEASE.parent.resolve()
        need(not self.folder.is_relative_to(code) or self.folder.is_relative_to(code / "var"), "the knowledge folder must be outside the code")
        self.origin = origin or os.environ.get("OS_KNOWLEDGE_ORIGIN", "production")
        self.remote = remote or os.environ.get("OS_KNOWLEDGE_REMOTE", "")
        need(not re.match(r"https?://[^/]*@", self.remote), "the address of the remote repository must not hold a login")
        self.say = say
        self.repository = self.folder / "repository"
        self.observer = None
        self.push_acknowledged = False
        self.deadline = None
        self.judged = {}  # Rows of the branch already read by this process.

    # The folder

    @contextmanager
    def held(self, patience=2, *, deployment=None, allow_pinned=False):
        """One change of the folder at a time. A paid text waits for its turn, a routine exchange comes back later."""
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        for name in ("editions", "conflicts"):
            (self.folder / name).mkdir(mode=0o700, exist_ok=True)
        with open(self.folder / "lock", "a") as lock:
            limit = time.monotonic() + patience
            while True:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= limit:
                        raise Later("another exchange is running") from None
                    time.sleep(0.5)
            state = self.status()
            need(not state.get("switching") or state["switching"] == deployment, "host recovery required")
            need(allow_pinned or not state.get("historical"), "explicit resumption required for the pinned edition")
            yield

    def status(self, **fields):
        path = self.folder / "status.json"
        def read():
            need(not path.is_symlink(), "invalid exchange status")
            if path.exists():
                state = json.loads(path.read_bytes())
                need(isinstance(state, dict), "invalid exchange status")
                return state
            # A selected installation with missing metadata is not a first boot.
            need(fields.get("edition") or not (self.folder / "current").exists(),
                 "recover missing exchange status before continuing")
            return {}
        if not fields:
            return read()
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        with open(self.folder / "status.lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            state = read()
            for name in ("received", "sent", "observed", "sending", "lastErrorAt", "problem", "sendProblem"):
                if name in fields:
                    fields[name + "AtSource"] = [self.observer, self.source()]
            state.update(fields)
            write(path, tree.encode(state))
        return state

    def current(self):
        """The edition being read, or the catalogue of the release."""
        path = self.folder / "current"
        name = path.read_text().strip() if path.is_file() and not path.is_symlink() else ""
        edition = self.folder / "editions" / name
        valid = (EDITION.fullmatch(name) and edition.is_dir() and not edition.is_symlink()
                 and not edition.parent.is_symlink() and (edition / "knowledges.sha256").is_file())
        state = self.status()
        if state.get("edition") or state.get("switching") or path.exists():
            need(valid, "selected edition unavailable")
            if state.get("historical") and not state.get("switching"):
                need(name == state.get("edition"), "selected edition mismatch")
        return edition if valid else self.release

    # Git, as a store of files only

    def source(self):
        return BRANCH + "@" + sha(self.remote.encode())[:20] if self.remote else None

    def timeout(self):
        if self.deadline is None:
            return NETWORK
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise Later("publication time elapsed")
        return min(left, NETWORK)

    def git(self, *args, data=None, network=False, source=None, expected=None):
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": os.environ.get("HOME", "/tmp"), "LANG": "C.UTF-8", "GIT_TERMINAL_PROMPT": "0",
               "GIT_CONFIG_NOSYSTEM": "1"}
        key = os.environ.get("OS_KNOWLEDGE_KEY")
        if network:
            env["GIT_SSH_COMMAND"] = "ssh -o BatchMode=yes" + (f" -i {key} -o IdentitiesOnly=yes" if key else "")
        hooks = "/dev/null"
        if expected:
            hooks = Path(__file__).resolve().with_name("knowledge-hooks")
            need(os.access(hooks / "pre-push", os.X_OK), "knowledge branch check unavailable")
            env.update(OS_EXCHANGE_REF=LOCAL, OS_EXCHANGE_PREVIOUS=expected)
        try:
            done = sp.run(["git", "--no-replace-objects", "-c", f"core.hooksPath={hooks}", "-C", str(self.repository), *args], **(dict(stdin=source) if source else dict(input=data)),
                          capture_output=True, env=env, timeout=self.timeout())
        except (OSError, sp.TimeoutExpired) as error:
            raise Later(f"git {args[0]}: {type(error).__name__}") from None
        if done.returncode:
            # A full disk, a lost network or a busy host. The checks of the content speak for themselves elsewhere.
            raise Later(f"git {args[0]}: " + (done.stderr.decode(errors="replace").strip().splitlines() or ["failed"])[-1][:200])
        return done.stdout

    def prepare(self):
        if not (self.repository / "HEAD").exists():
            self.repository.mkdir(mode=0o700, exist_ok=True)
            self.git("init", "-q", "--bare", "--initial-branch", BRANCH)

    def tip(self, ref):
        return self.git("for-each-ref", "--format=%(objectname)", ref).decode().strip() or None

    def listing(self, commit):
        """The place of every file of the branch. One path that is not a plain knowledge file refuses the whole reception."""
        blobs = {}
        for row in self.git("ls-tree", "-r", "-z", "--full-tree", commit).split(b"\0"):
            if row:
                meta, name = row.split(b"\t", 1)
                mode, kind, digest = meta.split()
                path = name.decode("utf-8", errors="replace")
                need(mode == b"100644" and kind == b"blob" and PATH.fullmatch(path), f"the branch holds something else than knowledges: {path[:120]}")
                blobs[path] = digest.decode()
        return blobs

    def contents(self, blobs):
        """The bytes of these places."""
        raw, at, result = self.git("cat-file", "--batch", data=b"".join(d.encode() + b"\n" for d in blobs.values())), 0, {}
        for path in blobs:
            end = raw.index(b"\n", at)
            size = int(raw[at:end].split()[2])
            result[path] = raw[end + 1:end + 1 + size]
            at = end + 2 + size
        return result

    def knowledges(self, commit):
        """Readable knowledges of a commit, then those set aside with their reason. A knowledge already judged is only opened when its text is used."""
        grouped, rows, aside = {}, {}, {}
        for path, blob in (self.listing(commit) if commit else {}).items():
            found = DOSSIER.fullmatch(path)
            # The pages to browse are no part of a knowledge.
            if found and path == f"knowledges/{tree.dossier(found[1], tree.DEFAULT_DEPTH)}/{found[2]}" and not PAGE.fullmatch(path.removeprefix("knowledges/")):
                grouped.setdefault(found[1], {})[found[2]] = blob
        read = few(lambda key: unpack(key, self.contents(grouped[key])))
        names = {key: sha(compact([FORMAT, judged_by(), key, sorted(files.items())])) for key, files in grouped.items()}
        with self.judgements() as known:
            for key, name in names.items():
                # The local and the remote tips hold mostly the same knowledges, so their rows are held once.
                row = self.judged.get(name)
                if row is None and (found := known.execute("SELECT row FROM judged WHERE name=?", (name,)).fetchone()):
                    row = json.loads(found[0])
                if row is not None:
                    rows[key] = row
            waiting = [key for key in names if key not in rows]
            for start in range(0, len(waiting), TOGETHER):
                batch = waiting[start:start + TOGETHER]
                blobs = self.contents({(key, name): blob for key in batch for name, blob in grouped[key].items()})
                for key in batch:
                    try:
                        # A later knowledge or a cut raises Later. Nothing changes then, the next reception looks again.
                        rows[key] = described(unpack(key, {name: blobs[key, name] for name in grouped[key]}), seals)
                    except Later:
                        raise
                    except Refused as reason:
                        rows[key] = dict(aside=str(reason))
                known.executemany("INSERT OR REPLACE INTO judged VALUES (?, ?, 0)", [(names[key], json.dumps(rows[key], ensure_ascii=False)) for key in batch])
            now = int(time.time())
            known.executemany("UPDATE judged SET seen=? WHERE name=? AND seen<?", [(now, name, now - KEPT) for name in names.values()])
            known.execute("DELETE FROM judged WHERE seen<?", (now - 24 * KEPT,))
        fresh = {name: rows[key] for key, name in names.items()}
        self.judged = fresh | self.judged if len(self.judged) < 2 * len(fresh) else fresh
        for key in [key for key, row in rows.items() if "aside" in row]:
            aside[key] = rows.pop(key)["aside"]
        return Shelf((key for key in names if key in rows), lambda key: Light(key, rows[key], rows[key]["meta"], read)), aside

    @contextmanager
    def judgements(self):
        """What this code already said of each knowledge of the branch, by the digests of its files. It can be lost without harm."""
        path = self.folder / "registry" / "branch.sqlite"
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        for last in (False, True):
            try:
                with closing(sqlite3.connect(path, timeout=self.timeout())) as known, known:
                    known.execute("CREATE TABLE IF NOT EXISTS judged (name TEXT PRIMARY KEY, row TEXT NOT NULL, seen INTEGER NOT NULL)")
                    known.execute("SELECT count(*) FROM judged").fetchone()
                break
            except sqlite3.DatabaseError as error:
                if last or isinstance(error, sqlite3.OperationalError):
                    raise Later(f"the registry of the branch is not available: {error}") from None
                path.unlink(missing_ok=True)  # Damaged, so everything is judged again.
        try:
            with closing(sqlite3.connect(path, timeout=self.timeout())) as known, known:
                yield known
        except sqlite3.Error as error:
            raise Later(f"the registry of the branch is not available: {error}") from None

    def commit(self, parent, dossiers, message, *, pages=()):
        """Write one commit without any working copy. Pages are the reading copies that people browse on GitHub, given one after the other.

        Everything goes through a file, so that a commit of the whole catalogue needs no more memory than a small one.
        """
        name = self.author("name", "OmniScenda " + self.origin)
        mail = self.author("email", self.origin + "@omniscenda.invalid")
        body = message.encode()
        with tempfile.TemporaryFile(dir=self.folder) as out:
            out.write(f"commit refs/exchange/next\ncommitter {name} <{mail}> {int(time.time())} +0000\ndata {len(body)}\n".encode() + body + b"\n")
            out.write(f"from {parent}\n".encode() if parent else b"")
            for dossier in dossiers:
                base = f"knowledges/{tree.dossier(dossier.identity, tree.DEFAULT_DEPTH)}"
                # The page to browse stays until the forge computes the next one, so that no link breaks meanwhile.
                present = self.git("ls-tree", "-r", "-z", "--name-only", parent, "--", base + "/").decode().split("\0") if parent else []
                out.writelines(f"D {name}\n".encode() for name in present if name and (dossier.withdrawn or not PAGE.fullmatch(name.removeprefix("knowledges/"))))
                for path, raw in sorted(dossier.files.items()):
                    out.write(f"M 100644 inline {base}/{path}\ndata {len(raw)}\n".encode() + raw + b"\n")
            for path, raw in pages:
                out.write(f"D knowledges/{path}\n".encode() if raw is None else f"M 100644 inline knowledges/{path}\ndata {len(raw)}\n".encode() + raw + b"\n")
            out.flush()
            out.seek(0)
            self.git("fast-import", "--quiet", "--force", "--date-format=raw", source=out)
        return self.tip("refs/exchange/next")

    def refreshed(self, commit):
        """The same commit with its pages to browse. Nothing is written when they are already right."""
        pages = self.pages(commit)
        first = next(pages, None)
        return commit if first is None else self.commit(commit, [], "Refresh the pages to browse", pages=chain([first], pages))

    def author(self, field, default):
        value = os.environ.get("OS_KNOWLEDGE_AUTHOR_" + field.upper(), default)
        need(value and not re.search(r"[<>\n\r]", value), "invalid author")
        return value

    # Accepting, receiving and sending

    def link(self, rows):
        """Keep the links found in several knowledges as one change. `rows` gives new links by identity. A text that changed meanwhile is left for later."""
        with self.held(patience=4 * NETWORK):
            self.prepare()
            tip, shown = self.tip(LOCAL), self.current()
            known, _ = self.knowledges(tip)
            present, changed = Catalogue(shown, self.origin).dossiers(), []
            for key, links in rows.items():
                mine = known.get(key) or present.get(key)
                if mine and not mine.withdrawn:
                    new = linked(mine, joined(kept(mine.entry["article"], links), mine.links))
                    if not same(new, mine):
                        changed.append(new)
            if not changed:
                return 0
            self.keep(tip, changed, f"Link {len(changed)} knowledges")
            return len(changed)

    def keep(self, tip, dossiers, message, *, required=None):
        """One commit, then one edition. The branch comes first: a cut in between is finished by the next change."""
        need(not self.status().get("historical"), "resume reception before writing to a pinned edition")
        commit, shown = self.commit(tip, dossiers, message), self.current()
        self.git("update-ref", LOCAL, commit, *([tip] if tip else []))
        try:
            self.switch(commit, required=required)
            self.status(waitingSince=self.status().get("waitingSince") or int(time.time()))
        except Exception as reason:
            if self.current() == shown:
                self.git("update-ref", *([LOCAL, tip] if tip else ["-d", LOCAL]))
                raise
            # It is readable and in the branch. Only the notes of this folder are late, and the next change writes them again.
            self.say(f"kept, with late notes: {type(reason).__name__}")
        return commit

    def accept(self, dossier, *, base=None, new_title=False, twin=None):
        """Keep an accepted knowledge at once in the local branch. It leaves with the next batch."""
        with self.held(patience=4 * NETWORK):
            self.prepare()
            tip = self.tip(LOCAL)
            if base is not None:
                live = Catalogue(self.current(), self.origin).dossiers(only=dossier.identity).get(dossier.identity)
                # The receipt may have been lost after the new edition became readable.
                if live and live.entry == dossier.entry and live.assets == dossier.assets and live.meta["status"] == "published":
                    return tip
                need(live and unchanged(base, live), "The published edition changed during completion. Ask again from the current edition.")
            if new_title:
                from v1_titles import already, published, reject_published
                catalogue = Catalogue(self.current(), self.origin)
                if dossier.identity in catalogue.entries:
                    raise Refused(already(catalogue.entries[dossier.identity][1]["article"]["title"]))
                reject_published(published(catalogue), dossier.title, need)
                # Another writing can have published the same subject under another name a moment ago.
                known_as = twin(catalogue.dossiers()) if twin else None
                need(known_as is None, already(known_as))
            known, _ = self.knowledges(tip)
            mine = known.get(dossier.identity)
            dossier = carried(mine, dossier) if mine else dossier
            if mine and same(mine, dossier):
                self.switch(tip, required=dossier if base is not None else None)
                return tip
            need(not mine or continues(mine, dossier), "an accepted revision would change")
            need(not mine or dossier.revision > mine.revision or dossier.withdrawn or dossier.revision == mine.revision and dossier.entry == mine.entry,
                 "a later edition is already kept")
            return self.keep(tip, [dossier], f"{'Withdraw' if dossier.withdrawn else 'Add'} {dossier.identity} revision {dossier.revision}",
                             required=dossier if base is not None else None)

    def waiting(self):
        """Knowledges that the remote branch does not have yet."""
        local, remote = self.tip(LOCAL), self.tip(REMOTE)
        if not local or local == remote:
            return {}
        mine, _ = self.knowledges(local)
        theirs, _ = self.knowledges(remote)
        base = self.git("merge-base", local, remote).decode().strip() if remote else None
        before, _ = self.knowledges(base)
        return {key: d for key, d in mine.items() if not (key in before and same(before[key], d)) and not (key in theirs and same(theirs[key], d))}

    def fetch(self):
        need(os.environ.get("OS_KNOWLEDGE_EXCHANGE", "on") != "off", "the exchange is switched off")
        need(self.remote, "no remote repository is set")
        self.prepare()
        listed = self.git("ls-remote", "--", self.remote, LOCAL, network=True).split()
        if not listed:
            need(not self.tip(REMOTE), "the previously confirmed knowledge branch is missing")
            return None
        self.git("fetch", "-q", "--no-tags", "--no-write-fetch-head", "--", self.remote, f"+{LOCAL}:refs/exchange/incoming", network=True)
        tip = self.tip("refs/exchange/incoming")
        former = self.tip(REMOTE)
        if former and former != tip:
            need(self.git("merge-base", former, tip).decode().strip() == former, "the remote branch was rewritten")
        # A file that came and left would still be in the history that this instance keeps.
        rows = self.git("log", "--format=", "--raw", "--no-renames", "--no-abbrev", "-m", "--root", "-z", tip, *([f"^{former}"] if former else [])).split(b"\0")
        for meta, name in zip(rows[::2], rows[1::2]):
            path = name.decode("utf-8", errors="replace")
            need(meta.split()[1] in (b"100644", b"000000") and PATH.fullmatch(path), f"the history of the branch holds something else than knowledges: {path[:120]}")
        self.listing(tip)
        return tip

    def join(self, tip):
        """Put what waits here on top of what was received. The first one on the branch stays, the other is kept aside."""
        waiting = self.waiting()
        theirs, unread = self.knowledges(tip)
        titles = {plain(d.title): key for key, d in theirs.items() if not d.withdrawn}
        owners = {d.meta["navigation"]["binding"]: key for key, d in theirs.items()
                  if "binding" in d.meta.get("navigation", {})}
        ours, conflicts = [], []
        for key, mine in sorted(waiting.items()):
            other = theirs.get(key)
            twin = None if mine.withdrawn else titles.get(plain(mine.title))
            binding = mine.meta.get("navigation", {}).get("binding")
            if binding in owners and owners[binding] != key:
                conflicts.append((mine, theirs[owners[binding]], "different publications of the same destination"))
            elif key in unread:
                conflicts.append((mine, None, "the branch holds an edition that this application cannot read"))
            elif other and same(other, mine):
                continue
            elif other and not mine.withdrawn and not other.withdrawn and other.entry == mine.entry and other.meta["status"] == mine.meta["status"]:
                try:
                    both = together(other, mine, self.say)
                except ValueError as reason:
                    conflicts.append((mine, other, str(reason)))
                    continue
                if not same(both, other):
                    ours.append(both)
            elif other and not other.withdrawn and not mine.withdrawn and other.revision > mine.revision and continues(mine, other):
                continue  # It arrived, its answer was lost, and the other side went on from it.
            elif other and mine.withdrawn and not other.withdrawn and other.revision > mine.revision:
                conflicts.append((mine, other, "corrected on the other side after this withdrawal"))
            elif other and other.withdrawn and not mine.withdrawn:
                conflicts.append((mine, other, "withdrawn on the other side"))
            elif other and not mine.withdrawn and other.revision >= mine.revision and other.entry != mine.entry:
                conflicts.append((mine, other, "corrected on both sides"))
            elif other and not mine.withdrawn and other.entry["article"] not in [mine.entry["article"], *mine.entry["versions"]]:
                conflicts.append((mine, other, "corrected on both sides"))
            elif twin and twin != key:
                conflicts.append((mine, theirs[twin], "the same title was created on both sides"))
            elif not other and not mine.withdrawn and (twin := next((k for k, d in theirs.items() if not d.withdrawn and reciprocal(mine, d)), None)):
                conflicts.append((mine, theirs[twin], "the same subject was created under two names"))
            else:
                try:
                    ours.append(carried(other, mine) if other else mine)
                except ValueError as reason:
                    conflicts.append((mine, other, str(reason)))
        for mine, other, reason in conflicts:
            self.set_aside(mine, other, reason)
        # Our links stay on every text that the other side did not change, even when it corrected the rest.
        done = {mine.identity for mine in ours} | {mine.identity for mine, _, _ in conflicts}
        for key, mine in self.knowledges(self.tip(LOCAL))[0].items():
            other = theirs.get(key)
            if (other and other.withdrawn and mine.meta.get("navigation", {}).get("binding")
                    and not other.meta.get("navigation", {}).get("binding") and continues(mine, other)):
                ours.append(carried(mine, other))
                continue
            if other and key not in done and not mine.withdrawn and not other.withdrawn and (
                    (mine.links and mine.links != other.links) or
                    (mine.meta.get("navigation") and other.revision > mine.revision and continues(mine, other))):
                try:
                    both = carried(mine, other) if other.revision > mine.revision else linked(
                        other, joined(other.links, kept(other.entry["article"], mine.links)))
                except ValueError as reason:
                    self.set_aside(mine, other, str(reason))
                    conflicts.append((mine, other, str(reason)))
                    continue
                if not same(both, other):
                    ours.append(both)
        commit = tip
        for mine in ours:
            commit = self.commit(commit, [mine], f"{'Withdraw' if mine.withdrawn else 'Add'} {mine.identity} revision {mine.revision}")
        return commit, len(ours), {mine.identity for mine, _, _ in conflicts}

    def set_aside(self, mine, other, reason):
        folder = self.folder / "conflicts" / f"{mine.identity}-r{mine.revision}-{tree.DELIVERY['sha'](mine.files['exchange.json'])[:12]}"
        if not (folder / "conflict.json").exists():
            for path, raw in mine.files.items():
                (folder / "files" / path).parent.mkdir(parents=True, exist_ok=True)
                write(folder / "files" / path, raw)
            write(folder / "conflict.json", tree.encode(dict(id=mine.identity, title=mine.title, revision=mine.revision, origin=mine.meta["origin"],
                                                             reason=reason, shown=other.identity if other else mine.identity, at=int(time.time()))))
        self.status(conflicts=self.conflicts())
        self.say(f"CONFLICT {mine.title or mine.identity}: {reason}. Both texts are kept")

    def conflicts(self):
        """Every text put aside that still waits for a decision, with the one that is shown."""
        rows = [(path.parent.name, json.loads(path.read_bytes())) for path in sorted((self.folder / "conflicts").glob("*/conflict.json"))]
        return [dict(id=row["id"], shown=row["shown"], title=row["title"], revision=row["revision"], reason=row["reason"], folder=name) for name, row in rows]

    def unconfirmed(self):
        state = self.status()
        sending = state.get("sending")
        if sending:
            need(state.get("sendingAtSource") == [self.observer, self.source()],
                 "reconcile the unconfirmed push on its original instance and remote")
        return sending

    def receive(self, *, resumed=False):
        with self.held(allow_pinned=resumed):
            sending = self.unconfirmed()
            tip = self.fetch()
            if tip is None:
                need(not sending, "the remote branch for the unconfirmed push is missing")
                self.status(received=int(time.time()), problem=None)
                return False
            before = self.tip(LOCAL)
            commit, waiting, conflicts = self.join(tip)
            changed = self.switch(commit, dropped=conflicts)
            self.git("update-ref", LOCAL, commit)
            self.git("update-ref", REMOTE, tip)
            self.status(received=int(time.time()), problem=None, waiting=waiting, **(dict(waitingSince=self.status().get("waitingSince") or self.oldest() or int(time.time())) if waiting else dict(waitingSince=None)))
            if sending:
                arrived = self.git("rev-list", "--max-count=1", f"{sending}", f"^{tip}").strip() == b""
                self.status(sending=None, **(dict(observed=int(time.time()), observedCommit=sending, sendProblem=None) if arrived else {}))
            return changed or before != commit

    def outstanding(self):
        """Include a lost reply and page-only changes, even when the batch counters are old."""
        state = self.status()
        if state.get("sending") or state.get("sendProblem"):
            return True
        if not (self.repository / "HEAD").exists():
            return False
        return self.tip(LOCAL) != self.tip(REMOTE) or self.stale()

    def stale(self):
        """Whether the branch moved since the forge last computed the pages to browse. It is read from the branch, never from a mark."""
        tip = self.tip(LOCAL) if self.origin == "forge" and (self.repository / "HEAD").exists() else None
        return bool(tip) and tip != self.status().get("pagesOf")

    def oldest(self):
        """When the first commit that the remote branch does not confirm was made."""
        remote = self.tip(REMOTE)
        dates = self.git("log", "--format=%ct", LOCAL, *([f"^{remote}"] if remote else [])).split() if self.tip(LOCAL) else []
        return int(dates[-1]) if dates else None

    def due(self):
        count, since = len(self.waiting()), self.status().get("waitingSince") or self.oldest()
        return count >= SENDING or bool(count and since and time.time() - since >= WAITING)

    def send(self):
        """Never force. When the other side sent first, receive, join and try again."""
        self.push_acknowledged = False
        for _ in range(5):
            self.receive()
            with self.held():
                need(not self.unconfirmed(), "reconcile the pending push first")
                local, remote = self.tip(LOCAL), self.tip(REMOTE)
                if not local:
                    return 0
                count = len(self.waiting())
                if self.origin == "forge":
                    local = self.refreshed(local)
                if local == remote:
                    self.status(pagesOf=local, sendProblem=None)
                    return 0
                self.status(sending=local)
                try:
                    self.git("push", "-q", "--", self.remote, f"{local}:{LOCAL}", network=True, expected=remote)
                except Refused as reason:
                    self.status(problem=str(reason))
                    listed = self.git("ls-remote", "--", self.remote, LOCAL, network=True).split()
                    if listed and listed[0].decode() not in (local, remote):
                        continue
                    # The answer can be lost after the branch accepted the commit. A later read only proves presence.
                    raise
                listed = self.git("ls-remote", "--", self.remote, LOCAL, network=True).split()
                need(listed and listed[0].decode() == local, "the remote branch does not confirm the sending")
                self.git("update-ref", LOCAL, local)
                self.git("update-ref", REMOTE, local)
                self.status(sent=int(time.time()), sentCommit=local, sending=None, pagesOf=local, waiting=0, waitingSince=None, problem=None, sendProblem=None)
                self.push_acknowledged = True
                return count
        raise Refused("the other side keeps sending, try later")

    def pages(self, commit):
        """What people browse on GitHub, computed by the forge alone. Only the differences travel, one after the other, and an instance ignores them."""
        good, unread = self.knowledges(commit)
        last = Catalogue(self.current()).dossiers()

        def differ(one, other):
            """The digests of two texts tell that they are the same. Two forms of one text are compared as read."""
            records = [{name: digest for name, digest in d.meta["files"].items() if name.endswith("record.json") or name == "history.json"} for d in (one, other)]
            return records[0] != records[1] and one.entry != other.entry

        # What the site refused to show is not shown here either. Its former page stays.
        refused = {key for key, d in good.items() if (key in last if d.withdrawn else key not in last or differ(last[key], d))}
        kept = unread.keys() | refused
        used = {key: d for key, d in good.items() if key not in kept and not d.withdrawn} | {key: last[key] for key in kept if key in last}
        used = dict(sorted(used.items()))
        need(used, "no knowledge to read")
        groups = {key: d.meta["group"] for key, d in used.items()}
        tree.check_groups(groups, used)
        reading = Reading(lambda key: used[key].entry, {key: d.title for key, d in used.items()}, groups)
        places = reading.paths
        public, subjects = destinations.graph(used | {key: d for key, d in good.items() if d.withdrawn and key not in used})
        addresses = {sid: "extensions/subjects/" + tree.partitioned(sid, sid.split("-")[1], tree.DEFAULT_DEPTH)
                     for sid in subjects}
        addresses.update({key: places[key] for key in public})
        held = {name.removeprefix("knowledges/"): blob for name, blob in self.listing(commit).items()}

        def ours(name):
            """Its own page stays as it is, or comes back from its last readable edition. Without any, the lists that name it stay too."""
            inside = DOSSIER.fullmatch("knowledges/" + name)
            return PAGE.fullmatch(name) and (inside[1] not in kept or name not in held if inside else unread.keys() <= last.keys())

        def source():
            """Every page, one knowledge at a time."""
            yield from ((name, raw) for name, raw in tree.project_files(tree.read(self.release / tree.PROJECT)).items() if name.endswith(".md"))
            yield reading.catalogue(contribution_link=False)
            yield from (reading.domain(domain) for domain in sorted(reading.domains))
            yield from (reading.topic(group) for group in sorted(reading.members))
            for sid, item in subjects.items():
                folder = addresses[sid]
                lines = ["# " + written(item["title"]), ""]
                if "target" in item:
                    lines.append(tree.NAVIGATION["_link"](folder + "/README.md", addresses[item["target"]] + "/README.md",
                                                          "Lire la fiche"))
                else:
                    lines.append("Fiche à venir.")
                if item["incoming"]:
                    lines += ["", "## Fiches qui en parlent", ""]
                for owner in item["incoming"]:
                    lines.append("- " + tree.NAVIGATION["_link"](folder + "/README.md", addresses[owner] + "/README.md",
                                                                  public[owner]["title"]))
                yield folder + "/README.md", ("\n".join(lines) + "\n").encode()
            for key, dossier in used.items():
                pages = reading.reading(key)
                refs = public.get(key, {})
                if dossier.links.get("texts") or refs.get("related"):
                    page = f"{places[key]}/README.md"
                    links = joined(dossier.links, {"texts": refs.get("links", {})})
                    body = browsed(pages[page].decode(), dossier.entry["article"], links, written,
                                   lambda target: posixpath.relpath(f"{addresses[target]}/README.md", places[key]) if target in addresses else None)
                    for ref in refs.get("related", []):
                        sid = ref["id"]
                        label = ref["name"] or subjects[sid]["title"]
                        body += "\n- " + tree.NAVIGATION["_link"](page, addresses[sid] + "/README.md", label)
                        body += " (fiche à venir)\n" if "target" not in subjects[sid] else "\n"
                    pages[page] = body.encode()
                yield from pages.items()

        wanted = set()
        for name, raw in source():
            if ours(name):
                wanted.add(name)
                if held.get(name) != hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest():
                    yield name, raw
        yield from ((name, None) for name in held if name not in wanted and ours(name))

    def start(self, index=None):
        """Open the branch once, with every knowledge of the release and its exact address. Only the forge does it."""
        need(self.origin == "forge", "only the forge starts the branch")
        with self.held():
            need(self.fetch() is None, "the branch already exists")
            need(not self.tip(LOCAL) and not self.tip(REMOTE), "this folder already follows a branch")
            dossiers = Catalogue(self.release).dossiers(index)
            commit = self.commit(None, dossiers.values(), "Start the branch of knowledges")
            commit = self.commit(commit, [], "Add the pages to browse", pages=self.pages(commit))
            self.switch(commit)
            # A first commit can never replace an existing branch, so nothing is ever overwritten here.
            self.git("push", "-q", "--", self.remote, f"{commit}:{LOCAL}", network=True)
            listed = self.git("ls-remote", "--", self.remote, LOCAL, network=True).split()
            need(listed and listed[0].decode() == commit, "the remote branch does not confirm its start")
            self.git("update-ref", LOCAL, commit)
            self.git("update-ref", REMOTE, commit)
            self.status(sent=int(time.time()), sentCommit=commit, pagesOf=commit, received=int(time.time()), problem=None)
            return len(dossiers)

    # Editions

    def build(self):
        """After a deployment, join the knowledges of the new release with those already received."""
        with self.held(allow_pinned=True):
            self.prepare()
            state = self.status()
            if state.get("historical"):
                # Startup validates the selected bytes. It must not compose a
                # different edition with the new build's catalogue or writer.
                selected = self.current()
                need(selected != self.release and selected.name == state.get("edition"),
                     "the pinned edition is missing")
                need(sha(tree.DELIVERY["inventory_from_digests"](digests_of(selected)))[:24] == selected.name,
                     "the pinned edition changed on disk")
                self.read_by_the_site(selected)
                return False
            return self.switch(self.tip(LOCAL))

    def switch(self, commit, dropped=frozenset(), *, required=None, historical=False):
        """Build the edition that joins the release, the one in use and the branch, then show it in one operation."""
        project, now = tree.read(self.release / tree.PROJECT), self.current()
        # The text that lost its title stays out, wherever a copy comes from, until a decision ends the conflict.
        hidden = {row["id"] for row in self.conflicts() if row["shown"] != row["id"]}
        # Another code that writes, judges or reads the knowledges looks at them all again.
        inputs = tree.DELIVERY["sha"](tree.encode([BUILD, FORMAT, written_by(), judged_by(), read_by(), commit, sorted(hidden), tree.DELIVERY["sha"](tree.read(self.release / tree.MANIFEST)),
                                                   tree.DELIVERY["sha"](project)]))
        if (required is None and self.status().get("inputs") == inputs and self.status().get("edition") == now.name
                and bool(self.status().get("historical")) == historical):
            return False
        release = self.released()
        former = release if now == self.release else Catalogue(now)
        good, aside = self.knowledges(commit)
        if historical:
            need(not aside and bool(good), "the selected history is incomplete")
            # Only the host adapter can select an earlier point in verified history.
            # Keep every withdrawal even if this point precedes the withdrawal itself.
            good = good | former.withdrawn
            for key, new in good.items():
                if key in former.registry["rows"] and not new.withdrawn:
                    old = former.dossiers(only=key)[key]
                    need(continues(new, old) or continues(old, new), "incompatible history")
        hidden -= good.keys()
        # The edition in use comes first: it is what was accepted here. The losing text of a conflict no longer counts.
        chosen = {} if former is release or historical else {key: d for key, d in (former.dossiers() | former.withdrawn).items() if key not in dropped | hidden}
        for source, rows in (("release", {} if historical else release.dossiers()), ("branch", good)):
            for key, dossier in rows.items():
                kept = chosen.get(key)
                if key in hidden:
                    continue
                if kept is None:
                    allowed = True
                elif dossier.withdrawn:
                    allowed = dossier.revision >= kept.revision
                    if allowed and not continues(kept, dossier):
                        aside[key], allowed = f"the {source} withdraws it without the proof of what was accepted", False
                else:
                    # Only a new publication ends a withdrawal.
                    allowed = dossier.revision > kept.revision or source == "branch" and dossier.revision == kept.revision and not kept.withdrawn
                    if allowed and not continues(kept, dossier):
                        aside[key], allowed = f"the {source} changes or omits an accepted revision", False
                if allowed and source == "branch" and not dossier.withdrawn and (kept is None or not same(kept, dossier) and (kept.withdrawn or content(kept.meta) != content(dossier.meta))):
                    try:
                        assemble({key: dossier}, project)
                    except Later:
                        raise
                    except (Refused, KeyError, TypeError, ValueError, IndexError, AttributeError) as reason:
                        aside[key], allowed = f"it cannot be assembled: {str(reason)[:160]}", False
                if allowed:
                    if kept and dossier.withdrawn:
                        dossier = carried(kept, dossier)
                    chosen[key] = dossier
        gone = {key for key, d in chosen.items() if d.withdrawn}
        if required is not None:
            key = required.identity
            need(key in chosen and same(chosen[key], required), aside.get(key, "The completed edition cannot be shown."))
        lost = [key for key, row in former.registry["rows"].items()
                if key not in gone | dropped | hidden and (key not in chosen or chosen[key].revision < row["meta"]["revision"])]
        if historical:
            need(not aside, "incomplete historical edition")
        else:
            need(not lost, "a knowledge would be lost: " + ", ".join(lost[:3]))
        pending = self.folder / "editions" / ".next.pending"
        shutil.rmtree(pending, ignore_errors=True)
        pending.mkdir(mode=0o700)
        try:
            files, changed = compose(chosen, project, former, pending, former.registry["files"], need)
            name = sha(tree.DELIVERY["inventory_from_digests"](files))[:24]
            edition = self.folder / "editions" / name
            if edition.is_dir() and digests_of(edition) != files:
                need(edition != now, "the edition in use was changed on the disk")
                shutil.rmtree(edition)
            shown = edition if edition.is_dir() else pending
            known = Catalogue(edition).registry if shown == edition else {}
            if (known.get("by"), known.get("site")) != (written_by(), read_by()):
                # What was written is read again from the disk. The rest was, when it was written.
                same_writer, same_reader = former.registry["by"] == written_by(), former.registry["site"] == read_by()
                registry = Catalogue(shown).described(former.registry["rows"] if same_writer else {}, changed, files=files, site=read_by())
                self.read_by_the_site(shown, sorted(changed) if same_writer and same_reader else ())
                if shown == pending:
                    settle(pending)
                    os.replace(pending, edition)
                Catalogue(edition).keep(registry | dict(folder=name))
        finally:
            shutil.rmtree(pending, ignore_errors=True)
        if edition != now:
            if now != self.release:
                os.utime(now)  # Before the change, so that a cut never shortens the hour of its readers.
            write(self.folder / "current", (name + "\n").encode())
        self.status(edition=name, inputs=inputs, commit=commit, knowledges=len(chosen) - len(gone),
                    historical=historical, aside=aside, switched=int(time.time()))
        self.clean(name)
        return edition != now

    def released(self):
        """The catalogue of the release, with its registry kept here: the code folder is never written."""
        # Named by every byte: a new release can keep the sizes and the dates of the former one.
        name = "release-" + sha(compact([REGISTRY, judged_by(), sorted(digests_of(self.release).items())]))[:24]
        place = self.folder / "registry" / f"{name}.json.z"
        catalogue = Catalogue(self.release, registry=stored(place) or None)
        if catalogue.registered():
            os.utime(place)  # Still in use, so the next cleaning leaves it.
        else:
            place.parent.mkdir(mode=0o700, exist_ok=True)
            write(place, folded(catalogue.registry))
        return catalogue

    def read_by_the_site(self, edition, only=()):
        """The code that serves the pages reads every new text once. What it refuses is never shown. `only` names them when it read the others before."""
        try:
            done = sp.run(["php", str(RELEASE.parent / "bin/check-edition.php"), str(edition), *only], capture_output=True, text=True, timeout=self.timeout(),
                          env={"PATH": os.environ.get("PATH", "/usr/bin:/bin")})
        except (OSError, sp.TimeoutExpired) as error:
            raise Later(f"the site could not read the new edition: {type(error).__name__}") from None
        if done.returncode not in (0, 1):
            raise Later(f"the check of the new edition was cut, code {done.returncode}")  # Killed or out of memory, it said nothing about the text.
        need(not done.returncode, "the site cannot read the new edition: " + (done.stderr.strip().splitlines() or ["failed"])[-1][:200])

    def clean(self, name):
        if self.status().get("switching"):
            return  # The host may still need the old edition, whatever its age.
        for path in (self.folder / "editions").iterdir():
            if path.name != name and time.time() - path.stat().st_mtime > KEPT and not path.is_symlink():
                shutil.rmtree(path, ignore_errors=True)
        shown = {path.name for path in (self.folder / "editions").iterdir()}
        for path in (self.folder / "registry").glob("*.json.z"):
            if path.name.removesuffix(".json.z") not in shown and time.time() - path.stat().st_mtime > KEPT:
                path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=("start", "receive", "send", "build", "status"))
    parser.add_argument("--index", type=Path, help="Index of the reference, for start only")
    parser.add_argument("--home", type=Path, help="Private instance. Default OS_PRIVATE_HOME")
    args = parser.parse_args()
    os.umask(0o077)
    try:
        exchange = Exchange(args.home, say=lambda text: print(text, flush=True))
        home = args.home or os.environ.get("OS_PRIVATE_HOME")
        if home and args.action in ("start", "send", "receive"):
            from exchange_control import configured, installation, Problem
            if configured(Path(home)):
                try:
                    exchange.observer = installation(Path(home), exchange)["instance"]
                except Problem as reason:
                    raise Refused("verify the local exchange binding") from reason
        if args.action == "status":
            print(json.dumps(exchange.status(), ensure_ascii=False, indent=2))
        elif args.action == "start":
            print(f"STARTED with {exchange.start(tree.decode(tree.read(args.index)) if args.index else None)} knowledges")
        elif args.action == "send":
            count = exchange.send()
            print(f"SENT {count} knowledges" if exchange.push_acknowledged else "UP TO DATE without a new push")
        else:
            changed = getattr(exchange, args.action)()
            print("CHANGED" if changed else "NOTHING NEW", exchange.current().name)
    except (Refused, OSError, KeyError) as reason:
        sys.exit(f"UNCHANGED: {reason}")


if __name__ == "__main__":
    main()

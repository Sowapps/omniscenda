"""One edition of the knowledges: a registry of what it holds, texts read one at a time, and the next edition written from the former one.

A registry holds, for each knowledge, what a list or a comparison needs: its title, its links, its place and the digests of its files.
It is derived from the edition, stands beside it and is computed again when it is missing. The texts stay on the disk until they are used.
"""
from collections import ChainMap, Counter, OrderedDict
from collections.abc import Mapping
from functools import cache, lru_cache
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import zlib

import catalogue_tree as tree

REGISTRY = 2   # Change it when a registry must be computed again.
HELD = 8       # Texts kept in memory after their use.
WEIGHT = 8 << 20  # Bytes of them, their illustrations included.
PIECE = 1 << 16  # Bytes read at once from a registry.
sha = tree.DELIVERY["sha"]
APP = Path(__file__).resolve().parents[1]
KNOWN = re.compile(r"(?:record|history|layout|links|details|decisions)\.json|revisions/[0-9]+/record\.json|assets/.+")
OWNED = re.compile(r"(?:markdown/(article-[0-9a-f]{24})\.[0-9]+\.[a-z]{2}\.md|(?:layouts|links|details|decisions|illustrations)/(article-[0-9a-f]{24})\.json)")


def compact(value):
    return (json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n").encode()


@lru_cache(maxsize=64)
def unfolded(raw):
    """A row as an object. It is shared by all who open it, so nobody changes it: a changed row is a new one."""
    return json.loads(raw)


class Rows(Mapping):
    """The rows of a registry, held as they are written. As objects they would weigh ten times more, and only a few are used at once."""

    def __init__(self, raw=()):
        self.raw = dict(raw)

    def __getitem__(self, key):
        return unfolded(self.raw[key])

    def __setitem__(self, key, row):
        self.raw[key] = compact(row)[:-1]

    def __iter__(self):
        return iter(self.raw)

    def __len__(self):
        return len(self.raw)

    def __contains__(self, key):
        return key in self.raw

    def __eq__(self, other):
        return self.raw == other.raw if isinstance(other, Rows) else dict(self) == other

    def take(self, key, other):
        """The very row of another registry."""
        if isinstance(other, Rows):
            self.raw[key] = other.raw[key]
        else:
            self[key] = other[key]


def folded(registry):
    """One line for what it is, then one line for each file and for each row, so that nobody needs the whole of it at once."""
    head = {name: value for name, value in registry.items() if name not in ("rows", "files")} | dict(count=[len(registry["files"]), len(registry["rows"])])
    rows, press = registry["rows"] if isinstance(registry["rows"], Rows) else Rows({key: compact(row)[:-1] for key, row in registry["rows"].items()}), zlib.compressobj(6)
    out = [press.compress(compact(head))]
    out += [press.compress(f"{digest} {name}\n".encode()) for name, digest in registry["files"].items()]
    out += [press.compress(key.encode() + b" " + raw + b"\n") for key, raw in rows.raw.items()]
    return b"".join([*out, press.flush()])


_kept = OrderedDict()  # The last registries read. One change opens the same edition several times.


def stored(path):
    """A registry as it was kept, or nothing. What comes back is shared and never changed."""
    try:
        info = path.stat()
        name = (str(path), info.st_ino, info.st_mtime_ns, info.st_size)
        if name not in _kept:
            _kept[name] = lines_of(path)
            while len(_kept) > 2:
                _kept.popitem(last=False)
        _kept.move_to_end(name)
        return dict(_kept[name])
    except (OSError, ValueError, TypeError, zlib.error):
        return {}


def lines_of(path):
    head, files, rows, rest, press = None, {}, {}, b"", zlib.decompressobj()
    with open(path, "rb") as source:
        while piece := source.read(PIECE):
            *lines, rest = (rest + press.decompress(piece)).split(b"\n")
            if head is None and not lines and len(rest) > PIECE:
                return {}  # A registry of an earlier code stood on one line.
            for line in lines:
                if head is None:
                    head = json.loads(line)
                    continue
                first, _, value = line.partition(b" ")
                if len(files) < head["count"][0]:
                    files[value.decode()] = first.decode()
                else:
                    rows[first.decode()] = value
    if head is None or rest or not press.eof or [len(files), len(rows)] != head.pop("count"):
        return {}  # It was cut.
    return head | dict(files=files, rows=Rows(rows))


@cache
def written_by():
    """What decides the bytes of an edition beside its knowledges: the code that writes them and the names of the topics."""
    names = ("knowledge_edition.py", "catalogue_tree.py", "catalogue_navigation.py", "catalogue_delivery.py")
    planned = APP / "catalogue/placements.tsv"
    return sha(b"\0".join([*((APP / "bin" / name).read_bytes() for name in names), planned.read_bytes() if planned.is_file() else b""]))


@cache
def read_by():
    """The code that serves the pages. What it accepted once needs no other look while it stays the same."""
    return sha(b"\0".join(path.read_bytes() for path in (APP / "bin/check-edition.php", *sorted((APP / "src/PrivateV1").glob("*.php")), *sorted((APP / "packages/php-service/src").rglob("*.php")))))


class Dossier:
    """One knowledge as it travels: its records, attachments and layout, with a list of digests."""

    def __init__(self, identity, meta, entry=None, assets=None, layout=None, files=None):
        self.identity, self.meta, self.entry = identity, meta, entry
        self.assets, self.layout, self.files = assets or {}, layout, files or {}

    @property
    def revision(self):
        return self.meta["revision"]

    @property
    def withdrawn(self):
        return self.meta["status"] == "withdrawn"

    @property
    def title(self):
        return None if self.withdrawn else self.entry["article"]["title"]

    @property
    def links(self):
        """What it opens in its own text, with the names that other texts give it."""
        return json.loads(self.files["links.json"]) if "links.json" in self.files else {}

    @property
    def details(self):
        """What its text states of its subject: its nature, its figures and dates, its relations."""
        return json.loads(self.files["details.json"]) if "details.json" in self.files else {}

    @property
    def decisions(self):
        """What people withdrew from its text or did not keep of another one."""
        if self.withdrawn:
            return {name: self.meta[name] for name in ("withdrawn", "settled") if self.meta.get(name)}
        return json.loads(self.files["decisions.json"]) if "decisions.json" in self.files else {}

    @property
    def since(self):
        """When its first edition was published."""
        return self.entry["history"][0]["at"]

    @property
    def stamp(self):
        """Its list of digests names all its bytes."""
        return sha(self.files["exchange.json"])


class Light(Dossier):
    """A knowledge known by its row. Its text is read when it is used, and is not held afterwards."""

    __slots__ = ("identity", "raw", "origin", "_whole", "_entry")

    def __init__(self, identity, raw, whole, entry=None, origin=None):
        """`origin` tells which instance holds it, when its row does not."""
        self.identity, self.raw, self._whole, self._entry, self.origin = identity, raw, whole, entry, origin

    row = property(lambda self: unfolded(self.raw))
    meta = property(lambda self: dict(self.row["meta"], origin=self.origin) if self.origin else self.row["meta"])
    title = property(lambda self: self.row["title"])
    links = property(lambda self: self.row["links"])
    since = property(lambda self: self.row["since"])
    entry = property(lambda self: self._entry(self.identity) if self._entry and not self.withdrawn else self._whole(self.identity).entry)
    assets = property(lambda self: self._whole(self.identity).assets)
    layout = property(lambda self: self._whole(self.identity).layout)
    files = property(lambda self: self._whole(self.identity).files)
    stamp = property(lambda self: sha(tree.encode(self.meta)) if self.origin else self.row["stamp"])  # It names the origin too.


class Shelf(Mapping):
    """Knowledges by identity, in order. Each one is opened when it is used."""

    def __init__(self, keys, make):
        self._keys, self._make = dict.fromkeys(keys), make

    def __getitem__(self, key):
        if key not in self._keys:
            raise KeyError(key)
        return self._make(key)

    def __iter__(self):
        return iter(self._keys)

    def __len__(self):
        return len(self._keys)

    def __contains__(self, key):
        return key in self._keys

    def __or__(self, other):
        return dict(self) | dict(other)


def few(load):
    """The last texts used stay at hand, as long as they are light together."""
    held, weights = OrderedDict(), {}

    def get(key):
        if key in held:
            held.move_to_end(key)
            return held[key]
        value = load(key)
        weights[key] = sum(map(len, value.files.values())) if isinstance(value, Dossier) else 0
        held[key] = value
        while len(held) > HELD or len(held) > 1 and sum(weights.values()) > WEIGHT:
            del weights[held.popitem(last=False)[0]]
        return value
    return get


def readable(article):
    policy = article["policy"]
    return bool(article["published"] and article["allowed"] and policy["read"] and not policy["revoked"])


def described(dossier, seals):
    """The row of a knowledge."""
    if dossier.withdrawn:
        return dict(title=None, links={}, targets=[], meta=dossier.meta, seals=seals(dossier), stamp=dossier.stamp)
    article = dossier.entry["article"]
    return dict(title=article["title"], lang=article["lang"], links=dossier.links, meta=dossier.meta, seals=seals(dossier), stamp=dossier.stamp,
                readable=readable(article),
                since=dossier.entry["history"][0]["at"], missing=[name for _, name in dossier.details.get("missing", [])],
                targets=sorted({edge["target"] for one in [*dossier.entry["versions"], article] for edge in one["relations"]}))


def content(meta):
    """What the files of an edition take from a knowledge. Its address in the branch and its origin change none of them."""
    return {name: meta.get(name) for name in ("group", "status", "reason", "clinical", "meaning", "order", "revision")} | {
        "files": {name: digest for name, digest in meta["files"].items() if KNOWN.fullmatch(name)}}


class Files(dict):
    """Digests of the files of an edition, by owner too."""

    def __init__(self, rows, names):
        super().__init__(rows)
        self.owned = {}
        owners = {f"knowledges/{name}": key for key, name in names.items()}
        for name in self:
            found = OWNED.fullmatch(name)
            key = owners.get(name) or found and (found[1] or found[2])
            if key:
                self.owned.setdefault(key, []).append(name)


def digests_of(path):
    """Every file of a folder, read one at a time."""
    rows = {}
    for folder, folders, names in os.walk(path):
        folders.sort()
        base = Path(folder)
        tree.require(not any((base / name).is_symlink() for name in folders), "Expected a real directory.")
        for name in names:
            rows[str((base / name).relative_to(path))] = sha(tree.read(base / name))
    return rows


def labels_of(titles):
    """The same labels as the reading copies: a title that several knowledges bear is written with their identity."""
    named = titles | {"omniscenda": "OmniScenda"}
    counts = Counter(title.casefold() for title in named.values())
    return {key: (title, counts[title.casefold()] > 1) for key, title in named.items()}


class Reading(tree.NAVIGATION["Navigation"]):
    """The reading copies, from the texts of one knowledge at a time."""

    def __init__(self, entry, titles, groups):
        self.paths = {"omniscenda": "omniscenda"} | {key: tree.dossier(key, tree.DEFAULT_DEPTH) for key in titles}
        self.entries = Shelf(titles, lambda key: (None, entry(key)))
        self.groups, self.document, self.revision_path = groups, tree.document, tree.revision_path
        self.render_article = tree.NAVIGATION["article_page"]
        self.labels = labels_of(titles)
        self.members, self.domains = tree.NAVIGATION["navigation_index"](groups)
        self.addresses = {"README.md": ["catalogue"]} | {path + "/README.md": ["article", key] for key, path in self.paths.items()}

    def copies(self, key, row, pages):
        """The installed copies of one knowledge, then its entry in their index."""
        path, files, documents = self.paths[key], {}, {}
        own = {}
        if row is not None:
            own = {path + "/history.json": ["history", key], path + "/record.json": ["technical", key]}
            own |= {tree.revision_path(path + "/", old["revision"]) + "README.md": ["revision", key, old["revision"]] for old in row["versions"]}
        for page, revision, lang in tree.reading_documents(path, row):
            files[f"markdown/{key}.{revision}.{lang}.md"] = source = pages[page]
            documents.setdefault(str(revision), {})[lang] = tree.reading_metadata(page, source, lang, ChainMap(own, self.addresses))
        return files, documents


def named(filename, key, taken, shown):
    """The file name of a knowledge. Two instances can choose the same one, so the name made of an identity always stays free for its own knowledge."""
    own = key + ".json"
    return filename if filename == own or filename not in taken and filename.removesuffix(".json") not in shown else own


def proved(folder, name, digests):
    """Whether a file still holds the bytes that were written."""
    try:
        return sha(tree.read(folder / name)) == digests.get(name)
    except FileNotFoundError:
        return False


def compose(chosen, project, former, pending, digests, need):
    """Write in `pending` the edition of these knowledges. Everything that did not change is shared with the former edition.

    `former` is a catalogue with its registry, or None. Returns the digests of the files and the knowledges that were written again.
    """
    shown = {key: d for key, d in sorted(chosen.items()) if not d.withdrawn}
    need(shown, "no knowledge to read")
    # A damaged index says nothing sure of the copies. The whole edition is then written again.
    base = former if former is not None and former.registry["by"] == written_by() and all(
        proved(former.path, f"markdown/index-{digit}.json", digests) for digit in "0123456789abcdef") else None
    before = base.registry["rows"] if base else {}
    held = Files(digests, {key: row["meta"]["filename"] for key, row in before.items()}) if base else Files({}, {})
    filenames, taken, aliases = {}, set(), {"omniscenda"}
    for key, dossier in shown.items():
        filename, alias = dossier.meta["filename"], dossier.meta["alias"]
        filename = named(filename, key, taken, shown)
        alias = alias if alias not in aliases else tree.folder(dossier.title, key, aliases)
        tree.require(tree.NAME.fullmatch(alias) and filename not in taken, "Duplicate or unsafe folder.")
        taken.add(filename)
        aliases.add(alias)
        filenames[key] = filename
    groups = {key: d.meta["group"] for key, d in shown.items()}
    tree.check_groups(groups, shown)
    reading = Reading(lambda key: shown[key].entry, {key: d.title for key, d in shown.items()}, groups)
    earlier = labels_of({key: row["title"] for key, row in before.items()}) if base else {}
    renamed = {key for key in reading.labels.keys() | earlier.keys() if reading.labels.get(key) != earlier.get(key)}
    changed = {key for key, d in shown.items() if key not in before or before[key]["meta"]["filename"] != filenames[key] or content(before[key]["meta"]) != content(d.meta)}
    again = changed | {key for key, d in shown.items() if renamed.intersection(d.row["targets"])}
    files, entries, made = {}, {}, set()

    def keep(name):
        """Share a file of the former edition, after its bytes were proved. False when they are damaged."""
        source, target = former.path / name, pending / name
        if not proved(former.path, name, held):
            return False
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.link(source, target)
        except OSError:  # Another disk, or too many links on this file.
            shutil.copyfile(source, target)
        files[name] = held[name]
        return True

    def put(name, raw):
        digest = sha(raw)
        if not (held.get(name) == digest and keep(name)):
            target = pending / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
            files[name] = digest

    def render(key):
        dossier, entry = shown[key], shown[key].entry
        raw = tree.encode(entry)
        put("knowledges/" + filenames[key], raw)
        copies, documents = reading.copies(key, entry, reading.reading(key))
        entries[key] = dict(digest=sha(raw), documents=documents)
        assets = dossier.assets
        if assets:
            copies |= {name: raw for name, raw in tree.illustration_files({key: (filenames[key], entry)}, {key: assets}, {filenames[key]: entries[key]["digest"]}).items()
                       if name.startswith("illustrations/")}
        if dossier.layout is not None:
            copies[f"layouts/{key}.json"] = dossier.layout
        for name in ("links", "details", "decisions"):
            if f"{name}.json" in dossier.files:
                copies[f"{name}/{key}.json"] = dossier.files[f"{name}.json"]
        for name, raw in copies.items():
            put(name, raw)
        made.add(key)

    for key in shown:
        owned = () if key in again else held.owned.get(key, ())
        shared = [name for name in owned if keep(name)]
        if key in again or len(shared) < len(owned):
            # Only what was just shared leaves. Another knowledge can already have taken a former name of this one.
            for name in shared:
                (pending / name).unlink()
                del files[name]
            render(key)
    put(tree.PROJECT, project)
    pages = tree.project_files(project)
    copies, documents = reading.copies("omniscenda", None, pages)
    entries["omniscenda"] = dict(digest=sha(project), documents=documents)
    for name, raw in copies.items():
        put(name, raw)

    # The index of the copies stands in sixteen parts. A part without any change is shared.
    parts, moved = {}, made | (before.keys() - shown.keys()) | {"omniscenda"}
    for digit in "0123456789abcdef":
        name = f"index-{digit}.json"
        old = tree.decode(tree.read(former.path / "markdown" / name)) if base else {}
        if base and not any(key[-1] == digit for key in moved) and keep("markdown/" + name):
            parts[name] = files["markdown/" + name]
            continue
        order = [key for key in ("omniscenda", *shown) if key[-1] == digit]
        put("markdown/" + name, tree.encode({key: entries.get(key) or old[key] for key in order}))
        parts[name] = files["markdown/" + name]
    put("markdown/index.json", tree.encode({"format": 2, "parts": parts}))

    inventory = tree.DELIVERY["inventory_from_digests"]
    put(tree.MANIFEST, inventory({name.removeprefix("knowledges/"): digest for name, digest in files.items() if name.startswith("knowledges/")}))
    images = {name.removeprefix("illustrations/"): digest for name, digest in files.items() if name.startswith("illustrations/")}
    if images:
        put("illustrations.sha256", inventory(images))
    marks = {key: dict(revision=d.revision, reason=d.meta["reason"]) for key, d in shown.items() if d.meta["status"] == "to-complete" and d.meta.get("reason")}
    put("to-complete.json", (json.dumps(marks, indent=1, sort_keys=True) + "\n").encode())  # The same bytes as in a release.
    for name, field in (("clinical.json", "clinical"), ("meanings.json", "meaning")):
        rows = {key: d.meta[field] for key, d in shown.items() if field in d.meta}
        if rows:
            put(name, tree.encode(rows))
    gone = {key: d.meta for key, d in sorted(chosen.items()) if d.withdrawn}
    if gone:
        put("withdrawn.json", tree.encode(gone))
    return files, changed | made

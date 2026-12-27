"""Exchange knowledges between instances through a branch that holds no code.

python3 -IB bin/knowledge_exchange.py start|receive|send|build|status [--home INSTANCE]
The code folder is never written. Everything lives in the knowledge folder, beside the private instance.
"""
import argparse
import ctypes
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import posixpath
import re
import shutil
import subprocess as sp
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalogue_tree as tree  # noqa: E402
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
PAGE = re.compile(r"README\.md|navigation/.+\.md|omniscenda/README(?:\.en)?\.md|(?:[0-9a-f]{2}/)+article-[0-9a-f]{24}/(?:revisions/[0-9]+/)?README\.md")
NETWORK = 120    # Seconds for one exchange with the remote repository.
KEPT = 3600      # Seconds a former edition stays, for the visits that began on it.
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
    meta = {key: value for key, value in dossier.meta.items() if key not in ("files", "reason")}
    if not dossier.withdrawn:
        meta["accepted"] = seals(dossier)
    meta = dict(meta, status="withdrawn", files={})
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
            need(isinstance(json.loads(layout).get("texts"), dict), "invalid layout")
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
    return one.files == other.files


def linked(dossier, links):
    """The same knowledge with other links. Its text, its revision and its marks stay."""
    files = {name: raw for name, raw in dossier.files.items() if name not in ("exchange.json", "links.json")}
    links = kept(dossier.entry["article"], links)
    if any(links.values()):
        files["links.json"] = tree.encode(links)
    meta = dict(dossier.meta, files={name: tree.DELIVERY["sha"](raw) for name, raw in sorted(files.items())})
    return unpack(dossier.identity, files | {"exchange.json": tree.encode(meta)})


def together(one, other):
    """Two copies of one edition, whose links were found on two sides. Nothing else may differ between them."""
    if one.withdrawn or other.withdrawn or one.entry != other.entry or one.links == other.links:
        return one
    return linked(one, joined(one.links, other.links))


def unchanged(one, other):
    """The same edition for a reader who corrects it. Its links and its layout can move meanwhile."""
    return one.entry == other.entry and one.assets == other.assets and all(one.meta.get(field) == other.meta.get(field) for field in ("status", "reason", "group"))


def carried(former, dossier):
    """Fields and files that this application does not know stay with their knowledge through a correction."""
    if former.withdrawn or dossier.withdrawn:
        return dossier
    if former.links and former.title == dossier.title:
        # The links of the texts that did not change stay, and so do the names of the title.
        dossier = linked(dossier, joined(dossier.links, kept(dossier.entry["article"], former.links)))
    unknown = {name: raw for name, raw in former.files.items()
               if not KNOWN.fullmatch(name) and name.removeprefix("assets/") not in former.assets and name not in dossier.files}
    fields = {key: value for key, value in former.meta.items() if key not in dossier.meta and key != "reason"}
    if not unknown and not fields:
        return dossier
    files = {name: raw for name, raw in dossier.files.items() if name != "exchange.json"} | unknown
    meta = dict(fields, **dossier.meta)
    meta["files"] = {name: tree.DELIVERY["sha"](raw) for name, raw in sorted(files.items())}
    return unpack(dossier.identity, files | {"exchange.json": tree.encode(meta)})


def seals(dossier):
    """A digest of each accepted revision. A withdrawal carries them."""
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
    """An installed catalogue folder, from the release or from an edition."""

    def __init__(self, path, origin="forge"):
        self.path = path
        _, self.files, entries = tree.DELIVERY["load_inventory"](path)
        self.entries = entries
        self.origin = origin
        self.withdrawn = {key: Dossier(key, meta, files={"exchange.json": tree.encode(meta)})
                          for key, meta in json.loads(self.optional("withdrawn.json") or b"{}").items()}

    def dossiers(self, index=None, *, only=None):
        """Read it back as knowledges. The place of each one is at the head of its reading copy.

        The forge gives the index of its reference once, to start the branch with the exact addresses.
        """
        exact = {key: (alias, order) for alias, key, _, order in (index or {}).get("entries", [])}
        marks = json.loads(self.optional("to-complete.json") or b"{}")
        clinical = json.loads(self.optional("clinical.json") or b"{}")
        meanings = json.loads(self.optional("meanings.json") or b"{}")
        used, result = {"omniscenda"}, {}
        for identity, (filename, entry) in sorted(self.entries.items()):
            article = entry["article"]
            copy = self.optional(f"markdown/{identity}.{article['revision']}.{article['lang']}.md") or b""
            place = re.search(rb"\]\((?:\.\./)+navigation/([a-z0-9-]+/[a-z0-9-]+)\.md\)", copy[:2000])
            alias = filename.removesuffix(".json")
            if identity in exact:
                alias, order = exact[identity]
                entry = {name: entry[name] for name in order}
            elif alias == identity or alias in used:
                alias = tree.folder(article["title"], identity, used)
            used.add(alias)
            if only is not None and identity != only:
                continue
            mark = marks.get(identity, {})
            result[identity] = pack(identity, entry, group=place[1].decode() if place else "catalogue/non-classe", alias=alias, filename=filename,
                                    origin=self.origin, assets=self.illustration(identity), layout=self.optional(f"layouts/{identity}.json"),
                                    links=json.loads(self.optional(f"links/{identity}.json") or b"{}"),
                                    mark=mark.get("reason") if mark.get("revision") == article["revision"] else None,
                                    extra={name: rows[identity] for name, rows in (("clinical", clinical), ("meaning", meanings)) if identity in rows})
        return result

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
        # Two instances can choose the same address. The identity always gives a free one.
        filename = filename if filename not in filenames else key + ".json"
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
    clinical = {key: d.meta["clinical"] for key, d in shown.items() if "clinical" in d.meta}
    if clinical:
        files["clinical.json"] = tree.encode(clinical)
    meanings = {key: d.meta["meaning"] for key, d in shown.items() if "meaning" in d.meta}
    if meanings:
        files["meanings.json"] = tree.encode(meanings)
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

    # The folder

    @contextmanager
    def held(self, patience=2):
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
            yield

    def status(self, **fields):
        path = self.folder / "status.json"
        if not fields:
            return json.loads(path.read_bytes()) if path.exists() else {}
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        with open(self.folder / "status.lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            state = json.loads(path.read_bytes()) if path.exists() else {}
            state.update(fields)
            write(path, tree.encode(state))
        return state

    def current(self):
        """The edition being read, or the catalogue of the release."""
        path = self.folder / "current"
        name = path.read_text().strip() if path.is_file() and not path.is_symlink() else ""
        edition = self.folder / "editions" / name
        return edition if EDITION.fullmatch(name) and edition.is_dir() and not edition.is_symlink() else self.release

    # Git, as a store of files only

    def git(self, *args, data=None, network=False):
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": os.environ.get("HOME", "/tmp"), "LANG": "C.UTF-8", "GIT_TERMINAL_PROMPT": "0",
               "GIT_CONFIG_NOSYSTEM": "1"}
        key = os.environ.get("OS_KNOWLEDGE_KEY")
        if network:
            env["GIT_SSH_COMMAND"] = "ssh -o BatchMode=yes" + (f" -i {key} -o IdentitiesOnly=yes" if key else "")
        try:
            done = sp.run(["git", "--no-replace-objects", "-c", "core.hooksPath=/dev/null", "-C", str(self.repository), *args], input=data,
                          capture_output=True, env=env, timeout=NETWORK)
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

    def files(self, commit):
        """Every file of the branch. One path that is not a plain knowledge file refuses the whole reception."""
        blobs = {}
        for row in self.git("ls-tree", "-r", "-z", "--full-tree", commit).split(b"\0"):
            if row:
                meta, name = row.split(b"\t", 1)
                mode, kind, digest = meta.split()
                path = name.decode("utf-8", errors="replace")
                need(mode == b"100644" and kind == b"blob" and PATH.fullmatch(path), f"the branch holds something else than knowledges: {path[:120]}")
                blobs[path] = digest
        raw, at, result = self.git("cat-file", "--batch", data=b"".join(d + b"\n" for d in blobs.values())), 0, {}
        for path in blobs:
            end = raw.index(b"\n", at)
            size = int(raw[at:end].split()[2])
            result[path] = raw[end + 1:end + 1 + size]
            at = end + 2 + size
        return result

    def knowledges(self, commit):
        """Readable knowledges of a commit, then those set aside with their reason."""
        grouped, good, aside = {}, {}, {}
        for path, raw in (self.files(commit) if commit else {}).items():
            found = DOSSIER.fullmatch(path)
            if found and path == f"knowledges/{tree.dossier(found[1], tree.DEFAULT_DEPTH)}/{found[2]}":
                grouped.setdefault(found[1], {})[found[2]] = raw
        for identity, files in grouped.items():
            try:
                good[identity] = unpack(identity, files)
            except Later:
                raise  # Nothing changes, the next reception looks again.
            except Refused as reason:
                aside[identity] = str(reason)
        return good, aside

    def commit(self, parent, dossiers, message, *, pages=None):
        """Write one commit without any working copy. Pages are the reading copies that people browse on GitHub."""
        name = self.author("name", "OmniScenda " + self.origin)
        mail = self.author("email", self.origin + "@omniscenda.invalid")
        body = message.encode()
        out = [f"commit refs/exchange/next\ncommitter {name} <{mail}> {int(time.time())} +0000\ndata {len(body)}\n".encode(), body, b"\n"]
        out.append(f"from {parent}\n".encode() if parent else b"")
        for dossier in dossiers:
            base = f"knowledges/{tree.dossier(dossier.identity, tree.DEFAULT_DEPTH)}"
            # The page to browse stays until the forge computes the next one, so that no link breaks meanwhile.
            present = self.git("ls-tree", "-r", "-z", "--name-only", parent, "--", base + "/").decode().split("\0") if parent else []
            out += [f"D {name}\n".encode() for name in present if name and (dossier.withdrawn or not PAGE.fullmatch(name.removeprefix("knowledges/")))]
            for path, raw in sorted(dossier.files.items()):
                out += [f"M 100644 inline {base}/{path}\ndata {len(raw)}\n".encode(), raw, b"\n"]
        for path, raw in sorted((pages or {}).items()):
            out += [f"D knowledges/{path}\n".encode()] if raw is None else [f"M 100644 inline knowledges/{path}\ndata {len(raw)}\n".encode(), raw, b"\n"]
        self.git("fast-import", "--quiet", "--force", "--date-format=raw", data=b"".join(out))
        return self.tip("refs/exchange/next")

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
            present = Catalogue(shown, self.origin).dossiers()
            changed = []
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
        self.files(tip)
        return tip

    def join(self, tip):
        """Put what waits here on top of what was received. The first one on the branch stays, the other is kept aside."""
        waiting = self.waiting()
        theirs, unread = self.knowledges(tip)
        titles = {plain(d.title): key for key, d in theirs.items() if not d.withdrawn}
        ours, conflicts = [], []
        for key, mine in sorted(waiting.items()):
            other = theirs.get(key)
            twin = None if mine.withdrawn else titles.get(plain(mine.title))
            if key in unread:
                conflicts.append((mine, None, "the branch holds an edition that this application cannot read"))
            elif other and same(other, mine):
                continue
            elif other and not mine.withdrawn and not other.withdrawn and other.entry == mine.entry and other.meta["status"] == mine.meta["status"]:
                both = together(other, mine)  # The same text, with the links that each side found.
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
                ours.append(mine)
        for mine, other, reason in conflicts:
            self.set_aside(mine, other, reason)
        # Our links stay on every text that the other side did not change, even when it corrected the rest.
        done = {mine.identity for mine in ours} | {mine.identity for mine, _, _ in conflicts}
        for key, mine in self.knowledges(self.tip(LOCAL))[0].items():
            other = theirs.get(key)
            if other and key not in done and not mine.withdrawn and not other.withdrawn and mine.links and mine.links != other.links:
                both = linked(other, joined(other.links, kept(other.entry["article"], mine.links)))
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

    def receive(self):
        with self.held():
            tip = self.fetch()
            if tip is None:
                self.status(received=int(time.time()), problem=None)
                return False
            before = self.tip(LOCAL)
            commit, waiting, conflicts = self.join(tip)
            changed = self.switch(commit, dropped=conflicts)
            self.git("update-ref", LOCAL, commit)
            self.git("update-ref", REMOTE, tip)
            self.status(received=int(time.time()), problem=None, waiting=waiting, **(dict(waitingSince=self.status().get("waitingSince") or self.oldest() or int(time.time())) if waiting else dict(waitingSince=None)))
            sending = self.status().get("sending")
            if sending:
                arrived = self.git("rev-list", "--max-count=1", f"{sending}", f"^{tip}").strip() == b""
                self.status(sending=None, **(dict(sent=int(time.time()), sentCommit=sending) if arrived else {}))
            return changed or before != commit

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
        for _ in range(5):
            self.receive()
            with self.held():
                local, remote = self.tip(LOCAL), self.tip(REMOTE)
                if not local:
                    return 0
                count = len(self.waiting())
                if self.origin == "forge":
                    changes = self.pages(local)
                    local = self.commit(local, [], "Refresh the pages to browse", pages=changes) if changes else local
                if local == remote:
                    self.status(pagesOf=local)
                    return 0
                self.status(sending=local)
                try:
                    self.git("push", "-q", "--", self.remote, f"{local}:{LOCAL}", network=True)
                except Refused as reason:
                    self.status(problem=str(reason))
                    listed = self.git("ls-remote", "--", self.remote, LOCAL, network=True).split()
                    if listed and listed[0].decode() not in (local, remote):
                        continue
                    # The answer can be lost after the branch accepted the commit. The next reception confirms it.
                    raise
                listed = self.git("ls-remote", "--", self.remote, LOCAL, network=True).split()
                need(listed and listed[0].decode() == local, "the remote branch does not confirm the sending")
                self.git("update-ref", LOCAL, local)
                self.git("update-ref", REMOTE, local)
                self.status(sent=int(time.time()), sentCommit=local, sending=None, pagesOf=local, waiting=0, waitingSince=None, problem=None)
                return count
        raise Refused("the other side keeps sending, try later")

    def pages(self, commit):
        """What people browse on GitHub, computed by the forge alone. Only the differences travel, and an instance ignores them."""
        good, unread = self.knowledges(commit)
        last = Catalogue(self.current()).dossiers()
        # What the site refused to show is not shown here either. Its former page stays.
        refused = {key for key, d in good.items() if (key in last if d.withdrawn else key not in last or last[key].entry != d.entry)}
        kept = unread.keys() | refused
        used = {key: d for key, d in good.items() if key not in kept} | {key: last[key] for key in kept if key in last}
        _, source = assemble(used, tree.read(self.release / tree.PROJECT), contribution_link=False)
        places = {key: tree.dossier(key, tree.DEFAULT_DEPTH) for key, d in used.items() if not d.withdrawn}
        for key, place in places.items():
            if used[key].links.get("texts"):
                page = f"{place}/README.md"
                source[page] = browsed(source[page].decode(), used[key].entry["article"], used[key].links, written,
                                       lambda target: posixpath.relpath(f"{places[target]}/README.md", place) if target in places else None).encode()

        held = {name.removeprefix("knowledges/"): raw for name, raw in self.files(commit).items()}

        def ours(name):
            """Its own page stays as it is, or comes back from its last readable edition. Without any, the lists that name it stay too."""
            inside = DOSSIER.fullmatch("knowledges/" + name)
            return PAGE.fullmatch(name) and (inside[1] not in kept or name not in held if inside else unread.keys() <= last.keys())

        wanted = {name: raw for name, raw in source.items() if ours(name)}
        present = {name: raw for name, raw in held.items() if ours(name)}
        return {name: wanted.get(name) for name in wanted.keys() | present.keys() if wanted.get(name) != present.get(name)}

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
        with self.held():
            self.prepare()
            return self.switch(self.tip(LOCAL))

    def switch(self, commit, dropped=frozenset(), *, required=None):
        """Build the edition that joins the release, the one in use and the branch, then show it in one operation."""
        project, now = tree.read(self.release / tree.PROJECT), self.current()
        # The text that lost its title stays out, wherever a copy comes from, until a decision ends the conflict.
        hidden = {row["id"] for row in self.conflicts() if row["shown"] != row["id"]}
        inputs = tree.DELIVERY["sha"](tree.encode([BUILD, FORMAT, commit, sorted(hidden), tree.DELIVERY["sha"](tree.read(self.release / tree.MANIFEST)),
                                                   tree.DELIVERY["sha"](project)]))
        if required is None and self.status().get("inputs") == inputs and self.status().get("edition") == now.name:
            return False
        release = Catalogue(self.release)
        former = release if now == self.release else Catalogue(now)
        good, aside = self.knowledges(commit)
        hidden -= good.keys()
        # The edition in use comes first: it is what was accepted here. The losing text of a conflict no longer counts.
        chosen = {} if former is release else {key: d for key, d in (former.dossiers() | former.withdrawn).items() if key not in dropped | hidden}
        for source, rows in (("release", release.dossiers()), ("branch", good)):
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
                if allowed and (kept is None or not same(kept, dossier)) and source == "branch" and not dossier.withdrawn:
                    try:
                        assemble({key: dossier}, project)
                    except Later:
                        raise
                    except (Refused, KeyError, TypeError, ValueError, IndexError, AttributeError) as reason:
                        aside[key], allowed = f"it cannot be assembled: {str(reason)[:160]}", False
                if allowed:
                    chosen[key] = dossier
        gone = {key for key, d in chosen.items() if d.withdrawn}
        if required is not None:
            key = required.identity
            need(key in chosen and same(chosen[key], required), aside.get(key, "The completed edition cannot be shown."))
        lost = [key for key, (_, entry) in former.entries.items()
                if key not in gone | dropped | hidden and (key not in chosen or chosen[key].revision < entry["article"]["revision"])]
        need(not lost, "a knowledge would be lost: " + ", ".join(lost[:3]))
        files, _ = assemble(chosen, project)
        name = tree.DELIVERY["sha"](tree.DELIVERY["inventory"](files))[:24]
        edition = self.folder / "editions" / name
        if edition.is_dir() and tree.scan(edition) != files:
            need(edition != now, "the edition in use was changed on the disk")
            shutil.rmtree(edition)
        if not edition.is_dir():
            pending = self.folder / "editions" / f".{name}.pending"
            shutil.rmtree(pending, ignore_errors=True)
            pending.mkdir(mode=0o700)
            for path, raw in files.items():
                (pending / path).parent.mkdir(parents=True, exist_ok=True)
                (pending / path).write_bytes(raw)
            Catalogue(pending)
            self.read_by_the_site(pending)
            settle(pending)
            os.replace(pending, edition)
        if edition != now:
            if now != self.release:
                os.utime(now)  # Before the change, so that a cut never shortens the hour of its readers.
            write(self.folder / "current", (name + "\n").encode())
        self.status(edition=name, inputs=inputs, commit=commit, knowledges=len(chosen) - len(gone), aside=aside, switched=int(time.time()))
        self.clean(name)
        return edition != now

    def read_by_the_site(self, edition):
        """The code that serves the pages reads everything once. What it refuses is never shown."""
        try:
            done = sp.run(["php", str(RELEASE.parent / "bin/check-edition.php"), str(edition)], capture_output=True, text=True, timeout=NETWORK,
                          env={"PATH": os.environ.get("PATH", "/usr/bin:/bin")})
        except (OSError, sp.TimeoutExpired) as error:
            raise Later(f"the site could not read the new edition: {type(error).__name__}") from None
        if done.returncode not in (0, 1):
            raise Later(f"the check of the new edition was cut, code {done.returncode}")  # Killed or out of memory, it said nothing about the text.
        need(not done.returncode, "the site cannot read the new edition: " + (done.stderr.strip().splitlines() or ["failed"])[-1][:200])

    def clean(self, name):
        for path in (self.folder / "editions").iterdir():
            if path.name != name and time.time() - path.stat().st_mtime > KEPT and not path.is_symlink():
                shutil.rmtree(path, ignore_errors=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=("start", "receive", "send", "build", "status"))
    parser.add_argument("--index", type=Path, help="Index of the reference, for start only")
    parser.add_argument("--home", type=Path, help="Private instance. Default OS_PRIVATE_HOME")
    args = parser.parse_args()
    os.umask(0o077)
    try:
        exchange = Exchange(args.home, say=lambda text: print(text, flush=True))
        if args.action == "status":
            print(json.dumps(exchange.status(), ensure_ascii=False, indent=2))
        elif args.action == "start":
            print(f"STARTED with {exchange.start(tree.decode(tree.read(args.index)) if args.index else None)} knowledges")
        elif args.action == "send":
            print(f"SENT {exchange.send()} knowledges")
        else:
            changed = getattr(exchange, args.action)()
            print("CHANGED" if changed else "NOTHING NEW", exchange.current().name)
    except (Refused, OSError, KeyError) as reason:
        sys.exit(f"UNCHANGED: {reason}")


if __name__ == "__main__":
    main()

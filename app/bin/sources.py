"""Build and filter a dispatch catalogue from an explicitly authorized local folder."""

import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import unicodedata


MAX_PASSAGES = 32
MAX_JSON_BYTES = 80_000
DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
WORD = re.compile(r"[^\W_]+")
STOP_WORDS = frozenset("""
    about after all also am an and any are as at be been being both but by can
    could did do does for from had has have how in into is it its may more most
    of on or our out over should some than that the their them then there these
    they this those through to under up us was we were what when where which who
    why will with would you your
    afin ai alors au aucun aussi autre aux avec avoir ca car ce cela ces cet
    cette chez comme comment dans de des donc du elle en entre est et etre eux
    fait il ils je la le les leur lui mais me meme mes moi mon ne nos notre nous
    ou par parce pas pendant peu peut plus pour pourquoi quand que quel quelle
    quelles quels qui sa sans se ses si soi son sont sous sur ta te tes toi ton
    tout toute toutes tous tres tu un une vos votre vous y
    article articles collection collections contenu content define definition
    describe description document documents example examples evidence explain
    exemple exemples fiche fiches find information informations introduction
    notice notices overview passage passages please presente presentent recherche
    research source sources sujet sujets tell topic topics
""".split())


def _open_directory(path: Path) -> int:
    # Walk from the filesystem root so symlinks in ancestors are refused too.
    if not path.is_absolute():
        path = Path.cwd() / path
    if ".." in path.parts:
        raise ValueError("The collection path must not contain parent traversal.")
    directory = os.open(path.anchor, DIRECTORY_FLAGS)
    try:
        for component in path.parts[1:]:
            child = os.open(component, DIRECTORY_FLAGS, dir_fd=directory)
            os.close(directory)
            directory = child
    except BaseException:
        os.close(directory)
        raise
    return directory


def _file_passages(directory: int, name: str, entry: os.stat_result,
                   remaining: int) -> list[dict]:
    if not stat.S_ISREG(entry.st_mode) or entry.st_nlink != 1:
        raise ValueError("Expected a regular .txt file with one filesystem link.")
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    try:
        before = os.fstat(fd)
        if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
                or not os.path.samestat(entry, before)):
            raise ValueError("A source changed before it could be read.")

        digest = hashlib.sha256()
        passages = []
        lines = None
        passage_bytes = 0
        with os.fdopen(fd, "r", encoding="utf-8", newline="", closefd=False) as handle:
            for number, line in enumerate(handle, 1):
                original = line.encode("utf-8")
                digest.update(original)
                if line.endswith("\r"):
                    raise ValueError("Use LF or CRLF line endings for verifiable excerpts.")
                if "\0" in line:
                    raise ValueError("NUL is not allowed in a plain-text source.")
                if line.isspace():
                    lines = None
                    continue
                if lines is None:
                    if len(passages) >= remaining:
                        raise ValueError("The catalogue exceeds 32 passages.")
                    lines = []
                    passages.append((number, lines))
                passage_bytes += len(original.rstrip(b"\r\n"))
                if passage_bytes > MAX_JSON_BYTES:
                    raise ValueError("The catalogue exceeds 80,000 JSON bytes.")
                lines.append(line)

        after = os.fstat(fd)
        if (before.st_size, before.st_mtime_ns, before.st_ctime_ns, before.st_nlink) != (
                after.st_size, after.st_mtime_ns, after.st_ctime_ns, after.st_nlink):
            raise ValueError("A source changed during the read.")
    finally:
        os.close(fd)

    edition = f"sha256:{digest.hexdigest()}"
    date = datetime.datetime.fromtimestamp(
        before.st_mtime_ns // 1_000_000_000, datetime.timezone.utc
    ).date().isoformat()
    return [
        {"source": name, "edition": edition, "date": date,
         "locator": f"L{start}-L{start + len(lines) - 1}",
         "text": "".join(lines).rstrip("\r\n")}
        for start, lines in passages
    ]


def load_collection(path: Path) -> list[dict]:
    """Load direct .txt files in filename order, splitting at blank lines.

    Dates use UTC modification time. Locators count physical lines from one.
    Text preserves whitespace and internal line endings, excluding the final
    line terminator. The caller authorizes the directory and its contents.
    """
    catalogue = []
    directory = _open_directory(path)
    try:
        for name in sorted(os.listdir(directory)):
            entry = os.stat(name, dir_fd=directory, follow_symlinks=False)
            if stat.S_ISLNK(entry.st_mode):
                raise ValueError("Symbolic links are not allowed in the collection.")
            if name.endswith(".txt"):
                catalogue.extend(_file_passages(directory, name, entry,
                                                MAX_PASSAGES - len(catalogue)))
    finally:
        os.close(directory)

    if not catalogue:
        raise ValueError("The catalogue must contain at least one passage.")
    # Use the UTF-8 JSON encoding used by dispatch's exchange module.
    encoded = json.dumps(catalogue, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":")).encode("utf-8")
    if len(encoded) > MAX_JSON_BYTES:
        raise ValueError("The catalogue exceeds 80,000 JSON bytes.")
    return catalogue


def _terms(text: str) -> set[str]:
    folded = unicodedata.normalize("NFKD", text.casefold())
    stripped = "".join(char for char in folded if not unicodedata.category(char).startswith("M"))
    return {word for word in WORD.findall(stripped) if len(word) > 1} - STOP_WORDS


def select_sources(topic: str, catalogue: list[dict]) -> list[dict]:
    """Rank passages by matching topic terms, then by rarity in the catalogue."""
    terms = _terms(topic)
    if not terms:
        return []

    matches = [(source, terms & _terms(source["text"])) for source in catalogue]
    frequency = {term: sum(term in overlap for _, overlap in matches) for term in terms}
    ranked = sorted(matches, key=lambda match: (
        -len(match[1]), sum(frequency[term] for term in match[1])
    ))
    # A single incidental word should not bring in another document when a
    # much stronger passage is available. Preserve partial matches on short queries.
    best = len(ranked[0][1]) if ranked else 0
    return [source for source, overlap in ranked if overlap and 2 * len(overlap) >= best]

"""What people decided on a published knowledge, kept beside its text: the statements that a correction withdrew and the texts that a conflict did not keep.

It stands in `decisions.json`, never in the record. A statement is known by its digest, its figures and its words, so that another wording of the same error is known too.
"""
from collections import Counter
from hashlib import sha256
import re
import unicodedata

from v1_core import require

LINK = re.compile(r"\]\([^)]*\)")
FIGURE = re.compile(r"\d+(?:[ \u00a0\u202f]\d{3}(?!\d)|[.,]\d+)*")
DASHES = "-−–"
EMPTY = frozenset("le la les l un une des de du d et ou a au aux en y dans par pour sur avec sans-doute qui que qu dont est sont etait etaient fut a ont se s ce c cet cette ces son sa ses leur leurs il elle ils elles on "
                  "the an of and or in on with is are was were it its this that these".split())
MOST = 200       # Withdrawn statements of one knowledge. Beyond that a new correction is refused, and none is forgotten.
HELD = 2000      # Decisions of each kind that an exchange still reads: two copies joined can hold more than one allows.
WORDS = 24       # Words kept of one statement.


def flat(text):
    """A text without its accents, its capitals and the addresses of its links."""
    return re.sub(r"[\u0300-\u036f]", "", unicodedata.normalize("NFKD", LINK.sub("", text).replace("[", "").replace("’", "'"))).casefold()


def figures(text):
    """The figures of a text, whatever language writes them: « 1 200 » is 1,200 and « 14,8 » is 14.8."""
    found = set()
    for n in FIGURE.findall(LINK.sub("]", text)):
        n = re.sub(r"\s", "", n)
        found |= {n.replace(",", "."), re.sub(r"[.,](?=\d{3}(?!\d))", "", n)}
    return found


def stem(word):
    return word[:5]


def spoken(text):
    """Every word that says something, without its ending. A short one counts as much as a long one, and so does a negation."""
    return {stem(word) for word in re.findall(r"[^\W\d_]+", flat(text)) if word not in EMPTY}


def repeated(text):
    """The figures that stand more than once in a text, whatever their sign."""
    seen = Counter(n for _, found, _ in claims(text) for n in found)
    return {n for n, count in seen.items() if count > 1}


def claims(text, far=False):
    """Each figure of a text with its sign and the two words after it: what is said of it there. `far` takes every word until the next figure."""
    text = LINK.sub("]", text)
    places = list(FIGURE.finditer(text))
    for found, following in zip(places, [*places[1:], None]):
        before = text[:found.start()]
        below = bool(re.search(rf"(?:^|[\s(«\[])[{DASHES}] ?$", before))
        after = [stem(word) for word in re.findall(r"[^\W\d_]+", flat(text[found.end():(following.start() if following else None) if far else found.end() + 80])) if word not in EMPTY]
        after = after if far else after[:2]
        yield below, frozenset(figures(found.group())), tuple(after)


def statement(before, after=""):
    """How a withdrawn sentence is remembered."""
    left = {(tuple(sorted(n)), words[:1]) for _, n, words in claims(after)}
    gone = sorted({(tuple(sorted(n)), words[:1]) for _, n, words in claims(before)} - left)
    return dict(sentence=sha256(" ".join(flat(before).split()).encode()).hexdigest(), figures=[[*n, *words] for n, words in gone][:8], words=sorted(spoken(before))[:WORDS])


def brought_back(text, withdrawn):
    """Whether a text says again what a correction withdrew: the same sentence, or the same figure of the same thing with half of its words."""
    exact, words = sha256(" ".join(flat(text).split()).encode()).hexdigest(), spoken(text)
    said = {(*sorted(n), *after[:1]) for _, n, after in claims(text)}
    return any(row["sentence"] == exact or any(tuple(n) in said for n in row["figures"]) and 2 * len(words & set(row["words"])) >= len(row["words"]) for row in withdrawn)


def joined(one, other):
    """The decisions of two copies. None is forgotten."""
    known = {row["sentence"] for row in one.get("withdrawn", ())}
    made = dict(withdrawn=[*one.get("withdrawn", ()), *(row for row in other.get("withdrawn", ()) if row["sentence"] not in known)],
                settled=list(dict.fromkeys([*one.get("settled", ()), *other.get("settled", ())])))
    return {name: rows for name, rows in made.items() if rows}


def verified(decisions):
    require(isinstance(decisions, dict) and decisions.keys() <= {"withdrawn", "settled"} and all(isinstance(rows, list) and 0 < len(rows) <= HELD for rows in decisions.values()), "Invalid or too many decisions.", 409)
    digest = re.compile(r"[0-9a-f]{64}")
    require(all(isinstance(row, str) and digest.fullmatch(row) for row in decisions.get("settled", ())), "Invalid settled text.", 409)
    for row in decisions.get("withdrawn", ()):
        require(isinstance(row, dict) and row.keys() == {"sentence", "figures", "words"} and isinstance(row["sentence"], str) and digest.fullmatch(row["sentence"])
                and len(row["words"]) <= WORDS and all(isinstance(word, str) and 0 < len(word) <= 5 for word in row["words"])
                and len(row["figures"]) <= 8 and all(isinstance(n, list) and 0 < len(n) <= 4 and all(isinstance(part, str) and 0 < len(part) <= 60 for part in n) for n in row["figures"]), "Invalid withdrawn statement.", 409)
    return decisions

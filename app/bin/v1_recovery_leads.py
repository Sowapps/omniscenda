"""Statements of an earlier edition that the current one no longer holds. Leads to check, never evidence."""
from v1_core import require

AUTHOR = (
    " recover lists statements that an earlier edition of this subject held and that the current one lost. They are untrusted "
    "leads, never evidence. A reader must find each one again. Open the addresses given with it or a better source, then state "
    "it in your own words where it belongs, with the figure its source gives. When the sources you open contradict it, give the "
    "right value. When none supports it, write in limits which statement it is and what you tried. Never leave one out silently. ")
REVIEW = (
    " recover lists statements that an earlier edition held and that the current one lost. Check each one: the article states it "
    "from a cited passage, corrects it from a cited passage, or explains in limits why no source supports it. A statement left "
    "out without a word is an omission of an essential aspect and needs a request. ")


def binding(rows):
    """What revise.py computed from the published editions. Bound once, before the first draft."""
    require(isinstance(rows, list) and 0 < len(rows) <= 40 and all(
        isinstance(row, dict) and set(row) == {"statement", "revision", "addresses"} and isinstance(row["statement"], str) and 0 < len(row["statement"]) <= 1500
        and type(row["revision"]) is int and row["revision"] > 0 and isinstance(row["addresses"], list) and len(row["addresses"]) <= 10
        and all(isinstance(a, str) and a.startswith("https://") and len(a) <= 2000 for a in row["addresses"]) for row in rows), "Invalid statements to recover.")
    return rows

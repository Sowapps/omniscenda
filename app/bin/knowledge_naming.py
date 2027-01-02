"""Public navigation terms supported by the same cited opening as the page."""
from hashlib import sha256
import re
import unicodedata


def proof(record):
    return sha256((record["title"] + "\n" + record["lead"][:320]).encode()).hexdigest()


def validate(naming, record):
    if not (isinstance(naming, dict) and naming.keys() == {"proof", "title", "fr", "en"}
            and record.get("lang") == "fr" and record.get("type") == "Article"
            and record.get("leadRefs") and record["lead"][:320].strip() and naming["proof"] == proof(record)):
        raise ValueError("Missing or stale naming evidence")
    for field in ("fr", "en", "title"):
        label = naming[field]
        if (not isinstance(label, str) or not label or label.strip() != label
                or len(label) > (160 if field == "title" else 63)
                or not any(c.isalpha() or field == "title" and c.isnumeric() for c in label)
                or any(unicodedata.category(c).startswith("C") or c in "\u2028\u2029/<>\\" for c in label)
                or re.search(r"(?:article|subject)-[0-9a-f]{24}", label, re.I)
                or field != "title" and (label.lower() != label or label in ("article", "subject", "sujet", "unknown", "inconnu"))):
            raise ValueError("Invalid navigation term")

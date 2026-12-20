"""Prepare initial Workflow records from already qualified research inputs."""

from datetime import datetime
import re
import unicodedata
from urllib.parse import urlsplit


_DRAFT_FIELDS = (
    "subject", "subject_title", "subject_type", "predicate", "claim", "evidence",
    "locator", "uncertainty",
)
_PASSAGE_FIELDS = ("id", "url", "title", "publisher", "edition", "retrieved", "locator", "text")
_USES = {"discover", "store", "model", "read", "reference", "quote", "export"}
_REQUIRED_USES = {"store", "read", "reference"}
_UNKNOWN_LABELS = {"", "unknown", "inconnu", "unspecified", "non precise", "n a"}
_NO_RESERVATION = {
    "none", "no uncertainty", "no reservations", "no reservations noted",
    "aucune", "aucune incertitude", "aucune reserve", "aucune reserve identifiee",
    "aucune reserve n a ete relevee dans ce passage", "aucune reserve relevee",
    "aucune reserve dans ce passage", "aucune reserve relevee dans ce passage",
}
_BAD_CHARACTERS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]")
_RETRIEVED = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
)


def _text(value, limit, *, empty=False):
    return (isinstance(value, str) and not _BAD_CHARACTERS.search(value)
            and len(value.encode("utf-8")) <= limit
            and (empty or any(not char.isspace() and unicodedata.category(char)[0] != "C"
                              for char in value)))


def _words(text):
    return re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold())


def _identity(text):
    plain = "".join(char for char in unicodedata.normalize("NFKD", text)
                    if not unicodedata.combining(char))
    return " ".join(_words(plain))


def _uses(value):
    return isinstance(value, list) and all(isinstance(use, str) and use in _USES for use in value)


def _capture_date(passage):
    url = passage["url"]
    if any(char.isspace() or unicodedata.category(char)[0] == "C" for char in url) or "\\" in url:
        return None
    try:
        parts = urlsplit(url)
        if (parts.scheme != "https" or not parts.hostname or parts.username is not None
                or parts.port not in (443, None)):
            return None
        retrieved = passage["retrieved"]
        if not _RETRIEVED.fullmatch(retrieved):
            return None
        # Preserve the source's capture day, even for an offset crossing midnight in UTC.
        return datetime.fromisoformat(retrieved.replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        return None


def _contains_excerpt(text, excerpt):
    """Mirror ResearchWork's whole-excerpt and eleven-word checks."""
    words = _words(text)
    if not words:
        return False
    phrase = " " + " ".join(words) + " "
    original = " " + " ".join(excerpt) + " "
    return original in phrase or any(
        " " + " ".join(words[index:index + 11]) + " " in original
        for index in range(len(words) - 10)
    )


def propose(draft, passage, decision, candidates, *, lang="fr") -> dict:
    """Return eligible, duplicate or deferred, with a reason in French or English.

    The caller supplies the preflighted passage, current effective qualified
    decision for that exact passage, and current collision and relation candidates.
    Keep the original draft and passage in the authorized review context, including
    structured metadata and any unresolved uncertainty. Workflow has no fields
    for metadata, type or an independent evidence verdict. This bridge leaves
    policy expiry, source holds, current heads, claim support and identity beyond
    title/type comparison to the service and independent reviewers.
    """
    def result(status, french, english):
        return {"status": status, "reason": french if lang == "fr" else english}

    if lang not in ("fr", "en"):
        return result("deferred", "", "Choose French (fr) or English (en).")
    if not isinstance(draft, dict) or not all(_text(draft.get(key), 1024) for key in _DRAFT_FIELDS):
        return result("deferred", "Le rapport de soumission est incomplet ou invalide.",
                      "The submission report is incomplete or invalid.")
    if draft["subject"] != "new":
        return result("deferred", "Seule une création explicite de sujet est admissible ici.",
                      "This path requires an explicit new subject.")

    if not isinstance(passage, dict) or not all(
        _text(passage.get(key), 10000 if key == "text" else 2048) for key in _PASSAGE_FIELDS
    ):
        return result("deferred", "Le passage est incomplet ou invalide.",
                      "The passage is incomplete or invalid.")
    metadata = passage.get("metadata", {})
    if (not isinstance(metadata, dict)
            or not all(isinstance(key, str) and isinstance(value, str)
                       for key, value in metadata.items())):
        return result("deferred", "Les métadonnées doivent être un objet plat de chaînes.",
                      "Metadata must be a flat object of strings.")
    date = _capture_date(passage)
    if date is None or not re.fullmatch(r"[a-fA-F0-9]{64}", passage["edition"]):
        return result("deferred", "L’URL, la date de collecte ou l’édition du passage est invalide.",
                      "The passage URL, capture date or edition is invalid.")
    if draft["evidence"] != passage["id"] or draft["locator"] != passage["locator"]:
        return result("deferred", "Le rapport désigne un autre passage ou repère.",
                      "The report cites a different passage or locator.")

    if not isinstance(decision, dict) or decision.get("verdict") != "allow":
        return result("deferred", "Une décision favorable sur la source est requise.",
                      "An affirmative source decision is required.")
    edition = passage["edition"].lower()
    decision_edition = decision.get("edition", edition)
    if (decision.get("evidence", passage["id"]) != passage["id"]
            or not isinstance(decision_edition, str) or decision_edition.lower() != edition):
        return result("deferred", "La décision doit porter sur ce passage et cette édition.",
                      "The decision must apply to this passage and edition.")
    permitted = decision.get("permitted_uses")
    restrictions = decision.get("restrictions", [])
    if not _uses(permitted) or not _uses(restrictions):
        return result("deferred", "Les permissions ou restrictions de la source ne sont pas interprétables.",
                      "Source permissions or restrictions cannot be interpreted.")
    effective = set(permitted) - set(restrictions)
    if not _REQUIRED_USES <= effective:
        return result("deferred", "La conservation, la lecture et la référence doivent être autorisées.",
                      "Storage, reading and referencing must all be permitted.")

    title = draft["subject_title"].strip()
    title_key = _identity(title)
    type_key = _identity(draft["subject_type"])
    if title_key in _UNKNOWN_LABELS or type_key in _UNKNOWN_LABELS:
        return result("deferred", "Le titre et le type du nouveau sujet doivent être identifiables.",
                      "The new subject needs an identifiable title and type.")
    if _identity(draft["uncertainty"]) not in _NO_RESERVATION:
        return result("deferred", "Une réserve du rapport reste à examiner avant soumission.",
                      "A reservation in the report requires review before submission.")
    if not isinstance(candidates, list):
        return result("deferred", "Un instantané des sujets candidats est requis.",
                      "A current subject candidate snapshot is required.")
    known_ids = set()
    collisions = []
    for candidate in candidates:
        if not isinstance(candidate, dict) or not all(
            _text(candidate.get(key), 5000) for key in ("id", "title", "type")
        ):
            return result("deferred", "L’instantané contient un sujet candidat invalide.",
                          "The candidate snapshot contains an invalid subject.")
        identifier = candidate["id"]
        if identifier in known_ids or identifier != identifier.strip():
            return result("deferred", "L’instantané contient un identifiant répété ou invalide.",
                          "The candidate snapshot contains a repeated or invalid ID.")
        known_ids.add(identifier)
        if _identity(candidate["title"]) == title_key:
            collisions.append(_identity(candidate["type"]))
    if collisions == [type_key]:
        return result("duplicate", "Un sujet de même titre et type existe déjà. Identité à vérifier.",
                      "A subject with the same title and type already exists. Verify identity.")
    if collisions:
        return result("deferred", "Le titre correspond à un homonyme qui reste à distinguer.",
                      "A subject with the same title still needs to be disambiguated.")

    relation = draft.get("relation", "")
    if (not _text(relation, 5000, empty=True) or relation != relation.strip()
            or (relation and relation not in known_ids)):
        return result("deferred", "La relation doit désigner exactement un sujet candidat actuel.",
                      "The relation must identify exactly one current candidate.")

    claim = draft["predicate"].strip() + ": " + draft["claim"].strip()
    description = draft.get("description", claim)
    if not _text(description, 100000):
        return result("deferred", "La description est invalide.", "The description is invalid.")
    description = description.strip()
    if "quote" in effective:
        quote = passage["text"].strip()
        if not _text(quote, 5000):
            return result("deferred", "L’extrait dépasse le format de la procédure d’admission.",
                          "The excerpt exceeds the admission record format.")
    else:
        excerpt = _words(passage["text"])
        if not excerpt or any(_contains_excerpt(value, excerpt) for value in (title, description, claim)):
            return result("deferred", "La formulation reprend un extrait sans droit de citation.",
                          "The proposed wording reproduces an excerpt without quotation rights.")
        quote = ("Aucun extrait reproduit." if lang == "fr" else "No source excerpt reproduced.")
        if any(quote in value for value in (title, description, claim)):
            return result("deferred", "La mention réservée aux extraits figure dans le texte proposé.",
                          "The reserved excerpt notice appears in the proposed wording.")

    response = result("eligible", "Dossier prêt à être soumis pour examen indépendant.",
                      "Record ready for submission for independent review.")
    response["record"] = {
        "id": "", "title": title, "description": description, "claim": claim, "date": date,
        "source": passage["url"], "edition": edition,
        "locator": passage["locator"].strip(), "quote": quote, "relation": relation,
    }
    return response

"""Prepare a catalogue relation for independent review.

Pass the selected BnF or Mérimée adapter passage with its completed publisher,
the local identity candidates (id, title, type, lang), and the standard new-subject
draft. The draft must cite the passage ID and locator, repeat its exact title
and identify either the credited person or the exact ISO protection date.
Use ``none`` for uncertainty and for a relation with no preselected target.

An eligible result carries relation, dependency and role. A dependency is
present only for ``candidate:person`` and gives the BnF authority number as
both authority and the value of the bnf_authority_id claim. Its locator refers
to the bibliographic credit, where BnF attests the link to the authority record.
A deferred result carries a stable reason code. Candidates may carry authority,
record IDs, edition digests and availability. A display name alone cannot bind
a contributor.
"""

from datetime import date
import re
import unicodedata


_DRAFT = ("subject", "subject_title", "subject_type", "predicate", "claim", "evidence",
          "locator", "uncertainty", "description", "relation")
_CANDIDATE = ("id", "title", "type", "lang")
_PASSAGE = ("id", "title", "publisher", "url", "text", "locator")
_ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]*")
_CREDIT = re.compile(r"(7[01][012]\[[1-9][0-9]*\]): (.+) — (.+)")
_AUTHORITY = re.compile(r"(?:FRBNF)?[0-9]{8,15}")
_PERSON = {"person", "personne", "personne physique", "auteur", "autrice", "author",
           "artist", "artiste", "musicien", "musicienne", "musician",
           "composer", "compositeur", "compositrice", "musicien et auteur-compositeur"}
_AUTHOR = {"auteur", "autrice", "auteur du texte", "autrice du texte", "author",
           "written by", "écrit par", "écrite par"}
_COMPOSER = {"composer", "compositeur", "compositrice", "composed by", "composé par", "composée par"}
_BOOK = {"book", "livre", "ouvrage"}
_SCORE = {"score", "partition", "musical score", "partition musicale"}
_RECORDING = {"recording", "sound recording", "musical sound recording",
              "non-musical sound recording", "enregistrement", "enregistrement sonore",
              "enregistrement musical", "enregistrement sonore musical", "album",
              "album studio", "studio album", "single", "45 tours"}
_WORK_TYPES = {
    "book": _BOOK, "score": _SCORE, "recording": _RECORDING,
    "song": {"song", "chanson"},
    "film": {"film", "documentary film", "film documentaire"},
    "mix": {"album mix", "single mix", "mixage de l’album", "mixage de l'album", "mixage du single"},
}
_MATERIAL = {"text": "book", "printed music": "score", "manuscript music": "score"}
_MONUMENT = {"monument", "historic monument", "monument historique", "building", "bâtiment", "édifice"}
_PROTECTION = {
    "inscription": ("inscrit MH", {"inscription au titre des monuments historiques",
                                   "registration as a historic monument"}),
    "classification": ("classé MH", {"classement au titre des monuments historiques",
                                     "classification as a historic monument"}),
}


def _strings(row, keys):
    return isinstance(row, dict) and all(
        isinstance(row.get(key), str) and row[key].strip() for key in keys
    )


def _label(value):
    return " ".join(unicodedata.normalize("NFC", value.lower()).split())


def _collision_key(value):
    plain = "".join(char for char in unicodedata.normalize("NFKD", value.casefold())
                    if unicodedata.category(char) not in {"Mn", "Mc", "Me"})
    return tuple(re.findall(r"[^\W_]+", plain))


def _defer(reason):
    return {"status": "deferred", "reason": reason}


def _eligible(draft, relation, role, dependency=None):
    if draft["relation"] not in ("none", relation):
        return _defer("conflicting-draft-relation")
    return {"status": "eligible", "relation": relation, "dependency": dependency, "role": role}


def _heritage(passage, metadata, candidates, draft):
    reference = passage["id"]
    locator = f"Mérimée {reference}, colonne Date_et_typologie_de_la_protection"
    if (re.fullmatch(r"PA[0-9A-Z]{8}", reference) is None
            or metadata.get("reference") != reference
            or passage["locator"] not in (locator, locator + ", Commune_forme_editoriale")
            or passage["url"] != "https://pop.culture.gouv.fr/notice/merimee/" + reference):
        return _defer("invalid-heritage-reference")
    if _label(draft["subject_type"]) not in _MONUMENT:
        return _defer("unsupported-subject-type")
    day = metadata.get("protection_date", "")
    protection = _PROTECTION.get(metadata.get("protection_type"))
    try:
        valid_day = date.fromisoformat(day).isoformat() == day
    except ValueError:
        valid_day = False
    if not valid_day or protection is None:
        return _defer("unverified-protection-event")
    marker, predicates = protection
    event = day.replace("-", "/") + r"\s*:\s*" + marker
    expected = re.escape(passage["title"]) + r"\nDate et typologie de la protection : \s*" + event
    if re.fullmatch(expected + r"\s*", passage["text"]) is None:
        return _defer("unverified-protection-event")
    predicate = _label(draft["predicate"])
    predicate = re.sub(r"^date (?:d['’]|de |of )?", "", predicate)
    if predicate not in predicates or draft["claim"] != day:
        return _defer("protection-claim-mismatch")
    targets = [row for row in candidates if _label(row["title"]) == "monument"
               and _label(row["type"]) in {"concept", "concept patrimonial"}]
    if len(targets) != 1:
        return _defer("unresolved-monument-concept")
    return _eligible(draft, targets[0]["id"], "instance_of")


def _name_forms(name):
    forms = {_label(name)}
    parts = name.split(", ")
    if len(parts) == 2 and all(parts):
        surname, given = parts
        forms.add(_label(given + " " + surname))
    return forms


def _authority(value):
    return value.removeprefix("FRBNF") if isinstance(value, str) and _AUTHORITY.fullmatch(value) else ""


def _work_collision(passage, candidates, kind):
    edition = passage.get("edition", "").lower()
    for row in candidates:
        if _label(row["type"]) not in _PERSON and (
            passage["id"] in row.get("records", ()) or edition in row.get("editions", ())
        ):
            return "existing-bnf-record"
        if _collision_key(row["title"]) == _collision_key(passage["title"]):
            other = next((name for name, types in _WORK_TYPES.items() if _label(row["type"]) in types), "")
            if not other or other == kind:
                return "existing-subject-title"
    return ""


def _bnf(passage, metadata, candidates, draft):
    ark = passage["id"]
    if (re.fullmatch(r"ark:/12148/cb[0-9]{8}[0-9a-z]", ark) is None
            or metadata.get("ark") != ark
            or passage["url"] != "https://catalogue.bnf.fr/" + ark
            or metadata.get("attribution_source", "").upper() not in {"BNF", "FR-751131015"}):
        return _defer("invalid-bnf-reference")

    lines = passage["text"].splitlines()
    title = next((match[1] for line in lines
                  if (match := re.fullmatch(r"200\[[1-9][0-9]*\]: \$a (.+?)(?: \$[ehi] .*)?", line))), "")
    if unicodedata.normalize("NFC", title) != unicodedata.normalize("NFC", passage["title"]):
        return _defer("unverified-bnf-title")
    material = [line.removeprefix("leader/06: ") for line in lines if line.startswith("leader/06: ")]
    kind = _MATERIAL.get(material[0]) if len(material) == 1 else None
    title_type = _label(draft["subject_type"])
    if kind == "book" and title_type in _BOOK:
        role_code, role, predicates = "070", "written_by", _AUTHOR
    elif kind == "score" and title_type in _SCORE:
        role_code, role, predicates = "230", "composed_by", _COMPOSER
    else:
        return _defer("unsupported-bnf-material")
    if _label(draft["predicate"].replace("_", " ")) not in predicates:
        return _defer("contributor-role-mismatch")
    if reason := _work_collision(passage, candidates, kind):
        return _defer(reason)

    credits = []
    for line in lines:
        credit = _CREDIT.fullmatch(line)
        if credit is None:
            continue
        location, name, roles = credit.groups()
        codes = re.findall(r"(?:^|, )[^(),]+ \(([0-9]{3})\)(?=, |$)", roles)
        if role_code in codes and _label(draft["claim"]) in _name_forms(name):
            credits.append((location, name))
    if len(credits) != 1 or not credits[0][0].startswith("70"):
        return _defer("unresolved-person-credit")
    location, name = credits[0]
    if not any(char.isalpha() for char in name):
        return _defer("unresolved-person-credit")
    if (not passage["locator"].startswith("UNIMARC ")
            or location not in passage["locator"].removeprefix("UNIMARC ").split(", ")):
        return _defer("unverified-credit-locator")

    names = _name_forms(name)
    possible_names = {_collision_key(form) for form in names}
    field = location + "$3"
    authority = metadata.get(field, "")
    canonical = _authority(authority)
    if not canonical:
        return _defer("unverified-contributor-authority")

    matches = [row for row in candidates if _authority(row.get("authority")) == canonical]
    if matches:
        if len(matches) != 1:
            return _defer("unresolved-contributor-identity")
        row = matches[0]
        if not names & _name_forms(row["title"]) or _label(row["type"]) not in _PERSON:
            return _defer("unresolved-contributor-identity")
        if not row.get("available", True):
            return _defer("contributor-unavailable")
        return _eligible(draft, row["id"], role)

    for row in candidates:
        kind = _label(row["type"])
        if not any(kind in types for types in _WORK_TYPES.values()) and (
            possible_names.intersection(_collision_key(form) for form in _name_forms(row["title"]))
        ) and (kind not in _PERSON or not _authority(row.get("authority"))):
            return _defer("unresolved-contributor-identity")
    dependency = {
        "title": name,
        "type": "person",
        "description": "Person credited in the BnF General Catalogue.",
        "predicate": "bnf_authority_id",
        "claim": authority,
        "authority": authority,
        "locator": f"UNIMARC {location}, {field}",
    }
    return _eligible(draft, "candidate:person", role, dependency)


def build(passage, candidates, draft) -> dict:
    """Return a relation preview from in-memory inputs without mutating them."""
    if (not _strings(draft, _DRAFT) or draft["subject"] != "new"
            or _label(draft["uncertainty"]) != "none"):
        return _defer("invalid-new-subject-draft")
    if not _strings(passage, _PASSAGE) or not isinstance(passage.get("edition", ""), str):
        return _defer("invalid-passage")
    metadata = passage.get("metadata")
    if not isinstance(metadata, dict) or not all(isinstance(value, str) for value in metadata.values()):
        return _defer("invalid-source-metadata")
    if draft["evidence"] != passage["id"] or draft["locator"] != passage["locator"]:
        return _defer("passage-binding-mismatch")
    if unicodedata.normalize("NFC", draft["subject_title"]) != unicodedata.normalize("NFC", passage["title"]):
        return _defer("subject-title-mismatch")
    if not isinstance(candidates, list) or not all(
        _strings(row, _CANDIDATE) and _ID.fullmatch(row["id"]) for row in candidates
    ):
        return _defer("invalid-candidate-list")
    if any(not isinstance(row.get("available", True), bool)
           or any(not isinstance(row[key], list) or not all(isinstance(value, str) for value in row[key])
                  for key in ("records", "editions") if key in row)
           for row in candidates):
        return _defer("invalid-candidate-list")
    if len({row["id"] for row in candidates}) != len(candidates):
        return _defer("duplicate-candidate-id")
    publisher = passage["publisher"].split(" · ", 1)[0]
    if publisher == "Ministère de la Culture":
        if any(_collision_key(row["title"]) == _collision_key(passage["title"]) for row in candidates):
            return _defer("existing-subject-title")
        return _heritage(passage, metadata, candidates, draft)
    if publisher == "Bibliothèque nationale de France":
        return _bnf(passage, metadata, candidates, draft)
    return _defer("unsupported-publisher")

"""Discover dated protection events in the Ministry of Culture's open dataset."""

import argparse
from datetime import date, datetime, timezone
from hashlib import sha256
from http.client import HTTPException, HTTPSConnection
import json
import re
from time import monotonic
import unicodedata
from urllib.parse import urlencode


API_HOST = "tabular-api.data.gouv.fr"
NOTICE_URL = "https://pop.culture.gouv.fr/notice/merimee/"
PUBLISHER = "Ministère de la Culture"
TITLE = "Titre_editorial_de_la_notice"
PROTECTION = "Date_et_typologie_de_la_protection"
UPDATED = "Date_de_la_derniere_mise_a_jour"
COLUMNS = ("Reference", TITLE, PROTECTION, UPDATED)
CITY = "Commune_forme_editoriale"
MAX_RESULTS = 3
MAX_BYTES = 16_384
TIMEOUT = 4
REFERENCE = re.compile(r"PA[0-9A-Z]{8}")
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
EVENT = re.compile(r"([0-9]{4}/[0-9]{2}/[0-9]{2})\s*:\s*(inscrit MH|classé MH)")
NAME = re.compile(r"[\w .,'’()&\-–œŒ]+")
QUOTED_TITLE = re.compile(r'«\s*([^«»]+?)\s*»|"([^"]+)"')
FRENCH_START = re.compile(
    r"^(?:quand|en quelle année|à quelle date)\s+(?:(?:est|a été)\s+)?"
    r"(?:(?:le|la|les)\s+|l['’])?", re.IGNORECASE,
)
FRENCH_END = re.compile(
    r"\s+(?:(?:a-t-(?:il|elle)|ont-(?:ils|elles)|a|ont)\s+été\s+"
    r"|(?:est|sont)(?:-(?:il|elle|ils|elles))?\s+)"
    r"(?:inscrit|classé)e?s?(?:\s+.*)?$",
    re.IGNORECASE,
)
ENGLISH_QUESTION = re.compile(
    r"^when\s+(?:was|were)\s+(?:the\s+)?(.+?)\s+(?:listed|registered|protected|classified)"
    r"(?:\s+.*)?$", re.IGNORECASE,
)


class DiscoveryError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _title_from_topic(topic: str) -> str:
    if not isinstance(topic, str) or not 1 <= len(topic) <= 500:
        raise DiscoveryError("invalid_topic", "Provide a bounded title or a protection question.")
    question = unicodedata.normalize("NFC", " ".join(topic.split())).rstrip(" ?")
    quoted = QUOTED_TITLE.findall(question)
    if len(quoted) == 1:
        title = next(value for value in quoted[0] if value)
    elif english := ENGLISH_QUESTION.fullmatch(question):
        title = english[1]
    elif FRENCH_START.match(question):
        title, removed = FRENCH_END.subn("", FRENCH_START.sub("", question))
        if not removed:
            title = ""
    else:
        title = question if "?" not in topic else ""
    title = title.strip()
    if (
        not 3 <= len(title) <= 120 or not NAME.fullmatch(title)
        or not any(character.isalpha() for character in title)
        or REFERENCE.fullmatch(title.upper())
    ):
        raise DiscoveryError("unsupported_topic", "Provide the monument's French title, optionally in quotes.")
    return title


def _location(topic: str) -> tuple[str, str]:
    title = _title_from_topic(topic)
    question = unicodedata.normalize("NFC", " ".join(topic.split())).rstrip(" ?")
    quoted = QUOTED_TITLE.search(question)
    if quoted:
        # Preserve internal particles, including a capitalized proper name.
        tail = FRENCH_END.sub("", question[quoted.end():]).strip(" ,")
        place = re.fullmatch(r"(?:(?:située?|localisée?) )?(?:à|de) (.+)", tail)
        if place and not NAME.fullmatch(place[1]):
            raise DiscoveryError("unsupported_topic", "Invalid municipality.")
        return title, place[1] if place else ""
    place = re.fullmatch(r"(.{3,}) (?:à|de) ((?:La |Le |Les )?[A-ZÀ-ÖØ-Þ][\w’' -]+)", title)
    return place.groups() if place else (title, "")


def _fetch(query: str, limit: int, resource: str, city: str) -> object:
    columns = (*COLUMNS, CITY) if city else COLUMNS
    fields = {f"{TITLE}__contains": query, "columns": ",".join(columns), "page_size": limit}
    if city:
        fields[f"{CITY}__contains"] = city
    parameters = urlencode(fields)
    connection = HTTPSConnection(API_HOST, timeout=TIMEOUT)
    deadline = monotonic() + TIMEOUT
    try:
        connection.request("GET", f"/api/resources/{resource}/data/?{parameters}", headers={
            "Accept": "application/json",
            "User-Agent": "Universal-Knowledge/heritage",
        })
        with connection.getresponse() as response:
            if 300 <= response.status < 400:
                raise DiscoveryError("redirect", f"HTTP {response.status} from {API_HOST}; redirects are refused.")
            if response.status != 200:
                raise DiscoveryError("http_error", f"HTTP {response.status} from {API_HOST}.")
            content_type = response.headers.get_content_type()
            encoding = response.getheader("Content-Encoding", "identity").lower()
            if content_type != "application/json" or encoding != "identity":
                raise DiscoveryError("content_type", "Expected an uncompressed JSON response.")
            if response.length is not None and response.length > MAX_BYTES:
                raise DiscoveryError("response_size", "The response exceeds the metadata size limit.")
            body = bytearray()
            while True:
                if monotonic() >= deadline:
                    raise TimeoutError("The heritage response exceeded its time budget.")
                chunk = response.read1(MAX_BYTES + 1 - len(body))
                if len(body) + len(chunk) > MAX_BYTES:
                    raise DiscoveryError("response_size", "The response exceeds the metadata size limit.")
                if not chunk:
                    break
                body.extend(chunk)
            if response.length:
                raise DiscoveryError("incomplete_response", "The response ended before its declared length.")
    finally:
        connection.close()
    try:
        return json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
        raise DiscoveryError("invalid_json", "The API response is not valid UTF-8 JSON.") from None


def _title_key(value: str) -> str:
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFC", value).casefold()))


def _passage(row: object, title: str, retrieved: str, city: str = "") -> dict:
    if not isinstance(row, dict) or set(row) - (set(COLUMNS) | {"__id", CITY}):
        raise DiscoveryError("unexpected_fields", "The API returned fields outside the metadata projection.")
    if any(not isinstance(row.get(field), str) for field in COLUMNS):
        raise DiscoveryError("incomplete_metadata", "A result lacks required textual metadata.")
    fields = {field: row[field] for field in COLUMNS}
    reference, label, protection, updated = (fields[field] for field in COLUMNS)
    if city:
        if not isinstance(row.get(CITY), str) or _title_key(row[CITY]) != _title_key(city):
            raise DiscoveryError("municipality_mismatch", "The commune must match the requested place.")
        fields[CITY] = row[CITY]
    if not REFERENCE.fullmatch(reference):
        raise DiscoveryError("invalid_reference", "A result has an invalid Mérimée reference.")
    if not 1 <= len(label) <= 220 or not NAME.fullmatch(label):
        raise DiscoveryError("invalid_title", "A result has an invalid editorial title.")
    if f" {_title_key(title)} " not in f" {_title_key(label)} ":
        raise DiscoveryError("title_mismatch", "The result's title does not contain the requested name.")
    if not DATE.fullmatch(updated) or not 1 <= len(protection) <= 240:
        raise DiscoveryError("invalid_metadata", "A result lacks a usable update date or protection event.")
    events = [EVENT.fullmatch(part.strip()) for part in protection.split(";")]
    if any(event is None for event in events):
        raise DiscoveryError("unsupported_protection", "The protection field lacks a recognized dated MH event.")
    try:
        date.fromisoformat(updated)
        dates = [date.fromisoformat(event[1].replace("/", "-")) for event in events]
    except ValueError:
        raise DiscoveryError("invalid_date", "A result contains an impossible calendar date.") from None

    edition = sha256(json.dumps(fields, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    metadata = {"reference": reference, "source_updated": updated}
    if city:
        metadata["municipality"] = fields[CITY]
    if len(events) == 1:
        metadata["protection_date"] = dates[0].isoformat()
        metadata["protection_type"] = {"inscrit MH": "inscription", "classé MH": "classification"}[events[0][2]]
    return {
        "id": reference,
        "title": label,
        "text": f"{label}\nDate et typologie de la protection : {protection}",
        "publisher": PUBLISHER,
        "url": NOTICE_URL + reference,
        "edition": edition.hexdigest(),
        "retrieved": retrieved,
        "locator": f"Mérimée {reference}, colonne {PROTECTION}" + (f", {CITY}" if city else ""),
        "metadata": metadata,
    }


def discover(topic: str, *, resource: str, limit=3) -> tuple[list[dict], list[dict]]:
    """Return candidate passages and diagnostics from one filtered metadata request."""
    try:
        if type(limit) is not int or not 1 <= limit <= MAX_RESULTS:
            raise DiscoveryError("invalid_limit", "The result limit must be an integer from 1 to 3.")
        title, city = _location(topic)
        if not isinstance(resource, str) or not re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", resource):
            raise DiscoveryError("invalid_resource", "Expected an approved data.gouv.fr resource identifier.")
        payload = _fetch(title, limit, resource, city)
        rows = payload.get("data") if isinstance(payload, dict) else None
        meta = payload.get("meta") if isinstance(payload, dict) else None
        total = meta.get("total") if isinstance(meta, dict) else None
        if (
            not isinstance(rows, list) or type(total) is not int
            or meta.get("page") != 1 or len(rows) != min(total, limit)
        ):
            raise DiscoveryError("invalid_response", "The API did not return the requested bounded result page.")
        if not rows:
            raise DiscoveryError("no_match", "No record matched the requested title.")
    except DiscoveryError as error:
        return [], [{"code": error.code, "message": str(error)}]
    except HTTPException as error:
        return [], [{"code": "network_error", "message": f"{API_HOST}: {type(error).__name__}"}]
    except OSError as error:
        return [], [{"code": "network_error", "message": f"{API_HOST}: {error}"}]

    retrieved = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    passages, diagnostics = {}, []
    if total > limit:
        diagnostics.append({"code": "truncated_results", "message": "More matches exist; refine the monument title."})
    duplicates = set()
    for row in rows:
        try:
            passage = _passage(row, title, retrieved, city)
            reference = passage["id"]
            if reference in passages or reference in duplicates:
                passages.pop(reference, None)
                duplicates.add(reference)
                raise DiscoveryError("duplicate_reference", "The API returned a duplicate Mérimée reference.")
            passages[reference] = passage
        except DiscoveryError as error:
            diagnostics.append({"code": error.code, "message": str(error)})
    return list(passages.values()), [{"code":"catalogue-page", "total":total, "returned":len(rows)}, *diagnostics]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("topic")
    parser.add_argument("--resource", required=True, help="Approved protected buildings dataset resource ID")
    parser.add_argument("--limit", type=int, default=3)
    args = parser.parse_args()
    passages, diagnostics = discover(args.topic, resource=args.resource, limit=args.limit)
    print(json.dumps({"passages": passages, "diagnostics": diagnostics}, ensure_ascii=False))
    return 0 if passages else 1


if __name__ == "__main__":
    raise SystemExit(main())

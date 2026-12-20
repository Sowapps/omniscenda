"""Find candidate Bibliothèque nationale de France catalogue metadata (SRU 1.2).

Use a title or a short topic. Quote a title in a question, or use
"Title — credited name" to disambiguate a recording. The results describe
individual bibliographic records. A shared uniform title does not establish
that two records describe the same release. Callers decide whether each use
of the returned metadata is authorized and preserve the source attribution.
"""

import argparse
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
from http.client import HTTPException, HTTPSConnection
import json
import re
from socket import gaierror
from time import monotonic
import unicodedata
from urllib.parse import urlencode
from xml.etree import ElementTree as ET


HOST = "catalogue.bnf.fr"
PUBLISHER = "Bibliothèque nationale de France"
SCHEMA = "unimarcXchange"
SRU = "{http://www.loc.gov/zing/srw/}"
MARC = "{info:lc/xmlns/marcxchange-v2}"
XINCLUDE = "{http://www.w3.org/2001/XInclude}"
ARK = re.compile(r"ark:/12148/cb[0-9]{8}[0-9a-z]")
MAX_RESULTS = 3
MAX_BYTES = 192 * 1024
MAX_PASSAGE_CHARS = 6000
IO_TIMEOUT = 4
BODY_SECONDS = 7

STOP_WORDS = set("""
    a an and are as at by did does for from how in is it of on or that the
    their this to was were what when where which who with
    a au aux avec c ce ces d dans de des du en est et il l la le les leur n
    ou par pour qu que quel quelle quels quelles qui s se sur un une
    album book chanson disque edition enregistrement livre morceau oeuvre
    original originale ouvrage parution piste publication recording release
    reprise single song titre track version intitule intitulee
    auteur autrice author compositeur compositrice composer interprete
    interpretee performer interpreted performed signe signed
""".split())
ROLE_TERMS = {
    "070": {"auteur", "autrice", "author"},
    "230": {"compositeur", "compositrice", "composer"},
    "545": {"interprete", "interpretee", "performer", "performed", "interpreted"},
    "590": {"interprete", "interpretee", "performer", "performed", "interpreted"},
    "721": {"interprete", "interpretee", "performer", "performed", "interpreted"},
}
ROLES = {"070": "author", "230": "composer", "340": "editor",
         "545": "instrumentalist", "590": "performer", "721": "singer"}
KINDS = {
    "a": "text",
    "c": "printed music",
    "d": "manuscript music",
    "i": "non-musical sound recording",
    "j": "musical sound recording",
}
CREDIT_TAGS = {"700", "701", "702", "710", "711", "712"}
TITLE_FIELDS = {"200": "aehi", "500": "ahiqw"}
IDENTIFIER_FIELDS = {"010": "ISBN", "013": "ISMN", "016": "ISRC", "071": "publisher number"}
WORDS = re.compile(r"[^\W_]+")
QUOTED_TITLE = re.compile(r'"([^"]+)"|«([^»]+)»|“([^”]+)”')


class _Refusal(Exception):
    """Report a bounded, content-free reason for abstention."""


def _fold(value):
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _words(value):
    return ["and" if word == "et" else word
            for word in WORDS.findall(_fold(value.replace("&", " and ")))]


def _keywords(value):
    return tuple(word for word in WORDS.findall(value) if _fold(word) not in STOP_WORDS)


def _search(topic):
    quoted = QUOTED_TITLE.search(topic)
    if quoted:
        title = next(value for value in quoted.groups() if value is not None)
        context = topic[:quoted.start()] + " " + topic[quoted.end():]
    else:
        title, separator, context = topic.partition(" — ")
        if not separator:
            title, context = "", topic

    title_words = WORDS.findall(title)
    keywords = _keywords(context)
    if not title_words and not keywords:
        return None

    clauses = []
    if title_words:
        clauses.append('bib.title adj "' + " ".join(title_words) + '"')
    if keywords:
        clauses.append('bib.anywhere all "' + " ".join(keywords) + '"')

    context_words = set(_words(context))
    roles = {code for code, hints in ROLE_TERMS.items() if hints & context_words}
    return " and ".join(clauses), " ".join(_words(title)), set(_words(" ".join(keywords))), roles


def _response_body(response, deadline):
    if 300 <= response.status < 400:
        # Never follow a redirect, including to a different catalogue path.
        raise _Refusal("redirect-refused")
    if response.status != 200:
        raise _Refusal(f"http-{response.status}")
    if response.headers.get_content_type() not in {"application/xml", "text/xml"}:
        raise _Refusal("response-type")
    if response.headers.get("Content-Encoding", "identity").lower() != "identity":
        raise _Refusal("response-encoding")

    lengths = response.headers.get_all("Content-Length", [])
    transfer = response.headers.get_all("Transfer-Encoding", [])
    if (len(lengths) > 1 or len(transfer) > 1
            or (transfer and (lengths or transfer[0].lower() != "chunked"))):
        raise _Refusal("response-framing")
    length = None
    if lengths:
        if not re.fullmatch(r"[0-9]{1,10}", lengths[0]):
            raise _Refusal("response-framing")
        length = int(lengths[0])
        if length > MAX_BYTES:
            raise _Refusal("byte-budget")

    body = bytearray()
    while monotonic() < deadline:
        chunk = response.read1(min(8192, MAX_BYTES + 1 - len(body)))
        if not chunk:
            if length is not None and len(body) != length:
                raise _Refusal("response-length")
            return bytes(body)
        body.extend(chunk)
        if len(body) > MAX_BYTES:
            raise _Refusal("byte-budget")
    raise _Refusal("time-budget")


def _retrieve(query, limit):
    params = urlencode({
        "version": "1.2", "operation": "searchRetrieve", "query": query,
        "recordSchema": SCHEMA, "recordPacking": "xml", "maximumRecords": limit,
    })
    deadline = monotonic() + BODY_SECONDS
    connection = HTTPSConnection(HOST, timeout=IO_TIMEOUT)
    try:
        connection.request("GET", "/api/SRU?" + params, headers={
            "Accept": "application/xml, text/xml", "Accept-Encoding": "identity",
            "User-Agent": "Omniscenda-BnF-Discovery", "Connection": "close",
        })
        with connection.getresponse() as response:
            return _response_body(response, deadline)
    except gaierror as error:
        raise _Refusal(f"dns ({error})") from error
    except TimeoutError as error:
        raise _Refusal("transport-timeout") from error
    except (HTTPException, OSError) as error:
        raise _Refusal(f"transport ({type(error).__name__})") from error
    finally:
        connection.close()


def _records(body, limit, counts=None):
    if len(body) > MAX_BYTES:
        raise _Refusal("byte-budget")
    try:
        xml = body.decode("utf-8-sig")
        if "\x00" in xml or re.search(r"<!\s*(DOCTYPE|ENTITY)\b", xml, re.IGNORECASE):
            raise _Refusal("xml-declaration-refused")
        root = ET.fromstring(xml)
    except (UnicodeError, ET.ParseError) as error:
        raise _Refusal("xml-format") from error

    if any(element.tag.startswith(XINCLUDE) for element in root.iter()):
        raise _Refusal("xml-external-reference")
    if root.tag != SRU + "searchRetrieveResponse" or root.findtext(SRU + "version") != "1.2":
        raise _Refusal("sru-format")
    if root.find(SRU + "diagnostics") is not None:
        raise _Refusal("sru-diagnostic")
    records = root.findall(f"{SRU}records/{SRU}record")
    count = root.findtext(SRU + "numberOfRecords", "")
    if not re.fullmatch(r"[0-9]{1,10}", count) or len(records) > int(count):
        raise _Refusal("sru-format")
    if len(records) > limit:
        raise _Refusal("record-budget")
    if int(count) and not records:
        raise _Refusal("sru-records-missing")
    if counts is not None:
        counts.update(total=int(count), returned=len(records))
    if int(count) != len(records):
        raise _Refusal("incomplete-catalogue-page")
    return records


def _field_text(element):
    value = element.text or ""
    if len(element) or len(value) > 350:
        return ""
    value = " ".join(value.split())
    if not value.isprintable():
        return ""
    return unicodedata.normalize("NFC", value)


def _subfields(field, codes):
    return [(code, value) for subfield in field.findall(MARC + "subfield")
            if len(code := subfield.get("code", "")) == 1 and code in codes
            if (value := _field_text(subfield))]


def _authority_metadata(field, location, metadata):
    # A credit must have a single unambiguous linked authority. Preserve the
    # catalogue spelling for the citation and compare canonical IDs downstream.
    links = [_field_text(part) for part in field.findall(MARC + "subfield") if part.get("code") == "3"]
    if links and all(re.fullmatch(r"(?:FRBNF)?[0-9]{8,15}", value) for value in links):
        if len({value.removeprefix("FRBNF") for value in links}) == 1:
            metadata[f"{location}$3"] = links[0]
    for code, value in _subfields(field, "9"):
        if re.fullmatch(r"[ab][0-9]{1,12}", value):
            metadata[f"{location}${code}"] = value


def _projection(record):
    identifier = record.get("id", "")
    if not ARK.fullmatch(identifier):
        raise _Refusal("record-identity")
    title = ""
    title_values = []
    title_qualifiers = []
    source = None
    metadata = {"ark": identifier}
    fields = {}
    credits = []
    for field in record.findall(MARC + "controlfield"):
        tag, value = field.get("tag"), _field_text(field)
        if tag == "001" and re.fullmatch(r"FRBNF[0-9]{8,15}", value):
            metadata["record_number"] = value
        if tag == "003":
            # 003 can use an older HTTP link. Build the citation from the validated ARK.
            if value not in (identifier, "https://" + HOST + "/" + identifier,
                             "http://" + HOST + "/" + identifier):
                raise _Refusal("record-identity")

    leader = record.findtext(MARC + "leader", "")
    kind = KINDS.get(leader[6:7])
    if not kind:
        raise _Refusal("record-material")
    fields["leader/06"] = kind
    occurrences = Counter()
    for field in record.findall(MARC + "datafield"):
        tag = field.get("tag")
        occurrences[tag] += 1
        location = f"{tag}[{occurrences[tag]}]"
        if tag in TITLE_FIELDS:
            parts = _subfields(field, TITLE_FIELDS[tag])
            if not parts or parts[0][0] != "a":
                continue
            if tag == "200" and not title:
                title = parts[0][1]
            title_values.append(" ".join(value for code, value in parts if code != "e"))
            if tag == "200":
                title_qualifiers.extend(value for code, value in parts if code == "e")
            fields[location] = " ".join(f"${code} {value}" for code, value in parts)
            if tag == "500":
                _authority_metadata(field, location, metadata)
        elif tag in CREDIT_TAGS:
            parts = dict(_subfields(field, "ab"))
            if not parts.get("a"):
                continue
            name = ", ".join(parts.values())
            role_codes = [value for _, value in _subfields(field, "4")
                          if re.fullmatch(r"[0-9]{3}|[a-z]{3}", value)]
            roles = ", ".join(f"{ROLES.get(code, 'role code')} ({code})" for code in role_codes)
            credits.append((name, set(role_codes)))
            fields[location] = f"{name} — {roles}" if roles else name
            _authority_metadata(field, location, metadata)
        elif tag in IDENTIFIER_FIELDS:
            for index, (_, value) in enumerate(_subfields(field, "a"), start=1):
                if re.fullmatch(r"[0-9A-Za-z .()/+_-]{2,48}", value):
                    metadata[f"{location}$a[{index}]"] = value
                    fields[f"{location}$a[{index}]"] = f"{IDENTIFIER_FIELDS[tag]} {value}"
        elif tag in {"210", "214"}:
            imprints = [value for _, value in _subfields(field, "c") if len(value) <= 128]
            if imprints:
                fields[location + "$c"] = " / ".join(imprints)
            dates = [value for _, value in _subfields(field, "d") if len(value) <= 64]
            if dates:
                # Preserve the catalogue's date and qualifiers such as DL or (P).
                fields[location + "$d"] = " / ".join(dates)
        elif tag == "215":
            for _, value in _subfields(field, "a"):
                pages = re.search(r"\b([0-9]{1,5})\s*p(?:ages)?\b", value, re.I)
                if pages:
                    fields[location + "$a"] = pages[1] + " p."
        elif tag == "801":
            parts = dict(_subfields(field, "bc"))
            if parts.get("b", "").upper() in {"BNF", "FR-751131015"}:
                date = parts.get("c", "")
                try:
                    parsed = datetime.strptime(date, "%Y%m%d")
                except ValueError:
                    continue
                if parsed.strftime("%Y%m%d") == date:
                    source = (location, parts["b"], date)

    if not title or not source:
        raise _Refusal("record-title-or-attribution")
    location, agency, date = source
    metadata.update({"attribution_source": agency, "source_extraction_date": date})
    fields[location + "$b"] = agency
    return title, title_values, title_qualifiers, credits, fields, metadata, location


def _candidate(wrapper, title_phrase, keywords, roles, retrieved):
    record = wrapper.find(f"{SRU}recordData/{MARC}record")
    if (record is None or record.get("format", "").upper() != "UNIMARC"
            or record.get("type", "").casefold() != "bibliographic"):
        raise _Refusal("record-format")
    echo_id = wrapper.findtext(SRU + "recordIdentifier")
    if echo_id is not None and echo_id != record.get("id"):
        raise _Refusal("record-identity")

    title, titles, qualifiers, credits, fields, metadata, source_location = _projection(record)
    title_words = set(_words(" ".join(titles)))
    if title_phrase:
        if not any(f" {title_phrase} " in f" {' '.join(_words(value))} " for value in titles):
            return None
        title_words = set()
    elif not keywords & title_words:
        return None

    needed = keywords - title_words
    # A subtitle can identify the release (e.g. a credited group) but supplies
    # no structured role. Roles must come from the same 7XX field as the name.
    if needed and not roles and any(needed <= set(_words(value)) for value in qualifiers):
        needed = set()
    if needed or roles:
        for name, codes in credits:
            if needed <= set(_words(name)) and (not roles or roles & codes):
                break
        else:
            return None

    identifier = metadata["ark"]
    stable_metadata = {key: value for key, value in metadata.items()
                       if key != "source_extraction_date"}
    edition = sha256(json.dumps(
        {"fields": fields, "metadata": stable_metadata},
        ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    ).encode("utf-8")).hexdigest()
    lines = [f"{location}: {value}" for location, value in fields.items()]
    lines.append(f"{source_location}$c: {metadata['source_extraction_date']}")
    passage_text = "\n".join(lines)
    if len(passage_text) > MAX_PASSAGE_CHARS:
        raise _Refusal("passage-budget")
    return {
        "id": identifier,
        "url": f"https://{HOST}/{identifier}",
        "title": title,
        "publisher": PUBLISHER,
        "edition": edition,
        "retrieved": retrieved,
        "locator": "UNIMARC " + ", ".join(fields) + f", {source_location}$c",
        "text": passage_text,
        "metadata": metadata,
    }


def _score_search(topic):
    question = re.fullmatch(
        r"qui a composé (.{2,120}?),?\s+(?:dans |selon |pour )?(?:la notice de )?la partition"
        r"(?: de ([1-9]\d{0,4}) pages)? publiée chez (.{1,60}) en ([0-9]{4})\s*\??", topic, re.I)
    if not question:
        return None
    title, pages, publisher, year = question.groups()
    name = " ".join(WORDS.findall(title))
    imprint = " ".join(WORDS.findall(publisher))
    if not name or not imprint:
        return None
    query = (f'bib.title adj "{name}" and bib.publisher all "{imprint}" '
             f'and bib.publicationdate = "{year}"')
    if pages:
        query += f' and bib.technicaldata all "{pages}"'
    return (query, " ".join(_words(title)), set(), {"230"}), pages, publisher, year


def _score_matches(passage, pages, publisher, year):
    def values(pattern):
        return [line.split(": ", 1)[-1] for line in passage["text"].splitlines() if re.match(pattern, line)]
    return ("leader/06: printed music" in passage["text"].splitlines()
            and (not pages or values(r"215\[\d+\]\$a:") == [pages + " p."])
            and any(set(_words(publisher)) <= set(_words(name)) for name in values(r"21[04]\[\d+\]\$c:"))
            and set(re.findall(r"\b\d{4}\b", " ".join(values(r"21[04]\[\d+\]\$d:")))) == {year})


def discover(topic: str, *, limit=3) -> tuple[list[dict], list[dict]]:
    """Return bounded candidate passages and catalogue diagnostics."""
    if not isinstance(topic, str) or not topic.strip() or len(topic) > 256:
        raise ValueError("Expected a nonempty topic of at most 256 characters.")
    if type(limit) is not int or not 0 <= limit <= MAX_RESULTS:
        raise ValueError(f"Expected an integer limit between 0 and {MAX_RESULTS}.")
    if not limit:
        return [], []

    reports = Counter()
    counts = {}
    passages = {}
    conflicts = set()
    # A trailing edition year qualifies the publication field. Never match it
    # against the title, a credit, or the extraction date.
    year = re.search(r"\s+\(([0-9]{4})\)\s*\??\s*$", topic)
    score = _score_search(unicodedata.normalize("NFC", topic.strip()))
    search = score[0] if score else _search(unicodedata.normalize("NFC", topic[:year.start()] if year else topic))
    try:
        if search is None:
            raise _Refusal("no-topic-terms")
        query, phrase, keywords, roles = search
        if year:
            query += f' and bib.publicationdate = "{year[1]}"'
        records = _records(_retrieve(query, limit), limit, counts)
        retrieved = datetime.now(timezone.utc).isoformat(timespec="seconds")
        for record in records:
            try:
                passage = _candidate(record, phrase, keywords, roles, retrieved)
            except _Refusal as error:
                reports[str(error)] += 1
                continue
            if passage is None:
                continue
            if score and not _score_matches(passage, *score[1:]):
                reports["score-edition-mismatch"] += 1
                continue
            if year:
                dates = [line.split(": ", 1)[-1] for line in passage["text"].splitlines()
                         if re.match(r"21[04]\[[0-9]+\]\$d:", line)]
                if set(re.findall(r"\b[0-9]{4}\b", " ".join(dates))) != {year[1]}:
                    reports["different-or-unknown-edition-year"] += 1
                    continue
            identifier = passage["id"]
            prior = passages.setdefault(identifier, passage)
            if prior["edition"] != passage["edition"]:
                conflicts.add(identifier)
        for identifier in conflicts:
            del passages[identifier]
            reports["conflicting-record"] += 1
        if not passages:
            reports["no-matching-record"] += 1
    except _Refusal as error:
        reports[str(error)] += 1

    return list(passages.values()), ([{"code": "catalogue-page", **counts}] if counts else []) + [
        {"host": HOST, "reason": reason, "count": count}
        for reason, count in sorted(reports.items())
    ]


def _main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("topic")
    parser.add_argument("--limit", type=int, default=3)
    args = parser.parse_args()
    passages, diagnostics = discover(args.topic, limit=args.limit)
    print(json.dumps({"passages": passages, "diagnostics": diagnostics}, ensure_ascii=False))


if __name__ == "__main__":
    _main()

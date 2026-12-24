"""Public literature discovery for routed studies. The index is not evidence."""
from collections import Counter
from datetime import date, datetime, timezone
from hashlib import sha256
from itertools import islice, zip_longest
import json
import re
from time import monotonic
from urllib.parse import quote
from xml.etree import ElementTree

from discovery import _HIDDEN_STYLE, _NUMERIC_SCRIPT, _SCRIPTS, _Site, _Refusal, _Robots, PUBLISHER_EXCLUSION

HOST = "www.ebi.ac.uk"
ROOT = f"https://{HOST}/europepmc/webservices/rest/"
SEARCH = ROOT + "search"
FULL = re.compile(re.escape(ROOT) + r"(PMC[1-9][0-9]{0,10})/fullTextXML")
ARCHIVE = "pmc-oa-opendata.s3.amazonaws.com"
BASE = f"https://{ARCHIVE}/"
OBJECT = re.compile(re.escape(BASE) + r"(PMC[1-9][0-9]{0,10})[.]([1-9][0-9]{0,2})/\1[.]\2[.]xml")
KINDS = {"text/xml", "application/xml"}
INDEX_SIZE = 96
GUIDANCE = (
    'PUB_TYPE:"guideline"', 'PUB_TYPE:"practice guideline"', 'TITLE:"guideline"', 'TITLE:"guidelines"',
    'TITLE:"recommendations"', 'TITLE:"consensus"',
)
SYNTHESIS = GUIDANCE + (
    'PUB_TYPE:"systematic review"', 'PUB_TYPE:"meta-analysis"', 'PUB_TYPE:"review"',
    'TITLE:"systematic review"', 'TITLE:"meta-analysis"',
)
ORIGINAL = (
    'PUB_TYPE:"clinical trial"', 'PUB_TYPE:"observational study"', 'PUB_TYPE:"comparative study"',
    'TITLE_ABS:"trial"', 'TITLE_ABS:"cohort"', 'TITLE_ABS:"registry"', 'TITLE_ABS:"case-control"',
    'TITLE_ABS:"cross-sectional"', 'TITLE_ABS:"prospective"', 'TITLE_ABS:"retrospective"',
    'TITLE_ABS:"diagnostic accuracy"', 'TITLE_ABS:"experiment"', 'TITLE_ABS:"validation"', 'TITLE:"study"',
)
NON_ARTICLE_TYPES = {
    "comment", "commentary", "correction", "editorial", "erratum", "expression of concern", "letter",
    "news", "newspaper article", "preprint", "published erratum", "retracted publication", "retraction of publication",
    "study protocol",
}
NON_ARTICLE_TITLE = re.compile(
    r"^\s*\[?(?:(?:author|publisher)\s+)?(?:"
    r"correction(?=\s*(?:[:：]|$)|\s+(?:to|for)\b)|corrigendum\b|erratum\b|"
    r"editorial\b|commentary\b|comment on\b|reply to\b|retraction\b|retracted\b|expression of concern\b)"
    r"|\(\s*(?:correction|corrigendum|erratum|retracted)\s*\)\s*$", re.I,
)
SYNTHESIS_TITLE = re.compile(
    r"\b(?:guidelines?|recommendations?|consensus|(?:systematic|scoping|umbrella) review|meta[ -]analysis)\b", re.I,
)
PROTOCOL_TITLE = re.compile(r"\b(?:protocol for|(?:study|trial|review) protocol)\b|:\s*(?:a )?protocol\b", re.I)


def index_address(subject):
    phrase = f'{subject} AND OPEN_ACCESS:y AND (LICENSE:"cc by" OR LICENSE:"cc0")'
    return SEARCH + "?query=" + quote(phrase, safe="") + f"&format=json&pageSize={INDEX_SIZE}"


def query(title, *, unordered=False, topic=None):
    words = " ".join(re.findall(r"[^\W_]+", title)[:12])
    if not words or len(words) > 120:
        raise _Refusal("index-subject")
    if topic:
        # Keep a subject phrase only when the author supplied it. Other keywords
        # are alternative facets, not one improbable multi-word quotation.
        anchor = " ".join(re.findall(r"[^\W_]+", topic))
        before, match, after = (" " + words.casefold() + " ").partition(" " + anchor.casefold() + " ")
        if match and (before or after):
            facets = list(dict.fromkeys((before + " " + after).split()))
            alternatives = " OR ".join(f'TITLE_ABS:"{word}"' for word in facets)
            return index_address(f'TITLE_ABS:"{anchor}" AND ({alternatives})')
        if words.casefold() != anchor.casefold() and len(words.split()) > 2:
            unordered = True
    if unordered:
        from discovery import STOP_WORDS
        terms = list(dict.fromkeys(w.casefold() for w in words.split()
                                  if w.casefold() not in STOP_WORDS and len(w) > 1))
        if len(terms) < 2:
            return None
        subject = " AND ".join(f'TITLE_ABS:"{term}"' for term in terms)
    else:
        subject = f'TITLE_ABS:"{words}"'
    return index_address(subject)


def index_records(raw):
    try:
        records = json.loads(raw)["resultList"]["result"]
        if not isinstance(records, list) or len(records) > INDEX_SIZE:
            raise ValueError
    except (KeyError, TypeError, RecursionError, ValueError):
        raise _Refusal("index-format") from None
    return records


def candidates(raw, title, *, exclude=()):
    from discovery import _terms
    try:
        records = index_records(raw)
        terms = _terms(title)
        ranked = {}
        for record in records:
            key = record.get("pmcid", "")
            if not isinstance(key, str) or not re.fullmatch("PMC[1-9][0-9]{0,10}", key):
                continue
            if record.get("isOpenAccess") != "Y":
                continue
            name = record.get("title", "")
            score = len(terms & _terms(name))
            if not score or re.search(
                    r"^\s*(?:author |publisher )?(?:correction|corrigendum|erratum|editorial|"
                    r"comment on|reply to|retraction|retracted|expression of concern)\b", name, re.I):
                continue
            url = ROOT + key + "/fullTextXML"
            if url in exclude:
                continue
            synthesis = bool(re.search(r"review|guideline|meta-analysis|recommendations|consensus", name, re.I))
            focused = " ".join(title.casefold().split()) in " ".join(name.casefold().split())
            rank = (score, focused, not bool(re.search(r"case report|case series", name, re.I)),
                    str(record.get("pubYear", "")))
            ranked[url] = (rank, synthesis)
        ordered = sorted(ranked, key=lambda u: ranked[u][0], reverse=True)
        # Prefer diversity among equally relevant titles. Both kinds still require independent review.
        chosen = []
        for url in ordered:
            if ranked[url][0][0] == len(terms) and sum(ranked[k][1] == ranked[url][1] for k in chosen) < 2:
                chosen.append(url)
        return (chosen + [u for u in ordered if u not in chosen])[:4]
    except (AttributeError, KeyError, TypeError, RecursionError, ValueError):
        raise _Refusal("index-format") from None


def locate(study, scope, *, additional=False):
    from v1_research import seeds
    if HOST not in seeds()["publishers"]:
        return []
    slot = "literatureSupplement" if additional else "literature"
    prior = [u for k in ("literature", "literatureUnordered")
             for u in study.state.get(k, {}).get("leads", [])] if additional else []
    leads = lookup(study, scope["english"], slot, prior, unordered=False)
    if leads or slot not in study.state:
        return leads
    return lookup(study, scope["english"], slot+"Unordered", prior, unordered=True)


def lookup(study, title, slot, prior, *, unordered):
    if slot in study.state:
        return study.state[slot]["leads"]
    errors = Counter()
    leads = []
    try:
        url = query(title, unordered=unordered)
        if url is None:
            return []
        leads = candidates(index_data(index_site(errors), url), title, exclude=prior)
    except _Refusal as error:
        errors[(HOST, str(error))] += 1
    receipt = dict(leads=leads, errors={key: n for (_,key),n in errors.items()})
    if not errors:
        study.save(**{slot: receipt})
    else:
        study.save(**{slot+"Failure": receipt})
    return leads


def index_site(errors):
    site = _Site(HOST, errors, research=True)
    site.deadline = monotonic() + 85
    site.socket_timeout = 20
    robots = site.get(site.root+"robots.txt", {"text/plain"}, robots=True)
    site.robots = _Robots(robots[1], research=True)
    return site


def index_data(site, url):
    site.index_request = url
    final, data, _, restrictions = site.get(url, {"application/json"})
    if final != url or PUBLISHER_EXCLUSION.search(restrictions.lower()):
        raise _Refusal("index-excluded")
    return data


def publication_date(record):
    # Index revision dates may refer to a correction or a metadata update.
    first = record.get("firstPublicationDate")
    if isinstance(first, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", first):
        try:
            return date.fromisoformat(first)
        except ValueError:
            pass
    year = str(record.get("pubYear", ""))
    return date(int(year), 1, 1) if re.fullmatch(r"[0-9]{4}", year) and year != "0000" else date.min


def focused_candidates(raw, title, *, synthesis):
    from discovery import _terms
    terms = _terms(title)
    minimum = min(len(terms), max(2, (len(terms) + 1) // 2))
    ranked = {}
    for record in index_records(raw):
        if not isinstance(record, dict) or record.get("isOpenAccess") != "Y":
            continue
        key, name = record.get("pmcid"), record.get("title")
        if (not isinstance(key, str) or not re.fullmatch(r"PMC[1-9][0-9]{0,10}", key)
                or not isinstance(name, str) or NON_ARTICLE_TITLE.search(name) or PROTOCOL_TITLE.search(name)):
            continue
        types = {kind.strip() for kind in str(record.get("pubType", "")).casefold().split(";")}
        if types & NON_ARTICLE_TYPES:
            continue
        is_synthesis = bool(SYNTHESIS_TITLE.search(name) or types & {
            "guideline", "practice guideline", "systematic review", "meta-analysis", "review",
            "consensus development conference",
        })
        if is_synthesis != synthesis:
            continue
        overlap = len(terms & _terms(name))
        if overlap < minimum:
            continue
        published = publication_date(record)
        complete = bool(record.get("journalTitle")) + bool(record.get("doi") or record.get("pmid"))
        case_report = bool(re.search(r"\bcase (?:report|series)\b", name, re.I))
        rank = (overlap, not case_report, published.year, complete, published)
        if key not in ranked or rank > ranked[key]:
            ranked[key] = rank
    return [object_address(key) for key in sorted(ranked, key=ranked.get, reverse=True)]


def focused(study, scope):
    """Return untried archive leads for a resumed health study, without opening articles."""
    from discovery import STOP_WORDS
    from v1_research import seeds
    if scope.get("domain") != "health" or not {HOST, ARCHIVE} <= set(seeds()["publishers"]):
        return []
    words = re.findall(r"[^\W_]+", scope["english"].casefold())[:12]
    terms = dict.fromkeys(word for word in words if len(word) > 1 and word not in STOP_WORDS)
    if not terms or len(" ".join(terms)) > 120:
        return []
    title = " ".join(terms)
    subject = " AND ".join(f'TITLE_ABS:"{term}"' for term in terms)
    receipts = study.state.get("literatureFocused", {})
    errors = Counter()
    site = None
    searches = [("synthesis", SYNTHESIS), ("original", ORIGINAL)]
    if study.state.get("editorialNeeds"):
        searches.insert(0, ("guidance", GUIDANCE))
    for kind, qualifiers in searches:
        if kind in receipts:
            continue
        try:
            if site is None:
                site = index_site(errors)
            match = subject.replace("TITLE_ABS:", "TITLE:") if kind == "guidance" else subject
            url = index_address(f'{match} AND ({" OR ".join(qualifiers)})')
            leads = focused_candidates(index_data(site, url), title, synthesis=kind != "original")
        except _Refusal as error:
            errors[(HOST, str(error))] += 1
            study.save(literatureFocusedFailure=dict(kind=kind, errors={key: n for (_, key), n in errors.items()}))
            break
        receipts = dict(receipts, **{kind: leads})
        study.save(literatureFocused=receipts)

    seen = set()
    for record in study.state.get("consultations", []):
        seen.update(accession(url) for url in record.get("requests", []))
        seen.update(accession(page["url"]) for page in record.get("pages", []))
    for turn in study.state.get("turns", []):
        for event in turn.get("events", []):
            if event.get("action") == "publisherRead" and event.get("status") == "completed":
                seen.update(accession(url) for url in event.get("urls", []))
    groups = [[url for url in receipts.get(kind, []) if accession(url) not in seen]
              for kind, _ in searches]
    ordered = dict.fromkeys(url for group in zip_longest(*groups) for url in group if url)
    return list(ordered)[:4]


def accession(url):
    match = FULL.fullmatch(url) or OBJECT.fullmatch(url)
    return match[1] if match else None


def object_address(identifier):
    if not re.fullmatch(r"PMC[1-9][0-9]{0,10}", identifier):
        raise _Refusal("archive-identifier")
    key = identifier + ".1"
    return BASE + key + "/" + key + ".xml"


def references(root, own):
    """Only labelled accession numbers, never arbitrary XML link targets."""
    links = {}
    for ref in root.iterfind("./back/ref-list//ref"):
        ids = {"PMC"+m[1] for n in ref.iter("pub-id")
               if n.get("pub-id-type") in ("pmcid", "pmc")
               and (m := re.fullmatch(r"(?:PMC)?([1-9][0-9]{0,10})", (n.text or "").strip()))}
        if own in ids or len(ids) != 1:
            continue
        title = ref.find(".//article-title")
        if title is None:
            continue
        label = " ".join("".join(title.itertext()).split())[:450]
        if label:
            links[object_address(ids.pop())] = label
        if len(links) >= 128:
            break
    return links


def distribution(study, scope, *, additional=False):
    """Select an exact candidate edition. Preserve the old address for previously read editions."""
    from v1_research import seeds
    leads = locate(study, scope, additional=additional)
    if ARCHIVE not in seeds()["publishers"]:
        return leads
    seen = {p["url"] for r in study.state.get("consultations", []) for p in r["pages"]}
    addresses = []
    for lead in leads:
        match = FULL.fullmatch(lead)
        if not match:
            continue
        addresses.append(lead if lead in seen else object_address(match[1]))
    return addresses


def archive_article(site, url):
    """Read only one exact metadata and article pair. Never follow an object URL from metadata."""
    from hashlib import md5
    match = OBJECT.fullmatch(url)
    if not match or site.host != ARCHIVE:
        raise _Refusal("archive-scope")
    meta_url = url[:-3] + "json"
    address, raw, _, directives = site.get(meta_url, {"application/json", "binary/octet-stream"})
    if address != meta_url or len(raw) > 65536 or PUBLISHER_EXCLUSION.search(directives.lower()):
        raise _Refusal("archive-metadata")
    try:
        record = json.loads(raw)
    except (ValueError, RecursionError):
        raise _Refusal("archive-metadata") from None
    if (not isinstance(record, dict) or record.get("pmcid") != match[1]
            or type(record.get("version")) is not int or str(record["version"]) != match[2]
            or record.get("is_pmc_openaccess") is not True or record.get("is_manuscript") is not False
            or record.get("is_retracted") is not False or record.get("is_historical_ocr") is not False
            or record.get("license_code") not in ("CC BY", "CC0")):
        raise _Refusal("archive-ineligible")
    response = site.get(url, KINDS | {"binary/octet-stream"})
    # The distributor supplies this checksum for transfer integrity. The edition uses SHA-256.
    check = md5(response[1], usedforsecurity=False).hexdigest()
    expected = "s3://pmc-oa-opendata/" + url[len(BASE):] + "?md5=" + check
    if response[0] != url or record.get("xml_url") != expected:
        raise _Refusal("archive-version")
    return article(response)


def xml_text(node):
    return " ".join("".join(node.itertext()).split()) if node is not None else ""


def paragraph_text(node):
    """Keep numeric JATS bibliography calls separate from dates and measured values."""
    markers = [x for x in node.iter("xref")
               if x.get("ref-type") == "bibr" and not len(x) and (x.text or "").isdigit()]
    if not markers:
        return xml_text(node)
    # Restore the XML before processing tables or overlapping paragraph nodes.
    try:
        for x in markers:
            x.text = "⟦" + x.text + "⟧"
        return xml_text(node)
    finally:
        for x in markers:
            x.text = x.text[1:-1]


def table_text(node):
    """Keep textual units and numeric superscripts/subscripts in the displayed field."""
    parts = []
    stack = [node] if node is not None else []
    while stack:
        item = stack.pop()
        if isinstance(item, str):
            parts.append(item)
            continue
        if item.tag in {"p", "title", "break", "br", "fn"}:
            parts.append(" ")
            stack.append(" ")
        value = item.text or ""
        if item.tag in _SCRIPTS and _NUMERIC_SCRIPT.fullmatch(value):
            value = value.translate(_SCRIPTS[item.tag])
        parts.append(value)
        for child in reversed(item):
            stack.extend((child.tail or "", child))
    return " ".join("".join(parts).split())


TABLE_RIGHTS = {"permissions", "license", "copyright-statement", "copyright-holder", "attrib"}
TABLE_UNSUPPORTED = TABLE_RIGHTS | {
    "alternatives", "def-list", "disp-formula", "graphic", "inline-formula", "inline-graphic", "list", "media",
    "table-wrap-group",
}
TABLE_RESTRICTION = re.compile(
    r"all rights reserved|(?:reproduced|reprinted|adapted) (?:from|with permission)|"
    r"used with permission|©|creativecommons[.]org/licenses/by-", re.I,
)


def hidden(node):
    return ("hidden" in node.attrib or "data-nosnippet" in node.attrib or node.get("aria-hidden", "").lower() == "true"
            or _HIDDEN_STYLE.search(node.get("style", "")))


def simple_table(table, wrapper):
    context = wrapper if wrapper is not None else table
    if any(node.tag in TABLE_UNSUPPORTED or hidden(node) for node in context.iter()):
        return
    if len(list(context.iter("table"))) != 1 or table.find("tfoot") is not None:
        return
    rows = list(table.iter("tr"))
    headers = table.findall("./thead/tr")
    if (len(rows) < 2 or len(headers) > 1 or (headers and rows[0] is not headers[0])
            or len(rows) != len(headers) + len(table.findall("./tbody/tr")) + len(table.findall("tr"))):
        return
    cells = [list(row) for row in rows]
    if any(cell.tag not in {"th", "td"} or "headers" in cell.attrib
           or cell.get("rowspan", "1") != "1" or cell.get("colspan", "1") != "1"
           for row in cells for cell in row):
        return
    columns = [table_text(cell) for cell in cells[0]]
    if (not any(columns) or not all(columns[1:]) or len(set(label.casefold() for label in columns)) != len(columns)
            or any((label and cell.tag != "th") or cell.get("scope", "") not in {"", "col"}
                   for label, cell in zip(columns, cells[0]))):
        return
    if any(len(row) != len(columns) or all(cell.tag == "th" for cell in row)
           or any(cell.get("scope", "") not in {"", "row"} or
                  (index != 0 and (cell.tag == "th" or cell.get("scope"))) for index, cell in enumerate(row))
           for row in cells[1:]):
        return
    label = table_text(context.find("label"))
    caption = table_text(context.find("caption")) or table_text(table.find("caption"))
    foot = table_text(context.find("table-wrap-foot"))
    context_text = " ".join((label, caption, foot))
    if len(context_text) > 8192 or TABLE_RESTRICTION.search(context_text):
        return
    for ordinal, row in enumerate(cells[1:], 2):
        values = [table_text(cell) for cell in row]
        row_label = row[0].tag == "th" or not columns[0]
        if (row_label and not values[0]) or not any(values[1:] if row_label else values):
            continue
        fields = [f"{column}: {value}" if column else value
                  for column, value in zip(columns, values) if value]
        parts = list(filter(None, (label, caption, *fields, foot)))
        if sum(map(len, parts)) + 3 * (len(parts) - 1) > 8192:
            continue
        passage = " | ".join(parts)
        if not TABLE_RESTRICTION.search(passage):
            yield ordinal, passage


def xml_tables(node, prefix):
    if next(node.iter("table"), None) is None:
        return
    ordinal = 0
    stack = [(node, None, None, False)]
    while stack:
        element, parent, wrapper, blocked = stack.pop()
        blocked = (blocked or element.tag == "table-wrap-group" or hidden(element)
                   or any(child.tag in TABLE_RIGHTS for child in element))
        if element.tag == "table-wrap":
            blocked = blocked or wrapper is not None or len(element.findall("table")) != 1
            wrapper = element
        if element.tag == "table":
            ordinal += 1
            if not blocked and (wrapper is None or parent is wrapper):
                for row, passage in simple_table(element, wrapper):
                    yield f"{prefix} table {ordinal} / row {row}", passage
            blocked = True  # Never read a nested table independently of its enclosing table.
        stack.extend((child, element, wrapper, blocked) for child in reversed(element))


def article(response):
    url, data, _, restrictions = response
    match = FULL.fullmatch(url) or OBJECT.fullmatch(url)
    if not match or PUBLISHER_EXCLUSION.search(restrictions.lower()):
        raise _Refusal("article-excluded")
    if b"\x00" in data or re.search(br"<!\s*ENTITY", data, re.I):
        raise _Refusal("article-format")
    try:
        root = ElementTree.fromstring(data.decode("utf-8-sig"))
    except (ElementTree.ParseError, UnicodeError, ValueError, LookupError):
        raise _Refusal("article-format") from None
    meta = root.find("./front/article-meta")
    if root.tag != "article" or meta is None:
        raise _Refusal("article-format")
    ids = {x.text for x in meta.findall("article-id") if x.get("pub-id-type") in ("pmc", "pmcid")}
    if not {match[1], match[1][3:]} & ids:
        raise _Refusal("article-identity")
    licenses = meta.findall("./permissions/license")
    license_links = set()
    for node in licenses:
        values = [child.get("{http://www.w3.org/1999/xlink}href", "") for child in node.iter()]
        values.extend(s for s in node.itertext() if s)
        if any(re.search(r"non.?commercial|no.?derivatives|share.?alike|all rights reserved", v, re.I)
               for v in values):
            raise _Refusal("article-restricted")
        links = {link for value in values for link in re.findall(
            r"https?://creativecommons[.]org/[a-zA-Z0-9._/-]+", value)}
        if not links:
            raise _Refusal("article-license-missing")
        if not all(re.fullmatch(
                r"https?://creativecommons[.]org/(?:licenses/by/[1-4][.]0|publicdomain/zero/1[.]0)/?(?:legalcode)?", link)
                for link in links):
            raise _Refusal("article-license")
        license_links.update(links)
    if not license_links:
        raise _Refusal("article-no-permissions")
    paragraphs = []
    sections = (("abstract", meta.find("abstract")), ("body", root.find("body")))
    for group, node in sections:
        if node is None:
            continue
        for n, paragraph in enumerate(node.iter("p"), 1):
            # Keep the existing locator sequence and paragraph eligibility.
            if 40 <= len(xml_text(paragraph)) <= 8192:
                paragraphs.append((f"{match[1]} {group} {n}", paragraph_text(paragraph)))
    title = xml_text(meta.find("./title-group/article-title"))
    if not title or not paragraphs:
        raise _Refusal("article-empty")
    # Append rows only after legacy paragraphs, including paragraphs nested in tables.
    table_rows = list(islice((row for group, node in sections if node is not None
                              for row in xml_tables(node, f"{match[1]} {group}")), 128))
    paragraphs.extend(table_rows)
    # Metadata describes provenance. It must not move any existing paragraph locator.
    identifiers = {node.get("pub-id-type"): xml_text(node)[:160] for node in meta.findall("article-id")
                   if node.get("pub-id-type") in ("doi", "pmid")}
    journal = xml_text(root.find("./front/journal-meta/journal-title-group/journal-title"))
    years = sorted({xml_text(node) for node in meta.findall("pub-date/year") if re.fullmatch(r"[0-9]{4}", xml_text(node))})
    bibliography = dict(pmc=match[1], journal=journal[:180], publicationYears=years[:5], **identifiers)
    return dict(title=title[:450], url=url, rows=len(table_rows), formats={}, links=references(root, match[1]), paragraphs=paragraphs,
                bibliography=bibliography,
                license=sorted(license_links), document=sha256(data).hexdigest(),
                accessed=datetime.now(timezone.utc).isoformat(timespec="seconds"))

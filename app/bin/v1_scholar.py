"""Public literature discovery for routed studies. The index is not evidence."""
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
import re
from time import monotonic
from urllib.parse import quote
from xml.etree import ElementTree

from discovery import _Site, _Refusal, _Robots, PUBLISHER_EXCLUSION

HOST = "www.ebi.ac.uk"
ROOT = f"https://{HOST}/europepmc/webservices/rest/"
SEARCH = ROOT + "search"
FULL = re.compile(re.escape(ROOT) + r"(PMC[1-9][0-9]{0,10})/fullTextXML")
ARCHIVE = "pmc-oa-opendata.s3.amazonaws.com"
BASE = f"https://{ARCHIVE}/"
OBJECT = re.compile(re.escape(BASE) + r"(PMC[1-9][0-9]{0,10})[.]([1-9][0-9]{0,2})/\1[.]\2[.]xml")
KINDS = {"text/xml", "application/xml"}


INDEX_SIZE = 96


def query(title, *, unordered=False):
    words = " ".join(re.findall(r"[^\W_]+", title)[:12])
    if not words or len(words) > 120:
        raise _Refusal("index-subject")
    if unordered:
        from discovery import STOP_WORDS
        terms = list(dict.fromkeys(w.casefold() for w in words.split()
                                  if w.casefold() not in STOP_WORDS and len(w) > 1))
        if len(terms) < 2:
            return None
        subject = " AND ".join(f'TITLE_ABS:"{term}"' for term in terms)
    else:
        subject = f'TITLE_ABS:"{words}"'
    phrase = f'{subject} AND OPEN_ACCESS:y AND (LICENSE:"cc by" OR LICENSE:"cc0")'
    return SEARCH + "?query=" + quote(phrase, safe="") + f"&format=json&pageSize={INDEX_SIZE}"


def candidates(raw, title, *, exclude=()):
    from discovery import _terms
    try:
        records = json.loads(raw)["resultList"]["result"]
        if not isinstance(records, list) or len(records) > INDEX_SIZE:
            raise ValueError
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
    site = _Site(HOST, errors, research=True)
    site.deadline = monotonic() + 85
    leads = []
    try:
        url = query(title, unordered=unordered)
        if url is None:
            return []
        robots = site.get(site.root+"robots.txt", {"text/plain"}, robots=True)
        site.robots = _Robots(robots[1], research=True)
        site.index_request = url
        final, data, _, restrictions = site.get(url, {"application/json"})
        if final != url or PUBLISHER_EXCLUSION.search(restrictions.lower()):
            raise _Refusal("index-excluded")
        leads = candidates(data, title, exclude=prior)
    except _Refusal as error:
        errors[(HOST, str(error))] += 1
    receipt = dict(leads=leads, errors={key: n for (_,key),n in errors.items()})
    if not errors:
        study.save(**{slot: receipt})
    else:
        study.save(**{slot+"Failure": receipt})
    return leads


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
    def text(node):
        return " ".join("".join(node.itertext()).split()) if node is not None else ""
    paragraphs = []
    for group, node in (("abstract", meta.find("abstract")), ("body", root.find("body"))):
        if node is None:
            continue
        for n, paragraph in enumerate(node.iter("p"), 1):
            value = text(paragraph)
            if 40 <= len(value) <= 8192:
                paragraphs.append((f"{match[1]} {group} {n}", value))
    title = text(meta.find("./title-group/article-title"))
    if not title or not paragraphs:
        raise _Refusal("article-empty")
    # Metadata describes provenance. It must not move any existing paragraph locator.
    identifiers = {node.get("pub-id-type"): text(node)[:160] for node in meta.findall("article-id")
                   if node.get("pub-id-type") in ("doi", "pmid")}
    journal = text(root.find("./front/journal-meta/journal-title-group/journal-title"))
    years = sorted({text(node) for node in meta.findall("pub-date/year") if re.fullmatch(r"[0-9]{4}", text(node))})
    bibliography = dict(pmc=match[1], journal=journal[:180], publicationYears=years[:5], **identifiers)
    return dict(title=title[:450], url=url, rows=0, formats={}, links=references(root, match[1]), paragraphs=paragraphs,
                bibliography=bibliography,
                license=sorted(license_links), document=sha256(data).hexdigest(),
                accessed=datetime.now(timezone.utc).isoformat(timespec="seconds"))

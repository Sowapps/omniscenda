"""Project public citation trails from retained live research receipts."""
from collections import Counter, defaultdict
import re

from v1_core import digest
from v1_scholar import SEARCH, accession


SHA256 = re.compile(r"[0-9a-f]{64}")
PMC = re.compile(r"PMC[1-9][0-9]{0,10}")
WEB = re.compile(r"web-[0-9a-f]{16}")
DOI = re.compile(r"10\.[0-9]{4,}/[a-zA-Z0-9._;()/+:-]{1,150}")
ORDINAL = r"[1-9][0-9]*"
WEB_LOCATOR = re.compile(rf"(?:paragraph {ORDINAL}|table {ORDINAL} / row {ORDINAL})")


def _matches(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _rows(values):
    return (row for row in values if isinstance(row, dict)) if isinstance(values, (list, tuple)) else ()


def _identity(doc):
    meta = doc.get("bibliography")
    title, address = doc.get("title"), doc.get("url")
    accessed, sha = doc.get("accessed"), doc.get("document")
    if not isinstance(meta, dict) or not all(isinstance(s, str) and s for s in (title, address, accessed)):
        return None
    key = meta.get("key") if "key" in meta else meta.get("pmc")
    if not _matches(SHA256, sha) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", accessed[:10]):
        return None
    valid_key = (_matches(WEB, key) if "key" in meta
                 else _matches(PMC, key) and accession(address) == key)
    if not valid_key:
        return None
    return address, f"{key} · {accessed[:10]} · {sha}", title


def _reads(actions):
    """Keep receipts keyed by exact edition and establish discovery in trace order."""
    indexed, listed = False, set()
    reads = defaultdict(list)
    for event in _rows(actions):
        tool = event.get("tool")
        if tool == "os_search" and any(k in event for k in ("request", "indexDigest")):
            request = event.get("request")
            indexed = (event.get("ok") is True and not event.get("error")
                       and isinstance(request, str) and request.startswith(SEARCH + "?query=")
                       and _matches(SHA256, event.get("indexDigest")))
        if event.get("ok") is not True or event.get("error"):
            continue
        if tool == "os_search" and indexed and isinstance(event.get("results"), list):
            listed.update(key for key in event["results"] if _matches(PMC, key))
        if tool != "os_read":
            continue
        key, address, sha = (event.get(k) for k in ("document", "address", "sha256"))
        web = _matches(WEB, key)
        if not (web or _matches(PMC, key)) or not isinstance(address, str) or not _matches(SHA256, sha):
            continue
        via = key in listed
        if not web and event.get("requested") != key and not (event.get("requested") is None and via):
            continue
        proofs = event.get("segments")
        if not isinstance(proofs, dict):
            continue
        if web:
            witnesses = event.get("witnesses")
            if not isinstance(witnesses, dict):
                continue
            proofs = {ref: witnesses[ref] for ref, segment in proofs.items()
                      if _matches(SHA256, segment) and ref in witnesses}
        reads[key, address, sha].append((proofs, via))
    return reads


def public_locator(value, pmc=None):
    if pmc:
        return bool(re.fullmatch(rf"{pmc} (?:abstract|body) (?:{ORDINAL}|table {ORDINAL} / row {ORDINAL})", value))
    return _matches(WEB_LOCATOR, value)


def public_journal(value):
    return (isinstance(value, str) and value.strip() and len(value) <= 180 and value.isprintable()
            and not re.search(r"://|www\.|[<>\\\[\]?#@`]", value, re.I))


def _locator(key, value):
    if _matches(WEB, key):
        if public_locator(value):
            return value
        # HTML headings are source prose. The ordinal is global within the page.
        ordinal = value.rpartition(" / ")[2]
        return ordinal if re.fullmatch(rf"paragraph {ORDINAL}", ordinal) else ""
    if public_locator(value, key):
        return value
    return ""


def _fields(doc, receipts):
    meta = doc["bibliography"]
    key = meta.get("key") or meta["pmc"]
    passages = doc.get("passages")
    if not isinstance(passages, dict) or not receipts:
        return {}
    found = False
    fields, locators = {}, []
    for ref, row in passages.items():
        if (not isinstance(ref, str) or not re.fullmatch(rf"{key}-(0|{ORDINAL})", ref)
                or not isinstance(row, (list, tuple)) or len(row) != 2 or not isinstance(row[1], str)
                or not isinstance(row[0], str) or not row[0] or re.search(r"[\ud800-\udfff]", row[1])):
            continue
        proof = digest(row[1])
        verified = [via for proofs, via in receipts if proofs.get(ref) == proof]
        if not verified:
            continue
        found = True
        if any(verified):
            fields["via"] = "europepmc"
        locator = _locator(key, row[0])
        if locator:
            locators.append((len(ref), ref, locator))
    if not found:
        return {}
    if locators:
        fields["passage"] = min(locators)[2]
    if "key" not in meta:
        fields["pmc"] = key
        doi = meta.get("doi")
        if _matches(DOI, doi) and "://" not in doi:
            fields["doi"] = doi
        journal = meta.get("journal")
        if public_journal(journal):
            fields["journal"] = journal
        years = meta.get("publicationYears")
        if isinstance(years, list) and years and all(
                isinstance(year, str) and re.fullmatch(r"[0-9]{4}", year) for year in years):
            # Match the publication year presented by ResearchDesk.read.
            fields["year"] = min(years)
    return fields


def consulted(source):
    """Resolve the consulted copy. A second publisher address is not a research receipt."""
    url, locator = source.get("url") or "", source.get("locator") or ""
    if not url or not locator or url == locator:
        return url or locator
    if accession(locator) and not accession(url) and url.startswith(("https://", "http://")):
        return locator
    return ""


def trails(state, sources) -> dict:
    """Return evidence-backed fields for the supplied, already authorized sources."""
    if not isinstance(state, dict):
        return {}
    documents = defaultdict(list)
    for doc in _rows(state.get("agentDocuments")):
        identity = _identity(doc)
        if identity:
            documents[identity].append(doc)
    if not documents:
        return {}
    reads = _reads(state.get("agentActions"))
    sources = [source for source in _rows(sources) if isinstance(source.get("id"), str) and source["id"]]
    counts = Counter(source["id"] for source in sources)
    result = {}
    for source in sources:
        sid = source["id"]
        url, locator, title, edition = (source.get(k, "") for k in ("url", "locator", "title", "edition"))
        if counts[sid] != 1 or not all(isinstance(s, str) for s in (url, locator, title, edition)):
            continue
        address = consulted(source)
        candidates = list(documents.get((address, edition, title), ()))
        suffix = " · " + edition
        if edition and title.endswith(suffix):
            candidates.extend(documents.get((address, edition, title[:-len(suffix)]), ()))
        if len(candidates) != 1:
            continue
        doc, = candidates
        meta = doc["bibliography"]
        fields = _fields(doc, reads.get((meta.get("key") or meta["pmc"], doc["url"], doc["document"]), ()))
        if fields:
            result[sid] = fields
    return result

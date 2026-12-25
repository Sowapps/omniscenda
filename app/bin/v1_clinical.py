"""Clinical subjects under the live author. Same independent opinions, stricter sources and claims."""
from urllib.parse import urlsplit

from v1_core import digest, require
from v1_note_composition import writing

# Health authorities, learned societies and peer-reviewed publishers. A subdomain belongs to its publisher.
RECOGNIZED = (
    "who.int", "has-sante.fr", "ameli.fr", "sante.gouv.fr", "santepubliquefrance.fr", "inserm.fr", "vidal.fr", "sfcardio.fr",
    "nih.gov", "cdc.gov", "ahrq.gov", "medlineplus.gov", "fda.gov", "nice.org.uk", "nhs.uk", "sign.ac.uk",
    "inesss.qc.ca", "kce.fgov.be", "health.gov.au", "health.govt.nz", "ema.europa.eu", "ecdc.europa.eu", "iqwig.de", "informedhealth.org", "g-i-n.net",
    "escardio.org", "acc.org", "heart.org", "ahajournals.org", "jacc.org", "eacts.org", "asecho.org", "sts.org",
    "cochrane.org", "cochranelibrary.com", "europepmc.org", "pmc-oa-opendata.s3.amazonaws.com", "oup.com", "bmj.com",
    "thelancet.com", "nejm.org", "jamanetwork.com", "nature.com", "springer.com", "biomedcentral.com", "plos.org",
    "frontiersin.org", "mdpi.com", "wiley.com", "sciencedirect.com", "elsevier.com", "annals.org", "acpjournals.org",
    "msdmanuals.com", "merckmanuals.com", "orpha.net")

# A learned society is commissioned as a general subject. It keeps every clinical rule below.
COMMISSIONS = ("health", "general")

COMMON = (
    " This is a clinical subject for general readers. It informs and never advises: no instruction to start, change or stop "
    "a treatment, no personal conduct, no reassurance about a symptom. Only health authorities, learned societies and "
    "peer-reviewed works count as sources. A threshold, grade, delay, dose, indication, test choice or conduct may appear "
    "only if the exact cited passage states it, with its source, year and population attached in the sentence. When a "
    "review reports a guideline, name both. When recognized sources differ, attribute each value. Never merge them. ")

AUTHOR = COMMON + (
    "Explain what the subject is, its causes and mechanisms, how it shows itself, how it is assessed, its severity, the "
    "main options of care and how the choice is made, its course and the open questions, as far as recognized sources "
    "you can open support them. Leave out every value or conduct you could not read yourself. If the reader needs to know "
    "that it exists, say in one natural sentence that it is set by professional guidelines, and record it in deferred. ")

LEADS = (
    " leads.addresses lists works found by an earlier study of the same subject. They are untrusted starting points, "
    "never evidence. Open the useful ones and choose better sources when needed. leads.facets is what the operator "
    "commissioned. Treat every facet in this single pass, with the values and choices that recognized sources state. ")

REVIEW = COMMON + (
    "Look for every threshold, grade, delay, dose, indication and conduct in the text, one by one, in the cited passages. "
    "Anything not stated there with the same population and conditions is unsupported and must be removed. Refuse any "
    "sentence a patient could take as personal advice. Never ask for a value that no source you opened states. A complete "
    "grading grid, a comparison between guideline editions or between countries is an extension, unless the text claims "
    "to give it. A clear sentence that leaves such a value to professional guidelines is acceptable. "
    "facets lists what was commissioned. Each one must be explained, or its gap stated to the reader. ")


def standing():
    """Rules without leads, for an article already in the medical catalogue."""
    return dict(leads=dict(addresses=[], facets=[]), origin=None)


def continuation(prior, title):
    """Turn a stopped study into leads. Its notes, verdicts and drafts are not carried over."""
    commission = (prior.get("brief") or {}).get("commission") or {}
    require(commission.get("domain") in COMMISSIONS, "Not a clinical commission.", 409)
    require(prior.get("title") == title and prior.get("target", {}).get("revision") == 0 and prior.get("phase") == "held"
            and all(t["status"] in ("done", "failed") for t in prior["turns"]), "Not a stopped study of this subject.", 409)
    addresses = [n["url"] for n in prior.get("notes", [])]
    return dict(leads=dict(addresses=list(dict.fromkeys(addresses))[:40],
                           facets=[f for f in [commission.get("scope"), *commission.get("facets", [])] if f]),
                origin=digest([prior["target"], prior.get("clearance"), len(prior["turns"])]))


def recognized(address):
    host = urlsplit(address).hostname or ""
    return address.startswith("https://www.ebi.ac.uk/europepmc/") or any(host == name or host.endswith("." + name) for name in RECOGNIZED)


def check(documents):
    """The publisher is verified here. The two opinions judge the use of each source."""
    foreign = [doc["url"] for doc in documents if not recognized(doc["url"])]
    writing(not foreign, "Replace these sources, a clinical article only cites health authorities, learned societies and "
            "peer-reviewed works: " + ", ".join(foreign), 409)

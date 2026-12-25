"""Register independently checked Omniscenda research notes for V1 campaigns."""

import hashlib
import ipaddress
import os
from pathlib import Path
import re
import stat
from urllib.parse import urlsplit

from repository import atomic_write, sync_directory
from v1_core import Problem, digest, field, identifier, require
from v1_drafts import evidence_right
from v1_lineage import USES, current_profile, now_utc, requests_evidence
from v1_runner import LocalAPI, MAX_SOURCE_BYTES


FIELDS = {"title", "url", "edition", "origin", "passage", "assessment", "permitted"}
RIGHTS = dict(cite=True, retain=True, display=True, translate=False, redistribute=True)
PROFILE_REASON = "Use of independently verified original Omniscenda factual notes only."
DNS_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", re.ASCII | re.IGNORECASE)
LOCAL_SUFFIXES = {"alt", "arpa", "corp", "example", "home", "internal", "invalid",
                  "lan", "local", "localhost", "onion", "test"}


def _public_url(value):
    # Validate the serialized locator before urlsplit can remove whitespace or controls.
    message = "A strict public HTTPS locator is required."
    require(re.fullmatch(r"https://[a-zA-Z0-9:/?#\[\]@!$&'()*+,;=._~%-]+", value)
            and not re.search(r"%(?![a-fA-F0-9]{2})|%(?:0[0-9a-f]|1[0-9a-f]|7f|5c)",
                              value, re.IGNORECASE), message)
    try:
        parts = urlsplit(value)
        hostname = parts.hostname
    except ValueError as error:
        raise Problem(400, message) from error
    require(hostname and re.fullmatch(r"(?:[a-zA-Z0-9.-]+|\[[a-fA-F0-9:.]+\])(?::443)?", parts.netloc)
            and not re.search(r"[\[\]#]", parts.path + parts.query + parts.fragment), message)
    try:
        address = ipaddress.ip_address(hostname)
    except ValueError:
        labels = hostname.split(".")
        require("[" not in parts.netloc and len(hostname) <= 253 and len(labels) >= 2
                and all(DNS_LABEL.fullmatch(label) for label in labels)
                and labels[-1] not in LOCAL_SUFFIXES
                and not re.fullmatch(r"[0-9]+|0x[0-9a-f]+", labels[-1]), message)
    else:
        require(address.is_global and not address.is_multicast and not address.is_reserved
                and not getattr(address, "is_site_local", False)
                and getattr(address, "ipv4_mapped", None) is None, message)
    return value


def _prepare(source):
    require(type(source) is dict and source.keys() == FIELDS and source["permitted"] is True,
            "An independently verified, permitted Omniscenda note is required.")
    title = field(source, "title", 512)
    edition = field(source, "edition", 512)
    assessment = field(source, "assessment")
    locator = _public_url(field(source, "url", 1024))
    origin = identifier(source["origin"])
    passage = field(source, "passage", MAX_SOURCE_BYTES)
    for value in (title, edition, assessment, passage):
        require(not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff]", value),
                "Invalid control character or Unicode text.")
    raw = passage.encode("utf-8")
    require(len(raw) <= MAX_SOURCE_BYTES, "Passage exceeds the byte limit of one work.")
    return dict(source=title, edition=edition, locator=locator, origin=origin, custody="retained",
                digest=hashlib.sha256(raw).hexdigest(), rights=RIGHTS), assessment, raw


def _call(api, domain, operation, *, precondition=None, **data):
    body = dict(data, domain=domain)
    token = "commission-" + digest([operation, body])
    return api(operation, body, token, precondition=precondition)


def _edition_ids(ctx, data, *, locator=None):
    query = """SELECT id FROM records WHERE kind='evidence' AND domain=?
               AND json_extract(content, '$.source')=? AND json_extract(content, '$.edition')=?"""
    params = [ctx.domain, data["source"], data["edition"]]
    if locator is not None:
        query += " AND json_extract(content, '$.locator')=?"
        params.append(locator)
    return (key for key, in ctx.db.execute(query, params))


def _ensure_profile(admin, domain, data):
    identity = dict(id=data["source"], edition=data["edition"])
    if _call(admin, domain, "S01", **identity)["profile"] is not None:
        return

    def unused_edition(ctx):
        require(next(_edition_ids(ctx, data), None) is None,
                "An existing edition needs its own source profile decision.", 409)

    _call(admin, domain, "S02", **identity, revision=0, classification="identified",
          grants=[{"use": use} for use in USES], restrictions=[], reason=PROFILE_REASON,
          precondition=unused_edition)


def _store_passage(home, key, raw):
    folder = home / "passages"
    path = folder / key
    try:
        folder.mkdir(mode=0o700, exist_ok=True)
        info = folder.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
                and not info.st_mode & 0o077, "Private passage store unavailable.", 409)
        try:
            atomic_write(path, raw)
        except FileExistsError:
            with os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW), "rb") as stream:
                info = os.fstat(stream.fileno())
                require(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid()
                        and info.st_nlink == 1 and not info.st_mode & 0o077
                        and info.st_size == len(raw) and stream.read(len(raw) + 1) == raw,
                        "Existing passage is unsafe or differs from the verified note.", 409)
            sync_directory(folder)
        sync_directory(home)
    except OSError as error:
        raise Problem(409, "Private passage store unavailable.") from error


def _check_prior(ctx, data, *, exclude=None):
    for key in _edition_ids(ctx, data, locator=data["locator"]):
        if key == exclude:
            continue
        row = ctx.get("evidence", key)
        require(row["digest"] != data["digest"],
                "The passage already exists without a matching commissioning receipt.", 409)
        require(row["status"] == "verified" and not row.get("held") and not row.get("revoked")
                and not row["restrictions"] and all(evidence_right(row, use, ctx.now)
                                                   for use, allowed in RIGHTS.items() if allowed),
                "Existing evidence at this locator needs a separate review.", 409)


def _register_note(home, author, admin, domain, data, assessment, raw, expected=None):
    def on_cache_miss(ctx):
        require(expected is None, "Missing prior passage receipt.", 409)
        _check_prior(ctx, data)

    if expected is None:
        _ensure_profile(admin, domain, data)
    receipt = _call(author, domain, "P10", **data, precondition=on_cache_miss)
    if expected is not None:
        require(receipt["evidenceId"] == expected, "Prior passage receipt mismatch.", 409)
    evidence = receipt["evidenceId"]
    current = _call(admin, domain, "P11", id=evidence)
    if current["authenticated"]:
        return evidence
    require(expected is None, "Prior evidence is no longer authenticated.", 409)

    def initial_verification(ctx):
        row = ctx.get("evidence", evidence)
        require(row["revision"] == receipt["revision"] and not row["authenticated"]
                and row["status"] == "unverified" and not row["restrictions"]
                and all(row[name] == value for name, value in data.items() if name != "rights"),
                "Evidence changed before initial verification.", 409)
        _check_prior(ctx, data, exclude=evidence)
        profile = current_profile(ctx, row["source"], row["edition"])
        use = requests_evidence.source_use(row, profile, "store", {"domain": domain}, now=now_utc(ctx))
        require(use["verdict"] == "allowed", "The source profile does not allow retention.", 409)
        _store_passage(home, row["digest"], raw)

    _call(admin, domain, "P14", id=evidence, revision=receipt["revision"], rights=RIGHTS,
          restrictionId=receipt["verificationId"], reason=assessment,
          verification="commission-" + digest([domain, evidence, data["digest"], assessment]),
          precondition=initial_verification)
    return evidence


def register(home, team, admin, sources, *, domain="general", expected=None):
    """Return evidence IDs in input order for attested original factual notes.

    The caller supplies already reviewed notes and their rights rationale. The
    author records the evidence and an independent operator or verifier attests
    it. Existing source profiles and evidence decisions remain controlling.
    """
    identifier(domain)
    require(type(sources) is list, "Expected a list of research notes.")
    notes = [_prepare(source) for source in sources]
    author = team.get("author")
    require(isinstance(home, Path) and isinstance(author, LocalAPI) and isinstance(admin, LocalAPI)
            and author.home == admin.home == home, "Use LocalAPI clients for the same private instance.")
    if not notes:
        return []
    writer = _call(author, domain, "O01")
    verifier = _call(admin, domain, "O01")
    require("P10" in writer["actions"] and {"P11", "P14", "S01", "S02"} <= set(verifier["actions"]),
            "Commissioning grants unavailable.", 403)
    require(writer["id"] != verifier["id"] and writer["controller"] != verifier["controller"]
            and (verifier["kind"] == "human" or
                 (verifier.get("editorialRole") == "verifier" and verifier["controller"] == verifier["id"])),
            "An independent source verifier is required.", 403)
    return [_register_note(home, author, admin, domain, *note, expected=(expected or {}).get(i))
            for i, note in enumerate(notes)]

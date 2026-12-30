"""Read-only inventory of outline proposals and lexical mentions in current knowledges."""
import json
from itertools import islice, product
from unicodedata import normalize

from knowledge_edition import readable
from v1_core import digest as edition_digest
from v1_granularity import KINDS, passages as cited_parts, review_stamp
from v1_layout import digest, texts
from v1_subjects import alike
from v1_links import Names, around, passages, short, usable


def object_at(path):
    """Read an optional study object without following a study file symlink."""
    if path.is_symlink() or not path.is_file():
        return {}
    try:
        value = json.loads(path.read_bytes())
    except (ValueError, OSError):
        return {}
    return value if isinstance(value, dict) else {}


def text_field(value):
    return isinstance(value, str) and bool(value.strip()) and value.isprintable()


def proof(record, finding):
    """Check that the receipt still points to a verbatim excerpt and its exact references."""
    number, quote = finding.get("passage"), finding.get("quote")
    if type(number) is not int or not isinstance(quote, str) or len(quote) < 12:
        return None
    part = cited_parts(record).get(number)
    if not part or finding.get("refs") != part["refs"] or quote not in part["text"]:
        return None
    return dict(part=number - 1, digest=digest(part["text"]), quote=quote, refs=list(part["refs"]))


def matches_review(record, records, topics, review, names, dossiers):
    """A numbered finding cannot authenticate a modified proposal on its own."""
    if "topics" in review:
        return review["topics"] == edition_digest(topics)
    rows = []
    for topic, finding in zip(topics, review["findings"]):
        row = dict(number=finding["number"], topic=topic, resolution=finding.get("resolution"))
        if row["resolution"] == "candidate":
            key = finding.get("target")
            if isinstance(key, str) and key in records:
                keys = [key]
            elif key is None and finding.get("status") == "open" and isinstance(topic, dict) and text_field(topic.get("title")):
                # Earlier open findings omitted the candidate. Verify the whole receipt,
                # never upgrade the open finding to a link.
                aliases = {}
                for k, meta in names.items():
                    earlier = [old["title"] for old in dossiers[k].entry.get("versions", [])
                               if old.get("id") == k and readable(old)]
                    aliases[k] = (meta["forms"] + earlier, None)
                # Old aliases were not versioned. Prefer known matches, then consult
                # retained editions even when none of their names survived.
                preferred = alike([topic["title"]], aliases)
                keys = list(dict.fromkeys([*preferred, *(k for k in records if dossiers[k].entry.get("versions")),
                                           *records]))
                keys.remove(record["id"])
            else:
                return False
            versions = []
            for k in keys:
                for target in [records[k], *reversed(dossiers[k].entry.get("versions", []))]:
                    if not readable(target) or target["id"] != k:
                        continue
                    candidate = dict(id=k, revision=target["revision"], title=target["title"], introduction=target["lead"][:800])
                    versions.append(dict(row, candidate=candidate))
            rows.append(versions)
        else:
            rows.append([row])
    # Historical introductions can authenticate the old outline only. Matching a link
    # still requires current evidence below. Bound work for ambiguous legacy records.
    return any(review.get("stamp") == review_stamp(record, list(group), legacy="additions" not in review)
               for group in islice(product(*rows), 4096))


def proposals(folder, records, issues, *, names, dossiers, selected=None):
    """Join numbered findings to their outline only for the exact delivered edition."""
    if not (folder / "outline-review.json").exists():
        return
    delivered = object_at(folder / "state.json").get("delivered")
    source = delivered.get("article") if isinstance(delivered, dict) else None
    if selected is not None and isinstance(source, str) and source not in selected:
        return
    if not isinstance(source, str) or source not in records:
        issues.append(dict(study=folder.name, reason="no-current-source"))
        return
    record = records[source]
    revision = record["revision"]
    review = object_at(folder / "outline-review.json")
    if (type(delivered.get("revision")) is not int or delivered["revision"] != revision
            or review.get("subject") != source or type(review.get("revision")) is not int
            or review["revision"] != revision or review.get("edition") != edition_digest(record)):
        issues.append(dict(study=folder.name, reason="edition-mismatch"))
        return
    outline = object_at(folder / "outline.json").get("plan")
    topics = outline.get("topics") if isinstance(outline, dict) else None
    findings = review.get("findings")
    if (not isinstance(topics, list) or not isinstance(findings, list)
            or len(topics) != len(findings)
            or any(not isinstance(f, dict) or type(f.get("number")) is not int or f["number"] != n
                   for n, f in enumerate(findings, 1))):
        issues.append(dict(study=folder.name, reason="outline-review-mismatch"))
        return

    if not matches_review(record, records, topics, review, names, dossiers):
        issues.append(dict(study=folder.name, reason="unverified-outline"))
        return

    for i, lead in enumerate(review.get("additions", []), len(topics) + 1):
        part = cited_parts(record).get(lead.get("passage")) if isinstance(lead, dict) else None
        if part and text_field(lead.get("title")) and lead["title"] in part["text"] and lead.get("kind") in KINDS:
            yield lead["title"], dict(study=folder.name, number=i, source=source, revision=revision,
                                      kind=lead["kind"], representation="undecided", resolution="unknown",
                                      status="open", evidence=None, reason=lead.get("reason"), origin="final-text")
    for topic, finding in zip(topics, findings):
        number = finding["number"]
        if (not isinstance(topic, dict) or not text_field(topic.get("title")) or topic.get("kind") not in KINDS
                or topic.get("representation") not in ("separate-record", "within-subject", "undecided")
                or finding.get("status") not in ("open", "supported")
                or finding.get("resolution") not in ("missing", "ambiguous", "candidate")):
            issues.append(dict(study=folder.name, number=number, reason="invalid-proposal"))
            continue
        if topic["representation"] == "within-subject":
            continue
        evidence = None
        if (finding["status"] == "supported" and "pending" not in review
                and finding["resolution"] != "ambiguous" and topic["representation"] == "separate-record"):
            evidence = proof(record, finding)
        if finding["status"] == "supported" and evidence is None:
            issues.append(dict(study=folder.name, number=number, reason="unverified-proof"))
        target, identity = finding.get("target"), finding.get("identity")
        current = records.get(target) if isinstance(target, str) and target != source else None
        verified = (evidence and finding["resolution"] == "candidate" and current
                and type(finding.get("revision")) is int and finding["revision"] == current["revision"]
                and isinstance(identity, str) and len(identity) >= 12 and identity in current["lead"])
        if verified and selected is None:
            continue
        title = normalize("NFC", " ".join(topic["title"].split()))
        yield title, dict(study=folder.name, number=number, source=source, revision=revision,
                          kind=topic["kind"], representation=topic["representation"],
                          rationale=topic.get("rationale"), resolution=finding["resolution"],
                          status="supported" if evidence else "open", reason=finding.get("reason"),
                          review_pending=review.get("pending"),
                          reviewed_target=target if isinstance(target, str) else None,
                          reviewed_target_revision=finding.get("revision") if type(finding.get("revision")) is int else None,
                          evidence=evidence, **({"verified": True} if verified else {}))


def names_for(title, metadata):
    """Keep the full title even when it contains a qualifier in parentheses."""
    forms = [title, short(title)]
    if metadata.get("title") == title:
        forms.extend(form for form in metadata.get("forms", []) if usable(form))
    # Reserve the full title in both sentence positions until its names are classified.
    # This excludes shorter nested terms. It never approves a destination.
    return dict(proper=metadata.get("proper", False) is True,
                forms=list(dict.fromkeys(form for form in forms if form)))


def proposed_names(title, rows):
    """Use a lowercase spelling only when it occurs in a verified excerpt for this topic."""
    names = dict(names_for(title, {}), proper=True)
    base = short(title)
    lower = base[:1].lower() + base[1:]
    if lower != base and sum(char.isupper() for char in base) == 1:
        matcher = Names({"lower": dict(proper=True, forms=[lower])})
        if any(row["evidence"] and any(matcher.found(row["evidence"]["quote"])) for row in rows):
            names["forms"].append(lower)
    return names


def inventory(dossiers, studies, *, selected=None):
    """Return topics, passages and study issues as JSON data for private review.

    Text locators use zero-based part numbers (lead first), SHA-256 digests
    and half-open UTF-8 byte ranges on stripped text. Counts are descriptive.
    """
    records, names, grouped, issues = {}, {}, {}, []
    for key in sorted(dossiers):
        dossier = dossiers[key]
        if not dossier.withdrawn:
            record = dossier.entry["article"]
            if record["id"] == key and record["revision"] == dossier.revision and readable(record):
                records[key] = record
                names[key] = names_for(record["title"], dossier.links.get("names", {}))

    if studies.is_dir():
        for folder in sorted(studies.iterdir()):
            if not folder.is_symlink() and folder.is_dir():
                for title, row in proposals(folder, records, issues, selected=selected, names=names, dossiers=dossiers):
                    grouped.setdefault(title, []).append(row)
    else:
        issues.append(dict(reason="studies-unavailable"))

    # A restored instance may have no studies. Recover confirmed names and
    # spellings from public decisions, never a new assertion from a name alone.
    confirmed, spellings = {}, {}
    for key, record in records.items():
        for sid, ref in dossiers[key].meta.get("navigation", {}).get("references", {}).items():
            if sid not in confirmed or ref["generation"] > confirmed[sid]["generation"]:
                confirmed[sid] = ref
            if ref["anchor"]:
                stamp, start, end = ref["anchor"]
                for text in texts(record):
                    if digest(text.strip()) == stamp:
                        term = text.strip().encode()[start:end].decode()
                        spellings.setdefault(sid, set()).add(term)
            elif ref.get("proof"):
                for text in texts(record):
                    if digest(text.strip()) == ref["proof"]["digest"]:
                        names_in_proof = proposed_names(ref.get("original_title", ref["title"]),
                                                        [{"evidence": {"quote": text.strip()}}])
                        spellings.setdefault(sid, set()).update(names_in_proof["forms"])
    identities = {}
    for sid, ref in sorted(confirmed.items()):
        identities.setdefault(ref["title"], []).append(sid)
        grouped.setdefault(ref["title"], [])
    catalogue = Names(names)
    proper = {form for entry in names.values() if entry["proper"] for form in entry["forms"]}
    classified = {dossiers[key].meta["navigation"]["binding"]: entry for key, entry in names.items()
                  if entry["proper"] and "binding" in dossiers[key].meta.get("navigation", {})}
    topics, mention_sources, counts = {}, {}, {}
    for title, rows in sorted(grouped.items()):
        label = "proposal:" + title
        subjects = identities.get(title, [])
        constrained = [classified[sid] for sid in subjects if sid in classified]
        if constrained:
            # The search dictionary of a published proper name is authoritative.
            # Neither a pending title nor an old occurrence grants another form.
            names[label] = dict(proper=True, forms=sorted({form for entry in constrained for form in entry["forms"]}))
        else:
            names[label] = proposed_names(title, rows)
            for term in sorted({term for sid in subjects for term in spellings.get(sid, ())}):
                if term not in names[label]["forms"]:
                    names[label]["forms"].append(term)
        matches = {key for form in names[label]["forms"] for key in catalogue.targets(form)}
        topics[label] = dict(title=title, proposals=rows, subjects=subjects, catalogue_matches=sorted(matches),
                             proposal_source_count=len({row["source"] for row in rows}))
        mention_sources[label], counts[label] = set(), 0

    found = []
    if topics:
        # A longer proposal reserves its full span, even before a lower-case
        # form has enough evidence to count it as a mention in its own right.
        reserved = sorted({form for label in topics for form in names[label]["forms"]
                           if " " in form and form not in proper})
        if reserved:
            names["reserved"] = dict(proper=False, forms=reserved)
        matcher = Names(names)
        for key, record in records.items():
            if selected is not None and key not in selected:
                continue
            raw = dossiers[key].layout
            layout = json.loads(raw) if raw else None
            parts = [text.strip() for text in texts(record)]
            digests = [digest(text) for text in parts]
            for part, start, end, targets in passages(key, record, matcher, layout):
                labels = [label for label in targets if label in topics]
                if not labels:
                    continue
                body = parts[part]
                found.append(dict(source=key, revision=record["revision"], part=part, digest=digests[part],
                                  start=len(body[:start].encode()), end=len(body[:end].encode()),
                                  text=body[start:end], passage=around(body, start, end),
                                  topics=[topics[label]["title"] for label in labels],
                                  catalogue_matches=[target for target in targets if target in records]))
                for label in labels:
                    mention_sources[label].add(key)
                    counts[label] += 1
    for label, topic in topics.items():
        topic.update(mention_source_count=len(mention_sources[label]), passage_count=counts[label])
    return dict(topics=list(topics.values()), passages=found, issues=issues)

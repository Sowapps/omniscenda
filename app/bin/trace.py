#!/usr/bin/env python3
"""Audit the current Private V1 catalogue in one owner-controlled Linux instance.

Run python3 bin/trace.py INSTANCE [--review-directory BATCH] ...
Each optional private batch contains plan.json, assessment.json, decisions.json,
sources.json and articles/. Supply separate batches for imports, appends and
founder corrections of imported articles. Correction plans must match the
receipt and the retained predecessor and revised article. Verified local
reviews leave external publisher custody, reviewer independence and authority
open. Reviewed articles can declare source IDs in leadRefs and in refs on each
relation. Verified links report source ordinals.
INSTANCE contains data/state.json and must
be named explicitly. Use --platform for a trusted copy of the matching platform
when this script is outside its bin directory. The store is opened read-only
under its shared directory lock. No keys, caches, services or network are used.

Output is one JSON object. Record references are report-local ordinals, with
platform-generated workflow IDs when available. Coverage measures recorded
evidence links. Original edition custody, legal validity, controller
independence, composition, translated editions, exports and live HTTP serving
require separate verification. Projection is the current PHP
reader's catalogue filtering before language and page composition. Without PHP
and the matching source, native bindings and projection remain unverified.

Exit 0 when all reported links are complete, 1 for an unreadable or invalid
store or supplied review batch, or 2 when the audit finds gaps or cannot check
the native projection.
"""

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from storage_path import instance_path, storage_path


DIGEST = re.compile(r"(?:sha256:)?[0-9a-f]{64}", re.IGNORECASE | re.ASCII)
ROLES = {"founder", "operator", "author", "reviewer", "validator", "worker"}
LIMITS = [
    "current_catalogue_only", "reader_filter_before_translation_and_page_composition",
    "no_external_source_or_legal_verification", "no_verification_of_live_grants_or_controllers",
    "import_review_artifacts_are_not_retained_in_store",
    "correction_review_artifacts_are_not_retained_in_store", "no_external_edition_custody_verification",
]


class StoreError(Exception):
    """Fixed diagnostic suitable for JSON output."""


def obj(value):
    return value if isinstance(value, dict) else {}


def seq(value):
    return value if isinstance(value, list) else []


def string(value):
    return isinstance(value, str) and bool(value.strip())


def numeric(value):
    return type(value) is int and value > 0


def digest(value):
    return isinstance(value, str) and DIGEST.fullmatch(value) is not None


def timestamp(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})", value
    ):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except (ValueError, OverflowError):
        return None


def parse_json(raw):
    def pairs(items):
        result = dict(items)
        if len(result) != len(items):
            raise StoreError("duplicate_json_key")
        return result

    def finite(value):
        number = float(value)
        if not math.isfinite(number):
            raise StoreError("nonfinite_store_number")
        return number

    return json.loads(raw, object_pairs_hook=pairs, parse_float=finite, parse_constant=finite)


def decode_store(raw):
    envelope = obj(parse_json(raw.decode("utf-8")))
    if set(envelope) != {"version", "payload", "sha256"} or type(envelope["version"]) is not int or envelope["version"] != 1:
        raise StoreError("unsupported_store_envelope")
    payload = envelope["payload"]
    if not isinstance(payload, str):
        raise StoreError("invalid_store_payload")
    if hashlib.sha256(("1\n" + payload).encode("utf-8")).hexdigest() != envelope["sha256"]:
        raise StoreError("store_checksum_mismatch")
    state = parse_json(payload)
    if state == []:
        state = {}
    if not isinstance(state, dict):
        raise StoreError("invalid_store_payload")
    stack = [(state, 1)]
    while stack:
        item, depth = stack.pop()
        if isinstance(item, (dict, list)):
            if depth >= 512:
                raise StoreError("store_depth_exceeded")
            children = item.values() if isinstance(item, dict) else item
            stack.extend((child, depth + 1) for child in children)
            if isinstance(item, dict):
                for key in item:
                    key.encode("utf-8")
        elif isinstance(item, str):
            item.encode("utf-8")
    for field in ("catalog", "catalogVersions", "heads", "queue", "researchRuns", "missions"):
        if field in state and not isinstance(state[field], dict) and state[field] != []:
            raise StoreError("invalid_store_index")
    for field in ("history", "researchLog"):
        if field in state and not isinstance(state[field], list):
            raise StoreError("invalid_store_log")
    return state, payload


def private_fd(fd, regular=False):
    details = os.fstat(fd)
    kind = stat.S_ISREG if regular else stat.S_ISDIR
    if not kind(details.st_mode) or details.st_uid != os.geteuid() or details.st_mode & 0o077:
        raise StoreError("instance_owner_or_permissions")
    if regular and details.st_nlink != 1:
        raise StoreError("state_file_has_multiple_links")


def private_directory(instance):
    path = storage_path(instance, relative=True)
    directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    home = os.open(path.anchor, directory_flags)
    try:
        for component in path.parts[1:]:
            child = os.open(component, directory_flags, dir_fd=home)
            os.close(home)
            home = child
        private_fd(home)
        return home
    except BaseException:
        os.close(home)
        raise


def review_file(directory, name, expected=None):
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    with os.fdopen(fd, "rb") as stream:
        private_fd(fd, regular=True)
        raw = stream.read(16 * 1024 * 1024 + 1)
    actual = hashlib.sha256(raw).hexdigest()
    if len(raw) > 16 * 1024 * 1024 or (expected is not None and actual != expected):
        raise StoreError("review_file_mismatch")
    data = parse_json(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise StoreError("invalid_review_file")
    return data, actual


class Review(NamedTuple):
    seal: str
    article_digest: str
    article: dict
    sources: dict
    reference_policies: dict
    presentation: list | dict


def correction_receipt(event):
    return (event.get("status") == "corrected" and numeric(event.get("version"))
            and digest(event.get("plan")) and recorded_event(event, ("founder",)))


def check_replacement(plan, receipt, documents, subject, article):
    target = obj(obj(plan.get("sourceReplacement")).get("to"))
    intent, url = receipt.get("sourceReplacement"), target.get("url")
    approval = obj(documents["sources"].get(url)) if string(url) else {}
    if (receipt.get("op") != "correct" or not digest(intent) or not digest(target.get("sha256"))
            or approval.get("replacement") != intent or approval.get("decision") != "accept"
            or subject not in seq(approval.get("appliesTo"))
            or any(documents[key][subject].get("replacement") != intent for key in ("assessment", "decisions"))):
        raise StoreError("replacement_review_unbound")
    matches = [obj(source) for source in seq(article.get("sources"))
               if obj(source).get("id") == target.get("id")]
    if (len(matches) != 1 or matches[0].get("digest") != target["sha256"]
            or any(matches[0].get(key) != target.get(key) for key in ("url", "edition", "locator"))):
        raise StoreError("replacement_review_unbound")


def read_reviews(paths, history):
    accepted = defaultdict(list)
    for raw in history:
        event = obj(raw)
        if (event.get("op") in ("import", "append") and event.get("status") == "imported"
                and digest(event.get("id")) and numeric(event.get("version"))
                and recorded_event(event, ("operator",))):
            accepted[event["id"]].append(event)
        elif event.get("op") == "correct" and correction_receipt(event):
            accepted[event["plan"]].append(event)
    result = {}
    for path in paths:
        directory = private_directory(path)
        try:
            plan, seal = review_file(directory, "plan.json")
            if (len(accepted[seal]) != 1 or plan.get("scope") != "local_sample_reference"
                    or plan.get("assessment") == plan.get("decisions") or not obj(plan.get("articles"))):
                raise StoreError("review_plan_unbound")
            receipt, = accepted[seal]
            correction = receipt["op"] == "correct"
            revision = receipt.get("revision") if correction else 1
            if correction and (
                not numeric(revision) or revision < 2 or not string(receipt.get("id"))
                or set(plan["articles"]) != {receipt["id"]}
                or not numeric(plan.get("version")) or plan["version"] != receipt["version"] - 1
                or not digest(receipt.get("previous")) or plan.get("previous") != receipt["previous"]
                or not string(plan.get("reason"))
                or plan["reason"].strip(" \t\n\r\0\x0b") != receipt.get("reason")
            ):
                raise StoreError("review_plan_unbound")
            documents = {}
            for name in ("assessment", "decisions", "sources"):
                if not digest(plan.get(name)):
                    raise StoreError("review_digest_missing")
                documents[name], _ = review_file(directory, name + ".json", plan[name])
            articles = os.open("articles", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory)
            try:
                private_fd(articles)
                for subject, entry in plan["articles"].items():
                    filename = obj(entry).get("file")
                    if (not string(filename) or not re.fullmatch(r"[a-zA-Z0-9_-]+[.]json", filename)
                            or not digest(entry.get("sha256")) or (subject, revision) in result):
                        raise StoreError("invalid_review_article")
                    article, identity = review_file(articles, filename, entry["sha256"])
                    if (article.get("id") != subject or not numeric(article.get("revision"))
                            or article["revision"] != revision):
                        raise StoreError("invalid_review_article")
                    for role in ("assessment", "decisions"):
                        decision = obj(documents[role].get(subject))
                        if (decision.get("decision") != "accept" or decision.get("sha256") != identity
                                or not string(decision.get("reason"))):
                            raise StoreError("invalid_review_decision")
                    if "sourceReplacement" in plan or "sourceReplacement" in receipt:
                        check_replacement(plan, receipt, documents, subject, article)
                    result[subject, revision] = Review(
                        seal, identity, article, documents["sources"], obj(plan.get("referencePolicies")),
                        entry.get("presentation", {}),
                    )
            finally:
                os.close(articles)
        finally:
            os.close(directory)
    return result


def matches_correction(review, event, row):
    if review.seal != event["plan"] or review.article_digest != row.get("evidenceDigest"):
        return False
    # A later hold changes availability, never the identity of the reviewed edition.
    actual, expected = seq(row.get("sources")), seq(review.article.get("sources"))
    if not expected or len(actual) != len(expected):
        return False
    for current, original in zip(actual, expected):
        if any(obj(current).get(key) != obj(original).get(key)
               for key in ("id", "title", "url", "locator", "edition", "digest")):
            return False
    # The importer applies the plan's presentation before Service stores the revised facts.
    presentation = review.presentation
    if isinstance(presentation, list):
        presentation = dict(enumerate(presentation))
    else:
        presentation = obj(presentation)
    facts = review.article.get("facts")
    if not isinstance(facts, list) or not all(isinstance(fact, dict) for fact in facts):
        return False
    expected_facts = []
    for index, fact in enumerate(facts):
        fmt = presentation.get(str(index), presentation.get(index))
        expected_facts.append(fact if fmt is None else fact | {"presentation": fmt})
    if row.get("leadRefs", []) != review.article.get("leadRefs", []):
        return False
    for field, expected in (("lead", review.article.get("lead")), ("relations", review.article.get("relations")),
                            ("sections", review.article.get("sections")), ("facts", expected_facts)):
        if json.dumps(row.get(field), sort_keys=True) != json.dumps(expected, sort_keys=True):
            return False
    return True


def read_store(instance):
    home = private_directory(instance)
    directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    try:
        data = os.open("data", directory_flags, dir_fd=home)
        try:
            private_fd(data)
            # Same directory flock as Store.php. Refuse a busy instance without waiting.
            fcntl.flock(data, fcntl.LOCK_SH | fcntl.LOCK_NB)
            fd = os.open("state.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=data)
            with os.fdopen(fd, "rb") as stream:
                private_fd(stream.fileno(), regular=True)
                return decode_store(stream.read())
        finally:
            os.close(data)
    finally:
        os.close(home)


def native_checks(payload, platform):
    php = shutil.which("php")
    if not php or not (platform / "src/PrivateV1/Store.php").is_file():
        return {}
    try:
        process = subprocess.run(
            [php, "-d", "display_errors=0", "-d", "log_errors=0", "-d", "auto_prepend_file=",
             "-d", "auto_append_file=", "bin/private.php", "trace-projection"],
            cwd=platform, input=payload, encoding="utf-8", capture_output=True, timeout=30, check=True,
        )
        return obj(parse_json(process.stdout))
    except (OSError, ValueError, UnicodeError, subprocess.SubprocessError, StoreError):
        return {}


def require(gaps, condition, code):
    if not condition:
        gaps.add(code)


def actor_observation(event, actor_key="actor"):
    actor = event.get(actor_key)
    identity = obj(actor) if isinstance(actor, dict) else {"id": actor}
    role = event.get("role")
    if not isinstance(role, str) or role not in ROLES:
        role = None
    controller = any(string(record.get(field)) for record in (identity, event)
                     for field in ("controller", "controllerId", "controller_id"))
    at = timestamp(event.get("at"))
    result = {
        "identity": "recorded" if string(identity.get("id")) else "unknown",
        "controller": "recorded" if controller else "unknown",
        "role": role,
        "at": at.isoformat() if at else None,
    }
    if numeric(event.get("version")):
        result["event_version"] = event["version"]
    return result


def recorded_event(event, roles):
    role = event.get("role")
    actor = event.get("actor")
    if isinstance(actor, dict):
        actor = actor.get("id")
    return role in roles and string(actor) and timestamp(event.get("at")) is not None


def policy_status(policy):
    keys = ("revoked", "read", "reference", "quote", "export")
    if not all(type(policy.get(key)) is bool for key in keys):
        return "missing"
    if policy["revoked"] or not (policy["read"] and policy["reference"]):
        return "restricted"
    end = policy.get("expires_at")
    if end is None:
        return "recorded"
    now = datetime.now(timezone.utc)
    if type(end) is int:
        return "restricted" if end <= now.timestamp() else "recorded"
    parsed = timestamp(end)
    if parsed is None:
        return "missing"
    return "restricted" if parsed <= now else "recorded"


def credited(policy):
    return string(policy.get("attribution")) and any(
        char.isalnum() and char not in "\u115f\u1160\u3164\uffa0" for char in policy["attribution"]
    )


def generated(value, pattern):
    return value if isinstance(value, str) and re.fullmatch(pattern, value, re.ASCII) else None


def import_citations(refs, reviewed_refs, verified_sources):
    bound = (isinstance(refs, list) and bool(refs) and all(string(ref) for ref in refs)
             and len(set(refs)) == len(refs) and refs == reviewed_refs)
    if not bound or not all(ref in verified_sources for ref in refs):
        return bound, []
    return bound, [verified_sources[ref] for ref in refs]


class Audit:
    def __init__(self, state, native, reviews=None):
        self.reviews = reviews or {}
        self.catalog = obj(state.get("catalog"))
        self.versions = obj(state.get("catalogVersions"))
        self.queue = obj(state.get("queue"))
        self.missions = obj(state.get("missions"))
        self.runs = obj(state.get("researchRuns"))
        self.native = native
        self.projection = native.get("projection")
        self.findings = []
        self.events = defaultdict(list)
        self.research_events = defaultdict(list)
        self.research_controls = defaultdict(list)
        self.publication_controls = defaultdict(list)
        self.reference_controls = defaultdict(list)
        self.imports = []
        for raw in seq(state.get("history")):
            event = obj(raw)
            operation, target = event.get("op"), event.get("id")
            if operation in ("import", "append"):
                self.imports.append(event)
            if isinstance(operation, str) and isinstance(target, str):
                self.events[operation, target].append(event)
            if operation == "reconsider" and isinstance(target, str):
                url = event.get("url")
                if string(url):
                    self.reference_controls[url].append(event)
                else:
                    self.publication_controls[target].append(event)
            if operation == "restore":
                for article in seq(event.get("articles")):
                    if isinstance(article, str):
                        self.publication_controls[article].append(event)
        for raw in seq(state.get("researchLog")):
            event = obj(raw)
            run = event.get("run")
            step = obj(event.get("details")).get("step")
            if event.get("event") == "researchreply" and isinstance(run, str) and isinstance(step, str):
                self.research_events[run, step].append(event)
            if event.get("event") in ("researchhold", "researchrelease") and isinstance(run, str):
                self.research_controls[run].append(event)

    def finding(self, kind, key, revision, projection, gaps, state=None, **details):
        self.findings.append({
            "kind": kind, "article": key, "revision": revision, "projection": projection,
            "state": state, "coverage": "complete" if not gaps else "incomplete",
            "gaps": sorted(gaps), **details,
        })

    def admission(self, subject, row, binding, gaps):
        proposal_id = binding.get("proposal")
        if not isinstance(proposal_id, str):
            gaps.add("proposal_missing")
            return {}, {}
        proposal = obj(self.queue.get(proposal_id))
        record = obj(proposal.get("record"))
        mission = binding.get("mission")
        base = binding.get("recordRevision", row.get("revision"))
        published = binding.get("publishedRevision", row.get("revision"))
        require(gaps, proposal.get("id") == proposal_id and record.get("id") == subject
                and numeric(base) and record.get("revision") == base, "proposal_revision_unbound")
        require(gaps, isinstance(mission, str) and proposal.get("mission") == mission
                and obj(self.missions.get(mission)).get("id") == mission, "mission_unbound")
        require(gaps, proposal.get("sourceStatus") == "allowed", "source_decision_unavailable")
        native = obj(obj(self.native.get("proposals")).get(proposal_id))
        require(gaps, native and native.get("digest") == binding.get("recordDigest"), "record_digest_unverified")
        require(gaps, native.get("supported") is True, "assessment_binding_unverified")

        decisions = {}
        decision_versions = []
        expected_roles = {"allow": ("validator", "founder"), "assess": ("reviewer", "founder"),
                          "approve": ("validator", "founder")}
        for operation, roles in expected_roles.items():
            stamp = obj(obj(binding.get("decisions")).get(operation))
            matched = [
                event for event in self.events[operation, proposal_id]
                if numeric(stamp.get("version")) and all(event.get(field) == stamp.get(field)
                    for field in ("version", "actor", "role", "at"))
                and digest(proposal.get("evidenceHash")) and event.get("evidenceHash") == proposal["evidenceHash"]
                and recorded_event(event, roles) and event.get("actor") != proposal.get("author")
            ]
            if len(matched) != 1:
                gaps.add(operation + "_decision_unbound")
                continue
            event, = matched
            decisions[operation] = actor_observation(event)
            decision_versions.append(event["version"])
            if operation == "assess":
                require(gaps, event.get("assessment") == proposal.get("assessment") and
                        event.get("actor") == proposal.get("assessor"), "assessment_event_unbound")
            if operation == "approve":
                require(gaps, event.get("actor") != proposal.get("assessor") and
                        event.get("role") != proposal.get("assessorRole") and
                        event.get("status") == "approved", "approval_authority_unbound")
        releases = [
            event for event in self.events["publish", subject]
            if numeric(published) and event.get("proposal") == proposal_id and event.get("mission") == mission
            and event.get("revision") == published and event.get("status") == "published"
            and event.get("rightsReviewed") is True and digest(event.get("previewDigest"))
            and event.get("decisions") == binding.get("decisions") and numeric(event.get("version"))
            and recorded_event(event, ("founder", "validator"))
        ]
        if len(releases) == 1:
            decisions["publish"] = actor_observation(releases[0])
            decision_versions.append(releases[0]["version"])
        else:
            gaps.add("publication_decision_unbound")
        require(gaps, len(decision_versions) == 4 and decision_versions == sorted(set(decision_versions)),
                "decision_sequence_unverified")
        submissions = [event for event in self.events["submit", proposal_id]
                       if recorded_event(event, ("author",)) and numeric(event.get("version"))
                       and event.get("actor") == proposal.get("author") and
                       event.get("evidenceHash") == proposal.get("evidenceHash")]
        if len(submissions) == 1 and decision_versions and submissions[0]["version"] < min(decision_versions):
            decisions["submit"] = actor_observation(submissions[0])
        else:
            gaps.add("submission_identity_unbound")
        require(gaps, string(binding.get("rightsEvidence")), "rights_evidence_missing")
        return record, decisions

    def research(self, subject, case, source, versions, index):
        gaps = set()
        decisions = {}
        run = obj(self.runs.get(case)) if isinstance(case, str) else {}
        if not run:
            return {"research_run_unbound"}, decisions, None
        ref = obj(run.get("reference"))
        reports = obj(run.get("reports"))
        draft = obj(run.get("draft"))
        lead = index is None
        proposed = draft.get("subject") == subject
        linked_child = lead and not proposed
        if linked_child:
            matching = [obj(child) for child in seq(run.get("dependencies"))
                        if obj(child).get("id") == subject and obj(child).get("status") == "applied"]
            proposed = len(matching) == 1
            if proposed:
                draft = obj(matching[0].get("draft"))
        require(gaps, run.get("id") == case and run.get("status") == "applied" and proposed and
                draft.get("subject") == subject, "research_subject_unbound")
        require(gaps, digest(ref.get("edition")) and source.get("edition") == ref.get("edition")
                and source.get("url") == ref.get("url") and source.get("locator") == draft.get("locator")
                and string(ref.get("upstream")) and source.get("upstream") == ref["upstream"]
                and timestamp(ref.get("retrieved")) is not None
                and timestamp(source.get("retrieved")) == timestamp(ref.get("retrieved")),
                "research_edition_unbound")
        passage = obj(run.get("passage"))
        require(gaps, string(passage.get("text")) and digest(ref.get("digest"))
                and hashlib.sha256(passage["text"].encode("utf-8")).hexdigest() == ref["digest"]
                and passage.get("id") == ref.get("id") and string(passage.get("edition"))
                and passage["edition"].lower() == ref.get("edition")
                and passage.get("url") == ref.get("url") and passage.get("locator") == ref.get("locator"),
                "retained_passage_unverified")
        source_decision = obj(reports.get("source_decision"))
        content = obj(reports.get("content_decision"))
        assess = obj(reports.get("assess"))
        uses = seq(ref.get("uses"))
        policy = obj(source.get("policy"))
        require(gaps, source_decision.get("verdict") == "allow" and string(source_decision.get("rationale"))
                and string(ref.get("basis")) and all(use in uses and use in seq(source_decision.get("permitted_uses"))
                    and use not in seq(source_decision.get("restrictions")) for use in ("read", "reference", "store")),
                "research_source_decision_unbound")
        require(gaps, string(ref.get("publisher")) and policy.get("attribution") == ref["publisher"].strip()
                and timestamp(ref.get("expires")) is not None
                and timestamp(policy.get("expires_at")) == timestamp(ref.get("expires"))
                and all(policy.get(use) is not True or use in uses for use in ("read", "reference", "quote", "export")),
                "research_source_terms_unbound")
        require(gaps, assess.get("verdict") == "supported" and string(ref.get("id"))
                and assess.get("supporting_evidence") == [ref["id"]] and assess.get("contrary_evidence") == [],
                "research_assessment_unbound")
        binding = run.get("assessment_id")
        subjects = [obj(run.get("draft")).get("subject")]
        subjects.extend(obj(child).get("id") for child in seq(run.get("dependencies")))
        require(gaps, digest(binding) and binding == obj(self.native.get("assessments")).get(case)
                and content.get("assessment_id") == binding and content.get("verdict") == "approve"
                and content.get("affected_subjects") == subjects and subject in subjects,
                "research_content_decision_unbound")
        event_times = []
        for step, verdict, role in (("source_decision", "allow", "validator"),
                                    ("assess", "supported", "reviewer"),
                                    ("content_decision", "approve", "validator")):
            events = [event for event in self.research_events[case, step]
                      if recorded_event(event, (role,)) and obj(event.get("details")).get("verdict") == verdict
                      and (step == "source_decision" or obj(event.get("details")).get("assessment_id") == binding)]
            if len(events) == 1:
                decisions[step] = actor_observation(events[0])
                event_times.append(timestamp(events[0].get("at")))
            else:
                gaps.add("research_" + step + "_receipt_unbound")
        require(gaps, len(event_times) == 3 and event_times == sorted(event_times),
                "research_decision_sequence_unverified")
        if linked_child:
            assessment = obj(reports.get("assess_link"))
            require(gaps, assessment.get("verdict") == "supported" and
                    assessment.get("supporting_evidence") == [ref.get("id")] and
                    assessment.get("contrary_evidence") == [], "linked_assessment_unbound")
            receipts = [event for event in self.research_events[case, "assess_link"]
                        if recorded_event(event, ("reviewer",))
                        and obj(event.get("details")).get("verdict") == "supported"]
            if len(receipts) == 1 and len(event_times) == 3 and (
                event_times[0] <= timestamp(receipts[0].get("at")) <= event_times[1]
            ):
                decisions["assess_link"] = actor_observation(receipts[0])
            else:
                gaps.add("linked_assessment_receipt_unbound")

        edit = run.get("revision")
        target = run.get("targetRevision")
        if not lead:
            previous = versions.get(target) if numeric(target) else None
            after = versions.get(edit) if numeric(edit) else None
            require(gaps, source.get("referenceId") == ref.get("id") and source.get("digest") == ref.get("digest"),
                    "amendment_reference_unbound")
            require(gaps, previous and after and edit == target + 1 and
                    any(obj(item).get("id") == source.get("id") and obj(item).get("researchCase") == case
                        for item in seq(after.get("sources"))) and
                    not any(obj(item).get("id") == source.get("id") for item in seq(previous.get("sources"))),
                    "amendment_revision_unbound")
            if previous and after:
                difference = obj(run.get("difference"))
                mode = difference.get("status")
                affected = difference.get("index") if mode == "duplicate" else len(seq(previous.get("facts")))
                before_facts, after_facts = seq(previous.get("facts")), seq(after.get("facts"))
                fact = obj(after_facts[affected]) if type(affected) is int and 0 <= affected < len(after_facts) else {}
                require(gaps, mode in ("add", "duplicate", "refinement") and fact
                        and source.get("id") in seq(fact.get("refs")), "amendment_fact_unbound")
                if mode in ("add", "refinement"):
                    value = draft.get("claim")
                    require(gaps, fact.get("label") == (draft["predicate"].strip() if string(draft.get("predicate")) else None)
                            and type(fact.get("value")) is type(value) and fact.get("value") == value
                            and fact.get("researchRefines") == difference.get("index"), "amendment_claim_unbound")
                elif mode == "duplicate" and fact:
                    before_fact = obj(before_facts[affected]) if affected < len(before_facts) else {}
                    require(gaps, bool(before_fact) and
                            fact == (before_fact | {"refs": seq(before_fact.get("refs")) + [source.get("id")]}),
                            "amendment_support_unbound")
        return gaps, decisions, edit if numeric(edit) else None

    def trace_article(self, subject, raw, ordinal):
        row = obj(raw)
        revision = row.get("revision")
        key = generated(subject, r"R[1-9][0-9]*") if row.get("admission") else None
        key = key or f"article-{ordinal}"
        revision = revision if numeric(revision) else None
        track = obj(obj(self.projection).get(subject))
        visibility = None if self.projection is None else bool(track.get("article"))
        gaps = set()
        require(gaps, row.get("id") == subject and row.get("kind") == "subject", "article_identity_unbound")
        require(gaps, revision is not None, "revision_missing")
        require(gaps, digest(row.get("evidenceDigest")), "article_evidence_digest_missing")
        require(gaps, isinstance(row.get("lead"), str), "article_lead_missing")
        for field in ("sources", "facts", "sections", "relations"):
            require(gaps, isinstance(row.get(field), list), "invalid_" + field)

        revisions = {}
        for candidate in [*seq(self.versions.get(subject)), row]:
            previous = obj(candidate)
            number = previous.get("revision")
            if not numeric(number) or previous.get("id") != subject or number in revisions:
                gaps.add("invalid_revision_history")
            else:
                revisions[number] = previous
        binding = obj(row.get("admission"))
        record, decisions = {}, {}
        imported = not binding
        review = self.reviews.get((subject, 1)) if imported else None
        base = binding.get("publishedRevision", revisions and min(revisions)) if binding else 1
        if binding:
            record, decisions = self.admission(subject, row, binding, gaps)
            origin = revisions.get(base) if numeric(base) else None
            first_fact = obj(next(iter(seq(obj(origin).get("facts"))), None))
            if binding.get("research") is None:
                require(gaps, record and first_fact.get("value") == record.get("claim")
                        and first_fact.get("refs") == ["source-1"], "original_claim_unbound")
            original_binding = obj(obj(origin).get("admission"))
            require(gaps, origin and original_binding and
                    all(original_binding.get(field) == binding.get(field)
                        for field in ("proposal", "mission", "recordDigest", "decisions", "research"))
                    and record
                    and origin.get("title") == record.get("title") and origin.get("lead") == record.get("description"),
                    "original_article_unbound")
            if origin and row.get("lead") != origin.get("lead") and not self.events["correct", subject]:
                gaps.add("current_lead_unbound")
        else:
            require(gaps, any(digest(event.get("id")) and event.get("status") == "imported"
                and numeric(event.get("version")) and recorded_event(event, ("operator",))
                for event in self.imports), "import_receipt_missing")
            if review and review.article_digest == obj(revisions.get(1)).get("evidenceDigest"):
                decisions["reviewed_import"] = {"plan": review.seal, "revision": 1}
                gaps.add("import_reviewer_authority_unverified")
            else:
                review = None
                gaps.add("import_item_decisions_not_retained")
        origin_gaps = set(gaps)
        require(gaps, numeric(base) and base in revisions and revision in revisions, "revision_origin_unbound")

        amendments = defaultdict(list)
        sources = seq(row.get("sources"))
        for source in sources:
            case = obj(source).get("researchCase")
            run = obj(self.runs.get(case)) if isinstance(case, str) else {}
            if run and run.get("status") == "applied" and numeric(run.get("revision")) and run not in amendments[run["revision"]]:
                amendments[run["revision"]].append(run)
        corrections = defaultdict(list)
        for event in self.events["correct", subject]:
            number = event.get("revision")
            if numeric(number):
                corrections[number].append(event)
        steps = sorted(number for number in revisions if numeric(base) and number >= base)
        current_review = review if revision == 1 and len(revisions) == 1 else None
        correction_gaps = set()
        for previous, number in zip(steps, steps[1:]):
            if number != previous + 1:
                gaps.add("revision_history_gap")
            correction = [event for event in corrections[number] if
                          event.get("previous") == revisions[previous].get("evidenceDigest") and
                          correction_receipt(event)]
            research = [run for run in amendments[number] if run.get("targetRevision") == previous
                        and obj(run.get("draft")).get("subject") == subject]
            if len(correction) + len(research) != 1:
                gaps.add("revision_effect_unbound")
            elif correction:
                event, = correction
                decisions[f"correct_revision_{number}"] = actor_observation(event)
                correction_review = self.reviews.get((subject, number)) if imported else None
                if correction_review is None:
                    correction_gaps.add("correction_review_artifacts_not_retained")
                elif (number != previous + 1 or len(corrections[number]) != 1
                      or "invalid_revision_history" in gaps
                      or not matches_correction(correction_review, event, revisions[number])):
                    correction_gaps.add("correction_review_revision_unbound")
                else:
                    decisions[f"reviewed_correction_{number}"] = {"plan": correction_review.seal, "revision": number}
                    correction_gaps.add("correction_reviewer_authority_unverified")
                    if number == revision:
                        current_review = correction_review
        gaps.update(correction_gaps)
        policy = obj(row.get("policy"))
        rights = policy_status(policy)
        require(gaps, rights != "missing", "article_authorization_missing")
        require(gaps, credited(policy), "article_attribution_missing")
        restricted = row.get("published") is False or row.get("allowed") is False or rights == "restricted" or (
            track.get("restricted") is True
        )
        controls = self.publication_controls[subject]
        if controls:
            event = controls[-1]
            restored = event.get("op") == "restore"
            matches = event.get("status") == "held" and row.get("published") is False if restored else (
                type(event.get("published")) is bool and event["published"] is row.get("published")
            )
            if matches and recorded_event(event, ("founder", "operator") if restored else ("founder",)):
                decisions["publication_control"] = actor_observation(event)
            else:
                gaps.add("publication_control_unbound")
        elif row.get("published") is False:
            gaps.add("publication_hold_decision_missing")
        if binding:
            require(gaps, any(obj(source).get("id") == "source-1" for source in sources),
                    "lead_source_unbound")
        if visibility is False and row.get("published") is True and not restricted:
            gaps.add("article_excluded_by_projection")
        projected = obj(track.get("items"))
        if "invalid_revision_history" in gaps:
            current_review = None
        reviewed_article = current_review.article if current_review else {}
        source_review = current_review or review
        verified_import_sources = {}
        source_counts = Counter(obj(source).get("id") for source in sources if string(obj(source).get("id")))
        by_id = {}
        for index, item in enumerate(sources):
            source = obj(item)
            source_id = source.get("id")
            case = source.get("researchCase")
            first_case = source.get("publicationCase")
            source_gaps = set()
            require(source_gaps, string(source_id) and source_counts[source_id] == 1, "source_id_missing_or_ambiguous")
            require(source_gaps, string(source.get("locator")), "source_locator_missing")
            source_policy = obj(source.get("policy"))
            source_rights = policy_status(source_policy)
            require(source_gaps, source_rights != "missing", "source_authorization_missing")
            require(source_gaps, credited(source_policy), "source_attribution_missing")
            source_decisions = {}
            applied = None
            if case is not None or first_case is not None:
                extra, source_decisions, applied = self.research(
                    subject, case if case is not None else first_case, source, revisions,
                    index if case is not None else None,
                )
                source_gaps.update(extra)
                if first_case is not None:
                    source_gaps.update(origin_gaps)
                    run = obj(self.runs.get(first_case)) if isinstance(first_case, str) else {}
                    linked = [obj(child) for child in seq(run.get("dependencies"))
                              if obj(child).get("id") == subject]
                    member = linked[0] if len(linked) == 1 else run
                    draft = obj(member.get("draft"))
                    origin = obj(revisions.get(base)) if numeric(base) else {}
                    fact = obj(next(iter(seq(origin.get("facts"))), None))
                    require(source_gaps, binding.get("research") == first_case and
                            binding.get("proposal") == member.get("proposal") and
                            fact.get("label") == draft.get("predicate") and fact.get("value") == draft.get("claim")
                            and fact.get("refs") == [source_id], "publication_research_claim_unbound")
                    applied = base if numeric(base) else None
            elif imported:
                url = source.get("url")
                approval = obj(source_review.sources.get(url)) if source_review and string(url) else {}
                originals = seq(source_review.article.get("sources")) if source_review else []
                original = obj(originals[index]) if index < len(originals) else {}
                if (approval.get("decision") == "accept" and approval.get("scope") == "local_sample_reference"
                        and subject in seq(approval.get("appliesTo")) and timestamp(approval.get("decidedAt"))
                        and string(approval.get("reason")) and original.get("url") == url
                        and original.get("id") == source_id and original.get("locator") == source.get("locator")):
                    source_decisions["local_reference"] = {"plan": source_review.seal, "scope": approval["scope"]}
                    source_gaps.add("import_source_authority_unverified")
                else:
                    source_gaps.add("import_source_decision_not_retained")
                require(source_gaps, string(source.get("edition")) or digest(source.get("digest")),
                        "source_edition_missing")
            else:
                source_gaps.update(origin_gaps)
                require(source_gaps, source_id == "source-1" and string(record.get("edition")),
                        "source_edition_unbound")
                require(source_gaps, string(record.get("date")) and string(record.get("locator"))
                        and string(record.get("quote")), "retained_source_evidence_missing")
            source_visible = None if self.projection is None else index in seq(projected.get("sources"))
            controls = self.reference_controls[source["url"]] if string(source.get("url")) else []
            if controls:
                event = controls[-1]
                if event.get("published") is (source.get("held") is not True) and recorded_event(event, ("founder",)):
                    source_decisions["reference_control"] = actor_observation(event)
                else:
                    source_gaps.add("reference_control_unbound")
            elif source.get("held") is True:
                source_gaps.add("reference_hold_decision_missing")
            research_id = case if case is not None else first_case
            research_controls = self.research_controls[research_id] if isinstance(research_id, str) else []
            research_held = source.get("researchHeld") is True or (
                isinstance(research_id, str) and obj(self.runs.get(research_id)).get("held") is True
            )
            if research_controls:
                event = research_controls[-1]
                expected = "researchhold" if research_held else "researchrelease"
                if event.get("event") == expected and recorded_event(event, ("founder",)):
                    source_decisions["research_control"] = actor_observation(event)
                else:
                    source_gaps.add("research_control_unbound")
            elif research_held:
                source_gaps.add("research_hold_decision_missing")
            held = bool(restricted or source_rights == "restricted" or source.get("held") is True
                        or research_held or source.get("allowed") is False
                        or index in seq(track.get("held_sources")))
            if string(source_id) and source_counts[source_id] == 1:
                by_id[source_id] = (index, source_gaps, held, applied if case is not None else base)
            if (reviewed_article and "local_reference" in source_decisions and source_visible is True
                    and not held and source_gaps == {"import_source_authority_unverified"}
                    and source_policy == current_review.reference_policies.get(source.get("url"))
                    and all(type(original.get(field)) is type(source.get(field))
                            and original.get(field) == source.get(field)
                            for field in ("title", "edition", "digest"))):
                verified_import_sources[source_id] = index
            if binding and source_id == "source-1" and source_gaps:
                gaps.add("lead_source_proof_incomplete")
            self.finding("source", key, revision, source_visible, source_gaps, "restricted" if held else None,
                         index=index, applied_revision=applied,
                         research_case=generated(case if case is not None else first_case, r"Q[1-9][0-9]*"),
                         decisions=source_decisions)

        lead_details = {}
        if imported:
            reviewed_refs = reviewed_article.get("leadRefs") if (
                string(row.get("lead")) and row.get("lead") == reviewed_article.get("lead")
            ) else None
            bound, links = import_citations(row.get("leadRefs"), reviewed_refs, verified_import_sources)
            require(gaps, bound, "lead_source_unbound")
            if bound:
                require(gaps, links, "lead_source_proof_incomplete")
                if links:
                    lead_details["lead_sources"] = links
        self.finding("article", key, revision, visibility, gaps, "restricted" if restricted else None,
                     stored_published=row.get("published") is True, stored_allowed=row.get("allowed") is True,
                     admission_catalogue=None if self.projection is None else bool(track.get("catalogue")),
                     proposal=generated(binding.get("proposal"), r"P[1-9][0-9]*"),
                     source_type="import" if imported else "admission", decisions=decisions, **lead_details)

        reviewed_relations = seq(reviewed_article.get("relations"))
        for index, edge in enumerate(seq(row.get("relations"))):
            relation = obj(edge)
            target = relation.get("target")
            visible = None if self.projection is None else index in seq(projected.get("relations"))
            missing = set()
            require(missing, string(target) and target in self.catalog, "relation_target_unknown")
            require(missing, string(relation.get("kind")) and string(relation.get("label")), "relation_invalid")
            details = {}
            if imported:
                original = obj(reviewed_relations[index]) if index < len(reviewed_relations) else {}
                reviewed_refs = original.get("refs") if not missing and all(
                    relation[field] == original.get(field) for field in ("target", "kind", "label")
                ) else None
                bound, links = import_citations(relation.get("refs"), reviewed_refs, verified_import_sources)
                require(missing, bound, "relation_source_unbound")
                if bound:
                    eligible = bool(links) and visible is True
                    require(missing, eligible, "relation_proof_incomplete")
                    if eligible:
                        details["sources"] = links
            else:
                case = obj(self.runs.get(binding.get("research")))
                submitted = obj(case.get("submitted"))
                kind = {"instance_of": "instance_of", "written_by": "created_by",
                        "composed_by": "created_by"}.get(submitted.get("role"), "related_to")
                bound = (binding.get("requires") == target == record.get("relation") and string(target)
                         and relation.get("kind") == kind and submitted.get("relatedTitle") == relation.get("label"))
                require(missing, bound, "relation_source_unbound")
                if bound and (gaps or "source-1" not in by_id or by_id["source-1"][1]):
                    missing.add("relation_proof_incomplete")
            self.finding("relation", key, revision, visible, missing, index=index,
                         restricted=bool(restricted or relation.get("allowed") is False), **details)

        for group, kind in (("facts", "fact"), ("sections", "section")):
            for index, item in enumerate(seq(row.get(group))):
                child = obj(item)
                status = child.get("status")
                state = status if status in ("documented", "unknown", "estimated", "disputed") else None
                child_gaps = set()
                if kind == "fact":
                    require(child_gaps, state is not None, "fact_status_missing")
                    require(child_gaps, "value" in child and ((child["value"] is None) == (state == "unknown")),
                            "fact_value_unbound")
                if state in ("estimated", "disputed"):
                    require(child_gaps, string(child.get("reason")), "uncertainty_reason_missing")
                refs = seq(child.get("refs"))
                require(child_gaps, isinstance(child.get("refs"), list) and (refs or state == "unknown"),
                        "citation_missing")
                links = []
                for ref in refs:
                    link = by_id.get(ref) if isinstance(ref, str) else None
                    if link is None:
                        child_gaps.add("citation_unbound")
                    else:
                        source_index, source_gaps, held, origin_revision = link
                        links.append((source_index, held))
                        if source_gaps:
                            child_gaps.add("citation_proof_incomplete")
                        if numeric(origin_revision):
                            cited_revision = reviewed_article if (
                                current_review and revision != base and origin_revision == base
                            ) else obj(revisions.get(origin_revision))
                            historical = seq(cited_revision.get(group))
                            original = obj(historical[index]) if index < len(historical) else {}
                            fields = ("label", "value", "status", "reason") if kind == "fact" else ("heading", "text")
                            require(child_gaps, ref in seq(original.get("refs")) and all(
                                type(original.get(field)) is type(child.get(field))
                                and original.get(field) == child.get(field) for field in fields
                            ), "citation_fragment_revision_unbound")
                if refs and any(held for _, held in links) and all(held for _, held in links):
                    child_gaps.add("no_unrestricted_citation")
                if "revision_effect_unbound" in gaps or "revision_history_gap" in gaps:
                    child_gaps.add("article_revision_unverified")
                child_gaps.update(correction_gaps)
                child_visible = None if self.projection is None else index in seq(projected.get(group))
                held = bool(restricted or child.get("allowed", True) is not True
                            or (child_visible is not True and any(held for _, held in links)))
                self.finding(kind, key, revision, child_visible, child_gaps, state,
                             index=index, restricted=held, sources=[number for number, _ in links])

    def report(self):
        for index, (subject, row) in enumerate(sorted(self.catalog.items()), 1):
            # Candidate population includes retained releases suppressed by current rights or heads.
            if (obj(row).get("published") is True or obj(row).get("admission")
                    or subject in self.publication_controls or not isinstance(row, dict)):
                self.trace_article(subject, row, index)
        groups = {}
        for kind in ("article", "source", "fact", "section", "relation"):
            rows = [item for item in self.findings if item["kind"] == kind]
            groups[kind] = {
                "total": len(rows),
                "complete": sum(item["coverage"] == "complete" for item in rows),
                "projected": None if self.projection is None else sum(item["projection"] is True for item in rows),
                "restricted": sum(item["state"] == "restricted" or item.get("restricted", False) for item in rows),
            }
        gaps = Counter(code for item in self.findings for code in item["gaps"])
        if self.projection is None:
            gaps["native_projection_unavailable"] += 1
        return {
            "store": "verified_v1", "coverage": groups, "gaps": dict(sorted(gaps.items())),
            "findings": self.findings, "limits": LIMITS,
            "catalogue_import_receipts": [
                {"operation": event["op"], **actor_observation(event)} for event in self.imports
                if digest(event.get("id")) and event.get("status") == "imported"
                and numeric(event.get("version")) and recorded_event(event, ("operator",))
            ],
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("instance", help="explicit owner-only Private V1 instance directory")
    parser.add_argument("--review-directory", action="append", type=Path, default=[],
                        help="owner-only local review batch, repeat for imports, appends or corrections")
    parser.add_argument("--platform", type=Path, default=Path(__file__).resolve().parents[1],
                        help="trusted matching platform source for native checks and reader projection")
    args = parser.parse_args()
    try:
        state, payload = read_store(str(instance_path(args.instance)))
        reviews = read_reviews([storage_path(path, relative=True) for path in args.review_directory],
                               seq(state.get("history")))
        platform = storage_path(args.platform, relative=True)
    except BlockingIOError:
        print(json.dumps({"error": "store_busy"}))
        return 1
    except StoreError as error:
        print(json.dumps({"error": str(error)}))
        return 1
    except (OSError, ValueError, UnicodeError, RuntimeError):
        print(json.dumps({"error": "store_unreadable_or_invalid_json"}))
        return 1
    try:
        report = Audit(state, native_checks(payload, platform), reviews).report()
    except (TypeError, ValueError, AttributeError, KeyError, OverflowError):
        print(json.dumps({"store": "verified_v1", "error": "invalid_catalogue_structure"}))
        return 2
    print(json.dumps(report, allow_nan=False, sort_keys=True))
    return 2 if report["gaps"] else 0


if __name__ == "__main__":
    sys.exit(main())

"""Private study diagnostics. Derive observations, never infer an editorial decision."""
from collections import Counter, defaultdict
from urllib.parse import urlsplit

from v1_coverage import key


def failure_code(value):
    """Report only known adapter categories, never exception contents."""
    codes = ("chatgpt_auth_file_invalid", "chatgpt_auth_mode_conflict", "chatgpt_auth_mode_invalid",
             "chatgpt_native_home_invalid", "chatgpt_service_auth_unconfigured", "codex_ambiguous_answer",
             "codex_isolated_home_unverified", "codex_isolated_thread_unverified", "codex_protocol_version_unverified",
             "codex_request_rejected", "codex_requested_client_action", "codex_turn_mismatch",
             "codex_unexpected_turn_item", "invalid_quota_measurement", "invalid_quota_reserve",
             "transport-timeout", "codex_search_limit", "codex_protocol_size_limit", "codex_unexpected_research_call",
             "codex_live_search_missing", "codex_turn_rejected", "codex_protocol_invalid",
             "codex_response_missing", "codex_response_invalid", "chatgpt_account_unverified",
             "quota_exhausted", "quota_reserve", "quota_measurement_unavailable",
             "model_unconfigured", "codex_version_unsupported", "codex_unavailable", "codex_timeout",
             "codex_live_search_unverified", "codex_search_event_invalid", "codex_search_url_invalid",
             "native_codex_unavailable", "codex_closed_stdio", "codex_limits_unavailable",
             "model_provider_invalid", "claude_unavailable", "claude_timeout", "claude_closed_stdio",
             "claude_protocol_invalid", "claude_turn_rejected", "claude_response_missing",
             "claude_response_invalid", "claude_search_limit", "claude_search_event_invalid",
             "claude_live_search_missing", "claude_native_login_required", "claude_limits_unavailable",
             "claude_subscription_unverified", "claude_paid_usage_not_disabled",
             "claude_isolated_session_unverified")
    return value if isinstance(value, str) and value in codes else "unclassified"


def failure(error):
    """Match only the provider protocol. Never persist an exception message."""
    if isinstance(error, RuntimeError):
        message = str(error)
        if message.startswith("Provider unavailable (") and message.endswith(")."):
            return failure_code(message[len("Provider unavailable ("):-2])
    if isinstance(error, TimeoutError):
        return "transport-timeout"
    return "unclassified"


def references(state):
    from v1_research import retained
    report = state.get("assessment", {})
    if state.get("agentReceipt"):
        return sum(bool(q["basis"]) for q in report["questions"])
    if not report.get("questions") or "sources" not in report:
        return state.get("completed", 0)
    accepted = {r["index"] for r in report["sources"] if retained(r)}
    return sum(bool(accepted.intersection(q["basis"])) for q in report["questions"])


def live_summary(state):
    actions = state.get("agentActions", [])
    reply = state["turns"][0].get("reply", {})
    return dict(nativeDiscovery=state.get("nativeDiscovery", 0),
                searches=sum(bool(e.get("indexDigest")) for e in actions),
                emptySearches=sum(bool(e.get("indexDigest")) and not e.get("results") for e in actions),
                failedActions=sum(not e.get("ok") for e in actions),
                opened=len({e["document"] for e in actions if e.get("ok") and e.get("segments")}),
                retained=len(state.get("agentDocuments", [])), toolCalls=len(actions),
                limits=len(reply["limits"]) if "limits" in reply else None)


def editorial(state):
    """Align the latest writer and its own readers by exact question and revision."""
    replies = {}
    for turn in state.get("turns", []):
        if turn.get("stage", "").startswith(("study-basis-", "study-assess-")):
            replies.clear()
        if turn.get("status") != "done" or not turn.get("stage", "").startswith("editorial-"):
            continue
        if turn["role"] == "author":
            replies.clear()
        if "author" in replies or turn["role"] == "author":
            replies[turn["role"]] = turn["reply"]
    return {role: {key(row["question"]): row["status"] for row in reply.get("coverage", [])}
            for role, reply in replies.items() if not state.get("agentReceipt") or reply.get("coverage")}


def coverage_counts(state):
    roles = editorial(state)
    questions = [key(q) for q in state.get("essential", [])]
    def covered(role):
        if role not in roles:
            return None
        return sum(roles[role].get(q) == "covered" for q in questions)
    return dict(required=len(questions), author=covered("author"), reviewer=covered("reviewer"),
                validator=covered("validator"), published=state.get("phase") == "published")


def revisions(state):
    """Reconstruct advisory feedback and the next writer response, without exporting their text."""
    open_questions = set()
    rounds = []
    for turn in state.get("turns", []):
        if turn.get("status") != "done" or not turn.get("stage", "").startswith("editorial-"):
            continue
        answers = {key(r["question"]): r["status"] for r in turn["reply"].get("coverage", [])}
        if turn["role"] == "author":
            if open_questions:
                changes = Counter(answers.get(q, "missing") for q in open_questions)
                rounds.append(dict(requested=len(open_questions), writerResponse=dict(changes)))
            open_questions.clear()
        else:
            open_questions.update(q for q, status in answers.items() if status == "essential")
    return rounds


def _fingerprint(state):
    from v1_core import digest
    return digest(state.get("assessedNotes", []))


def readiness(report):
    errors = Counter()
    for row in report["checks"]:
        if row.get("error"):
            errors[row["step"] + "/" + row["error"]] += 1
        for attempt in row.get("attempts", []):
            errors.update({"document/" + code: n for code, n in attempt["errors"].items()})
    return dict(ready=report["ready"], eligible=report["eligible"], accessible=report["accessible"],
                elapsedMs=report["elapsedMs"], errors=dict(errors))


def diagnose(state):
    """Count what passed each boundary. No prompts, text, paths or private questions."""
    from v1_investigation import ceiling
    from v1_library import lead_counts
    from v1_research import change_indices, prior_scope, retained

    hosts = defaultdict(lambda: dict(batches=0, legacyBatches=0, outcomes=Counter(),
                                     errors=Counter(), opened=set(), supplied=set(), retained=set()))
    def host(url):
        return hosts[urlsplit(url).hostname or "unknown"]
    for rec in state.get("consultations", []):
        row = hosts[rec["host"]]
        row["batches"] += 1
        row["legacyBatches"] += int("access" not in rec)
        row["errors"].update(rec.get("errors", {}))
        for attempt in rec.get("access", []):
            row["outcomes"][attempt["step"] + "/" + attempt["result"]] += 1
        for page in rec.get("pages", []):
            host(page["url"])["opened"].add(page["url"])
    client, routes, searches = Counter(), Counter(), 0
    for event in state.get("agentActions", []):
        if event.get("indexDigest"):
            searches += 1
        if event.get("address") and event.get("segments") and event.get("ok"):
            row = host(event["address"])
            row["opened"].add(event["address"])
            row["supplied"].add(event["address"])
        for attempt in event.get("attempts", []):
            host(attempt["url"])["errors"].update(attempt["errors"])
    failures = Counter()
    for turn in state.get("turns", []):
        if turn["status"] == "failed":
            failures[turn.get("failure", "unrecorded")] += 1
        client[turn["status"]] += 1
        routes[turn.get("transport", "unrecorded")] += 1
        for event in turn.get("events", []):
            if event.get("status") != "completed":
                continue
            if event.get("action") == "publisherRead" and turn["status"] == "done":
                for url in event["urls"]:
                    host(url)["supplied"].add(url)
            if event.get("action") == "search" and event.get("queries"):
                searches += 1

    report = state.get("assessment", {})
    accepted = {r["index"] for r in report.get("sources", []) if retained(r)}
    if state.get("agentReceipt"):
        accepted.update(range(len(state["agentDocuments"])))
    discarded = Counter()
    for r in report.get("sources", []):
        if r["index"] in accepted:
            continue
        causes = [k for k in ("permitted", "safe", "currentForUse", "sameSubject", "reliableForUse")
                  if not r[k]]
        if r["circular"]:
            causes.append("circular")
        discarded.update(causes or ["not-selected"])
    for note in state.get("notes", []):
        host(note["url"])["retained"].add(note["url"])
    counts = {}
    for name in ("opened", "supplied", "retained"):
        counts[name] = sum(len(h[name]) for h in hosts.values())
        for h in hosts.values():
            h[name] = len(h[name])
    roles = editorial(state)
    questions = []
    # A closed round is the current edition until a new source assessment replaces it.
    history = state.get("rounds", [])
    if history and history[-1].get("notes") == state.get("notes"):
        history = history[:-1]
    changed = None
    if (history and report and state.get("rawAssessment") == report
            and state.get("assessmentFingerprint") == _fingerprint(state)):
        changed = set(change_indices(history[-1]["notes"], state.get("assessedNotes", [])))
    prior = prior_scope(state)
    for i, q in enumerate(report.get("questions", [])):
        was = prior.get(q["question"])
        basis = accepted.intersection(q["basis"])
        positions = {role: rows.get(key(q["question"]), "missing") for role, rows in roles.items()}
        questions.append(dict(index=i, essential=q["essential"], previousEssential=was,
                              scopeChanged=None if was is None else was != q["essential"], retainedBasis=len(basis),
                              changedBasis=len(basis & changed) if changed is not None else None,
                              opinions=positions, resolution=q.get("resolution", "unrecorded")))
    return dict(phase=state["phase"], calls=len(state["turns"]), remaining=ceiling(state)-len(state["turns"]),
                client=dict(client), failures=dict(failures), transport=dict(routes), observedSearches=searches,
                **({"liveResearch": live_summary(state)} if state.get("agentActions") else {}),
                **({"readiness": readiness(state["researchReadiness"])} if state.get("researchReadiness") else {}),
                **({"probe": readiness(state["retrievalProbe"])} if state.get("retrievalProbe") else {}),
                documents=counts, hosts=dict(hosts), excluded=dict(discarded), repairLeads=lead_counts(state),
                declined=state.get("declined", {}), coverage=coverage_counts(state),
                revisions=revisions(state), questions=questions)

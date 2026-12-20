#!/usr/bin/env python3
"""Measure anonymous catalog reads on a disposable UK loopback instance."""

import argparse
from collections import Counter
import http.client
import ipaddress
import json
import math
import re
import threading
import time


REQUEST_INTERVAL = 0.1  # At most ten request starts per second per user.
REQUEST_TIMEOUT = 2.0
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
MAX_LINK_EXAMPLES = 20
LOOPBACK_URL = re.compile(r"http://(\[[0-9a-fA-F:]+\]|[0-9.]+):([0-9]{1,5})/?")


def loopback_origin(value):
    match = LOOPBACK_URL.fullmatch(value)
    if match:
        host, port = match[1].strip("[]"), int(match[2])
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            pass
        else:
            if address.is_loopback and 1 <= port <= 65535 and port not in range(18089, 18093):
                return str(address), port
    raise argparse.ArgumentTypeError(
        "use an explicit HTTP loopback IP and port, excluding ports 18089–18092 "
        "(example: http://127.0.0.1:18100)"
    )


def read_catalog(origin, lang):
    connection = http.client.HTTPConnection(*origin, timeout=REQUEST_TIMEOUT)
    try:
        # Connect directly. The client neither uses proxies nor follows redirects.
        connection.request("GET", f"/api/reader?lang={lang}", headers={"Accept": "application/json"})
        with connection.getresponse() as response:
            if response.status != 200:
                return f"http_{response.status}", None
            if response.length is not None and response.length > MAX_RESPONSE_BYTES:
                return "response_too_large", None
            data = response.read(MAX_RESPONSE_BYTES + 1)
            if len(data) > MAX_RESPONSE_BYTES:
                return "response_too_large", None
            if response.length:
                return "incomplete_response", None
    except TimeoutError:
        return "timeout", None
    except (OSError, http.client.HTTPException):
        return "transport_error", None
    finally:
        connection.close()

    try:
        document = json.loads(data.decode("utf-8"))
    except (ValueError, RecursionError):
        return "invalid_json", None
    if not isinstance(document, dict) or document.get("lang") != lang:
        return "invalid_catalog", None
    articles = document.get("articles")
    if not isinstance(articles, list) or not all(isinstance(item, dict) for item in articles):
        return "invalid_catalog", None
    return None, articles


def valid_id(value):
    return isinstance(value, str) and bool(value.strip())


def check_links(articles):
    """Resolve public references in a single language catalog without opening URLs."""
    findings = Counter()
    examples = []

    def report(kind, location):
        findings[kind] += 1
        if len(examples) < MAX_LINK_EXAMPLES:
            examples.append({"kind": kind, "location": location})

    def objects(article, field, location):
        values = article.get(field)
        if not isinstance(values, list):
            report("invalid_link_structure", f"{location}.{field}")
            return
        for index, item in enumerate(values):
            item_location = f"{location}.{field}[{index}]"
            if isinstance(item, dict):
                yield item_location, item
            else:
                report("invalid_link_structure", item_location)

    article_ids = Counter(item["id"] for item in articles if valid_id(item.get("id")))
    relation_targets = 0
    source_references = 0
    for index, article in enumerate(articles):
        location = f"articles[{index}]"
        article_id = article.get("id")
        if not valid_id(article_id):
            report("invalid_article_id", f"{location}.id")
        elif article_ids[article_id] > 1:
            report("duplicate_article_id", f"{location}.id")

        source_ids = set()
        for source_location, source in objects(article, "sources", location):
            source_id = source.get("id")
            if not valid_id(source_id):
                report("invalid_source_id", f"{source_location}.id")
            elif source_id in source_ids:
                report("duplicate_source_id", f"{source_location}.id")
            else:
                source_ids.add(source_id)

        for item_location, relation in objects(article, "relations", location):
            target = relation.get("target")
            relation_targets += 1
            if not valid_id(target) or article_ids[target] != 1:
                report("unresolved_relation_target", f"{item_location}.target")

        for field in ("sections", "facts"):
            for item_location, item in objects(article, field, location):
                references = item.get("refs")
                if not isinstance(references, list):
                    report("invalid_link_structure", f"{item_location}.refs")
                    continue
                for ref_index, ref in enumerate(references):
                    source_references += 1
                    if not valid_id(ref) or ref not in source_ids:
                        report("unresolved_source_reference", f"{item_location}.refs[{ref_index}]")

    return {
        "status": "findings" if findings else "ok",
        "articles": len(articles),
        "relation_targets": relation_targets,
        "source_references": source_references,
        "findings": dict(findings),
        "examples": examples,
    }


def percentile(sorted_samples, fraction):
    if not sorted_samples:
        return None
    return round(sorted_samples[math.ceil(fraction * len(sorted_samples)) - 1] * 1000, 3)


def measure(origin, lang, users, duration):
    start_signal = threading.Event()
    lock = threading.Lock()
    attempts = 0
    latencies = []
    errors = Counter()
    snapshot = None

    def worker():
        nonlocal attempts, snapshot
        start_signal.wait()
        while True:
            with lock:
                request_started = time.monotonic()
                if request_started >= stop_at:
                    return
                attempts += 1
            error, articles = read_catalog(origin, lang)
            elapsed = time.monotonic() - request_started
            with lock:
                if error is None:
                    latencies.append(elapsed)
                    if snapshot is None:
                        snapshot = articles
                else:
                    errors[error] += 1
            pause = min(request_started + REQUEST_INTERVAL, stop_at) - time.monotonic()
            if pause > 0:
                time.sleep(pause)

    workers = [threading.Thread(target=worker, daemon=True) for _ in range(users)]
    for thread in workers:
        thread.start()
    started_at = time.monotonic()
    stop_at = started_at + duration
    start_signal.set()

    # A peer can drip bytes without tripping the socket's inactivity timeout.
    # Allow one shared grace period, then count any pending requests as errors.
    drain_at = stop_at + REQUEST_TIMEOUT + REQUEST_INTERVAL
    for thread in workers:
        thread.join(max(0, drain_at - time.monotonic()))
    with lock:
        elapsed = time.monotonic() - started_at
        samples = sorted(latencies)
        error_counts = errors.copy()
        pending = attempts - len(samples) - errors.total()
        if pending:
            error_counts["drain_deadline"] = pending
        attempted = attempts
        link_snapshot = snapshot

    return {
        "users": users,
        "duration_seconds": duration,
        "elapsed_seconds": round(elapsed, 3),
        "attempted": attempted,
        "completed": attempted - pending,
        "succeeded": len(samples),
        "errors": error_counts.total(),
        "errors_by_kind": dict(error_counts),
        "completed_per_second": round((attempted - pending) / elapsed, 3),
        "successful_per_second": round(len(samples) / elapsed, 3),
        "success_latency_ms": {"p50": percentile(samples, 0.5), "p95": percentile(samples, 0.95)},
        "link_check": {"status": "unavailable"} if link_snapshot is None else check_links(link_snapshot),
    }


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog=("The load is GET /api/reader only, up to 10 starts per second per user. "
                "Rates use elapsed time including drain. Latencies cover successful HTTP and JSON reads. "
                "The first successful catalog is checked for dangling article IDs and source references. "
                "Source URLs are never opened. Exit 1 signals errors, no successful reads or link findings."),
        allow_abbrev=False,
    )
    parser.add_argument("--base-url", required=True, type=loopback_origin,
                        help="explicit HTTP loopback origin with port")
    parser.add_argument("--lang", choices=("fr", "en"), default="fr", help="catalog language (default: fr)")
    parser.add_argument("--users", type=int, default=2, metavar="1..16", help="concurrent users (default: 2)")
    parser.add_argument("--duration", type=int, default=5, metavar="1..60", help="load seconds (default: 5)")
    args = parser.parse_args()
    if not 1 <= args.users <= 16:
        parser.error("--users must be between 1 and 16")
    if not 1 <= args.duration <= 60:
        parser.error("--duration must be between 1 and 60 seconds")

    try:
        result = measure(args.base_url, args.lang, args.users, args.duration)
    except KeyboardInterrupt:
        return 130
    result["lang"] = args.lang
    print(json.dumps(result, indent=2, sort_keys=True))
    return int(result["errors"] > 0 or result["link_check"]["status"] != "ok")


if __name__ == "__main__":
    raise SystemExit(main())

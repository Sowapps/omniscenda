"""Check the offline catalogue question coverage inventory."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import runpy
import sys

APP = Path(__file__).resolve().parents[2] / "app"
DATA = APP / "catalogue"
STATUSES = ("covered", "partial", "uncovered")


def unique_members(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON member {key!r}")
        result[key] = value
    return result


def invalid_constant(value):
    raise ValueError(f"invalid JSON constant {value}")


def parse_json(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_members,
                      parse_constant=invalid_constant)


def load_articles(directory):
    articles = {}
    for path in sorted(directory.glob("*.json")):
        raw = path.read_bytes()
        article = parse_json(raw)["article"]
        article_id = article["id"]
        if article_id in articles:
            raise ValueError(f"duplicate current article ID {article_id}")
        articles[article_id] = (article, hashlib.sha256(raw).hexdigest())
    return articles


def literal_candidates(requests, articles):
    titles = {}
    for article_id, (article, _) in sorted(articles.items()):
        if article.get("published") is True and article.get("allowed") is True:
            titles.setdefault(article["title"], []).append(article_id)
    return {
        key: titles[subject]
        for key, (subject, _) in sorted(requests.items())
        if subject in titles
    }


def require(condition, message):
    if not condition:
        raise ValueError(message)


def nonempty_text(value):
    return isinstance(value, str) and bool(value.strip())


def validate_entry(entry, requests, articles, candidates):
    key = entry["requestKey"]
    require(key in requests, "unknown request key")
    require((entry["subjectFr"], entry["questionFr"]) == requests[key],
            "stale request subject or question")

    article_id = entry["articleId"]
    require(article_id in articles, "stale article binding: ID missing")
    article, digest = articles[article_id]
    require(article.get("published") is True and article.get("allowed") is True,
            "stale article binding: article unavailable in the bundle")
    revision = entry["articleRevision"]
    require(type(revision) is int and revision > 0, "invalid article revision")
    require(revision == article["revision"], "stale article revision")
    require(entry["articleSha256"] == digest, "stale article file digest")
    require(entry["articleTitle"] == article["title"], "stale article title")

    match = entry["match"]
    require(isinstance(match, dict), "invalid match")
    if match.get("kind") == "literal":
        require(set(match) == {"kind"} and candidates.get(key) == [article_id],
                "literal title match missing or ambiguous")
    else:
        require(match.get("kind") == "reviewed" and set(match) == {"kind", "reason"}
                and nonempty_text(match["reason"]), "invalid reviewed match or missing reason")

    covered, gaps = entry["covered"], entry["gaps"]
    require(isinstance(covered, list) and isinstance(gaps, list)
            and all(nonempty_text(gap) for gap in gaps), "invalid covered portions or gaps")
    require(len(set(gaps)) == len(gaps), "duplicate gap")
    status = entry["status"]
    require(status in STATUSES, "unknown coverage status")
    expected = "partial" if covered and gaps else "covered" if covered else "uncovered"
    require(status == expected and (covered or gaps), "status conflicts with covered portions or gaps")

    anchors = {"lead": article.get("leadRefs", []) if article.get("lead") else []}
    for collection in ("sections", "facts"):
        for item in article.get(collection, []):
            if collection == "sections" and "id" not in item:
                continue
            anchor = f"{collection}/{item['id']}"
            require(anchor not in anchors, f"ambiguous article anchor {anchor}")
            anchors[anchor] = item.get("refs", [])
    source_ids = {source["id"] for source in article.get("sources", [])}
    portions = set()
    for portion in covered:
        require(isinstance(portion, dict) and set(portion) == {"portion", "anchors"}
                and nonempty_text(portion["portion"]), "invalid covered portion")
        description = portion["portion"]
        require(description not in portions, "duplicate covered portion")
        portions.add(description)
        refs = portion["anchors"]
        require(isinstance(refs, list) and refs and all(nonempty_text(ref) for ref in refs)
                and len(set(refs)) == len(refs), "invalid or duplicate passage anchors")
        for ref in refs:
            require(ref in anchors, f"unknown passage anchor {ref}")
            require(anchors[ref] and set(anchors[ref]) <= source_ids,
                    f"missing or unresolved citations for {ref}")


def check(inventory, requests, articles):
    require(isinstance(inventory, dict) and set(inventory) == {"schemaVersion", "entries"},
            "invalid inventory fields")
    version = inventory["schemaVersion"]
    require(type(version) is int and version == 1, "unsupported inventory schema version")
    entries = inventory["entries"]
    require(isinstance(entries, list) and entries, "empty or invalid coverage entries")
    candidates = literal_candidates(requests, articles)
    fields = {
        "requestKey", "subjectFr", "questionFr", "articleId", "articleTitle",
        "articleRevision", "articleSha256", "match", "status", "covered", "gaps",
    }
    seen = set()
    statuses = Counter()
    matches = Counter()
    for entry in entries:
        require(isinstance(entry, dict) and set(entry) == fields, "invalid coverage entry fields")
        key = entry["requestKey"]
        require(nonempty_text(key), "invalid request key")
        require(key not in seen, f"duplicate coverage request key {key}")
        seen.add(key)
        try:
            validate_entry(entry, requests, articles, candidates)
        except (ValueError, KeyError, TypeError) as error:
            raise ValueError(f"{key}: {error}") from error
        statuses[entry["status"]] += 1
        matches[entry["match"]["kind"]] += 1
    return {
        "schemaVersion": version,
        "requestsReviewed": len(entries),
        "statusCounts": {status: statuses[status] for status in STATUSES},
        "matchCounts": {kind: matches[kind] for kind in ("literal", "reviewed")},
        "literalCandidateKeysOutsideInventory": sorted(candidates.keys() - seen),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidates", action="store_true", help="list literal title candidates by request key")
    args = parser.parse_args()
    rows = runpy.run_path(str(APP / "bin" / "catalogue-requests.py"))["requests"]()
    requests = {
        key: tuple(row["body"]["text"].split(" : ", 1))
        for key, row in rows.items()
    }
    articles = load_articles(DATA / "knowledges")
    result = (literal_candidates(requests, articles) if args.candidates
              else check(parse_json((DATA / "coverage.json").read_bytes()), requests, articles))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as error:
        sys.exit(f"coverage: {error}")

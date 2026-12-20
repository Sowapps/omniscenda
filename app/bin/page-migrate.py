#!/usr/bin/env python3
"""Compare a disposable legacy reader and its composed-page candidate."""

import argparse
from hashlib import sha256
from html.parser import HTMLParser
from http.client import HTTPConnection, HTTPException
import json
import os
import sys
from unicodedata import category
from urllib.parse import quote, unquote, urlencode, urlsplit


LANGUAGES = ("fr", "en")
PILOT = {f"osdemo-{number:03}" for number in range(1, 34)}
HOMONYMS = {f"osdemo-{number:03}" for number in range(25, 31)}
RELEASES = {
    "osdemo-031": "1970-04-17",
    "osdemo-032": "1980-05-16",
    "osdemo-033": "2020-12-18",
}
ARTIST, BIOGRAPHY, DISCOGRAPHY = "osdemo-022", "osdemo-023", "osdemo-024"
FORBIDDEN_PORTS = range(18089, 18094)
MAX_RESPONSE = 16 * 1024 * 1024
TEMPORARY_REDIRECTS = {302, 303, 307}


class CheckFailed(Exception):
    pass


class Incomplete(Exception):
    pass


def require(condition, message):
    if not condition:
        raise CheckFailed(message)


def encoded(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()


def fingerprint(value):
    return sha256(encoded(value)).hexdigest()


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON member")
        result[key] = value
    return result


def invalid_constant(_value):
    raise CheckFailed("invalid JSON number")


def get(connection, path, status=200):
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        if response.status >= 500 or response.status in (401, 403, 409, 429):
            raise Incomplete(f"service returned HTTP {response.status}")
        allowed = {status} if isinstance(status, int) else status
        require(response.status in allowed, f"{path.split('?')[0]} returned HTTP {response.status}")
        payload = response.read(MAX_RESPONSE + 1)
        require(len(payload) <= MAX_RESPONSE, "response exceeds byte limit")
        return response.headers, payload
    except (OSError, HTTPException) as error:
        connection.close()
        raise Incomplete(f"HTTP transport failed ({type(error).__name__})") from None
    except (CheckFailed, Incomplete):
        connection.close()
        raise


def get_json(connection, path):
    headers, payload = get(connection, path)
    require(headers.get_content_type() == "application/json", "expected JSON media type")
    try:
        value = json.loads(payload.decode("utf-8"), object_pairs_hook=unique_object,
                           parse_constant=invalid_constant)
    except (ValueError, RecursionError):
        raise CheckFailed("invalid UTF-8 JSON") from None
    require(isinstance(value, dict), "expected a JSON object")
    return value


def route(path, **params):
    return path + "?" + urlencode(params)


def page_route(page_id, lang):
    return route(f"/api/reader/pages/{page_id}", lang=lang)


def catalogue(connection, lang):
    data = get_json(connection, route("/api/reader", lang=lang))
    require(data.get("lang") == lang and isinstance(data.get("articles"), list),
            "expected the localized article list")
    articles = {}
    slugs = set()
    for article in data["articles"]:
        require(isinstance(article, dict) and isinstance(article.get("id"), str),
                "invalid article identity")
        article_id = article["id"]
        slug = article.get("slug")
        require(article_id in PILOT and article_id not in articles, "unexpected or duplicate subject ID")
        require(isinstance(slug, str) and slug and slug not in slugs, "missing or duplicate legacy slug")
        slugs.add(slug)
        articles[article_id] = article
    require(articles.keys() == PILOT, "missing subject IDs: " + ", ".join(sorted(PILOT - articles.keys())))
    return articles


def canonical_path(value, lang, namespace):
    prefix = f"/{lang}/{namespace}/"
    require(isinstance(value, str) and value.startswith(prefix), "unexpected canonical URL prefix")
    try:
        slug = unquote(value[len(prefix):], errors="strict")
    except UnicodeError:
        raise CheckFailed("invalid UTF-8 canonical URL") from None
    require(bool(slug) and all(ch.isalnum() or ch == "-" or category(ch).startswith("M") for ch in slug),
            "invalid canonical slug")
    return prefix + quote(slug)


def redirect(connection, source, target):
    headers, _ = get(connection, source, TEMPORARY_REDIRECTS)
    locations = headers.get_all("Location", [])
    require(len(locations) == 1, "expected one redirect Location")
    try:
        location = urlsplit(locations[0])
        host = "[::1]" if connection.host == "::1" else "127.0.0.1"
        absolute = location.scheme == "http" and location.netloc == f"{host}:{connection.port}"
        require(absolute or not (location.scheme or location.netloc), "redirect leaves the test origin")
        # Encoded separators can have different routing semantics from literal separators.
        link = "/".join(quote(unquote(part, errors="strict"), safe="") for part in location.path.split("/"))
    except (ValueError, UnicodeError):
        raise CheckFailed("invalid redirect Location") from None
    require(link == target and not (location.query or location.fragment), "redirect target differs")


def old_route(article, lang, **params):
    return route("/reader/", lang=lang, id=article["id"], slug=article["slug"], **params)


class PageHtml(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.main = False
        self.hidden = None
        self.text = []
        self.ids = set()
        self.links = set()

    def handle_starttag(self, tag, attrs):
        if tag == "main":
            self.main = True
        if not self.main:
            return
        attrs = dict(attrs)
        if tag in {"script", "style", "template"}:
            self.hidden = tag
        if not self.hidden:
            if attrs.get("id"):
                self.ids.add(attrs["id"])
            if tag == "a" and attrs.get("href"):
                self.links.add(attrs["href"])

    def handle_endtag(self, tag):
        if tag == self.hidden:
            self.hidden = None
        if tag == "main":
            self.main = False

    def handle_data(self, data):
        if self.main and not self.hidden:
            self.text.append(data)


def page_html(connection, path, title):
    headers, payload = get(connection, path)
    require(headers.get_content_type() == "text/html", "expected HTML media type")
    parsed = PageHtml()
    try:
        parsed.feed(payload.decode("utf-8"))
        parsed.close()
    except (ValueError, UnicodeError):
        raise CheckFailed("invalid HTML response") from None
    require(isinstance(title, str) and title.strip(), "missing page title")
    require(" ".join(title.split()) in " ".join(" ".join(parsed.text).split()),
            "page title missing from first main HTML")
    return parsed


def nodes(body):
    require(isinstance(body, list), "expected a node list")
    for node in body:
        require(isinstance(node, dict) and isinstance(node.get("key"), str)
                and node["key"] and isinstance(node.get("kind"), str) and node["kind"],
                "invalid resolved node")
        yield node
        if "children" in node:
            yield from nodes(node["children"])


def read_page(connection, page_id, lang, subject_id, namespace):
    page = get_json(connection, page_route(page_id, lang))
    require(page.get("id") == page_id and page.get("lang") == lang,
            "page identity or requested locale differs")
    require("subject_id" in page and page["subject_id"] == subject_id, "subject binding differs")
    require(isinstance(page.get("edition"), str) and page["edition"], "missing edition")
    flat = list(nodes(page.get("body")))
    require(flat and len({node["key"] for node in flat}) == len(flat), "empty body or repeated anchor")
    url = canonical_path(page.get("url"), lang, namespace)
    return page, flat, url


def items(node):
    entries = node.get("items")
    require(isinstance(entries, list) and all(isinstance(item, dict) for item in entries),
            "expected resolved list items")
    return entries


def targets(entries):
    values = [entry.get("target") for entry in entries]
    require(all(isinstance(value, str) for value in values), "list item lacks a target ID")
    require(len(set(values)) == len(values), "repeated list target")
    return set(values)


def compare_article(before, after, surface):
    require(isinstance(after, dict), f"missing {surface} article")
    changed = [key for key in before.keys() | after.keys()
               if key not in before or key not in after or encoded(before[key]) != encoded(after[key])]
    # Emit only names already present in the baseline, never unexpected field names or values.
    fields = ", ".join(sorted(set(changed) & before.keys()))
    if any(key not in before for key in changed):
        fields = (fields + ", " if fields else "") + "additional fields"
    require(not changed, f"{surface} article differs ({fields})")


def check_article(connection, lang, article, after):
    article_id = article["id"]
    compare_article(article, after, "candidate catalogue")
    page, flat, url = read_page(connection, article_id, lang, article_id, "wiki")
    compare_article(article, page.get("technical"), "technical")
    require(page.get("title") == article.get("title"), "localized page title differs")
    lead = article.get("lead")
    sections = article.get("sections")
    require(isinstance(lead, str) and isinstance(sections, list), "invalid legacy lead or section list")
    if lead.strip():
        require(any(node.get("text") == lead for node in flat), "public lead missing from resolved body")
    for section in sections:
        require(isinstance(section, dict) and isinstance(section.get("heading"), str)
                and isinstance(section.get("text"), str), "invalid legacy section")
        require(any(node.get("heading") == section["heading"]
                    and any(part.get("text") == section["text"] for part in nodes([node]))
                    for node in flat), "independent public section missing from resolved body")
    html = page_html(connection, url, page["title"])
    technical_url = url + "/technical"
    technical = page_html(connection, technical_url, page["title"])
    require(technical.text != html.text, "technical HTML repeats the composed view")
    redirect(connection, old_route(article, lang), url)
    redirect(connection, old_route(article, lang, view="technical"), technical_url)
    return page, flat, url, html


def check_navigation(connection, lang, inventory, edition):
    group, body, url = read_page(connection, "group-let-it-be", lang, None, "wiki")
    require(url == f"/{lang}/wiki/let-it-be", "unexpected Let It Be chooser URL")
    require(group.get("edition") == edition, "chooser edition differs")
    require("technical" in group and group["technical"] is None, "chooser carries technical data")
    meanings = [entry for node in body if node["kind"] == "list" for entry in items(node)]
    require(targets(meanings) == HOMONYMS, "chooser must list exactly the six subject IDs")
    links = page_html(connection, url, group.get("title")).links
    for article_id in HOMONYMS:
        require(inventory[article_id][2] in links or unquote(inventory[article_id][2]) in links,
                "homonym canonical link missing from chooser HTML")
    get(connection, url + "/technical", 404)

    guide, _, url = read_page(connection, "reading-guide", lang, None, "help")
    require(guide.get("edition") == edition, "guide edition differs")
    require("technical" in guide and guide["technical"] is None, "guide carries technical data")
    if lang == "fr":
        require(url == "/fr/help/reading", "unexpected French reading guide URL")
    page_html(connection, url, guide.get("title"))
    get(connection, url + "/technical", 404)


def check_plan(connection, lang, baseline, inventory, edition):
    _, body, url, html = inventory[ARTIST]
    require(url == f"/{lang}/wiki/paul-mccartney", "unexpected artist URL")
    by_key = {node["key"]: node for node in body}
    bio = by_key.get("biographie", {})
    require(bio.get("kind") == "include_page" and bio.get("target") == BIOGRAPHY and bio.get("children"),
            "artist biography does not include the standalone subject")
    discography = by_key.get("discographie", {})
    require(discography.get("kind") == "list", "artist lacks selected discography")
    releases = items(discography)
    require(targets(releases) == RELEASES.keys(), "discography does not resolve the three reviewed album IDs")
    require([(item["target"], item.get("date")) for item in releases] == list(RELEASES.items())
            and all(item.get("refs") for item in releases),
            "selected release order, date or evidence differs")
    require({"biographie", "discographie"} <= html.ids, "artist anchors missing from first HTML")
    require(inventory[BIOGRAPHY][2] in html.links, "standalone biography link missing from artist HTML")
    parent_url = url + "#biographie"
    require(parent_url in inventory[BIOGRAPHY][3].links, "biography lacks a return to the artist passage")

    for query in ("bio McCartney", "81 m"):
        result = get_json(connection, route("/api/reader/search", lang=lang, q=query))
        require(result.get("edition") == edition, "search edition differs")
        hits = result.get("hits")
        require(isinstance(hits, list) and hits and all(isinstance(hit, dict) for hit in hits),
                f"no explained search results for {query}")
        ids = [hit.get("id", hit.get("target")) for hit in hits]
        require(all(isinstance(article_id, str) and article_id in PILOT for article_id in ids)
                and len(ids) == len(set(ids)) and all(hit.get("reason") for hit in hits),
                f"invalid, repeated or unexplained subject result for {query}")
        if query == "bio McCartney":
            require(set(ids) == {ARTIST, BIOGRAPHY}
                    and hits[ids.index(ARTIST)].get("anchor") == "biographie",
                    "biography search differs from the two planned destinations")
        else:
            require("osdemo-004" in ids, "81 m search misses the Edoux lift")

    require(inventory["osdemo-013"][2] == f"/{lang}/wiki/1889-03-31", "exact date is not reserved")
    year, year_body, url = read_page(connection, "year-1889", lang, None, "wiki")
    require("technical" in year and year["technical"] is None and year.get("edition") == edition
            and url == f"/{lang}/wiki/1889", "year page gained subject data or has the wrong address")
    page_html(connection, url, year.get("title"))
    for timeline in (inventory["osdemo-013"][1], year_body):
        occurrences = {item.get("target") for node in timeline if node["kind"] == "timeline"
                       for item in items(node) if isinstance(item.get("target"), str)}
        require("osdemo-012" in occurrences and "osdemo-002" not in occurrences,
                "calendar lost the inauguration or treated the construction link as an occurrence")
    mismatched = {**baseline[ARTIST], "slug": baseline[DISCOGRAPHY]["slug"]}
    get(connection, old_route(mismatched, lang), {400, 404})
    get(connection, page_route("p05-missing-subject", lang), 404)
    get(connection, route("/reader/", lang=lang, id="p05-missing-subject"), 404)


def audit(legacy, candidate):
    report = {"languages": {}, "problems": []}

    def check(label, test, *values):
        try:
            return test(*values)
        except CheckFailed as error:
            report["problems"].append({"check": label, "detail": str(error)})
        except (Incomplete, RecursionError) as error:
            detail = str(error) if isinstance(error, Incomplete) else "response nesting exceeds bounds"
            report["problems"].append({"check": label, "detail": detail, "incomplete": True})

    for lang in LANGUAGES:
        rows = {}
        report["languages"][lang] = rows
        before = check(f"{lang} legacy catalogue", catalogue, legacy, lang)
        after = check(f"{lang} candidate catalogue", catalogue, candidate, lang)
        if before is None or after is None:
            continue
        inventory = {}
        for article_id in sorted(before):
            result = check(f"{lang} {article_id}", check_article, candidate, lang, before[article_id],
                           after[article_id])
            if result is None:
                continue
            inventory[article_id] = result
            page, _, url, _ = result
            rows[article_id] = {"url": url, "legacy_sha256": fingerprint(before[article_id]),
                                "technical_sha256": fingerprint(page["technical"]),
                                "body_sha256": fingerprint(page["body"])}
        if inventory.keys() == PILOT:
            def consistent():
                editions = {result[0]["edition"] for result in inventory.values()}
                require(len(editions) == 1, "articles span multiple editions")
                require(len({result[2] for result in inventory.values()}) == len(PILOT),
                        "article canonical URLs collide")
                return next(iter(editions))

            edition = check(f"{lang} inventory", consistent)
            if edition is not None:
                check(f"{lang} guide and homonyms", check_navigation, candidate, lang, inventory, edition)
                check(f"{lang} plan cases", check_plan, candidate, lang, before, inventory, edition)

        def verify_seal(connection, initial):
            require(encoded(catalogue(connection, lang)) == encoded(initial), "catalogue changed during the audit")

        check(f"{lang} legacy final catalogue", verify_seal, legacy, before)
        check(f"{lang} candidate final catalogue", verify_seal, candidate, after)

    report["status"] = ("incomplete" if any(p.get("incomplete") for p in report["problems"])
                        else "failed" if report["problems"] else "pass")
    print(json.dumps(report, indent=2))
    return {"pass": 0, "failed": 1, "incomplete": 2}[report["status"]]


def port_number(argument):
    try:
        port = int(argument)
    except ValueError:
        port = 0
    if not 1 <= port <= 65535 or port in FORBIDDEN_PORTS:
        raise argparse.ArgumentTypeError("choose a disposable TCP port outside 18089–18093")
    return port


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before-port", required=True, type=port_number, help="legacy loopback instance")
    parser.add_argument("--port", required=True, type=port_number, help="composed loopback candidate")
    args = parser.parse_args()
    if args.before_port == args.port:
        parser.error("legacy and candidate require distinct ports")
    host = os.getenv("OS_PRIVATE_LOOPBACK") or "127.0.0.1"
    if host not in ("127.0.0.1", "::1"):
        parser.error("invalid loopback address")
    legacy = HTTPConnection(host, args.before_port, timeout=5)
    candidate = HTTPConnection(host, args.port, timeout=5)
    try:
        return audit(legacy, candidate)
    finally:
        legacy.close()
        candidate.close()


if __name__ == "__main__":
    sys.exit(main())

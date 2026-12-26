"""Find short passages for private review on the configured publisher sites.

Network access happens only when discovery is called. Callers must establish
permission for that run and keep returned excerpts within authorized review.

Discovery ranks homepage links and sitemap entries by lexical overlap with the
topic, then ranks candidate paragraphs by overlap and title/URL context. It
folds case and accents and strips simple plural endings. It does not resolve
meaning, document identity across URLs, or permitted use. Opaque links without
topical labels, JavaScript-rendered content and some HTML structures are missed.
Extracts are normalized plain text and may end mid-word at the character cap.

The per-host time budget is checked between requests and during body reads.
Socket timeouts apply to I/O. DNS and HTTP header processing can overrun the
wall-clock budget. The byte budgets measure response bodies read by this tool.
"""

from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from email.message import Message
from hashlib import sha256
from html.parser import HTMLParser
from http.client import HTTPException, HTTPSConnection
import re
import socket
import ssl
from time import monotonic
import unicodedata
from urllib.parse import quote, unquote, urljoin, urlsplit, urlunsplit
from xml.etree import ElementTree

from media_transport import MAX_REPORT_BYTES
from v1_pacing import MAX_DELAY, REFUSED, PacingRefusal, request_window


PUBLISHERS = {
    "tower": (("www.toureiffel.paris", "Tour Eiffel"),),
    "music": (("www.thebeatles.com", "The Beatles"),
              ("www.paulmccartney.com", "Paul McCartney")),
}
AGENT = "OmniscendaDiscovery"
MAX_REQUESTS_PER_HOST = 12
MAX_REDIRECTS = 2
MAX_BYTES_PER_HOST = 2 * 1024 * 1024
MAX_PAGE_BYTES = 512 * 1024
MAX_ROBOTS_BYTES = 500 * 1024
MAX_SITEMAPS = 3
MAX_CANDIDATES = 6
MAX_PASSAGE_CHARS = 1000
MAX_RESULTS = 10
TIMEOUT = 4
HOST_SECONDS = 15
XML_TYPES = {"application/xml", "text/xml", "application/sitemap+xml"}
REDIRECTS = {301, 302, 303, 307, 308}
STOP_WORDS = set("""
    a an and are as at by did does for from how in is it of on or that the
    their this to was were what when where which who with
    a au aux avec c ce ces d dans de des du en est et l la le les leur n
    ou par pour qu que quel quelle quels quelles qui s se sur un une
""".split())
UNRESERVED = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~"
PERCENT = re.compile(r"%([0-9a-fA-F]{2})")


class _Refusal(Exception):
    """A fixed diagnostic code with no content or URL."""


def _terms(value):
    folded = unicodedata.normalize("NFKD", value.casefold())
    folded = "".join(char for char in folded if not unicodedata.combining(char))
    words = set(re.findall(r"[^\W_]+", folded)) - STOP_WORDS
    return {word[:-1] if len(word) > 4 and word.endswith("s") else word
            for word in words if len(word) > 1}


def _uri_octets(value):
    def canonical(match):
        char = chr(int(match[1], 16))
        return char if char in UNRESERVED else match[0].upper()

    return PERCENT.sub(canonical, quote(value, safe="/%:@!$&'()*+,;=?[]"))


def _publisher_url(host, base, reference):
    if (not reference or len(reference) > 2048
            or any(ord(char) < 33 or ord(char) == 127 for char in reference)
            or "\\" in reference or re.search(r"%(?![0-9a-fA-F]{2})", reference)):
        return None
    try:
        parts = urlsplit(urljoin(base, reference))
    except ValueError:
        return None
    if parts.scheme != "https" or parts.netloc.lower() != host or parts.query:
        return None
    path = _uri_octets(parts.path or "/")
    if (path.startswith("//") or re.search(r"%(?:0[0-9A-F]|1[0-9A-F]|7F|2F|5C)", path)
            or {".", ".."}.intersection(path.split("/"))):
        return None
    return urlunsplit(("https", host, path, "", ""))


def _rule_matches(pattern, path):
    anchored = pattern.endswith("$")
    pattern = pattern.removesuffix("$")
    prefix, *pieces = pattern.split("*")
    if not path.startswith(prefix):
        return False
    if not pieces:
        return path == prefix if anchored else True
    start, end = len(prefix), len(path)
    if anchored:
        suffix = pieces.pop()
        if not path.endswith(suffix):
            return False
        end -= len(suffix)
        if end < start:
            return False
    for piece in pieces:
        position = path.find(piece, start, end)
        if position == -1:
            return False
        start = position + len(piece)
    return True


class _Robots:
    def __init__(self, body=b"", *, research=False):
        self.sitemaps = []
        self.rules = []
        self.crawl_delay = 0
        directives = {"allow", "disallow", "crawl-delay", "request-rate"}
        if research:
            directives.add("visit-time")
        agents, records, groups = [], [], []
        try:
            lines = body.decode("utf-8-sig").splitlines()
        except UnicodeDecodeError as error:
            raise _Refusal("robots-encoding") from error
        for line in lines:
            key, _, value = line.split("#", 1)[0].partition(":")
            key, value = key.strip().lower(), value.strip()
            if key == "sitemap" and value:
                self.sitemaps.append(value)
            elif key == "user-agent" and value:
                if records:
                    groups.append((agents, records))
                    agents, records = [], []
                agents.append(value.lower())
            elif agents and key in directives:
                records.append((key, value))
        groups.append((agents, records))
        agent = AGENT.lower()
        if not any(agent in names for names, _ in groups):
            agent = "*"
        for names, rules in groups:
            if agent not in names:
                continue
            for key, value in rules:
                if research and key == "crawl-delay":
                    if not value.isascii() or not value.isdecimal():
                        raise _Refusal("robots-crawl-delay-format")
                    seconds = value.lstrip("0")
                    if not seconds or len(seconds) > len(str(MAX_DELAY)):
                        raise _Refusal("robots-crawl-delay-range")
                    delay = int(seconds)
                    if delay > MAX_DELAY:
                        raise _Refusal("robots-crawl-delay-range")
                    self.crawl_delay = max(self.crawl_delay, delay)
                    continue
                if key in {"crawl-delay", "request-rate", "visit-time"} and (research or value):
                    raise _Refusal("robots-rate-directive")
                if not value:
                    continue
                if not value.startswith("/"):
                    raise _Refusal("robots-rule")
                pattern = _uri_octets(value)
                literal = pattern.removesuffix("$").replace("*", "")
                length = len(PERCENT.sub("_", literal))
                self.rules.append((length, key == "allow", pattern))

    def allows(self, path):
        matches = ((length, allow) for length, allow, pattern in self.rules
                   if _rule_matches(pattern, path))
        return max(matches, default=(0, True))[1]


class _Site:
    def __init__(self, host, reports, *, research=False):
        self.host = host
        self.root = "https://" + host + "/"
        self.reports = reports
        self.research = research
        self.attempts = 0
        self.page_limit = MAX_PAGE_BYTES
        self.socket_timeout = TIMEOUT
        self.remaining = {"discovery": MAX_BYTES_PER_HOST, "report": MAX_REPORT_BYTES}
        self.deadline = monotonic() + HOST_SECONDS
        self.robots = None
        self.halted = False
        self.home = self.root
        self.moved = None  # Where another site was named. Only the caller may decide to go there.

    def _time_left(self):
        remaining = self.deadline - monotonic()
        if remaining <= 0:
            raise _Refusal("time-budget")
        return remaining

    @contextmanager
    def _request_window(self, robots):
        if not self.research:
            yield None
            return
        delay = None if robots else self.robots.crawl_delay
        try:
            with request_window(self.host, self.deadline, crawl_delay=delay) as policy:
                yield policy
            self._time_left()
        except PacingRefusal as error:
            raise _Refusal(str(error)) from error

    @staticmethod
    def _observe_robots(policy, body):
        if policy is not None:
            # Publish the policy before a concurrent reader can send any request.
            policy.delay = REFUSED
            policy.delay = _Robots(body, research=True).crawl_delay

    def _body(self, response, ceiling, budget, byte_limit):
        size = response.getheader("Content-Length")
        if size is not None:
            if len(size) > 12 or not size.isascii() or not size.isdecimal():
                raise _Refusal("response-length")
            size = int(size)
            if size > min(ceiling, self.remaining[budget]):
                raise _Refusal(byte_limit)
        chunks = bytearray()
        while True:
            self._time_left()
            if size is not None and len(chunks) == size:
                return bytes(chunks)
            if self.remaining[budget] == 0:
                raise _Refusal(byte_limit)
            unread = size - len(chunks) if size is not None else ceiling - len(chunks) + 1
            chunk = response.read1(min(8192, unread, self.remaining[budget]))
            if not chunk:
                self._time_left()
                if size is not None:
                    raise _Refusal("response-length")
                return bytes(chunks)
            self.remaining[budget] -= len(chunk)
            chunks.extend(chunk)
            if len(chunks) > ceiling:
                raise _Refusal(byte_limit)

    def connection(self, timeout):
        return HTTPSConnection(self.host, timeout=timeout)

    def get(self, url, kinds, *, robots=False):
        report = not robots and kinds == {"application/pdf"}
        xml_report = (self.research and not robots and kinds == {"text/xml", "application/xml"}
                      and self.host == "www.ebi.ac.uk" and url.endswith("/fullTextXML"))
        budget = "report" if report or xml_report else "discovery"
        byte_limit = "pdf-byte-budget" if report else ("xml-byte-budget" if xml_report else "byte-budget")
        for hop in range(MAX_REDIRECTS + 1):
            if self.attempts >= MAX_REQUESTS_PER_HOST:
                raise _Refusal("request-budget")
            if self.remaining[budget] == 0:
                raise _Refusal(byte_limit)
            path = urlsplit(url).path
            if urlsplit(url).query:
                if not getattr(self, "research", False) or url != getattr(self, "index_request", None):
                    raise _Refusal("search-scope")
                path += "?" + urlsplit(url).query
            if not robots and (self.robots is None or not self.robots.allows(path)):
                raise _Refusal("robots-disallow")
            with self._request_window(robots) as pacing:
                timeout = min(12 if xml_report else getattr(self, "socket_timeout", TIMEOUT), self._time_left())
                self.attempts += 1
                connection = self.connection(timeout)
                try:
                    connection.request("GET", path, headers={
                        "User-Agent": AGENT, "Accept-Encoding": "identity",
                        "Accept": ", ".join(sorted(kinds)), "Connection": "close",
                    })
                    with connection.getresponse() as response:
                        if pacing is not None:
                            self._time_left()
                        status = response.status
                        if status in REDIRECTS:
                            if hop == MAX_REDIRECTS:
                                raise _Refusal("redirect-budget")
                            target = _publisher_url(self.host, url, response.getheader("Location"))
                            if target is None:
                                self.moved = response.getheader("Location")
                                raise _Refusal("redirect-scope")
                            url = target
                            continue
                        if robots and status in {404, 410}:
                            self._observe_robots(pacing, b"")
                            return url, b"", None, ""
                        if status != 200:
                            if status == 429 or response.getheader("Retry-After") is not None:
                                self.halted = True
                            raise _Refusal(f"http-{status}")
                        if response.getheader("Content-Encoding", "identity").lower() != "identity":
                            raise _Refusal("response-encoding")
                        transfer = response.getheader("Transfer-Encoding")
                        if transfer is not None and (
                            transfer.lower() != "chunked"
                            or response.getheader("Content-Length") is not None
                        ):
                            raise _Refusal("response-framing")
                        mime = Message()
                        mime["Content-Type"] = response.getheader("Content-Type", "")
                        if mime.get_content_type() not in kinds or not mime["Content-Type"]:
                            raise _Refusal("response-type")
                        directives = response.getheader("X-Robots-Tag", "")
                        ceiling = MAX_ROBOTS_BYTES if robots else self.page_limit
                        if xml_report and response.getheader("Content-Range") is not None:
                            raise _Refusal("response-framing")
                        if report:
                            if PUBLISHER_EXCLUSION.search(directives.lower()):
                                raise _Refusal("pdf-publisher-exclusion")
                            if response.getheader("Content-Range") is not None:
                                raise _Refusal("response-framing")
                            ceiling = MAX_REPORT_BYTES
                        data = self._body(response, ceiling, budget, byte_limit)
                        if robots:
                            self._observe_robots(pacing, data)
                        return url, data, mime.get_content_charset(), directives
                except socket.gaierror as error:
                    raise _Refusal("transport-dns") from error
                except ssl.SSLError as error:
                    raise _Refusal("transport-tls") from error
                except TimeoutError as error:
                    raise _Refusal("transport-timeout") from error
                except (HTTPException, OSError) as error:
                    raise _Refusal("transport") from error
                finally:
                    connection.close()
        raise _Refusal("redirect-budget")

    def try_get(self, url, kinds, *, robots=False):
        if self.halted:
            return None
        try:
            return self.get(url, kinds, robots=robots)
        except _Refusal as error:
            self.reports[(self.host, str(error))] += 1
            return None


_HIDDEN_TAGS = {"button", "form", "head", "noscript", "script", "style", "svg", "template"}
_CHROME_TAGS = {"aside", "footer", "header", "nav"}
_VOID_TAGS = set("area base br col embed hr img input link meta param source track wbr".split())
_HEADINGS = set("h1 h2 h3 h4 h5 h6".split())
_TEXT_TAGS = _HEADINGS | {"p", "title"}
_PARAGRAPH_BREAKS = _HEADINGS | {
    "article", "aside", "div", "footer", "header", "main", "nav", "ol",
    "p", "section", "table", "ul",
}
_TABLE_OMITTED = {
    "canvas", "iframe", "menu", "noembed", "noframes", "plaintext", "select",
    "textarea", "title", "xmp",
}
_TABLE_ROLES_OMITTED = {"banner", "complementary", "contentinfo", "menu", "menubar", "navigation"}
_TABLE_SECTIONS = {"thead", "tbody", "tfoot"}
_CELL_TAGS = {"th", "td"}
_TABLE_TEXT_BREAKS = _PARAGRAPH_BREAKS | {"blockquote", "dd", "dl", "dt", "hr", "li", "pre"}
# max-snippet:-1 means no limit. Many sites write it on every page. Any other value restricts the use of the text.
PUBLISHER_EXCLUSION = re.compile(r"\b(?:noindex|nosnippet|noarchive|noai|none|max-snippet(?!\s*:\s*-1(?![0-9])))\b")
_CSS_COMMENTS = re.compile(r"/\*.*?(?:\*/|\Z)", re.S)
_HIDDEN_STYLE = re.compile(
    r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse)"
    r"|content-visibility\s*:\s*hidden)\s*(?:!\s*important\s*)?(?:;|$)", re.I
)
_NUMERIC_SCRIPT = re.compile(r"[0-9+−-]+")
_SCRIPTS = {
    "sup": str.maketrans("0123456789+−-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁻"),
    "sub": str.maketrans("0123456789+−-", "₀₁₂₃₄₅₆₇₈₉₊₋₋"),
}


class _Table:
    """Collect a flat table whose labels can be paired by cell position."""

    def __init__(self, depth, ordinal):
        self.depth = depth
        self.ordinal = ordinal
        self.valid = True
        self.caption = None
        self.rows = []
        self.row_depth = None
        self.field = None

    def start(self, tag, attrs, parent, depth, blocked, main, duplicate_attrs):
        if tag == "tr":
            direct = parent == "table" and depth == self.depth + 1
            section = parent in _TABLE_SECTIONS and depth == self.depth + 2
            if self.row_depth is not None or not (direct or section):
                self.valid = False
            else:
                self.row_depth = depth
                self.rows.append((main, attrs.get("id"), parent, blocked, []))
        elif tag in _CELL_TAGS:
            if (self.row_depth != depth - 1 or self.field is not None or duplicate_attrs or "headers" in attrs
                    or any(name in attrs and attrs[name] != "1" for name in ("colspan", "rowspan"))):
                self.valid = False
            else:
                self.field = (depth, tag, (attrs.get("scope") or "").lower(), None if blocked else [])
        elif tag == "caption":
            if depth != self.depth + 1 or self.rows or self.caption is not None:
                self.valid = False
            else:
                self.field = (depth, tag, "", None if blocked else [])
        elif tag in {"col", "colgroup"} and blocked:
            self.valid = False
        elif tag in _TABLE_TEXT_BREAKS and not blocked:
            self.data(" ", tag)

    def end(self, tag, depth, blocked):
        if self.field and depth <= self.field[0]:
            field_depth, kind, scope, chunks = self.field
            self.field = None
            if depth != field_depth:
                self.valid = False
                return
            value = None if chunks is None else " ".join("".join(chunks).split())
            if kind == "caption":
                self.caption = value or ""
            else:
                self.rows[-1][-1].append((kind, scope, value))
        elif tag in _TABLE_TEXT_BREAKS and not blocked:
            self.data(" ", tag)
        if self.row_depth is not None and depth <= self.row_depth:
            self.valid = self.valid and depth == self.row_depth
            self.row_depth = None

    def data(self, data, tag):
        if self.field and (chunks := self.field[3]) is not None:
            if tag in _SCRIPTS and _NUMERIC_SCRIPT.fullmatch(data):
                data = data.translate(_SCRIPTS[tag])
            chunks.append(data)

    def passages(self):
        if not self.valid or not self.rows:
            return
        _, _, section, blocked, headers = self.rows[0]
        if blocked or section == "tfoot" or not headers:
            return
        columns = []
        for i, (kind, scope, value) in enumerate(headers):
            if value == "" and i == 0 and not scope:
                columns.append("")  # A blank corner requires a row header below it.
            elif kind == "th" and scope in {"", "col"} and value:
                columns.append(value)
            else:
                return
        labels = [label.casefold() for label in columns]
        if not any(columns) or len(set(labels)) != len(labels):
            return

        # A later header band may change the meaning of subsequent columns.
        body = self.rows[1:]
        for _, _, section, _, cells in body:
            if section == "tfoot":
                continue
            if (section == "thead" or (cells and all(kind == "th" for kind, _, _ in cells))
                    or any(kind == "th" and (i != 0 or scope not in {"", "row"})
                           for i, (kind, scope, _) in enumerate(cells))):
                return
        prefixes = [f"{label}: " if label else "" for label in columns]
        for ordinal, (main, reference, section, blocked, cells) in enumerate(body, 2):
            if blocked or section == "tfoot" or len(cells) != len(columns):
                continue
            fields = []
            has_data = False
            for i, (prefix, (kind, scope, value)) in enumerate(zip(prefixes, cells)):
                if value is None:
                    break
                if i == 0 and kind == "th" and scope in {"", "row"} and value:
                    fields.append((prefix, value))
                elif kind == "td" and not scope and prefix:
                    if value:
                        fields.append((prefix, value))
                        has_data = True
                else:
                    break
            else:
                if not has_data:
                    continue
                if self.caption:
                    fields.insert(0, ("", self.caption))
                if sum(len(prefix) + len(value) for prefix, value in fields) + 3 * (len(fields) - 1) > MAX_PASSAGE_CHARS:
                    continue
                locator = f"table {self.ordinal} / row {ordinal}"
                if reference and len(reference) <= 120 and reference.isprintable():
                    locator = "#" + quote(reference, safe="")
                yield main, locator, " | ".join(prefix + value for prefix, value in fields)


class _Page(HTMLParser):
    def __init__(self, html, directives):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.capture = None
        self.link = None
        self.title = ""
        self.first_heading = ""
        self.links = []
        self.paragraphs = []
        self.table_rows = []
        self.table = None
        self.table_ordinal = 0
        self.table_room = MAX_PAGE_BYTES
        self.heading = ""
        self.directives = directives.lower()
        self.feed(html)
        self.close()
        self._finish()
        self._finish_link()
        if PUBLISHER_EXCLUSION.search(self.directives):
            self.table_rows.clear()

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == "meta" and (attrs.get("name") or "").lower() in {"robots", AGENT.lower()}:
            self.directives += "," + (attrs.get("content") or "").lower()
        if tag in _PARAGRAPH_BREAKS and self.capture and self.capture[0] == "p":
            self.handle_endtag("p")
        parent, parent_hidden, chrome, main, table_blocked = (
            self.stack[-1] if self.stack else ("", False, False, False, False)
        )
        hidden = parent_hidden or tag in _HIDDEN_TAGS or "hidden" in attrs or (
            "data-nosnippet" in attrs or (attrs.get("aria-hidden") or "").lower() == "true"
        )
        chrome = chrome or tag in _CHROME_TAGS
        main = main or tag in {"main", "article"} or attrs.get("role") == "main"
        # The title of a drawing names an icon. It is not the title of the page and does not end a paragraph.
        if tag in _TEXT_TAGS and not (tag == "title" and any(entry[0] == "svg" for entry in self.stack)):
            self._finish()
            if tag == "title":
                if not self.title:
                    self.capture = (tag, None, main, [])
            elif not (hidden or chrome):
                self.capture = (tag, attrs.get("id"), main, [])
        if tag == "a":
            if self.link:
                self.handle_endtag("a")
            if not hidden and attrs.get("href") and "nofollow" not in (attrs.get("rel") or "").lower().split():
                self.link = (attrs["href"], [])
        roles = (attrs.get("role") or "").lower().split() if "role" in attrs else ()
        style = attrs.get("style") or ""
        duplicate_attrs = len(attrs) != len(attributes)
        table_blocked = table_blocked or hidden or chrome or tag in _TABLE_OMITTED or (
            duplicate_attrs or "inert" in attrs or (tag in {"details", "dialog"} and "open" not in attrs)
            or bool(roles and _TABLE_ROLES_OMITTED.intersection(roles))
            or bool(style and _HIDDEN_STYLE.search(_CSS_COMMENTS.sub("", style)))
        )
        depth = len(self.stack)
        if tag == "table":
            self.table_ordinal += 1
            if self.table:
                self.table.valid = False
            elif self.table_room and not table_blocked and not {"none", "presentation"}.intersection(roles):
                self.table = _Table(depth, self.table_ordinal)
        elif self.table and self.table.valid:
            self.table.start(tag, attrs, parent, depth, table_blocked, main, duplicate_attrs)
        if tag not in _VOID_TAGS:
            if depth >= 128:
                raise _Refusal("html-depth")
            self.stack.append((tag, hidden, chrome, main, table_blocked))
        if tag == "br" and not hidden:
            self.handle_data(" ", table=not table_blocked)

    def handle_startendtag(self, tag, attributes):
        self.handle_starttag(tag, attributes)
        if tag not in _VOID_TAGS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if self.capture and self.capture[0] == tag:
            self._finish()
        if tag == "a":
            self._finish_link()
        for position in range(len(self.stack) - 1, -1, -1):
            if self.stack[position][0] == tag:
                if self.table and position <= self.table.depth:
                    if position == self.table.depth:
                        self.table.end(tag, position, self.stack[position][4])
                        for row in self.table.passages():
                            self.table_room -= len(row[2])
                            if self.table_room < 0:
                                self.table_room = 0
                                break
                            self.table_rows.append(row)
                    self.table = None
                elif self.table and self.table.valid:
                    self.table.end(tag, position, self.stack[position][4])
                del self.stack[position:]
                break

    def handle_data(self, data, *, table=True):
        visible = not self.stack or not self.stack[-1][1]
        if self.capture and (self.capture[0] == "title" or visible):
            self.capture[3].append(data)
        if self.link and visible:
            self.link[1].append(data)
        if table and self.table and self.table.valid and self.stack and not self.stack[-1][4]:
            self.table.data(data, self.stack[-1][0])

    def _finish_link(self):
        if self.link:
            reference, chunks = self.link
            self.links.append((reference, " ".join("".join(chunks).split())[:240]))
            self.link = None

    def _finish(self):
        if self.capture is None:
            return
        tag, reference, main, chunks = self.capture
        self.capture = None
        value = " ".join("".join(chunks).split())
        if tag == "title":
            self.title = value[:240]
        elif tag in _HEADINGS:
            self.heading = value[:120]
            if not self.first_heading:
                self.first_heading = self.heading
        elif tag == "p" and value:
            ordinal = len(self.paragraphs) + 1
            locator = f"paragraph {ordinal}"
            if reference and len(reference) <= 120 and reference.isprintable():
                locator = "#" + quote(reference, safe="")
            elif self.heading:
                locator = f"{self.heading} / {locator}"
            self.paragraphs.append((main, locator, value))


def _page(site, response):
    _, data, charset, robots = response
    try:
        encoding = charset or "utf-8-sig"
        # Restrict publisher declarations to the expected text codecs.
        if encoding.lower() not in {"utf-8", "utf-8-sig", "utf8", "ascii", "us-ascii",
                                     "windows-1252", "cp1252", "iso-8859-1", "latin-1"}:
            raise LookupError(encoding)
        return _Page(data.decode(encoding), robots)
    except (UnicodeError, LookupError):
        site.reports[(site.host, "html-encoding")] += 1
    except AssertionError:
        # HTMLParser raises this for unknown marked sections in malformed markup.
        site.reports[(site.host, "html-format")] += 1
    except _Refusal as error:
        site.reports[(site.host, str(error))] += 1
    return None


def _sitemap(data):
    try:
        text = data.decode("utf-8-sig")
        if re.search(r"<!\s*(?:DOCTYPE|ENTITY)\b", text, re.IGNORECASE):
            raise _Refusal("sitemap-declaration")
        root = ElementTree.fromstring(text)
    except (ElementTree.ParseError, UnicodeError) as error:
        raise _Refusal("sitemap-format") from error
    namespace = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
    for prefix in ("", namespace):
        if root.tag == prefix + "sitemapindex":
            return True, root.findall(f"{prefix}sitemap/{prefix}loc")
        if root.tag == prefix + "urlset":
            return False, root.findall(f"{prefix}url/{prefix}loc")
    raise _Refusal("sitemap-format")


def _hints(site, terms, *, sections=()):
    candidates = {}
    directories = {}
    pending = {*site.robots.sitemaps, "/sitemap.xml"}

    def add(base, reference, label=""):
        url = _publisher_url(site.host, base, reference)
        if url is None or url in {site.root, site.home}:
            return
        score = len(terms & _terms(label + " " + unquote(urlsplit(url).path)))
        if score:
            candidates[url] = max(score, candidates.get(url, 0))
        elif sections and label and base == site.home:
            hits = _terms(label) & sections
            if hits:
                directories[url] = len(hits)

    home = site.try_get(site.root, {"text/html"})
    if home:
        site.home = home[0]
        page = _page(site, home)
        if page and not re.search(r"\b(?:nofollow|none)\b", page.directives):
            for reference, label in page.links:
                add(home[0], reference, label)

    seen = set()
    for _ in range(MAX_SITEMAPS):
        maps = {_publisher_url(site.host, site.root, reference) for reference in pending}
        maps = maps - {None} - seen
        if not maps:
            break
        url = min(maps, key=lambda value: (
            -len(terms & _terms(unquote(urlsplit(value).path))), value
        ))
        seen.add(url)
        response = site.try_get(url, XML_TYPES)
        if response is None:
            continue
        seen.add(response[0])
        try:
            index, entries = _sitemap(response[1])
        except _Refusal as error:
            site.reports[(site.host, str(error))] += 1
            continue
        for entry in entries:
            reference = (entry.text or "").strip()
            if index:
                # Sitemap child locations are resolved against their own index.
                child = _publisher_url(site.host, response[0], reference)
                if child:
                    pending.add(child)
            else:
                add(response[0], reference)
    # A publisher may link to topic directories without listing individual subjects.
    # Inspect at most two same-host sections under the existing transport budget.
    if sections and not candidates and not site.halted:
        for directory in sorted(directories, key=lambda u: (-directories[u], u))[:2]:
            response = site.try_get(directory, {"text/html", "application/xhtml+xml"})
            if response:
                page = _page(site, response)
                if page and not re.search(r"\b(?:nofollow|none)\b", page.directives):
                    for reference, label in page.links:
                        add(response[0], reference, label)
            if candidates or site.halted:
                break
    return sorted(candidates, key=lambda url: (-candidates[url], url))[:MAX_CANDIDATES]


def _passages(site, response, publisher, terms):
    url, body, _, _ = response
    retrieved = datetime.now(timezone.utc).isoformat(timespec="seconds")
    page = _page(site, response)
    if page is None:
        return
    if re.search(r"\b(?:noindex|nosnippet|noarchive|none|max-snippet)\b", page.directives):
        site.reports[(site.host, "page-robots")] += 1
        return
    has_main = any(main for main, _, _ in page.paragraphs)
    edition = sha256(body).hexdigest()
    title = page.title or page.first_heading or url
    context = _terms(title + " " + unquote(urlsplit(url).path))
    for main, locator, passage in page.paragraphs:
        if has_main and not main:
            continue
        excerpt = passage[:MAX_PASSAGE_CHARS].rstrip()
        score = len(terms & _terms(excerpt))
        if score:
            identifier = sha256((url + "\n" + passage).encode("utf-8")).hexdigest()
            yield (score, len(terms & context)), {
                "id": identifier, "url": url, "title": title,
                "publisher": publisher, "edition": edition, "retrieved": retrieved,
                "locator": locator, "text": excerpt,
            }


def _rank(item):
    score, evidence = item
    return -score[0], -score[1], evidence["url"], evidence["id"]


def discover_with_diagnostics(topic: str, domain: str, limit: int = 3, *, allowed=None) -> tuple[list[dict], list[dict]]:
    """Return passages and host-level reason counts, without logging any text."""
    if not isinstance(domain, str) or domain not in PUBLISHERS:
        raise ValueError("Expected domain tower or music.")
    if not isinstance(topic, str) or not topic.strip() or len(topic) > 256:
        raise ValueError("Expected a nonempty topic of at most 256 characters.")
    if type(limit) is not int or not 0 <= limit <= MAX_RESULTS:
        raise ValueError(f"Expected an integer limit between 0 and {MAX_RESULTS}.")
    terms = _terms(topic)
    if not limit:
        return [], []
    if not terms:
        return [], [{"host": None, "reason": "no-topic-terms", "count": 1}]

    reports = Counter()
    found = {}
    remaining = 3
    publishers = [(host, label) for host, label in PUBLISHERS[domain] if allowed is None or host in allowed]
    for pos, (host, publisher) in enumerate(publishers):
        allowance = remaining - (len(publishers) - pos - 1)
        site = _Site(host, reports)
        robots = site.try_get(site.root + "robots.txt", {"text/plain"}, robots=True)
        if robots is None:
            reports[(host, "robots-unavailable")] += 1
            continue
        try:
            site.robots = _Robots(robots[1])
        except _Refusal as error:
            reports[(host, str(error))] += 1
            continue
        candidates = _hints(site, terms)
        if not candidates:
            reports[(host, "no-index-match")] += 1
        checked = set()
        matched = False
        for url in candidates:
            if allowance <= 0:
                break
            if url in checked:
                continue
            allowance -= 1
            remaining -= 1
            response = site.try_get(url, {"text/html"})
            if response is None or response[0] in checked or response[0] in {site.root, site.home}:
                continue
            checked.update((url, response[0]))
            for score, evidence in _passages(site, response, publisher, terms):
                matched = True
                found.setdefault(evidence["id"], (score, evidence))
                if len(found) > limit:
                    worst = max(found.values(), key=_rank)
                    del found[worst[1]["id"]]
        if candidates and not matched:
            reports[(host, "no-passage-match")] += 1

    return [record for _, record in sorted(found.values(), key=_rank)], [
        {"host": host, "reason": reason, "count": count}
        for (host, reason), count in sorted(reports.items())
    ]


def discover(topic: str, domain: str, limit: int = 3) -> list[dict]:
    """Return up to limit candidate passages, or an empty list on abstention."""
    return discover_with_diagnostics(topic, domain, limit)[0]

"""Offline HTTP pacing checks. Run with python3 -B app/tests/v1-pacing.py."""

from collections import Counter
import fcntl
from hashlib import sha256
from io import BytesIO
import multiprocessing
from pathlib import Path
import socket
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import discovery
import v1_pacing as pacing


HOST = "publisher.example"
ROBOTS = {"text/plain"}
HTML = {"text/html"}


def robots_body(delay):
    return f"User-agent: *\nCrawl-delay: {delay}\nDisallow: /private\n".encode()


class Response(BytesIO):
    def __init__(self, status, headers, body):
        super().__init__(body)
        self.status = status
        self.headers = {"Content-Length": str(len(body)), **headers}

    def getheader(self, name, default=None):
        return self.headers.get(name, default)


def robot_reply(body, status=200):
    return status, {"Content-Type": "text/plain"}, body


def redirect(target):
    return 302, {"Location": target}, b""


PAGE = 200, {"Content-Type": "text/html"}, b"<p>Fixture</p>"


def simulated_https(routes, now, calls, *, latency=lambda: None, closed=None):
    class Connection:
        def __init__(self, host, timeout):
            self.host = host
            self.timeout = timeout

        def request(self, method, path, headers):
            self.path = path
            calls.append((now(), self.host, method, path, self.timeout, headers))
            self.reply = routes[path]
            if isinstance(self.reply, Exception):
                raise self.reply

        def getresponse(self):
            latency()
            return Response(*self.reply)

        def close(self):
            if closed is not None:
                closed.append(now())

    return Connection


def load_robots(site):
    rules = site.try_get(site.root + "robots.txt", ROBOTS, robots=True)
    if rules is not None:
        site.robots = discovery._Robots(rules[1], research=site.research)
    return rules


def concurrent_reader(app, starting, outcomes):
    calls, closed = [], []
    routes = {"/robots.txt": robot_reply(robots_body(1)), "/article": PAGE}
    connection = simulated_https(routes, monotonic, calls, latency=lambda: sleep(0.08), closed=closed)
    with patch.object(pacing, "APP", Path(app)), patch.object(discovery, "HTTPSConnection", connection):
        starting.wait()
        site = discovery._Site(HOST, Counter(), research=True)
        loaded = load_robots(site) is not None
        read = site.try_get(site.root + "article", HTML) is not None
        intervals = [(call[0], end, call[3]) for call, end in zip(calls, closed)]
        outcomes.put((loaded, read, intervals, dict(site.reports)))


class RobotsTests(unittest.TestCase):
    def test_selected_groups_keep_the_longest_delay_and_path_rules(self):
        body = b"""User-agent: *
Request-rate: unsupported
Disallow: /
User-agent: OmniscendaDiscovery
Crawl-delay: 1
Disallow: /private/*
Allow: /private/public$
User-agent: OmniscendaDiscovery
Crawl-delay: 010 # seconds
"""
        research = discovery._Robots(body, research=True)
        self.assertEqual(research.crawl_delay, 10)
        self.assertTrue(research.allows("/private/public"))
        self.assertFalse(research.allows("/private/public/more"))
        self.assertEqual(discovery._Robots(b"User-agent: *\nDisallow: /private\n", research=True).crawl_delay, 0)
        self.assertEqual(discovery._Robots(robots_body(1), research=True).crawl_delay, 1)
        with self.assertRaisesRegex(discovery._Refusal, "^robots-rate-directive$"):
            discovery._Robots(robots_body(1))

    def test_unsupported_directives_and_values_are_refused(self):
        for value in ("", "1.0", "-1", "+1", "1e0", "١", "1 0"):
            with self.subTest(value=value), self.assertRaisesRegex(discovery._Refusal, "^robots-crawl-delay-format$"):
                discovery._Robots(robots_body(value), research=True)
        for value in (0, 11, "9" * 5000):
            with self.subTest(value_length=len(str(value))), \
                    self.assertRaisesRegex(discovery._Refusal, "^robots-crawl-delay-range$"):
                discovery._Robots(robots_body(value), research=True)
        for directive in (b"Request-rate: 1/5", b"Request-rate:", b"Visit-time: 0100-0200"):
            with self.subTest(directive=directive), self.assertRaisesRegex(discovery._Refusal, "^robots-rate-directive$"):
                discovery._Robots(robots_body(1) + directive, research=True)


class PacingTests(unittest.TestCase):
    def setUp(self):
        self.app = Path(self.enterContext(TemporaryDirectory(prefix="v1-pacing-")))
        self.now = 100.0
        self.calls = []
        self.routes = {"/robots.txt": robot_reply(robots_body(2)), "/article": PAGE}
        self.enterContext(patch.object(pacing, "APP", self.app))
        self.enterContext(patch.object(pacing, "_boot_id", return_value=b"a" * 16))
        self.enterContext(patch.object(pacing, "monotonic", lambda: self.now))
        self.enterContext(patch.object(pacing, "sleep", self.advance))
        self.enterContext(patch.object(discovery, "monotonic", lambda: self.now))
        self.enterContext(patch.object(discovery, "HTTPSConnection", simulated_https(
            self.routes, lambda: self.now, self.calls, latency=lambda: self.advance(0.25),
        )))

    def advance(self, seconds):
        self.now += seconds

    def site(self, host=HOST, *, research=True):
        return discovery._Site(host, Counter(), research=research)

    def starts(self):
        return [(call[0], call[3]) for call in self.calls]

    def state(self):
        key = sha256(HOST.encode()).hexdigest()
        return self.app / "var" / "cache" / "research-pacing" / key

    def test_first_crawl_redirect_and_later_robots_share_the_delay(self):
        self.routes["/article"] = redirect("/edition")
        self.routes["/edition"] = PAGE
        first = self.site()
        self.assertIsNotNone(load_robots(first))
        response = first.get(first.root + "article", HTML)
        self.assertEqual(response, (first.root + "edition", PAGE[2], None, ""))
        self.assertIsNotNone(load_robots(self.site()))
        self.assertEqual(self.starts(), [(100, "/robots.txt"), (102.25, "/article"),
                                         (104.5, "/edition"), (106.75, "/robots.txt")])
        self.assertEqual(first.attempts, 3)
        self.assertEqual(first.remaining["discovery"], discovery.MAX_BYTES_PER_HOST
                         - len(robots_body(2)) - len(PAGE[2]))
        _, host, method, path, timeout, headers = self.calls[1]
        self.assertEqual((host, method, path, timeout), (HOST, "GET", "/article", discovery.TIMEOUT))
        self.assertEqual(headers, {"User-Agent": discovery.AGENT, "Accept-Encoding": "identity",
                                   "Accept": "text/html", "Connection": "close"})
        self.assertEqual(self.state().stat().st_mode & 0o777, 0o600)
        self.assertNotIn(b"article", self.state().read_bytes())
        other = self.site("other.example")
        self.assertIsNotNone(load_robots(other))
        self.assertEqual(self.calls[-1][:2], (107, "other.example"))

    def test_unknown_robots_redirect_uses_the_ceiling_on_first_crawl(self):
        self.routes["/robots.txt"] = redirect("/rules.txt")
        self.routes["/rules.txt"] = robot_reply(robots_body(1))
        crawler = self.site()
        self.assertEqual(load_robots(crawler)[0], crawler.root + "rules.txt")
        self.assertIsNotNone(crawler.try_get(crawler.root + "article", HTML))
        self.assertEqual(self.starts(), [(100, "/robots.txt"), (110.25, "/rules.txt"), (111.5, "/article")])
        self.assertEqual(self.calls[-1][4], 3.5)

    def test_new_shared_delay_applies_to_a_reader_with_older_rules(self):
        first = self.site()
        load_robots(first)
        self.routes["/robots.txt"] = robot_reply(robots_body(4))
        self.assertIsNotNone(load_robots(self.site()))
        self.assertEqual(first.robots.crawl_delay, 2)
        self.assertIsNotNone(first.try_get(first.root + "article", HTML))
        self.assertEqual(self.starts(), [(100, "/robots.txt"), (102.25, "/robots.txt"), (106.5, "/article")])

    def test_pacing_deadline_refuses_before_charging_another_request(self):
        self.routes["/robots.txt"] = robot_reply(robots_body(10))
        crawler = self.site()
        load_robots(crawler)
        self.assertIsNotNone(crawler.try_get(crawler.root + "article", HTML))
        before = crawler.remaining.copy()
        self.assertIsNone(crawler.try_get(crawler.root + "article", HTML))
        self.assertEqual(self.starts(), [(100, "/robots.txt"), (110.25, "/article")])
        self.assertEqual(crawler.reports, {(HOST, "pacing-time-budget"): 1})
        self.assertEqual(crawler.attempts, 2)
        self.assertEqual(crawler.remaining, before)
        self.assertEqual(self.now, 110.5)

    def test_pacing_detects_lock_timeout_and_sleep_overshoot(self):
        crawler = self.site()
        load_robots(crawler)
        with self.state().open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            contending = self.site()
            contending.deadline = self.now + 0.125
            self.assertIsNone(load_robots(contending))
            self.assertEqual(contending.reports, {(HOST, "pacing-time-budget"): 1})
            self.assertEqual(contending.attempts, 0)
        with patch.object(pacing, "sleep", lambda seconds: self.advance(seconds + 15)):
            self.assertIsNone(crawler.try_get(crawler.root + "article", HTML))
        self.assertEqual(crawler.reports, {(HOST, "pacing-time-budget"): 1})
        self.assertEqual(self.starts(), [(100, "/robots.txt")])

    def test_late_headers_do_not_return_a_result_or_follow_a_redirect(self):
        self.routes["/robots.txt"] = redirect("/rules.txt")
        crawler = self.site()
        crawler.deadline = self.now + 0.25
        self.assertIsNone(load_robots(crawler))
        self.assertEqual(crawler.reports, {(HOST, "time-budget"): 1})
        self.assertEqual(self.starts(), [(100, "/robots.txt")])

    def test_request_and_byte_limits_still_refuse_before_pacing(self):
        crawler = self.site()
        load_robots(crawler)
        crawler.remaining["discovery"] = 0
        self.assertIsNone(crawler.try_get(crawler.root + "article", HTML))
        crawler.attempts = discovery.MAX_REQUESTS_PER_HOST
        self.assertIsNone(crawler.try_get(crawler.root + "article", HTML))
        self.assertEqual(crawler.reports, {(HOST, "byte-budget"): 1, (HOST, "request-budget"): 1})
        self.assertEqual(self.starts(), [(100, "/robots.txt")])

    def test_default_reader_neither_creates_nor_uses_shared_pacing_state(self):
        public = self.site(research=False)
        with self.assertRaisesRegex(discovery._Refusal, "^robots-rate-directive$"):
            load_robots(public)
        self.assertFalse(self.state().parent.exists())
        research = self.site()
        load_robots(research)
        self.routes["/robots.txt"] = robot_reply(b"", 404)
        self.assertIsNotNone(load_robots(public))
        self.assertIsNotNone(public.try_get(public.root + "article", HTML))
        self.assertEqual(self.starts(), [(100, "/robots.txt"), (100.25, "/robots.txt"),
                                         (100.5, "/robots.txt"), (100.75, "/article")])

    def test_missing_robots_resolves_unknown_delay_to_zero(self):
        self.routes["/robots.txt"] = robot_reply(b"", 410)
        first = self.site()
        self.assertIsNotNone(load_robots(first))
        self.assertIsNotNone(first.try_get(first.root + "article", HTML))
        self.assertEqual(self.starts(), [(100, "/robots.txt"), (100.25, "/article")])

    def test_robots_refusals_and_dns_keep_distinct_diagnostics(self):
        first = self.site()
        load_robots(first)
        self.assertIsNone(first.try_get(first.root + "private", HTML))
        self.assertEqual(first.reports, {(HOST, "robots-disallow"): 1})
        self.routes["/robots.txt"] = socket.gaierror("Synthetic DNS failure")
        refused = self.site()
        self.assertIsNone(load_robots(refused))
        self.assertEqual(refused.reports, {(HOST, "transport-dns"): 1})
        self.routes["/robots.txt"] = robot_reply(robots_body(11))
        unsupported = self.site()
        self.assertIsNone(load_robots(unsupported))
        self.assertEqual(unsupported.reports, {(HOST, "robots-crawl-delay-range"): 1})
        self.assertIsNone(first.try_get(first.root + "article", HTML))
        self.assertEqual(first.reports[(HOST, "pacing-robots-policy-refused")], 1)
        self.assertEqual(self.starts(), [(100, "/robots.txt"), (102.25, "/robots.txt"),
                                         (104.25, "/robots.txt")])

    def test_redirect_scope_and_redirect_budget_are_preserved(self):
        first = self.site()
        load_robots(first)
        self.routes["/article"] = redirect("https://other.example/edition")
        self.assertIsNone(first.try_get(first.root + "article", HTML))
        self.assertEqual(first.reports, {(HOST, "redirect-scope"): 1})
        self.assertEqual(first.moved, "https://other.example/edition")  # Told to the caller, never followed here.
        self.routes["/article"] = redirect("/article")
        self.assertIsNone(first.try_get(first.root + "article", HTML))
        self.assertEqual(first.reports[(HOST, "redirect-budget")], 1)
        self.assertEqual(first.attempts, 2 + discovery.MAX_REDIRECTS + 1)
        self.assertTrue(all(call[1] == HOST for call in self.calls))

    def test_cache_refuses_corruption_and_symbolic_links(self):
        load_robots(self.site())
        self.state().write_bytes(b"corrupt")
        invalid = self.site()
        self.assertIsNone(load_robots(invalid))
        self.assertEqual(invalid.reports, {(HOST, "pacing-cache-state"): 1})
        target = self.app / "unrelated"
        target.write_bytes(b"private fixture")
        self.state().unlink()
        self.state().symlink_to(target)
        self.assertIsNone(load_robots(invalid))
        self.assertEqual(invalid.reports[(HOST, "pacing-cache-unavailable")], 1)
        self.assertEqual(target.read_bytes(), b"private fixture")
        self.assertEqual(self.starts(), [(100, "/robots.txt")])

    def test_interrupted_write_and_old_boot_each_get_a_new_cooldown(self):
        first = self.site()
        load_robots(first)
        self.state().write_bytes(pacing.IN_FLIGHT + b"partial record")
        self.assertIsNone(first.try_get(first.root + "article", HTML))
        self.assertEqual(first.reports, {(HOST, "pacing-robots-policy-unknown"): 1})
        short = self.site()
        short.deadline = self.now + 3
        self.assertIsNone(load_robots(short))
        self.assertEqual(short.reports, {(HOST, "pacing-time-budget"): 1})
        self.advance(10)
        self.assertIsNotNone(load_robots(self.site()))
        self.assertEqual(self.starts(), [(100, "/robots.txt"), (110.25, "/robots.txt")])
        self.now = 1.0
        with patch.object(pacing, "_boot_id", return_value=b"b" * 16):
            self.assertIsNotNone(load_robots(self.site()))
        self.assertEqual(self.starts()[-1], (11, "/robots.txt"))


class ProcessTests(unittest.TestCase):
    def test_two_readers_start_together_and_share_robots_and_page_spacing(self):
        app = self.enterContext(TemporaryDirectory(prefix="v1-pacing-processes-"))
        context = multiprocessing.get_context("spawn")
        starting = context.Barrier(2, timeout=5)
        outcomes = context.Queue()
        readers = [context.Process(target=concurrent_reader, args=(app, starting, outcomes)) for _ in range(2)]
        for reader in readers:
            reader.start()
            self.addCleanup(reader.close)
            self.addCleanup(reader.join, 2)
            self.addCleanup(lambda worker=reader: worker.terminate() if worker.is_alive() else None)
        exchanges = []
        for _ in readers:
            loaded, read, intervals, diagnostics = outcomes.get(timeout=12)
            self.assertEqual(diagnostics, {})
            self.assertTrue(loaded and read)
            exchanges.extend(intervals)
        for reader in readers:
            reader.join(2)
            self.assertEqual(reader.exitcode, 0)
        outcomes.close()
        self.assertCountEqual([path for _, _, path in exchanges], ["/robots.txt", "/article"] * 2)
        exchanges.sort()
        for previous, following in zip(exchanges, exchanges[1:]):
            self.assertGreaterEqual(following[0] - previous[1], 1)


if __name__ == "__main__":
    unittest.main()

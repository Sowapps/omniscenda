"""Check the wiki's visitor rendering contract with in-memory projections."""

from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.parse import parse_qs, urlencode, urlsplit

APP = Path(__file__).resolve().parents[1]
RENDER = r"""
spl_autoload_register(static function (string $class) use ($argv): void {
    if (str_starts_with($class, 'App\\PrivateV1\\')) {
        require dirname($argv[1]) . '/' . substr($class, strlen('App\\PrivateV1\\')) . '.php';
    }
});
$args = json_decode(stream_get_contents(STDIN), true, 512, JSON_THROW_ON_ERROR);
echo App\PrivateV1\WikiHtml::render(...$args);
"""

SERVE = r"""
// Supply HTTP value objects and in-memory state while using production routing and projection.
namespace Symfony\Component\HttpFoundation {
    class Request {
        public object $cookies;
        public object $headers;
        public function __construct(public object $query, public object $server) {
            $this->cookies = $this->headers = new class {
                public function has(string $key): bool { return false; }
                public function get(string $key): ?string { return null; }
            };
        }
    }
    class Response {
        public function __construct(public string $content, public int $status = 200, public array $headers = []) {}
    }
    class JsonResponse extends Response {
        public function __construct(array $data, int $status = 200) {
            parent::__construct(json_encode($data, JSON_THROW_ON_ERROR), $status);
        }
    }
}
namespace App\PrivateV1 {
    class PageEdition {
        public static array $library;
        public static ?array $state = null;
        public static function read(string $home, string $lang, bool $export, callable $build): array {
            if (isset(self::$state['simulateOutage'])) {
                ini_set('error_log', '/dev/null');
                throw new \RuntimeException('Test outage');
            }
            if (self::$state !== null) {
                return $build(self::$state);
            }
            return $lang === 'en-gb' && !$export ? self::$library : ['edition' => 'other-edition'];
        }
    }
}
namespace {
    spl_autoload_register(static function (string $class) use ($argv): void {
        $prefix = 'App\\PrivateV1\\';
        if (str_starts_with($class, $prefix)) {
            require $argv[1] . '/' . substr($class, strlen($prefix)) . '.php';
        }
    });
    $args = json_decode(stream_get_contents(STDIN), true, 512, JSON_THROW_ON_ERROR);
    if (isset($args['state'])) {
        App\PrivateV1\PageEdition::$state = $args['state'];
        putenv('OS_READER_MODE=' . $args['mode']);
        putenv('OS_PAGE_MODE=pages');
        $home = $args['home'] ?? '';
        if ($home !== '') {
            (new App\PrivateV1\Store($home . '/data'))->transaction(
                static function (array &$state) use ($args): array {
                    $state = $args['state'];
                    return [];
                }
            );
        }
        $responses = [];
        foreach ($args['targets'] as $target) {
            $path = parse_url($target, PHP_URL_PATH);
            $rawQuery = parse_url($target, PHP_URL_QUERY) ?? '';
            $query = new class ($rawQuery) {
                public function __construct(private string $raw) {}
                public function all(): array { parse_str($this->raw, $params); return $params; }
                public function get(string $key): string { return $this->raw; }
            };
            $request = new Symfony\Component\HttpFoundation\Request($query, $query);
            $response = ($args['direct'] ?? false)
                ? App\PrivateV1\PageHttp::serve($request, $path, $home)
                : App\PrivateV1\Visitor::serve($request, $path, $home);
            $responses[] = [$response->status, $response->content, $response->headers];
        }
        echo json_encode($responses, JSON_THROW_ON_ERROR);
        return;
    }
    [$path, App\PrivateV1\PageEdition::$library] = $args;
    $query = new class { public function all(): array { return ['lang' => 'en-gb']; } };
    $server = new class { public function get(string $key): string { return 'lang=en-gb'; } };
    $request = new Symfony\Component\HttpFoundation\Request($query, $server);
    $response = App\PrivateV1\PageHttp::serve($request, $path, '');
    echo json_encode([$response->status, $response->content], JSON_THROW_ON_ERROR);
}
"""

SOURCE_INDEX = r"""
spl_autoload_register(static function (string $class) use ($argv): void {
    if (str_starts_with($class, 'App\\')) {
        require $argv[1] . '/' . str_replace('\\', '/', substr($class, 4)) . '.php';
    }
});
[$article, $lang] = json_decode(stream_get_contents(STDIN), true, 512, JSON_THROW_ON_ERROR);
echo json_encode(App\PrivateV1\ReadingSource::index(['catalog' => [$article['id'] => $article]], $lang),
    JSON_THROW_ON_ERROR);
"""

QUERY = 'Écho & "mix"'
PARENT_ANCHOR = "section-parent"
ARTICLE_ANCHOR = "notes-écho"


class Markup(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.elements = []
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))

    def tags(self, tag, **attrs):
        return [
            actual for name, actual in self.elements
            if name == tag and all(key in actual and actual[key] == value for key, value in attrs.items())
        ]

    def links(self):
        return [attrs["href"] for attrs in self.tags("a") if "href" in attrs]


class GuideLinks(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.details = []
        self.links = []
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "details":
            self.details.append("query-guide" in attrs.get("class", "").split())
        if tag == "a" and any(self.details):
            self.links.append(attrs["href"])

    def handle_endtag(self, tag):
        if tag == "details":
            self.details.pop()


def suggestion_state(variant):
    policy = {"read": True, "reference": True, "quote": False, "export": False,
              "revoked": False, "attribution": "Synthetic test data"}

    def subject(identifier, kind, label, value, *, allowed=True, held=False):
        measurement = {"id": "s2", "title": "Synthetic measurement",
                       "url": f"https://example.invalid/measurement/{identifier}",
                       "locator": "Table 2", "policy": policy}
        if held:
            measurement.update(researchCase="synthetic-addition", held=True)
        return {
            "id": identifier, "slug": identifier, "title": identifier.replace("-", " ").title(),
            "kind": "subject", "type": kind, "lang": "fr", "revision": 1,
            "published": True, "allowed": allowed, "lead": "Synthetic reader fixture.",
            "leadRefs": ["s1"], "sections": [], "relations": [], "policy": policy,
            "sources": [{"id": "s1", "title": "Synthetic public reference",
                         "url": "https://example.invalid/fixture", "locator": "Table 1", "policy": policy},
                        measurement],
            "facts": [{"label": label, "value": value, "status": "documented", "reason": "", "refs": ["s2"]}],
        }

    if variant == "empty":
        rows = []
    elif variant == "single":
        rows = [subject("peak-amber", "Montagne", "Altitude depuis 2001", "4 500 m")]
    elif variant == "paginated":
        rows = [subject(f"peak-{index:02d}", "Montagne", "Altitude depuis 2001", "4 500 m")
                for index in range(1, 22)]
    elif variant == "populated":
        rows = [
            subject("peak-amber", "Montagne", "Altitude depuis 2001", "4 500 m"),
            subject("peak-indigo", "Montagne", "Altitude depuis 2008", "4 800 m"),
            subject("peak-below", "Montagne", "Altitude depuis 2001", "1 000 m"),
            subject("bridge-amber", "Pont", "Longueur totale depuis 1970", "2 500 m"),
            subject("bridge-indigo", "Pont", "Longueur totale depuis 1975", "3 000 m"),
            subject("river-amber", "Fleuve", "Longueur totale depuis 2000", "1 200 km"),
            subject("river-indigo", "Fleuve", "Longueur totale depuis 2005", "1 400 km"),
            subject("tower-small", "Tour", "Hauteur", "80 m"),
            subject("lake-private", "Lac", "Profondeur maximale depuis 2000", "150 m", allowed=False),
            subject("lake-held", "Lac", "Profondeur maximale depuis 2000", "160 m", held=True),
        ]
    else:
        assert variant == "withdrawn", variant
        rows = [subject("peak-amber", "Montagne", "Altitude depuis 2001", "4 500 m", held=True),
                subject("peak-indigo", "Montagne", "Altitude depuis 2008", "4 800 m", allowed=False)]
    return {"catalog": {row["id"]: row for row in rows}}


def suggestion_routes(variant, targets, mode="public"):
    return json.loads(run_php(SERVE, APP / "src/PrivateV1", {
        "state": suggestion_state(variant), "targets": targets, "mode": mode,
    }))


def result_page_routes():
    for locale, counts, empty_label, bridge in (
        ("en-gb", ("20 results on this page", "1 result on this page"),
         "No results on this page.", "bridge > 1 m"),
        ("fr-ca", ("20 résultats sur cette page", "1 résultat sur cette page"),
         "Aucun résultat sur cette page.", "pont > 1 m"),
    ):
        lang = locale[:2]
        root = f"/{lang}/wiki/"

        def target(query):
            return root + "?" + urlencode({"lang": locale, "q": query})

        long_query = "unmatched".ljust(512, "x")
        first, empty, invalid = suggestion_routes("paginated", [
            target("peak"), target(long_query), target("monument > 300 invalid"),
        ])
        status, document, _ = first
        assert status == 200
        next_link, = Markup(document).tags("a", rel="next")
        continuation = urlsplit(next_link["href"])
        assert continuation.path == root
        params = parse_qs(continuation.query)
        assert params["q"] == ["peak"] and params["lang"] == [locale] and params["cursor"]
        second, = suggestion_routes("paginated", [next_link["href"]])

        hits = []
        for (status, document, _), count, expected in zip((first, second), counts, (20, 1)):
            assert status == 200
            markup = Markup(document)
            assert markup.tags("main", **{"class": "frame search-page", "tabindex": "-1"})
            assert markup.tags("h1", **{"aria-describedby": "search-summary"})
            assert '<bdi class="search-term">peak</bdi>' in document
            assert f'id="search-summary" class="search-summary">{count}</p>' in document
            assert markup.tags("input", name="lang", value=locale)
            assert len(markup.tags("a", rel="next")) == (1 if expected == 20 else 0)
            links = [link for link in markup.links() if urlsplit(link).path.startswith(root + "peak-")]
            assert len(links) == expected
            hits.extend(links)
        assert len(set(hits)) == 21

        assert empty[0] == 200 and empty_label in empty[1]
        assert f'<bdi class="search-term">{long_query}</bdi>' in empty[1]
        assert not Markup(empty[1]).tags("a", rel="next")
        assert not Markup(empty[1]).tags("ul", **{"class": "destinations"})
        assert invalid[0] == 400 and '<bdi>monument &gt; 300 invalid</bdi>' in invalid[1]
        assert Markup(invalid[1]).tags("input", name="q", **{"aria-describedby": "query-error", "aria-invalid": "true"})
        assert not Markup(invalid[1]).tags("p", id="search-summary")

        choice, = suggestion_routes("populated", [target(bridge)])
        assert choice[0] == 200 and Markup(choice[1]).tags("ul", **{"class": "query-choices"})
        assert not Markup(choice[1]).tags("p", id="search-summary")
        assert 'class="search-term"' not in choice[1]
    print("Bilingual result pages passed the 20/1 pagination, empty, invalid and clarification checks.")


def history_routes():
    state = suggestion_state("single")
    current = state["catalog"]["peak-amber"]
    current.update(revision=3, lead="Visible current text.")
    earlier = dict(current, revision=2, lead="Visible earlier text.")
    held_source = dict(current["sources"][0], locator="Withdrawn passage")
    held = dict(current, revision=1, lead="Withheld earlier text.", sources=[held_source])
    hidden = dict(current, id="hidden-peak", allowed=False, title="Private title")
    state["catalog"][hidden["id"]] = hidden
    state["catalogVersions"] = {"peak-amber": [held, earlier]}

    def visit(home, paths, mode="public"):
        return json.loads(run_php(SERVE, APP / "src/PrivateV1", {
            "state": state, "home": str(home), "targets": paths, "mode": mode,
        }))

    with tempfile.TemporaryDirectory() as directory:
        home = Path(directory)
        (home / "data").mkdir(mode=0o700)
        (home / "keys").mkdir(mode=0o700)
        api = "/api/reader/history/peak-amber"
        for lang, preview, invalid, missing, denied in (
            ("fr", "Aperçu de la version 2", "Paramètres incorrects.", "Page indisponible.", "Accès à l’historique refusé."),
            ("en", "Preview of version 2", "Invalid parameters.", "Page unavailable.", "History access denied."),
        ):
            history = f"/{lang}/history/peak-amber"
            unavailable = [history + "?to=1", f"/{lang}/history/hidden-peak", f"/{lang}/history/unknown"]
            visible, bad_query, *missing_pages = visit(home, [history + "?to=2", history + "?to=0", *unavailable])
            assert visible[0] == 200 and Markup(visible[1]).tags("html", lang=lang)
            assert preview in visible[1] and "Visible earlier text." in visible[1]
            assert 'aria-current="page">Version 2' in visible[1]
            assert "Visible current text." not in visible[1] and "Withheld earlier text." not in visible[1]
            assert bad_query[0] == 400 and f"<h1>{invalid}</h1>" in bad_query[1]
            assert all(page == missing_pages[0] for page in missing_pages)
            status, body, headers = missing_pages[0]
            assert status == 404 and f"<h1>{missing}</h1>" in body
            assert headers["Content-Type"].startswith("text/html") and headers["Content-Language"] == lang

            paths = [api + f"?lang={lang}&to={revision}" for revision in (2, 0, 1)]
            earlier_json, invalid_json, missing_json = visit(home, paths)
            assert [item[0] for item in (earlier_json, invalid_json, missing_json)] == [200, 400, 404]
            data = json.loads(earlier_json[1])
            assert data["current"] == 3 and data["to"] == 2 and data["revisions"] == [2, 3]
            assert data["article"]["lead"] == "Visible earlier text."
            assert json.loads(invalid_json[1]) == {"error": invalid}
            assert json.loads(missing_json[1]) == {"error": missing}

            denied_page, denied_hidden, denied_api = visit(home, [history + "?to=2", unavailable[1], api], "restricted")
            assert denied_page == denied_hidden
            status, body, headers = denied_page
            assert status == 403 and f"<h1>{denied}</h1>" in body
            assert headers["Content-Type"].startswith("text/html") and headers["Content-Language"] == lang
            assert Markup(body).tags("form", action=f"/{lang}/wiki/") and "/reader/wiki." not in body
            assert "peak-amber" not in body and "Private title" not in body
            assert denied_api[0] == 403 and json.loads(denied_api[1]) == {"error": "Reader unavailable."}
    print("Bilingual history routes passed for anonymous reads, historical revisions, and reader restrictions.")


def history_preview_routes():
    cases = (
        ("lac-tahoe", "Profondeur maximale", "501 m"),
        ("willis-tower", "Hauteur", "442 m"),
    )
    state = suggestion_state("single")
    current = state["catalog"]["peak-amber"]
    current["sources"][0]["id"] = "source-a1"
    current["sources"][1]["id"] = "ref-b2"
    current["leadRefs"] = ["source-a1"]
    measurement = dict(current["facts"][0], id="measure", refs=["ref-b2", "source-a1"],
                       value="4 500 m [documented · ref-cafe] & <repère> [documented]")
    qualified = dict(measurement, id="qualified", label="Autre altitude", status="estimated",
                     value="4 400 m", refs=["ref-b2"], reason="Fourchette [documented observation]")
    withheld = dict(measurement, id="withheld", label="Withheld measurement", value="9 999 m", held=True)
    lengthy = dict(measurement, id="lengthy", label="Long measurement", refs=["source-a1"], value="X" * 216)
    current.update(revision=2, facts=[measurement, qualified, lengthy, withheld], variants={
        "fact.measure.label": [{"lang": "en-gb", "text": "Elevation <survey>", "reviewed": True, "revision": 2}],
    })
    earlier = dict(current, revision=1, variants={}, facts=[
        dict(measurement, value="4 480 m"), dict(qualified, value="4 410 m"), dict(lengthy, value="Earlier"), withheld,
    ])
    state["catalogVersions"] = {"peak-amber": [earlier]}
    ids = []
    for slug, label, value in cases:
        entry = json.loads((APP / "catalogue/knowledges" / f"{slug}.json").read_text(encoding="utf-8"))
        row = entry["article"]
        identifier = row["id"]
        ids.append(identifier)
        state["catalog"][identifier] = row
        state["catalogVersions"][identifier] = entry["versions"]

    with tempfile.TemporaryDirectory() as directory:
        home = Path(directory)
        (home / "data").mkdir(mode=0o700)
        (home / "keys").mkdir(mode=0o700)
        for lang, locale, heading, before, after in (
            ("fr", "fr-ca", "Faits", "Avant", "Après"),
            ("en", "en-gb", "Facts", "Before", "After"),
        ):
            targets = [
                f"/{lang}/history/{identifier}?lang={locale}&to={revision}"
                for identifier in [*ids, "peak-amber"] for revision in (1, 2)
            ]
            targets += ["/api/reader/history/peak-amber?" + urlencode({"lang": locale, "from": 1, "to": 2})]
            responses = json.loads(run_php(SERVE, APP / "src/PrivateV1", {
                "state": state, "home": str(home), "targets": targets, "mode": "public",
            }))
            assert all(status == 200 for status, _, _ in responses), [r[0] for r in responses]
            pages = [body for _, body, _ in responses[:-1]]

            def facts(body):
                return body.split(f"<h3>{heading}</h3>", 1)[1].split("</ul>", 1)[0]

            for index, (_, label, value) in enumerate(cases):
                old_html, new_html = pages[2 * index:2 * index + 2]
                for body, selected, other in (
                    (old_html, value, f"environ {value}"), (new_html, f"environ {value}", value),
                ):
                    preview = facts(body)
                    assert f'<span lang="fr">{label}</span>' in preview
                    assert f'<span lang="fr">{selected}</span>' in preview
                    assert f'<span lang="fr">{other}</span>' not in preview
                assert f'<strong>{before}</strong> · {value}</p>' in new_html
                assert f'<strong>{after}</strong> · environ {value}</p>' in new_html
                assert f'<h3>{"Fait" if lang == "fr" else "Fact"} · <span lang="fr">{label}</span></h3>' in new_html
                assert "[documented · source-" not in new_html

            earlier_html, current_html = pages[-2:]
            preview = facts(current_html)
            assert '<span lang="fr">4 480 m</span>' in facts(earlier_html)
            assert "4 480 m" not in preview and "4 500 m" not in facts(earlier_html)
            label_lang, label = ("en-gb", "Elevation &lt;survey&gt;") if lang == "en" else ("fr", measurement["label"])
            assert f'<span lang="{label_lang}">{label}</span>' in preview
            literal = "4 500 m [documented · ref-cafe] &amp; &lt;repère&gt; [documented]"
            assert f'<span lang="fr">{literal}</span>' in preview
            after_label = f'<span lang="{label_lang}">{label}</span> · ' if lang == "en" else ""
            assert f"<strong>{after}</strong> · {after_label}{literal}</p>" in current_html
            status = "estimation" if lang == "fr" else "estimated"
            assert f"4 400 m [{status} · Fourchette [documented observation]]" in current_html
            assert "X" * 216 + "</p>" in current_html
            assert "ref-b2" not in current_html and "source-a1" not in current_html
            assert all("Withheld measurement" not in body and "9 999 m" not in body for body in pages)
            data = json.loads(responses[-1][1])
            assert data["comparisonOmitted"]
            fact, = [change for change in data["changes"] if change["field"] in (measurement["label"], "Elevation <survey>")]
            assert fact["after"] == measurement["value"] + " [documented · ref-b2, source-a1]"
            assert [item["id"] for item in data["article"]["facts"]] == ["measure", "qualified", "lengthy"]
    print("Bilingual history previews passed for Tahoe, Willis, projected facts and citation suffixes.")


def stale_cursor(locale, query):
    binding = sha256("\0".join([query, locale, "20"]).encode()).hexdigest()
    return "0" * 64 + "-" + binding + "-1"


def outage_responses(mode, targets):
    return json.loads(run_php(SERVE, APP / "src/PrivateV1", {
        "state": {"simulateOutage": True}, "mode": mode, "direct": True, "targets": targets,
    }))


def retry_controls(locale):
    lang = locale[:2]
    other = "fr" if lang == "en" else "en"
    query = 'Echo <"&>'
    url = f"/{lang}/wiki/?" + urlencode({"lang": locale, "q": query})
    stale = stale_cursor(locale, query)
    bad, changed, malformed = suggestion_routes("populated", [
        url + "&cursor=broken", url + "&cursor=" + stale, url + "&q[]=unsafe",
    ])
    assert malformed[0] == 400 and "unsafe" not in malformed[1]
    restart = "Relancez la recherche." if lang == "fr" else "Restart your search."
    bare, = suggestion_routes("populated", [f"/{lang}/wiki/?cursor=invalid"])
    assert bare[0] == 400 and Markup(bare[1]).tags("input", name="q", value="")
    for document in (bad[1], changed[1], bare[1]):
        assert f'</h1><p><a href="/{lang}/wiki/">{restart}</a></p>' in document
    api_bad, = suggestion_routes("populated", [reader_search_url(locale, query, cursor="bad")])
    message = "Paramètres incorrects." if lang == "fr" else "Invalid parameters."
    assert api_bad[0] == 400 and json.loads(api_bad[1]) == {"error": message}
    for route in [f"/{lang}/wiki/", "/api/reader/search"]:
        for name in ["q%00extra", "+q", "q=other&q"]:
            target = f"{route}?lang={locale}&{name}=should-not-echo"
            status, body, _ = suggestion_routes("populated", [target])[0]
            assert status == 400 and "should-not-echo" not in body
    alias = url.replace("/wiki/?", "/wiki?") + "&cursor=" + stale
    status, _, headers = suggestion_routes("populated", [alias])[0]
    assert status == 302 and parse_qs(urlsplit(headers["Location"]).query) == {
        "lang": [locale], "q": [query], "cursor": [stale],
    }
    assert suggestion_routes("populated", [headers["Location"]])[0][0] == 409
    outage, api = outage_responses("restricted", [url, reader_search_url(locale, query)])
    assert "/reader/wiki." not in outage[1] and api[0] == 503
    assert json.loads(api[1]) == {"error": (
        "Service indisponible. Réessayez dans un instant." if lang == "fr"
        else "Service unavailable. Try again shortly."
    )}
    for expected, (status, document, headers) in [(400, bad), (409, changed), (503, outage)]:
        assert status == expected, (locale, expected, status)
        markup = Markup(document)
        assert markup.tags("input", name="q", value=query)
        assert markup.tags("input", name="lang", value=locale)
        alternate, = markup.tags("a", hreflang=other)
        link = urlsplit(alternate["href"])
        assert link.path == f"/{other}/wiki/" and parse_qs(link.query) == {"q": [query]}
        assert "cursor" not in document and 'aria-invalid="true"' not in document


def suggestion_controls(locale, mountain, lake):
    retry_controls(locale)
    root = f"/{locale[:2]}/wiki/"
    home = root + "?" + urlencode({"lang": locale})
    search = reader_search_url(locale, mountain)
    redirect, denied = suggestion_routes("populated", [home, search], mode="restricted")
    assert redirect == [303, "", {"Location": f"/reader/versions?lang={locale[:2]}"}]
    assert denied[0] == 403 and "hits" not in json.loads(denied[1])

    queries = [mountain, mountain + " @ 2005-01-01", lake]
    responses = suggestion_routes("populated", [reader_search_url(locale, q) for q in queries])
    for (status, document, _), expected in zip(responses, [
        {"peak-amber", "peak-indigo"}, {"peak-amber"}, set(),
    ]):
        assert status == 200, document
        assert {hit["id"] for hit in json.loads(document)["hits"]} == expected, document

    target = reader_search_url(locale, mountain, limit=1)
    status, response, _ = suggestion_routes("populated", [target])[0]
    assert status == 200, response
    first = json.loads(response)
    assert first["next"]
    continuation = reader_search_url(locale, mountain, limit=1, cursor=first["next"])
    status, response, _ = suggestion_routes("populated", [continuation])[0]
    assert status == 200, response
    second = json.loads(response)
    assert second["next"] is None
    assert {hit["id"] for hit in first["hits"] + second["hits"]} == {"peak-amber", "peak-indigo"}
    assert suggestion_routes("withdrawn", [continuation])[0][0] == 409
    status, response, _ = suggestion_routes("withdrawn", [reader_search_url(locale, "Peak Amber")])[0]
    assert status == 200 and [hit["id"] for hit in json.loads(response)["hits"]] == ["peak-amber"]


def reader_search_url(locale, query, **params):
    return "/api/reader/search?" + urlencode(dict(lang=locale, q=query, **params))


def measurement_condition_routes():
    articles = {}
    # A later edition loses the condition until its paragraph is reviewed. Test the last reviewed one.
    reviewed = {"lac-superieur": 1, "lac-michigan": 3, "lac-huron": 2, "lac-erie": 1, "statue-de-la-liberte": 1,
                "gateway-arch": 1, "washington-monument": 2, "tour-eiffel": 2, "tour-cn": 1, "empire-state-building": 1}
    for path in (APP / "catalogue/knowledges").glob("*.json"):
        installed = json.loads(path.read_text(encoding="utf-8"))
        articles[path.stem] = max((row for row in [installed["article"], *installed["versions"]]
                                   if row["revision"] <= reviewed.get(path.stem, row["revision"])),
                                  key=lambda row: row["revision"])
    state = {"catalog": {row["id"]: row for row in articles.values()}}

    def routes(targets):
        responses = json.loads(run_php(SERVE, APP / "src/PrivateV1", {
            "state": state, "targets": targets, "mode": "public",
        }))
        assert all(status == 200 for status, _, _ in responses), [r[0] for r in responses]
        return [content for _, content, _ in responses]

    def targets(lang, query):
        return [reader_search_url(lang, query), f"/{lang}/wiki/?" + urlencode({"q": query})]

    lake_values = {"lac-superieur": "406", "lac-michigan": "282", "lac-huron": "229", "lac-erie": "64"}
    for lang, lake, tower, low_water, torch, architectural, antenna in (
        ("fr", "lac profondeur > 1 m", "tour hauteur > 1 m", "À basses eaux",
         "Du sol à la pointe de la torche", "Hauteur architecturale selon le CTBUH", "Antenne comprise"),
        ("en", "lake depth > 1 m", "tower height > 1 m", "At low water",
         "From ground level to the torch tip", "Architectural height under CTBUH criteria", "Including antenna"),
    ):
        lake_api, lake_html, monument_api, monument_html, tower_api, tower_html = routes([
            *targets(lang, lake), *targets(lang, "monument > 1 m"), *targets(lang, tower),
        ])
        hits = {hit["id"]: hit["measurement"] for hit in json.loads(lake_api)["hits"]}
        for slug, metres in lake_values.items():
            hit = hits[articles[slug]["id"]]
            assert hit["metres"] == metres and hit["validFrom"] is None and hit["language"] == "fr"
            conditions = hit["conditions"]
            assert conditions["waterLevelReference"] == "low_water" and "datePrecision" not in conditions
            assert conditions["contextEvidence"]["anchor"] == "introduction"
            assert conditions["contextEvidence"]["sources"] == [hit["sources"][0]["id"]]
        assert lake_html.count(low_water) == 4 and lake_html.count("#introduction") == 4

        monuments = json.loads(monument_api)
        assert not monuments["hits"]
        assert {entry["id"] for entry in monuments["comparisonExplanations"]["items"]} == {
            articles[slug]["id"] for slug in ("statue-de-la-liberte", "washington-monument", "gateway-arch")
        }
        exclusions = {entry["id"]: entry for entry in monuments["comparisonExplanations"]["items"]}
        statue, washington, gateway = (
            exclusions[articles[slug]["id"]] for slug in ("statue-de-la-liberte", "washington-monument", "gateway-arch")
        )
        for entry in (statue, washington, gateway):
            assert entry["code"] == "missing_date" and entry["evidence"][0]["validFrom"] is None
        statue_conditions = statue["evidence"][0]["conditions"]
        assert statue_conditions["heightConvention"] == "ground_to_torch_tip"
        assert statue_conditions["alternateHeight"]["heightConvention"] == "pedestal_to_torch_tip"
        assert statue_conditions["alternateHeight"]["metres"] == "46.05"
        washington_conditions = washington["evidence"][0]["conditions"]
        assert washington_conditions["qualifiers"] == ["approximate"]
        alternative = washington_conditions["alternateHeight"]
        assert alternative["heightConvention"] == "architectural_ctbuh" and alternative["metres"] == "169.046"
        assert alternative["surveyYears"] == ["2013", "2014"]
        assert alternative["sources"] != washington_conditions["contextEvidence"]["sources"]
        assert gateway["evidence"][0]["conditions"]["qualifiers"] == ["rounded"]
        assert torch in monument_html and architectural in monument_html

        towers = {hit["id"]: hit["measurement"] for hit in json.loads(tower_api)["hits"]}
        eiffel = towers[articles["tour-eiffel"]["id"]]
        assert eiffel["validFrom"] is None and eiffel["conditions"]["documentedFrom"] == "2022-03"
        assert eiffel["conditions"]["heightConvention"] == "including_antenna"
        assert eiffel["conditions"]["contextEvidence"]["sources"] == [
            articles["tour-eiffel"]["id"] + ":2:source-74a1b502c8873e4898607bf0"
        ]
        assert antenna in tower_html and "2022-03" in tower_html
        assert towers[articles["tour-cn"]["id"]]["conditions"]["heightConvention"] == "base_to_antenna_tip"
        building = "bâtiment hauteur > 1 m" if lang == "fr" else "building height > 1 m"
        [building_api] = routes([reader_search_url(lang, building)])
        empire = next(hit["measurement"] for hit in json.loads(building_api)["hits"]
                      if hit["id"] == articles["empire-state-building"]["id"])
        assert empire["conditions"]["heightConvention"] == "ground_to_antenna_tip"

        [dated_api] = routes([reader_search_url(lang, lake + " @ 2026-12-21")])
        dated = json.loads(dated_api)
        assert not dated["hits"]
        dated_lakes = {entry["id"]: entry for entry in dated["comparisonExplanations"]["items"]}
        for slug in lake_values:
            entry = dated_lakes[articles[slug]["id"]]
            assert entry["code"] == "missing_date"
            assert entry["evidence"][0]["conditions"]["waterLevelReference"] == "low_water"
        assert dated_lakes[articles["lac-yellowstone"]["id"]]["code"] == "attributed"

        river = "cours d’eau longueur > 1 m" if lang == "fr" else "river length > 1 m"
        tunnel = "tunnel longueur > 1 m" if lang == "fr" else "tunnel length > 1 m"
        for query, slugs, reason in [
            (river, ("mississippi-fleuve", "missouri-riviere", "rio-grande-fleuve"), "approximate"),
            (tunnel, ("tunnel-sous-la-manche",), "attributed"),
            (lake, ("lac-tahoe",), "approximate"),
            (building, ("willis-tower",), "approximate"),
        ]:
            [response] = routes([reader_search_url(lang, query)])
            result = json.loads(response)
            for slug in slugs:
                identifier = articles[slug]["id"]
                assert all(hit["id"] != identifier for hit in result["hits"])
                assert any(entry["id"] == identifier and entry["code"] == reason
                           for entry in result["comparisonExplanations"]["items"]), (slug, result)

    # A local prose correction must invalidate the condition independently of the direct fact.
    # An unchanged paragraph is insufficient without a reviewed revision and source.
    tower = articles["tour-eiffel"]
    for revision in (1, 3):
        tower["revision"] = revision
        [response] = routes([reader_search_url("fr", "tour hauteur > 1 m")])
        hit = next(h for h in json.loads(response)["hits"] if h["id"] == tower["id"])
        conditions = hit["measurement"].get("conditions", {})
        assert ("heightConvention" in conditions) == (revision == 1)
    tower["revision"] = 2
    superior = articles["lac-superieur"]
    superior["lead"] = superior["lead"].replace("À basses eaux, sa", "Sa")
    huron = articles["lac-huron"]
    huron["lead"] = "La phrase « " + huron["lead"] + " » est réfutée."
    erie = articles["lac-erie"]
    erie["lead"] += " Cette mesure reste à confirmer."
    washington = articles["washington-monument"]
    washington_passage = washington["sections"][1]
    washington_text = washington_passage["text"]
    washington_passage["text"] = washington_text.split(" Pour son relevé")[0]
    statue = articles["statue-de-la-liberte"]
    passage = statue["sections"][1]
    passage["text"] = "Le texte réfute l’affirmation suivante : « " + passage["text"] + " »"
    gateway = articles["gateway-arch"]
    gateway["facts"][0]["refs"] = gateway["sections"][1]["refs"][1:]
    lake_api, monument_api = routes([
        reader_search_url("fr", "lac profondeur > 1 m"), reader_search_url("fr", "monument > 1 m"),
    ])
    hits = {hit["id"]: hit["measurement"] for hit in json.loads(lake_api)["hits"]}
    for row, metres in [(superior, "406"), (huron, "229"), (erie, "64")]:
        record = hits[row["id"]]
        assert "conditions" not in record and record["metres"] == metres, record
    exclusions = {entry["id"]: entry for entry in json.loads(monument_api)["comparisonExplanations"]["items"]}
    for row in (washington, statue, gateway):
        entry = exclusions[row["id"]]
        assert entry["code"] == "missing_date"
        assert "conditions" not in entry["evidence"][0], entry
    # A passage with an independent, visible citation cannot supply the condition for this fact.
    michigan = articles["lac-michigan"]
    saved = michigan.copy()
    prior = json.loads((APP / "catalogue/knowledges/lac-michigan.json").read_text())["versions"]
    for row in [*prior, dict(saved, revision=saved["revision"] + 1),
                dict(saved, lead=saved["lead"] + " Rectification.")]:
        michigan.update(row)
        [lake_api] = routes([reader_search_url("fr", "lac profondeur > 1 m")])
        hit = next(h["measurement"] for h in json.loads(lake_api)["hits"] if h["id"] == michigan["id"])
        assert ("conditions" in hit) == (row in prior), hit
    michigan.update(saved)
    michigan["leadRefs"] = [ref for ref in michigan["leadRefs"] if ref not in michigan["facts"][0]["refs"]]
    # Restoring the full paragraph preserves its qualifier but requires the survey citation for the alternate.
    washington_passage["text"] = washington_text
    washington_passage["refs"].remove(alternative["sources"][0].rsplit(":", 1)[1])
    lake_api, monument_api = routes([
        reader_search_url("en", "lake depth > 1 m"), reader_search_url("en", "monument > 1 m"),
    ])
    record = next(hit["measurement"] for hit in json.loads(lake_api)["hits"] if hit["id"] == michigan["id"])
    assert "conditions" not in record and record["metres"] == "282"
    record = next(entry["evidence"][0] for entry in json.loads(monument_api)["comparisonExplanations"]["items"]
                  if entry["id"] == washington["id"])
    assert record["conditions"]["qualifiers"] == ["approximate"] and "alternateHeight" not in record["conditions"]
    print("Catalogue measurement conditions and reviewed exclusions passed in French and English.")


def suggestion_checks():
    cases = [
        ("en-gb", "mountains over 4 000 m", "lake depth > 100 m"),
        ("fr-ca", "montagnes de plus de 4 000 m", "lac profondeur > 100 m"),
    ]
    for locale, mountain, lake in cases:
        suggestion_controls(locale, mountain, lake)
    print("Bilingual suggestion fixtures passed the rights, date, and pagination controls.")
    for locale, mountain, _ in cases:
        root = f"/{locale[:2]}/wiki/"
        home = root + "?" + urlencode({"lang": locale})
        search = root + "?" + urlencode({"lang": locale, "q": mountain})
        invalid = root + "?" + urlencode({"lang": locale, "q": "monument > 300 invalid"})

        targets = [home, search, invalid]
        for variant in ("empty", "withdrawn", "single"):
            for target, (status, document, _) in zip(targets, suggestion_routes(variant, targets)):
                assert status == (400 if target == invalid else 200), (variant, target, status)
                links = GuideLinks(document).links
                assert not links, (variant, target, f"Expected zero suggestions; got {len(links)}")
                markup = Markup(document)
                assert markup.tags("form", role="search", action=root)
                if target == home:
                    sections = markup.tags("section", **{"class": "atlas-examples"})
                    assert len(sections) == (0 if variant == "empty" else 1), (locale, variant)
                    if variant == "withdrawn":
                        # The held measurement leaves Amber readable. Indigo is inaccessible.
                        assert markup.tags("a", href=f"{root}peak-amber?lang={locale}")
                        assert not markup.tags("a", href=f"{root}peak-indigo?lang={locale}")
        for target, (status, document, _) in zip(targets, suggestion_routes("populated", targets)):
            assert status == (400 if target == invalid else 200), (target, status)
            links = GuideLinks(document).links
            assert links, (locale, target, "No suggestions in the populated edition")
            assert len(links) == len(set(links)), target
            queries = []
            for link in links:
                url = urlsplit(link)
                params = parse_qs(url.query, keep_blank_values=True, strict_parsing=True)
                assert not (url.scheme or url.netloc or url.fragment) and url.path == root, link
                assert params.get("lang") == [locale] and set(params) == {"lang", "q"}, link
                query, = params["q"]
                assert query.strip(), link
                queries.append(query)

            api_links = [reader_search_url(locale, query, limit=1) for query in queries]
            results = suggestion_routes("populated", links + api_links)
            counts = []
            categories = set()
            for query, html_result, api_result in zip(queries, results[:len(links)], results[len(links):]):
                web_status, result, _ = html_result
                api_status, payload, _ = api_result
                assert web_status == api_status == 200, query
                assert 'class="query-choices"' not in result, query
                first = json.loads(payload)
                assert not first.get("choices") and len(first["hits"]) == 1, (query, first)
                destinations = result.split('<ul class="destinations">', 1)
                assert len(destinations) == 2, (locale, query)
                hit_links = Markup(destinations[1].split("</ul>", 1)[0]).links()
                hit_url = urlsplit(first["hits"][0]["url"])
                assert has_destination(hit_links, hit_url.path, query=query, fragment=hit_url.fragment), query
                assert "lake-private" not in result, query
                if "comparison" in first:
                    assert not any(urlsplit(link).path.endswith("/lake-held") for link in hit_links), query
                    categories.add(first["comparison"]["category"])
                counts.append(1 if first["next"] is None else 2)

            assert counts.count(1) == 1 and "tower" in categories, (categories, counts)
            multi = sum(count >= 2 for count in counts)
            assert 5 * multi >= 4 * len(counts), (locale, target, multi, len(counts))
            if target == home:
                assert len(categories) >= 2, (locale, categories)
                print(f"{locale}: {len(counts)} rendered suggestions with hits, {multi} with at least two.")


def render(page, urls, lang, query="", hits=None, **options):
    args = [page, urls, lang, query, hits or [], options]
    return run_php(RENDER, APP / "src/PrivateV1/WikiHtml.php", args)


def run_php(script, path, args):
    result = subprocess.run(
        ["php", "-d", "display_errors=stderr", "-r", script, str(path)],
        input=json.dumps(args), capture_output=True, check=True, text=True, encoding="utf-8", timeout=15,
    )
    assert not result.stderr, result.stderr
    return result.stdout


def technical_source_checks():
    page = article("en")
    technical = page["technical"]
    technical["id"] = "child:record"
    technical["sources"] = [
        {"id": source_id, "title": title, "url": "", "locator": "Table 1"}
        for source_id, title in [("s:1", "Technical-only source"), ("s2", "Unindexed source")]
    ]
    technical["facts"] = [{"label": "Synthetic fact", "value": 4, "refs": ["s:1", "s2"]}]
    page["sources"] = [
        {"id": "included:8:s%3A1", "title": "Included source", "url": "", "locator": "Section 1"}
    ]
    route = "/en/wiki/echo-mix"
    detail = "/en/sources/technical-source?lang=en-gb"
    included = "/en/sources/included-source?lang=en-gb"
    library = {
        "pages": {"child": page}, "registry": {"bySlug": {"echo-mix": "child"}},
        "urls": {"child": route + "?lang=en-gb"}, "edition": "read-edition",
        "sourceKeys": {
            "child%3Arecord:8:s%3A1": "technical-source",
            "child%3Arecord:7:s2": "stale-source",
            "included:8:s%3A1": "included-source",
        },
    }

    def show(path):
        status, html = json.loads(run_php(SERVE, APP / "src/PrivateV1", [path, library]))
        assert status == 200
        return Markup(html).links()

    wiki_links = show(route)
    assert detail not in wiki_links and wiki_links.count(included) == 1
    technical_links = show(route + "/technical")
    assert technical_links.count(detail) == 1, "The technical-only citation must link to its indexed detail."
    assert technical_links.count(included) == 1
    assert "/en/sources/stale-source?lang=en-gb" not in technical_links
    assert "#os-technical-sources-1" in technical_links and "#os-technical-sources-2" in technical_links

    del library["sourceKeys"]["child%3Arecord:8:s%3A1"]
    assert detail not in show(route + "/technical")


def urls_for(lang):
    return {
        "child": f"/{lang}/wiki/" + ("echo-mixage" if lang == "fr" else "echo-mix"),
        "other": f"/{lang}/wiki/echo-album",
        "parent": f"/{lang}/wiki/" + ("ensemble" if lang == "fr" else "collection"),
        "third": f"/{lang}/wiki/third",
        "fourth": f"/{lang}/wiki/fourth",
        "group-echo": f"/{lang}/wiki/echo",
        "help": f"/{lang}/help/reading",
        "external": "//example.invalid/wiki/article",
    }


def detail_checks():
    urls = {"child": "/fr/wiki/echo-mixage?lang=fr-ca"}
    history = {
        "id": "child", "title": "Echo", "current": 8, "to": 8, "from": None,
        "revisions": [8], "dates": {}, "impact": [], "impactIncomplete": False, "related": [],
        "article": {
            "lang": "en", "lead": "An English lead",
            "languages": {"title": {"lang": "fr-ca"}, "lead": {"lang": "en"}},
            "sections": [{"heading": "Notes", "headingLang": "fr", "text": "An English passage", "textLang": "en"}],
        },
    }
    markup = Markup(render(None, urls, "fr", kind="history", detail=history, contentLanguage="fr-ca"))
    assert markup.tags("h1", lang="fr-ca") and markup.tags("h3", lang="fr")
    assert len(markup.tags("p", lang="en")) == 2
    assert markup.tags("strong", **{"aria-current": "page"})
    earlier = dict(history, current=9, revisions=[8, 9], titleLang="en-gb")
    old = Markup(render(None, urls, "fr", kind="history", detail=earlier, contentLanguage="fr-ca"))
    assert old.tags("h1", lang="en-gb")
    assert old.tags("strong", **{"aria-current": "page"})
    assert "/fr/history/child?lang=fr-ca&to=9" in old.links()
    assert urls["child"] in markup.links()

    reference = {
        "id": "child", "title": "Echo", "locator": "Section 1", "facts": ["Documented fact"],
        "titleLanguage": {"lang": "fr-ca"}, "factsLanguage": {"lang": "en", "fallback": True},
    }
    source = {
        "title": "Synthetic source", "url": "https://example.invalid/synthetic", "attribution": "Synthetic credit",
        "edition": None, "uses": ["read", "reference", "unrecognized-use"],
        "references": [dict(reference, id="hidden", title="Hidden article"), reference],
    }
    rendered = render(None, urls, "fr", kind="sources", detail=source, contentLanguage="fr-ca")
    assert Markup(rendered).tags("h3", lang="fr-ca")
    assert Markup(rendered).tags("p", lang="en")
    assert "Usages autorisés" in rendered and "<li>Lire</li><li>Référencer</li>" in rendered
    assert "Langue d’origine · en" in rendered
    for excluded in ("Citer un extrait", "Exporter", "unrecognized-use", "Hidden article"):
        assert excluded not in rendered
    withheld = render(None, urls, "fr", kind="sources", detail=dict(source, uses=[]), contentLanguage="fr-ca")
    assert "Usages autorisés" not in withheld


def source_fact_language_checks():
    policy = {
        "read": True, "reference": True, "quote": False, "export": True, "revoked": False,
        "attribution": "Synthetic credit",
    }
    record = {
        "id": "child", "slug": "echo-mix", "title": "Écho", "lang": "fr", "revision": 8,
        "kind": "subject", "type": "Objet", "allowed": True, "published": True,
        "lead": "Notice synthétique.", "leadRefs": ["lead"], "policy": policy,
        "sections": [], "relations": [],
        "sources": [
            {"id": key, "title": title, "locator": "Section 1", "url": "", "policy": policy}
            for key, title in [("translated", "Translated source"), ("mixed", "Mixed source"), ("lead", "Lead source")]
        ],
        "facts": [
            {"id": "measure", "label": "Mesure", "value": 4, "status": "documented",
             "reason": "", "refs": ["translated", "mixed"]},
            {"id": "verified", "label": "Vérifié", "value": True, "status": "estimated",
             "reason": "", "refs": ["mixed"]},
            {"label": "Couleur", "value": "Bleu", "status": "documented", "reason": "", "refs": ["mixed"]},
            {"label": "Couleur", "value": "Bleu", "status": "documented", "reason": "", "refs": ["mixed"]},
        ],
        "variants": {
            "fact.measure.label": [{"lang": "en", "text": "Measurement <A>", "reviewed": True, "revision": 8}],
            "fact.verified.label": [{"lang": "en-gb", "text": "Verified", "reviewed": True, "revision": 8}],
        },
    }

    def sources(locale):
        index = json.loads(run_php(SOURCE_INDEX, APP / "src", [record, locale]))
        return {source["title"]: source for source in index.values()}

    plain_english = sources("en")["Translated source"]
    reference, = plain_english["references"]
    assert reference["factsLanguage"] == {"lang": "en", "fallback": False}
    assert reference["titleLanguage"] == {"lang": "fr", "fallback": True}
    assert "factLanguages" not in reference

    english = sources("en-gb")
    translated = english["Translated source"]
    reference, = translated["references"]
    assert reference["facts"] == ["Measurement <A> — 4"]
    assert reference["factsLanguage"] == {"lang": "en", "fallback": True}
    assert reference["citationId"] == "child:8:translated"
    assert translated["uses"] == ["read", "reference", "export"]
    mixed = english["Mixed source"]
    reference, = mixed["references"]
    assert reference["facts"] == ["Measurement <A> — 4", "Verified — Yes (Estimated)", "Couleur — Bleu"]
    assert reference["factsLanguage"] == {"lang": "fr", "fallback": True}
    assert reference["factLanguages"] == ["en", "en-gb", "fr"]
    reference, = english["Lead source"]["references"]
    assert reference["facts"] == []
    assert reference["factsLanguage"] == {"lang": "fr", "fallback": True}
    assert "factLanguages" not in reference

    urls = {"child": "/en/wiki/echo-mix?lang=en-gb"}
    for source in (translated, mixed):
        html = render(None, urls, "en", kind="sources", detail=source, contentLanguage="en-gb")
        assert '<p lang="en">Measurement &lt;A&gt; — 4</p>' in html
        assert Markup(html).links().count(urls["child"]) == 1
        if source is mixed:
            assert '<p lang="en-gb">Verified — Yes (Estimated)</p>' in html
            assert html.count('<p lang="fr">Couleur — Bleu</p>') == 1

    french = sources("fr")
    reference, = french["Mixed source"]["references"]
    assert reference["factsLanguage"] == {"lang": "fr", "fallback": False}
    assert "factLanguages" not in reference
    assert reference["facts"] == ["Mesure — 4", "Vérifié — Oui (Estimation)", "Couleur — Bleu"]
    assert french["Mixed source"]["id"] == mixed["id"]


EXAMPLES = [
    {"id": target, "title": title, "lang": "en"}
    for target, title in [
        ("hidden", "Outside the projection"),
        ("external", "Untrusted URL"),
        ("group-echo", "Disambiguation page"),
        ("help", "Reading guide"),
        ("parent", "Collection"),
        ("third", "Third article"),
        ("parent", "Repeated example"),
        ("fourth", "Fourth article"),
        ("child", "Article from the end of the candidate list"),
    ]
]
PARENTS = [
    {"id": "parent", "title": "Collection", "anchor": PARENT_ANCHOR, "lang": "en"},
    {"id": "hidden", "title": "Unlisted parent", "anchor": "internal"},
]


def article(lang):
    technical = {
        "id": "child", "slug": "echo-mix", "title": "Echo", "lang": "en",
        "type": "Studio mix", "revision": 8, "sources": [], "facts": [], "relations": [],
    }
    return {
        "title": "Echo", "lang": "en", "parents": PARENTS, "sources": [], "credits": [],
        "technical": technical,
        "body": [{"kind": "section", "key": ARTICLE_ANCHOR,
                  "heading": "Notes" if lang == "en" else "Notes du mixage", "lang": lang}],
    }


def scenarios():
    pages = {}
    for lang, other, exact in [("en", "fr", "Exact title"), ("fr", "en", "Titre exact")]:
        urls = urls_for(lang)
        other_urls = urls_for(other)
        root = f"/{lang}/wiki/"
        other_root = f"/{other}/wiki/"
        hits = [
            {"id": "child", "title": "Echo", "lang": "en", "type": "Studio mix", "type_lang": "en",
             "reason": exact, "anchor": ARTICLE_ANCHOR},
            {"id": "other", "title": "Echo", "lang": "en", "type": "Album",
             "reason": exact, "context": "Original release", "context_lang": "en"},
        ]
        pages[f"{lang}_home"] = render(None, urls, lang, home=EXAMPLES, alternate=other_root)
        unavailable = {"id": "external", "title": "Outside the projection", "reason": ""}
        pages[f"{lang}_search"] = render(
            None, urls, lang, QUERY, hits + [unavailable], home=EXAMPLES, alternate=other_root,
            searchParents={"child": PARENTS}, next=root + "?q=Echo&cursor=test",
        )
        pages[f"{lang}_technical"] = render(
            article(lang), urls, lang, QUERY, technical=True,
            alternate=other_urls["child"] + "/technical", view=urls["child"],
        )
        pages[f"{lang}_wiki"] = render(
            article(lang), urls, lang, QUERY, alternate=other_urls["child"], view=urls["child"] + "/technical",
        )
        chooser = {
            "title": "Echo", "lang": "en", "parents": [], "sources": [], "credits": [],
            "body": [{"kind": "list", "key": "meanings", "lang": lang, "heading": "Echo",
                      "items": [dict(row, target=row["id"]) for row in hits]}],
        }
        pages[f"{lang}_chooser"] = render(
            chooser, urls, lang, QUERY, chooser=True, alternate=other_urls["group-echo"],
        )
        parent = {
            "title": "Collection", "lang": "en", "parents": [], "sources": [], "credits": [],
            "body": [{"kind": "include_page", "key": PARENT_ANCHOR, "lang": lang,
                      "heading": "Echo", "target": "child"}],
        }
        pages[f"{lang}_parent"] = render(parent, urls, lang, QUERY, alternate=other_urls["parent"])
    return pages


def has_destination(urls, path, *, query=None, fragment=""):
    return any(
        urlsplit(url).path == path and (query is None or parse_qs(urlsplit(url).query).get("q") == [query])
        and urlsplit(url).fragment == fragment
        for url in urls
    )


def home_checks():
    for locale in ("en-gb", "fr-ca"):
        lang = locale[:2]
        root = f"/{lang}/wiki/"
        suffix = f"?lang={locale}"
        subjects = {
            "alpha": ("Alpha", "Book"),
            "beta": ("Beta", "BOOK"),
            "delta": ("Delta", " book "),
            "botany": ("A very long synthetic title " * 12, "Plant"),
            "harbour": ("Harbour & coast", "Place"),
        }
        rows = [
            {"id": target, "title": title, "lang": "en", "context": kind, "context_lang": "en", "anchor": "passage"}
            for target, (title, kind) in subjects.items()
        ]
        urls = {target: root + target + suffix for target in subjects}
        urls["botany"] = root + "%C3%A9tude" + suffix
        urls.update({
            "wrong-locale": root + "wrong",
            "escaped-path": root + "escaped%2Fdetail" + suffix,
            "osdemo-001": root + "demonstration" + suffix,
        })
        rejected = [
            {"id": target, "title": f"Excluded {target}", "context": "Unique type"}
            for target in ("wrong-locale", "escaped-path", "osdemo-001", "withdrawn")
        ]

        def show(candidates, paths=urls):
            return render(None, paths, lang, home=candidates, contentLanguage=locale)

        def exploration(html):
            section = html.split('<section class="atlas-examples"', 1)[1].split("</section>", 1)[0]
            return Markup(section)

        populated = show(rows + rejected)
        assert Markup(populated).tags("section", **{"class": "atlas-examples", "aria-labelledby": "atlas-explore"})
        examples = exploration(populated)
        assert examples.tags("h2", id="atlas-explore")
        links = examples.links()
        assert len(links) == 3 and urls["botany"] in links and urls["harbour"] in links
        assert len(set(links) & {urls[target] for target in ("alpha", "beta", "delta")}) == 1
        assert exploration(show(list(reversed(rows + rejected)))).links() == links
        assert all(not urlsplit(link).fragment for link in links)
        assert examples.tags("a", href=urls["harbour"], lang="en")
        assert examples.tags("p", **{"class": "context", "lang": "en"})
        assert "Harbour &amp; coast" in populated
        assert "Excluded " not in populated

        botany = rows[3]
        alias = dict(botany, id="botany-alias")
        sparse = show([botany, botany, alias] + rejected, dict(urls, **{"botany-alias": urls["botany"]}))
        assert exploration(sparse).links() == [urls["botany"]]
        withdrawn = dict(urls)
        del withdrawn["botany"]
        for empty in (show([], {}), show(rejected), show([botany] + rejected, withdrawn)):
            markup = Markup(empty)
            assert not markup.tags("section", **{"class": "atlas-examples"})
            assert not markup.tags("h2", id="atlas-explore")
            assert markup.tags("form", role="search", action=root)
            assert markup.tags("a", href=f"/requests/?lang={lang}")

        project = {"id": "omniscenda", "title": "Omniscenda"}
        project_path = root + "project"
        project_urls = dict(urls, omniscenda=project_path + suffix)
        with_project = show(rows + [project], project_urls)
        project_routes = [project_path, project_path + "/technical", f"/{lang}/history/omniscenda"]
        selected = exploration(with_project).links()
        assert len(selected) == 2 and all(route + suffix not in selected for route in project_routes)
        project_only = show([project] + rejected, project_urls)
        markup = Markup(project_only)
        assert not markup.tags("section", **{"class": "atlas-examples"})
        assert not markup.tags("h2", id="atlas-explore")
        assert markup.tags("form", role="search", action=root)
        assert markup.tags("a", href=f"/requests/?lang={lang}")
        for html in (with_project, project_only):
            assert Markup(html).tags("section", **{"class": "project", "aria-labelledby": "atlas-project"})
            panel = Markup(html.split('<section class="project"', 1)[1].split("</section>", 1)[0])
            assert panel.tags("h2", id="atlas-project")
            assert panel.tags("img", alt="")
            assert panel.links() == [route + suffix for route in project_routes]
        assert 'class="project-links"' not in show([project])


def reader_route_checks():
    external = "https://example.invalid/report?table=1&format=full#measurements"
    locator = external + " — Table 1, row 4 — exact value"
    explicit = "http://example.invalid/legacy-report"
    for lang, locale, related, relation, visit in [
        ("en", "en-gb", "Related subjects", "Related subject", "Open the source (external site)"),
        ("fr", "fr-ca", "Sujets liés", "Sujet lié", "Consulter la source (site externe)"),
    ]:
        detail = f"/{lang}/sources/current-source?lang={locale}"
        related_url = f"/{lang}/wiki/report%C3%A9?lang={locale}"
        other_lang = "en" if lang == "fr" else "fr"
        urls = {
            "other": related_url,
            "external": "https://example.invalid/article",
            "wrong-language": f"/{other_lang}/wiki/other",
            "technical": f"/{lang}/wiki/other/technical",
            "encoded-slash": f"/{lang}/wiki/other%2Ftechnical",
        }
        source = {
            "id": "child:8:s1", "title": 'Source & "report"', "url": "", "locator": locator,
            "internal": detail, "attribution": "Synthetic publisher",
        }
        page = article(lang)
        page["sources"] = [source]
        page["body"][0].update(text="Read [the related article](other).", refs=[source["id"], "missing"])
        technical = page["technical"]
        technical["sources"] = [{**source, "id": "s1"}]
        technical["facts"] = [{"label": "Synthetic fact", "value": 4, "refs": ["s1"]}]
        technical["relations"] = [
            {"target": "other", "kind": "related_to", "label": "Linked article"},
            *({"target": key, "kind": "related_to", "label": f"Excluded {key}"}
              for key in ("withdrawn", "external", "wrong-language", "technical", "encoded-slash")),
        ]

        def show(technical_view=False, paths=urls):
            return render(page, paths, lang, QUERY, technical=technical_view, contentLanguage=locale)

        for technical_view in (False, True):
            html = show(technical_view)
            markup = Markup(html)
            assert "Excluded " not in html and "related_to" not in html
            assert (f'<small class="context">{relation}</small>' in html) == technical_view
            assert sum(a.startswith(related_url + "&q=") for a in markup.links()) == 2
            assert markup.tags("a", href=detail)
            assert markup.tags("a", href=external, rel="noreferrer", **{"aria-label": f'{visit} — {source["title"]}'})
            assert "example.invalid — Table 1, row 4 — exact value" in html
            assert locator.replace("&", "&amp;") not in html and "Synthetic publisher" in html
            assert markup.tags("a", href="#os-sources-1")
            assert markup.tags("li", id="os-sources-1", tabindex="-1")
            assert "#os-sources-2" not in markup.links()
            if technical_view:
                assert markup.tags("a", href="#os-technical-sources-1")
                assert markup.links().count(detail) == 2
            else:
                assert f'<h2 id="os-related" tabindex="-1">{related}</h2>' in html
                assert markup.tags("a", href="#os-related")

        separator = "\u202f—\u2009"
        unicode_locator = external + separator + "Table 1, row 4 — exact value"
        for url in ("", external):
            source.update(url=url, locator=unicode_locator)
            html = show()
            assert "example.invalid" + separator + "Table 1, row 4 — exact value" in html
            assert unicode_locator.replace("&", "&amp;") not in html
            assert Markup(html).tags("a", href=external, rel="noreferrer")
        source["url"] = ""

        for candidate in (
            "http://example.invalid/report — Table",
            "//example.invalid/report — Table",
            "javascript:alert(1) — Table",
            "https://name:secret@example.invalid/report — Table",
            "https://name:secret@example.invalid/report\u202f—\u2009Table",
            "https:///report — Table",
            "https://example.invalid/bad path — Table",
            "https://example.invalid/report",
            "https://example.invalid/report — ",
            "Table in https://example.invalid/report — Row 4",
        ):
            source["locator"] = candidate
            markup = Markup(show())
            assert markup.tags("a", href=detail)
            assert not markup.tags("a", rel="noreferrer")

        source.update(url=explicit, locator=locator)
        assert Markup(show()).tags("a", href=explicit, rel="noreferrer")
        assert not Markup(show()).tags("a", href=external)
        source["locator"] = explicit + " — Table 1"
        html = show()
        assert '<span class="context">example.invalid — Table 1</span>' in html
        assert Markup(html).tags("a", href=explicit, rel="noreferrer")
        source["url"] = "https://example.invalid/bad path"
        assert not Markup(show()).tags("a", rel="noreferrer")
        source.update(url="", locator="Table 1")
        del source["internal"]
        assert 'class="source-actions"' not in show()

        # Simulate the next projection after withdrawal, with unresolved stale references.
        page["sources"] = []
        technical["sources"] = []
        paths = {key: url for key, url in urls.items() if key != "other"}
        for technical_view in (False, True):
            html = show(technical_view, paths)
            markup = Markup(html)
            assert "Linked article" not in html and "Excluded " not in html
            assert "Source &amp;" not in html
            assert not markup.tags("ul", **{"class": "related"})
            assert not markup.tags("a", rel="noreferrer")
            assert all(not url.startswith(("#os-related", "#os-sources", "#os-technical-sources", related_url, detail))
                       for url in markup.links())


def main():
    pages = scenarios()
    for lang, other, nav, subarticle_link in [
        ("en", "fr", "Back to the parent article", "Open the full subarticle"),
        ("fr", "en", "Retour à l’article parent", "Ouvrir le sous-article complet"),
    ]:
        urls = urls_for(lang)
        other_urls = urls_for(other)
        root = f"/{lang}/wiki/"
        for view in ("home", "search", "technical", "wiki", "chooser", "parent"):
            markup = Markup(pages[f"{lang}_{view}"])
            assert markup.tags("html", lang=lang)
            assert markup.tags("summary", **{"aria-label":"Espace membre" if lang == "fr" else "Member area"})
            for area in ["requests", "contribute", "inbox"]:
                assert markup.tags("a", href=f"/{area}/?lang={lang}")
            assert len(markup.tags("form", role="search", action=root)) == 1
            assert len(markup.tags("input", type="checkbox", role="switch", **{"data-wiki-theme":None})) == 1
            assert markup.tags("link", rel="icon", href="/omniscenda.svg")
            assert markup.tags("span", lang=lang, **{"aria-current": "true"})
            assert len(markup.tags("details", **{"data-wiki-preferences": None})) == 1
            assert len(markup.tags("a", hreflang=other)) == 1

        home = pages[f"{lang}_home"]
        assert Markup(home).tags("main", **{"class": "frame atlas"})
        home_links = Markup(home).links()
        assert sum(has_destination(home_links, urls[target]) for target in ("parent", "third", "fourth", "child")) == 3
        for target in ("group-echo", "help", "external"):
            assert not has_destination(home_links, urls[target])
        for omitted in ("Outside the projection", "Untrusted URL", "Repeated example"):
            assert omitted not in home

        search = pages[f"{lang}_search"]
        search_markup = Markup(search)
        assert search_markup.tags("main", **{"class": "frame search-page"})
        assert search_markup.tags("input", name="q", value=QUERY)
        assert '<bdi class="search-term">Écho &amp; &quot;mix&quot;</bdi>' in search
        count = "2 résultats sur cette page" if lang == "fr" else "2 results on this page"
        assert f'id="search-summary" class="search-summary">{count}</p>' in search
        assert len(search_markup.tags("span", **{"class": "destination-path"})) == 2
        assert has_destination(search_markup.links(), urls["child"], query=QUERY, fragment="notes-%C3%A9cho")
        assert has_destination(search_markup.links(), urls["parent"], query=QUERY, fragment=PARENT_ANCHOR)
        assert has_destination(search_markup.links(), f"/{other}/wiki/", query=QUERY)
        assert all(text not in search for text in ("Unlisted parent", "Third article", "Outside the projection"))
        assert search_markup.tags("a", rel="next")

        technical = Markup(pages[f"{lang}_technical"])
        assert technical.tags("section", **{"class": "technical"})
        assert technical.tags("nav", **{"aria-label": nav})
        assert technical.tags("h2", id=ARTICLE_ANCHOR, lang=lang)
        assert has_destination(technical.links(), other_urls["child"] + "/technical", query=QUERY)
        assert has_destination(technical.links(), urls["child"], query=QUERY)
        assert has_destination(technical.links(), urls["parent"], query=QUERY, fragment=PARENT_ANCHOR)

        chooser = Markup(pages[f"{lang}_chooser"])
        assert len(chooser.tags("span", **{"class": "destination-path"})) == 2
        assert has_destination(chooser.links(), urls["child"], query=QUERY)
        assert has_destination(chooser.links(), urls["other"], query=QUERY)

        parent = pages[f"{lang}_parent"]
        assert subarticle_link in parent
        assert has_destination(Markup(parent).links(), urls["child"], query=QUERY)

    project = [{"id":"omniscenda", "title":"Omniscenda"}]
    for lang in ["fr", "en"]:
        locale = f"{lang}-ca"
        path = f"/{lang}/wiki/project"
        for urls in [{}, {"omniscenda":"//untrusted.invalid"}, {"omniscenda":"/other"}]:
            assert 'class="project-links"' not in render(None, urls, lang, home=project)
        urls = {"omniscenda":path + "?lang=" + locale}
        regional = Markup(render(None, urls, lang, home=project, contentLanguage=locale))
        for route in [path, path + "/technical", f"/{lang}/history/omniscenda"]:
            assert route + "?lang=" + locale in regional.links()
        assert 'class="project-links"' not in render(None, urls, lang, home=[], contentLanguage=locale)
        technical = render(article(lang), urls_for(lang), lang, technical=True, contentLanguage=locale)
        breadcrumb = technical.split('<nav class="page-location"', 1)[1].split('</nav>', 1)[0]
        assert f'href="/{lang}/wiki/?lang={locale}"' in breadcrumb

    home_checks()
    assert not Markup(render(None, {}, "fr", error="Page indisponible.")).tags("main", **{"class": "frame atlas"})
    assert 'hreflang=' not in render(article("en"), urls_for("en"), "en")
    assert 'hreflang=' not in render(article("en"), urls_for("en"), "en", alternate="/fr/wiki/")
    assert "No results on this page." in render(None, {}, "en", "missing")
    invalid_query = '  monument > 300 "ft"  '
    invalid = Markup(render(None, {}, "en", invalid_query, error="Invalid height constraint.",
                            queryError=True, contentLanguage="en-ca"))
    assert invalid.tags("input", name="q", value=invalid_query, **{"aria-invalid": "true"})
    assert invalid.tags("input", name="lang", value="en-ca")
    assert invalid.tags("p", id="query-error")
    assert not invalid.tags("h1", id="query-error")
    stale = render(None, {}, "en", error="Edition changed.", hint="Restart your search.")
    assert "<h1>Edition changed.</h1><p>Restart your search.</p>" in stale
    assert "aria-invalid" not in stale
    detail_checks()
    history_routes()
    history_preview_routes()
    source_fact_language_checks()
    reader_route_checks()
    for test in ("markdown-view.php", "wiki-markdown.php"):
        subprocess.run(["php", str(APP / "tests" / test)], check=True)
    technical_source_checks()
    result_page_routes()
    suggestion_checks()
    measurement_condition_routes()
    print("Wiki rendering checks passed in French and English.")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--suggestion-route":
        _, _, variant, target = sys.argv
        print(json.dumps(suggestion_routes(variant, [target])[0]))
    else:
        main()

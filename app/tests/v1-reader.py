"""Offline R01–R13 test through the V1 dispatcher and a disposable catalogue."""
import copy
from datetime import datetime, timezone
import hashlib
import html
import json
import os
from pathlib import Path
import shutil
import re
import sqlite3
import subprocess
import sys
import tempfile
from urllib.parse import urlencode, urlsplit

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "bin"))
from v1_core import connect

RULE = {"read": True, "reference": True, "quote": False, "export": True, "revoked": False,
        "attribution": "Synthetic test data"}
SOURCE = {"id": "s1", "title": "Synthetic specification", "locator": "Section 1",
          "url": "https://example.invalid/synthetic-specification", "edition": "1" * 64, "policy": RULE}


def article(identifier, title, *, related=(), text="A synthetic article.", revision=1):
    return {"id": identifier, "slug": identifier, "title": title, "kind": "subject", "type": "Objet",
            "published": True, "allowed": True, "lang": "fr", "lead": "Notice synthétique.",
            "leadRefs": ["s1"], "revision": revision, "sources": [SOURCE], "policy": RULE,
            "sections": [{"id": "detail", "heading": "Description", "text": text, "refs": ["s1"]}],
            "relations": list(related), "facts": [
                {"label": "Mesure", "status": "documented", "value": 1.25, "reason": "", "refs": ["s1"]},
                {"label": "Date inconnue", "status": "unknown", "value": None, "reason": "", "refs": []},
            ]}


def store(home, state):
    payload = json.dumps(state, ensure_ascii=False, separators=(",", ":"))
    envelope = {"version": 1, "payload": payload, "sha256": hashlib.sha256(("1\n" + payload).encode()).hexdigest()}
    path = home / "data/state.json"
    path.write_text(json.dumps(envelope), encoding="utf-8")
    path.chmod(0o600)
    return path.read_bytes()


def invoke(home, op, data=None, *, status=200, path=None, cli=False, public=True, key=None):
    message = {"home": str(home), "op": op, "public": public, "cli": cli, "key": key,
               "body": json.dumps(data or {}), "path": path or {}}
    raw = subprocess.run([sys.executable, "-IB", str(APP / "bin/v1_api.py")], input=json.dumps(message),
                         capture_output=True, check=True, text=True, timeout=25)
    code, body = raw.stdout.split("\n", 1)
    assert int(code) == status, (op, code, body, raw.stderr)
    return json.loads(body)


def web_get(home, url, status=200):
    headers, body = web_exchange(home, url, status=status)
    return headers.get("location", body) if 300 <= status < 400 else body


def web_exchange(home, url, *, status=200, method="GET", accept_language="", reader="public", pages="pages"):
    target = urlsplit(url)._replace(fragment="").geturl()
    result = subprocess.run(
        ["php", "-r", r"""
        require $argv[1] . '/vendor/autoload.php';
        putenv('OS_READER_MODE=' . $argv[6]);
        putenv('OS_PAGE_MODE=' . $argv[7]);
        putenv('OS_PRIVATE_LOOPBACK=127.0.0.1');
        $request = Symfony\Component\HttpFoundation\Request::create(
            'http://' . App\PrivateV1\Http::address() . $argv[3], $argv[4], [], [], [],
            ['REMOTE_ADDR'=>'127.0.0.1', 'HTTP_ACCEPT_LANGUAGE'=>$argv[5]]);
        $route = new ReflectionMethod(App\PrivateV1\Http::class, 'route');
        $response = $route->invoke(null, $request, $argv[2], false);
        echo json_encode([$response->getStatusCode(), array_map(static fn($v) => $v[0], $response->headers->all()),
            $response->getContent()], JSON_THROW_ON_ERROR);
        """, str(APP), str(home), target, method, accept_language, reader, pages],
        capture_output=True, text=True, timeout=25,
    )
    assert result.returncode == 0, (url, method, result.stderr)
    code, headers, body = json.loads(result.stdout)
    assert code == status, (url, method, code, body, result.stderr)
    return headers, body


def navigation():
    with tempfile.TemporaryDirectory() as directory:
        home = Path(directory)
        (home / "data").mkdir(mode=0o700)
        (home / "keys").mkdir(mode=0o700)
        hidden = article("hidden-navigation-fixture", "Hidden navigation fixture")
        store(home, {"catalog": {hidden["id"]: dict(hidden, allowed=False)}})

        for language, other, message in (("fr", "en", "Page indisponible."), ("en", "fr", "Page unavailable.")):
            wiki = f"/{language}/wiki/"
            for root in (f"/{language}", f"/{language}/"):
                for method in ("GET", "HEAD"):
                    headers, body = web_exchange(home, root, method=method, status=302, accept_language=other)
                    assert headers["location"] == wiki and body == ""
                headers, body = web_exchange(home, root, status=404, method="POST")
                assert "location" not in headers and json.loads(body)["error"] == "Route unavailable."
            for method in ("GET", "HEAD"):
                headers, body = web_exchange(home, wiki, method=method)
                assert "location" not in headers
                if method == "GET":
                    assert f'<html lang="{language}">' in body
                else:
                    assert body == ""
                headers, body = web_exchange(home, wiki + hidden["id"], method=method, status=404)
                assert headers["content-type"].startswith("text/html")
                assert headers["content-language"] == language
                if method == "GET":
                    assert f"<h1>{message}</h1>" in body
                    missing = web_exchange(home, wiki + "another-missing-page", status=404)[1]
                    assert body == missing
                else:
                    assert body == ""
            headers, body = web_exchange(home, f"/{language}/unknown-web-page?lang={other}", status=404,
                                         accept_language=other)
            assert headers["content-language"] == language and f"<h1>{message}</h1>" in body
            assert f'action="{wiki}"' in body and 'href="#os-content"' in body and "unknown-web-page" not in body

            headers, _ = web_exchange(home, f"/{language}", reader="restricted", status=302)
            assert headers["location"] == wiki
            headers, body = web_exchange(home, wiki, method="HEAD", reader="restricted", status=303)
            assert headers["location"] == f"/reader/versions?lang={language}" and body == ""

            history = f"/{language}/history/{hidden['id']}"
            for mode, status in (("public", 404), ("restricted", 403)):
                headers, body = web_exchange(home, history, method="HEAD", reader=mode, status=status,
                                             accept_language=other)
                assert headers["content-type"].startswith("text/html") and headers["content-language"] == language
                assert body == "" and "location" not in headers
            api = f"/api/reader/history/{hidden['id']}?lang={language}"
            headers, body = web_exchange(home, api, method="HEAD", reader="restricted", status=403)
            assert headers["content-type"].startswith("application/json") and body == ""

            headers, _ = web_exchange(home, f"/{language}/", pages="legacy", status=302)
            legacy = f"/reader/?lang={language}"
            assert headers["location"] == legacy
            assert './entry.js' in web_exchange(home, legacy, pages="legacy")[1]
            assert f'action="/{language}"' in web_exchange(home, wiki, status=404, pages="legacy")[1]
            _, fallback = web_exchange(home, f"/{language}/unknown", status=404, reader="restricted")
            assert '/reader/wiki.' not in fallback and '<form' in fallback
            web_exchange(home, legacy, status=403, pages="legacy", reader="restricted")

        for query, expected in (
            ("?q=%C3%A9cho+%26+mix&lang=FR-CA&next=//elsewhere.invalid", "?lang=fr-ca&q=%C3%A9cho%20%26%20mix"),
            ("?q=notes&lang=en", "?q=notes"),
            ("?q%00extra=term", ""), ("?+q=term", ""), ("?%71=term", "?q=term"),
            ("?q=a&q=b", ""), ("?q[]=a", ""), ("?q=%0d%0aLocation%3Aevil", ""),
        ):
            headers, _ = web_exchange(home, "/fr/" + query, status=302, accept_language="en")
            assert headers["location"] == "/fr/wiki/" + expected
        headers, body = web_exchange(home, "/unknown-web-page", status=404, accept_language="fr")
        assert headers["vary"] == "Accept-Language" and 'lang="fr"' in body
        for path in ("/api/unknown", "/v1/unknown", "/v2/unknown",
                     "/fr/wiki/missing.css", "/en/help/missing%2Ejs", "/reader/missing.js", "/missing.css", "/openapi.json?ignored=yes", "/readyz", "/?ignored=yes"):
            headers, body = web_exchange(home, path, status=404)
            assert headers["content-type"].startswith("application/json") and json.loads(body)["error"], path
        _, body = web_exchange(home, "/media/missing", status=404)
        assert body == ""
        assert web_exchange(home, "/omniscenda.svg")[0]["content-type"].startswith("image/svg+xml")
    print("Direct language entry, localized errors, resource boundaries and reader modes passed.")


def inherited_edition(home, state):
    query = "/api/reader/search?lang=fr&q=Description&limit=1"
    def body(value):
        return [{"kind": "paragraph", "key": "extra", "source": {
            "provider": "text.localized", "values": {"fr": value}}}]

    store(home, dict(state, pageBodies={"selma": body("Avant")}))
    first = json.loads(web_get(home, query))
    assert first["next"]
    export = "/api/reader/pages/selma/export?lang=fr&edition=" + first["edition"]
    assert "Avant" in web_get(home, export)
    store(home, dict(state, pageBodies={"selma": body("Avant"), "internal": body("Hidden")}))
    assert json.loads(web_get(home, query))["edition"] == first["edition"]
    store(home, dict(state, pageBodies={"selma": body("Après")}))
    assert json.loads(web_get(home, query))["edition"] != first["edition"]
    web_get(home, export, status=409)
    web_get(home, query + "&cursor=" + first["next"], status=409)


def comparison_journey(home):
    def river(key, value, kind="Fleuve"):
        row = article(key, "Fleuve " + key)
        row["type"] = kind
        row["facts"] = [{"label": "Longueur totale depuis 1999", "status": "documented",
                         "value": value, "reason": "", "refs": ["s1"]}]
        return row

    rows = [river("ambre", "1 040,5 km"), river("celeste", "856 km"), river("lune", "2 200 km"),
            river("affluent", "1 500 km", "Rivière"), river("masque", "5 000 km")]
    rows[-1]["kind"] = "control"
    state = {"catalog": {row["id"]: row for row in rows}}
    store(home, state)
    query = "fleuves de plus de 1 000 km"

    def read(q, *, status=200, **extra):
        params = dict(q=q, lang="fr-ca", limit=1, **extra)
        return json.loads(web_get(home, "/api/reader/search?" + urlencode(params), status=status))

    def search(q, *, status=200, **extra):
        return invoke(home, "R01", dict(q=q, lang="fr-ca", limit=1, **extra), status=status)

    api = read(query)
    command = search(query)
    assert command["total"] == 2 and command["comparison"] == api["comparison"]
    past = "fleuve > 1 km @ 1990-01-01"
    explanations = read(past)["comparisonExplanations"]
    assert search(past)["comparisonExplanations"] == explanations
    assert {row["code"] for row in explanations["items"]} == {"after_cutoff"}
    assert "masque" not in json.dumps(explanations)
    assert command["hits"][0]["measurement"] == api["hits"][0]["measurement"]
    measurement = api["hits"][0]["measurement"]
    assert measurement["originalValue"] == "1 040,5 km" and measurement["metres"] == "1040500"
    assert measurement["validFrom"] == "1999" and measurement["language"] == "fr"
    source, = measurement["sources"]
    assert source["edition"] and "lang=fr-ca" in source["url"]
    assert source["title"] in web_get(home, source["url"])
    assert api["hits"][0]["paths"][0][-1]["id"] == "ambre"
    document = web_get(home, "/fr/wiki/?" + urlencode({"lang": "fr-ca", "q": query}))
    assert "1 000 km" in document and "1 040,5 km" in document and source["url"] in document
    assert "masque" not in document and "affluent" not in document

    for call, first in [(read, api), (search, command)]:
        second = call("fleuve longueur > 1000000 m", cursor=first["next"])
        assert second["hits"][0]["id"] == "lune" and second["next"] is None
        for changed in ("fleuve ≥ 1000 km", "fleuve > 1000 km @ 2000-01-01", "rivière > 1000 km"):
            call(changed, cursor=first["next"], status=400)
        for bad in ("fleuve > 300 kg", "fleuve > 1 km @ 2024-02-30", "fleuve > 1 km @ 9999-12-01"):
            call(bad, status=400)
        assert call("cours d’eau > 1000 km")["hits"][0]["id"] == "affluent"
        assert call("fleuve > 3000 km")["comparison"]["comparable"]
        assert not call("fleuve > 1 km @ 1990-01-01")["comparison"]["comparable"]
        ambiguous = call("pont ≥ 120 m @ 2015-03-04")
        assert not ambiguous["hits"] and len(ambiguous["choices"]) == 2
        for choice in ambiguous["choices"]:
            clarified = call(choice["query"])["comparison"]
            assert clarified["operator"] == ">=" and clarified["metres"] == "120"
            assert clarified["asOf"] == "2015-03-04" and clarified["property"] == choice["property"]
        params = {k: v for k, v in first["comparison"].items() if k != "comparable"}
        assert params["evaluatedOn"] == datetime.now(timezone.utc).date().isoformat()
        # A cursor generated for the identical live query on another UTC day must expire.
        def binding(day):
            terms = dict(params, evaluatedOn=day)
            if call is read:
                data = "\0measure\0" + json.dumps(terms, separators=(",", ":")) + "\0fr-ca\0" + "1"
            else:
                data = json.dumps(["fr-ca", "comparison", terms, 1], sort_keys=True, separators=(",", ":"))
            return hashlib.sha256(data.encode()).hexdigest()

        edition, token, position = first["next"].split("-")
        assert token == binding(params["evaluatedOn"])
        call(query, cursor="-".join([edition, binding("2001-02-03"), position]), status=400)

    rows[0]["sources"][0]["edition"] = "Updated edition"
    store(home, state)
    for call, first in [(read, api), (search, command)]:
        call(query, cursor=first["next"], status=409)
        updated = call(query)
        assert updated["hits"][0]["measurement"]["sources"][0]["url"] != source["url"]
    rows[0]["sources"][0]["edition"] = SOURCE["edition"]
    rows[0]["facts"][0]["value"] = "1 050 km"
    store(home, state)
    read(query, cursor=api["next"], status=409)
    search(query, cursor=command["next"], status=409)

    related = river("tributary", "22 km", "Rivière")
    owner = river("owner", "2 500 km")
    owner["facts"][0]["target"] = "tributary"
    owner["relations"] = [{"kind": "related_to", "target": "tributary", "label": "Affluent", "refs": ["s1"]}]
    owner["sections"] = [{"id": "detail", "heading": "Description", "text": "Voir [Affluent](tributary).",
                          "refs": ["s1"]}]

    # Keep request writes separate from the reader's read-only database check.
    receipts = home / "receipts"
    (receipts / "data").mkdir(parents=True, mode=0o700)
    (receipts / "keys").mkdir(mode=0o700)
    connect(receipts, initialize=True).close()
    synthetic = receipts / "keys/founder.key"
    synthetic.write_text("b" * 64, encoding="ascii")
    synthetic.chmod(0o600)

    def request(command, data, *options):
        return json.loads(subprocess.run(
            ["php", str(APP / "bin/console"), command, "--key-file", str(receipts / "keys/founder.key"), *options],
            input=json.dumps(data), text=True, capture_output=True, check=True, timeout=15,
            env=dict(PATH=os.environ["PATH"], OS_PRIVATE_HOME=str(receipts))).stdout)

    for allowed in (True, False):
        related["allowed"] = allowed
        store(home, {"catalog": {"owner": owner, "tributary": related}})
        store(receipts, {"catalog": {"owner": owner, "tributary": related}})
        for call in (read, search):
            assert not call("fleuve longueur > 1 km")["comparison"]["comparable"]
        record = json.loads(web_get(home, "/api/reader/pages/owner?lang=fr"))["technical"]
        if allowed:
            assert record["facts"][0]["target"] == "tributary"
            receipt = request("request:create", {"text": "owner: description", "locale": "fr"},
                              "--request-id", "linked-section")
            assert "tributary" in json.dumps(receipt), receipt
        else:
            assert not record["facts"] and "tributary" not in json.dumps(record)
            hidden = request("request:show", {"id": receipt["id"]})
            assert "tributary" not in json.dumps(hidden), hidden
            assert hidden["history"][-1]["assessment"]["parts"][0]["answerStatus"] == "withdrawn"
            direct = dict(owner["facts"][0])
            del direct["target"]
            snapshot = {"catalog": {"owner": dict(owner, facts=[owner["facts"][0], direct])}}
            audit = json.loads(subprocess.run(
                ["php", str(APP / "bin/private.php"), "trace-projection"], input=json.dumps(snapshot),
                text=True, capture_output=True, check=True, timeout=15,
                env=dict(PATH=os.environ["PATH"], OS_PRIVATE_HOME=str(receipts))).stdout)
            assert audit["projection"]["owner"]["items"]["facts"] == [1], audit
    related["allowed"] = True
    store(receipts, {"catalog": {"owner": owner, "tributary": related}})
    assert request("request:show", {"id": receipt["id"]}) == receipt

    # A same-named fact must not replace the relation selected by a synonym.
    owner["facts"].append({"label": "Related to", "status": "documented", "value": "Other",
                            "reason": "", "refs": ["s1"]})
    store(receipts, {"catalog": {"owner": owner, "tributary": related}})
    relation = request("request:create", {"text": "owner: relations", "locale": "fr"},
                       "--request-id", "linked-relation")
    assert relation["history"][-1]["assessment"]["parts"][0]["answer"]["kind"] == "relation"
    assert request("request:show", {"id": relation["id"]}) == relation

    row = article("tower", "Tour de test")
    row["type"] = "Tour"
    row["facts"] = [{"id": "total", "label": "Hauteur totale (m)", "status": "documented",
                     "value": 310.00000000000006, "reason": "", "refs": ["s1"]}]
    row["variants"] = {"fact.total.label": [{"lang": "en", "text": "Overall height (m)",
                                              "reviewed": True, "revision": 1}]}
    store(home, {"catalog": {"tower": row}})
    data = {"q": "tower height > 310 m", "lang": "en"}
    for result in (json.loads(web_get(home, "/api/reader/search?" + urlencode(data))),
                   invoke(home, "R01", data)):
        measure = result["hits"][0]["measurement"]
        assert measure["originalLabel"] == "Overall height (m)" and measure["language"] == "en", measure
        assert measure["metres"] == "310.00000000000006", measure
    row["facts"][0]["value"] = 0.00001
    store(home, {"catalog": {"tower": row}})
    for call in (read, search):
        found = call("tour hauteur > 0,000009 m")
        assert found["hits"][0]["measurement"]["metres"] == "0.00001"
    row["facts"][0]["value"] = 310.00000000000006
    row["facts"].append({"label": "Hauteur totale", "status": "disputed", "value": "290–320 m",
                         "reason": "Range", "refs": ["s1"]})
    store(home, {"catalog": {"tower": row}})
    for call in (read, search):
        assert not call("tour hauteur > 310 m")["hits"]


def wiki_journey(home):
    results = invoke(home, "R01", {"q": "Mobile canadien", "lang": "fr-CA"})
    hit = results["hits"][0]
    assert hit["id"] == "selma" and not hit["pageOnly"] and hit["title"] == "Mobile canadien"
    assert urlsplit(hit["url"]).query == "lang=fr-ca"
    details = invoke(home, "R02", {"snapshot": results["snapshot"], "lang": "fr-CA"}, path={"id": "selma"})
    assert details["article"]["title"] == hit["title"]
    wiki = web_get(home, hit["url"])
    assert "Mobile canadien" in wiki
    assert "Mobile canadien" not in web_get(home, urlsplit(hit["url"]).path)
    links = [html.unescape(url) for url in re.findall(r'href="([^"]+)"', wiki)]
    technical = next(url for url in links if "/technical?" in url)
    assert "Mobile canadien" in web_get(home, technical)
    redirected = web_get(home, "/reader/?id=selma&lang=fr-CA", status=302)
    assert redirected == hit["url"]
    history = next(url for url in links if url.startswith("/fr/history/selma"))
    assert 'datetime="2026-12-19T13:00:00+00:00">2026-12-19</time>' in web_get(home, history)
    for language in ("fr", "en"):
        assert "2026-12-19" in web_get(home, f"/{language}/history/selma?from=1&to=2")
    download = next(url for url in links if "/export?" in url and "&node=" not in url)
    package = json.loads(web_get(home, download))
    assert package["lang"] == "fr-ca" and package["pages"][0]["title"] == "Mobile canadien"
    web_get(home, urlsplit(hit["url"]).path + "?lang=en-gb", status=400)
    web_get(home, hit["url"] + "&lang=fr", status=400)

    query = "  monument > 300 ft  "
    params = urlencode({"lang": "fr-CA", "q": query})
    invalid = web_get(home, "/fr/wiki/?" + params, status=400)
    assert 'value="' + html.escape(query) + '"' in invalid
    assert 'name="lang" value="fr-ca"' in invalid
    assert 'aria-describedby="query-error"' in invalid
    assert '<h1>Recherche invalide</h1>' in invalid
    assert '<p id="query-error">La contrainte de hauteur est invalide. Essayez « monument &gt; 300 m ».</p>' in invalid
    problem = json.loads(web_get(home, "/api/reader/search?" + params, status=400))
    assert list(problem) == ["error"] and "Contrainte de hauteur invalide" in problem["error"]
    no_match = urlencode({"lang": "fr-CA", "q": "monument > 300 m"})
    assert json.loads(web_get(home, "/api/reader/search?" + no_match))["hits"] == []

    restricted = invoke(home, "R01", {"id": "read-only"})["hits"][0]
    readable = web_get(home, restricted["url"])
    assert "Lecture sans export" in readable and "/export?" not in readable
    web_get(home, "/api/reader/pages/read-only/export?lang=fr", status=404)

    date_hit = next(hit for hit in invoke(home, "R01", {"q": "1889"})["hits"] if hit["id"] == "year-1889")
    assert date_hit["pageOnly"]
    exact = invoke(home, "R01", {"id": date_hit["id"]})["hits"]
    assert len(exact) == 1 and exact[0]["url"] == date_hit["url"] and exact[0]["pageOnly"]
    calendar = web_get(home, date_hit["url"])
    assert "1889-03-31" in calendar and "Mobile Selma" in calendar
    extract = next(html.unescape(url) for url in re.findall(r'href="([^"]+)"', calendar)
                   if "/export?" in url and "&amp;node=calendar-day" in url)
    assert json.loads(web_get(home, extract))["selection"]["scope"] == "node"
    invoke(home, "R02", path={"id": date_hit["id"]}, status=404)
    invoke(home, "R04", {"target": date_hit["id"]}, status=404)


def height_cases():
    def page(identifier, labels):
        return {
            "id": identifier, "subject_id": identifier, "title": identifier,
            "technical": {"type": "Monument"}, "sources": [SOURCE],
            "body": [{"kind": "facts", "key": "facts", "items": [
                {"title": label, "value": "301 m", "status": "documented", "refs": ["s1"]}
                for label in labels
            ]}],
        }

    today = datetime.now(timezone.utc).date().isoformat()
    pages = {
        "future": page("future", ["Overall height since 9999", "Original height in 9999-12"]),
        "current": page("current", [f"Overall height since {today}", "Overall height since 9999-01-01"]),
        "original": page("original", [f"Original height in {today[:7]}"]),
    }
    contested = page("contested", ["Overall height since 2020"])
    items = contested["body"][0]["items"]
    items.append(dict(items[0], status="disputed", value="290 m"))
    pages["contested"] = contested
    pages["disputed"] = page("disputed", ["Overall height since 2020"])
    pages["disputed"]["body"][0]["items"][0]["status"] = "disputed"
    queries = ["monument > 300 m", "monument original > 0.3 km", "monument > 301 m",
               "monument > 300 ft", "monument width > 300 m"]
    result = subprocess.run(["php", "-r", r"""
        require $argv[1];
        [$pages, $queries] = json_decode(stream_get_contents(STDIN), true, 512, JSON_THROW_ON_ERROR);
        $results = [];
        foreach ($queries as $query) {
            try {
                $results[] = array_column(App\PrivateV1\PageSearch::find($pages, $query, 'en'), 'id');
            } catch (InvalidArgumentException $error) {
                $results[] = $error->getMessage();
            }
        }
        echo json_encode($results, JSON_THROW_ON_ERROR);
        """, str(APP / "vendor/autoload.php")],
        input=json.dumps([pages, queries]), capture_output=True, check=True, text=True, timeout=10)
    current, original, strict, bad_unit, bad_property = json.loads(result.stdout)
    assert current == ["current"] and original == ["original"] and strict == []
    assert bad_unit.startswith("Invalid height constraint") and bad_property == bad_unit


def source_scope():
    composed = article("composed", "Underlying subject", revision=2)
    composed["sources"] = [dict(SOURCE, policy=dict(RULE, export=False)), dict(
        SOURCE, id="s2", url="https://example.invalid/required", researchCase="synthetic-research")]
    composed["sections"][0]["refs"] = ["s2"]
    composed["_composition"] = {"media": {}, "omissions": [], "document": {
        "schema_version": 1, "page_id": "composed", "revision": 7, "purpose": "article",
        "subject": {"provider": "knowledge.record", "id": "composed"},
        "title": {"provider": "text.localized", "values": {"en": "Resolved composition"}},
        "body": [{"kind": "paragraph", "key": "required-passage", "required": True,
                  "source": {"provider": "knowledge.passage", "text_id": "detail"}}],
    }}
    other = article("other", "Other subject")
    hidden = article("hidden", "Hidden subject")
    hidden["allowed"] = False
    state = {"catalog": {row["id"]: row for row in (composed, other, hidden)}}

    def projection():
        result = subprocess.run(["php", "-r", r"""
        spl_autoload_register(static function (string $class) use ($argv): void {
            $prefix = 'App\\PrivateV1\\';
            if (str_starts_with($class, $prefix)) {
                require $argv[1] . '/src/PrivateV1/' . substr($class, strlen($prefix)) . '.php';
            }
        });
        $state = json_decode(stream_get_contents(STDIN), true, 512, JSON_THROW_ON_ERROR);
        $read = App\PrivateV1\PageLibrary::build($state, 'fr-ca', false);
        $export = App\PrivateV1\PageLibrary::build($state, 'fr-ca', true);
        $sources = App\PrivateV1\ReadingSource::index($state, 'fr-ca');
        $catalog = App\PrivateV1\PageAdmission::catalog($state);
        $subjects = App\PrivateV1\Visitor::project($catalog, 'fr-ca', false);
        echo json_encode([$read, $export['edition'], $sources, array_column($subjects, 'id')], JSON_THROW_ON_ERROR);
        """, str(APP)], input=json.dumps(state), capture_output=True, check=True, text=True, timeout=15)
        read, export_edition, sources, subjects = json.loads(result.stdout)
        assert read["edition"] == export_edition
        assert "hidden" not in read["pages"]
        return read, sources, subjects

    before, sources, _ = projection()
    common = next(source for source in sources.values() if source["url"] == SOURCE["url"])
    assert {ref["id"] for ref in common["references"]} == {"composed", "other"}
    assert "export" not in common["uses"]
    ref = next(ref for ref in common["references"] if ref["id"] == "composed")
    assert ref["citationId"] == "composed:2:s1"
    page = before["pages"]["composed"]
    assert (ref["title"], ref["revision"], ref["titleLanguage"]["lang"]) == (
        page["title"], page["revision"], page["lang"])
    assert before["sourceKeys"][ref["citationId"]] == common["id"]
    assert "composed:2:s2" in before["sourceKeys"]

    composed["sources"][1]["policy"] = dict(RULE, revoked=True)
    after, sources, subjects = projection()
    assert "composed" in subjects
    assert "composed" not in after["pages"]
    assert after["edition"] != before["edition"]
    assert set(sources) == {common["id"]}
    remaining = sources[common["id"]]
    assert [ref["id"] for ref in remaining["references"]] == ["other"]
    assert "export" in remaining["uses"]
    assert after["sourceKeys"] == {"other:1:s1": common["id"]}

    other["published"] = False
    _, sources, _ = projection()
    assert sources == []
    composed["sources"][1]["policy"] = RULE
    restored, sources, _ = projection()
    assert "composed" in restored["pages"] and common["id"] in sources
    composed["sources"].pop()
    removed, sources, subjects = projection()
    assert "composed" in subjects and "composed" not in removed["pages"] and sources == []
    print("Source scope passed with resolved pages and synthetic rights changes.")


def extract_guard_fixture():
    composed = article("composed", "Underlying subject", revision=2)
    composed["sources"] = [dict(SOURCE, policy=dict(RULE, export=False)), dict(
        SOURCE, id="s2", url="https://example.invalid/required", researchCase="synthetic-research"),
        dict(SOURCE, id="s3", url="https://example.invalid/introduction")]
    composed["leadRefs"] = ["s3"]
    composed["sections"][0]["refs"] = ["s2"]
    ordinary = dict(copy.deepcopy(composed), id="ordinary", slug="ordinary", title="Ordinary subject")
    composed["_composition"] = {"media": {}, "omissions": [], "document": {
        "schema_version": 1, "page_id": "composed", "revision": 7, "purpose": "article",
        "subject": {"provider": "knowledge.record", "id": "composed"},
        "title": {"provider": "text.localized", "values": {"en": "Reviewed composition"}},
        "body": [{"kind": "paragraph", "key": "introduction", "required": True,
                  "source": {"provider": "knowledge.passage", "text_id": "detail"}}],
    }}
    return {"catalog": {"composed": composed, "ordinary": ordinary}}


def extract_guard():
    result = subprocess.run(["php", "-r", r"""
    use App\PrivateV1\{PageLibrary, PagePackage};

    spl_autoload_register(static function (string $class) use ($argv): void {
        $prefix = 'App\\PrivateV1\\';
        if (str_starts_with($class, $prefix)) {
            require $argv[1] . '/src/PrivateV1/' . substr($class, strlen($prefix)) . '.php';
        }
    });
    $state = json_decode(stream_get_contents(STDIN), true, 512, JSON_THROW_ON_ERROR);
    $before = PageLibrary::build($state, 'en', false);
    $cleared = $state;
    $cleared['catalog']['composed']['sources'][0]['policy']['export'] = true;
    $allowed = PageLibrary::build($cleared, 'en', true);
    $reviewed = PagePackage::make(
        $allowed['pages'], $allowed['assets'], 'en', $allowed['edition'], 'composed', 'introduction',
    );
    $state['catalog']['composed']['sources'][1]['policy']['revoked'] = true;
    $state['catalog']['ordinary']['sources'][1]['policy']['revoked'] = true;
    $after = PageLibrary::build($state, 'en', false);
    $export = PageLibrary::build($state, 'en', true);
    $outcomes = [];
    foreach (['composed', 'ordinary'] as $id) {
        $pages = $export['pages'];
        if (isset($export['extracts'][$id])) {
            $pages[$id] = $export['extracts'][$id];
        }
        try {
            $package = PagePackage::make($pages, $export['assets'], 'en', $export['edition'], $id, 'introduction');
            $outcomes[$id] = [$package['selection']['node_path'], $package['manifest']['pages'][0]];
        } catch (DomainException $error) {
            $outcomes[$id] = $error->getCode();
        }
    }
    echo json_encode([$before['pages']['composed']['revision'], $before['edition'], $after['edition'],
        isset($after['pages']['composed']), $export['edition'], $outcomes,
        $reviewed['manifest']['pages'][0]], JSON_THROW_ON_ERROR);
    """, str(APP)], input=json.dumps(extract_guard_fixture()), capture_output=True, check=True, text=True, timeout=15)
    revision, before, after, visible, export, outcomes, reviewed = json.loads(result.stdout)
    assert revision == 7 and before != after == export and not visible
    assert reviewed == {"id": "composed", "revision": 7, "source_ids": ["composed:2:s2"]}
    assert outcomes["composed"] == 404, outcomes
    assert outcomes["ordinary"] == [
        ["introduction"], {"id": "ordinary", "revision": 2, "source_ids": ["ordinary:2:s3"]}]
    print("Extract guard passed with a revoked required source and an authorized ordinary extract.")


def extract_guard_notices():
    state = extract_guard_fixture()
    sources = state["catalog"]["composed"]["sources"]
    with tempfile.TemporaryDirectory() as directory:
        home = Path(directory)
        (home / "data").mkdir(mode=0o700)
        (home / "keys").mkdir(mode=0o700)
        connect(home).close()
        selection = {"targets": ["composed"], "node": "introduction", "lang": "en"}
        # Permit reuse of the original source for the initial reviewed export.
        sources[0]["policy"]["export"] = True
        store(home, state)
        export = invoke(home, "R05", selection)
        assert export["package"]["packages"][0]["manifest"]["pages"][0]["revision"] == 7
        receipt = {"cursor": export["cursor"], "lang": "en"}
        path = {"id": export["id"]}
        assert invoke(home, "R13", receipt, path=path)["notices"][0]["status"] == "current"
        sources[0]["policy"]["export"] = False
        sources[1]["policy"] = dict(RULE, revoked=True)
        store(home, state)
        invoke(home, "R05", selection, status=404)
        assert invoke(home, "R13", receipt, path=path)["notices"] == [
            {"status": "unavailable", "advice": "stop-use-and-review"}]
    print("R13 passed for a previously exported reviewed composition.")


def main():
    navigation()
    source_scope()
    extract_guard()
    extract_guard_notices()
    height_cases()
    before = article("selma", "Mobile Selma", text="La version précédente possède quatre disques.")
    selma = article("selma", "Mobile Selma", revision=2, text="Le modèle comporte cinq disques.")
    selma["sources"] = [SOURCE, dict(SOURCE, id="older source", url="https://example.invalid/legacy")]
    parent = article("mobiles", "Mobiles",
                     related=[{"kind": "has_part", "target": "selma", "label": "Mobile Selma", "refs": ["s1"]},
                              {"kind": "uses", "target": "internal", "label": "Internal only"}])
    sparse = article("stub", "Une notice courte")
    sparse["sections"] = []
    sparse["facts"] = []
    internal = article("internal", "Internal only", text="cinq disques")
    internal["kind"] = "control"
    read_only = article("read-only", "Lecture sans export")
    read_only["policy"] = dict(RULE, export=False)
    selma["facts"].append({"label": "Construction", "status": "documented", "value": "1889-03-31",
                          "reason": "", "refs": ["s1"]})
    selma["variants"] = {"title": [{"lang": "fr-CA", "text": "Mobile canadien", "revision": 2, "reviewed": True}]}
    state = {"catalog": {row["id"]: row for row in (selma, parent, sparse, internal, read_only)},
             "catalogVersions": {"selma": [before]}, "history": [
                 {"op": "correct", "id": "selma", "revision": 2, "at": "2026-12-19T13:00:00+00:00",
                  "reason": "Private review reason"},
             ]}
    with tempfile.TemporaryDirectory() as directory:
        home = Path(directory)
        (home / "data").mkdir(mode=0o700)
        (home / "keys").mkdir(mode=0o700)
        connect(home).close()
        key = "a" * 64
        key_path = home / "keys/founder.key"
        key_path.write_text(key, encoding="ascii")
        key_path.chmod(0o600)
        comparison_journey(home)
        inherited_edition(home, state)
        initial = store(home, state)
        wiki_journey(home)
        result = invoke(home, "R01", {"text": "cinq disques", "limit": 1})
        assert result["hits"][0]["id"] == "selma", result
        assert result["total"] == 1, result
        assert "cinq disques" in result["hits"][0]["context"], result
        anchor = result["hits"][0]["anchor"]
        assert anchor
        assert "internal" not in json.dumps(result)
        broad = invoke(home, "R01", {"text": "Description", "limit": 1})
        assert broad["next"]
        invoke(home, "R01", {"text": "Description", "limit": 2, "cursor": broad["next"]}, status=400)
        next_page = invoke(home, "R01", {"text": "Description", "limit": 1, "cursor": broad["next"]})
        assert next_page["hits"][0]["id"] != broad["hits"][0]["id"]
        assert invoke(home, "R01", {"q": ""})["total"] == 0
        assert invoke(home, "R01", {"id": "selma"})["hits"][0]["id"] == "selma"

        edition = invoke(home, "R06")["default"]
        assert edition == result["snapshot"]
        assert invoke(home, "R06", {"date": "2026-12-18"})["items"] == []
        recorded = invoke(home, "R06", {"date": "2026-12-19"})["items"]
        assert any(row["id"] == "selma" and row["revision"] == 2 for row in recorded[0]["revisions"])
        invoke(home, "R06", {"domain": "other"}, status=404)
        details = invoke(home, "R02", {"snapshot": edition, "maxDepth": "1"}, path={"id": "selma"})
        assert details["article"]["revision"] == 2 and details["context"]["edges"]
        assert details["article"]["facts"][1]["value"] is None
        assert invoke(home, "R02", path={"id": "stub"})["stub"]
        invoke(home, "R02", {"snapshot": "0" * 64}, status=409, path={"id": "selma"})
        invoke(home, "R02", path={"id": "internal"}, status=404)
        invoke(home, "R02", path={"id": "selma"}, public=False, status=401)
        assert invoke(home, "R02", path={"id": "selma"}, public=False, key=key) == invoke(
            home, "R02", path={"id": "selma"})
        invoke(home, "R02", path={"id": "internal"}, public=False, key=key, status=404)
        incoming = invoke(home, "R04", {"target": "selma", "direction": "in", "role": "has_part", "depth": 3})
        assert [node["id"] for node in incoming["nodes"]] == ["selma", "mobiles"], incoming
        assert incoming["edges"][0]["refs"] == ["s1"]
        limited = invoke(home, "R04", {"target": "mobiles", "direction": "out", "bound": 1})
        assert limited["limited"] and not limited["edges"]

        citation = invoke(home, "R03", {"snapshot": edition}, path={"id": "selma:2:s1"})
        assert citation["quotation"] is None and citation["locator"] == "Section 1"
        alternate_id = details["article"]["sources"][1]["citationId"]
        assert alternate_id.startswith("citation-")
        assert invoke(home, "R03", path={"id": alternate_id})["article"] == "selma"
        source_path = {key: citation["source"][key] for key in ("id", "edition")}
        provenance = invoke(home, "R11", {"use": "quote"}, path=source_path)
        assert not provenance["useAllowed"]
        assert {row["id"] for row in provenance["references"]} == {"selma", "mobiles", "stub", "read-only"}
        invoke(home, "R11", path=dict(source_path, edition="unknown"), status=404)

        timeline = invoke(home, "R07", path={"id": "selma"})
        assert [(row["revision"], row["at"]) for row in timeline["revisions"]] == [
            (1, None), (2, "2026-12-19T13:00:00+00:00")]
        assert "Private review reason" not in json.dumps(timeline)
        dated = invoke(home, "R07", {"period": "2026-12-19/2026-12-20"}, path={"id": "selma"})
        assert [row["revision"] for row in dated["revisions"]] == [2]
        historical = invoke(home, "R08", path={"id": "selma", "revision": "1"})
        assert "quatre disques" in historical["article"]["sections"][0]["text"]
        changes = invoke(home, "R09", {"from": "1", "to": "2"}, path={"id": "selma"})
        assert any("cinq disques" in change["after"] for change in changes["changes"])
        impact = invoke(home, "R10", {"revision": "1", "depth": "2"}, path={"id": "selma"})
        assert [record["id"] for record in impact["currentDependants"]] == ["mobiles"]

        export = invoke(home, "R05", {"snapshot": edition, "targets": ["selma", "mobiles"]})
        package_text = json.dumps(export["package"], ensure_ascii=False)
        offline = invoke(home, "R12", {"package": package_text, "expectedDigest": export["package"]["sha256"]},
                         cli=True)
        assert offline["valid"] and len(offline["reports"]) == 2
        tampered = export["package"] | {"edition": "tampered"}
        invoke(home, "R12", {"package": json.dumps(tampered)}, cli=True, status=400)
        missing_evidence = copy.deepcopy(export["package"]["packages"][0])
        missing_evidence["pages"][0]["sources"] = []
        rejected = invoke(home, "R12", {"package": json.dumps(missing_evidence)}, cli=True, status=400)
        assert "missing source" in rejected["error"]
        invoke(home, "R12", {"package": package_text, "expectedDigest": "0" * 64}, cli=True, status=400)
        invoke(home, "R12", {"package": package_text}, status=403)
        invoke(home, "R05", {"targets": ["read-only"]}, status=404)
        full = invoke(home, "R05", {"scope": "edition", "lang": "fr-CA"})
        full_package = full["package"]["packages"][0]
        inventory = invoke(home, "R12", {"package": json.dumps(full_package)}, cli=True)["reports"][0]
        assert inventory["lang"] == "fr-ca"
        assert "internal" not in {page["id"] for page in inventory["pages"]}
        assert "read-only" not in {page["id"] for page in inventory["pages"]}
        extract = invoke(home, "R05", {"targets": ["selma"], "node": anchor})
        extracted = invoke(home, "R12", {"package": json.dumps(extract["package"])}, cli=True)["reports"][0]
        assert extracted["selection"]["scope"] == "node"
        assert extracted["selection"]["node_path"][-1] == anchor
        extract_notice = invoke(home, "R13", {"cursor": extract["cursor"]}, path={"id": extract["id"]})
        assert extract_notice["notices"][0]["status"] == "current"
        notice = invoke(home, "R13", {"cursor": export["cursor"]}, path={"id": export["id"]})
        assert all(entry["status"] == "current" for entry in notice["notices"])
        assert (home / "data/state.json").read_bytes() == initial
        with sqlite3.connect(home / "application.sqlite") as db:
            assert db.execute("SELECT COUNT(*) FROM records").fetchone()[0] == 0

        state["catalog"]["selma"]["published"] = False
        store(home, state)
        invoke(home, "R01", {"text": "Description", "limit": 1, "cursor": broad["next"]}, status=409)
        notice = invoke(home, "R13", {"cursor": export["cursor"]}, path={"id": export["id"]})
        assert notice["notices"][0] == {"status": "unavailable", "advice": "stop-use-and-review"}
        assert notice["notices"][1]["status"] == "edition-changed"
        invoke(home, "R08", path={"id": "selma", "revision": "1"}, status=404)
        invoke(home, "R03", path={"id": "selma:2:s1"}, status=404)
        # R12 can reconstruct a received package with the entire content store absent.
        shutil.rmtree(home / "data")
        assert invoke(home, "R12", {"package": package_text}, cli=True)["valid"]
        missing = home / "uninstalled"
        verified = subprocess.run(["php", str(APP / "bin/console"), "export:verify"],
                                  input=json.dumps({"package": full_package}), text=True,
                                  env=dict(os.environ, OS_PRIVATE_HOME=str(missing)),
                                  capture_output=True, check=True, timeout=15)
        assert json.loads(verified.stdout)["valid"] and not missing.exists()
        standalone = subprocess.run(
            [sys.executable, "-B", str(APP / "bin/v1_reader.py"), "--verify"],
            input=json.dumps({"package": full_package}), capture_output=True, check=True, text=True, timeout=15,
        )
        assert json.loads(standalone.stdout)["valid"]
    print("R01–R13 passed with synthetic articles, revisions, rights and offline reuse.")


if __name__ == "__main__":
    if sys.argv[1:] == ["--navigation"]:
        navigation()
    elif sys.argv[1:] == ["--source-scope"]:
        source_scope()
    elif sys.argv[1:] == ["--extract-guard"]:
        extract_guard()
    elif sys.argv[1:] == ["--extract-guard-notices"]:
        extract_guard_notices()
    else:
        main()

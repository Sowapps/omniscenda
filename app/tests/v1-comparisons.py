"""Offline acceptance cases for Private V1 measurement comparisons.

Run with python3 -B app/tests/v1-comparisons.py. PHP needs intl and mbstring.
"""

import json
from pathlib import Path
import subprocess


APP = Path(__file__).resolve().parents[1]
SOURCE = {"id": "s1", "title": "Synthetic measurement note"}
INVALID_UNIT = "InvalidArgumentException"

PHP = r"""
declare(strict_types=1);

use App\PrivateV1\MeasureQuery;
use App\PrivateV1\MeasureGuide;
use App\PrivateV1\PageHttp;
use App\PrivateV1\PageLibrary;
use App\PrivateV1\PageSearch;
use App\PrivateV1\WikiHtml;

spl_autoload_register(static function (string $class): void {
    $prefix = 'App\\PrivateV1\\';
    if (str_starts_with($class, $prefix)) {
        require getcwd() . '/src/PrivateV1/' . substr($class, strlen($prefix)) . '.php';
    }
});

$request = json_decode(stream_get_contents(STDIN), true, 512, JSON_THROW_ON_ERROR);
$results = [];
foreach (['fr', 'en'] as $lang) {
    $examples = array_merge(...array_values(MeasureGuide::examples($lang)));
    if (count($examples) !== 34 || count(array_unique($examples)) !== 34) {
        throw new LogicException('Expected 34 distinct examples per language.');
    }
    foreach ($examples as $q) {
        $result = PageSearch::lookup([], $q, $lang);
        if (!isset($result['comparison'])) {
            throw new LogicException("Plain text instead of a filter for $q");
        }
        foreach ($result['choices'] ?? [] as $choice) {
            $filter = MeasureQuery::parse($choice['query'], $lang);
            if ($filter['property'] !== $choice['property']) {
                throw new LogicException("Invalid clarification for $q");
            }
        }
    }
}
try {
    MeasureQuery::parse('bridge length > 2 mi', 'en');
    throw new LogicException('Unsupported unit accepted.');
} catch (InvalidArgumentException $e) {
    if (!str_contains($e->getMessage(), 'bridge length > 100 m')
        || !str_contains($e->getMessage(), 'bridge height > 100 m')) {
        throw new LogicException('Bridge correction examples missing.');
    }
}
foreach (['fr', 'en'] as $lang) {
    $digits = str_repeat('1', 450);
    $answer = PageSearch::lookup([], "bridge > $digits m", $lang);
    foreach ($answer['choices'] as $choice) {
        if (mb_strlen($choice['query']) > 512 || MeasureQuery::parse($choice['query'], $lang)['metres'] !== $digits) {
            throw new LogicException('Clarification must be runnable and lossless.');
        }
    }
}
foreach ($request['numeric'] as $id => $expected) {
    $one = [$id => $request['numericPages'][$id]];
    $hit = PageSearch::lookup($one, 'tower height > 0.000009 m', 'en')['hits'][0] ?? null;
    if (($hit['measurement']['metres'] ?? null) !== $expected || !str_contains($hit['context'], $expected)
        || PageSearch::find($one, "tower height > $expected m", 'en') !== []) {
        throw new LogicException("Unexpected numeric conversion for $id");
    }
}
foreach ($request['cases'] as $case) {
    $query = $case['query'];
    $lang = $case['lang'];
    $result = [];
    try {
        $result['parse'] = MeasureQuery::parse($query, $lang);
    } catch (InvalidArgumentException) {
        $result['parse'] = 'InvalidArgumentException';
    }
    if ($case['search']) {
        $result['hits'] = PageSearch::find($request['pages'][$lang], $query, $lang);
    }
    $results[] = $result;
}
$explanations = [];
$planets = [];
$attributions = [];
$search = new ReflectionMethod(PageHttp::class, 'search');
$edition = str_repeat('a', 64);
foreach (['fr', 'en'] as $lang) {
    $pages = $request['pages'][$lang];
    $urls = array_column($pages, 'url', 'id');
    $full = PageSearch::lookup($pages, 'monument >= 299 m', $lang);
    $wide = PageSearch::lookup($pages, 'monument >= 1 m', $lang);
    $dated = PageSearch::lookup($pages, 'monument > 300 m @ 2020-06-14', $lang);
    $withdrawn = $pages;
    $withdrawn['monument-approximate']['sources'] = [];
    $withdrawn['monument-attributed']['sources'] = [];
    $withdrawn['monument-conflicting']['sources'] = [array_merge($pages['monument-high']['sources'][0], ['id'=>'s2'])];
    $restricted = PageSearch::lookup($withdrawn, 'monument >= 299 m', $lang);
    $query = 'monument >= 299 m';
    $requested = $lang . '-ca';
    [$first, $cursor, $details] = $search->invoke(null, $pages, $query, ['limit'=>'1'], $edition, $requested);
    [$second, , $continued] = $search->invoke(
        null, $pages, 'monument >= 29 900 cm', ['limit'=>'1', 'cursor'=>$cursor], $edition, $requested
    );
    $rejected = [];
    foreach ([
        [$query, str_repeat('b', 64), $requested],
        [$query . ' @ 2020-06-15', $edition, $requested],
        [$query, $edition, $lang],
    ] as [$changedQuery, $changedEdition, $changedLanguage]) {
        try {
            $search->invoke(null, $pages, $changedQuery, ['limit'=>'1', 'cursor'=>$cursor], $changedEdition, $changedLanguage);
        } catch (DomainException $error) {
            $rejected[] = $error->getCode();
        }
    }
    $flood = [];
    for ($i = 24; $i >= 0; --$i) {
        $flood[sprintf('subject-%02d', $i)] = $pages['monument-approximate'];
    }
    $record = $request['raw'][$lang];
    $before = PageLibrary::build(['catalog'=>[$record['id']=>$record]], $requested, false);
    $record['sources'][1]['held'] = true;
    $after = PageLibrary::build(['catalog'=>[$record['id']=>$record]], $requested, false);
    $bridge = $lang === 'fr' ? 'pont' : 'bridge';
    $ambiguousQuery = "$bridge ≥ 50 000.000000000000001 mm @ 2024-02-29";
    $ambiguous = PageSearch::lookup($pages, $ambiguousQuery, $lang);
    $explanations[$lang] = [
        'full'=>$full, 'wide'=>$wide, 'dated'=>$dated, 'restricted'=>$restricted,
        'first'=>$first, 'second'=>$second, 'details'=>$details, 'continued'=>$continued, 'rejected'=>$rejected,
        'plain'=>PageSearch::lookup($pages, 'notes', $lang),
        'ambiguous'=>$ambiguous,
        'clarification'=>WikiHtml::render(null, $urls, $lang, $ambiguousQuery, [], $ambiguous),
        'above'=>PageSearch::lookup($pages, 'monument > 999 m', $lang),
        'later'=>PageSearch::lookup($pages, 'monument original > 399 m @ 2020-06-14', $lang),
        'river'=>PageSearch::lookup($pages, 'river length < 3 km @ 2024-02-29', $lang),
        'bounded'=>PageSearch::lookup($flood, $query, $lang),
        'empty'=>PageSearch::lookup([], $query, $lang),
        'before'=>PageSearch::lookup($before['pages'], $query, $lang),
        'after'=>PageSearch::lookup($after['pages'], $query, $lang),
        'editionsChanged'=>$before['edition'] !== $after['edition'],
        'html'=>WikiHtml::render(null, $urls, $lang, $query, $first, $details),
    ];

    $planet = $request['rawPlanet'][$lang];
    $queryHead = $lang === 'fr' ? 'planète rayon moyen volumétrique' : 'planet volumetric mean radius';
    $query = "$queryHead >= 6 371 km";
    $attributions[$lang] = PageSearch::lookup($request['attributedPages'][$lang], "$queryHead > 1 km", $lang);
    [$first, $cursor, $details] = $search->invoke(null, $pages, $query, ['limit'=>'1'], $edition, $requested);
    [$second, , $continued] = $search->invoke(
        null, $pages, "$queryHead ≥ 6371000000 mm", ['limit'=>'1', 'cursor'=>$cursor], $edition, $requested
    );
    $rejected = null;
    try {
        $search->invoke(null, $pages, "$queryHead > 6371000 m", ['limit'=>'1', 'cursor'=>$cursor], $edition, $requested);
    } catch (DomainException $error) {
        $rejected = $error->getCode();
    }

    $before = PageLibrary::build(['catalog'=>[$planet['id']=>$planet]], $requested, false);
    $planet['sources'][1]['held'] = true;
    $after = PageLibrary::build(['catalog'=>[$planet['id']=>$planet]], $requested, false);
    $planets[$lang] = [
        'first'=>$first, 'second'=>$second, 'details'=>$details, 'continued'=>$continued, 'rejected'=>$rejected,
        'before'=>PageSearch::lookup($before['pages'], $query, $lang),
        'after'=>PageSearch::lookup($after['pages'], $query, $lang),
        'editionsChanged'=>$before['edition'] !== $after['edition'],
        'dated'=>PageSearch::lookup($pages, "$query @ 2020-06-30", $lang),
        'datedBefore'=>PageSearch::lookup($before['pages'], "$query @ 2020-06-30", $lang),
        'datedAfter'=>PageSearch::lookup($after['pages'], "$query @ 2020-06-30", $lang),
        'html'=>WikiHtml::render(null, $urls, $lang, $query, $first, $details),
    ];
}
echo json_encode(compact('results', 'explanations', 'planets', 'attributions'), JSON_THROW_ON_ERROR);
"""


def fact(title, value, *, status="documented", refs=("s1",)):
    return {"title": title, "value": value, "status": status, "refs": list(refs)}


def page(identifier, kind, lang, *facts, title=None):
    return {
        "id": identifier,
        "subject_id": identifier,
        "url": f"/{lang}/wiki/{identifier}?lang={lang}-ca",
        "lang": lang,
        "title": title or identifier.replace("-", " "),
        "technical": {"type": kind},
        "sources": [SOURCE],
        "body": [{"kind": "facts", "key": "facts",
                  "items": [dict(row, lang=row.get("lang", lang)) for row in facts]}],
    }


def planet_label(lang):
    return "Rayon moyen volumétrique" if lang == "fr" else "Volumetric mean radius"


def attribution_fixtures(lang):
    fr = lang == "fr"
    label = planet_label(lang)
    marker = "selon" if fr else "according to"
    source = f"{marker} {SOURCE['title']}"
    value = "7\u202f000,500" if fr else "7\u202f000.500"
    other_property = "Diamètre moyen volumétrique" if fr else "Volumetric mean diameter"
    kind = "Planète" if fr else "Planet"
    statements = {
        "bare": fact(f"{label} {source}", f"{value} km"),
        "comma": fact(f"{label},\u00a0{source} (km)", value),
        "parentheses": fact(f"{label} ({source})", f"{value} km"),
        "outer-unit": fact(f"{label}, ({source} (2020, rev. 2)) (km)", 7000.5),
        "inner-unit": fact(f"{label} ({source} (km))", value),
        "early-unit": fact(f"{label} (km), {source}", value, status="disputed"),
        "wrong-property": fact(f"{other_property}, {source} (km)", value),
        "empty-source": fact(f"{label}, {marker} (km)", f"{value} km"),
        "empty-parentheses": fact(f"{label} ({marker} ) (km)", value),
        "unreadable-source": fact(f"{label}, {source} (km)", value, refs=("s2",)),
    }
    pages = {name: page(name, kind, lang, item) for name, item in statements.items()}
    pages["early-unit"]["body"][0]["items"].append(dict(fact(label, "2 km"), lang=lang))
    return pages


def planet_fixtures(lang):
    fr = lang == "fr"
    label = planet_label(lang)
    kind = "Planète" if fr else "Planet"
    value = "6 371,000 km" if fr else "6 371.000 km"
    radius = fact(label, value)
    since = "depuis" if fr else "since"
    rows = [
        page("planet-edge", kind, lang, radius, title="Planète indigo" if fr else "Planet Indigo"),
        page("planet-precise", kind, lang,
             fact(f"{label} {since} 2020-06", "6\u202f371.000000000000000001 km")),
        page("planet-future", kind, lang, fact(f"{label} {since} 9999", value)),
        page("planet-no-reference", kind, lang, fact(label, value, refs=())),
        page("planet-hidden-source", kind, lang, fact(label, value, refs=("s2",))),
        page("planet-related", kind, lang, dict(radius, target="planet-edge")),
        page("planet-unitless", kind, lang, fact(label, "6 371,000")),
        page("planet-estimated", kind, lang, fact(label, value, status="estimated")),
        page("planet-conflicting", kind, lang, radius, fact(label, "7 000 km")),
        page("planet-disputed", kind, lang, radius, fact(label, "6 100–6 500 km", status="disputed")),
        page("dwarf", "Planète naine" if fr else "Dwarf planet", lang, radius),
        page("moon", "Lune" if fr else "Moon", lang, radius),
        page("planet-other-labels", kind, lang, *[
            fact(other, value) for other in (
                ("Rayon", "Rayon moyen", "Rayon équatorial", "Diamètre moyen volumétrique") if fr else
                ("Radius", "Mean radius", "Equatorial radius", "Volumetric mean diameter")
            )
        ]),
    ]
    included = page("planet-included", kind, lang)
    included["body"] = [{"kind": "include_page", "key": "included", "children": rows[0]["body"]}]
    return {row["id"]: row for row in [*rows, included]}


def fixtures(lang):
    fr = lang == "fr"
    height = "Hauteur totale" if fr else "Total height"
    length = "Longueur totale" if fr else "Total length"
    altitude = "Altitude" if fr else "Elevation"
    depth = "Profondeur maximale" if fr else "Maximum depth"
    dated = f"{height} {'depuis' if fr else 'since'}"
    current = f"{dated} 2020"
    original = "Hauteur d’origine" if fr else "Original height"
    bridge = "Pont" if fr else "Bridge"
    building = "Bâtiment" if fr else "Building"
    tower = "Tour" if fr else "Tower"
    monument = "Monument historique" if fr else "Historic monument"
    comparison = fact(current, "301 m")
    pages = [
        page("monument-low", "Monument", lang, fact(current, "299 m")),
        page("monument-edge", monument, lang, fact(current, "0,3000 km" if fr else "0.3000 km")),
        page("monument-high", "Monument", lang, fact(f"{dated} 2020-06-15", "0.301 km"),
             fact(f"{original} {'en' if fr else 'in'} 2015", "350 m"),
             fact(f"{dated} 9999-12-31", "404 m")),
        page("monument-original", "Monument", lang,
             dict(fact("Original height in 2010", "0.32 km"), lang="en"),
             dict(fact("Original height in 9999", "401 m"), lang="en")),
        page("monument-future", "Monument", lang, fact(f"{dated} 9999-12-31", "950 m")),
        page("monument-undated", "Monument", lang, fact(height, "915 m")),
        page("monument-attributed", "Monument", lang,
             fact(current + (" selon le relevé" if fr else " according to the survey"), "950 m")),
        page("monument-unknown", "Monument", lang, fact(current, None, status="unknown")),
        page("monument-disputed", "Monument", lang, fact(current, "301 m", status="disputed")),
        page("monument-competing", "Monument", lang, comparison,
             fact(current, "290 m", status="disputed")),
        page("monument-range", "Monument", lang, comparison, fact(current, "290–310 m", status="disputed")),
        page("monument-conflicting", "Monument", lang, comparison, fact(current, "310 m")),
        page("monument-approximate", "Monument", lang,
             dict(fact(current, "302 m", status="estimated"), reason="Synthetic internal note")),
        page("monument-qualified", "Monument", lang,
             fact(f"{dated} 2020-06", "environ 303 m" if fr else "about 303 m")),
        page("monument-interval", "Monument", lang, fact(current, "298–312 m")),
        page("monument-no-reference", "Monument", lang, fact(current, "950 m", refs=())),
        page("monument-missing-source", "Monument", lang, fact(current, "950 m", refs=("s2",))),
        page("monument-partial-source", "Monument", lang, fact(current, "951 m", status="estimated", refs=("s1", "s2"))),
        page("monument-linked-fact", "Monument", lang,
             dict(fact(current, "950 m", status="estimated"), target="monument-high")),
        page("monument-feet", "Monument", lang, fact(current, "950 ft")),
        page("monument-width", "Monument", lang,
             fact("Largeur totale depuis 2020" if fr else "Total width since 2020", "950 m")),
        page("building", building, lang, fact(height, "310 m")),
        page("building-exact-decimal", building, lang, fact(height, "310.000000000000000001 m")),
        page("building-without-height", building, lang, fact(length, "450 m")),
        page("tower", tower, lang, fact(height, "0.301 km"), fact(original, "329 m")),
        page("tower-museum", "Musée de la tour" if fr else "Tower museum", lang, fact(height, "310 m")),
        page("mountain", "Montagne" if fr else "Mountain", lang, fact(altitude, "1.25 km")),
        page("mountain-wrong-dimension", "Montagne" if fr else "Mountain", lang, fact(length, "2 km")),
        page("river", "Rivière" if fr else "River", lang, fact(length, "2.5 km")),
        page("river-wrong-dimension", "Rivière" if fr else "River", lang, fact(depth, "4 km")),
        page("bridge-long", bridge, lang, fact(length, "2 km"), fact(height, "50 m")),
        page("bridge-tall", bridge, lang, fact(length, "80 m"), fact(height, "0.2 km")),
        page("bridge-model", "Maquette de pont" if fr else "Bridge model", lang,
             fact(length, "3 km"), fact(height, "1 km")),
        page("tunnel", "Tunnel", lang, fact(length, "0.75 km")),
        page("lake", "Lac" if fr else "Lake", lang, fact(depth, "75 m")),
        page("lake-average", "Lac" if fr else "Lake", lang,
             fact("Profondeur moyenne" if fr else "Average depth", "80 m")),
        page("lake-length", "Lac" if fr else "Lake", lang, fact(length, "2 km")),
        page("ordinary", "Carnet" if fr else "Notebook", lang,
             title="Carnet azur" if fr else "Azure notebook"),
    ]
    catalogue = {item["id"]: item for item in pages}
    conflict = catalogue["monument-conflicting"]
    conflict["sources"].append({"id": "s2", "title": "Synthetic second measurement note"})
    conflict["body"][0]["items"][1]["refs"] = ["s2"]
    high = catalogue["monument-high"]
    high["body"] = [{"kind": "section", "key": "dimensions", "children": high["body"]}]
    containing = page("containing-monument", "Monument", lang)
    containing["body"] = [{
        "kind": "include_page", "key": "included-monument", "target": high["id"],
        "children": [dict(high["body"][0], key="included-monument~dimensions",
                          children=[dict(high["body"][0]["children"][0], key="included-monument~facts"),
                                    dict(catalogue["monument-qualified"]["body"][0], key="included-monument~estimate")])],
    }]
    containing["sources"] = [SOURCE]
    catalogue[containing["id"]] = containing
    catalogue["ordinary"]["body"].append({
        "kind": "paragraph", "key": "notes", "lang": lang,
        "text": "Croquis indigo" if fr else "Indigo sketch",
    })
    return catalogue | planet_fixtures(lang)


def comparison_cases():
    cases = []

    def add(lang, query, parsed, hits=None):
        cases.append({
            "lang": lang, "query": query, "parse": parsed,
            "search": hits is not None, "hits": hits,
        })

    def measure(lang, query, category, prop, op, metres, hits=None, *, scope="current", date=None):
        add(lang, query, {
            "category": category, "property": prop, "operator": op,
            "metres": metres, "scope": scope, "asOf": date,
            **({"subtype": "riviere"} if query.startswith("rivière ") else {}),
        }, hits)

    high = {"monument-high": "301"}
    edge = {"monument-edge": "300"}
    low = {"monument-low": "299"}
    for lang, building, centimetres, millimetres, sep in (
        ("en", "building height", "centimeters", "millimetres", "."),
        ("fr", "bâtiment hauteur", "centimètres", "millimètres", ","),
    ):
        precise = {"building-exact-decimal": "310.000000000000000001"}
        exact = {"building": "310"}
        for op, value, unit, threshold, hits in (
            (">", "31 000", centimetres, "310", precise),
            ("<=", "310 000", millimetres, "310", exact),
            (">=", f"31 000{sep}0000000000000001", "cm", precise["building-exact-decimal"], precise),
            ("<", f"310 000{sep}000000000000001", "mm", precise["building-exact-decimal"], exact),
            (">", f"310 000{sep}000000000000001", "mm", precise["building-exact-decimal"], {}),
            (">", f"0{sep}01", "cm", "0.0001", exact | precise),
            (">", f"0{sep}001", "mm", "0.000001", exact | precise),
            (">", f"000{sep}000", "mm", "0", exact | precise),
        ):
            measure(lang, f"{building} {op} {value} {unit}", "building", "height", op, threshold, hits)
    for lang, rows in (
        ("en", [
            ("monument > 300 m", ">", "300", high),
            ("monuments height >= 0.3000 km", ">=", "300", edge | high),
            ("monument current height < 300 metres", "<", "300", low),
            ("monument height current <= 300 meters", "<=", "300", low | edge),
            ("monument > 301 m", ">", "301", {}),
            ("monument ≥ 301.000000000000000001 m", ">=", "301.000000000000000001", {}),
            ("monument >= 0.300999999999999999999 km", ">=", "300.999999999999999999", high),
        ]),
        ("fr", [
            ("monument > 300 m", ">", "300", high),
            ("monuments hauteur actuelle ≥ 0,3 kilomètre", ">=", "300", edge | high),
            ("monument actuel hauteur < 300 mètres", "<", "300", low),
            ("MONUMENT HAUTEUR ≤ 0300,000 m", "<=", "300", low | edge),
            ("monument < 299 m", "<", "299", {}),
            ("monument hauteur >= 301,000 m", ">=", "301", high),
        ]),
    ):
        for query, op, metres, hits in rows:
            measure(lang, query, "monument", "height", op, metres, hits)

    for lang, original_query, original_below, dated_query in (
        ("en", "monument original > 0.3 km", "monument height original <= 320 m",
         "monument height > 300 m"),
        ("fr", "monument hauteur d’origine > 0,3 km", "monument à l’origine hauteur ≤ 320 m",
         "monument hauteur > 300 m"),
    ):
        measure(lang, original_query, "monument", "height", ">", "300",
                {"monument-high": "350", "monument-original": "320"}, scope="original")
        measure(lang, original_below, "monument", "height", "<=", "320",
                {"monument-original": "320"}, scope="original")
        for date, hits in (("2020-06-14", {}), ("2020-06-15", high), ("2020-06-16", high)):
            measure(lang, f"{dated_query} @ {date}", "monument", "height", ">", "300", hits, date=date)
        for date, hits in (("2009-12-31", {}), ("2010-01-01", {"monument-original": "320"})):
            measure(lang, f"{original_query} @ {date}",
                    "monument", "height", ">", "300", hits, scope="original", date=date)

    for lang, rows in (
        ("en", [
            ("building height > 310 m", "building", "height", ">", "310",
             {"building-exact-decimal": "310.000000000000000001"}),
            ("building height <= 310 m", "building", "height", "<=", "310", {"building": "310"}),
            ("tower height >= 301 m", "tower", "height", ">=", "301", {"tower": "301"}),
            ("mountain elevation ≥ 1 250 m", "mountain", "elevation", ">=", "1250", {"mountain": "1250"}),
            ("river length > 2 kilometers", "river", "length", ">", "2000", {"river": "2500"}),
            ("bridge length >= 2km", "bridge", "length", ">=", "2000", {"bridge-long": "2000"}),
            ("bridge height > 50 meters", "bridge", "height", ">", "50", {"bridge-tall": "200"}),
            ("bridge height ≤ 50 m", "bridge", "height", "<=", "50", {"bridge-long": "50"}),
            ("tunnel length < 1 kilometre", "tunnel", "length", "<", "1000", {"tunnel": "750"}),
            ("lake depth >= 75 m", "lake", "depth", ">=", "75", {"lake": "75"}),
            ("lake depth > 75 m", "lake", "depth", ">", "75", {}),
        ]),
        ("fr", [
            ("bâtiment hauteur ≥ 310 m", "building", "height", ">=", "310",
             {"building": "310", "building-exact-decimal": "310.000000000000000001"}),
            ("tour hauteur > 0,3 km", "tower", "height", ">", "300", {"tower": "301"}),
            ("montagne altitude ≥ 1\u202f250 mètres", "mountain", "elevation", ">=", "1250", {"mountain": "1250"}),
            ("rivière longueur > 2 kilomètres", "river", "length", ">", "2000", {"river": "2500"}),
            ("pont longueur >= 2 km", "bridge", "length", ">=", "2000", {"bridge-long": "2000"}),
            ("pont hauteur > 50 m", "bridge", "height", ">", "50", {"bridge-tall": "200"}),
            ("pont longueur ≤ 80 m", "bridge", "length", "<=", "80", {"bridge-tall": "80"}),
            ("tunnel longueur <= 0,75 km", "tunnel", "length", "<=", "750", {"tunnel": "750"}),
            ("lac profondeur ≥ 0,075 km", "lake", "depth", ">=", "75", {"lake": "75"}),
            ("lac profondeur > 75 m", "lake", "depth", ">", "75", {}),
        ]),
    ):
        for query, category, prop, op, metres, hits in rows:
            measure(lang, query, category, prop, op, metres, hits)

    measure("en", "tower original height > 325 m", "tower", "height", ">", "325",
            {"tower": "329"}, scope="original")
    measure("fr", "tour hauteur d’origine > 325 m", "tower", "height", ">", "325",
            {"tower": "329"}, scope="original")
    measure("en", "bridge > 100 m", "bridge", None, ">", "100")
    measure("fr", "pont ≥ 0,1 km @ 2024-02-29", "bridge", None, ">=", "100", date="2024-02-29")
    measure("en", "bridge height above 5 000 centimetres", "bridge", "height", ">", "50",
            {"bridge-tall": "200"})
    measure("fr", "pont hauteur d’au plus 50 000 millimètres", "bridge", "height", "<=", "50",
            {"bridge-long": "50"})
    measure("en", "river length < 3 km @ 2024-02-29", "river", "length", "<", "3000", date="2024-02-29")

    for lang, noun, rounded, boundary, wrong in (
        ("en", "planet", "6 371.000", "6 371.000000000000000001", ("radius", "mean radius", "diameter")),
        ("fr", "planète", "6 371,000", "6 371,000000000000000001", ("rayon", "rayon moyen", "diamètre")),
    ):
        query = f"{noun} {planet_label(lang).lower()}"
        edge = {"planet-edge": "6371000"}
        precise = {"planet-precise": "6371000.000000000000001"}
        prop = "volumetric_mean_radius"
        measure(lang, f"{query} ≥ {rounded} km", "planet", prop, ">=", "6371000", edge | precise)
        measure(lang, f"{query} > {rounded} km", "planet", prop, ">", "6371000", precise)
        measure(lang, f"{query} > {boundary} km", "planet", prop, ">", precise["planet-precise"], {})
        measure(lang, f"{query} ≤ 6371000 m", "planet", prop, "<=", "6371000", edge)
        measure(lang, f"{query} > 1 km @ 2020-05-31", "planet", prop, ">", "1000", {}, date="2020-05-31")
        measure(lang, f"{query} > 1 km @ 2020-06-01", "planet", prop, ">", "1000", precise, date="2020-06-01")
        add(lang, noun, None)
        add(lang, query, None)
        add(lang, f"{noun} indigo", None, {"planet-edge": None})
        add(lang, f"{noun} > 1 km", INVALID_UNIT)
        for label in wrong:
            add(lang, f"{noun} {label} > 1 km", INVALID_UNIT)
        add(lang, f"{query} > 1 mi", INVALID_UNIT)

    for lang, queries in (
        ("en", ("monument > 300 ft", "bridge length <= 2 mi", "lake depth > 5 m²", "river length > 3 km/h",
                "bridge length > 2 cm²", "bridge height > 1e3 cm", "bridge length over .5 mm",
                "bridge length > 1,000.2 mm", "bridge height >= 1 00 cm", "bridge height = 5 cm")),
        ("fr", ("monument > 300 pieds", "pont hauteur ≥ 2 cmm", "lac profondeur > 5 m³", "tunnel longueur > 3 kg",
                "pont longueur > 5 mm/s", "pont hauteur > -2 mm", "pont hauteur de plus de ,5 cm",
                "pont hauteur > 2 cm @ 2024-02-30", "pont hauteur > 2", "pont longueur et hauteur > 2 cm")),
    ):
        for query in queries:
            add(lang, query, INVALID_UNIT)

    for lang, title, passage, plain_queries in (
        ("en", "Azure notebook", "indigo sketch", ("bridge", "bridge height", "Bridge over 42nd Street", "300 m", "indigo > azure")),
        ("fr", "Carnet azur", "croquis indigo", ("pont", "tour hauteur", "300 mètres", "indigo > azur")),
    ):
        add(lang, title, None, {"ordinary": None})
        add(lang, passage, None, {"ordinary": None})
        add(lang, "", None, {})
        for query in plain_queries:
            add(lang, query, None)

    return cases


def raw_article(lang):
    policy = {"read": True, "reference": True, "quote": False, "export": True, "revoked": False,
              "attribution": "Synthetic test data"}
    return {
        "id": "synthetic-monument", "slug": "synthetic-monument", "type": "Monument", "kind": "subject",
        "title": "Synthetic & monument", "lang": lang, "revision": 1, "published": True, "allowed": True,
        "lead": "Synthetic article.", "leadRefs": ["s1"], "sections": [], "relations": [], "policy": policy,
        "sources": [
            dict(SOURCE, url="https://example.invalid/synthetic-a", locator="", policy=policy),
            {"id": "s2", "title": "Synthetic estimate & note", "url": "https://example.invalid/synthetic-b",
             "locator": "", "policy": policy, "researchCase": "synthetic-addition"},
        ],
        "facts": [
            {"label": "Hauteur totale depuis 2020" if lang == "fr" else "Total height since 2020",
             "value": "303 m", "status": "estimated", "reason": "", "refs": ["s2"]},
        ],
    }


def payload():
    numeric = {"small": (1e-5, "0.00001"), "tiny": (1.001e-5, "0.00001001"),
               "large": (1.25001e20, "125001000000000000000"),
               "near": (310.00000000000006, "310.00000000000006")}
    raw_planets = {}
    for lang in ("fr", "en"):
        planet = raw_article(lang)
        planet.update(id="synthetic-planet", slug="synthetic-planet", title="Synthetic planet", type="Planète")
        planet["facts"][0].update(label=planet_label(lang), status="documented",
                                  value="6 371,000 km" if lang == "fr" else "6 371.000 km")
        raw_planets[lang] = planet
    return {"pages": {lang: fixtures(lang) for lang in ("fr", "en")}, "cases": comparison_cases(),
            "raw": {lang: raw_article(lang) for lang in ("fr", "en")},
            "rawPlanet": raw_planets,
            "attributedPages": {lang: attribution_fixtures(lang) for lang in ("fr", "en")},
            "numeric": {name: decimal for name, (_, decimal) in numeric.items()},
            "numericPages": {name: page(name, "Tower", "en", fact("Height (m)", value))
                             for name, (value, _) in numeric.items()}}


def check_results(cases, results):
    assert isinstance(results, list) and len(results) == len(cases), results
    for case, result in zip(cases, results):
        label = f"{case['lang']} {case['query']!r}"
        assert result["parse"] == case["parse"], (label, case["parse"], result["parse"])
        if not case["search"]:
            continue
        hits = {}
        for hit in result["hits"]:
            identifier = hit["id"]
            assert identifier not in hits, (label, "duplicate hit", identifier)
            for field in ("id", "title", "type", "context", "anchor", "reason"):
                assert isinstance(hit[field], str), (label, field, hit)
            if case["parse"] is None:
                hits[identifier] = None
            else:
                metres = hit["measurement"]["metres"]
                assert isinstance(metres, str), (label, identifier, metres)
                hits[identifier] = metres
        assert hits == case["hits"], (label, case["hits"], hits)


def check_explanations(results):
    def indexed(result):
        explanations = result["comparisonExplanations"]
        keys = [(item["id"], item["code"]) for item in explanations["items"]]
        assert [identifier for identifier, _ in keys] == sorted(identifier for identifier, _ in keys), keys
        return dict(zip(keys, explanations["items"]))

    for lang, result in results.items():
        full = result["full"]
        assert [hit["id"] for hit in full["hits"]] == ["monument-edge", "monument-high", "monument-low"]
        explanations = indexed(full)
        expected = {
            ("monument-approximate", "approximate"),
            ("monument-qualified", "approximate"),
            ("monument-interval", "approximate"),
            ("monument-competing", "disputed"),
            ("monument-disputed", "disputed"),
            ("monument-range", "disputed"),
            ("monument-conflicting", "conflicting"),
            ("monument-future", "after_cutoff"),
            ("monument-high", "after_cutoff"),
            ("monument-undated", "missing_date"),
            ("monument-attributed", "attributed"),
        }
        assert explanations.keys() == expected, explanations.keys()
        assert len(full["comparisonExplanations"]["items"]) == len(expected)
        assert indexed(result["wide"]) == explanations
        assert result["above"]["hits"] == [] and result["above"]["comparison"]["comparable"]
        assert indexed(result["above"]) == explanations
        conflict = explanations["monument-conflicting", "conflicting"]["evidence"]
        assert [item["originalValue"] for item in conflict] == ["301 m", "310 m"]
        assert [item["sources"][0]["id"] for item in conflict] == ["s1", "s2"]
        approx = explanations["monument-approximate", "approximate"]
        assert approx["reason"] == ("La valeur publiée est approximative." if lang == "fr"
                                    else "The published value is approximate.")
        [evidence] = approx["evidence"]
        assert evidence == {
            "anchor": "facts", "originalLabel": "Hauteur totale depuis 2020" if lang == "fr" else "Total height since 2020",
            "originalValue": "302 m", "language": lang, "validFrom": "2020", "status": "estimated",
            "sources": [SOURCE], "url": f"/{lang}/wiki/monument-approximate?lang={lang}-ca#facts",
            "conditions": {"datePrecision": "year", "qualifiers": ["approximate"]},
        }, evidence
        dated = indexed(result["dated"])
        day = next(item for entry in result["dated"]["comparisonExplanations"]["items"]
                   if entry["id"] == "monument-high" and entry["code"] == "after_cutoff"
                   for item in entry["evidence"] if item["originalValue"] == "0.301 km")
        assert day["validFrom"] == "2020-06-15" and day["conditions"]["datePrecision"] == "day"
        assert dated["monument-qualified", "approximate"]["evidence"][0]["validFrom"] == "2020-06"
        assert dated["monument-undated", "missing_date"]["evidence"][0]["validFrom"] is None
        later = indexed(result["later"])
        assert later["monument-original", "after_cutoff"]["evidence"][0]["language"] == "en"
        assert later["monument-original", "after_cutoff"]["evidence"][0]["validFrom"] == "9999"
        assert indexed(result["river"])["river", "missing_date"]["evidence"][0]["validFrom"] is None
        restricted = indexed(result["restricted"])
        assert restricted.keys() == expected - {
            ("monument-approximate", "approximate"), ("monument-conflicting", "conflicting"),
            ("monument-attributed", "attributed"),
        }
        assert "monument-conflicting" in {hit["id"] for hit in result["restricted"]["hits"]}
        assert result["first"] == full["hits"][:1] and result["second"] == full["hits"][1:2]
        assert result["details"] == result["continued"]
        assert result["rejected"] == [409, 400, 400]
        assert "comparisonExplanations" not in result["plain"]
        ambiguous = result["ambiguous"]
        assert ambiguous["hits"] == [] and "comparisonExplanations" not in ambiguous
        assert ambiguous["comparison"] == {
            "category": "bridge", "property": None, "operator": ">=",
            "metres": "50.000000000000000001", "scope": "current", "asOf": "2024-02-29",
        }
        bridge = "pont" if lang == "fr" else "bridge"
        properties = ("longueur", "hauteur") if lang == "fr" else ("length", "height")
        amount = "50,000000000000000001" if lang == "fr" else "50.000000000000000001"
        assert ambiguous["choices"] == [
            {"property": prop, "query": f"{bridge} {label} >= {amount} m @ 2024-02-29"}
            for prop, label in zip(("length", "height"), properties)
        ]
        labels = ("Longueur du pont", "Hauteur du pont") if lang == "fr" else ("Bridge length", "Bridge height")
        assert all(label in result["clarification"] for label in labels)
        assert result["empty"]["comparisonExplanations"] == {"items": [], "truncated": False}
        assert not result["empty"]["comparison"]["comparable"]
        assert result["editionsChanged"] and result["after"]["comparisonExplanations"]["items"] == []
        public = indexed(result["before"])["synthetic-monument", "approximate"]["evidence"][0]
        assert public["sources"] == [
            {"id": "synthetic-monument:1:s2", "title": "Synthetic estimate & note"}
        ]
        assert public["url"].endswith(f"?lang={lang}-ca#facts")
        bounded = result["bounded"]["comparisonExplanations"]
        assert bounded["truncated"] and [item["id"] for item in bounded["items"]] == [
            f"subject-{i:02}" for i in range(20)
        ]
        html = result["html"]
        assert ("Mesures écartées de la comparaison" if lang == "fr" else
                "Measurements excluded from the comparison") in html
        assert approx["reason"] in html and "Synthetic internal note" not in html
        assert f'href="{evidence["url"]}"' in html


def check_planets(results):
    for lang, result in results.items():
        [first], [second] = result["first"], result["second"]
        assert first["id"] == "planet-edge" and second["id"] == "planet-precise"
        assert result["details"] == result["continued"]
        assert result["rejected"] == 400
        explanations = result["details"]["comparisonExplanations"]["items"]
        assert {(item["id"], item["code"]) for item in explanations} == {
            ("planet-conflicting", "conflicting"), ("planet-disputed", "disputed"),
            ("planet-estimated", "approximate"), ("planet-future", "after_cutoff"),
        }
        missing_date = next(item for item in result["dated"]["comparisonExplanations"]["items"]
                            if item["id"] == "planet-edge")
        assert missing_date["code"] == "missing_date" and missing_date["evidence"][0]["validFrom"] is None
        [before] = result["before"]["hits"]
        assert before["measurement"] == {
            "originalLabel": planet_label(lang),
            "originalValue": "6 371,000 km" if lang == "fr" else "6 371.000 km",
            "metres": "6371000", "property": "volumetric_mean_radius", "scope": "current",
            "validFrom": None, "language": lang,
            "sources": [{"id": "synthetic-planet:1:s2", "title": "Synthetic estimate & note"}],
        }, before
        assert result["editionsChanged"] and not result["after"]["comparison"]["comparable"]
        assert result["after"]["hits"] == [] and result["after"]["comparisonExplanations"]["items"] == []
        [excluded] = result["datedBefore"]["comparisonExplanations"]["items"]
        assert excluded["code"] == "missing_date"
        assert result["datedAfter"]["comparisonExplanations"]["items"] == []
        assert f'{"Planètes" if lang == "fr" else "Planets"} · {planet_label(lang)}' in result["html"]


def check_attributions(results, pages):
    expected = {"bare", "comma", "parentheses", "outer-unit", "inner-unit", "early-unit"}
    for lang, result in results.items():
        [strict] = result["hits"]
        assert strict["id"] == "early-unit" and strict["measurement"]["metres"] == "2000", strict
        explanations = result["comparisonExplanations"]
        assert not explanations["truncated"]
        items = explanations["items"]
        assert len(items) == len(expected) and {item["id"] for item in items} == expected, items
        reason = ("Cette mesure est attribuée à une source précise." if lang == "fr"
                  else "This measurement is attributed to a specific source.")
        for item in items:
            assert item["code"] == "attributed" and item["reason"] == reason, item
            [evidence] = item["evidence"]
            original = pages[lang][item["id"]]["body"][0]["items"][0]
            assert evidence["originalLabel"] == original["title"], evidence
            assert evidence["originalValue"] == original["value"], evidence
            assert type(evidence["originalValue"]) is type(original["value"]), evidence
            assert evidence["sources"] == [SOURCE] and evidence["language"] == lang, evidence


def main():
    request = payload()
    response = subprocess.run(
        ["php", "-r", PHP],
        cwd=APP,
        input=json.dumps(request, ensure_ascii=False),
        capture_output=True,
        encoding="utf-8",
        timeout=15,
    )
    if response.returncode:
        raise SystemExit(response.stderr.strip() or f"PHP exited with status {response.returncode}")
    assert not response.stderr, response.stderr
    cases = request["cases"]
    result = json.loads(response.stdout)
    check_results(cases, result["results"])
    check_explanations(result["explanations"])
    check_planets(result["planets"])
    check_attributions(result["attributions"], request["attributedPages"])
    print("All 68 guided queries recognized in French and English.")
    print(f"{len(cases)} parse cases and {sum(case['search'] for case in cases)} search cases passed.")
    print("Bilingual explanations, source withdrawal, date precision, cursor binding and wiki rendering passed.")
    print("Bilingual attribution punctuation, evidence preservation and strict exclusion passed.")


if __name__ == "__main__":
    main()

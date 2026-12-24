"""Exercise localized article paths and namesake groups."""
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
from urllib.parse import quote, urlsplit


reader = runpy.run_path(str(Path(__file__).with_name("v1-reader.py")))
article, store = reader["article"], reader["store"]
invoke, web_get = reader["invoke"], reader["web_get"]
APP = Path(__file__).resolve().parents[1]


def namesake_group(language):
    bundled_path, = (APP / "catalogue/knowledges").glob(
        "declaration-des-droits-des-etats-unis-de-la-proposition-a-la-ratification-*.json")
    bundled = json.loads(bundled_path.read_text(encoding="utf-8"))["article"]
    subjects = [bundled, article("local-namesake", bundled["title"]), article("unrelated", "Omniscenda")]
    subprocess.run(["php", "-d", "zend.assertions=1", "-d", "assert.exception=1", "-r", r"""
        spl_autoload_register(static function (string $class) use ($argv): void {
            if (str_starts_with($class, 'App\\PrivateV1\\')) {
                require $argv[1] . '/src/' . str_replace('\\', '/', substr($class, 4)) . '.php';
            }
        });
        $lang = $argv[2];
        $catalog = array_column(json_decode(stream_get_contents(STDIN), true, 64, JSON_THROW_ON_ERROR), null, 'id');
        $base = 'déclaration-des-droits-des-états-unis-de-la-proposition-à-la-ratification-1789-1791';
        $qualifier = $lang === 'fr' ? 'homonymie' : 'disambiguation';
        $path = "$base-$qualifier";
        $alias = 'bill-of-rights-namesakes';
        $prior = ['byId'=>['local-namesake'=>$base, 'withdrawn'=>'2026-12-21']];
        $build = static fn(array $prior, array $catalog): array => App\PrivateV1\PageLibrary::build(
            ['catalog'=>$catalog, 'pageRegistry'=>[$lang=>$prior]], $lang, false);

        $library = $build($prior, $catalog);
        $registry = $library['registry'];
        $groupId = $registry['bySlug'][$path];
        assert(preg_match('/\\Agroup-[a-z0-9-]{1,58}\\z/', $groupId) === 1);
        assert($registry['byId']['local-namesake'] === $base);
        assert($registry['bySlug']['omniscenda'] === 'unrelated');
        assert(isset($library['pages']['unrelated'], $library['pages'][$groupId]));
        assert(count($library['pages'][$groupId]['body'][0]['items']) === 2);
        $urls = $library['urls'];
        $chooser = App\PrivateV1\WikiHtml::render($library['pages'][$groupId], $urls, $lang, '', [], ['chooser'=>true]);
        foreach (array_keys($catalog) as $id) {
            if ($id !== 'unrelated') {
                assert(str_contains($chooser, $urls[$id]));
            }
        }
        $home = App\PrivateV1\WikiHtml::render(null, $urls, $lang, '', [], [
            'home'=>[['id'=>'unrelated', 'title'=>'Omniscenda', 'lang'=>$lang, 'context'=>'Objet']],
        ]);
        assert(str_contains($home, $urls['unrelated']));
        assert($build($prior, array_reverse($catalog, true))['registry'] === $registry);

        $collision = $catalog + [$groupId=>array_replace($catalog['unrelated'], [
            'id'=>$groupId, 'slug'=>$groupId, 'title'=>'Other',
        ])];
        $alternative = $build($prior, $collision)['registry'];
        assert($alternative['bySlug'][$path] !== $groupId && $alternative['byId'][$groupId] === 'other');
        assert($build($prior, array_reverse($collision, true))['registry'] === $alternative);

        // Model the pre-fix registry and exercise additive reservation storage.
        $legacy = 'group-' . $path;
        $prior['byId'][$legacy] = $path;
        $prior['aliases'][$alias] = $legacy;
        $prior['groups'][$legacy] = $registry['groups'][$groupId];
        $recovered = $build($prior, $catalog)['registry'];
        assert($recovered['bySlug'][$path] === $groupId && $recovered['aliases'][$alias] === $groupId);
        $state = ['catalog'=>$catalog, 'pageRegistry'=>[$lang=>$prior]];
        App\PrivateV1\PageLibrary::reserve($state);
        $prior = $state['pageRegistry'][$lang];
        assert($build($prior, $catalog)['registry'] === $recovered);

        $withdrawn = $catalog;
        unset($withdrawn['local-namesake']);
        $withdrawn['other'] = array_replace($catalog['unrelated'], ['id'=>'other', 'slug'=>'other', 'title'=>$alias]);
        $remaining = $build($prior, $withdrawn)['registry'];
        assert(!isset($remaining['bySlug'][$path]) && !isset($remaining['aliases'][$alias])
            && !isset($remaining['bySlug'][$alias]));
        assert($build($prior, $catalog)['registry'] === $recovered);

        // A stored move of the canonical group path leaves its old URL as an alias.
        $prior['byId'][$groupId] = 'bill-of-rights-chooser';
        $prior['aliases'][$path] = $groupId;
        $renamed = $build($prior, $catalog)['registry'];
        assert($renamed['bySlug']['bill-of-rights-chooser'] === $groupId && $renamed['aliases'][$path] === $groupId);

        $long = str_repeat('long ', 20) . 'title';
        $edges = App\PrivateV1\PagePaths::build([
            'one'=>['id'=>'one', 'title'=>'Short'], 'two'=>['id'=>'two', 'title'=>'Short'],
            'three'=>['id'=>'three', 'title'=>$long], 'four'=>['id'=>'four', 'title'=>$long],
            'five'=>['id'=>'five', 'title'=>'2026-12-21'], 'six'=>['id'=>'six', 'title'=>'2026-12-21'],
        ], $lang);
        assert($edges['bySlug']['short'] === 'group-short');
        assert(strlen($edges['bySlug'][str_replace(' ', '-', $long)]) === 38);
        assert($edges['bySlug']["2026-12-21-$qualifier"] === "group-2026-12-21-$qualifier");
        assert(!isset($edges['bySlug']['2026-12-21']));
        echo "$lang: library, namesake links, reservations and stable registry verified\n";
        """, str(APP), language], input=json.dumps(subjects), text=True, check=True)


def exercise(home):
    (home / "data").mkdir(mode=0o700)
    (home / "keys").mkdir(mode=0o700)
    reader["connect"](home, initialize=True).close()
    key = home / "keys/founder.key"
    key.write_text("a" * 64, encoding="ascii")
    key.chmod(0o600)
    original = article("legacy", "HTTP 3")
    subjects = [original, article("standard", "HTTP/3"), article("syntax", "HTTP/1.1"),
                article("mark", "///"), article("reserved", "2026/12/21")]
    claims = {"byId": {"legacy": "http-3"}}
    store(home, {"catalog": {a["id"]: a for a in subjects}, "pageRegistry": {"fr": claims, "en": claims}})
    for language in ("fr-ca", "en-gb"):
        routes = set()
        for item in subjects:
            hit, = invoke(home, "R01", {"id": item["id"], "lang": language})["hits"]
            path = urlsplit(hit["url"]).path
            assert path.startswith("/" + language[:2] + "/wiki/") and path.count("/") == 3, hit
            assert hit["title"] == item["title"] and path not in routes
            assert not path.endswith("/2026-12-21") and "%2f" not in path.lower()
            if item is original:
                assert path.endswith("/http-3")
            routes.add(path)
            assert item["title"] in web_get(home, hit["url"])
            assert item["title"] in web_get(home, path + "/technical?lang=" + language)


    # Exercise the actual reader routes with a pre-upgrade reservation.
    base = "déclaration-des-droits-des-états-unis-de-la-proposition-à-la-ratification-1789-1791"
    path, = (APP / "catalogue/knowledges").glob("declaration-des-droits-des-etats-unis-*.json")
    row = json.loads(path.read_bytes())["article"]
    local = article("local-namesake", row["title"])
    project = article("omniscenda", "Omniscenda")
    for lang, suffix in (("fr", "homonymie"), ("en", "disambiguation")):
        slug = f"{base}-{suffix}"
        old_id = "group-" + slug
        registry = {"byId": {local["id"]: base, old_id: slug},
                    "aliases": {"prior-group": old_id},
                    "groups": {old_id: {"slug": slug, "title": row["title"],
                                        "members": [row["id"], local["id"]]}}}
        store(home, {"catalog": {a["id"]: a for a in (project, local)}, "pageRegistry": {lang: registry}})
        root = f"/{lang}/wiki/"
        assert "atlas-explore" in web_get(home, root)
        assert "Omniscenda" in web_get(home, root + "omniscenda")
        assert "Notice synthétique." in web_get(home, root + quote(base))
        assert row["title"] in web_get(home, root + quote(slug))
        assert web_get(home, root + "prior-group", 302) == root + quote(slug)


if __name__ == "__main__":
    for language in ("fr", "en"):
        namesake_group(language)
    with tempfile.TemporaryDirectory() as directory:
        exercise(Path(directory))
    print("Bilingual article paths preserve titles, prior claims and reserved dates.")

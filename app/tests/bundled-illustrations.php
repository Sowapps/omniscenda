<?php

declare(strict_types=1);

use App\PrivateV1\{Application, BundledKnowledge, PageHttp, PageLibrary, PageMedia, PagePackage, ProjectArticle, Store, WikiHtml};
use Symfony\Component\HttpFoundation\Request;

$app = dirname(__DIR__);
$fixture = '/tmp/os-bundled-illustrations-' . bin2hex(random_bytes(8));
$catalogue = "$fixture/catalogue";
$inventory = "$catalogue/illustrations.sha256";
$home = "$fixture/home";

function check(bool $condition, string $message): void
{
    if (!$condition) {
        throw new RuntimeException($message);
    }
}

function png(string $pixel): string
{
    $chunk = static fn(string $tag, string $data): string =>
        pack('N', strlen($data)) . $tag . $data . hash('crc32b', $tag . $data, true);
    return "\x89PNG\r\n\x1a\n" . $chunk('IHDR', pack('NNC5', 1, 1, 8, 2, 0, 0, 0))
        . $chunk('IDAT', gzcompress("\0" . $pixel)) . $chunk('IEND', '');
}

function payload(string $bytes, bool $export): array
{
    return [
        'mime'=>'image/png', 'sha256'=>hash('sha256', $bytes), 'size'=>strlen($bytes),
        'dimensions'=>['width'=>1,'height'=>1], 'bytes'=>base64_encode($bytes),
        'credit'=>['fr'=>'Crédit du test','en'=>'Test credit'], 'license'=>'Fixture use decision', 'export'=>$export,
    ];
}

function figure(array $library, string $id): ?array
{
    foreach ($library['pages'][$id]['body'] ?? [] as $node) {
        if ($node['key'] === 'bundled-illustration') {
            return $node['media'] ?? null;
        }
    }
    return null;
}

function package(array $library, string $id, int $schema = 3): string
{
    return json_encode(PagePackage::make(
        $library['pages'], $library['assets'], 'en', $library['edition'], $id, schema: $schema,
    ), JSON_THROW_ON_ERROR | JSON_UNESCAPED_SLASHES);
}

try {
    foreach (["$fixture/src/PrivateV1", "$catalogue/knowledges", "$catalogue/illustrations", "$home/data", "$home/keys"] as $dir) {
        check(mkdir($dir, 0700, true), 'Cannot create disposable fixture directories.');
    }
    // Relocate only the bundle reader so its fixed installation paths resolve to fixtures.
    require_once "$app/packages/php-service/src/Knowledge/LosslessJsonCodec.php";
    copy("$app/src/PrivateV1/BundledKnowledge.php", "$fixture/src/PrivateV1/BundledKnowledge.php");
    require "$fixture/src/PrivateV1/BundledKnowledge.php";
    if (is_file("$app/vendor/autoload.php")) {
        require "$app/vendor/autoload.php";
    } else {
        spl_autoload_register(static function (string $class) use ($app): void {
            $path = "$app/src/" . str_replace('\\', '/', substr($class, 4)) . '.php';
            if (str_starts_with($class, 'App\\') && is_file($path)) {
                require $path;
            }
        });
    }

    $id = 'article-' . str_repeat('1', 24);
    $other = 'article-' . str_repeat('2', 24);
    $sourceUrl = 'https://example.invalid/fixture';
    $policy = ['read'=>true,'reference'=>true,'quote'=>false,'export'=>true,'revoked'=>false,'attribution'=>'Test'];
    $article = [
        'id'=>$id,'slug'=>$id,'title'=>'Figure fixture','kind'=>'subject','type'=>'Article','lang'=>'en',
        'revision'=>1,'published'=>true,'allowed'=>true,'lead'=>'Independent fixture text.','leadRefs'=>['source'],
        'sections'=>[['heading'=>'Second passage','text'=>'Independent section.','refs'=>['source']]],
        'facts'=>[],'relations'=>[],'policy'=>$policy,
        'sources'=>[['id'=>'source','title'=>'Fixture reference','locator'=>'Page 1','url'=>$sourceUrl,'policy'=>$policy]],
    ];
    $sibling = array_replace($article, ['id'=>$other,'slug'=>$other,'title'=>'Other fixture','sources'=>[
        ['id'=>'source','title'=>'Other reference','locator'=>'Page 1','url'=>'https://example.invalid/other','policy'=>$policy],
    ]]);
    $articles = [$id=>$article, $other=>$sibling];
    $writeArticles = static function () use (&$articles, $catalogue): array {
        $digests = [];
        foreach ($articles as $key => $row) {
            $json = json_encode(['article'=>$row,'versions'=>[],'history'=>[
                ['id'=>$key,'revision'=>$row['revision']],
            ]], JSON_THROW_ON_ERROR);
            file_put_contents("$catalogue/knowledges/$key.json", $json);
            $digests[$key] = hash('sha256', $json);
        }
        file_put_contents("$catalogue/knowledges.sha256", implode('', array_map(
            static fn(string $key, string $hash): string => "$hash  $key.json\n", array_keys($digests), $digests,
        )));
        return $digests;
    };
    $digests = $writeArticles();
    $bytes = png("\xff\x00\x00");
    $attachment = [
        'id'=>$id,'revision'=>1,'digest'=>$digests[$id],'asset'=>'os-test-figure',
        'alt'=>['fr'=>'Un pixel rouge','en'=>'One red pixel'],
        'caption'=>['fr'=>'Légende du test','en'=>'Test caption'],'file'=>payload($bytes, true),
    ];
    $second = array_replace($attachment, ['id'=>$other,'digest'=>$digests[$other],'asset'=>'os-other-figure']);
    $issue = static function (array $first, ?array $second = null) use ($catalogue, $inventory): void {
        $entries = $second === null ? [$first] : [$first, $second];
        $lines = '';
        foreach ($entries as $entry) {
            $id = $entry['id'];
            $json = json_encode($entry, JSON_THROW_ON_ERROR);
            file_put_contents("$catalogue/illustrations/$id.json", $json);
            $lines .= hash('sha256', $json) . "  $id.json\n";
        }
        file_put_contents($inventory, $lines);
    };

    $state = ['catalog'=>['omniscenda'=>ProjectArticle::record()]];
    $store = new Store("$home/data");
    $save = static fn(array $next): array => $store->transaction(static function (array &$value) use ($next): array {
        $value = $next;
        return [];
    });
    $save($state);
    $snapshot = file_get_contents("$home/data/state.json");
    $read = static fn(string $lang = 'en'): array => PageHttp::library($home, $lang, false);
    $export = static fn(): array => PageHttp::library($home, 'en', true);
    $cache = "$home/.page-editions/en-read.json";
    $plain = $read();
    check(is_file($cache) && figure($plain, $id) === null, 'Absent inventory must allow an ordinary cached edition.');
    $stableCache = file_get_contents($cache);
    $issue($attachment, $second);
    $en = $read();
    $fr = $read('fr');
    $portable = $export();
    $url = figure($en, $id)['url'] ?? '';
    $otherUrl = figure($en, $other)['url'] ?? '';
    check(str_starts_with($url, '/media/composition/en/') && $url !== $otherUrl, 'Placements need scoped URLs.');
    check(figure($en, $id)['alt'] === 'One red pixel' && figure($fr, $id)['caption'] === 'Légende du test',
        'Use reviewed language-specific placement text.');
    check($en['edition'] === $portable['edition'] && $en['edition'] !== $plain['edition'], 'Pair the edition identities.');
    check(PageMedia::bytes($portable['assets'], $url) === $bytes, 'Serve the exact portable bytes.');
    foreach ([2, 3] as $schema) {
        check(str_contains(package($portable, $id, $schema), base64_encode($bytes)), 'Both package schemas carry the figure.');
    }
    $html = WikiHtml::render($en['pages'][$id], $en['urls'], 'en', '', []);
    check(str_contains($html, $url) && str_contains($html, 'One red pixel'), 'Render the reviewed figure and its alternative.');
    check(file_get_contents($cache) === $stableCache && !is_file("$home/.page-editions/en-export.json"),
        'Reviewed bytes must stay out of the edition cache.');
    check(file_get_contents("$home/data/state.json") === $snapshot, 'Reading must preserve persisted state.');

    // Exercise the common retrieval authorization both with and without the HTTP dependency.
    $direct = static function (string $url) use ($read, $home): ?string {
        if (class_exists(Request::class)) {
            $response = PageHttp::serve(Request::create($url), $url, $home);
            check(in_array($response->getStatusCode(), [200, 404], true), 'Unexpected direct media status.');
            return $response->getStatusCode() === 200 ? $response->getContent() : null;
        }
        $load = new ReflectionMethod(PageMedia::class, 'load');
        return $load->invoke(null, $read()['assets'], $url, false)['bytes'] ?? null;
    };
    check($direct($url) === $bytes, 'Read the exact bytes at the active URL.');
    $save($state + ['mediaHolds'=>['os-test-figure'=>true]]);
    check($direct($url) === null && figure($read(), $id) === null && $direct($otherUrl) === $bytes,
        'A media hold must remove only its own figure.');
    check(!str_contains(package($export(), $id), $url), 'A held figure must disappear from the package.');
    $save($state + ['bundleHolds'=>[$id=>true]]);
    check(!isset($read()['pages'][$id]) && !isset($export()['pages'][$id]) && $direct($url) === null,
        'A held article must have no page or active media.');
    $save($state + ['history'=>[['op'=>'reconsider','url'=>$sourceUrl,'published'=>false]]]);
    check(!isset($read()['pages'][$id]) && $direct($url) === null && isset($read()['pages'][$other]),
        'An independently held text source must also close its figure.');
    $save($state);

    $articles[$id]['policy']['export'] = false;
    $attachment['digest'] = $writeArticles()[$id];
    $issue($attachment, $second);
    check(figure($read(), $id) !== null && !isset($export()['pages'][$id]) && figure($export(), $other) !== null,
        'Figure export permission cannot expand article text permissions.');
    $articles[$id] = $article;
    $attachment['digest'] = $writeArticles()[$id];
    $issue($attachment, $second);

    $parentState = $state;
    $parentState['catalog'][$id] = $article;
    check(figure(PageLibrary::build(Application::merge($parentState, []), 'en', false), $id) === null,
        'A local identity of the same revision cannot use a bundled figure.');
    $localBody = ['kind'=>'paragraph','key'=>'local-extra','source'=>[
        'provider'=>'text.localized','values'=>['en'=>'Independent local body.'],
    ]];
    $inherited = $state + ['pageBodies'=>[$id=>[$localBody]]];
    $local = PageLibrary::build(Application::merge($inherited, []), 'en', false);
    check(figure($local, $id) === null && str_contains(json_encode($local['pages'][$id]['body']), 'Independent local body.'),
        'A local composition keeps its independent body.');
    $claimed = Application::merge($state, ['localArticleIds'=>[$id]]);
    check(!isset($claimed['catalog'][$id]) && !isset($claimed['_bundledIllustrations'][$id]),
        'Respect a reserved local identity.');

    $replacementBytes = png("\x00\x00\xff");
    $replacement = array_replace($attachment, ['file'=>payload($replacementBytes, false)]);
    $issue($replacement, $second);
    $replacementUrl = figure($read(), $id)['url'] ?? '';
    check($replacementUrl !== $url && $direct($url) === null && $direct($replacementUrl) === $replacementBytes,
        'Replacement invalidates the old URL and can remain readable without export.');
    check(!str_contains(package($export(), $id), $replacementUrl), 'A negative export decision forbids the URL and bytes.');
    $issue($attachment, $second);
    check($direct($replacementUrl) === null && $direct($url) === $bytes, 'Rollback restores only the authorized delivery.');

    $figurePath = "$catalogue/illustrations/$id.json";
    unlink($figurePath);
    check($direct($url) === null && $direct($otherUrl) === $bytes, 'One missing attachment must leave siblings available.');
    check($read()['pages'][$id]['body'] === $plain['pages'][$id]['body'], 'The underlying body must survive exactly.');
    $issue($attachment, $second);
    file_put_contents($figurePath, "\n", FILE_APPEND);
    check($direct($url) === null, 'Changed issued metadata must fail its independent digest.');
    foreach ([
        ['file'=>payload(substr($bytes, 0, -12), true)],
        ['file'=>array_replace($attachment['file'], ['export'=>'true'])],
        ['alt'=>['en'=>'Monolingual text']],
        ['digest'=>str_repeat('f', 64)],
        ['revision'=>2],
        ['unexpected'=>true],
    ] as $invalid) {
        $issue(array_replace($attachment, $invalid), $second);
        check(figure($read(), $id) === null && $direct($otherUrl) === $bytes, 'Reject only the invalid attachment.');
    }
    $issue($attachment, $second);
    $raw = str_replace('"revision":1', '"revision":2,"revision":1', file_get_contents($figurePath));
    file_put_contents($figurePath, $raw);
    file_put_contents($inventory, hash('sha256', $raw) . "  $id.json\n");
    check($direct($url) === null, 'An exact-hash JSON document with duplicate members is still invalid.');
    $issue($attachment, $second);
    $lines = file($inventory);
    file_put_contents($inventory, $lines[1] . $lines[0]);
    check($direct($url) === null && $direct($otherUrl) === null, 'An unsorted inventory grants no attachment.');

    $issue($attachment, $second);
    $articles[$id]['lead'] = 'New text with the same revision.';
    $writeArticles();
    check(figure($read(), $id) === null && $direct($otherUrl) === $bytes, 'Bind the attachment to exact article bytes.');
    unlink($inventory);
    $after = $read();
    check(figure($after, $id) === null && figure($after, $other) === null && $direct($url) === null,
        'Files left behind after inventory removal must grant nothing.');
    foreach (glob("$home/.page-editions/*.json") as $path) {
        check(!str_contains(file_get_contents($path), base64_encode($bytes)), 'No cache slot may contain a figure payload.');
    }
    echo 'Bundled figures, edition cache, placement, direct retrieval and packages passed ('
        . (class_exists(Request::class) ? 'HTTP' : 'media loader') . ").\n";
} finally {
    if (is_dir($fixture)) {
        $files = new RecursiveIteratorIterator(
            new RecursiveDirectoryIterator($fixture, FilesystemIterator::SKIP_DOTS), RecursiveIteratorIterator::CHILD_FIRST,
        );
        foreach ($files as $file) {
            $file->isDir() ? rmdir($file->getPathname()) : unlink($file->getPathname());
        }
        rmdir($fixture);
    }
}

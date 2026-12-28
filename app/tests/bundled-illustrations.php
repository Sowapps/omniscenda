<?php

declare(strict_types=1);

namespace App\PrivateV1 {
    /** Something can change on the disk while the pages are written. */
    function gzdeflate(string $data, int $level = -1): string|false
    {
        $change = $GLOBALS['whilePreparing'] ?? null;
        unset($GLOBALS['whilePreparing']);
        if ($change !== null) {
            $change();
        }
        return \gzdeflate($data, $level);
    }
}

namespace {
use App\PrivateV1\{Application, PageHttp, PageLibrary, PageMedia, PagePackage, ProjectArticle, ReadingHistory, Reconsider, Service, StoragePath, Store, WikiHtml};
use Symfony\Component\HttpFoundation\Request;

/** The prepared pages, all opened. */
function library(string $home, string $lang, bool $export): array
{
    $shelf = PageHttp::library($home, $lang, $export);
    return ['pages'=>iterator_to_array($shelf['pages']), 'urls'=>$shelf['urls'], 'assets'=>$shelf['assets'], 'edition'=>$shelf['edition']];
}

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

function fixtureCommands(string $home): Closure
{
    $service = new Service($home);
    $service->grant('founder', true);
    $key = file_get_contents("$home/keys/founder.key");
    return static fn(string $operation, array $input = []): array =>
        $service->call($key, $operation, json_encode((object)$input, JSON_THROW_ON_ERROR));
}

try {
    foreach (["$fixture/src/PrivateV1", "$fixture/app/src/PrivateV1", "$catalogue/knowledges",
        "$catalogue/illustrations", "$home/data", "$home/keys"] as $dir) {
        check(mkdir($dir, 0700, true), 'Cannot create disposable fixture directories.');
    }
    // Keep the installed bundle and the disposable cache entirely inside the fixture.
    require_once "$app/packages/php-service/src/Knowledge/LosslessJsonCodec.php";
    copy("$app/src/PrivateV1/BundledKnowledge.php", "$fixture/src/PrivateV1/BundledKnowledge.php");
    require "$fixture/src/PrivateV1/BundledKnowledge.php";
    copy("$app/src/PrivateV1/InstalledCatalogue.php", "$fixture/src/PrivateV1/InstalledCatalogue.php");
    require "$fixture/src/PrivateV1/InstalledCatalogue.php";
    copy("$app/catalogue/omniscenda.json", "$catalogue/omniscenda.json");
    copy("$app/src/PrivateV1/StoragePath.php", "$fixture/app/src/PrivateV1/StoragePath.php");
    require "$fixture/app/src/PrivateV1/StoragePath.php";
    if (is_file("$app/vendor/autoload.php")) {
        require "$app/vendor/autoload.php";
    } else {
        require "$app/packages/php-service/src/Knowledge/JsonCodec.php";
        require "$app/packages/php-service/src/ExactJson.php";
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
    $sibling = array_replace($article, ['id'=>$other,'slug'=>$other,'title'=>'Other fixture','revision'=>3,'sources'=>[
        ['id'=>'source','title'=>'Other reference','locator'=>'Page 1','url'=>'https://example.invalid/other','policy'=>$policy],
    ]]);
    $articles = [$id=>$article, $other=>$sibling];
    $writeArticles = static function (array $archive = []) use (&$articles, $catalogue): array {
        $digests = [];
        foreach ($articles as $key => $row) {
            $versions = $archive[$key] ?? [];
            $history = array_map(static fn(array $version): array => ['id'=>$key,'revision'=>$version['revision']],
                [...$versions, $row]);
            $json = json_encode(['article'=>$row,'versions'=>$versions,'history'=>$history], JSON_THROW_ON_ERROR);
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
    $second = array_replace($attachment, [
        'id'=>$other,'digest'=>$digests[$other],'asset'=>'os-other-figure','revision'=>$sibling['revision'],
    ]);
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

    $state = ['version'=>0, 'catalog'=>['omniscenda'=>ProjectArticle::record()]];
    $store = new Store("$home/data");
    $save = static fn(array $next): array => $store->transaction(static function (array &$value) use ($next): array {
        $value = $next;
        return [];
    });
    $save($state);
    $snapshot = file_get_contents("$home/data/state.json");
    $read = static fn(string $lang = 'en'): array => library($home, $lang, false);
    $export = static fn(): array => library($home, 'en', true);
    $plain = $read();
    $directory = StoragePath::editionCache();
    check($directory !== null, 'Expected a writable fixture edition cache.');
    [$cache] = glob("$directory/en-*.shelf");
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
    check(count(glob("$directory/en-*.shelf")) >= 2 && file_get_contents($cache) === $stableCache, 'Public editions may cache text and validated placement metadata.');
    // The kept pages are compressed, so each of their parts is opened before it is inspected.
    $kept = static function () use ($home): string {
        $shelf = PageHttp::library($home, 'en', false);
        $index = (new ReflectionProperty($shelf, 'index'))->getValue($shelf);
        $all = serialize($index);
        foreach (array_keys($index['sections']) as $name) {
            $all .= serialize($shelf->section($name));
            if (str_ends_with($name, ' places')) {
                foreach (array_keys($shelf->section($name)) as $key) {
                    $all .= serialize($shelf->part(substr($name, 0, -7), (string)$key));
                }
            }
        }
        return $all;
    };
    check(str_contains($kept(), $url) && !str_contains($kept(), base64_encode($bytes)) && !str_contains($kept(), $bytes), 'Never cache a public illustration payload.');
    check($read() === $en && $export() === $portable, 'Reopen the verified bytes on warm read and export.');
    check(file_get_contents("$home/data/state.json") === $snapshot, 'Reading must preserve persisted state.');
    $cacheRoot = dirname($directory);
    check(rename($cacheRoot, "$cacheRoot.offline"), 'Save the fixture cache for the fallback check.');
    try {
        check(mkdir("$fixture/local", 0700) && symlink("$fixture/local", $cacheRoot),
            'Simulate an unavailable cache with a redirect to the reserved workspace.');
        check($read() === $en && $export() === $portable, 'The same editions are available without disk cache.');
        check(scandir("$fixture/local") === ['.', '..'], 'Reading must leave the reserved workspace empty.');
    } finally {
        if (is_link($cacheRoot)) {
            unlink($cacheRoot);
        }
        rename("$cacheRoot.offline", $cacheRoot);
    }

    // Exercise the common retrieval authorization both with and without the HTTP dependency.
    $direct = static function (string $url, ?string $instance = null) use ($home): ?string {
        $instance ??= $home;
        if (class_exists(Request::class)) {
            $response = PageHttp::serve(Request::create($url), $url, $instance);
            check(in_array($response->getStatusCode(), [200, 404], true), 'Unexpected direct media status.');
            return $response->getStatusCode() === 200 ? $response->getContent() : null;
        }
        $load = new ReflectionMethod(PageMedia::class, 'load');
        return $load->invoke(null, PageHttp::library($instance, 'en', false)['assets'], $url, false)['bytes'] ?? null;
    };
    check($direct($url) === $bytes, 'Read the exact bytes at the active URL.');

    $command = fixtureCommands($home);
    $store->backup("$fixture/before-hold.json");
    $before = $command('list');
    $decision = static fn(int $serial, array $listing, bool $publish): array => [
        'version'=>$listing['version'], 'requestId'=>sprintf('00000000-0000-0000-0000-%012d', $serial),
        'id'=>$attachment['asset'], 'assetRevision'=>$attachment['revision'], 'published'=>$publish,
        'reason'=>'Review independent fixture media.',
    ];
    $hold = $decision(1, $before, false);
    $held = $command('reconsider', $hold);
    $beforeMedia = array_column($before['media'], null, 'id');
    check($beforeMedia[$attachment['asset']] === [
        'id'=>$attachment['asset'], 'assetRevision'=>$attachment['revision'], 'held'=>false,
    ] && $beforeMedia[$second['asset']]['assetRevision'] === $sibling['revision']
        && isset($beforeMedia['guide-citation']), 'List both installed revisions alongside guide media.');
    check($held === [
        'id'=>$attachment['asset'], 'assetRevision'=>$attachment['revision'], 'version'=>$before['version'] + 1,
        'status'=>'media-held',
    ] && $command('reconsider', $hold) === $held, 'Record the media hold and replay its receipt.');
    $afterHold = $command('list');
    $heldMedia = array_column($afterHold['media'], null, 'id');
    check($heldMedia[$attachment['asset']]['held'] && !$heldMedia[$second['asset']]['held'],
        'List the held revision and the available sibling.');
    $events = array_column($afterHold['history'], null, 'op');
    check(count($afterHold['history']) === count($before['history']) + 1
        && ($events['reconsider-media']['reason'] ?? null) === $hold['reason']
        && $events['reconsider-media']['previousPublished'] && !$events['reconsider-media']['published'],
        'Persist one independent media decision with its reason and previous state.');
    $wrongRevision = array_replace($decision(2, $afterHold, true), ['assetRevision'=>$attachment['revision'] + 1]);
    $heldSnapshot = file_get_contents("$home/data/state.json");
    try {
        $command('reconsider', $wrongRevision);
        throw new RuntimeException('An unknown revision must be refused.');
    } catch (DomainException $error) {
        check($error->getMessage() === 'Unknown media revision.', 'Refuse an unknown revision.');
    }
    check(file_get_contents("$home/data/state.json") === $heldSnapshot, 'A refused release must preserve state.');

    check($direct($url) === null && figure($read(), $id) === null && $direct($otherUrl) === $bytes,
        'A media hold must remove only its own figure.');
    check(figure($read('fr'), $id) === null && $read()['pages'][$id]['body'] === $plain['pages'][$id]['body'],
        'Hold the figure across languages and preserve the original article body.');
    foreach ([2, 3] as $schema) {
        $heldPackage = package($export(), $id, $schema);
        check(!str_contains($heldPackage, $url) && !str_contains($heldPackage, base64_encode($bytes))
            && str_contains($heldPackage, 'Independent fixture text.'), 'Export the text without the held figure.');
    }
    $released = $command('reconsider', $decision(3, $afterHold, true));
    $releasedMedia = array_column($command('list')['media'], null, 'id');
    check($released['status'] === 'media-released' && !$releasedMedia[$attachment['asset']]['held']
        && $direct($url) === $bytes && str_contains(package($export(), $id), base64_encode($bytes)),
        'Release restores direct and package access under the existing rights.');

    $restored = "$fixture/restored";
    foreach (["$restored/data", "$restored/keys"] as $dir) {
        check(mkdir($dir, 0700, true), 'Cannot create disposable restore directories.');
    }
    (new Store("$restored/data"))->restore("$fixture/before-hold.json", Reconsider::onRestore(...));
    $restoreCommand = fixtureCommands($restored);
    $restoredList = $restoreCommand('list');
    $restoredMedia = array_column($restoredList['media'], null, 'id');
    check($restoredMedia[$attachment['asset']]['held'] && $restoredMedia[$second['asset']]['held']
        && $restoredMedia['guide-citation']['held'], 'Restore places the installed revisions on hold.');
    $restoreEvent = array_column($restoredList['history'], null, 'op')['restore'];
    check($restoreEvent['media'][$attachment['asset']] === $attachment['revision']
        && $restoreEvent['media'][$second['asset']] === $sibling['revision'], 'Record both held revisions at restore.');
    $articleRelease = $decision(4, $restoredList, true);
    unset($articleRelease['assetRevision']);
    $articleRelease['id'] = $id;
    check($restoreCommand('reconsider', $articleRelease)['status'] === 'published',
        'Review the article independently after restoration.');
    check($direct($url, $restored) === null && figure(library($restored, 'en', false), $id) === null,
        'Restoring the text preserves the independent media hold.');
    $restoredPackage = package(library($restored, 'en', true), $id);
    check(str_contains($restoredPackage, 'Independent fixture text.')
        && !str_contains($restoredPackage, base64_encode($bytes)), 'Export restored text with the figure still held.');
    check($restoreCommand('reconsider', $decision(5, $restoreCommand('list'), true))['status'] === 'media-released'
        && $direct($url, $restored) === $bytes && $direct($otherUrl, $restored) === null,
        'A separate media review releases only the requested figure after restore.');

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
    $remainingMedia = array_column($command('list')['media'], null, 'id');
    check(!isset($remainingMedia[$attachment['asset']]) && isset($remainingMedia[$second['asset']]),
        'List only verified installed figures.');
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
    foreach ([$inventory, "$catalogue/illustrations/$other.json"] as $withdrawn) {
        $issue($attachment, $second);
        $changed = false;
        try {
            $GLOBALS['whilePreparing'] = static fn(): bool => unlink($withdrawn);
            library($home, $withdrawn === $inventory ? 'en-nz' : 'en-au', false);
        } catch (RuntimeException $exception) {
            $changed = str_contains($exception->getMessage(), 'changed during projection');
        }
        check($changed, 'A concurrent withdrawal must prevent delivery even on the first read.');
    }
    unlink($inventory);
    // Keep the store constant while the deployment changes, including its last attachment.
    $export();
    $issue($attachment, $second);
    $read();
    $export();
    $articles[$id]['lead'] = 'Replacement after removal.';
    $articles[$id]['revision']++;
    $writeArticles();
    unlink($inventory);
    foreach ([$read(), $export()] as $reloaded) {
        check(str_contains(json_encode($reloaded['pages'][$id], JSON_THROW_ON_ERROR), 'Replacement after removal.'),
            'A warm cache must not restore the previous text after removing the last diagram.');
    }
    check(!str_contains($kept(), base64_encode($bytes)) && !str_contains($kept(), $bytes), 'No cache slot may contain a figure payload.');

    $readHistory = static fn(int $revision): array => $store->transaction(
        static fn(array $saved): array => ReadingHistory::read(Application::merge($saved, []), 'en', $id, to: $revision),
    );
    $articles[$id] = $article;
    $oldBytes = png("\x00\xff\x00");
    $oldFigure = array_replace($attachment, ['digest'=>$writeArticles()[$id],'file'=>payload($oldBytes, true)]);
    $issue($oldFigure, $second);
    $oldUrl = figure($read(), $id)['url'] ?? '';
    $oldPackage = package($export(), $id);
    check($oldUrl !== '' && $direct($oldUrl) === $oldBytes
        && str_contains($oldPackage, $article['lead']) && str_contains($oldPackage, base64_encode($oldBytes)),
        'The old lot originally grants its text, media and export.');

    $currentArticle = array_replace($article, [
        'revision'=>2,'lead'=>'Current text with an independent reference.','leadRefs'=>['current'],
        'sections'=>[['heading'=>'Current passage','text'=>'Current section.','refs'=>['current']]],
        'sources'=>[$article['sources'][0] + ['researchCase'=>'fixture-reference'], array_replace($article['sources'][0], [
            'id'=>'current','title'=>'Current reference','url'=>'https://example.invalid/current',
        ])],
    ]);
    $articles[$id] = $currentArticle;
    $archive = [$id=>[$article]];
    $currentFigure = array_replace($oldFigure, [
        'revision'=>2,'digest'=>$writeArticles($archive)[$id],'file'=>payload($replacementBytes, true),
    ]);
    $issue($currentFigure, $second);
    $currentUrl = figure($read(), $id)['url'] ?? '';
    check($currentUrl !== $oldUrl && $currentUrl !== '' && $direct($currentUrl) === $replacementBytes
        && $direct($oldUrl) === null && str_contains(package($export(), $id), base64_encode($replacementBytes)),
        'The current figure is available for reading and export before reconsideration.');
    $oldHistory = $readHistory(1);
    check($oldHistory['revisions'] === [1, 2] && in_array($sourceUrl, array_column($oldHistory['article']['sources'], 'url'), true)
        && !str_contains(json_encode($oldHistory, JSON_THROW_ON_ERROR | JSON_UNESCAPED_SLASHES), $currentUrl),
        'The retained revision exposes its authorized reference without the current illustration.');

    $referenceHold = $decision(6, $command('list'), false);
    unset($referenceHold['assetRevision']);
    $referenceHold = array_replace($referenceHold, ['id'=>$id,'sourceId'=>'source']);
    check($command('reconsider', $referenceHold)['status'] === 'reference-held', 'Hold the historical reference.');
    $mediaHold = array_replace($decision(7, $command('list'), false), ['assetRevision'=>$currentFigure['revision']]);
    check($command('reconsider', $mediaHold)['status'] === 'media-held', 'Hold the current illustration independently.');
    $restrictedSnapshot = file_get_contents("$home/data/state.json");
    $historyUnavailable = static function () use ($readHistory): void {
        try {
            $readHistory(1);
        } catch (DomainException $error) {
            check($error->getMessage() === 'Article or revision unavailable.', 'Expected the ordinary history denial.');
            return;
        }
        throw new RuntimeException('the restricted historical revision is still readable.');
    };
    $checkCurrentHolds = static function () use ($historyUnavailable, $readHistory, $read, $export, $direct, $id,
        $currentArticle, $currentUrl, $oldUrl, $oldBytes, $replacementBytes): void {
        $historyUnavailable();
        $library = $read();
        check($readHistory(2)['revisions'] === [2] && ($library['pages'][$id]['revision'] ?? null) === 2
            && figure($library, $id) === null
            && $direct($currentUrl) === null && $direct($oldUrl) === null,
            'preserve current history and deny held media.');
        foreach ([2, 3] as $schema) {
            $package = package($export(), $id, $schema);
            check(str_contains($package, $currentArticle['lead']) && !str_contains($package, $currentUrl)
                && !str_contains($package, $oldUrl) && !str_contains($package, base64_encode($oldBytes))
                && !str_contains($package, base64_encode($replacementBytes)),
                'export current text without illustration payloads.');
        }
    };
    $checkCurrentHolds();

    unset($articles[$id]);
    // Withdraw the subject from both inventories while keeping a readable control subject.
    check(unlink("$catalogue/knowledges/$id.json") && unlink($figurePath), 'Remove the withdrawn subject files.');
    $writeArticles();
    $issue($second);
    check(!isset($read()['pages'][$id]) && !isset($export()['pages'][$id])
        && $direct($currentUrl) === null && $direct($oldUrl) === null,
        'withdrawal removes the subject from warm editions.');
    $historyUnavailable();

    $articles = [$id=>$article, $other=>$sibling];
    check($writeArticles()[$id] === $oldFigure['digest'], 'Reinstall the exact old article bytes.');
    $issue($oldFigure, $second);
    $historyUnavailable();
    $reinstalledMedia = array_column($command('list')['media'], null, 'id');
    check($reinstalledMedia[$oldFigure['asset']] === [
        'id'=>$oldFigure['asset'], 'assetRevision'=>$oldFigure['revision'], 'held'=>true,
    ], 'the media hold follows the asset to the reinstalled revision.');
    check(!isset($read()['pages'][$id]) && $direct($oldUrl) === null && $direct($currentUrl) === null
        && isset($read()['pages'][$other]) && $direct($otherUrl) === $bytes,
        'the old lot cannot reauthorize held text or media.');
    foreach ([2, 3] as $schema) {
        try {
            package($export(), $id, $schema);
            throw new RuntimeException('the reinstalled old lot permits a restricted export.');
        } catch (DomainException $error) {
            check($error->getCode() === 404, 'Expected the ordinary package denial.');
        }
    }

    $articles[$id] = $currentArticle;
    check($writeArticles($archive)[$id] === $currentFigure['digest'], 'Resume the exact current article bytes.');
    $issue($currentFigure, $second);
    $checkCurrentHolds();
    check(file_get_contents("$home/data/state.json") === $restrictedSnapshot,
        'bundle changes and reads preserve the same restricted state.');

    echo 'Bundled figures, media decisions and restore, edition cache, placement, direct retrieval, packages and restricted reinstallation passed ('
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
}

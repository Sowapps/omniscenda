<?php

declare(strict_types=1);

use App\PrivateV1\PageHttp;
use App\PrivateV1\Application;
use App\PrivateV1\PageLibrary;
use App\PrivateV1\Store;
use App\PrivateV1\BundledKnowledge;
use App\PrivateV1\PageAdmission;
use App\PrivateV1\StoragePath;

if (PHP_SAPI !== 'cli') {
    exit(1);
}
umask(0077);
require dirname(__DIR__) . '/vendor/autoload.php';
try {
    $home = StoragePath::instance(getenv('OS_PRIVATE_HOME'));
} catch (InvalidArgumentException $error) {
    fwrite(STDERR, $error->getMessage() . PHP_EOL);
    exit(1);
}
$lang = $argv[1] ?? '';
if (in_array($lang, ['reserve', 'delivery'], true)) {
    $changes = json_decode(stream_get_contents(STDIN), true, 96, JSON_THROW_ON_ERROR);
    $snapshot = (new Store($home . '/data'))->transaction(static fn(array $state) => $state);
    if ($lang === 'delivery') {
        $originals = array_fill_keys($changes['deliver'], true);
        $changes['bundle'] = BundledKnowledge::read($originals);
    }
    $state = Application::merge($snapshot, $changes);
    $keys = $lang === 'delivery' ? $changes['deliver'] : [$changes['expect']];
    PageLibrary::reserve($state);
    foreach (['fr','en'] as $locale) {
        $library = PageLibrary::build($state, $locale, false);
        if (array_diff($keys, array_keys($library['pages']))) {
            throw new RuntimeException('Proposed article is unavailable.');
        }
    }
    if ($lang === 'delivery') {
        $records = [];
        $public = PageAdmission::catalog($state);
        foreach ($keys as $id) {
            $entry = isset($changes['bundle'][$id]) ? $originals[$id] : null;
            $overlay = $changes['legacyOverlays'][$id];
            $row = $public[$id] ?? null;
            if ($row && $entry && $row['revision'] === $entry->article->revision
                && $entry->versions !== [] && $overlay['origin']['revision'] + 1 === $row['revision']) {
                // The normal merge verified the already integrated addition and its event.
                $entry->article = array_pop($entry->versions);
                array_pop($entry->history);
            }
            if (!$entry || !$row || isset($snapshot['catalog'][$id]) || isset($snapshot['catalogVersions'][$id])
                || !empty($snapshot['bundleHolds'][$id]) || !empty($snapshot['pageBodies'][$id])
                || $row !== $state['catalog'][$id] || $overlay['versions'] !== []
                || ($overlay['current']['enrichment'] ?? false) !== true || $overlay['current']['mode'] !== 'corrected'
                || $row['revision'] !== $overlay['current']['revision']
                || $row['revision'] !== $entry->article->revision + 1) {
                throw new RuntimeException('An installed enrichment needs reconciliation.');
            }
            $events = array_values(array_filter($state['history'], static fn($e) => $e['id'] === $id));
            if (array_slice($events, 0, -1) !== array_map('get_object_vars', $entry->history) || end($events)['revision'] !== $row['revision']) {
                throw new RuntimeException('Installed history changed.');
            }
            $versions = [...$entry->versions, $entry->article];
            // The reader resolves citation URLs for display. Keep the underlying source records.
            array_splice($row['sources'], 0, count($entry->article->sources), $entry->article->sources);
            if (isset($row['variants'])) {
                $row['variants'] = (object) $row['variants'];
            }
            // Report only references visible in this very same installed snapshot.
            $references = [];
            foreach ([$row, ...$versions] as $edition) {
                foreach (((array) $edition)['relations'] as $edge) {
                    $target = ((array) $edge)['target'];
                    if (isset($public[$target])) {
                        $references[$target] = true;
                    }
                }
            }
            $records[$id] = ['article'=>$row, 'versions'=>$versions, 'visibleTargets'=>array_keys($references),
                'history'=>$events];
        }
        echo json_encode($records, JSON_THROW_ON_ERROR | JSON_PRESERVE_ZERO_FRACTION);
        exit;
    }
    echo json_encode($state['pageRegistry'], JSON_THROW_ON_ERROR);
    exit;
}
if (!in_array($lang, ['fr','en'], true) || !in_array($argv[2] ?? '', ['read','export'], true)) {
    exit(1);
}
$view = PageHttp::library($home, $lang, $argv[2] === 'export');
$articles = [];
foreach ($view['pages'] as $page) {
    if (isset($page['technical'])) {
        $articles[] = $page['technical'] + ['url'=>$page['url']];
    }
}
echo json_encode(['edition'=>$view['edition'],'articles'=>$articles], JSON_THROW_ON_ERROR);

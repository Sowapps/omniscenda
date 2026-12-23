<?php

declare(strict_types=1);

use App\PrivateV1\PageHttp;
use App\PrivateV1\Application;
use App\PrivateV1\PageLibrary;
use App\PrivateV1\Store;
use App\PrivateV1\BundledKnowledge;
use App\PrivateV1\PageAdmission;

if (PHP_SAPI !== 'cli') {
    exit(1);
}
umask(0077);
require dirname(__DIR__) . '/vendor/autoload.php';
$home = getenv('OS_PRIVATE_HOME');
$lang = $argv[1] ?? '';
if ($home && in_array($lang, ['reserve', 'delivery'], true)) {
    $changes = json_decode(stream_get_contents(STDIN), true, 96, JSON_THROW_ON_ERROR);
    $snapshot = (new Store($home . '/data'))->transaction(static fn(array $state) => $state);
    $originals = [];
    if ($lang === 'delivery') {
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
            $entry = $originals[$id] ?? null;
            $overlay = $changes['legacyOverlays'][$id];
            $row = $public[$id] ?? null;
            if ($row && $entry && $row['revision'] === $entry['article']['revision']
                && $entry['versions'] !== [] && $overlay['origin']['revision'] + 1 === $row['revision']) {
                // The normal merge verified the already integrated addition and its event.
                $entry['article'] = array_pop($entry['versions']);
                array_pop($entry['history']);
            }
            if (!$entry || !$row || isset($snapshot['catalog'][$id]) || isset($snapshot['catalogVersions'][$id])
                || !empty($snapshot['bundleHolds'][$id]) || !empty($snapshot['pageBodies'][$id])
                || $row !== $state['catalog'][$id] || $overlay['versions'] !== []
                || ($overlay['current']['enrichment'] ?? false) !== true || $overlay['current']['mode'] !== 'corrected'
                || $row['revision'] !== $overlay['current']['revision']
                || $row['revision'] !== $entry['article']['revision'] + 1) {
                throw new RuntimeException('An installed enrichment needs reconciliation.');
            }
            $events = array_values(array_filter($state['history'], static fn($e) => $e['id'] === $id));
            if (array_slice($events, 0, -1) !== $entry['history'] || end($events)['revision'] !== $row['revision']) {
                throw new RuntimeException('Installed history changed.');
            }
            $versions = [...$entry['versions'], $entry['article']];
            // PHP decodes an empty variant map as a list. Preserve the repository object type.
            foreach ($versions as &$version) {
                if (isset($version['variants'])) {
                    $version['variants'] = (object) $version['variants'];
                }
            }
            unset($version);
            if (isset($row['variants'])) {
                $row['variants'] = (object) $row['variants'];
            }
            $records[$id] = ['article'=>$row, 'versions'=>$versions,
                'history'=>$events];
        }
        echo json_encode($records, JSON_THROW_ON_ERROR | JSON_PRESERVE_ZERO_FRACTION);
        exit;
    }
    echo json_encode($state['pageRegistry'], JSON_THROW_ON_ERROR);
    exit;
}
if (!$home || !in_array($lang, ['fr','en'], true) || !in_array($argv[2] ?? '', ['read','export'], true)) {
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

<?php

declare(strict_types=1);

use App\PrivateV1\PageHttp;
use App\PrivateV1\Application;
use App\PrivateV1\PageLibrary;
use App\PrivateV1\Store;

if (PHP_SAPI !== 'cli') {
    exit(1);
}
umask(0077);
require dirname(__DIR__) . '/vendor/autoload.php';
$home = getenv('OS_PRIVATE_HOME');
$lang = $argv[1] ?? '';
if ($home && $lang === 'reserve') {
    $changes = json_decode(stream_get_contents(STDIN), true, 96, JSON_THROW_ON_ERROR);
    $snapshot = (new Store($home . '/data'))->transaction(static fn(array $state) => $state);
    $state = Application::merge($snapshot, $changes);
    PageLibrary::reserve($state);
    foreach (['fr','en'] as $locale) {
        $library = PageLibrary::build($state, $locale, false);
        if (!isset($library['pages'][$changes['expect']])) {
            throw new RuntimeException('Proposed article is unavailable.');
        }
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

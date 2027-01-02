<?php
declare(strict_types=1);

use App\PrivateV1\{InstalledCatalogue, PagePaths};

require __DIR__.'/slug-fixture.php';
InstalledCatalogue::follow($argv[1]);
$rows = json_decode(stream_get_contents(STDIN), true, 16, JSON_THROW_ON_ERROR);
$result = [];
foreach (['fr', 'en'] as $lang) {
    $known = $registry = [];
    foreach ($rows as $item) {
        $known[$item['id']] = $item;
        $prior = $registry;
        $registry = PagePaths::reader(['portableVersion'=>1], $lang, $known, $known, $prior, []);
        $export = PagePaths::exported($known, $lang, $prior, $registry);
        slugExpect($export['byId'] === $registry['byId'], 'Reader and export must agree');
    }
    foreach ($rows as $item) {
        $result[$item['title']][] = $registry['byId'][$item['id']];
    }
}
echo json_encode($result, JSON_THROW_ON_ERROR);

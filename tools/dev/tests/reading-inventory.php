<?php

declare(strict_types=1);

use App\PrivateV1\{PageHttp, WikiMarkdown};

require getcwd() . '/vendor/autoload.php';

// Run from checkout.py, before creating the synthetic office records.
$inventory = [];
foreach (['fr', 'en'] as $lang) {
    $library = PageHttp::library($argv[1], $lang, false);
    $title = null;
    $add = static function (string $kind, string $url, int $status = 200) use (&$inventory, $lang, &$title): void {
        $inventory[$lang][] = [$kind, $url, $status, $title];
    };
    foreach ($library['urls'] as $id => $url) {
        $title = $library['pages'][$id]['title'] ?? null;
        $path = explode('?', $url)[0];
        $row = $library['pages'][$id]['technical'] ?? null;
        if ($row === null) {
            $add('page', $path);
            continue;
        }
        $add('article', $path);
        $add('technical', $path . '/technical');
        $history = "/$lang/history/" . rawurlencode((string) $id);
        $add('history', $history);
        $versions = $library['markdown'][$id]['revisions'] ?? [$row['revision']=>true];
        foreach (array_keys($versions) as $revision) {
            $older = $revision !== $row['revision'];
            if ($older) {
                $add('previous', $history . '?to=' . $revision);
            }
            $params = $older ? ['revision'=>(string) $revision] : [];
            $query = $older ? '?revision=' . $revision : '';
            $visible = WikiMarkdown::view($library, (string) $id, $lang, 'formatted', $params) !== null;
            $add('markdown', $path . '/markdown' . $query, $visible ? 200 : 404);
            $add('raw', $path . '/markdown/raw' . $query, $visible ? 200 : 404);
        }
    }
    $title = null;
    foreach (array_keys($library['sourceEditions']) as $key) {
        $add('source', "/$lang/sources/" . rawurlencode((string) $key));
    }
}
echo json_encode($inventory, JSON_THROW_ON_ERROR);

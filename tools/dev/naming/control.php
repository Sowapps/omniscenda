<?php
declare(strict_types=1);

use App\PrivateV1\PagePaths;

require dirname(__DIR__, 3) . '/app/src/PrivateV1/PagePaths.php';

// Exercise only the existing, pure route generator, without opening a service.
$cases = json_decode(stream_get_contents(STDIN), true, 32, JSON_THROW_ON_ERROR);
$corpus = [];
foreach ($cases as $key => $title) {
    $corpus[$key] = ['id' => $key, 'title' => $title];
}
$pair = [
    'planet' => ['id' => 'planet', 'title' => 'Mercure', 'type' => 'Planète'],
    'metal' => ['id' => 'metal', 'title' => 'Mercure', 'type' => 'Élément chimique']
];
$paths = [];
foreach ($pair as $key => $record) {
    $prior = PagePaths::build([$key => $record], 'fr');
    $paths[$key . '-first'] = array_intersect_key(PagePaths::build($pair, 'fr', $prior)['byId'], $pair);
}
// A reviewed reassignment preserves the former owner via an alias. The
// previous registry, not a change to the article text, is what controls this.
$reviewed = ['byId' => ['planet' => 'mercure-planete'], 'aliases' => ['mercure' => 'planet']];
$updated = PagePaths::build($pair, 'fr', $reviewed);
if (($updated['aliases']['mercure'] ?? null) !== 'planet'
    || ($updated['byId']['planet'] ?? null) !== 'mercure-planete'
    || ($updated['byId']['metal'] ?? null) === 'mercure') {
    throw new RuntimeException('An old address was lost or changed owner');
}
echo json_encode(['former' => $updated['aliases']['mercure'], 'titles' => PagePaths::build($corpus, 'fr')['byId'], 'order' => $paths], JSON_THROW_ON_ERROR);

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
echo json_encode(['titles' => PagePaths::build($corpus, 'fr')['byId'], 'order' => $paths], JSON_THROW_ON_ERROR);

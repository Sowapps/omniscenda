<?php

declare(strict_types=1);

use App\PrivateV1\SlugCatalog;
require dirname(__DIR__) . '/src/PrivateV1/SlugCatalog.php';
require dirname(__DIR__) . '/src/PrivateV1/SlugRules.php';

function check(bool $ok, string $test): void
{
    if (!$ok) {
        throw new RuntimeException($test);
    }
}

foreach (["\u{034F}", "\u{00A0}", '    ', '---', "Foo\nBar"] as $empty) {
    try {
        SlugCatalog::reason($empty);
        throw new LogicException('A reason must be visible.');
    } catch (InvalidArgumentException) {
    }
}
$home = '/first';
$draft = json_decode(file_get_contents(dirname(__DIR__) . '/manual/slug-types.json'), true, 32, JSON_THROW_ON_ERROR);
foreach (['{"types":[],"types":[]}', '{"x":[{"fr":1,"\u0066r":2}]}', '{"types":{}}'] as $bad) {
    try {
        SlugCatalog::decode($bad);
        throw new LogicException('Ambiguous JSON structure');
    } catch (InvalidArgumentException) {
    }
}
$escaped = ['example'=>['quoted'=>'A: "B:C" \\']];
check(SlugCatalog::decode(json_encode($escaped)) === $escaped, 'Escaped text is not a key');
$state = ['catalog'=>['source']];
$review = SlugCatalog::handle($state, $home, 'check', $draft, null);
check(!isset($state['slugRules']) && $review['added'] === ['deity'], 'Review must not mutate the registry');
foreach ([['/other', $draft], [$home, array_replace($draft, ['reason'=>'Changed'])]] as [$instance, $data]) {
    try {
        SlugCatalog::handle($state, $instance, 'save', $data, $review['receipt']);
        throw new LogicException('Reused a preview from a different proposal or installation');
    } catch (RuntimeException) {
        check(!isset($state['slugRules']), 'No rejected write');
    }
}
foreach ([1, 2] as $attempt) {
    $result = SlugCatalog::handle($state, $home, 'save', $draft, $review['receipt']);
    check($result['revision'] === 1 && count($state['slugRules']) === 1 && $result['saved'], 'Receipt-only replay');
}
$next = $draft;
$next['base'] = 1;
$next['types'][0]['synonyms'][] = 'divinity';
$second = SlugCatalog::handle($state, $home, 'check', $next, null);
check($second['modified'] === ['deity'], 'Report an updated synonym');
SlugCatalog::handle($state, $home, 'save', $next, $second['receipt']);
try {
    SlugCatalog::handle($state, $home, 'save', $draft, $review['receipt']);
    throw new LogicException('Stale save accepted');
} catch (RuntimeException) {
    check($state['catalog'] === ['source'], 'Preserve data');
}
check(SlugCatalog::handle($state, $home, 'show', null, '1')['types'] === $draft['types'], 'History retained');
check(SlugCatalog::handle($state, $home, 'list', null, null)['active'] === 0, 'No implicit migration');
check(SlugCatalog::handle($state, $home, 'show', null, null)['types'] === $next['types'], 'Latest view');
echo "Verified type revision review, binding, replay and history.\n";

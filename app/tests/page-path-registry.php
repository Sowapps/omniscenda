<?php

declare(strict_types=1);

use App\PrivateV1\PagePaths;

require dirname(__DIR__) . '/src/PrivateV1/PagePaths.php';

function expect(bool $ok, string $test): void
{
    if (!$ok) {
        throw new RuntimeException($test);
    }
}

$make = static fn(string $id, string $code): array => [
    'id'=>$id, 'slug'=>$id, 'title'=>'Saint-Aubin', 'type'=>'Commune française',
    'facts'=>[['id'=>'geography.insee', 'value'=>$code, 'status'=>'documented', 'refs'=>['cog']]],
];
$a = $make('first', '39476');
$b = $make('second', '21408');
$articles = ['first'=>$a, 'second'=>$b];
$ids = array_keys($articles);
$legacy = PagePaths::build($articles, 'fr');
$unproved = $make('unproved','C021');
$other = ['id'=>'other','title'=>'Saint-Aubin','type'=>'Commune belge','facts'=>[]];
$pair = ['unproved'=>$unproved,'other'=>$other];
$one = PagePaths::build(['unproved'=>$unproved], 'fr', portableIds:['unproved']);
$two = PagePaths::build(['other'=>$other], 'fr', portableIds:['other']);
expect(PagePaths::portable($unproved,'fr') === null, 'A fictional code never becomes an official code');
expect(PagePaths::build($pair,'fr',$one,array_keys($pair))['byId']['unproved'] ===
    PagePaths::build($pair,'fr',$two,array_keys($pair))['byId']['unproved'], 'Incomplete municipality keeps a stable provisional address');
$portable = PagePaths::build($articles, 'fr', portableIds: $ids);
$path = 'saint-aubin-commune-francaise-39476';
expect($legacy['byId']['first'] !== $path, 'Installation stays on the legacy scheme by default');
expect($portable['byId']['first'] === $path, 'Explicit promotion takes the portable path');
expect($portable['aliases'][$legacy['byId']['first']] === 'first', 'An unreserved old path becomes an alias');
expect($portable['groups'] === $legacy['groups'], 'The chooser survives promotion');
expect($portable === PagePaths::build(array_reverse($articles, true), 'fr', portableIds: array_reverse($ids)),
    'Reversing the snapshot and selection yields the same projection');
foreach ($ids as $id) {
    $early = PagePaths::build([$id=>$articles[$id]], 'fr', portableIds: [$id]);
    $later = PagePaths::build($articles, 'fr', $early, $ids);
    expect(array_intersect_key($later['byId'], $articles) === array_intersect_key($portable['byId'], $articles),
        'Opposite incremental publication orders converge on both canonical paths');
    expect($later['aliases']['saint-aubin'] === $id, 'The historically bare route keeps its actual first owner');
}
expect(PagePaths::build($articles, 'fr', $portable) === $portable, 'Existing readers accept the promoted registry');
expect(PagePaths::build($articles, 'fr', $portable, $ids) === $portable, 'Repeating a promotion is idempotent');
expect(PagePaths::legacy($articles, 'first', 'first') === 'first', 'The recorded legacy slug stays resolvable');

$rolledBack = $portable;
foreach ($ids as $id) {
    $rolledBack['byId'][$id] = $legacy['byId'][$id];
    $rolledBack['aliases'][$portable['byId'][$id]] = $id;
}
$read = PagePaths::build($articles, 'fr', $rolledBack);
expect($read['byId'] === $legacy['byId'] && $read['aliases'][$path] === 'first', 'Rollback keeps portable links and restores old canonical routes');
expect(PagePaths::build($articles, 'fr', $rolledBack, $ids) === $portable, 'The same migration can be reapplied');

$blocked = PagePaths::build($articles, 'fr', ['aliases'=>[$path=>'withdrawn']], $ids);
expect($blocked['byId']['first'] === $legacy['byId']['first']
    && !isset($blocked['bySlug'][$path]) && !isset($blocked['aliases'][$path]), 'A withdrawn claim blocks promotion without leaking an alias');
$duplicate = ['first'=>$a, 'second'=>$make('second', '39476')];
expect(PagePaths::build($duplicate, 'fr', portableIds: ['first']) === PagePaths::build($duplicate, 'fr'),
    'An unselected duplicate candidate blocks promotion and both subjects survive');
$fold = [
    'one'=>['id'=>'one','title'=>'Alpha','type'=>'Chanson'],
    'two'=>['id'=>'two','title'=>'Álpha','type'=>'Chanson'],
];
$expected = PagePaths::build($fold, 'fr', portableIds:array_keys($fold));
foreach (array_keys($fold) as $first) {
    $prior = PagePaths::build([$first=>$fold[$first]], 'fr', portableIds:[$first]);
    $copy = ['one'=>$fold['one']];
    $fresh = PagePaths::arrivals(['portableVersion'=>1], 'fr', $fold, $copy, $prior);
    $later = PagePaths::build($fold, 'fr', $prior, $fresh);
    expect($later['byId'] === $expected['byId'], 'Folded titles converge with only the newcomer selected');
    expect($later['aliases']['alpha-chanson'] === $first, 'Former shared claim stays with the first owner');
    expect(PagePaths::retainsMove($later, $fold[$first], 'alpha-chanson'), 'Reversal recognizes the intervening split');
    $wrong = $later;
    $wrong['byId'][$first] = 'unrelated';
    expect(!PagePaths::retainsMove($wrong, $fold[$first], 'alpha-chanson'), 'An unrelated rename is never reversed');
    unset($wrong['aliases']['alpha-chanson']);
    $wrong['byId'] = $later['byId'];
    expect(!PagePaths::retainsMove($wrong, $fold[$first], 'alpha-chanson'), 'Reversal also needs the retained claim');
    $export = PagePaths::exported($copy, 'fr', $prior, $later);
    expect($export['byId'] === ['one'=>$later['byId']['one']], 'Export cannot win an invisible competition');
    expect(!in_array('two', $export['aliases'], true), 'Hidden subject never appears among exported aliases');
}
$year = ['presentation'=>'release','value'=>'1977-05-01','status'=>'documented','refs'=>['release']];
$dated = array_map(static fn(array $item): array => $item + ['facts'=>[$year]], $fold);
$prior = PagePaths::build(['one'=>$dated['one']], 'fr', portableIds:['one']);
$fresh = PagePaths::arrivals(['portableVersion'=>1], 'fr', $dated, ['one'=>$fold['one'],'two'=>$dated['two']], $prior);
expect($fresh === ['two'], 'An incumbent with changed export rights cannot be reselected');
expect(PagePaths::build($dated,'fr',$prior,$fresh)['byId']['one'] === 'alpha-chanson-1977', 'Keep the earlier path');
$withDay = $articles + ['day'=>['id'=>'day', 'title'=>'2026-12-21', 'type'=>'Date du calendrier']];
expect(PagePaths::build($withDay, 'fr', portableIds: [...$ids, 'day'])['byId']['day'] === '2026-12-21',
    'The canonical date remains reserved');

echo "Legacy continuity, collisions, opposite orders, replay and rollback verified.\n";

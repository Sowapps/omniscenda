<?php

declare(strict_types=1);

use App\PrivateV1\RedirectInventory;

require __DIR__.'/slug-fixture.php';

$read = ['byId'=>['one'=>'new','two'=>'other'], 'bySlug'=>['new'=>'one','other'=>'two'],
    'aliases'=>['old'=>'one','early'=>'two']];
$export = ['byId'=>['one'=>'new'], 'bySlug'=>['new'=>'one'], 'aliases'=>['old'=>'one']];
$state = ['pageRegistry'=>['fr'=>['aliases'=>['forbidden'=>'three','old'=>'one']]]];
$english = ['byId'=>['two'=>'new'], 'bySlug'=>['new'=>'two'], 'aliases'=>['old'=>'two']];
$report = RedirectInventory::report($state, ['en'=>[$english,$english], 'fr'=>[$read,$export]]);
slugExpect($report['rows'][1]['id'] === 'two' && $report['rows'][1]['slug'] === 'old', 'Language-specific ownership');
slugExpect($report['summary']['fr'] === ['primary'=>2,'redirect'=>2,'reserved'=>1], 'Distinct effective roles');
slugExpect(!str_contains(json_encode($report), 'forbidden'), 'Hidden reservation stays private');
$rows = array_column($report['rows'], null, 'slug');
slugExpect($rows['early']['exportPrimary'] === null && $rows['old']['exportPrimary'] === 'new', 'Independent export rights');
slugExpect($rows['new']['kind'] === 'primary' && $rows['old']['kind'] === 'redirect', 'Primary is not a redirect');
foreach (['duplicate','transfer','export','missing','double','mismatch','unknown'] as $fault) {
    $broken = $read;
    $copy = $export;
    match ($fault) {
        'duplicate' => $broken['aliases']['new'] = 'one',
        'transfer' => $broken['aliases']['old'] = 'two',
        'export' => $copy['aliases']['old'] = 'two',
        'missing' => $copy['byId'] = [],
        'double' => $copy['bySlug']['alt'] = 'one',
        'mismatch' => $copy['byId']['one'] = 'alt',
        'unknown' => $copy['aliases']['unrelated'] = 'unknown',
    };
    try {
        RedirectInventory::report($state, ['fr'=>[$broken,$copy]]);
    } catch (RuntimeException) {
        continue;
    }
    throw new LogicException('Conflicting route was accepted.');
}
echo "Inventory checks passed.\n";

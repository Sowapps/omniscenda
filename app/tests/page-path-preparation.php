<?php

declare(strict_types=1);

use App\PrivateV1\{AddressChange, PageLibrary, PagePreparation, PageShelf, PageShelfWriter};

spl_autoload_register(static function (string $class): void {
    if (str_starts_with($class, 'App\\PrivateV1\\')) {
        require dirname(__DIR__) . '/src/' . str_replace('\\', '/', substr($class, 4)) . '.php';
    }
});

function expect(bool $ok, string $test): void
{
    if (!$ok) {
        throw new RuntimeException($test);
    }
}

// Avoid any instance or persistent cache. The edition only uses temporary streams.
putenv('OS_PAGE_CACHE=/dev/null');
$rule = ['read'=>true, 'reference'=>true, 'quote'=>false, 'export'=>true, 'revoked'=>false, 'attribution'=>'Synthetic'];
$source = static fn(string $id, array $policy): array => [
    'id'=>$id, 'title'=>'Synthetic reference', 'locator'=>'Entry 1', 'url'=>"https://example.invalid/$id",
    'edition'=>str_repeat('1', 64), 'policy'=>$policy,
];
$commune = [
    'id'=>'town', 'title'=>'Saint-Aubin', 'type'=>'Commune française', 'kind'=>'subject', 'slug'=>'old-town',
    'published'=>true, 'allowed'=>true, 'lang'=>'fr', 'revision'=>1, 'policy'=>$rule,
    'lead'=>'Notice de test.', 'leadRefs'=>['main'], 'sections'=>[], 'relations'=>[],
    'sources'=>[$source('main', $rule), $source('cog', $rule) + ['researchCase'=>'addition']],
    'facts'=>[['id'=>'geography.insee', 'label'=>'Code INSEE', 'status'=>'documented', 'value'=>'39476',
        'reason'=>'', 'refs'=>['cog']]],
];
$state = ['catalog'=>['town'=>$commune], 'legacyPaths'=>['old-town'=>'town']];
$stream = tmpfile() ?: throw new RuntimeException('Cannot open a temporary test stream.');
$path = 'saint-aubin-commune-francaise-39476';
$legacy = PagePreparation::reserve($state, [], ['town']);
expect($legacy['fr']['byId']['town'] === 'saint-aubin', 'Ordinary reservation keeps the established policy');
$preview = PagePreparation::reserve($state, [], ['town'], portableIds: ['town']);
expect($preview['fr']['byId']['town'] === $path && $preview['fr']['aliases']['saint-aubin'] === 'town', 'Full preparation carries portable identity facts and keeps the old route');
expect($preview['en']['byId']['town'] === 'saint-aubin-french-commune-39476', 'Both language registries are returned');
expect(!isset($state['pageRegistry']), 'Preparing reservations leaves the input state intact');

$restricted = $state;
$restricted['catalog']['town']['sources'][1]['policy']['export'] = false;
$ordinary = PagePreparation::reserve($restricted, [], ['town']);
expect(PagePreparation::reserve($restricted, [], ['town'], portableIds: ['town']) === $ordinary,
    'A readable code with restricted export rights stays out of the promoted address');

$activated = $state + ['pageRegistry'=>$preview];
$writer = new PageShelfWriter($stream);
(new PagePreparation('fr-ca'))->write($writer, $state, ['reservedPaths'=>$preview],
    static function (array $view): void {});
$writer->finish([]);
$shelf = PageShelf::open($stream, false);
expect($shelf !== null, 'The prepared file opens');
foreach ([false, true] as $export) {
    $served = $shelf->for($export);
    $library = PageLibrary::build($activated, 'fr-ca', $export);
    expect($served['urls']['town'] === "/fr/wiki/$path?lang=fr-ca" && $served['urls'] === $library['urls'],
        'Both real URL producers use the reservation and preserve locale options');
    expect($served['registry']['aliases']['saint-aubin'] === 'town' && $served['registry']['bySlug'][$path] === 'town',
        'The prepared lookup resolves the former and current path to the same subject');
    expect($served['legacy']['old-town'] === 'town', 'The old reader registry retains the technical slug');
}
fclose($stream);

$change = AddressChange::propose($state, [], false);
expect($change['summary']['fr'] === ['move'=>1], 'A complete title is eligible');
$installed = $state + ['portableVersion'=>1, 'pageRegistry'=>$change['registry'], 'portableMoves'=>$change['delta']];
$reverse = AddressChange::propose($installed, [], true);
expect($reverse['registry']['fr']['byId']['town'] === 'saint-aubin' && $reverse['registry']['fr']['aliases'][$path] === 'town',
    'Reversal restores the canonical name and keeps the new one');
expect(AddressChange::propose($installed, [], false)['summary']['fr'] === ['unchanged'=>1], 'Replay does not move names twice');
$arrival = array_replace($commune, ['id'=>'second','slug'=>'other-town','facts'=>[array_replace($commune['facts'][0],['value'=>'10334'])]]);
$installed['catalog']['second'] = $arrival;
$result = PagePreparation::reserve($installed, [], ['second']);
expect($result['fr']['byId']['second']==='saint-aubin-commune-francaise-10334', 'First reservation of a new subject after activation');
expect($result['fr']['aliases']['saint-aubin']==='town', 'Arrival keeps the original unqualified route');
$copy = PageLibrary::build($installed,'fr',true);
expect($copy['registry']['byId']['second']===$result['fr']['byId']['second'], 'The export agrees on the new subject');
$withheld = $state + ['pageRegistry'=>['fr'=>['aliases'=>[$path=>'withdrawn']]]];
expect(AddressChange::propose($withheld, [], false)['summary']['fr'] === ['conflict'=>1], 'A hidden reservation is not available');
echo "Reservation, preparation, read and export URL producers verified.\n";

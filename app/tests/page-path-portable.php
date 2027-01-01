<?php

declare(strict_types=1);

use App\PrivateV1\PagePaths;

require dirname(__DIR__) . '/src/PrivateV1/PagePaths.php';

function expectPath(array $article, ?string $expected, string $test, string $lang = 'fr'): void
{
    $actual = PagePaths::portable($article, $lang);
    if ($actual !== $expected) {
        throw new RuntimeException($test . ': ' . var_export($actual, true));
    }
}

$country = ['id'=>'geography.country', 'value'=>'France', 'status'=>'documented', 'refs'=>['cog']];
$code = ['label'=>'Code INSEE', 'value'=>'39476', 'status'=>'documented', 'refs'=>['cog']];
$commune = ['id'=>'first', 'title'=>'Saint-Aubin', 'type'=>'Commune', 'facts'=>[$country, $code]];
$path = 'saint-aubin-commune-francaise-39476';
expectPath($commune, $path, 'Include country, type and municipal code');
expectPath(array_replace($commune, ['id'=>'second', 'facts'=>[$code, $country, $code]]), $path, 'Identity facts travel independently of record and fact order');
expectPath($commune, 'saint-aubin-french-commune-39476', 'Use the requested route language', 'en');
expectPath(array_replace($commune, ['type'=>'Commune française', 'facts'=>[$code]]), $path, 'An explicit French classification supplies the country');
expectPath(array_replace($commune, ['title'=>'Saint-Aubin (commune française)']),
    'saint-aubin-commune-francaise-39476', 'Keep the type once when it is already in the title');
expectPath(array_replace($commune, ['facts'=>[$country, array_replace($code, ['value'=>'2A004'])]]),
    'saint-aubin-commune-francaise-2a004', 'A Corsican code keeps all characters');
expectPath(array_replace($commune, ['facts'=>[$country, array_replace($code, ['value'=>'01001'])]]),
    'saint-aubin-commune-francaise-01001', 'A leading zero survives');

foreach ([
    'missing country'=>[$code],
    'only country'=>[$country],
    'wrong country'=>[array_replace($country, ['value'=>'Canada']), $code],
    'different codes'=>[$country, $code, array_replace($code, ['value'=>'39477'])],
    'estimated code'=>[$country, array_replace($code, ['status'=>'estimated'])],
    'uncited code'=>[$country, array_replace($code, ['refs'=>[]])],
    'other municipality code'=>[$country, $code + ['target'=>'another-town']],
    'postal code'=>[$country, array_replace($code, ['label'=>'Code postal'])],
    'malformed code'=>[$country, array_replace($code, ['value'=>'39476 in France'])],
] as $test => $facts) {
    expectPath(array_replace($commune, ['facts'=>$facts]), null, $test);
}
expectPath(array_replace($commune, ['type'=>'Commune française',
    'facts'=>[$code, array_replace($country, ['value'=>'Canada'])]]), null, 'Contradictory country defeats the French classification');

$year = ['presentation'=>'release', 'value'=>'1977-05-01', 'status'=>'documented', 'refs'=>['release']];
$song = ['id'=>'song', 'title'=>'Horizons', 'type'=>'Chanson', 'facts'=>[$year]];
expectPath($song, 'horizons-chanson-1977', 'A unique cited year appears on the first arrival');
expectPath(array_replace($song, ['title'=>'Chanson des horizons']), 'chanson-des-horizons-1977', 'A type already in the title is kept once');
expectPath(array_replace($song, ['facts'=>[$year + ['target'=>'release']]]), 'horizons-chanson', 'A related year is not the subject year');
expectPath(array_replace($song, ['facts'=>[$year, array_replace($year, ['value'=>'1978'])]]),
    'horizons-chanson', 'Conflicting years are omitted');
expectPath(['id'=>'object', 'title'=>'Forme A', 'type'=>'Objet géométrique'], 'forme-a-objet-geometrique',
    'An unfamiliar substantive type remains usable');
expectPath(['title'=>'Horizons', 'type'=>'Article'], null, 'Generic type stays unresolved');
$definition = ['title'=>'Vélocipède', 'type'=>'Article', '_leadRefs'=>['source'], 'lead'=>'Le vélocipède est un véhicule qui roule.'];
expectPath($definition, 'velocipede-vehicule', 'A cited definition can supply its literal type');
expectPath(array_replace($definition, ['_leadRefs'=>[]]), null, 'Uncited definition');
expectPath(array_replace($definition, ['title'=>'Roue']), null, 'Definition of another subject');
expectPath(array_replace($definition, ['lead'=>'Le vélocipède est un exemple de véhicule.']), null, 'No partial class');
expectPath(['title'=>'C++','type'=>'Langage'], 'c-plus-plus-langage', 'A meaningful symbol survives');
expectPath(['title'=>'C#','type'=>'Langage'], 'c-sharp-langage', 'Distinct language');
expectPath(['title'=>str_repeat('a',64), 'type'=>'Objet'], null, 'A long candidate is never blindly truncated');
expectPath(['id'=>'day', 'title'=>'2026-12-21', 'type'=>'Date du calendrier'], null, 'Calendar paths keep their special allocator');

echo "Portable candidates, evidence boundaries and deduplication verified.\n";

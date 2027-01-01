<?php

declare(strict_types=1);

use App\PrivateV1\{AddressChange, PageLibrary, PagePaths, PagePreparation, PageShelf, PageShelfWriter};

require __DIR__.'/slug-fixture.php';
putenv('OS_PAGE_CACHE=/dev/null');
$state = slugExample() + ['portableVersion'=>1, 'slugRevision'=>1];
$rules = PagePaths::rules($state);
$row = $state['catalog']['one'];
$state['catalog']['one']['variants']['fact.identity.tradition.value'] = [
    ['lang'=>'en','text'=>'Greece','reviewed'=>true,'revision'=>1],
];
foreach (['fr'=>'athena-divinite-hellas','en'=>'athena-greece-deity'] as $lang=>$slug) {
    $reserved = PagePreparation::reserve($state, [], ['one']);
    slugExpect(($reserved[$lang]['byId']['one'] ?? '') === $slug, "First reservation in $lang");
    $stream = tmpfile();
    $writer = new PageShelfWriter($stream);
    (new PagePreparation($lang))->write($writer, $state, [], static function (array $view): void {});
    $writer->finish([]);
    $shelf = PageShelf::open($stream, false);
    $translation = $lang === 'fr' ? '/en/wiki/athena-greece-deity' : '/fr/wiki/athena-divinite-hellas';
    slugExpect($shelf->about('one')['translation'][0] === $translation, 'Cross-language link is canonical');
    foreach ([false,true] as $export) {
        $served = $shelf->for($export);
        $library = PageLibrary::build($state, $lang, $export);
        slugExpect($served['urls']['one'] === "/$lang/wiki/$slug" && $served['urls'] === $library['urls'],
            'Prepared and live projections agree');
    }
    fclose($stream);
    slugExpect(!PagePaths::agrees($row, null, $lang, $rules), 'A restricted value never enters a slug');
    $slug = $lang === 'en' ? 'athena-hellas-deity' : $slug;
    $other = array_replace($row, ['id'=>'two']);
    $other['facts'][0]['value'] = 'Testland';
    $byId = [];
    foreach ([[$row,$other],[$other,$row]] as $arrivals) {
        $known = $prior = [];
        foreach ($arrivals as $item) {
            $known[$item['id']] = $item;
            $fresh = PagePaths::arrivals($state, $lang, $known, $known, $prior);
            $prior = PagePaths::build($known, $lang, $prior, $fresh, $rules);
        }
        slugExpect($prior['byId']['one'] === $slug && (!$byId || $byId === $prior['byId']), 'Order independence');
        $byId = $prior['byId'];
    }
}
foreach (['missing-fact'=>['facts'=>[]], 'unknown-type'=>['type'=>'Article'],
    'contradictory-facts'=>['facts'=>[$row['facts'][0], array_replace($row['facts'][0], ['value'=>'Other'])]],
    'length'=>['title'=>str_repeat('Mot ', 30).'fin']] as $reason=>$replace) {
    $example = array_replace($row, $replace);
    slugExpect(PagePaths::portable($example, 'fr', $rules, $detail) === null && $detail === $reason, $reason);
    $registry = PagePaths::build(['one'=>$example], 'fr', [], ['one'], $rules);
    $name = $registry['byId']['one'];
    slugExpect(mb_strlen($name) <= 64 && $registry['bySlug'][$name] === 'one', 'Provisional page retained');
}
$restricted = $state;
$restricted['catalog']['one']['sources'][1]['policy']['export'] = false;
$public = PagePreparation::reserve($restricted, [], ['one']);
slugExpect(!str_contains($public['fr']['byId']['one'], 'hellas'), 'Export restriction on the source is effective');
$unseen = $state;
$unseen['catalog']['one']['type'] = 'Sculpture monumentale expérimentale';
$unlisted = AddressChange::propose($unseen, [], false);
slugExpect($unlisted['report']['fr'][0]['detail'] === 'unregistered-type', 'An unknown label needs review');
$other = array_replace($row, ['title'=>'Athena', 'id'=>'two']);
$visible = ['one'=>$row, 'two'=>$other];
$exportable = ['one'=>$row];
$public = PagePaths::reader($state, 'fr', $visible, $exportable, [], $rules);
slugExpect($public['byId']['one'] === 'athena-divinite-hellas', 'Restricted evidence cannot split another slug');
$other['title'] = str_repeat('de ', 22).'T';
$public = PagePaths::reader($state, 'fr', ['two'=>$other], [], [], $rules);
slugExpect(mb_strlen($public['byId']['two']) <= 64, 'Bounded even when the offer is withheld');
slugExpect(!array_filter(array_keys($public['aliases']), static fn($slug) => mb_strlen((string)$slug) > 64),
    'No long generated alias');
$one = ['id'=>'one','title'=>'Same','type'=>'Chanson',
    'facts'=>[['id'=>'release','presentation'=>'year','status'=>'documented','value'=>'1982','refs'=>['main']]]];
$two = array_replace($one, ['id'=>'two']);
$two['facts'][0]['value'] = '1983';
$private = PagePaths::reader($state, 'fr', ['one'=>$one,'two'=>$two], [], [], $rules);
slugExpect(!str_contains(json_encode($private), '1982'), 'No withheld year in a provisional name');
$unseen['catalog']['one']['title'] = str_repeat('Long ',25);
$long = AddressChange::propose($unseen, [], false);
slugExpect($long['report']['fr'][0]['detail'] === 'unregistered-type+length', 'Both diagnoses survive');
$twins = $state;
$twins['catalog']['one']['title'] = str_repeat('Long ',14).'Fin';
$twins['catalog']['two'] = array_replace($twins['catalog']['one'], ['id'=>'two','slug'=>'old-two']);
foreach (['fr','en'] as $language) {
    $read = PageLibrary::build($twins, $language, false)['registry'];
    $copy = PageLibrary::build($twins, $language, true)['registry'];
    $chooser = array_key_first($read['groups']);
    slugExpect($chooser && $read['byId'] === $copy['byId'] && mb_strlen($read['byId'][$chooser]) <= 64
        && $read['groups'][$chooser]['slug'] === $read['byId'][$chooser]
        && $copy['groups'][$chooser]['slug'] === $read['byId'][$chooser], 'One bounded chooser across projections');
}
$state['catalog']['one']['facts'] = [];
$report = AddressChange::propose($state, [], false);
slugExpect($report['report']['fr'][0]['detail'] === 'missing-fact', 'Report identifies missing evidence');
echo "Verified bilingual first arrivals, provisional names, active rules and projected facts.\n";

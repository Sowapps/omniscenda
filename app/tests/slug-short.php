<?php
declare(strict_types=1);

use App\PrivateV1\PagePaths;

require __DIR__.'/slug-fixture.php';
$reviewed = json_decode(file_get_contents(dirname(__DIR__).'/src/PrivateV1/reviewed-short.json'), true, 6, JSON_THROW_ON_ERROR);
foreach (['fr','en'] as $lang) {
    $owners = [];
    foreach ($reviewed as $title=>[$type,$fr,$en]) {
        $path = PagePaths::portable(compact('title','type'), $lang);
        slugExpect($path && mb_strlen($path) <= 64 && !isset($owners[$path]), "Distinct compact title for $title in $lang");
        $owners[$path] = true;
    }
    $rfc = ['type'=>'Spécification Internet', 'title'=>'RFC 99999 — '.str_repeat('texte ',14)];
    slugExpect(str_starts_with(PagePaths::portable($rfc,$lang), 'rfc-99999-'), 'Whole standard number');
    $rfc['title'] = 'RFC 99999 et RFC 99998 — '.str_repeat('texte ',14);
    slugExpect(PagePaths::portable($rfc,$lang) === null, 'No arbitrary choice between standards');
    foreach (['avec 9111', 'Avec 9111', '— Comparaison avec 9111', '— RFC 9111', '— Comparaison avec RFC9111', '— Avec X9111', '— Avec /9111', '— HTTP/1.1 et 9111', 'et 9111'] as $other) {
        $rfc['title'] = 'RFC 9110 '.$other.' — Comparaison de deux spécifications';
        slugExpect(PagePaths::portable($rfc,$lang) !== 'rfc-9110-'.($lang === 'fr' ? 'specification-internet' : 'internet-specification'), 'No shared prefix shortcut');
    }
    $boundary = ['title'=>'Alternance des couleurs du jeu des arches','type'=>'Règle de jeu',
        'facts'=>[['id'=>'identity.reference','value'=>'Version V2','status'=>'documented','refs'=>['public']]]];
    $without = $boundary;
    $boundary['facts'][] = ['id'=>'identity.short-name','value'=>'Jeu des arches alternance couleurs','status'=>'documented','refs'=>['public']];
    $bounded = PagePaths::portable($boundary, $lang);
    slugExpect($bounded !== null && str_ends_with($bounded, '-version-v2'), 'Final qualifier crosses length boundary');
    if ($lang === 'en') {
        slugExpect(PagePaths::portable($without, $lang) === null && !PagePaths::agrees($boundary, $without, $lang),
            'An unavailable short form cannot rescue an oversized qualified slug');
    }
    $boundary['title'] = 'Alternance chromatique horizontale symétrique';
    $boundary['facts'][0]['value'] = 'Version V2027-01-03';
    $boundary['facts'][1]['value'] = 'Alternance symétrique';
    $plain = $boundary;
    array_pop($plain['facts']);
    slugExpect(PagePaths::portable($plain, $lang) === null
        && PagePaths::portable($boundary, $lang) === 'alternance-symetrique-regle-de-jeu-version-v2027-01-03',
        'Both languages overflow after normalization and preserve the version');
    $configured = slugExample();
    $rules = PagePaths::rules($configured + ['slugRevision'=>1]);
    $named = $configured['catalog']['one'];
    $named['title'] = str_repeat('Alpha ', 10).'Hellas';
    slugExpect(PagePaths::portable($named, $lang, $rules) === null, 'Configured title overflows');
    $named['facts'][] = array_replace($boundary['facts'][1], ['value'=>'Athéna']);
    $expected = $configured['catalog']['one'];
    slugExpect(PagePaths::portable($expected, $lang, $rules) === ($lang === 'fr' ? 'athena-divinite-hellas' : 'athena-hellas-deity')
        && PagePaths::portable($named, $lang, $rules) === PagePaths::portable($expected, $lang, $rules),
        'Configured format preserves its mandatory qualifier');
    unset($named['facts'][0]);
    $named['facts'] = array_values($named['facts']);
    slugExpect(PagePaths::portable($named, $lang, $rules) === null, 'Missing mandatory qualifier stays unavailable');
    $identity = $boundary;
    $identity['facts'][1]['value'] = str_repeat('a', 40);
    foreach (['DE-2027','2027'] as $value) {
        $identity['facts'][0]['value'] = 'Version '.$value;
        slugExpect(PagePaths::portable($identity, $lang) === null, 'Never drop part of an oversized reference');
        $fit = $identity;
        $fit['facts'][1]['value'] = 'Version Alpha';
        $slug = PagePaths::portable($fit, $lang);
        slugExpect($slug && str_ends_with($slug, '-version-'.strtolower($value)), 'Both parts of a cited reference survive');
    }
    $town = ['title'=>str_repeat('Belrive-', 6).'Nord','type'=>'Commune française',
        'facts'=>[['id'=>'geography.insee','value'=>'01001','status'=>'documented','refs'=>['public']]]];
    $longTown = $town;
    $town['facts'][] = array_replace($boundary['facts'][1], ['value'=>'Belrive Nord']);
    slugExpect(PagePaths::portable($longTown, $lang) === null && !PagePaths::agrees($town, $longTown, $lang)
        && PagePaths::portable($town, $lang) === 'belrive-nord-'.($lang === 'fr' ? 'commune-francaise' : 'french-commune').'-01001',
        'Oversized commune keeps its verified code and needs a public compact name');
    $edition = $town;
    $edition['facts'][] = ['presentation'=>'year','value'=>2026,'status'=>'documented','refs'=>['public']];
    $edition['facts'][] = array_replace($boundary['facts'][0], ['value'=>'Version DE-2027']);
    $qualified = PagePaths::portable($edition, $lang);
    slugExpect($qualified && str_ends_with($qualified, '-01001-2026-version-de-2027'),
        'A cited commune name preserves both code and distinguishing facts');
    $edition['facts'][] = array_replace($boundary['facts'][0], ['value'=>'Version 2027']);
    slugExpect(PagePaths::portable($edition, $lang) === null, 'Contradictory commune references are refused');
    $town['facts'][] = array_replace($town['facts'][0], ['value'=>'01002']);
    slugExpect(PagePaths::portable($town, $lang) === null, 'A short name cannot settle conflicting codes');
    $subject = ['id'=>'one','title'=>str_repeat('variation ',9).'de cadence','type'=>'Grandeur mécanique'];
    $short = ['id'=>'identity.short-name','value'=>'Cadence à froid','status'=>'documented','refs'=>['public']];
    $row = $subject + ['facts'=>[$short]];
    slugExpect(str_starts_with(PagePaths::portable($row,$lang), 'cadence-a-froid-'), 'Cited compact name');
    slugExpect(!PagePaths::agrees($row, $subject, $lang), 'A withheld name cannot decide a slug');
    $row['facts'][] = array_replace($short,['value'=>'Autre nom']);
    slugExpect(PagePaths::portable($row,$lang) === null, 'Disagreement stays pending');
    $row['facts'] = [array_replace($short,['refs'=>[]])];
    slugExpect(PagePaths::portable($row,$lang) === null, 'No unreferenced shortcut');
    $row['facts'] = [$short,array_replace($short,['id'=>'identity.reference','value'=>'DOC A12'])];
    slugExpect(str_ends_with(PagePaths::portable($row,$lang), '-doc-a12'), 'Preserve the documented qualifier');
    $other = array_replace($row,['id'=>'two']);
    $other['facts'][1]['value'] = 'DOC B27';
    $set = ['one'=>$row,'two'=>$other];
    $forward = PagePaths::build($set,$lang,[],array_keys($set), eligible: $set);
    $reverse = PagePaths::build(array_reverse($set,true),$lang,[],array_reverse(array_keys($set)), eligible: $set);
    slugExpect($forward['byId'] == $reverse['byId'] && $forward['byId']['one'] !== $forward['byId']['two'], 'Stable homonyms');
    slugExpect(max(array_map('mb_strlen', $forward['byId'])) <= 64, 'Bounded chooser and members');
}
echo "Verified full short names, official numbers, both languages, ambiguity and rights.\n";

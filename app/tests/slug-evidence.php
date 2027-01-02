<?php
declare(strict_types=1);

use App\PrivateV1\{PagePaths, ReviewedNames};

require __DIR__.'/slug-fixture.php';
$types = json_decode(file_get_contents(dirname(__DIR__).'/src/PrivateV1/reviewed-names.json'), true, 12, JSON_THROW_ON_ERROR);
foreach ($types['bindings'] as $digest=>$type) {
    slugExpect(strlen($digest) === 64 && ctype_xdigit($digest) && isset($types['types'][$type]), 'Orphaned classification');
}
foreach ($types['titles'] ?? [] as $digest=>$name) {
    slugExpect(strlen($digest) === 64 && ctype_xdigit($digest) && ReviewedNames::validTitle($name), 'Invalid navigation title');
}
slugExpect(ReviewedNames::validTitle('1984') && !ReviewedNames::validTitle('  '), 'Numeric titles retain their spelling');
slugExpect(!ReviewedNames::validTitle('article-'.str_repeat('a',24)), 'No private identifiers');
$specific = ['title'=>'Lac Michigan', 'type'=>'Lac'];
slugExpect(ReviewedNames::englishTitle($specific) === 'Lake Michigan', 'Use public title and type only');
slugExpect(ReviewedNames::englishTitle(array_replace($specific, ['type'=>'Article'])) === null, 'Loss of public class');
foreach (json_decode(file_get_contents(dirname(__DIR__).'/manual/class-reductions.json'), true, 8, JSON_THROW_ON_ERROR) as $from=>$to) {
    slugExpect(!isset($types['types'][$from]) && isset($types['types'][$to]), 'Invalid class reduction');
}

$row = ['title'=>'Alpha', 'type'=>'Article', 'lead'=>'Alpha est un phénomène optique qui dévie la lumière.', '_leadRefs'=>['visible']];
slugExpect(PagePaths::portable($row,'en') === 'alpha-optical-phenomenon', 'New supported class');
slugExpect(PagePaths::portable($row,'fr') === 'alpha-phenomene-optique', 'French class');
slugExpect(!PagePaths::agrees($row, null, 'en'), 'Withheld definition excluded');
slugExpect(PagePaths::portable(array_replace($row, ['title'=>'Beta']),'fr') === null, 'Other subject');
slugExpect(PagePaths::portable(array_replace($row, ['lead'=>'Alpha est un phénomène optique, ou plutôt un instrument.']),'en') === null, 'Retraction');
$copy = array_replace($row, ['id'=>'another', '_leadRefs'=>['another']]);
slugExpect(ReviewedNames::key($row) === ReviewedNames::key($copy), 'No local ID in evidence');
$copy['lead'] .= ' Nouvelle donnée.';
slugExpect(ReviewedNames::key($row) !== ReviewedNames::key($copy), 'Changed evidence');
$copy['_leadRefs'] = [];
slugExpect(ReviewedNames::key($copy) === null, 'Missing evidence');
$painting = ['title'=>'La Joconde','type'=>'Culture et arts','_publicGroup'=>'arts/peinture'];
slugExpect(PagePaths::portable($painting,'en') === 'mona-lisa-painting', 'Established English name and public class');
slugExpect(PagePaths::portable($painting,'fr') === 'la-joconde-peinture', 'Keep the original French name');
slugExpect(PagePaths::portable(array_replace($painting, ['title'=>'Joconde antique']),'en') === null, 'No keyword matching');
slugExpect(PagePaths::portable(array_replace($painting, ['_publicGroup'=>'arts/sculpture']),'fr') === null, 'No topic inference');
slugExpect(PagePaths::portable(array_diff_key($painting, ['_publicGroup'=>1]),'fr') === null, 'No title shortcut');
foreach (['fr','en'] as $lang) {
    $subject = $painting + ['id'=>'gallery'];
    $prior = PagePaths::build(['gallery'=>$subject], $lang, [], ['gallery']);
    $old = $prior['byId']['gallery'];
    foreach ([['_publicGroup'=>'another/group'], ['type'=>'Article'], ['type'=>'Unknown']] as $loss) {
        $current = PagePaths::reader(['portableVersion'=>1], $lang, ['gallery'=>array_replace($subject,$loss)], [], $prior, []);
        slugExpect($current['byId']['gallery'] === 'la-joconde' && $current['aliases'][$old] === 'gallery', 'Lost class, preserved ownership');
        $pinned = ['portableVersion'=>1, 'slugExceptions'=>[$lang=>['gallery'=>true]]];
        $fixed = PagePaths::reader($pinned, $lang, ['gallery'=>array_replace($subject,$loss)], [], $prior, []);
        slugExpect($fixed['byId']['gallery'] === $old, 'Keep reviewed exceptions');
    }
}
slugExpect(PagePaths::portable(['title'=>'Beta','type'=>'Optical phenomenon'],'fr') === 'beta-phenomene-optique', 'Unique reverse class');
slugExpect(ReviewedNames::pair('river', 'fr') === null, 'No invented meaning for ambiguous English');
$official = 'https://www.banatic.interieur.gouv.fr/commune/';
$town = ['title'=>'Lumière','type'=>'Commune française','sources'=>[['locator'=>$official.'01001-Lumi%C3%A8re']]];
slugExpect(PagePaths::portable($town,'fr') === 'lumiere-commune-francaise-01001', 'Official identifier retains zero');
slugExpect(!PagePaths::agrees($town,null,'fr'), 'No withheld source');
foreach (['01002-Beta', '00000-Lumière', '01001-Lumière?redirect', '01001-Lumière#test'] as $tail) {
    $invalid = array_replace($town, ['sources'=>[['url'=>$official.$tail]]]);
    slugExpect(PagePaths::portable($invalid,'fr') === null, 'Official URL must identify exactly this town');
}
$town['facts'][] = ['id'=>'insee','status'=>'documented','refs'=>['a'],'value'=>'01002'];
slugExpect(PagePaths::portable($town,'en') === null, 'Conflicting identifiers');
echo "Verified bilingual vocabulary, public navigation and official identity boundaries.\n";

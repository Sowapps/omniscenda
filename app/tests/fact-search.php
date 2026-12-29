<?php

declare(strict_types=1);

/** A figure or a date is found in any subject, only when its text proves it, and never against another kind of measure. No network, no private instance. */

use App\PrivateV1\{FactSearch, PageSearch, StatedValue};

require dirname(__DIR__) . '/vendor/autoload.php';

$check = static function (bool $ok, string $message): void {
    if (!$ok) {
        throw new RuntimeException($message);
    }
};
$proves = static fn(string $value, string $operator, string $asked, string $lang = 'fr', string $label = 'Mesure'): bool => array_any(StatedValue::read($value, $lang, $label),
    static fn(array $one): bool => array_any(StatedValue::read($asked, $lang), static fn(array $two): bool => StatedValue::proves($one, $operator, $two)));

foreach ([['environ 140 m', '>', '100 m'], ['environ 140 m', '<', '0,2 km'], ["jusqu'à 407 m", '<', '500 m'], ['5 g par litre', '>', '4 g par litre'], ['90 kilomètres par heure', '>', '80 km/h'], ['90 km/h en ville', '>', '80 km/h'], ['658 m au nord', '>', '600 m'], ['14,8 millions d\'hectares', '>', '100 000 km²'], ['moins de 1 %', '<', '1 %'],
    ['plus de 70 000', '>', '70 000'], ['plus de 120 pays et territoires', '>', '100'], ['quelque 80 habitants', '=', '80'], ['environ 442 m', '=', '442 m'], ['environ 442 m', '>', '400 m'], ['vers 1850', '<', '1900'], ['vers 1850', '=', '1850'], ['5 g au litre', '>', '4 g au litre'], ['80 habitants', '>', '50 habitants'], ['49,6 °C', '>', '49 °C'],
    ['entre 45 % et 65 %', '>=', '45 %'], ['entre 5 et 7 m', '<', '8 m'], ['4 kcal/g (17 kJ/g)', '>', '3 kcal/g'], ['environ 150 millions d’années', '>', '100 millions d\'années'], ['6,8 milliards', '>', '6 milliards'],
    ['16 octobre 1846', '<', '1850'], ['16 octobre 1846', '=', '1846'], ['16 octobre 1846', '=', 'XIXe siècle'], ['années 1950', '=', 'années 1950'], ['mars 1969', '>', '1968'], ['1er août 2020', '>', '31 juillet 2020'],
    ["jusqu'au début de 1969", '=', '1969'], ['au moins depuis les années 1960', '<', '1970'], ['à partir de 1965', '=', '1965'], ['entre 1959 et le début des années 1970', '<', '1980'], ['1889-03-31', '=', 'mars 1889'],
    ['52 av. J.-C.', '<', '1000'], ['été 2005', '=', '2005'], ['1990s', '=', '1990s', 'en'], ['61,672', '>', '60,000', 'en'], ['October 16, 1846', '<', '1850', 'en'], ['100 m', '>=', '0,1 km'], ['100 m', '<=', '0,1 km']] as $row) {
    $check($proves(...$row), 'Not proved: ' . implode(' ', $row));
}
foreach ([['environ 140 m', '>', '140 m'], ['100 m', '>', '0,1 km'], ['140 m', '>', '100 kg'], ['140 m', '>', '100'], ['moins de 5 m', '>', '1 m'], ['plus de 300 m', '<', '1 km'], ['80 habitants', '>', '50 espèces'],
    ['années 1950', '>', '1955'], ['années 1950', '=', '1955'], ['1964', '>', '1200 m'], ['1 h 30', '>', '1 h'], ['14 g pour 1000 kcal', '>', '1 g'], ['4 kcal/g', '>', '3 kcal'], ['avant 1900', '>', '1800'],
    ['1972', '>', '1500 kg'], ['une vingtaine', '>', '5'], ['45 avril 1961', '=', '1961'], ['entre 1959 et le début des années 1970', '=', '1965'], ['20 km/h', '>', '10 km'], ["jusqu'à 5 m", '>', '4 m'], ['5 g par litre', '>', '4 g'], ['5 g/l', '>', '4 g'], ['5 g pour un litre', '>', '4 g'], ['5 g de sel au litre', '>', '4 g'], ['5 g au litre', '>', '4 g'], ['80 kg l’hectare', '>', '4 kg'], ['3 kg la tonne', '>', '2 kg'], ['environ 442 m', '>', '441,999 m'], ['environ 442 m', '<', '443 m'], ['vers 1850', '>', '1849'], ['circa 1850', '<', '1852'], ['5 g de sel par litre', '>', '4 g'], ['90 kilomètres par heure', '>', '80 km'], ['-5 °C', '>', '1 °C']] as $row) {
    $check(!$proves(...$row), 'Wrongly proved: ' . implode(' ', $row));
}
$check($proves('1500', '>', '1200', 'fr', 'Nombre de communes') && !$proves('1500', '=', '1500 m', 'fr', 'Nombre de communes'), 'A count of four digits is a number when its label says so.');
$check($proves('330', '>', '0,3 km', 'fr', 'Hauteur (m)'), 'The unit of a label counts.');

foreach (['cardiologie', 'eau potable', 'constitution 1787', 'en 1964', '> 5 m', 'théorème de Pythagore', 'a = b', 'lac > beaucoup', 'histoire du hamburger en france', '100 m', 'mangrove plus de temps', 'entre nous'] as $query) {
    $check(FactSearch::parse($query, 'fr') === null, "Not a condition: $query");
}
$page = static fn(string $id, string $title, string $type, array $facts, string $text = ''): array => ['title'=>$title, 'lang'=>'fr', 'subject_id'=>$id, 'url'=>"/fr/wiki/$id", 'parents'=>[],
    'technical'=>['slug'=>$id, 'revision'=>1, 'type'=>$type, 'lang'=>'fr', 'languages'=>[]], 'sources'=>[['id'=>'s', 'title'=>'Une source']], 'body'=>[
        ['key'=>'introduction', 'kind'=>'paragraph', 'text'=>'Un sujet.', 'lang'=>'fr'], ['key'=>'histoire', 'kind'=>'section', 'heading'=>'Histoire', 'text'=>$text, 'lang'=>'fr', 'children'=>[]],
        ['key'=>'facts', 'kind'=>'facts', 'lang'=>'fr', 'items'=>array_map(static fn(array $fact): array => ['title'=>$fact[0], 'value'=>$fact[1], 'status'=>$fact[2] ?? 'documented', 'refs'=>['s'], 'lang'=>'fr'], $facts)]]];
$pages = [
    'a'=>$page('a', 'Lac du Salagou', 'Lac artificiel', [["Altitude du plan d'eau", 'environ 140 m'], ['Altitude des reliefs', "jusqu'à 407 m"], ['Début des travaux', '1964'], ['Habitants évacués', 'quelque 80 habitants']],
        "Le projet est ancien. L'eau se situe à environ 140 m d'altitude. Les travaux commencent en 1964."),
    'b'=>$page('b', 'Tour Eiffel', 'Tour', [['Hauteur totale', '330 m'], ['Fin des travaux', '31 mars 1889'], ['Altitude du sol', '33 m', 'disputed']]),
    'c'=>$page('c', 'Mangrove', 'Écosystème', [['Hauteur des feuillages', '40 mètres'], ['Surface', "14,8 millions d'hectares"]]),
    'd'=>$page('d', 'Chantier naval', 'Métier', [], 'Les travaux durent, en 1964 comme avant.'),
];
$pages['e'] = $page('e', 'Tour miniature', 'Musée de la tour', [['Hauteur totale', '350 m']]);
$pages['f'] = $page('f', 'Lac de retenue', 'Lac artificiel', [['Profondeur maximale', '50 m']]);
$pages['a']['proofs'] = [FactSearch::anchor(['title'=>"Altitude du plan d'eau", 'value'=>'environ 140 m'])=>"L'eau se situe à environ 140 m d'altitude."];
foreach ($pages as $id => $row) {
    $pages[$id]['words'] = PageSearch::words($row, $pages);
}
$ids = static fn(string $query, string $lang = 'fr'): array => array_column(PageSearch::lookup($pages, $query, $lang)['hits'], 'id');
$check($ids('lac altitude > 100 m') === ['a'], 'A measure that the nine groups do not know is found.');
$check($ids('altitude > 100 m') === ['a'] && $ids('altitude supérieure à 100 m') === ['a'], 'No subject is needed, and words are as good as signs.');
$check($ids('hauteur > 30 m') === ['b', 'c', 'e'], 'Results follow their names, never the size of their values.');
$check($ids('hauteur > 30 kg') === [] && $ids('altitude > 500 m') === [], 'Another kind of measure or a value that proves nothing gives no result.');
$check($ids('travaux avant 1900') === ['b'] && $ids('travaux entre 1960 et 1970') === ['a'], 'A date is asked in words.');
$check($ids('travaux en 1964') === ['a', 'd'], 'A date in words keeps the ordinary results after the facts.');
$check($ids('habitants > 50') === ['a'] && $ids('altitude < 50 m') === [], 'A number without unit is a count, and a disputed value never answers.');
$hit = PageSearch::lookup($pages, 'lac altitude > 100 m', 'fr')['hits'][0];
$check(count($hit['stated']) === 1 && $hit['stated'][0]['sentence'] === "L'eau se situe à environ 140 m d'altitude." && $hit['stated'][0]['passage'] === 'histoire', 'A result shows the sentence that proves it and its passage.');
$check($hit['anchor'] === FactSearch::anchor(['title'=>"Altitude du plan d'eau", 'value'=>'environ 140 m']), 'A result opens its fact.');
$empty = PageSearch::lookup($pages, 'altitude > 100', 'fr');
$check($empty['hits'] === [] && $empty['stated']['near'] !== [], 'A forgotten unit is explained with the values found.');
$plain = array_map(static fn(array $row): array => array_diff_key($row, ['words'=>true]), $pages);
foreach (['lac altitude > 100 m', 'hauteur > 30 m', 'travaux en 1964', 'altitude > 100', 'zzz > 5 m'] as $query) {
    $check(PageSearch::lookup($plain, $query, 'fr') === PageSearch::lookup($pages, $query, 'fr'), "The words of a page change no result: $query");
    $check(array_slice(PageSearch::lookup($pages, $query, 'fr', 1)['hits'], 0, 1) === array_slice(PageSearch::lookup($pages, $query, 'fr')['hits'], 0, 1), "The first result stays first: $query");
}
$check(FactSearch::unmarked('lac osmeasuredate eau osmeasurelength') === 'lac eau' && FactSearch::unmarked('osmeasurenumber') === '', 'The marks of the search never leave with a page.');
// The strict comparison of the known groups answers alone, and its refusals stay.
$check(isset(PageSearch::lookup($pages, 'tour hauteur > 300 m', 'fr')['comparison']), 'A known group keeps its strict comparison.');
$check($ids('tour hauteur > 100 m') === ['b'] && $ids('lac profondeur > 20 m') === ['f'], 'A more precise nature joins its group, and a name that only cites it does not.');
$check(PageSearch::lookup(['g'=>$page('g', 'Bâtiment témoin', 'Gratte-ciel', [['Hauteur du socle', '10 m']], 'La hauteur ne dépasse pas 10 m.')], 'hauteur > 9 m', 'fr')['hits'][0]['stated'][0]['sentence'] === '',
    'A sentence that only looks like the proof is never shown.');
$dwarf = ['p'=>$page('p', 'Pluton', 'Planète naine', [['Rayon moyen volumétrique', '1 188 km']])];
foreach (['planète rayon moyen volumétrique = 1188 km', 'planète rayon > 1 km', 'rayon moyen volumétrique des planètes = 1188 km', 'rayon planète > 1 km'] as $query) {
    try {
        $check(PageSearch::lookup($dwarf, $query, 'fr')['hits'] === [], 'A dwarf planet is no planet.');
    } catch (InvalidArgumentException) {
    }
}
foreach (['tour hauteur > beaucoup', 'pont > 5 kg', 'tour hauteur = 330 m', 'tour = 330 m', 'tour hauteur > 100'] as $query) {
    try {
        PageSearch::lookup($pages, $query, 'fr');
        $check(false, "Refusal lost: $query");
    } catch (InvalidArgumentException) {
    }
}
echo "PASS search of a figure or a date in every subject\n";

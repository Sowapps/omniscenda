<?php

declare(strict_types=1);

/** What a text states reaches its page only, with the exact value and its sources, and never moves an address. No network, no private instance. */

use App\PrivateV1\{InstalledCatalogue, StatedFacts};

require dirname(__DIR__) . '/vendor/autoload.php';

$check = static function (bool $ok, string $message): void {
    if (!$ok) {
        throw new RuntimeException($message);
    }
};
$folder = sys_get_temp_dir() . '/os-stated-' . bin2hex(random_bytes(6));
mkdir("$folder/details", 0700, true);
try {
    InstalledCatalogue::check($folder);
    [$lake, $place, $bound] = ['article-' . str_repeat('a', 24), 'article-' . str_repeat('b', 24), 'article-' . str_repeat('c', 24)];
    $lead = "Le lac est à environ 140 m d'altitude.";
    $body = 'Les travaux durent 5 ans.';
    $row = ['id'=>$lake, 'kind'=>'subject', 'title'=>'Lac', 'type'=>'Article', 'lead'=>$lead, 'leadRefs'=>['s1'], 'sections'=>[['heading'=>'Histoire', 'text'=>"$body\n", 'refs'=>['s2']]],
        'facts'=>[['id'=>'measure', 'label'=>'Durée', 'value'=>'5 ans', 'status'=>'documented', 'reason'=>'', 'refs'=>['s2']]], 'relations'=>[['kind'=>'located_in', 'target'=>$bound, 'label'=>'x', 'refs'=>['s1']]]];
    $at = strpos($lead, 'environ');
    $details = ['task'=>1, 'nature'=>[hash('sha256', $lead), 'Lac artificiel'], 'read'=>[hash('sha256', $lead), hash('sha256', $body)], 'missing'=>[],
        'facts'=>[[hash('sha256', $lead), $at, $at + strlen('environ 140 m'), 'Altitude'], [hash('sha256', $body), 19, 24, 'Durée des travaux'], [hash('sha256', $body), 0, 999, 'Hors du texte']],
        'relations'=>[[hash('sha256', $lead), 'located_in', $place], [hash('sha256', $lead), 'part_of', $bound]]];
    $write = static fn(array $data): int|false => file_put_contents("$folder/details/$lake.json", json_encode($data, JSON_THROW_ON_ERROR));

    $check(StatedFacts::added([$lake=>$row]) === [$lake=>$row] && StatedFacts::seal() === '', 'Nothing changes without details.');
    $write($details);
    $page = StatedFacts::added([$lake=>$row])[$lake];
    $check($page['type'] === 'Lac artificiel' && count($page['facts']) === 2, 'A fact already in the record is not repeated, and one outside its passage is refused.');
    $check(array_intersect_key($page['facts'][1], ['label'=>1, 'value'=>1, 'refs'=>1]) === ['label'=>'Altitude', 'value'=>'environ 140 m', 'refs'=>['s1']], 'A fact shows the words of the text with the sources of its passage.');
    $check(array_column($page['relations'], 'kind', 'target') === [$bound=>'located_in', $place=>'located_in'], 'A relation of the record stays, and a stated one is added.');
    $check(array_diff_key($page, ['type'=>1, 'facts'=>1, 'relations'=>1]) === array_diff_key($row, ['type'=>1, 'facts'=>1, 'relations'=>1]), 'No word of the record changes.');

    $bare = StatedFacts::bare($page);
    $check($bare['type'] === 'Article' && $bare['relations'] === $row['relations'], 'An address is decided by the accepted record alone.');
    $check(StatedFacts::added([$lake=>['type'=>'Lac'] + $row])[$lake]['type'] === 'Lac', 'A named type stays.');

    $corrected = ['lead'=>str_replace('140', '150', $lead)] + $row;
    $page = StatedFacts::added([$lake=>$corrected])[$lake];
    $check(count($page['facts']) === 1 && count($page['relations']) === 1 && $page['type'] === 'Article', 'A corrected passage shows nothing until it is read again, the nature that it gave included.');
    $check(StatedFacts::added([$lake=>['lead'=>'·', 'sections'=>[]] + $row])[$lake]['type'] === 'Article', 'An outline receives nothing here.');

    // A number cut out of a longer one is another value, whoever wrote the file.
    foreach (['Le niveau oscille de 5 m à 10 m.'=>'5 m', 'Entre 5 et 7 km.'=>'7 km', 'Une eau à 5 g par litre.'=>'5 g', 'Une eau à 5 g de sel au litre.'=>'5 g', 'Il fait environ 15 millions de degrés Celsius.'=>'environ 15', 'Il fait bien 15 millions de degrés.'=>'15 millions', 'Il mesure 442 m.'=>'442',
        'Il couvre 5 km carrés.'=>'5 km', 'Il dure 5 h 30.'=>'5 h', 'Il fait 15 degrés Celsius.'=>'15 degrés', 'Il coûte 5 € le kilo.'=>'5 €'] as $range => $part) {
        $write(['read'=>[hash('sha256', $range)], 'facts'=>[[hash('sha256', $range), strpos($range, $part), strpos($range, $part) + strlen($part), 'Mesure']]] + $details);
        $check(StatedFacts::added([$lake=>['lead'=>$range, 'sections'=>[], 'facts'=>[]] + $row])[$lake]['facts'] === [], "A part of a range or of a rate was shown: $part");
    }
    foreach (['Il est créé en 1964 par une loi.'=>'1964', "Il mesure 1\u{202F}274\u{202F}m."=>"1\u{202F}274\u{202F}m", 'Il fait environ 15 millions de degrés Celsius.'=>'environ 15 millions de degrés Celsius'] as $sentence => $part) {
        $write(['read'=>[hash('sha256', $sentence)], 'facts'=>[[hash('sha256', $sentence), strpos($sentence, $part), strpos($sentence, $part) + strlen($part), 'Mesure']]] + $details);
        $check(count(StatedFacts::added([$lake=>['lead'=>$sentence, 'sections'=>[], 'facts'=>[]] + $row])[$lake]['facts']) === 1, "A whole value was refused: $part");
    }
    foreach (['Il ne dépasse pas 10 m.'=>'10 m', 'Il mesure environ 12 m.'=>'12 m', 'Il réunit 6 795 espèces.'=>'6 795', 'Il ouvre le 5 avril 2021.'=>'2021', 'La hausse atteint +21,67 %.'=>'21,67 %', 'Elle touche 6–9 % des adultes.'=>'6',
        'La constante vaut 73,04 ± 1,04 km.'=>'73,04', 'Le registre porte 2021-02-29.'=>'2021-02-29'] as $sentence => $part) {
        $write(['read'=>[hash('sha256', $sentence)], 'facts'=>[[hash('sha256', $sentence), strpos($sentence, $part), strpos($sentence, $part) + strlen($part), 'Mesure']]] + $details);
        $check(StatedFacts::added([$lake=>['lead'=>$sentence, 'sections'=>[], 'facts'=>[]] + $row])[$lake]['facts'] === [], "A part of a value, or a date of no calendar, was shown: $part");
    }
    $write(['read'=>[hash('sha256', $lead), hash('sha256', $body)]] + $details);
    // The same value of another measure stays, and an address or an extract does not move for what a text states.
    $page = StatedFacts::added([$lake=>['facts'=>[['label'=>'Profondeur', 'value'=>'environ 140 m', 'status'=>'documented', 'reason'=>'', 'refs'=>['a']]]] + $row])[$lake];
    $check(count($page['facts']) === 3 && $page['type'] === 'Lac artificiel' && StatedFacts::bare($page)['type'] === 'Article', 'Two measures with one value both stay, and the address keeps the type of the record.');
    $check(StatedFacts::bare(['type'=>'Biography'] + $page)['type'] === 'Biography', 'A translated type is not the one of the text.');
    $check(count(StatedFacts::accepted($page, $page)['facts']) === 1, 'An extract keeps the accepted facts only.');
    $high = 'Le sommet culmine à 1 407 m.';
    $from = strpos($high, '407');
    foreach ([[$from, $from + 5, 0], [$from - 2, $from + 5, 1], [$from - 2, $from, 0]] as [$a, $b, $shown]) {
        $write(['read'=>[hash('sha256', $high)], 'facts'=>[[hash('sha256', $high), $a, $b, 'Altitude']]] + $details);
        $check(count(StatedFacts::added([$lake=>['lead'=>$high, 'sections'=>[], 'facts'=>[]] + $row])[$lake]['facts']) === $shown, "A part of a value was shown: $a to $b.");
    }

    foreach (['{', '[]', json_encode(['facts'=>'x', 'read'=>5, 'relations'=>[1, [2]]] + $details), json_encode(['facts'=>[[1, 2], 'x', [hash('sha256', $lead), 'a', 'b', 3]]] + $details)] as $damaged) {
        file_put_contents("$folder/details/$lake.json", $damaged);
        $page = StatedFacts::added([$lake=>$row])[$lake];
        $check($page['facts'] === $row['facts'], 'Damaged details show nothing and close no page.');
    }
    echo "PASS facts stated by a text\n";
} finally {
    array_map(unlink(...), glob("$folder/details/*"));
    rmdir("$folder/details");
    rmdir($folder);
}

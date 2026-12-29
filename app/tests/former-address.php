<?php

declare(strict_types=1);

/** The address of a former title leads to its knowledge, and never takes the one of another. No network, no private instance. */

use App\PrivateV1\PagePaths;

require dirname(__DIR__) . '/vendor/autoload.php';

$check = static function (bool $ok, string $message): void {
    if (!$ok) {
        throw new RuntimeException($message);
    }
};
$row = static fn(string $id, string $title, array $former = []): array => ['id'=>$id, 'title'=>$title, 'type'=>'Article', 'relations'=>[], 'facts'=>[]] + ($former === [] ? [] : ['former'=>$former]);
$versions = [['title'=>'Lac du Salagou', 'variants'=>['title'=>[['lang'=>'en', 'text'=>'Lake Salagou']]]], ['title'=>'Salagou'], ['title'=>'Le Salagou']];
$check(PagePaths::former(['title'=>'Le Salagou'], $versions) === ['Lac du Salagou', 'Lake Salagou', 'Salagou'], 'Every former title counts, in each language, and never the present one.');
$check(PagePaths::former(['title'=>'2024'], [['title'=>'2023']]) === ['2023'], 'A title made of digits stays a text.');

$built = PagePaths::build(['a'=>$row('a', 'Le Salagou', ['Lac du Salagou'])], 'fr');
$check($built['byId']['a'] === 'le-salagou' && $built['aliases'] === ['lac-du-salagou'=>'a'], 'The former address leads to the knowledge.');
$built = PagePaths::build(['a'=>$row('a', 'Le Salagou', ['Barrage']), 'b'=>$row('b', 'Barrage')], 'fr');
$check($built['aliases']['barrage'] === 'a' && $built['byId']['b'] === 'barrage-article', 'A former address stays with its knowledge, even when another one takes this title later.');
$built = PagePaths::build(['a'=>$row('a', 'Le Salagou', ['Barrage']), 'b'=>$row('b', 'Barrage'), 'c'=>$row('c', 'Barrage')], 'fr');
$check($built['aliases']['barrage'] === 'a' && !in_array('barrage', $built['byId'], true) && count($built['groups']) === 1, 'Neither do two homonyms take it.');
$check(PagePaths::early([['id'=>'a', 'at'=>'2026-12-27T13:49:00+00:00'], ['id'=>'b', 'at'=>'2026-12-29T08:00:00+00:00']]) === ['a'=>true], 'Only the subjects published before the rule are early.');
$built = PagePaths::build(['a'=>$row('a', 'Le Salagou', ['Barrage']), 'b'=>$row('b', 'Barrage') + ['early'=>true]], 'fr');
$check($built['byId']['b'] === 'barrage' && !isset($built['aliases']['barrage']), 'An address taken before this rule never moves.');
$prior = ['byId'=>['b'=>'barrage'], 'aliases'=>[]];
$built = PagePaths::build(['a'=>$row('a', 'Le Salagou', ['Barrage']), 'b'=>$row('b', 'Barrage')], 'fr', $prior);
$check($built['byId']['b'] === 'barrage' && !isset($built['aliases']['barrage']), 'An address already given here does not move.');
$built = PagePaths::build(['a'=>$row('a', 'Un', ['Commun']), 'b'=>$row('b', 'Deux', ['Commun'])], 'fr');
$check(!isset($built['aliases']['commun']), 'An address that two knowledges had chooses none of them.');
$prior = ['byId'=>['gone'=>'lac-du-salagou'], 'aliases'=>[]];
$check(!isset(PagePaths::build(['a'=>$row('a', 'Le Salagou', ['Lac du Salagou'])], 'fr', $prior)['aliases']['lac-du-salagou']), 'An address that this site reserved for another subject stays reserved.');
echo "PASS address of a former title\n";

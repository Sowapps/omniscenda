<?php

declare(strict_types=1);

// Sections that cite the same works stay themselves across editions when nothing in them changed, and only then.
require dirname(__DIR__) . '/vendor/autoload.php';

use App\PrivateV1\{BundledKnowledge, PageLibrary, ProjectArticle, ReadingHistoryFields, WikiMarkdown};

function expect(bool $ok, string $test): void
{
    if (!$ok) {
        throw new RuntimeException($test);
    }
}

$section = static fn(string $heading, string $text, array $refs, array $more = []): array => $more + ['heading' => $heading, 'text' => $text, 'refs' => $refs];
$old = [$section('A', 'one', ['x', 'y']), $section('B', 'two', ['y', 'x']), $section('C', 'three', ['z'])];
$match = static fn(array $before, array $after): array => ReadingHistoryFields::matches($before, $after, 'sections');
expect($match($old, [...$old, $section('D', 'four', ['x', 'y'])]) === [0 => 0, 1 => 1, 2 => 2], 'Unchanged sections with the same works');
expect($match($old, array_reverse($old)) === [0 => 2, 1 => 1, 2 => 0], 'Whatever their order');
// One word, one heading or one work that changed leaves an ambiguous section unmatched, as before.
foreach ([$section('A', 'One', ['x', 'y']), $section('Z', 'one', ['x', 'y']), $section('A', 'one', ['x', 'y', 'w'])] as $changed) {
    $found = $match($old, [$changed, $old[1], $section('E', 'five', ['x', 'y']), $old[2]]);
    ksort($found);
    expect($found === [1 => 1, 2 => 3], 'A changed ambiguous section stays closed: ' . json_encode($found));
}
expect($match([$old[0], $old[0]], [$old[0], $old[0]]) === [], 'Two identical copies stay ambiguous');
// An explicit identity still decides alone.
expect($match([$section('A', 'one', ['x'], ['id' => 'first'])], [$section('A', 'one', ['x'], ['id' => 'second'])]) === [], 'Another identity is another section');
expect($match([$section('A', 'one', ['x'], ['id' => 'twice']), $section('B', 'two', ['z'], ['id' => 'twice'])], [$section('A', 'one', ['x'])]) === [], 'A duplicate identity stays ambiguous');
expect(ReadingHistoryFields::matches([['label' => 'L', 'refs' => ['x'], 'heading' => 'A', 'text' => 't']], [], 'facts') === [], 'Facts keep their own rule');

// On the published catalogue: an edition whose sections and works all remain in the current one can be read whole.
$state = BundledKnowledge::includeIn(['catalog' => ['omniscenda' => ProjectArticle::record()]], []);
$pages = PageLibrary::build($state, 'fr', false)['pages'];
$grants = WikiMarkdown::grants($state, $pages, 'fr');
$whole = 0;
foreach ($state['catalogVersions'] as $id => $versions) {
    $now = $state['catalog'][$id];
    foreach ($versions as $row) {
        $kept = $row['facts'] === $now['facts'] && str_starts_with($now['lead'], $row['lead']) && $row['relations'] === $now['relations'] && $row['title'] === $now['title'];
        foreach ($row['sections'] as $one) {
            $kept = $kept && in_array($one, $now['sections'], true);
        }
        foreach ($row['sources'] as $one) {
            $kept = $kept && in_array($one, $now['sources'], true);
        }
        if ($kept && isset($grants[$id])) {
            expect(isset($grants[$id]['revisions'][$row['revision']]), "Edition {$row['revision']} of $id lost nothing and must stay readable");
            ++$whole;
        }
    }
}
expect($whole > 50, "Too few editions compared: $whole");
echo "$whole earlier editions stay readable whole.\n";

<?php

declare(strict_types=1);

// A result shows the sentences that answer, marks the words of the query and never a whole passage.
require dirname(__DIR__) . '/vendor/autoload.php';

use App\PrivateV1\{PageSearch, WikiHtml};

$check = static function (bool $condition, string $message): void {
    if (!$condition) {
        throw new RuntimeException($message);
    }
};
$filler = static fn(int $n): string => implode(' ', array_map(static fn(int $i): string => "Une phrase sans rapport porte le numéro $i.", range(1, $n)));
$page = static fn(string $title, string $text): array => [
    'title'=>$title, 'subject_id'=>'s-' . $title, 'url'=>'/fr/wiki/' . strtolower($title), 'parents'=>[],
    'technical'=>['type'=>'Article'], 'lang'=>'fr',
    'body'=>[['kind'=>'section', 'key'=>'a', 'heading'=>'Fuites', 'lang'=>'fr', 'text'=>$text]],
];
$long = 'La valve ' . implode(' ', array_fill(0, 80, 'encore')) . ' mitrale ' . implode(' ', array_fill(0, 80, 'toujours')) . '.';
$pages = [
    'late'=>$page('Tardif', $filler(30) . "\n\nLa valve mitrale fuit ici. La suite aide à comprendre. " . $filler(20)),
    'long'=>$page('Infini', $long),
    'short'=>$page('Court', 'La valve mitrale est saine.'),
];
$hits = array_column(PageSearch::find($pages, 'mitral', 'fr'), null, 'id');
$check(count($hits) === 3, 'A result is missing.');
foreach ($hits as $id => $hit) {
    $text = explode(' › ', $hit['context'], 2)[1];
    $check(mb_strlen($text) <= 246 && str_contains($text, 'mitrale'), "$id shows " . mb_strlen($text) . ' characters.');
}
$check(str_contains($hits['late']['context'], '… La valve mitrale fuit ici. La suite aide à comprendre.'), 'The answer is not shown.');
$check($hits['short']['context'] === 'Fuites › La valve mitrale est saine.', 'A short passage changed.');
$check(str_starts_with(explode(' › ', $hits['long']['context'])[1], '… ') && str_ends_with($hits['long']['context'], ' …'), 'A cut is hidden.');

foreach (range(0, 40) as $shift) {
    // Every edge of the window falls somewhere on these numbers.
    $wide = implode(' ', array_fill(0, 30, '1 250 patients'));
    $text = 'Ainsi ' . str_repeat('mot ', $shift) . "$wide de valve mitrale $wide.";
    $shown = explode(' › ', PageSearch::find(['n'=>$page('Nombres', $text)], 'mitral', 'fr')[0]['context'], 2)[1];
    $check(mb_strlen($shown) <= 246 && preg_match('/(?<!1 )250|1(?! 250 patients)/u', $shown) === 0, "A number is cut: $shown");
}
$marks = static fn(string $text, string $query): array => array_column(array_filter(PageSearch::marked($text, $query), static fn(array $p): bool => $p[1]), 0);
$check($marks('Les Écoles de la valve.', 'ecole de la valve') === ['Écoles', 'valve'], 'Wrong marks.');
$check($marks('En 2025, puis 20251.', '2025 en') === ['2025'], 'A year breaks or marks another number.');
$check($marks('Rien ici.', '') === [] && implode('', array_column(PageSearch::marked('a <b> é', 'b'), 0)) === 'a <b> é', 'The text changed.');

$check(count(PageSearch::find(['y'=>$page('Dates', $filler(30) . ' Une revue de 2025 conclut ainsi.')], '2025', 'fr')) === 1, 'A year is not found.');
$urls = array_map(static fn(array $p): string => $p['url'], $pages);
$html = WikiHtml::render(null, $urls, 'fr', 'mitral <b>', array_values(PageSearch::find($pages, 'mitral', 'fr')), []);
$check(substr_count($html, '<mark>mitrale</mark>') === 3 && !str_contains($html, '<b>'), 'The page does not mark or does not escape.');
$check(!str_contains($html, 'Passage de la page') && !str_contains($html, 'Article') && substr_count($html, 'Connaissance') === 3, 'Wrong words.');

$css = file_get_contents(dirname(__DIR__) . '/public/visitor/wiki.css');
$check(preg_match('/:is\(main, h1[^{]+\{ outline: none; \}/', $css) === 1 && !str_contains($css, '.search-page h1:focus-visible'), 'A title can be framed.');
$check(str_contains($css, ':focus-visible { outline: 2px solid var(--accent)'), 'Controls lost their visible focus.');
echo "OK\n";

<?php

declare(strict_types=1);

// The history, Markdown and source views read well and never lose, add or change a word.
require dirname(__DIR__) . '/vendor/autoload.php';

use App\PrivateV1\{BundledKnowledge, MarkdownView, PageLibrary, ProjectArticle, ReadingHistory, ReadingHtml, SourceName, TextLayout, WikiMarkdown};

function expect(bool $ok, string $test): void
{
    if (!$ok) {
        throw new RuntimeException($test);
    }
}

$digest = str_repeat('0f', 32);
foreach ([
    ["Lock · web-0123456789abcdef · 2026-12-26 · $digest", 'https://www.nps.gov/stli/index.htm', 'nps.gov', 'web-0123456789abcdef'],
    ["Search · web-0123456789abcdef · 2026-12-26 · $digest", 'https://openstax.org/books/a — section 2', 'openstax.org', 'web-0123456789abcdef'],
    ["Lock · web-0123456789abcdef · 2026-12-26 · $digest", '', 'web-0123456789abcdef', 'web-0123456789abcdef'],
    ["Statue · Liberté · PMC12 · 2026-12-26 · $digest", '', 'Statue · Liberté', 'PMC12'],
    ['Lock and key model', 'https://example.org/', 'Lock and key model', ''],
    ['1984', 'https://example.org/', '1984', ''],
    ['200', 'https://example.org/', 'example.org', ''],
    ['NASA · Optics · Relevé documentaire', 'https://example.org/', 'NASA · Optics · Relevé documentaire', ''],
    ['', '', '', ''],
] as [$title, $address, $name, $key]) {
    $parts = SourceName::split($title, $address);
    expect([$parts['name'], $parts['key']] === [$name, $key], "Source name of « $title »: " . json_encode($parts, JSON_UNESCAPED_UNICODE));
}

// A dash alone is a mark of the list, not a word.
$words = static fn(string $html): string => trim(preg_replace(['/\s+/u', '/(?<= )[-–•] /u'], [' ', ''], html_entity_decode(strip_tags(str_replace('<', ' <', $html)), ENT_QUOTES, 'UTF-8')));
$longest = static function (string $html) use ($words): int {
    preg_match_all('~<(p|li)(?: [^>]*)?>(.*?)</\1>~s', $html, $blocks);
    return max([0, ...array_map(static fn(string $block): int => count(explode(' ', $words($block))), $blocks[2])]);
};
$text = "Un début. Une suite [liée](article-1) & utile. 1. Un chiffre.\n\nTrois choses : une, deux, trois.";
$layout = static fn(array $breaks): array => [hash('sha256', $text) => $breaks];
// The generated copy joins both paragraphs of the text on one line.
$copy = "# T\n\nUn début. Une suite [liée](../a.md) &amp; utile. 1. Un chiffre. Trois choses : une, deux, trois. 〔1〕\n";
$cut = TextLayout::markdown($copy, [$text], $layout([[2, 'p'], [13, 'li'], [14, 'li'], [15, 'li']]));
expect($cut === "# T\n\nUn début.\n\nUne suite [liée](../a.md) &amp; utile. 1. Un chiffre.\n\nTrois choses :\n\n- une,\n- deux,\n- trois. 〔1〕\n", 'Cut copy: ' . $cut);
expect(TextLayout::markdown($copy, [$text], $layout([[7, 'p']])) === $copy, 'A piece that would read as a numbered item leaves the copy whole');
expect(TextLayout::markdown(str_replace('utile', 'futile', $copy), [$text], $layout([[2, 'p']])) === str_replace('utile', 'futile', $copy), 'Another text is never cut');

$dashes = 'Trois degrés : - léger ; - sévère.';
expect(TextLayout::markdown($dashes, [$dashes], [hash('sha256', $dashes) => [[3, 'li'], [6, 'li']]]) === "Trois degrés :\n\n- léger ;\n- sévère.", 'A typed dash is not shown twice');

expect([TextLayout::item('- léger'), TextLayout::item('– 40 °C')] === ['léger', '– 40 °C'], 'A minus sign stays');

$state = BundledKnowledge::includeIn(['catalog' => ['omniscenda' => ProjectArticle::record()]], []);
$library = PageLibrary::build($state, 'fr', false);
$library['markdown'] = WikiMarkdown::grants($state, $library['pages'], 'fr');
$seen = $long = 0;
foreach ($library['markdown'] as $id => $_) {
    $article = $library['pages'][$id]['technical'];
    $layouts = TextLayout::read([$id]);
    if ($layouts === []) {
        continue;
    }
    $view = WikiMarkdown::view($library, $id, 'fr', 'formatted', []);
    $texts = [$article['lead'], ...array_column($article['sections'], 'text')];
    $before = MarkdownView::render($view['source'], $view['links'], false);
    $after = MarkdownView::render(TextLayout::markdown($view['source'], $texts, $layouts), $view['links'], false);
    expect($words($before) === $words($after), "The Markdown words of $id changed");
    $history = ReadingHtml::render('history', ReadingHistory::read($state, 'fr', $id), $library['urls'], 'fr');
    foreach ($texts as $passage) {
        $plain = $words(htmlspecialchars(preg_replace('/\[([^\]]+)\]\([^)]+\)/u', '$1', $passage)));
        expect(str_contains($words($history), $plain), "The history words of $id changed");
    }
    ++$seen;
    // Facts and references are lists of their own. Only the prose is measured.
    $long += max($longest(explode('<h2>Sources', $after)[0]), $longest(explode('class="endmatter"', explode('Aperçu de la version', $history)[1])[0])) > 95 ? 1 : 0;
}
expect($seen > 50 && $long === 0, "$long of $seen laid out subjects still show a block over 95 words");
echo "$seen subjects keep every word, no block over 95 words.\n";

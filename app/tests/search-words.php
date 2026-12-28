<?php

declare(strict_types=1);

// The words of a page only leave out pages that cannot answer: with or without them, a search gives the same hits. A search that stops
// once a part is complete gives the same first hits.
require dirname(__DIR__) . '/vendor/autoload.php';

use App\PrivateV1\{BundledKnowledge, PageLibrary, PageSearch, ProjectArticle};

$queries = ['lac', 'Cardiologie', 'lune', 'Insuffisance aortique', 'rfc 9110', 'wifi', 'wi-fi', 'eau potable', 'zzzz', 'écart type', 'ECART-TYPE', 'pont long', 'théorème', 'a', 'histoire du lac', '1969',
    '2 500 m', '330 m', '2,5 m', 'œuvre', 'oeuvre', 'cœur', 'l’eau', "aujourd'hui", '1 309', '−20', 'Ⅳ', 'ﬁn', 'moon', 'heart valve', 'the', 'tour eiffel paris', 'constitution 1787', 'été 2010', 'km²', '%'];
/** Every text a page can show, whatever its field, read without the index under test. */
function shown(mixed $value, array &$texts): void
{
    if (is_array($value)) {
        foreach ($value as $name => $part) {
            if (!in_array($name, ['key', 'kind', 'url', 'lang', 'refs', 'id', 'words', 'anchor', 'target', 'status', 'node'], true)) {
                shown($part, $texts);
            }
        }
    } elseif (is_string($value) || is_int($value) || is_float($value)) {
        $texts[] = (string)$value;
    }
}

$state = BundledKnowledge::includeIn(['catalog' => ['omniscenda' => ProjectArticle::record()]], []);
$compared = $found = $empty = 0;
foreach (['fr', 'en'] as $lang) {
    $plain = PageLibrary::build($state, $lang, false)['pages'];
    $indexed = $plain;
    $asked = $queries;
    $turn = 0;
    foreach ($plain as $id => $page) {
        $indexed[$id]['words'] = PageSearch::words($page, $plain);
        if (++$turn % 5 !== 0) {
            continue;  // One page of five is enough for the queries.
        }
        $texts = [];
        shown($page['body'], $texts);
        // One word of one text of each page, never the same place, and two words of the same text.
        if ($texts !== []) {
            $piece = preg_split('/[^\\p{L}\\p{N}]+/u', $texts[($turn * 7) % count($texts)], -1, PREG_SPLIT_NO_EMPTY) ?: ['lac'];
            $asked[] = $turn % 3 === 0 ? $piece[0] . ' ' . end($piece) : $piece[intdiv(count($piece), 2)];
        }
    }
    foreach (array_unique($asked) as $query) {
        $hits = PageSearch::lookup($plain, (string)$query, $lang);
        if (PageSearch::lookup($indexed, (string)$query, $lang) !== $hits) {
            throw new RuntimeException("Other hits for « $query » in $lang.");
        }
        if (array_slice(PageSearch::lookup($indexed, (string)$query, $lang, 6)['hits'], 0, 6) !== array_slice($hits['hits'], 0, 6)) {
            throw new RuntimeException("Other first hits for « $query » in $lang.");
        }
        $hits['hits'] === [] ? ++$empty : ++$found;
        ++$compared;
    }
    // A whole other name comes right after an exact title, whatever the passages of the other pages.
    $subjects = array_filter($plain, static fn(array $page): bool => ($page['subject_id'] ?? '') !== '');
    [$first, $second] = [array_key_last($subjects), array_key_first($subjects)];
    $named = $plain;
    $named[$first]['title'] = 'Qwxz';
    $named[$second]['names'] = ['QWXZ'];
    $named[$second]['words'] = PageSearch::words($named[$second], $named);
    if (array_slice(array_column(PageSearch::lookup($named, 'qwxz', $lang)['hits'], 'id'), 0, 2) !== [(string)$first, (string)$second]) {
        throw new RuntimeException('Two subjects that share a name are not shown first.');
    }
    // The signs of a name count, in a title and in another name.
    $named[$first]['title'] = 'Qwxz#';
    $named[$second]['names'] = ['Qwxz++'];
    foreach (['qwxz#' => $first, 'qwxz++' => $second] as $query => $wanted) {
        if ((string)(PageSearch::lookup($named, $query, $lang)['hits'][0]['id'] ?? '') !== (string)$wanted) {
            throw new RuntimeException("« $query » shows another name first.");
        }
    }
    // Each kind of text is kept, even one that no published page uses today.
    $media = ['alt' => 'altword', 'caption' => 'captionword', 'transcript' => 'transcriptword'];
    $item = ['title' => 'itemword', 'context' => 'contextword [hidden](x)', 'date' => '1789', 'value' => 'valueword'];
    $node = ['key' => 'k', 'kind' => 'facts', 'heading' => 'headingword', 'text' => 'textword', 'media' => $media, 'items' => [$item], 'children' => [['key' => 'c', 'kind' => 'paragraph', 'text' => 'childword']]];
    $parent = array_key_first($plain);
    $words = explode(' ', PageSearch::words(['title' => 'Titleword', 'parents' => [['id' => $parent]], 'body' => [$node]], [$parent => ['title' => 'Parentword']]));
    $expected = ['titleword', 'parentword', 'headingword', 'textword', 'altword', 'captionword', 'transcriptword', 'itemword', 'contextword', '1789', 'valueword', 'childword'];
    if (array_diff($expected, $words) !== []) {
        throw new RuntimeException('A kind of text is missing: ' . implode(' ', array_diff($expected, $words)));
    }
}
if ($found < 80 || $empty < 1) {
    throw new RuntimeException("Too few searches proved something: $found with hits, $empty without.");
}
echo "$compared searches, $found with hits, give the same hits, words and order.\n";

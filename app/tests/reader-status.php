<?php

declare(strict_types=1);

// The status of a subject to complete: one exact revision, shown on its technical record and in one list, never elsewhere.
require dirname(__DIR__) . '/vendor/autoload.php';

use App\PrivateV1\{BundledKnowledge, KnowledgeStatus, PageHttp, ProjectArticle, PageLibrary, WikiHtml};

function expect(bool $ok, string $test): void
{
    if (!$ok) {
        throw new RuntimeException($test);
    }
}

$pages = ['a' => ['technical' => ['revision' => 2]], 'b' => ['technical' => ['revision' => 1]], 'group-c' => []];
$file = tempnam(sys_get_temp_dir(), 'os-status-');
$read = static function (string $bytes) use ($pages, $file): array {
    file_put_contents($file, $bytes);
    return KnowledgeStatus::toComplete($pages, $file);
};
try {
    expect($read('{"a":{"revision":2,"reason":"short"},"b":{"revision":2,"reason":"short"},"withheld":{"revision":1,"reason":"short"}}') === ['a' => 'short'],
        'Only a readable subject at the marked revision');
    foreach (['', '[]', 'null', '"a"', '{"a":2}', '{"a":{"revision":"2","reason":"short"}}', '{"a":{"revision":2}}', '{"a":{"revision":2,"reason":"<b>"}}',
        '{"group-c":{"revision":null,"reason":"short"}}', '{"a":{"revision":2,"reason":"short"}'] as $damaged) {
        expect($read($damaged) === [], "A damaged mark is ignored: $damaged");
    }
} finally {
    unlink($file);
}
expect(KnowledgeStatus::toComplete($pages, '/nonexistent/os') === [], 'No file, no mark');

$state = BundledKnowledge::includeIn(['catalog' => ['omniscenda' => ProjectArticle::record()]], []);
$library = PageLibrary::build($state, 'fr', false);
$id = array_key_first(array_filter($library['pages'], static fn(array $page): bool => isset($page['technical'])));
foreach (['fr' => ['État', 'À compléter', 'le texte est encore court'], 'en' => ['Status', 'To complete', 'the text is still short']] as $lang => [$status, $label, $reason]) {
    $show = static fn(array $options): string => WikiHtml::render($library['pages'][$id], $library['urls'], $lang, '', [], $options);
    $shown = "<dt>$status</dt><dd><a href=\"/$lang/wiki/?status=to-complete\">$label</a>" . ($lang === 'fr' ? "\u{00A0}: " : ': ') . "$reason</dd>";
    expect(str_contains($show(['technical' => true, 'toComplete' => 'short']), $shown), "Status on the technical record in $lang");
    foreach ([['technical' => true], ['technical' => true, 'toComplete' => null], ['technical' => true, 'toComplete' => 'other'], ['toComplete' => 'short']] as $options) {
        expect(!str_contains($show($options), 'status=to-complete'), "No status without a known reason, nor on the article, in $lang");
    }
}
$marked = KnowledgeStatus::toComplete($library['pages']);
$list = WikiHtml::render(null, $library['urls'], 'en', '', [], ['domain' => ['slug' => 'to-complete', 'name' => 'Fiches à compléter']]);
expect(str_contains($list, '<h1>Articles to complete</h1>'), 'The list is named in English');
echo count($marked), " subjects to complete.\n";

<?php

declare(strict_types=1);

use App\PrivateV1\{BundledKnowledge, MarkdownView, PageLibrary, ProjectArticle, WikiMarkdown};

require_once dirname(__DIR__) . '/packages/php-service/src/Knowledge/LosslessJsonCodec.php';

spl_autoload_register(static function (string $class): void {
    $prefix = 'App\\PrivateV1\\';
    if (str_starts_with($class, $prefix)) {
        require dirname(__DIR__) . '/src/PrivateV1/' . substr($class, strlen($prefix)) . '.php';
    }
});

function checkReading(bool $ok, string $test): void
{
    if (!$ok) {
        throw new RuntimeException($test);
    }
}

WikiMarkdown::checkInstallation();
$state = BundledKnowledge::includeIn(['catalog'=>['omniscenda'=>ProjectArticle::record()]], []);

/** Any subject with an earlier readable revision and a link to another subject. A new edition of one must not break the check. */
function sample(array $library, string $locale): array
{
    foreach ($library['markdown'] as $id=>$item) {
        $reading = $id === 'omniscenda' || count($item['revisions']) < 2 ? null : WikiMarkdown::view($library, $id, $locale, 'raw', []);
        $reached = array_map(static fn(string $url): string => explode('?', $url, 2)[0], $reading['links'] ?? []);
        foreach ($library['markdown'] as $other=>$_) {
            if (!in_array($other, [$id, 'omniscenda'], true) && in_array(explode('?', $library['urls'][$other], 2)[0], $reached, true)) {
                return [$id, $other];
            }
        }
    }
    throw new RuntimeException('No subject with an earlier revision and a link');
}

foreach (['fr-ca', 'en-gb'] as $locale) {
    $lang = substr($locale, 0, 2);
    $library = PageLibrary::build($state, $locale, false);
    $library['markdown'] = WikiMarkdown::grants($state, $library['pages'], $locale);
    $total = 0;
    foreach ($library['markdown'] as $id=>$item) {
        foreach ($item['revisions'] as $rev=>$_) {
            $reading = WikiMarkdown::view($library, $id, $locale, 'formatted', ['revision'=>$rev]);
            checkReading($reading !== null, "$id $rev $locale");
            $doc = $reading['source'];
            $html = MarkdownView::render($doc, $reading['links'], false);
            checkReading(substr_count($html, '<h1>') === 1, "Heading for $id");
            $raw = MarkdownView::render($doc, [], true);
            checkReading(html_entity_decode(strip_tags($raw), ENT_QUOTES, 'UTF-8') === $doc, "Raw for $id");
            ++$total;
        }
    }
    $view = static fn(array $lib, string $id, array $query = []) =>
        WikiMarkdown::view($lib, $id, $locale, 'raw', $query);
    checkReading($view($library, 'omniscenda')['lang'] === $lang, 'Project language');
    [$subject, $destination] = sample($library, $locale);
    $current = $view($library, $subject);
    $record = $state['catalog'][$subject];
    checkReading($current['lang'] === $record['lang'] && $current['revision'] === $record['revision'], 'Source language');
    $earlier = array_key_first(array_diff_key($library['markdown'][$subject]['revisions'], [$record['revision']=>true]));
    $first = $view($library, $subject, ['revision'=>$earlier]);
    checkReading($first !== null && $first['source'] !== $current['source'], 'Earlier document');
    checkReading($view($library, $subject, ['revision'=>999]) === null, 'Absent document');
    // Derived from the records alone: a revision that cites a source the current one no longer has stays closed.
    $replaced = 0;
    $evidence = static fn(array $row): array => array_map(
        static fn(array $source): string => json_encode([$source['id'], $source['url'], $source['edition'], $source['locator']]), $row['sources']);
    foreach ($state['catalogVersions'] as $id => $versions) {
        foreach ($versions as $old) {
            if (array_diff($evidence($old), $evidence($state['catalog'][$id])) !== []) {
                checkReading($view($library, $id, ['revision'=>$old['revision']]) === null, "Replaced evidence of $id");
                ++$replaced;
            }
        }
    }
    checkReading($replaced > 0, 'No revision with replaced evidence');
    $partial = $library;
    unset($partial['markdown'][$destination]);
    checkReading($view($partial, $subject) === null, 'Hidden destination');
    $stale = $library;
    $stale['markdown'][$subject]['digest'] = str_repeat('0', 64);
    checkReading($view($stale, $subject) === null, 'Unmatched delivery');
    $partial = $library['pages'];
    array_pop($partial[$subject]['technical']['sections']);
    checkReading(!isset(WikiMarkdown::grants($state, $partial, $locale)[$subject]), 'Partial article');
    foreach (['lead','section'] as $passage) {
        $filtered = $library['pages'];
        $article = &$filtered[$subject]['technical'];
        if ($passage === 'lead') {
            $article['lead'] = 'Visible portion';
        } else {
            $article['sections'][0]['text'] = 'Visible portion';
        }
        unset($article);
        checkReading(!isset(WikiMarkdown::grants($state, $filtered, $locale)[$subject]), 'Filtered ' . $passage);
    }
    $overlay = $state;
    $overlay['catalog'][$subject]['allowed'] = false;
    checkReading(!isset(WikiMarkdown::grants($overlay, $library['pages'], $locale)[$subject]), 'Local override');
    echo "$locale verified $total Markdown readings and denial cases.\n";
}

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
$moon = 'article-914d763e7e371008c1d8bc66';
$earth = 'article-73f6587bf3db0c986127be53';
foreach (['fr-ca', 'en-gb'] as $locale) {
    $lang = substr($locale, 0, 2);
    $library = PageLibrary::build($state, $locale, false);
    $library['markdown'] = WikiMarkdown::grants($state, $library['pages'], $locale);
    $total = 0;
    $blocked = array_intersect_key($library['registry']['bySlug'], array_flip(['mercure','washington-monument']));
    foreach ($library['markdown'] as $id=>$item) {
        foreach ($item['revisions'] as $rev=>$_) {
            $reading = WikiMarkdown::view($library, $id, $locale, 'formatted', ['revision'=>$rev]);
            if (in_array($id, $blocked, true) && $rev === 2) {
                checkReading($reading === null, 'Current Markdown link to withheld history');
                continue;
            }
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
    $luna = $view($library, $moon);
    checkReading($luna['lang'] === 'fr' && $luna['revision'] === 2, 'Source language');
    checkReading($view($library, $moon, ['revision'=>1])['source'] !== $luna['source'], 'Earlier document');
    checkReading($view($library, $moon, ['revision'=>999]) === null, 'Absent document');
    foreach (['mercure', 'washington-monument'] as $slug) {
        $id = $library['registry']['bySlug'][$slug];
        checkReading($view($library, $id, ['revision'=>1]) === null, 'Replaced evidence');
    }
    $partial = $library;
    unset($partial['markdown'][$earth]);
    checkReading($view($partial, $moon) === null, 'Hidden destination');
    $stale = $library;
    $stale['markdown'][$moon]['digest'] = str_repeat('0', 64);
    checkReading($view($stale, $moon) === null, 'Unmatched delivery');
    $partial = $library['pages'];
    array_pop($partial[$moon]['technical']['sections']);
    checkReading(!isset(WikiMarkdown::grants($state, $partial, $locale)[$moon]), 'Partial article');
    foreach (['lead','section'] as $passage) {
        $filtered = $library['pages'];
        $article = &$filtered[$moon]['technical'];
        if ($passage === 'lead') {
            $article['lead'] = 'Visible portion';
        } else {
            $article['sections'][0]['text'] = 'Visible portion';
        }
        unset($article);
        checkReading(!isset(WikiMarkdown::grants($state, $filtered, $locale)[$moon]), 'Filtered ' . $passage);
    }
    $overlay = $state;
    $overlay['catalog'][$moon]['allowed'] = false;
    checkReading(!isset(WikiMarkdown::grants($overlay, $library['pages'], $locale)[$moon]), 'Local override');
    echo "$locale verified $total Markdown readings and denial cases.\n";
}

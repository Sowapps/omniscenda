<?php

declare(strict_types=1);

// The home page leads to every readable subject through its domain, and never hints at a withheld one.
require dirname(__DIR__) . '/vendor/autoload.php';

use App\PrivateV1\{BundledKnowledge, PageLibrary, ProjectArticle, WikiHtml, WikiMarkdown};

function expect(bool $ok, string $test): void
{
    if (!$ok) {
        throw new RuntimeException($test);
    }
}

$state = BundledKnowledge::includeIn(['catalog' => ['omniscenda' => ProjectArticle::record()]], []);
$library = PageLibrary::build($state, 'fr', false);
$grants = WikiMarkdown::grants($state, $library['pages'], 'fr');
$domains = WikiMarkdown::domains($grants);
$listed = array_merge(...array_column($domains, 'ids'));
expect(count($listed) === count(array_unique($listed)), 'A subject belongs to one domain');
expect(array_diff(array_keys($grants), $listed) === ['omniscenda'] || array_values(array_diff(array_keys($grants), $listed)) === ['omniscenda'], 'Every subject but the project has a domain');
$names = array_column($domains, 'name');
$sorted = $names;
(new Collator('fr'))->sort($sorted);
expect($names === $sorted && in_array('Médecine', $names, true), 'Domains in the order of their names: ' . implode(', ', $names));

$hidden = $domains['medecine']['ids'][0];
$less = $grants;
unset($less[$hidden]);
$fewer = WikiMarkdown::domains($less);
expect(!in_array($hidden, $fewer['medecine']['ids'], true) && count($fewer['medecine']['ids']) === count($domains['medecine']['ids']) - 1, 'A withheld subject leaves its domain');
$none = array_diff_key($grants, array_flip($domains['medecine']['ids']));
expect(!isset(WikiMarkdown::domains($none)['medecine']), 'A domain without a readable subject is not shown');

foreach (['fr' => ['Médecine', '13 fiches', '<a href="/fr/wiki/?domain=medecine">'], 'en' => ['Medicine', '13 articles', '<a href="/en/wiki/?domain=medecine">']] as $lang => [$name, $count, $link]) {
    $home = WikiHtml::render(null, $library['urls'], $lang, '', [], ['domains' => [['slug' => 'medecine', 'name' => 'Médecine', 'count' => 13, 'url' => "/$lang/wiki/?domain=medecine"],
        ['slug' => 'x', 'name' => '<b>Neuf</b>', 'count' => 1, 'url' => "/$lang/wiki/?domain=x"]]]);
    expect(str_contains($home, $link . "<strong>$name</strong><span>$count</span></a>"), "Domain link in $lang");
    expect(str_contains($home, '&lt;b&gt;Neuf&lt;/b&gt;') && !str_contains($home, '<b>Neuf'), 'A name is escaped');
}
echo count($domains), ' domains, ', count($listed), " subjects reached from the home page.\n";

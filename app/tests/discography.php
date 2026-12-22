<?php

declare(strict_types=1);

use App\PrivateV1\{PageResolver, Visitor};

foreach (['ArticlePages', 'Citations', 'Languages', 'PageResolver', 'PageSchema', 'PublicRead', 'Relations', 'ReusePolicy', 'Visitor'] as $class) {
    require __DIR__ . '/../src/PrivateV1/' . $class . '.php';
}

function subject(string $id, string $title): array
{
    return [
        'id' => $id, 'slug' => $id, 'kind' => 'subject', 'published' => true, 'allowed' => true,
        'title' => $title, 'type' => 'Music record', 'lang' => 'en', 'revision' => 1,
        'lead' => 'Reviewed introduction.', 'sections' => [], 'facts' => [], 'sources' => [], 'relations' => [],
        'policy' => [
            'revoked' => false, 'read' => true, 'reference' => true, 'quote' => true,
            'export' => true, 'attribution' => $title . ' author',
        ],
    ];
}

function source(string $id, string $url, array $policy): array
{
    return ['id' => $id, 'title' => $id . ' source', 'url' => $url, 'locator' => '', 'policy' => $policy];
}

function project(array $catalogue, bool $export): array
{
    $articles = array_column(Visitor::project($catalogue, 'en', $export), null, 'id');
    $page = PageResolver::resolve('osdemo-022', [], $articles, [], [], 'en', $export);
    $nodes = array_column($page['body'], null, 'key');
    return [$nodes['discographie']['items'] ?? [], array_column($page['sources'], 'id')];
}

function check(mixed $actual, mixed $expected, string $case): void
{
    if ($actual !== $expected) {
        throw new RuntimeException($case . ': ' . json_encode($actual, JSON_THROW_ON_ERROR));
    }
}

$artist = 'osdemo-022';
$discography = 'osdemo-024';
$catalogue = [$artist => subject($artist, 'Artist'), $discography => subject($discography, 'Discography')];
$catalogue[$artist]['relations'][] = ['kind' => 'subject_of', 'target' => $discography, 'label' => 'Discography'];
$expected = [
    'osdemo-031' => ['m1', 'mccartney', '1970-04-17'],
    'osdemo-032' => ['m2', 'mccartney-ii', '1980-05-16'],
    'osdemo-033' => ['m3', 'mccartney-iii', '2020-12-18'],
];
$policy = $catalogue[$discography]['policy'];
foreach ($expected as $id => [$ref, $slug, $date]) {
    $url = 'https://www.paulmccartney.com/discography/albums/' . $slug;
    $catalogue[$id] = subject($id, $slug);
    $catalogue[$id]['sources'][] = source('album', $url, $policy);
    $fact = [
        'label' => 'Selected release ' . $ref, 'value' => $date, 'status' => 'documented',
        'reason' => '', 'presentation' => 'release', 'refs' => ['album'],
    ];
    $catalogue[$id]['facts'][] = $fact;
    $catalogue[$discography]['sources'][] = source($ref, $url, $policy) + ['researchCase' => 'fixture'];
    $catalogue[$discography]['facts'][] = array_replace($fact, ['refs' => [$ref]]);
    $catalogue[$discography]['relations'][] = ['kind' => 'includes', 'target' => $id, 'label' => $slug];
}
$catalogue[$discography]['sources'][] = source('other', 'https://example.test/other', $policy);
$catalogue[$discography]['facts'][1]['refs'][] = 'other';

$corrected = $catalogue;
$corrected[$discography]['revision'] = 2;
$corrected[$discography]['lead'] = 'Corrected introduction.';
$targets = array_keys($expected);
$dates = array_column($expected, 2);
foreach ([false, true] as $export) {
    [$original] = project($catalogue, $export);
    [$items] = project($corrected, $export);
    check(array_column($original, 'target'), $targets, 'Original album associations');
    check(array_column($items, 'target'), $targets, 'Album associations after prose correction');
    check(array_column($items, 'date'), $dates, 'Exact chronological dates after prose correction');
    check(array_column($items, 'refs'), [
        ['osdemo-024:2:m1'], ['osdemo-024:2:m2', 'osdemo-024:2:other'], ['osdemo-024:2:m3'],
    ], 'Citations use the corrected revision');

    $held = $corrected;
    $held[$discography]['sources'][1]['held'] = true;
    [$items, $sources] = project($held, $export);
    check(array_column($items, 'target'), [$targets[0], $targets[2]], 'Pinned citation withdrawal');
    check($sources, ['osdemo-024:2:m1', 'osdemo-024:2:m3'], 'Released list sources after withdrawal');

    $missingAlbum = $corrected;
    $missingAlbum[$targets[1]]['sources'][0]['held'] = true;
    [$items] = project($missingAlbum, $export);
    check(array_column($items, 'date'), $dates, 'Dates with an unavailable album');
    check($items[1]['title'], 'Selected release m2', 'Fallback uses discography label');
    check(array_intersect(['target', 'context'], array_keys($items[1])), [], 'Unavailable album link or type');
}

$changed = $corrected;
$changed[$discography]['sources'][1]['url'] = 'https://example.test/replacement';
[$items] = project($changed, false);
check(array_column($items, 'target'), [$targets[0], $targets[2]], 'Citation ID rebound to another URL');

$ambiguous = $corrected;
$ambiguous[$discography]['facts'][] = $ambiguous[$discography]['facts'][1];
[$items] = project($ambiguous, false);
check(array_column($items, 'target'), [$targets[0], $targets[2]], 'Ambiguous release fact');

$changedDate = $corrected;
$changedDate[$discography]['facts'][1]['value'] = '1980-05-17';
[$items] = project($changedDate, false);
check(array_column($items, 'target'), [$targets[0], $targets[2]], 'Changed discography date');

$missingEdge = $corrected;
unset($missingEdge[$discography]['relations'][1]);
$missingEdge[$discography]['relations'] = array_values($missingEdge[$discography]['relations']);
[$items] = project($missingEdge, false);
check(array_column($items, 'date'), $dates, 'Dates with a withdrawn album relation');
check(array_column($items, 'target'), [$targets[0], $targets[2]], 'Withdrawn album relation');

$changedAlbum = $corrected;
$changedAlbum[$targets[1]]['facts'][0]['value'] = '1980-05-17';
[$items] = project($changedAlbum, false);
check(array_column($items, 'date'), $dates, 'Discography dates with conflicting album evidence');
check(array_column($items, 'target'), [$targets[0], $targets[2]], 'Album-side date check');

$newAlbum = $corrected;
$newAlbum[$targets[1]]['revision'] = 2;
[$items] = project($newAlbum, false);
check(array_column($items, 'date'), $dates, 'Dates with an unreviewed album revision');
check(array_column($items, 'target'), [$targets[0], $targets[2]], 'Album revision pin');

$exportDenied = $corrected;
$exportDenied[$discography]['sources'][1]['policy']['export'] = false;
[$readable] = project($exportDenied, false);
[$exportable] = project($exportDenied, true);
check(array_column($readable, 'target'), $targets, 'Reading with export-only denial');
check(array_column($exportable, 'target'), [$targets[0], $targets[2]], 'Export-only denial');

echo "Discography correction, citation withdrawal and album association checks passed.\n";

<?php

declare(strict_types=1);

use App\PrivateV1\SlugRules;

require dirname(__DIR__) . '/src/PrivateV1/SlugRules.php';

function expectSlugRule(mixed $actual, mixed $expected, string $test): void
{
    if ($actual !== $expected) {
        throw new RuntimeException($test . ': ' . var_export($actual, true));
    }
}

function rejectSlugRules(array $types, string $message, string $test): void
{
    try {
        SlugRules::compile($types);
    } catch (InvalidArgumentException $exception) {
        if (str_contains($exception->getMessage(), $message)) {
            return;
        }
        throw new RuntimeException($test . ': ' . $exception->getMessage(), 0, $exception);
    }
    throw new RuntimeException($test . ': invalid rules were accepted.');
}

$deity = [
    'id' => 'deity',
    'labels' => ['fr' => 'divinité', 'en' => 'deity'],
    'synonyms' => ['être divin'],
    'parent' => null,
    'requires' => ['identity.tradition'],
    'format' => ['fr' => '{title} {type} {identity.tradition}', 'en' => '{title} {identity.tradition} {type}'],
    'examples' => [[
        'title' => 'Athéna',
        'type' => 'être divin',
        'facts' => ['identity.tradition' => 'Grèce antique'],
        'expected' => ['fr' => 'Athéna divinité Grèce antique', 'en' => 'Athéna Grèce antique deity'],
    ]],
];
$sea = [
    'id' => 'sea-deity',
    'labels' => ['fr' => 'divinité marine', 'en' => 'sea deity'],
    'synonyms' => [],
    'parent' => 'deity',
    'requires' => ['identity.tradition', 'identity.region'],
    'format' => [
        'fr' => '{title} {type}, {identity.tradition} ({identity.region})',
        'en' => '{title} {type} ({identity.region}, {identity.tradition})',
    ],
    'examples' => [],
];
$tradition = ['id' => 'identity.tradition', 'value' => 'Grèce antique', 'status' => 'documented', 'refs' => ['source-1']];
$region = ['id' => 'identity.region', 'value' => '01001', 'status' => 'documented', 'refs' => ['source-2']];
$article = ['title' => 'Athéna', 'type' => " E\u{0302}TRE\u{00A0} DIVIN ", 'facts' => [$tradition]];

expectSlugRule(SlugRules::resolve(SlugRules::compile([]), $article, 'fr'), null, 'Empty catalogue');
$json = json_encode([$sea, $deity], JSON_THROW_ON_ERROR);
$index = SlugRules::compile(json_decode($json, false, 512, JSON_THROW_ON_ERROR));
expectSlugRule($index, SlugRules::compile(json_decode($json, true, 512, JSON_THROW_ON_ERROR)), 'Decoded JSON shapes');
$matched = ['type' => 'deity', 'candidate' => 'Athéna divinité Grèce antique', 'reason' => 'matched'];
expectSlugRule(SlugRules::resolve($index, $article, 'fr'), $matched, 'Fold aliases and render French raw text');
expectSlugRule(SlugRules::resolve($index, $article, 'en'),
    array_replace($matched, ['candidate' => 'Athéna Grèce antique deity']), 'Use the English label and ordering');
expectSlugRule(SlugRules::resolve($index, array_replace($article, ['type' => 'DIVINITÉ']), 'fr'),
    $matched, 'A localized label names the rule');
expectSlugRule(SlugRules::resolve($index, array_replace($article, ['type' => 'unknown']), 'fr'), null, 'Unknown type');
expectSlugRule(SlugRules::resolve($index, $article, 'fr-CA'), null, 'Only configured languages apply');

$titleOnly = SlugRules::compile([array_replace($deity, [
    'requires' => [],
    'format' => ['fr' => '{title} {type}', 'en' => '{title} {type}'],
    'examples' => [[
        'title' => 'Athéna', 'type' => 'deity', 'facts' => new stdClass(),
        'expected' => ['fr' => 'Athéna divinité', 'en' => 'Athéna deity'],
    ]],
])]);
expectSlugRule(SlugRules::resolve($titleOnly, ['title' => 'Athéna', 'type' => 'deity', 'facts' => []], 'en'),
    ['type' => 'deity', 'candidate' => 'Athéna deity', 'reason' => 'matched'], 'Rule without required facts');

$child = ['title' => 'Triton', 'type' => 'sea-deity', 'facts' => [$region, $tradition]];
expectSlugRule(SlugRules::resolve($index, $child, 'fr'),
    ['type' => 'sea-deity', 'candidate' => 'Triton divinité marine, Grèce antique (01001)', 'reason' => 'matched'],
    'Child uses both facts, preserves leading zeroes and includes the type token');
expectSlugRule(SlugRules::resolve($index, array_replace($child, ['facts' => [$tradition]]), 'fr'),
    ['type' => 'sea-deity', 'candidate' => null, 'reason' => 'missing'], 'No fallback to a parent');

$missing = ['type' => 'deity', 'candidate' => null, 'reason' => 'missing'];
foreach ([
    'Absent' => [],
    'Uncited' => [array_replace($tradition, ['refs' => []])],
    'Invalid citation' => [array_replace($tradition, ['refs' => ['ok', null]])],
    'Citation object' => [array_replace($tradition, ['refs' => ['ref' => 'source-1']])],
    'Undocumented' => [array_replace($tradition, ['status' => 'estimated'])],
    'Targeted' => [$tradition + ['target' => 'another-subject']],
    'Target present with null value' => [$tradition + ['target' => null]],
    'Structured value' => [array_replace($tradition, ['value' => ['Grèce']])],
    'Non-finite value' => [array_replace($tradition, ['value' => INF])],
    'Control character' => [array_replace($tradition, ['value' => "Grèce\nRome"])],
    'Invisible value' => [array_replace($tradition, ['value' => "\u{200B}"])],
    'Malformed UTF-8' => [array_replace($tradition, ['value' => "\xFF"])],
] as $test => $facts) {
    expectSlugRule(SlugRules::resolve($index, array_replace($article, ['facts' => $facts]), 'fr'), $missing, $test);
}
expectSlugRule(SlugRules::resolve($index, array_replace($article, ['title' => '']), 'fr'), $missing, 'Missing title');
$other = array_replace($tradition, ['value' => 'Rome']);
$conflict = ['type' => 'deity', 'candidate' => null, 'reason' => 'conflict'];
foreach ([[$tradition, $other], [$other, $tradition]] as $facts) {
    expectSlugRule(SlugRules::resolve($index, array_replace($article, ['facts' => $facts]), 'fr'), $conflict,
        'Conflicting direct values are order independent');
}
expectSlugRule(SlugRules::resolve($index, array_replace($child, ['facts' => [$tradition, $other]]), 'fr'),
    array_replace($conflict, ['type' => 'sea-deity']), 'A conflict takes precedence over a missing required value');
expectSlugRule(SlugRules::resolve($index, array_replace($article, [
    'facts' => [$tradition, $tradition, $other + ['target' => 'another-subject'], $region],
]), 'fr'), $matched, 'Concordant evidence and unrelated facts do not change the result');

foreach ([0, false, 1.25, '{title}'] as $i => $value) {
    $expected = ['0', 'false', '1.25', '{title}'][$i];
    expectSlugRule(SlugRules::resolve($index, array_replace($article, [
        'facts' => [array_replace($tradition, ['value' => $value])],
    ]), 'fr'), array_replace($matched, ['candidate' => "Athéna divinité $expected"]), 'Safe scalar substitution');
}

foreach ([
    'Invalid ID' => [['id' => 'bad.id'], 'invalid type identifier'],
    'Unknown key' => [['extra' => true], 'missing or unknown keys'],
    'Unknown locale' => [['labels' => ['fr' => 'divinité', 'en' => 'deity', 'de' => 'Gottheit']], 'missing or unknown keys'],
    'Invisible mark' => [['labels' => ['fr' => 'divinité', 'en' => "de\u{034F}ity"]], 'plain text'],
    'Numeric key' => [['requires'=>['0']], 'invalid or duplicate required fact'],
    'Hidden separator' => [['labels' => ['fr' => 'divinité', 'en' => "de\u{200B}ity"]], 'plain text'],
    'Empty label' => [['labels' => ['fr' => "\u{00A0}", 'en' => 'deity']], 'plain text'],
    'Bad list' => [['synonyms' => ['first' => 'god']], 'must be a list'],
    'Duplicate synonym' => [['synonyms' => ['god', 'GOD']], 'duplicate synonym'],
    'Synonym repeats ID' => [['synonyms' => ['DEITY']], 'duplicate synonym'],
    'Bad fact ID' => [['requires' => ['identity.*']], 'invalid or duplicate required fact'],
    'Reserved fact ID' => [['requires' => ['title']], 'invalid or duplicate required fact'],
    'Duplicate fact ID' => [['requires' => ['identity.tradition', 'identity.tradition']], 'invalid or duplicate required fact'],
    'Unknown parent' => [['parent' => 'missing'], 'unknown parent'],
    'Parent alias' => [['parent' => 'divinité'], 'invalid type identifier'],
    'Self parent' => [['parent' => 'deity'], 'parent cycle'],
    'Wrong example type' => [['examples' => [array_replace($deity['examples'][0], ['type' => 'unknown'])]], 'own type'],
    'Incorrect raw example' => [['examples' => [array_replace($deity['examples'][0], [
        'expected' => ['fr' => 'Athéna divinité Grèce antique', 'en' => 'athena-grece-antique-deity'],
    ])]], 'expected.en'],
    'Example without required fact' => [['examples' => [array_replace($deity['examples'][0], ['facts' => new stdClass()])]], 'expected.fr'],
    'Duplicate example' => [['examples' => [$deity['examples'][0], $deity['examples'][0]]], 'duplicates an example'],
] as $test => [$patch, $message]) {
    rejectSlugRules([array_replace($deity, $patch)], $message, $test);
}

foreach (['{title} {type} {type} {identity.tradition}', '{title} {identity.tradition}', '{title}', '{identity.tradition}', '{{title}} {identity.tradition}', '{title} {identity.tradition} {other}',
    '{title} {identity.tradition} {', '{title} <i>{identity.tradition}</i>'] as $format) {
    rejectSlugRules([array_replace($deity, ['format' => array_replace($deity['format'], ['fr' => $format])])],
        'format.fr', "Invalid template $format");
}

rejectSlugRules(['deity' => $deity], 'must be a list', 'Top-level object');
rejectSlugRules([$deity, $deity], 'Duplicate type', 'Duplicate type ID');
rejectSlugRules([array_replace($deity, ['synonyms' => ['SEA-DEITY']]), $sea], 'name collision', 'Synonym collides with later ID');
rejectSlugRules([$deity, array_replace($sea, ['synonyms' => ["E\u{0302}tre divin"]])], 'name collision', 'Synonyms collide across types');
rejectSlugRules([$deity, array_replace($sea, ['labels' => ['fr' => "divinite\u{0301}", 'en' => 'sea deity']])],
    'name collision', 'Localized names collide across types');
rejectSlugRules([array_replace($deity, ['parent' => 'sea-deity']), array_replace($sea, [
    'requires' => ['identity.tradition'], 'format' => $deity['format'],
])], 'parent cycle', 'Two-type parent cycle');
rejectSlugRules([$deity, array_replace($sea, [
    'requires' => ['identity.region'], 'format' => ['fr' => '{title} {type} {identity.region}', 'en' => '{title} {type} {identity.region}'],
])], 'drops a required fact', 'Child loses a required fact');

echo "Slug rules, bilingual examples and evidence boundaries verified.\n";

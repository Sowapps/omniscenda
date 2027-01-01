<?php

declare(strict_types=1);

use App\PrivateV1\PagePaths;

require dirname(__DIR__, 3) . '/app/src/PrivateV1/PagePaths.php';

// Feed projected reader fixtures only. Expected spellings never enter the production resolver.
$lang = $argv[2] ?? 'fr';
if (!in_array($argc, [2,3,4], true) || !in_array($lang, ['fr','en'], true)) {
    throw new InvalidArgumentException('Supply a JSON file of independent sets of projected names and optionally fr or en');
}
// An explicit flag loads only naming configuration, never the reader's existing claims.
$rules = [];
if ($argc === 4) {
    if ($argv[3] !== '--instance') {
        throw new InvalidArgumentException('Use --instance to read the selected configuration.');
    }
    require dirname(__DIR__, 3) . '/app/vendor/autoload.php';
    $home = App\PrivateV1\SlugCatalog::home((string)getenv('OS_PRIVATE_HOME'));
    $rules = (new App\PrivateV1\Store($home . '/data'))->transaction(
        static fn(array $state): array => PagePaths::rules($state));
}
$sets = json_decode(file_get_contents($argv[1]), true, 64, JSON_THROW_ON_ERROR);
$out = [];
foreach ($sets as $case=>$rows) {
    $subjects = [];
    foreach ($rows as $item) {
        $id = $item['id'];
        if (isset($subjects[$id])) {
            throw new InvalidArgumentException('A reader fixture can only represent a given subject once');
        }
        $subjects[$id] = $item;
    }
    $forward = $reverse = [];
    foreach ([false, true] as $backward) {
        $known = $registry = [];
        foreach ($backward ? array_reverse($subjects, true) : $subjects as $id=>$row) {
            $known[$id] = $row;
            $prior = $registry;
            $registry = PagePaths::reader(['portableVersion'=>1], $lang, $known, $known, $registry, $rules);
            $export = PagePaths::exported($known, $lang, $prior, $registry);
            if ($export['byId'] !== $registry['byId']) {
                throw new RuntimeException("Export disagreement in $case ($lang)");
            }
            $owners = $registry['bySlug'] + $registry['aliases'];
            foreach (($prior['bySlug'] ?? []) + ($prior['aliases'] ?? []) as $path=>$owner) {
                if (($owners[$path] ?? null) !== $owner) {
                    throw new RuntimeException("Lost prior route in $case");
                }
            }
        }
        $byId = array_intersect_key($registry['byId'], $subjects);
        if ($backward) {
            $reverse = $byId;
        } else {
            $forward = $byId;
        }
    }
    $offers = $details = [];
    foreach ($subjects as $id=>$item) {
        $offers[$id] = PagePaths::portable($item, $lang, $rules, $reason);
        $details[$id] = $reason;
    }
    $out[$case] = ['offers'=>$offers, 'details'=>$details, 'forward'=>$forward, 'reverse'=>$reverse, 'equal'=>$forward === $reverse,
        'distinct'=>count(array_unique($forward)) === count($subjects) && count(array_unique($reverse)) === count($subjects)];
}
echo json_encode($out, JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR), "\n";

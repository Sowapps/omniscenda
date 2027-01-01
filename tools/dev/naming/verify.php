<?php

declare(strict_types=1);

use App\PrivateV1\{InstalledCatalogue, PageLibrary, PageSearch, PageShelf, StoragePath};

if (PHP_SAPI !== 'cli') {
    exit(2);
}

/** The preview contains one decision per subject and language. */
function previewRows(string $file): array
{
    if ($file === '' || str_contains($file, '://') || !is_file($file)
        || ($bytes = @file_get_contents($file)) === false) {
        throw new RuntimeException('Give a readable local preview JSON file.');
    }
    try {
        $preview = json_decode($bytes, true, 64, JSON_THROW_ON_ERROR);
    } catch (JsonException) {
        throw new RuntimeException('Invalid preview JSON.');
    }
    if (($preview['action'] ?? null) !== 'preview' || ($preview['intent']['action'] ?? null) !== 'refresh'
        || !is_string($preview['receipt'] ?? null) || !preg_match('/\A[0-9a-f]{64}\z/', $preview['receipt'])
        || count((array)($preview['changes'] ?? [])) !== 2) {
        throw new RuntimeException('Expected the output of page-addresses.php preview.');
    }
    $selected = $excluded = [];
    foreach (['fr', 'en'] as $lang) {
        $rows = $preview['changes'][$lang] ?? null;
        if (!is_array($rows) || !array_is_list($rows)) {
            throw new RuntimeException("Invalid preview rows for $lang.");
        }
        $selected[$lang] = $excluded[$lang] = $seen = $counts = [];
        foreach ($rows as $row) {
            $id = $row['id'] ?? null;
            $reason = $row['reason'] ?? null;
            if ((!is_string($id) && !is_int($id)) || (string)$id === '' || isset($seen[$id])
                || !is_string($reason) || $reason === '') {
                throw new RuntimeException("Invalid or duplicate preview row for $lang.");
            }
            $seen[$id] = true;
            $counts[$reason] = ($counts[$reason] ?? 0) + 1;
            if (!in_array($reason, ['move', 'unchanged'], true)) {
                $excluded[$lang][$reason] = $counts[$reason];
                continue;
            }
            $from = $row['from'] ?? null;
            $target = $row['target'] ?? null;
            if (!empty($row['detail']) || !is_string($from) || $from === '' || !is_string($target) || $target === ''
                || ($from !== $target) !== ($reason === 'move')) {
                throw new RuntimeException("Invalid address change for $lang.");
            }
            $selected[$lang][$id] = $row;
        }
        $summary = $preview['summary'][$lang] ?? null;
        if (!is_array($summary)) {
            throw new RuntimeException("Invalid preview counts for $lang.");
        }
        ksort($summary);
        ksort($counts);
        if ($summary !== $counts) {
            throw new RuntimeException("Preview counts disagree with rows for $lang.");
        }
    }
    if (!$selected['fr'] && !$selected['en']) {
        throw new RuntimeException('The preview contains no move or unchanged rows.');
    }
    if ($excluded['fr'] || $excluded['en'] || array_diff_key($selected['fr'], $selected['en'])
        || array_diff_key($selected['en'], $selected['fr'])) {
        throw new RuntimeException('An incomplete or asymmetric preview cannot certify navigation.');
    }
    return [$selected, $excluded];
}

/** Open a pinned pair directly. The visit API can touch, remove or regenerate a shelf. */
function openShelf(string $directory, string $lang, string $folder): PageShelf
{
    $paths = [];
    foreach (new FilesystemIterator($directory) as $entry) {
        if (str_starts_with($entry->getFilename(), "$lang-") && $entry->getExtension() === 'shelf') {
            $paths[] = $entry->getPathname();
        }
    }
    if (count($paths) !== 1) {
        throw new RuntimeException("Expected one prepared $lang shelf in the selected cache.");
    }
    $path = $paths[0];
    $info = @lstat($path);
    $stream = $info !== false && ($info['mode'] & 0170077) === 0100000
        && $info['uid'] === posix_geteuid() && $info['nlink'] === 1 ? @fopen($path, 'rb') : false;
    $opened = $stream === false ? false : fstat($stream);
    if ($opened === false || $opened['dev'] !== $info['dev'] || $opened['ino'] !== $info['ino']) {
        throw new RuntimeException("Cannot open the private $lang shelf.");
    }
    $shelf = PageShelf::open($stream, false);
    $own = $shelf?->meta('own');
    $edition = $shelf?->meta('edition');
    if ($shelf === null || $shelf->meta('lang') !== $lang || $shelf->meta('folder') !== $folder
        || !is_string($own) || !preg_match('/\A[0-9a-f]{64}\z/', $own)
        || basename($path) !== $lang . '-' . substr($own, 0, 32) . '.shelf'
        || !is_string($edition) || !preg_match('/\A[0-9a-f]{64}\z/', $edition) || !currentRights($shelf)) {
        throw new RuntimeException("The prepared $lang shelf is invalid, expired or for another catalogue.");
    }
    return $shelf;
}

function currentRights(PageShelf $shelf): bool
{
    $now = microtime(true);
    $from = $shelf->meta('from');
    $until = $shelf->meta('until');
    return (is_int($from) || is_float($from)) && $from <= $now
        && ($until === null || ((is_int($until) || is_float($until)) && $now < $until));
}

function owns(mixed $owner, string $id): bool
{
    return (is_string($owner) || is_int($owner)) && (string)$owner === $id;
}

/** These lookups follow the same precedence as the reader's wiki route. */
function addressChecks(array $registry, array $urls, string $lang, string $id, array $row): array
{
    $target = $row['target'];
    $from = $row['from'];
    return [
        'canonical' => ($registry['byId'][$id] ?? null) === $target
            && owns($registry['bySlug'][$target] ?? null, $id) && !isset($registry['aliases'][$target]),
        'url' => ($urls[$id] ?? null) === PageLibrary::url($target, $lang, $lang),
        'former_destination' => $row['reason'] === 'move'
            ? !isset($registry['bySlug'][$from]) && owns($registry['aliases'][$from] ?? null, $id)
                && ($urls[$id] ?? null) === PageLibrary::url($target, $lang, $lang)
            : owns($registry['bySlug'][$from] ?? null, $id),
    ];
}

function checkSearch(PageShelf $shelf, array $rows, Closure $check): void
{
    $worded = $shelf->section('worded');
    $found = [];
    foreach ($shelf->keys('words') as $block) {
        try {
            $entries = $shelf->part('words', $block);
        } catch (RuntimeException) {
            // Subjects assigned to this block will lack their expected entry.
            continue;
        }
        foreach ($entries as $id => $words) {
            if (!isset($rows[$id])) {
                continue;
            }
            $found[$id] = !array_key_exists($id, $found) && is_string($words)
                && isset($worded[$id]) && (string)$worded[$id] === $block;
        }
    }
    foreach ($rows as $id => $row) {
        $check('search_words', (string)$id, $found[$id] ?? false);
    }
}

function verifyLanguage(string $lang, PageShelf $shelf, PageShelf $other, array $rows, array $otherRows): array
{
    if (!$rows) {
        return ['rows'=>0, 'selected'=>(object)[], 'checks'=>(object)[], 'issues'=>(object)[]];
    }
    $export = $shelf->for(true);
    $registry = $shelf['registry'];
    $exportRegistry = $export['registry'];
    $urls = $shelf['urls'];
    $exportUrls = $export['urls'];
    $otherRegistry = $other['registry'];
    $otherUrls = $other['urls'];
    $translations = $shelf->section('other urls');
    $light = PageSearch::lights($shelf['pages']);
    $otherLight = PageSearch::lights($other['pages']);
    $dates = $shelf->section('dates');
    $grants = $shelf['markdown'];
    $graph = $shelf->section('graph');
    foreach ($light as $id => $entry) {
        if (($entry['technical'] || isset($grants[$id])) && !isset($rows[$id])) {
            throw new RuntimeException("A knowledge visible in the $lang shelf is missing from the preview.");
        }
    }
    $domains = [];
    foreach ($shelf['domains'] as $domain) {
        foreach ($domain['ids'] as $id) {
            $domains[$id] = true;
        }
    }
    $exportOwners = [];
    foreach ([$exportRegistry['bySlug'] ?? [], $exportRegistry['aliases'] ?? [], $export['legacy']] as $routes) {
        foreach ($routes as $id) {
            $exportOwners[$id] = true;
        }
    }

    $counts = $issues = $undated = [];
    $check = static function (string $name, string $id, bool $valid) use (&$counts, &$issues): void {
        $counts[$name] = ($counts[$name] ?? 0) + 1;
        if (!$valid) {
            $issues[$name][] = $id;
        }
    };
    $otherLang = $lang === 'fr' ? 'en' : 'fr';
    foreach ($rows as $key => $row) {
        $id = (string)$key;
        try {
            $page = $shelf->part('read', $id);
            $about = $shelf->part('about', $id);
            $kept = $shelf->part('kept', $id);
            $whole = $export->part('export', $id);
            $extract = $export->part('extracts', $id);
        } catch (RuntimeException) {
            $check('prepared_parts', $id, false);
            continue;
        }
        $check('prepared_parts', $id, ($kept['has'][0] ?? null) === true
            && ($kept['has'][1] ?? null) === ($whole !== null));
        $check('read_page', $id, owns($page['id'] ?? null, $id) && !isset($registry['groups'][$id]));
        foreach (addressChecks($registry, $urls, $lang, $id, $row) as $name => $valid) {
            $check("read_$name", $id, $valid);
        }

        $otherSlug = $otherRows[$id]['target'] ?? $otherRegistry['byId'][$id] ?? null;
        if (isset($other['pages'][$id]) || $otherSlug !== null) {
            $check('translation', $id, isset($other['pages'][$id]) && is_string($otherSlug)
                && owns($otherRegistry['bySlug'][$otherSlug] ?? null, $id)
                && ($otherUrls[$id] ?? null) === PageLibrary::url($otherSlug, $otherLang, $otherLang)
                && ($translations[$id] ?? null) === $otherUrls[$id]
                && is_bool($otherLight[$id]['technical'] ?? null)
                && ($about['described'] ?? null) === $otherLight[$id]['technical']
                && ($kept['has'][2] ?? null) === true);
        } else {
            $check('translation_absent', $id, !isset($otherUrls[$id]) && !isset($translations[$id])
                && !isset($about['described']) && ($kept['has'][2] ?? null) === false);
        }

        if ($whole !== null) {
            $check('export_page', $id, owns($whole['id'] ?? null, $id) && $extract === null);
            foreach (addressChecks($exportRegistry, $exportUrls, $lang, $id, $row) as $name => $valid) {
                $check("export_$name", $id, $valid);
            }
        } else {
            $from = $row['from'];
            $target = $row['target'];
            $check('whole_export_absent', $id, !isset($exportRegistry['byId'][$id])
                && !isset($exportOwners[$id]) && !isset($exportUrls[$id])
                && !isset($exportRegistry['bySlug'][$from]) && !isset($exportRegistry['aliases'][$from])
                && !isset($exportRegistry['bySlug'][$target]) && !isset($exportRegistry['aliases'][$target]));
        }
        $download = $about['exports'] ?? null;
        $selection = $extract ?? $whole;
        if ($selection === null) {
            $check('download_absent', $id, !array_key_exists('exports', $about ?? []));
        } else {
            if ($extract !== null) {
                $check('extract_page', $id, owns($extract['id'] ?? null, $id) && !isset($extract['technical']));
            }
            $nodes = [];
            foreach ($selection['body'] ?? [] as $node) {
                if (!empty($node['heading']) && (($node['key'] ?? null) !== 'sections'
                    || empty($selection['_incompleteSections']))) {
                    $nodes[] = $node['key'] ?? null;
                }
            }
            $check('download', $id, is_array($selection['body'] ?? null) && !in_array(null, $nodes, true)
                && ($download['whole'] ?? null) === ($whole !== null) && ($download['nodes'] ?? null) === $nodes);
        }

        $technical = $page['technical'] ?? null;
        $revision = $technical['revision'] ?? null;
        $check('search_light', $id, owns($light[$id]['id'] ?? null, $id)
            && ($light[$id]['title'] ?? null) === ($page['title'] ?? null)
            && ($light[$id]['technical'] ?? null) === ($technical !== null)
            && ($light[$id]['revision'] ?? null) === $revision);
        $check('history_identity', $id, $technical === null || (owns($technical['id'] ?? null, $id)
            && is_int($revision) && $revision > 0));
        $dateRows = $dates[$id] ?? null;
        if ($dateRows !== null || isset($kept['dates'])) {
            $valid = $dateRows === ($kept['dates'] ?? null) && is_int($revision)
                && is_array($dateRows) && $dateRows !== [];
            foreach ((array)$dateRows as $number => $date) {
                $valid = $valid && is_int($number) && $number > 0 && $number <= $revision
                    && is_string($date) && $date !== '';
            }
            $check('history_dates', $id, $valid);
        } else {
            $undated[] = $id;
        }
        $grant = $grants[$id] ?? null;
        if ($grant !== null || isset($kept['grant'])) {
            $digest = $grant['digest'] ?? null;
            $versions = $grant['revisions'] ?? null;
            $valid = $grant === ($kept['grant'] ?? null) && is_int($revision)
                && is_string($digest) && preg_match('/\A[0-9a-f]{64}\z/', $digest)
                && (!isset($graph[$id]) || ($graph[$id]['digest'] ?? null) === $digest)
                && is_array($versions) && ($versions[$revision] ?? null) === true;
            foreach ((array)$versions as $number => $allowed) {
                $valid = $valid && is_int($number) && $number > 0 && $number <= $revision && $allowed === true;
            }
            $check('markdown_grant', $id, $valid);
        } else {
            $check('markdown_grant_absent', $id, !isset($domains[$id]));
        }
    }
    checkSearch($shelf, $rows, $check);
    ksort($dates);
    sort($undated, SORT_STRING);
    return ['undated'=>$undated, 'datesDigest'=>hash('sha256', json_encode($dates, JSON_THROW_ON_ERROR)),
        'rows'=>count($rows), 'selected'=>(object)array_count_values(array_column($rows, 'reason')),
        'checks'=>(object)$counts, 'issues'=>(object)$issues];
}

set_error_handler(static function (int $severity): bool {
    if (error_reporting() & $severity) {
        throw new RuntimeException('Unexpected data in the preview or prepared pages.');
    }
    return false;
});

try {
    if ($argc !== 2) {
        throw new RuntimeException('Usage: php -d memory_limit=512M tools/dev/naming/verify.php PREVIEW.json');
    }
    [$rows, $excluded] = previewRows($argv[1]);
    $app = dirname(__DIR__, 3) . '/app';
    if (!is_file("$app/vendor/autoload.php")) {
        throw new RuntimeException('Use the OS application with its installed PHP dependencies.');
    }
    require "$app/vendor/autoload.php";
    StoragePath::instance(getenv('OS_PRIVATE_HOME'));
    $knowledge = getenv('OS_KNOWLEDGE_HOME');
    if ($knowledge === false || $knowledge === '' || !is_dir(StoragePath::check($knowledge))) {
        throw new RuntimeException('Set OS_KNOWLEDGE_HOME to the existing knowledge directory.');
    }
    $directory = StoragePath::check(getenv('OS_PAGE_CACHE') ?: "$app/var/cache/prepared-pages");
    $info = @lstat($directory);
    if ($info === false || ($info['mode'] & 0170077) !== 0040000 || $info['uid'] !== posix_geteuid()) {
        throw new RuntimeException('Use an existing private prepared-page cache owned by the current account.');
    }
    $folder = InstalledCatalogue::path();
    $fr = openShelf($directory, 'fr', $folder);
    $en = openShelf($directory, 'en', $folder);
    if (!is_string($fr->meta('catalogue')) || $fr->meta('catalogue') !== $en->meta('catalogue')) {
        throw new RuntimeException('The two shelves disagree on the installed catalogue.');
    }
    $reports = [
        'fr'=>verifyLanguage('fr', $fr, $en, $rows['fr'], $rows['en']),
        'en'=>verifyLanguage('en', $en, $fr, $rows['en'], $rows['fr']),
    ];
    if (InstalledCatalogue::resolve(InstalledCatalogue::folder()) !== $folder || !currentRights($fr) || !currentRights($en)) {
        throw new RuntimeException('The catalogue or the rights window changed during verification.');
    }
    $failed = false;
    foreach ($reports as $lang => &$report) {
        $report['excluded'] = (object)$excluded[$lang];
        $failed = $failed || (array)$report['issues'] !== [];
    }
    unset($report);
    echo json_encode(['ok'=>!$failed, 'languages'=>$reports], JSON_THROW_ON_ERROR | JSON_UNESCAPED_UNICODE), "\n";
    exit($failed ? 1 : 0);
} catch (Throwable $error) {
    $message = $error instanceof RuntimeException || $error instanceof InvalidArgumentException
        ? $error->getMessage() : 'Could not verify the prepared pages.';
    echo json_encode(['ok'=>false, 'error'=>$message], JSON_INVALID_UTF8_SUBSTITUTE | JSON_THROW_ON_ERROR), "\n";
    exit(2);
}

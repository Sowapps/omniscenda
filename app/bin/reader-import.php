<?php

declare(strict_types=1);

use App\PrivateV1\{ReusePolicy, Service, StoragePath, Store, Subject, Visitor};
use Omniscenda\Knowledge\ExactJson;
use Omniscenda\Json\LosslessJsonCodec;

/**
 * Local operator load into a new catalogue or an explicit founder correction.
 * The operator authenticates the independent receipts outside this process.
 * No HTTP input and no permission to replace a catalogue or a later decision.
 */
require dirname(__DIR__) . '/vendor/autoload.php';
umask(0077);
function requireSample(bool $ok, string $message): void
{
    if (!$ok) {
        throw new RuntimeException($message);
    }
}

function readSampleFile(string $path, ?string &$digest = null): array
{
    $path = StoragePath::check($path, relative: true);
    requireSample(is_file($path) && !is_link($path), 'Missing or unsafe input file.');
    $bytes = file_get_contents($path, false, null, 0, 2097153);
    requireSample($bytes !== false && strlen($bytes) <= 2097152, 'Invalid input size.');
    $digest = hash('sha256', $bytes);
    (new ExactJson(new LosslessJsonCodec()))->decode($bytes);
    return json_decode($bytes, true, 24, JSON_THROW_ON_ERROR);
}

try {
    $correction = $argc === 8 && $argv[6] === '--correct';
    $append = $argc === 7 && $argv[6] === '--append';
    requireSample(PHP_SAPI === 'cli' && ($argc === 6 || $correction || $append),
        'Usage: php bin/reader-import.php ARTICLES ASSESSMENT DECISIONS SOURCES OPERATOR_PLAN [--append | --correct KEY_FILE]');
    $home = StoragePath::instance(getenv('OS_PRIVATE_HOME'));
    $service = new Service($home);
    [$script,$directory,$assessmentFile,$validationFile,$sourceFile,$planFile] = $argv;
    $assessment = readSampleFile($assessmentFile, $assessmentHash);
    $validation = readSampleFile($validationFile, $validationHash);
    $sources = readSampleFile($sourceFile, $sourceHash);
    $plan = readSampleFile($planFile, $planHash);
    $replacement = array_key_exists('sourceReplacement', $plan);
    requireSample(!$replacement || $correction, 'Source replacement requires founder correction.');
    requireSample($assessmentHash !== $validationHash && ($plan['assessment'] ?? '') === $assessmentHash
        && ($plan['decisions'] ?? '') === $validationHash && ($plan['sources'] ?? '') === $sourceHash
        && ($plan['scope'] ?? '') === 'local_sample_reference', 'Check the review files and scope.');
    $catalog = [];
    foreach ($plan['articles'] as $id => $entry) {
        requireSample(is_string($id) && preg_match('/^[a-zA-Z0-9-]{1,64}$/D', $id) === 1
            && is_string($entry['file'] ?? null) && preg_match('/^[A-Za-z0-9_-]+\.json$/D', $entry['file']) === 1,
            'Invalid plan item.');
        $row = readSampleFile($directory . '/' . $entry['file'], $hash);
        requireSample($id === ($row['id'] ?? '') && ($entry['sha256'] ?? '') === $hash
            && is_int($row['revision'] ?? null) && ($correction ? $row['revision'] > 1 : $row['revision'] === 1),
            "Invalid revision for $id.");
        requireSample(!isset($row['kind']) || $row['kind'] === 'subject', "Not a subject: $id.");
        foreach ([$assessment,$validation] as $review) {
            requireSample(($review[$id]['decision'] ?? '') === 'accept' && ($review[$id]['sha256'] ?? '') === $hash
                && trim($review[$id]['reason'] ?? '') !== '', "Unreviewed article $id.");
        }
        $row['slug'] = Subject::slug($row['title'], $id);
        $row['kind'] = 'subject';
        $row['published'] = $row['allowed'] = true;
        $row['policy'] = $entry['policy'];
        requireSample(is_array($row['policy']) && ReusePolicy::credited($row['policy'])
            && ($row['policy']['quote'] ?? null) === false, "Invalid local article terms for $id.");
        $row['variants'] = $entry['variants'] ?? [];
        $row['evidenceDigest'] = $hash;
        foreach ($row['facts'] as $fact) {
            $value = $fact['value'] ?? null;
            if (is_string($value) && preg_match('/^(\d{4})-(\d{2})-(\d{2})$/D', $value, $parts)) {
                requireSample(checkdate((int)$parts[2], (int)$parts[3], (int)$parts[1]), "Invalid date for $id.");
            }
        }
        foreach ($entry['presentation'] ?? [] as $index => $format) {
            $fact = $row['facts'][$index] ?? [];
            $value = $fact['value'] ?? null;
            requireSample(($fact['status'] ?? '') === 'documented' && (
                ($format === 'year' && is_int($value) && $value >= 1000 && $value <= 9999)
                || ($format === 'release' && is_string($value) && preg_match('/^\d{4}-\d{2}-\d{2}$/D', $value))
            ), "Invalid date presentation for $id.");
            $row['facts'][$index]['presentation'] = $format;
        }
        foreach ($row['sources'] as &$source) {
            $url = $source['url'];
            $authorization = $sources[$url] ?? [];
            requireSample(($authorization['decision'] ?? '') === 'accept'
                && ($authorization['scope'] ?? '') === 'local_sample_reference'
                && in_array($id, $authorization['appliesTo'] ?? [], true)
                && !isset($source['quote']) && str_starts_with($url, 'https://'),
                "Unapproved reference for $id.");
            $source['policy'] = $plan['referencePolicies'][$url] ?? null;
            requireSample(is_array($source['policy']) && ($source['policy']['quote'] ?? null) === false
                && ReusePolicy::credited($source['policy']), "Missing reference terms for $id.");
        }
        unset($source);
        $catalog[$id] = $row;
    }

    requireSample($catalog !== [], 'Empty sample.');
    if ($correction) {
        $argv[7] = StoragePath::check($argv[7], relative: true);
        requireSample(count($catalog) === 1 && is_file($argv[7]) && !is_link($argv[7]), 'Supply one correction and a key file.');
        $change = reset($catalog);
        requireSample($replacement || (count($change['sections']) >= 2 && count($change['facts']) >= 3),
            'Incomplete correction.');
        foreach ($change['facts'] as $fact) {
            requireSample($fact['status'] === 'documented' || trim($fact['reason']) !== '', 'Unexplained uncertainty.');
        }
        $key = trim((string)file_get_contents($argv[7], false, null, 0, 257));
        $reviews = [];
        if ($replacement) {
            $id = $change['id'];
            $url = $plan['sourceReplacement']['to']['url'] ?? null;
            requireSample(is_string($url), 'Missing substitute reference.');
            $reviews = [$assessment[$id], $validation[$id], $sources[$url] ?? []];
        }
        echo json_encode($service->correct($key, $change, $plan, $planHash, $reviews), JSON_THROW_ON_ERROR), "\n";
        exit(0);
    }
    $store = new Store($home . '/data');
    $result = $store->transaction(static function (array &$state) use ($catalog, $planHash, $plan, $append): array {
        $existing = [];
        if ($append) {
            $first = $state['history'][0] ?? [];
            requireSample(($state['version'] ?? 0) === 1 && count($state['history'] ?? []) === 1
                && ($first['op'] ?? '') === 'import' && ($plan['extends'] ?? '') === $first['id']
                && ($state['catalogVersion'] ?? 0) === 1 && !empty($state['catalog']),
                'Append requires the unchanged original sample and its plan digest.');
            $existing = $state['catalog'];
            requireSample(!array_intersect_key($catalog, $existing), 'Append cannot replace a subject.');
            $terms = [];
            foreach ($existing as $record) {
                foreach ($record['sources'] as $source) {
                    $terms[$source['url']] = $source['policy'];
                }
            }
            foreach ($catalog as $record) {
                foreach ($record['sources'] as $source) {
                    requireSample(!isset($terms[$source['url']]) || $terms[$source['url']] === $source['policy'],
                        'Append cannot change existing reference terms.');
                }
            }
        } else {
            requireSample(!array_key_exists('catalog', $state), 'Existing catalogue. Use the review workflow.');
        }
        $combined = $existing + $catalog;
        validateSample($combined);
        $state['catalog'] = $combined;
        App\PrivateV1\PageLibrary::reserve($state);
        $state['catalogVersion'] = 1;
        $state['version'] = ($state['version'] ?? 0) + 1;
        $state['history'][] = [
            'version'=>$state['version'], 'actor'=>'local-operator', 'role'=>'operator', 'op'=>$append ? 'append' : 'import',
            'id'=>$planHash, 'status'=>'imported', 'at'=>gmdate(DATE_ATOM),
            'reason'=>'Reviewed local reading sample. No external publication.',
        ];
        return ['count'=>count($catalog),'plan'=>$planHash];
    });
    echo json_encode($result, JSON_THROW_ON_ERROR), "\n";
} catch (Throwable $e) {
    $diagnostic = $e instanceof RuntimeException || $e instanceof DomainException
        ? $e->getMessage() : 'Invalid sample or unavailable service.';
    fwrite(STDERR, $diagnostic . "\n");
    exit(1);
}

function validateSample(array $catalog): void
{
    $visible = Subject::index(Visitor::project($catalog, 'fr', false));
    foreach ($catalog as $id => $original) {
        $row = $visible[$id] ?? [];
        foreach (['sections'=>2,'facts'=>3,'sources'=>1,'relations'=>1] as $key=>$minimum) {
            requireSample(count($row[$key] ?? []) >= $minimum
                && count($row[$key]) >= count($original[$key]), "Incomplete $key for $id.");
        }
        foreach ($original['relations'] as $link) {
            requireSample(isset($visible[$link['target']]), "Dangling relation for $id.");
        }
        foreach ($row['facts'] as $fact) {
            requireSample($fact['status'] === 'documented' || trim($fact['reason']) !== '',
                "Unexplained uncertainty for $id.");
        }
    }

}

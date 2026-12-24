<?php

declare(strict_types=1);

namespace App\PrivateV1\PageValidation;

use App\PrivateV1\{PageSchema, StoragePath};
use DomainException;
use JsonException;
use stdClass;

if (PHP_SAPI !== 'cli') {
    exit(1);
}
require_once dirname(__DIR__) . '/src/PrivateV1/PageSchema.php';
require_once dirname(__DIR__) . '/src/PrivateV1/StoragePath.php';

const MAX_FIXTURE_BYTES = 2097152;
const MAX_REFERENCE_DEPTH = 24;
const MAX_VISITS = 4096;

function memberPath(string $base, string $key): string
{
    return preg_match('/\A[A-Za-z_][A-Za-z0-9_]*\z/', $key) === 1
        ? "$base.$key" : $base . '[' . json_encode($key, JSON_THROW_ON_ERROR) . ']';
}

function readJson(string $name, int $limit, string $base): mixed
{
    try {
        $path = StoragePath::check($name, relative: true);
    } catch (\InvalidArgumentException) {
        throw new DomainException("$base: Supply a safe local regular file.");
    }
    if (!is_file($path)) {
        throw new DomainException("$base: Supply a readable local regular file.");
    }
    $bytes = @file_get_contents($path, false, null, 0, $limit + 1);
    if ($bytes === false || strlen($bytes) > $limit) {
        throw new DomainException("$base: Cannot read the file within the $limit byte limit.");
    }
    try {
        $value = json_decode($bytes, false, 42, JSON_THROW_ON_ERROR);
    } catch (JsonException $exception) {
        throw new DomainException("$base: Invalid UTF-8 JSON. " . $exception->getMessage(), previous: $exception);
    }
    // PHP accepts repeated object members. Inspect names before using the decoded values.
    $offset = 0;
    rejectDuplicateMembers($bytes, $offset, $base);
    return $value;
}

function skipWhitespace(string $json, int &$offset): void
{
    $offset += strspn($json, " \t\r\n", $offset);
}

function stringToken(string $json, int &$offset): string
{
    $start = $offset++;
    do {
        $offset += strcspn($json, '"\\', $offset);
        if ($json[$offset++] === '"') {
            return substr($json, $start, $offset - $start);
        }
        ++$offset;
    } while (true);
}

/** Walk syntax already accepted by the native decoder, including escape sequences in names. */
function rejectDuplicateMembers(string $json, int &$offset, string $path): void
{
    skipWhitespace($json, $offset);
    $token = $json[$offset];
    if ($token === '"') {
        stringToken($json, $offset);
        return;
    }
    if ($token !== '{' && $token !== '[') {
        $offset += strcspn($json, ",]} \t\r\n", $offset);
        return;
    }
    ++$offset;
    skipWhitespace($json, $offset);
    if ($json[$offset] === '}' || $json[$offset] === ']') {
        ++$offset;
        return;
    }
    $seen = [];
    $index = 0;
    do {
        skipWhitespace($json, $offset);
        if ($token === '{') {
            $key = json_decode(stringToken($json, $offset), flags: JSON_THROW_ON_ERROR);
            $childPath = memberPath($path, $key);
            if (isset($seen[$key])) {
                throw new DomainException("$childPath: Remove the duplicate JSON member.");
            }
            $seen[$key] = true;
            skipWhitespace($json, $offset);
            ++$offset; // Colon.
        } else {
            $childPath = "{$path}[$index]";
            ++$index;
        }
        rejectDuplicateMembers($json, $offset, $childPath);
        skipWhitespace($json, $offset);
    } while ($json[$offset++] === ',');
}

function schemaValue(mixed $value): mixed
{
    if ($value instanceof stdClass) {
        $members = array_map(schemaValue(...), get_object_vars($value));
        // Retain objects whose PHP array representation would be indistinguishable from a list.
        return array_is_list($members) ? (object)$members : $members;
    }
    return is_array($value) ? array_map(schemaValue(...), $value) : $value;
}

function pageDocument(mixed $value, string $path): array
{
    if (!$value instanceof stdClass) {
        throw new DomainException("$path: Supply a page document object.");
    }
    $document = (array)schemaValue($value);
    try {
        PageSchema::validate($document);
    } catch (DomainException $exception) {
        throw new DomainException($path . substr($exception->getMessage(), 1), previous: $exception);
    }
    return $document;
}

function fixtureIndexes(stdClass $fixture): array
{
    $indexes = ['articles' => [], 'documents' => [], 'groups' => [], 'assets' => [], 'passages' => [],
        'collections' => [], 'related_media' => []];
    foreach (get_object_vars($fixture) as $key => $map) {
        $name = (string) $key;
        $path = memberPath('$.fixture', $name);
        if (!array_key_exists($name, $indexes) || !$map instanceof stdClass) {
            throw new DomainException("$path: Use a supported fixture index object.");
        }
        foreach (get_object_vars($map) as $indexKey => $entry) {
            $id = (string) $indexKey;
            $entryPath = memberPath($path, $id);
            if (preg_match('/\A[A-Za-z0-9][A-Za-z0-9_-]{0,63}\z/', $id) !== 1) {
                throw new DomainException("$entryPath: Use a stable ID as the index key.");
            }
            if ($name === 'documents') {
                $entry = pageDocument($entry, $entryPath);
                if ($entry['page_id'] !== $id) {
                    throw new DomainException("$entryPath.page_id: Match the document index key.");
                }
            } elseif (in_array($name, ['passages', 'collections', 'related_media'], true)) {
                if (!is_array($entry)) {
                    throw new DomainException("$entryPath: Supply a list for this subject.");
                }
                $entry = schemaValue($entry);
            } else {
                if (!$entry instanceof stdClass) {
                    throw new DomainException("$entryPath: Supply an index entry object.");
                }
                if ($name === 'articles' && ($entry->id ?? null) !== $id) {
                    throw new DomainException("$entryPath.id: Match the public article index key.");
                }
                $entry = (array)schemaValue($entry);
            }
            $indexes[$name][$id] = $entry;
        }
    }
    return $indexes;
}

function locateNode(array $nodes, string $key, string $path): ?array
{
    foreach ($nodes as $index => $node) {
        $nodePath = "{$path}[$index]";
        if ($node['key'] === $key) {
            return [$node, $nodePath];
        }
        if (isset($node['children'])) {
            $found = locateNode($node['children'], $key, "$nodePath.children");
            if ($found !== null) {
                return $found;
            }
        }
    }
    return null;
}

function unresolved(array &$state, string $path, string $code, string $reference): void
{
    $state['unresolved'][] = ['path' => $path, 'severity' => 'warning', 'code' => $code, 'reference' => $reference];
}

function checkPage(array $page, string $path, array $indexes, array &$state, array $active, array $parts = ['title', 'body']): void
{
    $subject = $page['subject']['id'] ?? null;
    if ($subject !== null && !isset($indexes['articles'][$subject])) {
        unresolved($state, "$path.subject.id", 'unresolved_subject', $subject);
    }
    if (in_array('title', $parts, true)) {
        checkSource($page, ['source' => $page['title']], "$path.title", $indexes, $state, $active);
    }
    if (in_array('body', $parts, true)) {
        foreach ($page['body'] as $index => $node) {
            checkNode($page, $node, "$path.body[$index]", $indexes, $state, $active);
        }
    }
}

function checkNode(array $page, array $node, string $path, array $indexes, array &$state, array $active): void
{
    if (++$state['visits'] > MAX_VISITS) {
        if ($state['visits'] === MAX_VISITS + 1) {
            unresolved($state, $path, 'reference_budget', 'node visits');
        }
        return;
    }
    if (isset($node['source'])) {
        checkSource($page, $node, "$path.source", $indexes, $state, $active);
    }
    foreach ($node['children'] ?? [] as $index => $child) {
        checkNode($page, $child, "$path.children[$index]", $indexes, $state, $active);
    }
}

function checkSource(array $page, array $node, string $path, array $indexes, array &$state, array $active): void
{
    $source = $node['source'];
    $provider = $source['provider'];
    $subject = $page['subject']['id'] ?? null;
    $article = $subject === null ? [] : ($indexes['articles'][$subject] ?? []);
    switch ($provider) {
        case 'knowledge.field':
            if (!is_string($article[$source['field']] ?? null)) {
                unresolved($state, "$path.field", 'unresolved_field', $source['field']);
            }
            return;
        case 'knowledge.sections':
        case 'knowledge.facts':
        case 'knowledge.timeline':
            $field = $provider === 'knowledge.sections' ? 'sections' : 'facts';
            if (!is_array($article[$field] ?? null) || !array_is_list($article[$field])) {
                unresolved($state, $path, 'unresolved_projection', $provider);
            }
            return;
        case 'knowledge.passage':
            if (!in_array($source['text_id'], $indexes['passages'][$subject] ?? [], true)) {
                unresolved($state, "$path.text_id", 'unresolved_passage', $source['text_id']);
            }
            return;
        case 'pages.title_group':
            $members = $indexes['groups'][$source['group_id']]['members'] ?? null;
            if (!is_array($members) || !array_is_list($members)) {
                unresolved($state, "$path.group_id", 'unresolved_group', $source['group_id']);
            }
            return;
        case 'knowledge.related_page':
        case 'knowledge.related_collection':
            $target = $source['target_id'];
            $relations = $article['relations'] ?? [];
            $matches = 0;
            foreach (is_array($relations) ? $relations : [] as $edge) {
                if (is_array($edge) && ($edge['kind'] ?? null) === $source['relation'] && ($edge['target'] ?? null) === $target) {
                    ++$matches;
                }
            }
            if ($matches > 1) {
                throw new DomainException("$path.target_id: The fixture contains duplicate matching edges.");
            }
            if ($matches === 0 || !isset($indexes['articles'][$target])) {
                unresolved($state, "$path.target_id", 'unresolved_relation', $target);
                return;
            }
            if ($provider === 'knowledge.related_collection') {
                if (!in_array($source['collection'], $indexes['collections'][$target] ?? [], true)) {
                    unresolved($state, "$path.collection", 'unresolved_collection', $source['collection']);
                }
                return;
            }
            $ids = $indexes['article_pages'][$target] ?? [];
            if (count($ids) > 1) {
                throw new DomainException("$path.target_id: More than one fixture page has this subject and role.");
            }
            if ($ids === []) {
                unresolved($state, "$path.target_id", 'unresolved_page', $target);
                return;
            }
            checkInclusion($node, $ids[0], $path, $indexes, $state, $active);
            return;
        case 'pages.by_id':
        case 'pages.fragment':
            checkInclusion($node, $source['page_id'], $path, $indexes, $state, $active);
            return;
        case 'knowledge.related_media':
            $edge = ['relation' => $source['relation'], 'direction' => $source['direction'], 'asset_id' => $source['asset_id']];
            $matches = 0;
            foreach ($indexes['related_media'][$subject] ?? [] as $candidate) {
                if (is_array($candidate) && ($candidate['relation'] ?? null) === $edge['relation']
                    && ($candidate['direction'] ?? null) === $edge['direction'] && ($candidate['asset_id'] ?? null) === $edge['asset_id']) {
                    ++$matches;
                }
            }
            if ($matches > 1) {
                throw new DomainException("$path.asset_id: The fixture contains duplicate matching media edges.");
            }
            if ($matches === 0) {
                unresolved($state, "$path.asset_id", 'unresolved_media_relation', $source['asset_id']);
            }
            // A related asset requires both the edge and the same rendition check as a direct asset.
            // fall through
        case 'media.asset':
            $assetId = $source['asset_id'];
            $asset = $indexes['assets'][$assetId] ?? [];
            $rendition = $node['select']['rendition'];
            $renditions = $asset['renditions'] ?? null;
            $fragment = $node['select']['fragment'] ?? null;
            if (!is_int($asset['revision'] ?? null) || $asset['revision'] < 1
                || !is_array($renditions) || !array_is_list($renditions) || !in_array($rendition, $renditions, true)
                || ($fragment !== null && $fragment['revision'] !== $asset['revision'])) {
                unresolved($state, "$path.asset_id", 'unresolved_rendition', "$assetId/$rendition");
            }
            return;
    }
}

function checkInclusion(array $node, string $id, string $path, array $indexes, array &$state, array $active): void
{
    $key = $node['source']['node_key'] ?? null;
    $parts = $node['select']['parts'] ?? ['title', 'body'];
    $frame = $id . ':' . ($key ?? '');
    $target = $indexes['documents'][$id] ?? null;
    if ($target === null) {
        unresolved($state, $path, 'unresolved_page', $id);
        return;
    }
    if (in_array($frame, $active, true) && ($key !== null || in_array('body', $parts, true))) {
        throw new DomainException("$path: Remove the cycle in the active page and fragment path.");
    }
    if (count($active) >= MAX_REFERENCE_DEPTH) {
        unresolved($state, $path, 'reference_budget', $frame);
        return;
    }
    $active[] = $frame;
    if ($key === null) {
        checkPage($target, $path, $indexes, $state, $active, $parts);
        return;
    }
    $found = locateNode($target['body'], $key, "$path.fragment");
    if ($found === null) {
        unresolved($state, "$path.node_key", 'unresolved_fragment', "$id/$key");
        return;
    }
    [$fragment, $fragmentPath] = $found;
    if ($node['kind'] === 'paragraph' && $fragment['kind'] !== 'paragraph') {
        throw new DomainException("$path.node_key: A paragraph source needs a paragraph fragment.");
    }
    $subject = $target['subject']['id'] ?? null;
    if ($subject !== null && !isset($indexes['articles'][$subject])) {
        unresolved($state, "$path.page_id", 'unresolved_subject', $subject);
    }
    checkNode($target, $fragment, $fragmentPath, $indexes, $state, $active);
}

function result(int $exit, array $diagnostics = [], array $unresolved = []): never
{
    $status = ['valid', 'invalid', 'incomplete'][$exit];
    echo json_encode(['status' => $status, 'diagnostics' => $diagnostics, 'unresolved' => $unresolved],
        JSON_THROW_ON_ERROR | JSON_INVALID_UTF8_SUBSTITUTE | JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES), "\n";
    exit($exit);
}

try {
    if (($argc !== 3 && $argc !== 5) || $argv[1] !== '--input' || ($argc === 5 && $argv[3] !== '--fixture')) {
        throw new DomainException('$: Usage: php bin/page-validate.php --input FILE [--fixture FILE]');
    }
    $document = pageDocument(readJson($argv[2], PageSchema::MAX_BYTES, '$'), '$');
    $fixture = $argc === 5 ? readJson($argv[4], MAX_FIXTURE_BYTES, '$.fixture') : new stdClass();
    if (!$fixture instanceof stdClass) {
        throw new DomainException('$.fixture: Supply a fixture object.');
    }
    $indexes = fixtureIndexes($fixture);
    $indexes['documents'][$document['page_id']] = $document;
    $indexes['article_pages'] = [];
    foreach ($indexes['documents'] as $id => $page) {
        if ($page['purpose'] === 'article') {
            $indexes['article_pages'][$page['subject']['id']][] = (string)$id;
        }
    }
    $state = ['visits' => 0, 'unresolved' => []];
    checkPage($document, '$', $indexes, $state, [$document['page_id'] . ':']);
    result($state['unresolved'] === [] ? 0 : 2, unresolved: $state['unresolved']);
} catch (DomainException $exception) {
    $message = $exception->getMessage();
    preg_match('/\A(\$(?:\.[A-Za-z_][A-Za-z0-9_]*|\[\d+\]|\["(?:[^"\\\\]|\\\\.)*"\])*)(?=: )/', $message, $parts);
    $path = $parts[1] ?? '$';
    result(1, [['path' => $path, 'severity' => 'error', 'code' => 'invalid_input', 'message' => substr($message, strlen($path) + 2)]]);
}

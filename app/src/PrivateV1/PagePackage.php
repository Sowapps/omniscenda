<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DomainException;
use HashContext;

final class PagePackage
{
    private const UNAVAILABLE = 'Page package unavailable.';
    private const KINDS = ['paragraph', 'section', 'layout', 'separator', 'figure', 'list', 'include_page', 'facts', 'timeline'];

    /**
     * The caller supplies one current, export-filtered snapshot of pages and assets.
     * The page/media resolvers own per-use clearance and required dependencies.
     */
    public static function make(
        array $pages,
        array $assets,
        string $lang,
        string $edition,
        ?string $pageId = null,
        ?string $node = null,
        int $schema = 2
    ): array {
        if (!in_array($schema, [2, 3], true)) {
            throw new DomainException('Unsupported package schema.', 400);
        }
        $lang = strtolower($lang);
        if (!preg_match('/\A(?:fr|en)(?:-(?:[a-z]{2}|[0-9]{3}))?\z/', $lang)
            || $edition === '' || ($node !== null && $pageId === null)) {
            throw new DomainException(self::UNAVAILABLE, 404);
        }
        if ($pageId !== null) {
            if ($pageId === '' || !isset($pages[$pageId])) {
                throw new DomainException(self::UNAVAILABLE, 404);
            }
            $pages = [$pageId => $pages[$pageId]];
        }

        $package = [
            'schema_version' => $schema,
            'lang' => $lang,
            'edition' => $edition,
            'selection' => [
                'scope' => $node !== null ? 'node' : ($pageId === null ? 'edition' : 'page'),
                'page_id' => $pageId,
                'node_path' => [],
            ],
            'pages' => [],
            'media' => [],
            'omissions' => [],
        ];
        $media = [];
        foreach ($pages as $id => $page) {
            if (!is_array($page) || (string) $id === '' || ($page['id'] ?? null) !== (string) $id
                || !is_string($page['edition'] ?? null)) {
                throw new DomainException(self::UNAVAILABLE, 404);
            }
            if ($page['edition'] !== $edition) {
                throw new DomainException('Page package edition changed.', 409);
            }
            if (isset($page['_incompleteSections']) && ($node === null || ($node === 'sections' && $page['_incompleteSections']))) {
                throw new DomainException(self::UNAVAILABLE, 404);
            }
            $metadata = self::strings($page, ['id', 'title', 'lang', 'edition'], required: true);
            $metadata['revision'] = self::revision($page['revision'] ?? null);
            $metadata['subject_id'] = isset($page['subject_id']) ? self::string($page['subject_id']) : null;

            $body = self::list($page['body'] ?? null);
            $index = [];
            self::index($body, [], $index);
            if ($node !== null) {
                $segments = explode('/', $node);
                $key = $segments[count($segments) - 1];
                $match = $index[$key] ?? null;
                if ($match === null || (count($segments) > 1 && $segments !== $match['path'])) {
                    throw new DomainException(self::UNAVAILABLE, 404);
                }
                $body = [$match['node']];
                $package['selection']['node_path'] = $match['path'];
            }

            $references = [];
            $credits = [];
            $omissions = [];
            $metadata['body'] = self::body($body, $assets, $media, $references, $credits, $omissions, $schema);
            if ($node !== null && $omissions !== [] && !self::hasContent($metadata['body'])) {
                throw new DomainException(self::UNAVAILABLE, 404);
            }
            $metadata['sources'] = self::sources(self::list($page['sources'] ?? null), $references, $node !== null);
            if ($node === null) {
                $metadata['credits'] = self::stringList($page['credits'] ?? null);
                $metadata['parents'] = array_map(
                    static fn(array $parent): array => self::strings($parent, ['id', 'title', 'anchor'], required: true),
                    self::rows($page['parents'] ?? null)
                );
                $technical = $page['technical'] ?? null;
                if ($technical !== null && !is_array($technical)) {
                    throw new DomainException(self::UNAVAILABLE, 404);
                }
                $metadata['technical'] = $technical;
            } else {
                $attributions = array_filter(array_column($metadata['sources'], 'attribution'), 'strlen');
                $metadata['credits'] = array_values(array_unique(array_merge($attributions, $credits)));
            }
            $package['pages'][] = $metadata;
            foreach ($omissions as $key) {
                $package['omissions'][] = ['page_id' => $metadata['id'], 'node_key' => $key, 'reason' => 'media_unavailable'];
            }
        }

        $package['media'] = array_values(array_filter($media, static fn(?array $entry): bool => $entry !== null));
        $hash = hash_init('sha256');
        self::hashValue($hash, $package);
        $package['manifest'] = [
            'pages' => array_map(static fn(array $page): array => [
                'id' => $page['id'],
                'revision' => $page['revision'],
                'source_ids' => array_column($page['sources'], 'id'),
            ], $package['pages']),
            'media' => array_map(static fn(array $entry): array => [
                'url' => $entry['url'],
                'size' => $entry['size'],
                'sha256' => $entry['sha256'],
            ], $package['media']),
            'sha256' => hash_final($hash),
        ];

        return $package;
    }

    private static function index(array $body, array $parent, array &$index): void
    {
        foreach ($body as $node) {
            if (!is_array($node)) {
                throw new DomainException(self::UNAVAILABLE, 404);
            }
            $key = self::string($node['key'] ?? null);
            if ($key === '' || str_contains($key, '/') || isset($index[$key])
                || !in_array($node['kind'] ?? null, self::KINDS, true)) {
                throw new DomainException(self::UNAVAILABLE, 404);
            }
            $path = [...$parent, $key];
            $index[$key] = ['path' => $path, 'node' => $node];
            if (array_key_exists('children', $node)) {
                self::index(self::list($node['children']), $path, $index);
            }
        }
    }

    private static function body(
        array $nodes,
        array $assets,
        array &$media,
        array &$references,
        array &$credits,
        array &$omissions,
        int $schema
    ): array {
        $body = [];
        foreach ($nodes as $node) {
            $entry = self::strings($node, ['key', 'kind', 'heading', 'text', 'lang', 'target']);
            if (!empty($node['author_credits'])) {
                $entry['author_credits'] = self::stringList($node['author_credits']);
                array_push($credits, ...$entry['author_credits']);
            }
            self::references($node, $entry, $references);
            if (array_key_exists('items', $node)) {
                $entry['items'] = [];
                foreach (self::rows($node['items']) as $item) {
                    $row = ['title' => self::string($item['title'] ?? null)]
                        + self::strings($item, ['target', 'context', 'date', 'status', 'reason', 'lang', 'context_lang']);
                    if ($schema >= 3 && isset($row['reason'], $item['reason_lang'])) {
                        $row['reason_lang'] = self::string($item['reason_lang']);
                    }
                    if (array_key_exists('value', $item)) {
                        $value = $item['value'];
                        if (!is_scalar($value) && $value !== null) {
                            throw new DomainException(self::UNAVAILABLE, 404);
                        }
                        $row['value'] = $value;
                    }
                    self::references($item, $row, $references);
                    $entry['items'][] = $row;
                }
            }
            if (($node['omitted'] ?? false) === true && $node['kind'] === 'figure') {
                $omissions[] = $node['key'];
            } elseif (isset($node['media'])) {
                $placement = self::media($node['media'], $assets, $media);
                if ($placement === null) {
                    $omissions[] = $node['key'];
                } else {
                    $entry['media'] = $placement;
                    $credits[] = $placement['credit'];
                }
            }
            if (array_key_exists('children', $node)) {
                $entry['children'] = self::body($node['children'], $assets, $media, $references, $credits, $omissions, $schema);
            }
            $body[] = $entry;
        }
        return $body;
    }

    private static function hasContent(array $body): bool
    {
        foreach ($body as $node) {
            if (trim($node['text'] ?? '') !== '' || !empty($node['items']) || isset($node['media'])
                || self::hasContent($node['children'] ?? [])) {
                return true;
            }
        }
        return false;
    }

    private static function references(array $input, array &$output, array &$references): void
    {
        if (array_key_exists('refs', $input)) {
            $output['refs'] = self::stringList($input['refs']);
            foreach ($output['refs'] as $id) {
                $references[$id] = true;
            }
        }
    }

    private static function sources(array $rows, array $references, bool $extract): array
    {
        $sources = [];
        foreach ($rows as $source) {
            $id = is_array($source) ? ($source['id'] ?? null) : null;
            if (!is_string($id) || $id === '') {
                throw new DomainException(self::UNAVAILABLE, 404);
            }
            if ($extract && !isset($references[$id])) {
                continue;
            }
            if (isset($sources[$id])) {
                throw new DomainException(self::UNAVAILABLE, 404);
            }
            $entry = self::strings($source, ['id', 'title', 'url', 'locator', 'attribution'], required: true);
            if (isset($references[$id]) && (trim($entry['title']) === '' || trim($entry['attribution']) === ''
                || (trim($entry['url']) === '' && trim($entry['locator']) === ''))) {
                throw new DomainException(self::UNAVAILABLE, 404);
            }
            $sources[$id] = $entry;
        }
        if (array_diff_key($references, $sources) !== []) {
            throw new DomainException(self::UNAVAILABLE, 404);
        }
        return array_values($sources);
    }

    private static function media(mixed $placement, array $assets, array &$media): ?array
    {
        $url = is_array($placement) ? ($placement['url'] ?? null) : null;
        if (!is_string($url) || $url === '') {
            throw new DomainException(self::UNAVAILABLE, 404);
        }
        if (array_key_exists($url, $media) && $media[$url] === null) {
            return null;
        }
        if (!array_key_exists($url, $media)) {
            if (!class_exists(PageMedia::class)) {
                throw new DomainException('Page package media provider unavailable.', 503);
            }
            $bytes = PageMedia::bytes($assets, $url);
            if ($bytes === null) {
                $media[$url] = null;
                return null;
            }
        }
        $entry = self::strings($placement, ['asset_id', 'url', 'mime', 'alt', 'caption', 'credit'], required: true)
            + self::strings($placement, ['transcript']);
        foreach (['alt', 'caption', 'credit', 'transcript'] as $field) {
            if (!array_key_exists($field, $entry)) {
                continue;
            }
            $language = $placement['languages'][$field] ?? null;
            if ($entry[$field] !== '' && !in_array($language, ['fr', 'en'], true)) {
                throw new DomainException(self::UNAVAILABLE, 404);
            }
            $entry['languages'][$field] = $entry[$field] === '' ? null : $language;
        }
        $entry['revision'] = self::revision($placement['revision'] ?? null);
        if (trim($entry['credit']) === '' || $entry['asset_id'] === '' || $entry['mime'] === '') {
            throw new DomainException(self::UNAVAILABLE, 404);
        }
        $identity = array_intersect_key($entry, array_flip(['asset_id', 'revision', 'url', 'mime']));
        if (isset($bytes)) {
            $media[$url] = $identity + [
                'size' => strlen($bytes),
                'sha256' => hash('sha256', $bytes),
                'base64' => base64_encode($bytes),
            ];
        } elseif (array_intersect_key($media[$url], $identity) !== $identity) {
            throw new DomainException(self::UNAVAILABLE, 404);
        }
        return $entry;
    }

    private static function revision(mixed $value): int|string
    {
        if (is_int($value) || (is_string($value) && $value !== '')) {
            return $value;
        }
        throw new DomainException(self::UNAVAILABLE, 404);
    }

    private static function strings(array $input, array $keys, bool $required = false): array
    {
        $output = [];
        foreach ($keys as $key) {
            if ($required || array_key_exists($key, $input)) {
                $output[$key] = self::string($input[$key] ?? null);
            }
        }
        return $output;
    }

    private static function string(mixed $value): string
    {
        if (!is_string($value)) {
            throw new DomainException(self::UNAVAILABLE, 404);
        }
        return $value;
    }

    private static function list(mixed $value): array
    {
        if (!is_array($value) || !array_is_list($value)) {
            throw new DomainException(self::UNAVAILABLE, 404);
        }
        return $value;
    }

    private static function rows(mixed $value): array
    {
        return array_map(static function (mixed $row): array {
            if (!is_array($row)) {
                throw new DomainException(self::UNAVAILABLE, 404);
            }
            return $row;
        }, self::list($value));
    }

    private static function stringList(mixed $value): array
    {
        return array_map(self::string(...), self::list($value));
    }

    private static function hashValue(HashContext $hash, mixed $value): void
    {
        if (is_array($value)) {
            $list = array_is_list($value);
            hash_update($hash, ($list ? 'l' : 'm') . count($value) . ':');
            if (!$list) {
                ksort($value, SORT_STRING);
            }
            foreach ($value as $key => $child) {
                if (!$list) {
                    self::hashValue($hash, (string) $key);
                }
                self::hashValue($hash, $child);
            }
            return;
        }
        if (is_float($value)) {
            if (!is_finite($value)) {
                throw new DomainException(self::UNAVAILABLE, 404);
            }
            if ($value === floor($value) && $value >= (float) PHP_INT_MIN && $value < -(float) PHP_INT_MIN) {
                $value = (int) $value;
            }
        }
        if (is_string($value) && preg_match('//u', $value) !== 1) {
            throw new DomainException(self::UNAVAILABLE, 404);
        }
        $token = match (true) {
            $value === null => 'n',
            $value === true => 't',
            $value === false => 'f',
            is_int($value) => 'i' . $value . ':',
            is_float($value) => 'd' . pack('E', $value),
            is_string($value) => 's' . strlen($value) . ':',
            default => throw new DomainException(self::UNAVAILABLE, 404),
        };
        hash_update($hash, $token);
        if (is_string($value)) {
            hash_update($hash, $value);
        }
    }
}

<?php

declare(strict_types=1);

namespace App\PrivateV1;

use RuntimeException;

/** The checked-out catalogue is a baseline. No private records are created on read. */
final class BundledKnowledge
{
    private const ROOT = __DIR__ . '/../../catalogue/knowledges';

    public static function read(): array
    {
        $paths = glob(self::ROOT . '/*.json');
        if (!$paths) {
            throw new RuntimeException('Missing bundled knowledge.');
        }
        $items = [];
        $inventory = '';
        foreach ($paths as $path) {
            $bytes = file_get_contents($path);
            $digest = hash('sha256', $bytes);
            $inventory .= $digest . '  ' . basename($path) . "\n";
            $entry = json_decode($bytes, true, 64, JSON_THROW_ON_ERROR);
            $row = $entry['article'] ?? [];
            $id = $row['id'] ?? '';
            if (!preg_match('/\Aarticle-[0-9a-f]{24}\z/', $id) || isset($items[$id])
                || ($row['published'] ?? false) !== true || ($row['allowed'] ?? false) !== true
                || empty($row['lead']) || empty($row['sections']) || empty($row['sources'])
                || !is_array($entry['versions'] ?? null) || !is_array($entry['history'] ?? null)) {
                throw new RuntimeException('Invalid or duplicate bundled article.');
            }
            $versions = [...$entry['versions'], $row];
            if (count($versions) !== count($entry['history'])) {
                throw new RuntimeException('Incomplete bundled history.');
            }
            foreach ($versions as $index => $version) {
                $event = $entry['history'][$index];
                if ($version['id'] !== $id || $event['id'] !== $id
                    || $event['revision'] !== $version['revision']
                    || ($index && $versions[$index - 1]['revision'] >= $version['revision'])) {
                    throw new RuntimeException('Inconsistent bundled history.');
                }
            }
            $entry['article'] = self::withUrls($row);
            $entry['versions'] = array_map(self::withUrls(...), $entry['versions']);
            $entry['digest'] = $digest;
            $items[$id] = $entry;
        }
        if ($inventory !== file_get_contents(self::ROOT . '.sha256')) {
            throw new RuntimeException('Incomplete or inconsistent knowledge inventory.');
        }
        return $items;
    }

    /** Published locators keep the original URL and the precise location in the source. */
    private static function withUrls(array $row): array
    {
        foreach ($row['sources'] as &$source) {
            if (($source['url'] ?? '') === '') {
                [$url] = explode(' — ', $source['locator'] ?? '', 2);
                if (str_starts_with($url, 'https://') && filter_var($url, FILTER_VALIDATE_URL)
                    && parse_url($url, PHP_URL_USER) === null) {
                    $source['url'] = $url;
                }
            }
        }
        return $row;
    }

    /** Respect all local identities, including unpublished, withheld and withdrawn rows. */
    public static function includeIn(array $state, array $applied): array
    {
        if (!isset($state['catalog']['omniscenda'])) {
            return $state;
        }
        $claimed = ($state['catalog'] ?? []) + ($state['catalogVersions'] ?? [])
            + ($applied['catalog'] ?? []) + ($applied['catalogVersions'] ?? [])
            + array_fill_keys($applied['localArticleIds'] ?? [], true);
        $state['history'] ??= [];
        foreach (array_diff_key($applied['bundle'] ?? self::read(), $claimed) as $id => $entry) {
            if ($state['bundleHolds'][$id] ?? false) {
                continue;
            }
            $state['catalog'][$id] = $entry['article'];
            $state['catalogVersions'][$id] = $entry['versions'];
            array_push($state['history'], ...$entry['history']);
        }
        return $state;
    }
}

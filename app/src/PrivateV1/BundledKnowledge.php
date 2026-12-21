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
        foreach ($paths as $path) {
            $entry = json_decode(file_get_contents($path), true, 64, JSON_THROW_ON_ERROR);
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
            $items[$id] = $entry;
        }
        return $items;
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
            $state['catalog'][$id] = $entry['article'];
            $state['catalogVersions'][$id] = $entry['versions'];
            array_push($state['history'], ...$entry['history']);
        }
        return $state;
    }
}

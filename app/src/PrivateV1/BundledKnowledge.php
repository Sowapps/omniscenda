<?php

declare(strict_types=1);

namespace App\PrivateV1;

use JsonException;
use Omniscenda\Json\{JsonCodecException, ValidatedJsonReader};
use RuntimeException;

/** The checked-out catalogue is a baseline. No private records are created on read. */
final class BundledKnowledge
{
    private const ROOT = __DIR__ . '/../../catalogue/knowledges';
    private const ILLUSTRATIONS = __DIR__ . '/../../catalogue/illustrations';
    // Allow a 16 MiB reviewed rendition in base64 plus its JSON metadata.
    private const MAX_ATTACHMENT_BYTES = 23 * 1024 * 1024;

    public static function read(?array &$originals = null): array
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
            if (isset($originals[$id])) {
                // Transport must retain exact earlier revisions, before resolving reader URLs.
                $originals[$id] = json_decode($bytes, false, 64, JSON_THROW_ON_ERROR);
            }
            $entry['article'] = self::withUrls($row);
            $entry['versions'] = array_map(self::withUrls(...), $entry['versions']);
            $entry['digest'] = $digest;
            $items[$id] = $entry;
        }
        if ($inventory !== file_get_contents(self::ROOT . '.sha256')) {
            throw new RuntimeException('Incomplete or inconsistent knowledge inventory.');
        }
        foreach (self::illustrations($items) as $id => $illustration) {
            $items[$id]['illustration'] = $illustration;
        }
        return $items;
    }

    public static function hasIllustrationInventory(): bool
    {
        return is_file(self::ILLUSTRATIONS . '.sha256');
    }

    /** Installed media remain reviewable while a placement or its article is held. */
    public static function illustrationRevisions(?array $bundle = null): array
    {
        $revisions = [];
        foreach ($bundle ?? (self::hasIllustrationInventory() ? self::read() : []) as $entry) {
            $illustration = $entry['illustration'] ?? null;
            if ($illustration !== null) {
                $asset = $illustration['asset'];
                // Multiple placements of an asset share its hold at the latest issued revision.
                $revisions[$asset] = max($revisions[$asset] ?? 0, $illustration['revision']);
            }
        }
        return $revisions;
    }

    private static function illustrations(array $items): array
    {
        $inventory = self::optionalFile(self::ILLUSTRATIONS . '.sha256', 1024 * 1024);
        if ($inventory === null || $inventory === '' || !str_ends_with($inventory, "\n")
            || is_link(self::ILLUSTRATIONS)) {
            return [];
        }
        $listed = [];
        $previous = '';
        foreach (explode("\n", substr($inventory, 0, -1)) as $line) {
            if (preg_match('/\A([0-9a-f]{64})  (article-[0-9a-f]{24})\.json\z/', $line, $match) !== 1
                || strcmp($previous, $match[2]) >= 0) {
                return [];
            }
            [, $digest, $id] = $match;
            $listed[$id] = $digest;
            $previous = $id;
        }
        $illustrations = [];
        foreach (array_intersect_key($listed, $items) as $id => $digest) {
            $bytes = self::optionalFile(self::ILLUSTRATIONS . "/$id.json", self::MAX_ATTACHMENT_BYTES);
            // Base64 contains no commas. Bound decoded member and item counts
            // while allowing punctuation in the bounded metadata fields.
            if ($bytes === null || substr_count($bytes, ',') > 16384 || hash('sha256', $bytes) !== $digest) {
                continue;
            }
            try {
                // The exact reader rejects duplicate members, including escaped aliases.
                ValidatedJsonReader::decode($bytes, 8);
                $attachment = json_decode($bytes, true, 9, JSON_THROW_ON_ERROR);
            } catch (JsonException | JsonCodecException) {
                continue;
            }
            $item = $items[$id];
            if (!is_array($attachment) || count($attachment) !== 7
                || ($attachment['id'] ?? null) !== $id
                || !is_int($attachment['revision'] ?? null) || $attachment['revision'] < 1
                || $attachment['revision'] !== $item['article']['revision']
                || ($attachment['digest'] ?? null) !== $item['digest']
                || !PageComposition::validBundledIllustration($attachment)) {
                continue;
            }
            $illustrations[$id] = $attachment + ['issuedDigest' => $digest];
        }
        return $illustrations;
    }

    /** Detect a deployment crossing a page read without decoding the entire catalogue twice. */
    public static function inventories(): array
    {
        return [
            @hash_file('sha256', self::ROOT . '.sha256'),
            self::optionalFile(self::ILLUSTRATIONS . '.sha256', 1024 * 1024),
        ];
    }

    public static function requireUnchanged(array $inventories, array $bundle): void
    {
        clearstatcache(true);
        foreach ($bundle as $id => $entry) {
            if (!isset($entry['illustration'])) {
                continue;
            }
            $bytes = is_link(self::ILLUSTRATIONS) ? null
                : self::optionalFile(self::ILLUSTRATIONS . "/$id.json", self::MAX_ATTACHMENT_BYTES);
            if ($bytes === null || hash('sha256', $bytes) !== $entry['illustration']['issuedDigest']) {
                throw new RuntimeException('Issued illustration changed during projection.');
            }
        }
        if ($inventories !== self::inventories()) {
            throw new RuntimeException('Installed inventory changed during projection.');
        }
    }

    private static function optionalFile(string $path, int $maximum): ?string
    {
        clearstatcache(true, $path);
        if (is_link($path) || !is_file($path)) {
            return null;
        }
        $bytes = @file_get_contents($path, false, null, 0, $maximum + 1);
        return $bytes !== false && strlen($bytes) <= $maximum ? $bytes : null;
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
        // This projection belongs to the installed bundle, never to the private store.
        unset($state['_bundledIllustrations'], $state['_installedAdditions']);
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
            // On the producing instance, replay an installed addition once against its
            // pinned base. ArticleOverlay checks the result against the shipped edition.
            $overlay = $applied['legacyOverlays'][$id] ?? null;
            if (($overlay['current']['enrichment'] ?? false) === true && $overlay['versions'] === []
                && $entry['article']['revision'] === $overlay['origin']['revision'] + 1
                && $overlay['current']['revision'] === $entry['article']['revision']
                && $entry['versions'] !== [] && end($entry['versions'])['revision'] === $overlay['origin']['revision']) {
                $state['_installedAdditions'][$id] = [$entry['article'], array_pop($entry['history'])];
                $entry['article'] = array_pop($entry['versions']);
            }
            $state['catalog'][$id] = $entry['article'];
            $state['catalogVersions'][$id] = $entry['versions'];
            array_push($state['history'], ...$entry['history']);
            if (isset($entry['illustration']) && !isset($applied['legacyOverlays'][$id])
                && !array_key_exists('_composition', $entry['article']) && empty($state['pageBodies'][$id])) {
                $state['_bundledIllustrations'][$id] = $entry['illustration'];
            }
        }
        return $state;
    }
}

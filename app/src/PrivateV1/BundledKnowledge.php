<?php

declare(strict_types=1);

namespace App\PrivateV1;

use JsonException;
use Omniscenda\Json\{JsonCodecException, ValidatedJsonReader};
use RuntimeException;

/** The checked-out catalogue is a baseline. No private records are created on read. */
final class BundledKnowledge
{
    // Allow a 16 MiB reviewed rendition in base64 plus its JSON metadata.
    private const MAX_ATTACHMENT_BYTES = 23 * 1024 * 1024;

    private static function root(): string
    {
        return InstalledCatalogue::path() . '/knowledges';
    }

    private static function pictures(): string
    {
        return InstalledCatalogue::path() . '/illustrations';
    }

    public static function read(?array &$originals = null): array
    {
        $paths = glob(self::root() . '/*.json');
        if (!$paths) {
            throw new RuntimeException('Missing bundled knowledge.');
        }
        $items = [];
        $inventory = '';
        foreach ($paths as $path) {
            $bytes = file_get_contents($path);
            $digest = hash('sha256', $bytes);
            $inventory .= $digest . '  ' . basename($path) . "\n";
            $entry = self::entry($bytes, $digest);
            $id = $entry['article']['id'];
            if (isset($items[$id])) {
                throw new RuntimeException('Invalid or duplicate bundled article.');
            }
            if (isset($originals[$id])) {
                // Transport must retain exact earlier revisions, before resolving reader URLs.
                $originals[$id] = json_decode($bytes, false, 64, JSON_THROW_ON_ERROR);
            }
            $items[$id] = $entry;
        }
        if ($inventory !== file_get_contents(self::root() . '.sha256')) {
            throw new RuntimeException('Incomplete or inconsistent knowledge inventory.');
        }
        foreach (self::illustrations($items) as $id => $illustration) {
            $items[$id]['illustration'] = $illustration;
        }
        return $items;
    }

    /**
     * Prove every byte of the installed catalogue against its inventory, without decoding it. The same bytes always give
     * the same entries, so a reading that was built from them needs no more. Only the few entries with an illustration are read.
     *
     * @return array{string, array} A digest of all that read() depends on, and the entries that hold an illustration.
     */
    public static function verified(): array
    {
        $paths = glob(self::root() . '/*.json');
        if (!$paths) {
            throw new RuntimeException('Missing bundled knowledge.');
        }
        $inventory = '';
        $digests = [];
        foreach ($paths as $path) {
            $digests[$path] = hash_file('sha256', $path);
            $inventory .= $digests[$path] . '  ' . basename($path) . "\n";
        }
        if ($inventory !== file_get_contents(self::root() . '.sha256')) {
            throw new RuntimeException('Incomplete or inconsistent knowledge inventory.');
        }
        $items = [];
        foreach (glob(self::pictures() . '/article-*.json') ?: [] as $illustration) {
            $path = self::root() . '/' . basename($illustration);
            if (!isset($digests[$path])) {
                continue;
            }
            $bytes = (string)file_get_contents($path);
            if (hash('sha256', $bytes) !== $digests[$path]) {
                throw new RuntimeException('Installed inventory changed during projection.');
            }
            $entry = self::entry($bytes, $digests[$path]);
            $items[$entry['article']['id']] = $entry;
        }
        $illustrated = [];
        foreach (self::illustrations($items) as $id => $attachment) {
            $illustrated[$id] = $items[$id] + ['illustration' => $attachment];
        }
        $issued = array_map(static fn(array $entry): string => $entry['illustration']['issuedDigest'], $illustrated);
        return [hash('sha256', $inventory . "\0" . json_encode($issued, JSON_THROW_ON_ERROR)), $illustrated];
    }

    /** One installed subject with its whole history, checked. */
    private static function entry(string $bytes, string $digest): array
    {
        $entry = json_decode($bytes, true, 64, JSON_THROW_ON_ERROR);
        $row = $entry['article'] ?? [];
        $id = $row['id'] ?? '';
        if (!preg_match('/\Aarticle-[0-9a-f]{24}\z/', $id)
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
        return $entry;
    }

    public static function hasIllustrationInventory(): bool
    {
        return is_file(self::pictures() . '.sha256');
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
        $inventory = self::optionalFile(self::pictures() . '.sha256', 1024 * 1024);
        if ($inventory === null || $inventory === '' || !str_ends_with($inventory, "\n")
            || is_link(self::pictures())) {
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
            $bytes = self::optionalFile(self::pictures() . "/$id.json", self::MAX_ATTACHMENT_BYTES);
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
            @hash_file('sha256', self::root() . '.sha256'),
            self::optionalFile(self::pictures() . '.sha256', 1024 * 1024),
        ];
    }

    public static function requireUnchanged(array $inventories, array $bundle): void
    {
        clearstatcache(true);
        foreach ($bundle as $id => $entry) {
            if (!isset($entry['illustration'])) {
                continue;
            }
            $bytes = is_link(self::pictures()) ? null
                : self::optionalFile(self::pictures() . "/$id.json", self::MAX_ATTACHMENT_BYTES);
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
                if (self::linkable($url)) {
                    $source['url'] = $url;
                }
            }
        }
        return $row;
    }

    /** The rule of research_url in v1_public.py, so that a written edition reads as it was approved. */
    private static function linkable(string $url): bool
    {
        if (preg_match('~\Ahttps://([a-zA-Z0-9.-]+)(?::443)?((?:/|[?#])[a-zA-Z0-9._\~:/?#@!$&()*+,;=%-]*)?\z~', $url, $part) !== 1) {
            return false;
        }
        $labels = explode('.', strtolower($part[1]));
        $last = $labels[array_key_last($labels)];
        $suffix = $part[2] ?? '';
        return strlen($part[1]) <= 253 && count($labels) >= 2 && preg_match('/\A[a-z][a-z0-9-]*\z/', $last) === 1
            && preg_grep('/\A[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\z/', $labels, PREG_GREP_INVERT) === []
            && !in_array($last, ['alt', 'arpa', 'corp', 'example', 'home', 'internal', 'invalid', 'lan', 'local', 'localdomain',
                'localhost', 'onion', 'test'], true)
            && $labels[0] !== 'localhost' && substr_count($suffix, '#') <= 1
            && preg_match('/%(?![0-9a-f]{2})|%(?:[01][0-9a-f]|22|25|3c|3e|5c|60|7f)/i', $suffix) !== 1;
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

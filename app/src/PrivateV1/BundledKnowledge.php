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

    /**
     * Every installed subject, decoded one after the other. The last step proves the inventory, so nothing may be shown before the end.
     * A file already `known` with the same digest is proved without being decoded.
     *
     * @param array<string, array{string, string}> $known Digest and subject by file.
     * @return \Generator<string, array>
     */
    public static function each(array $known = []): \Generator
    {
        $inventory = '';
        foreach (glob(self::root() . '/*.json') ?: throw new RuntimeException('Missing bundled knowledge.') as $path) {
            $bytes = file_get_contents($path);
            $digest = hash('sha256', $bytes);
            $inventory .= $digest . '  ' . basename($path) . "\n";
            if (($known[basename($path)][0] ?? null) === $digest) {
                yield $known[basename($path)][1] => ['file' => basename($path), 'digest' => $digest];
                continue;
            }
            $entry = self::entry($bytes, $digest);
            yield $entry['article']['id'] => $entry + ['file' => basename($path)];
        }
        if ($inventory !== file_get_contents(self::root() . '.sha256')) {
            throw new RuntimeException('Incomplete or inconsistent knowledge inventory.');
        }
    }

    /**
     * These subjects only, for an inventory already proved. A file is named by its subject or by its address.
     *
     * @return \Generator<string, array>
     */
    public static function some(array $ids): \Generator
    {
        foreach (self::inventory() as $file => $digest) {
            $named = preg_match('/\A(article-[0-9a-f]{24})\.json\z/', $file, $found) === 1;
            if ($named && !isset($ids[$found[1]])) {
                continue;
            }
            $entry = self::one($file, $digest);
            if (isset($ids[$entry['article']['id']])) {
                yield $entry['article']['id'] => $entry;
            }
        }
    }

    /** These subjects as their files hold them, before any address is resolved. A transport keeps their exact records. */
    public static function originals(array $ids): array
    {
        $found = [];
        foreach (self::inventory() as $file => $digest) {
            if (preg_match('/\A(article-[0-9a-f]{24})\.json\z/', $file, $named) === 1 && !in_array($named[1], $ids, true)) {
                continue;
            }
            $entry = json_decode((string)@file_get_contents(self::root() . '/' . $file), false, 64, JSON_THROW_ON_ERROR);
            if (in_array($entry->article->id, $ids, true)) {
                $found[$entry->article->id] = $entry;
            }
        }
        return $found;
    }

    /** One installed subject from its file, with its illustration. Its bytes are those of the inventory that was proved before. */
    public static function one(string $file, string $digest): array
    {
        $bytes = (string)@file_get_contents(self::root() . '/' . $file);
        if (basename($file) !== $file || hash('sha256', $bytes) !== $digest) {
            throw new RuntimeException('Installed inventory changed during projection.');
        }
        $entry = self::entry($bytes, $digest);
        $id = $entry['article']['id'];
        $illustration = is_file(self::pictures() . "/$id.json") ? self::illustrations([$id => $entry])[$id] ?? null : null;
        return $illustration === null ? $entry : $entry + ['illustration' => $illustration];
    }

    /**
     * What the pages of the other subjects can show of this one: its name, its type and its place among them. Its text, its facts and its history
     * stay on the disk. When no source is held here, only the sources that decide whether it can be seen are needed.
     */
    public static function outline(array $entry, bool $lean = false): array
    {
        $row = $entry['article'];
        // An impossible date closes a subject.
        $row['facts'] = array_values(array_filter($row['facts'] ?? [], static fn(mixed $fact): bool => is_string($fact['value'] ?? null)
            && preg_match('/^(\d{4})-(\d{2})-(\d{2})$/D', $fact['value'], $parts) === 1 && !checkdate((int)$parts[2], (int)$parts[3], (int)$parts[1])));
        if ($lean) {
            $cited = array_fill_keys(array_merge($row['leadRefs'] ?? [], ...array_column($row['relations'] ?? [], 'refs')), true);
            $names = array_count_values(array_column($row['sources'], 'id'));
            $seen = [];
            $row['sources'] = array_values(array_filter($row['sources'], static function (array $source) use ($cited, $names, &$seen): bool {
                // One source of each kind of rights is enough to decide.
                $rights = serialize([array_diff_key($source['policy'] ?? [], ['attribution'=>true]), array_diff_key($source, array_flip(['id', 'title', 'url', 'locator', 'edition', 'policy']))]);
                $known = isset($seen[$rights]);
                $seen[$rights] = true;
                return !$known || isset($cited[$source['id'] ?? '']) || ($names[$source['id'] ?? ''] ?? 0) !== 1;
            }));
        }
        $row['lead'] = '·';
        $row['sections'] = [];
        if (isset($row['variants'])) {
            $row['variants'] = array_intersect_key(is_array($row['variants']) ? $row['variants'] : [], ['title'=>true, 'type'=>true]);
        }
        return ['article'=>$row, 'versions'=>[], 'history'=>[], 'digest'=>$entry['digest']];
    }

    /**
     * The subjects with a usable illustration, read again from their proved files, one at a time. Their files are named by their identifier.
     *
     * @return \Generator<string, array>
     */
    public static function pictured(): \Generator
    {
        $files = self::inventory();
        foreach (glob(self::pictures() . '/article-*.json') ?: [] as $path) {
            $entry = isset($files[basename($path)]) ? self::one(basename($path), $files[basename($path)]) : [];
            if (isset($entry['illustration'])) {
                yield $entry['article']['id'] => $entry;
            }
        }
    }

    /** Whether this subject has an installed illustration, usable or not. */
    public static function illustrated(string $id): bool
    {
        return is_file(self::pictures() . "/$id.json");
    }

    /** The files of the installed subjects with their digests, as their inventory gives them. */
    public static function inventory(): array
    {
        $files = [];
        foreach (explode("\n", rtrim((string)file_get_contents(self::root() . '.sha256'), "\n")) as $line) {
            [$digest, $file] = explode('  ', $line, 2) + [1 => ''];
            $files[$file] = $digest;
        }
        return $files;
    }

    /**
     * Whether the present edition holds every subject and every illustration of a former one, byte for byte. It has then only grown: nothing was
     * withdrawn, corrected or restricted, so the former pages still tell the truth.
     */
    public static function grown(string $former): bool
    {
        foreach ([self::root() => "$former/knowledges.sha256", self::pictures() => "$former/illustrations.sha256"] as $present => $before) {
            $lines = static fn(string $path): array => explode("\n", rtrim(is_file($path) ? (string)file_get_contents($path) : '', "\n"));
            if (array_diff($lines($before), $lines($present . '.sha256'), ['']) !== []) {
                return false;
            }
        }
        return true;
    }

    /**
     * What a visit proves. The catalogue of a release is proved whole, as before. An edition received beside the instance is named by its content
     * and was proved when its pages were prepared, so a visit reads its two inventories: its cost does not grow with the catalogue.
     */
    public static function proved(): array
    {
        if (InstalledCatalogue::path() === InstalledCatalogue::release()) {
            return self::verified();
        }
        $inventory = (string)@file_get_contents(self::root() . '.sha256');
        if ($inventory === '') {
            throw new RuntimeException('Missing bundled knowledge.');
        }
        return [hash('sha256', $inventory . "\0" . self::optionalFile(self::pictures() . '.sha256', 1024 * 1024)), []];
    }

    public static function read(): array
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
     * @param bool $held Whether the entries with an illustration are wanted too. Otherwise each one is read and let go.
     * @return array{string, array} A digest of all that read() depends on, and the entries that hold an illustration.
     */
    public static function verified(bool $held = true): array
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
        $illustrated = $issued = [];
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
            foreach (self::illustrations([$entry['article']['id'] => $entry]) as $id => $attachment) {
                $issued[$id] = $attachment['issuedDigest'];
                if ($held) {
                    $illustrated[$id] = $entry + ['illustration' => $attachment];
                }
            }
        }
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
    public static function illustrationRevisions(): array
    {
        $revisions = [];
        foreach (self::hasIllustrationInventory() ? self::pictured() : [] as $entry) {
            $asset = $entry['illustration']['asset'];
            // Multiple placements of an asset share its hold at the latest issued revision.
            $revisions[$asset] = max($revisions[$asset] ?? 0, $entry['illustration']['revision']);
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
    /** The subjects that this instance took over, even to hide them. The installed edition of these is never shown here. */
    public static function claimed(array $state, array $applied): array
    {
        return ($state['catalog'] ?? []) + ($state['catalogVersions'] ?? []) + ($applied['catalog'] ?? []) + ($applied['catalogVersions'] ?? [])
            + array_fill_keys($applied['localArticleIds'] ?? [], true);
    }

    public static function includeIn(array $state, array $applied): array
    {
        // This projection belongs to the installed bundle, never to the private store.
        unset($state['_bundledIllustrations'], $state['_installedAdditions']);
        if (!isset($state['catalog']['omniscenda'])) {
            return $state;
        }
        $claimed = self::claimed($state, $applied);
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

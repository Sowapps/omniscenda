<?php

declare(strict_types=1);

namespace App\PrivateV1;

/**
 * The folder that holds the knowledges of this visit: an edition received beside the private instance, or the one of the release.
 * It is resolved once, so a reception that ends meanwhile never mixes two editions. The next visit reads the new one.
 */
final class InstalledCatalogue
{
    private static ?string $path = null;
    /** The edition of the prepared pages that this visit reads, while those of the present one are not ready. */
    private static ?string $followed = null;

    public static function path(): string
    {
        return self::$followed ?? (self::$path ??= self::resolve(self::folder()));
    }

    /** A visit reads its pages, their texts and their marks from one edition. Null comes back to the present one. */
    public static function follow(?string $edition): void
    {
        self::$followed = $edition;
    }

    /** The knowledge folder of the instance, when one is known. */
    public static function folder(): ?string
    {
        $folder = getenv('OS_KNOWLEDGE_HOME', true) ?: getenv('OS_KNOWLEDGE_HOME') ?: '';
        if ($folder === '') {
            $home = getenv('OS_PRIVATE_HOME', true) ?: getenv('OS_PRIVATE_HOME') ?: '';
            $folder = $home === '' ? '' : dirname($home) . '/knowledge';
            // A development checkout keeps its instance beside its code. A release image never holds this folder.
            $working = dirname(__DIR__, 2) . '/var/knowledge';
            if (!is_file("$folder/current") && is_file("$working/current")) {
                $folder = $working;
            }
        }
        return str_starts_with($folder, '/') && !str_contains($folder, '/../') ? $folder : null;
    }

    /** What a cached page depends on beside the records: the reading copies, their places and the marks. */
    public static function seal(): string
    {
        $path = self::path();
        if ($path !== self::release()) {
            return basename($path);  // An edition is named by its whole content.
        }
        return hash('sha256', implode("\0", array_map(
            static fn(string $file): string => is_file("$path/$file") ? (string)hash_file('sha256', "$path/$file") : '', ['markdown/index.json', 'to-complete.json'],
        )));
    }

    public static function release(): string
    {
        return dirname(__DIR__, 2) . '/catalogue';
    }

    /** A missing pinned edition must never reveal the release's withdrawn records. */
    public static function resolve(?string $folder): string
    {
        if ($folder === null) {
            return self::release();
        }
        $pointer = $folder . '/current';
        $status = $folder . '/status.json';
        $state = is_file($status) && !is_link($status)
            ? json_decode((string)@file_get_contents($status), true) : [];
        $name = !is_link($pointer) && is_file($pointer)
            ? trim((string)@file_get_contents($pointer, false, null, 0, 64)) : '';
        $edition = $folder . '/editions/' . $name;
        $valid = preg_match('/\A[0-9a-f]{24}\z/', $name) === 1 && is_dir($edition)
            && !is_link($edition) && !is_link(dirname($edition)) && is_file($edition . '/knowledges.sha256');
        if (!is_array($state) || is_link($status) || (is_file($pointer) && !is_file($status))
            || ((!empty($state['switching']) || !empty($state['edition']) || file_exists($pointer)) && !$valid)
            || (!empty($state['historical']) && empty($state['switching'])
                && (!$valid || $name !== ($state['edition'] ?? null)))) {
            throw new \RuntimeException('Selected edition unavailable.');
        }
        return $valid ? $edition : self::release();
    }

    /** Only the offline check of a new edition chooses its folder. */
    public static function check(string $edition): void
    {
        if (PHP_SAPI !== 'cli' || !str_starts_with($edition, '/') || !is_dir($edition) || is_link($edition)) {
            throw new \InvalidArgumentException('Give the directory of an edition.');
        }
        self::$path = $edition;
    }

    /** A process that lives longer than one visit starts again from the present edition. */
    public static function forget(): void
    {
        self::$path = self::$followed = null;
        clearstatcache();
    }
}

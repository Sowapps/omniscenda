<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DateTimeImmutable;
use FilesystemIterator;
use InvalidArgumentException;
use RecursiveDirectoryIterator;
use RecursiveIteratorIterator;
use RuntimeException;
use UnexpectedValueException;

final class PageEdition
{
    private const VERSION = 3;
    // It detects a damaged entry. The slot is already private to the account of the site, so a slower digest would add nothing.
    public const SEAL = 'xxh128';
    private const SEAL_LENGTH = 32;
    private const JSON = JSON_THROW_ON_ERROR | JSON_PRESERVE_ZERO_FRACTION;

    /**
     * The builder uses the supplied state for one locale and use and returns
     * an array of public JSON data. Store and PageEdition calls must stay
     * outside the builder.
     */
    public static function read(string $home, string $lang, bool $export, callable $build, string $purpose = 'read'): array
    {
        if (!preg_match('/^(fr|en)(-(?:[a-z]{2}|[0-9]{3}))?$/D', $lang)) {
            throw new InvalidArgumentException('Unsupported edition language.');
        }
        if (!in_array($purpose, ['read', 'page'], true)) {
            throw new InvalidArgumentException('Unsupported edition purpose.');
        }

        $home = StoragePath::instance($home);
        $data = StoragePath::check($home . '/data');
        self::requirePrivateDirectory($home);
        self::requirePrivateDirectory($data);
        $directory = StoragePath::editionCache($home);
        $inventories = BundledKnowledge::inventories();
        // A visit proves the installed bytes and reads the current decisions. Only a rebuild decodes the whole catalogue.
        [$seal, $illustrated] = BundledKnowledge::verified();
        $decisions = Application::decisions($home);
        $verifyBundle = static function () use ($inventories, $illustrated): void {
            BundledKnowledge::requireUnchanged($inventories, $illustrated);
        };
        $projection = hash('sha256', $seal . "\0" . InstalledCatalogue::seal() . "\0" . $decisions);
        $fingerprint = static fn(): string => hash('sha256', self::fingerprint($data, $lang) . $projection);
        // Use the current verified bundle for bytes, never a cached rendition.
        $issued = PageComposition::issuedFiles($illustrated, substr($lang, 0, 2));
        $rebuild = static function (?callable $publish = null) use ($data, $fingerprint, $lang, $export, $build, $decisions, $issued, $verifyBundle): array {
            $applied = ['bundle'=>BundledKnowledge::read()] + ($decisions === '' ? [] : json_decode($decisions, true, 64, JSON_THROW_ON_ERROR));
            $store = new Store($data);
            for ($attempt = 0; $attempt < 3; ++$attempt) {
                [$result, $from, $until] = $store->transaction(static function (array $state) use ($fingerprint, $lang, $export, $build, $applied, $issued, $publish, $verifyBundle): array {
                    $view = Application::merge($state, $applied);
                    $input = $fingerprint();
                    $now = microtime(true);
                    $from = PHP_INT_MIN;
                    $until = null;
                    self::limitRights($view, $now, $from, $until);
                    if (class_exists(PageMedia::class)) {
                        $assets = PageMedia::assets(substr($lang, 0, 2));
                        self::limitRights($assets, $now, $from, $until);
                    }

                    $edition = hash('sha256', json_encode([$input, $from, $until], self::JSON));
                    $result = $build($view, $edition, $applied['bundle']);
                    if (!is_array($result)) {
                        throw new UnexpectedValueException('The edition builder must return an array.');
                    }
                    if ($input !== $fingerprint()) {
                        throw new RuntimeException('Edition dependencies changed during projection.');
                    }
                    if ($publish !== null && self::inWindow(microtime(true), $from, $until)
                        && !PageComposition::present($view['catalog'] ?? [])) {
                        $record = self::cacheRecord($result, $issued, $input, $export, $from, $until);
                        if ($record !== null) {
                            $publish($record);
                        }
                    }
                    $verifyBundle();
                    return [$result, $from, $until];
                });
                if (self::inWindow(microtime(true), $from, $until)) {
                    return $result;
                }
            }
            throw new RuntimeException('Rights changed repeatedly during edition projection.');
        };

        if ($directory === null) {
            return $rebuild();
        }

        // One regional slot per family and purpose. The fingerprint still binds the exact tag.
        $slot = $directory . '/' . substr($lang, 0, 2) . (strlen($lang) > 2 ? '-regional' : '')
            . ($export ? '-export' : '-' . $purpose);
        $path = $slot . '.cache';
        $lockPath = $slot . '.lock';
        $lock = self::openPrivateFile($lockPath, create: true);
        if ($lock === null) {
            return $rebuild();
        }
        $usable = static fn(): bool => StoragePath::editionCache($home) === $directory
            && self::matchesPrivateFile($lockPath, $lock);
        $lookup = static function () use ($data, $path, $fingerprint, $export, $issued, $verifyBundle, $usable): ?array {
            // Store locks the data directory itself for publication and recovery.
            $storeLock = @fopen($data, 'rb');
            if ($storeLock === false) {
                throw new RuntimeException('Cannot open the store directory for edition lookup.');
            }
            try {
                if (!flock($storeLock, LOCK_SH)) {
                    throw new RuntimeException('Cannot lock the store for edition lookup.');
                }
                $input = $fingerprint();
                $record = $usable() ? self::cached($path, $input, $export) : null;
                if ($record === null) {
                    return null;
                }
                $result = $record['result'];
                foreach ($result['assets'] ?? [] as $url => $file) {
                    if (str_starts_with((string) $url, '/media/composition/')) {
                        $current = $issued[$url] ?? null;
                        if ($current === null || array_diff_key($current, ['bytes'=>true]) !== $file) {
                            return null;
                        }
                        $result['assets'][$url] = $current;
                    }
                }
                $verifyBundle();
                return self::inWindow(microtime(true), $record['from'], $record['until']) ? $result : null;
            } finally {
                fclose($storeLock);
            }
        };

        // Per-slot single flight. Readers can use a complete atomic publication
        // without acquiring the slot lock.
        try {
            $result = $lookup();
            if ($result !== null) {
                return $result;
            }
            if (!$usable() || !@flock($lock, LOCK_EX)) {
                return $rebuild();
            }
            return $lookup() ?? $rebuild(static function (string $record) use ($path, $usable): void {
                if ($usable()) {
                    self::publish($path, hash(self::SEAL, $record) . "\n" . $record);
                }
            });
        } finally {
            fclose($lock);
        }
    }

    private static function fingerprint(string $data, string $lang): string
    {
        clearstatcache(true);
        $state = $data . '/state.json';
        if (is_link($state)) {
            throw new RuntimeException('The store state file must be a regular file.');
        }

        $root = dirname(__DIR__, 2);
        $files = [];
        foreach (['src/PrivateV1', 'public/media'] as $tree) {
            $directory = $root . '/' . $tree;
            if (is_link($directory) || (!is_dir($directory) && ($tree !== 'public/media' || file_exists($directory)))) {
                throw new RuntimeException('Invalid edition dependency directory.');
            }
            if (!is_dir($directory)) {
                continue;
            }
            $entries = new RecursiveIteratorIterator(
                new RecursiveDirectoryIterator($directory, FilesystemIterator::SKIP_DOTS),
                RecursiveIteratorIterator::SELF_FIRST,
            );
            foreach ($entries as $entry) {
                if ($entry->isLink()) {
                    throw new RuntimeException('Edition dependencies must not contain symbolic links.');
                }
                if (!$entry->isDir() && ($tree === 'public/media' || strtolower($entry->getExtension()) === 'php')) {
                    $name = $entry->getPathname();
                    $files[substr($name, strlen($root) + 1)] = self::digestFile($name);
                }
            }
        }
        ksort($files, SORT_STRING);

        return hash('sha256', json_encode([
            self::VERSION, $lang, file_exists($state) ? self::digestFile($state) : null, $files,
        ], self::JSON));
    }

    private static function digestFile(string $path): string
    {
        if (!is_file($path) || ($digest = @hash_file('sha256', $path)) === false) {
            throw new RuntimeException('Cannot read an edition dependency.');
        }
        return $digest;
    }

    private static function limitRights(array &$row, float $now, int|float &$from, int|float|null &$until): void
    {
        if (isset($row['expires_at'])) {
            $expires = self::expiry($row['expires_at']);
            if ($expires === null || $expires <= $now) {
                if ($expires !== null) {
                    $from = max($from, $expires);
                }
                if (array_key_exists('revoked', $row)) {
                    $row['revoked'] = true;
                }
            } else {
                $until = $until === null ? $expires : min($until, $expires);
            }
        }
        foreach ($row as &$child) {
            if (is_array($child)) {
                self::limitRights($child, $now, $from, $until);
            }
        }
    }

    private static function expiry(mixed $value): int|float|null
    {
        if (is_int($value)) {
            return $value;
        }
        if (!is_string($value) || !preg_match(
            '/\A(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(\.\d{1,6})?(Z|[+-]\d{2}:\d{2})\z/',
            $value,
            $parts,
        )) {
            return null;
        }
        $normalized = $parts[1] . ($parts[3] === 'Z' ? '+00:00' : $parts[3]);
        $date = DateTimeImmutable::createFromFormat('!' . DATE_ATOM, $normalized);
        if ($date === false || $date->format(DATE_ATOM) !== $normalized) {
            return null;
        }
        return $parts[2] === '' ? $date->getTimestamp() : $date->getTimestamp() + (float)$parts[2];
    }

    private static function inWindow(float $now, int|float $from, int|float|null $until): bool
    {
        return $from <= $now && ($until === null || $now < $until);
    }

    private static function cacheRecord(
        array $result, array $issued, string $input, bool $export, int|float $from, int|float|null $until,
    ): ?string {
        // Only public, bundle-bound placements may cache their metadata.
        foreach ($result['assets'] ?? [] as $url => $file) {
            if (str_starts_with((string) $url, '/media/composition/')) {
                if (!isset($issued[$url]) || $issued[$url] !== $file) {
                    return null;
                }
                unset($result['assets'][$url]['bytes']);
            }
        }
        $portable = json_encode($result, self::JSON);
        if (json_decode($portable, true, 512, JSON_THROW_ON_ERROR) !== $result) {
            throw new UnexpectedValueException('The edition builder must return JSON-compatible arrays and scalars.');
        }
        // Only arrays and scalars get here. This form reads three times faster than JSON.
        return serialize(compact('input', 'export', 'from', 'until', 'result'));
    }

    private static function cached(string $path, string $input, bool $export): ?array
    {
        $stream = self::openPrivateFile($path);
        if ($stream === null) {
            return null;
        }
        try {
            $bytes = @stream_get_contents($stream);
        } finally {
            fclose($stream);
        }
        if ($bytes === false || ($bytes[self::SEAL_LENGTH] ?? '') !== "\n") {
            return null;
        }
        $sealed = substr($bytes, self::SEAL_LENGTH + 1);
        if (!hash_equals(hash(self::SEAL, $sealed), substr($bytes, 0, self::SEAL_LENGTH))) {
            return null;
        }
        try {
            // No class of the application is ever instantiated from an entry. Any object makes its shape invalid below.
            $record = @unserialize($sealed, ['allowed_classes' => false]);
            if (!is_array($record)) {
                return null;
            }
            $from = $record['from'] ?? null;
            $until = $record['until'] ?? null;
            if (($record['input'] ?? null) !== $input || ($record['export'] ?? null) !== $export
                || !(is_int($from) || is_float($from))
                || !is_finite($from)
                || !array_key_exists('until', $record) || !($until === null || is_int($until) || is_float($until))
                || ($until !== null && !is_finite($until))
                || !is_array($record['result'] ?? null) || !is_array($record['result']['assets'] ?? [])) {
                return null;
            }
            return self::inWindow(microtime(true), $from, $until) ? $record : null;
        } catch (\Throwable) {
            return null;
        }
    }

    private static function requirePrivateDirectory(string $path): void
    {
        clearstatcache(true, $path);
        $info = @lstat($path);
        if ($info === false || ($info['mode'] & 0170077) !== 0040000 || $info['uid'] !== posix_geteuid()) {
            throw new RuntimeException('Edition data requires a private instance and store directory.');
        }
    }

    private static function privateFile(array $info): bool
    {
        return ($info['mode'] & 0170077) === 0100000
            && $info['uid'] === posix_geteuid() && $info['nlink'] === 1;
    }

    private static function matchesPrivateFile(string $path, $stream): bool
    {
        clearstatcache(true, $path);
        $info = @lstat($path);
        $opened = fstat($stream);
        return $info !== false && $opened !== false && self::privateFile($info) && self::privateFile($opened)
            && $opened['dev'] === $info['dev'] && $opened['ino'] === $info['ino'];
    }

    private static function openPrivateFile(string $path, bool $create = false)
    {
        clearstatcache(true, $path);
        $info = @lstat($path);
        if ($info === false ? !$create : !self::privateFile($info)) {
            return null;
        }
        $mask = umask(0077);
        try {
            $stream = @fopen($path, $create ? 'cb' : 'rb');
        } finally {
            umask($mask);
        }
        if ($stream === false) {
            return null;
        }
        if (!self::matchesPrivateFile($path, $stream)) {
            fclose($stream);
            return null;
        }
        return $stream;
    }

    private static function publish(string $path, string $bytes): void
    {
        $pending = $path . '.pending';
        // The slot lock excludes any other owner of this staging name.
        clearstatcache(true, $pending);
        if (@lstat($pending) !== false && !@unlink($pending)) {
            return;
        }
        $mask = umask(0077);
        try {
            $stream = @fopen($pending, 'xb');
        } finally {
            umask($mask);
        }
        if ($stream === false) {
            return;
        }
        try {
            try {
                $complete = @fwrite($stream, $bytes) === strlen($bytes) && @fflush($stream);
            } finally {
                $closed = @fclose($stream);
            }
            if ($complete && $closed) {
                @rename($pending, $path);
            }
        } finally {
            @unlink($pending);
        }
    }
}

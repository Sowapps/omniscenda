<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DateTimeImmutable;
use FilesystemIterator;
use InvalidArgumentException;
use JsonException;
use RecursiveDirectoryIterator;
use RecursiveIteratorIterator;
use RuntimeException;
use UnexpectedValueException;

final class PageEdition
{
    private const VERSION = 1;
    private const JSON = JSON_THROW_ON_ERROR | JSON_PRESERVE_ZERO_FRACTION;

    /**
     * The builder uses the supplied state for one locale and use and returns
     * an array of public JSON data. Store and PageEdition calls must stay
     * outside the builder.
     */
    public static function read(string $home, string $lang, bool $export, callable $build): array
    {
        if (!preg_match('/^(fr|en)(-(?:[a-z]{2}|[0-9]{3}))?$/D', $lang)) {
            throw new InvalidArgumentException('Unsupported edition language.');
        }

        clearstatcache(true);
        $data = $home . '/data';
        self::requirePrivate($home, true);
        self::requirePrivate($data, true);
        $directory = $home . '/.page-editions';
        if (!is_dir($directory)) {
            @mkdir($directory, 0700);
        }
        clearstatcache(true, $directory);
        self::requirePrivate($directory, true);

        // One regional slot per family and purpose. The fingerprint still binds the exact tag.
        $slot = $directory . '/' . substr($lang, 0, 2) . (strlen($lang) > 2 ? '-regional' : '')
            . ($export ? '-export' : '-read');
        $path = $slot . '.json';
        $inventories = BundledKnowledge::inventories();
        $applied = Application::catalogue($home);
        if (!isset($applied['bundle'])) {
            $applied['bundle'] = BundledKnowledge::read();
        }
        $deliver = static function (array $result) use ($inventories, $applied): array {
            BundledKnowledge::requireUnchanged($inventories, $applied['bundle']);
            return $result;
        };
        $projection = hash('sha256', json_encode($applied, self::JSON));
        $fingerprint = static fn(): string => hash('sha256', self::fingerprint($data, $lang) . $projection);
        // Use the current verified bundle for bytes, never a cached rendition.
        $issued = PageComposition::issuedFiles($applied['bundle'], substr($lang, 0, 2));
        $lookup = static function () use ($data, $path, $fingerprint, $export, $issued, $deliver): ?array {
            // Store locks the data directory itself for publication and recovery.
            $lock = @fopen($data, 'rb');
            if ($lock === false) {
                throw new RuntimeException('Cannot open the store directory for edition lookup.');
            }
            try {
                if (!flock($lock, LOCK_SH)) {
                    throw new RuntimeException('Cannot lock the store for edition lookup.');
                }
                $result = self::cached($path, $fingerprint(), $export);
                foreach ($result['assets'] ?? [] as $url => $file) {
                    if (str_starts_with((string) $url, '/media/composition/')) {
                        $current = $issued[$url] ?? null;
                        if ($current === null || array_diff_key($current, ['bytes'=>true]) !== $file) {
                            return null;
                        }
                        $result['assets'][$url] = $current;
                    }
                }
                return $result === null ? null : $deliver($result);
            } finally {
                fclose($lock);
            }
        };

        $result = $lookup();
        if ($result !== null) {
            return $result;
        }

        // Per-slot single flight. Readers can use a complete atomic publication
        // while other slots are being rebuilt.
        $lock = self::openSlot($slot . '.lock');
        try {
            if (!flock($lock, LOCK_EX)) {
                throw new RuntimeException('Cannot lock the edition cache slot.');
            }
            $result = $lookup();
            if ($result !== null) {
                return $result;
            }

            $built = (new Store($data))->transaction(static function (array $state) use ($fingerprint, $lang, $export, $build, $applied, $issued): array {
                $state = Application::merge($state, $applied);
                $input = $fingerprint();
                for ($attempt = 0; $attempt < 3; ++$attempt) {
                    $now = microtime(true);
                    $from = PHP_INT_MIN;
                    $until = null;
                    $view = $state;
                    self::limitRights($view, $now, $from, $until);
                    if (class_exists(PageMedia::class)) {
                        $assets = PageMedia::assets(substr($lang, 0, 2));
                        self::limitRights($assets, $now, $from, $until);
                    }

                    $edition = hash('sha256', json_encode([$input, $from, $until], self::JSON));
                    $result = $build($view, $edition, $applied['bundle'] ?? null);
                    if (!is_array($result)) {
                        throw new UnexpectedValueException('The edition builder must return an array.');
                    }
                    // Only public, bundle-bound placements may cache their metadata.
                    $live = PageComposition::present($view['catalog'] ?? []);
                    $uncached = $result;
                    foreach ($result['assets'] ?? [] as $url => $file) {
                        if (str_starts_with((string) $url, '/media/composition/')) {
                            if (!isset($issued[$url]) || $issued[$url] !== $file) {
                                $live = true;
                                break;
                            }
                            unset($result['assets'][$url]['bytes']);
                        }
                    }
                    if (!$live) {
                        $record = json_encode(compact('input', 'export', 'from', 'until', 'result'), self::JSON);
                        if (json_decode($record, true, 512, JSON_THROW_ON_ERROR)['result'] !== $result) {
                            throw new UnexpectedValueException('The edition builder must return JSON-compatible arrays and scalars.');
                        }
                    }
                    if ($input !== $fingerprint()) {
                        throw new RuntimeException('Edition dependencies changed during projection.');
                    }
                    if (self::inWindow(microtime(true), $from, $until)) {
                        return $live ? ['live' => $uncached] : ['record' => $record];
                    }
                }
                throw new RuntimeException('Rights changed repeatedly during edition projection.');
            });

            if (isset($built['live'])) {
                return $deliver($built['live']);
            }
            $record = $built['record'];
            self::publish($path, hash('sha256', $record) . "\n" . $record);
            return $lookup() ?? throw new RuntimeException('Edition changed before delivery. Retry the request.');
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
        if (array_key_exists('expires_at', $row)) {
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

    private static function cached(string $path, string $input, bool $export): ?array
    {
        clearstatcache(true, $path);
        if (is_link($path) || !is_file($path)) {
            return null;
        }
        self::requirePrivate($path, false);
        $bytes = @file_get_contents($path);
        if ($bytes === false || ($bytes[64] ?? '') !== "\n") {
            return null;
        }
        $sealed = substr($bytes, 65);
        if (!hash_equals(hash('sha256', $sealed), substr($bytes, 0, 64))) {
            return null;
        }
        try {
            $record = json_decode($sealed, true, 512, JSON_THROW_ON_ERROR);
            $from = $record['from'] ?? null;
            $until = $record['until'] ?? null;
            if (($record['input'] ?? null) !== $input || ($record['export'] ?? null) !== $export
                || !(is_int($from) || is_float($from))
                || !array_key_exists('until', $record) || !($until === null || is_int($until) || is_float($until))
                || !is_array($record['result'] ?? null)) {
                return null;
            }
            return self::inWindow(microtime(true), $from, $until) ? $record['result'] : null;
        } catch (JsonException) {
            return null;
        }
    }

    private static function requirePrivate(string $path, bool $directory): void
    {
        if (is_link($path) || ($directory ? !is_dir($path) : !is_file($path))
            || fileowner($path) !== posix_geteuid() || (fileperms($path) & 0077) !== 0) {
            throw new RuntimeException('Private edition cache unavailable.');
        }
    }

    private static function openSlot(string $path)
    {
        clearstatcache(true, $path);
        if (file_exists($path) || is_link($path)) {
            self::requirePrivate($path, false);
        }
        $mask = umask(0077);
        try {
            $lock = @fopen($path, 'cb');
        } finally {
            umask($mask);
        }
        if ($lock === false) {
            throw new RuntimeException('Cannot open the edition cache lock.');
        }
        return $lock;
    }

    private static function publish(string $path, string $bytes): void
    {
        $pending = $path . '.pending';
        // The slot lock excludes any other owner of this staging name.
        if ((file_exists($pending) || is_link($pending)) && !@unlink($pending)) {
            throw new RuntimeException('Cannot clear interrupted edition cache staging.');
        }
        $mask = umask(0077);
        try {
            $stream = @fopen($pending, 'xb');
        } finally {
            umask($mask);
        }
        if ($stream === false) {
            throw new RuntimeException('Cannot stage the edition cache.');
        }
        try {
            try {
                if (fwrite($stream, $bytes) !== strlen($bytes) || !fflush($stream)) {
                    throw new RuntimeException('Cannot write the edition cache.');
                }
            } finally {
                fclose($stream);
            }
            if (!@rename($pending, $path)) {
                throw new RuntimeException('Cannot publish the edition cache.');
            }
        } finally {
            if (is_file($pending)) {
                @unlink($pending);
            }
        }
    }
}

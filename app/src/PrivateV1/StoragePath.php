<?php

declare(strict_types=1);

namespace App\PrivateV1;

use InvalidArgumentException;

final class StoragePath
{
    public static function check(string $value, bool $relative = false): string
    {
        if ($relative && $value !== '' && !str_starts_with($value, '/')) {
            $cwd = getcwd();
            if ($cwd === false || str_contains($value, '://')) {
                throw new InvalidArgumentException('Use a local filesystem path.');
            }
            $value = $cwd . '/' . $value;
        }
        $parts = array_values(array_filter(explode('/', $value), static fn(string $part): bool => $part !== '' && $part !== '.'));
        if (!str_starts_with($value, '/') || str_contains($value, "\0") || in_array('..', $parts, true)) {
            throw new InvalidArgumentException('Use an absolute storage path without parent traversal.');
        }
        $path = '/' . implode('/', $parts);
        $local = rtrim(dirname(dirname(__DIR__, 2)), '/') . '/local';
        if (self::contains($local, $path)) {
            throw new InvalidArgumentException('The operator workspace is reserved. Use separate application storage.');
        }

        clearstatcache(true);
        $current = '';
        foreach ($parts as $part) {
            $current .= '/' . $part;
            $info = @lstat($current);
            if ($info === false) {
                break;
            }
            if (($info['mode'] & 0170000) === 0120000) {
                throw new InvalidArgumentException('Use a storage path without symbolic links.');
            }
        }
        return $path;
    }

    private static function contains(string $parent, string $path): bool
    {
        return $path === $parent || str_starts_with($path, rtrim($parent, '/') . '/');
    }

    public static function instance(string|false $value, bool $new = false): string
    {
        if ($value === false || $value === '') {
            throw new InvalidArgumentException('Set OS_PRIVATE_HOME to an explicit instance path.');
        }
        $home = self::check($value);
        $app = dirname(__DIR__, 2);
        if (self::contains($home, rtrim(dirname($app), '/') . '/local')
            || self::contains($app . '/public', $home) || self::contains($app . '/web', $home)
            || self::contains($app . '/var/cache', $home)) {
            throw new InvalidArgumentException('Choose a private instance outside reserved directories.');
        }
        if (!$new && !is_dir($home)) {
            throw new InvalidArgumentException('The private instance directory must already exist.');
        }
        return $home;
    }

    public static function editionCache(string $home): ?string
    {
        $app = dirname(__DIR__, 2);
        $root = $app . '/var/cache';
        $directory = $root . '/page-editions-' . hash('sha256', $home);
        $uid = posix_geteuid();
        // The installer may own a shared parent. The concrete instance cache belongs to the reader.
        $owners = [0, $uid, @fileowner($app)];
        try {
            foreach ([dirname($root), $root, $directory] as $path) {
                self::check($path);
                if (@lstat($path) === false) {
                    @mkdir($path, 0700);
                }
                self::check($path);
                $info = @lstat($path);
                if ($info === false || ($info['mode'] & 0170022) !== 0040000
                    || !in_array($info['uid'], $owners, true)) {
                    return null;
                }
            }
        } catch (InvalidArgumentException) {
            return null;
        }
        if ($info['uid'] !== $uid || ($info['mode'] & 0077) !== 0 || !is_writable($directory)) {
            return null;
        }
        return $directory;
    }
}

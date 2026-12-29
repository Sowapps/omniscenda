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

    /**
     * The instance that the site of a working copy serves, when the private file `var/site.json` of this account names one inside `var`. Its knowledge
     * folder is then the one of the copy. A release image never holds that file, so its instance always comes from the environment.
     *
     * Null without that file. Empty when the file is there but names nothing usable: the site then closes instead of showing another instance.
     */
    public static function working(): ?string
    {
        $var = dirname(__DIR__, 2) . '/var';
        clearstatcache(true);
        $folder = @lstat($var);
        if ($folder === false || !is_dir($var)) {
            return null;
        }
        $info = @lstat($var . '/site.json');
        if ($info === false) {
            // Behind a folder that this account cannot open, nobody knows whether the file is there.
            return is_executable($var) ? null : '';
        }
        // Whoever enters this folder could change what stands below it, so it is as private as the file.
        if (($folder['mode'] & 0170777) !== 0040700 || $folder['uid'] !== posix_geteuid() || is_link($var . '/knowledge') || is_link($var . '/knowledge/editions')) {
            return '';
        }
        $setting = $info['uid'] === posix_geteuid() && ($info['mode'] & 0170077) === 0100000 && $info['nlink'] === 1 ? (string)@file_get_contents($var . '/site.json') : '';
        $setting = substr_count($setting, '"instance"') === 1 ? json_decode($setting, true, 4) : null;  // Two names say nothing sure.
        $name = is_array($setting) ? $setting['instance'] ?? null : null;
        if (!is_string($name) || preg_match('~\A(?!cache/)[a-z0-9][a-z0-9-]*(?:/[a-z0-9][a-z0-9-]*)*\z~', $name) !== 1) {
            return '';
        }
        try {
            $home = self::check("$var/$name");
        } catch (InvalidArgumentException) {
            return '';
        }
        $info = @lstat($home);
        return $info !== false && ($info['mode'] & 0170777) === 0040700 && $info['uid'] === posix_geteuid() ? $home : '';
    }

    /**
     * Where the prepared pages of this copy of the application stand. Every instance of one account shares them: a file is named by all that it
     * was prepared from. The host can choose another place.
     */
    public static function editionCache(): ?string
    {
        $app = dirname(__DIR__, 2);
        $root = $app . '/var/cache';
        $directory = $root . '/prepared-pages';
        $uid = posix_geteuid();
        $chosen = getenv('OS_PAGE_CACHE') ?: '';
        if ($chosen !== '') {
            try {
                return self::owned(self::check($chosen), $uid);
            } catch (InvalidArgumentException) {
                return null;
            }
        }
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
                if ($info === false) {
                    // A read-only release cannot hold a cache. An existing unsafe path is refused below instead.
                    return self::temporaryCache('prepared-pages-' . substr(hash('sha256', $app), 0, 16), $uid);
                }
                if (($info['mode'] & 0170022) !== 0040000 || !in_array($info['uid'], $owners, true)) {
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

    /** Another account may share the temporary parent. Only a private directory of this account is used. */
    private static function temporaryCache(string $name, int $uid): ?string
    {
        $parent = self::check(sys_get_temp_dir());
        $info = @lstat($parent);
        // Without the sticky bit, anyone allowed to write there could replace the directory.
        if ($info === false || ($info['mode'] & 0170000) !== 0040000 || !in_array($info['uid'], [0, $uid], true)
            || (($info['mode'] & 0022) !== 0 && ($info['mode'] & 01000) === 0)) {
            return null;
        }
        return self::owned(self::check($parent . '/omniscenda-' . $name), $uid);
    }

    private static function owned(string $directory, int $uid): ?string
    {
        if (@lstat($directory) === false) {
            @mkdir($directory, 0700);
        }
        self::check($directory);
        $info = @lstat($directory);
        return $info !== false && ($info['mode'] & 0170077) === 0040000 && $info['uid'] === $uid
            && is_writable($directory) ? $directory : null;
    }
}

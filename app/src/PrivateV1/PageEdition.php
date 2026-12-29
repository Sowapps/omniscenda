<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DateTimeImmutable;
use FilesystemIterator;
use InvalidArgumentException;
use RecursiveDirectoryIterator;
use RecursiveIteratorIterator;
use RuntimeException;

final class PageEdition
{
    private const VERSION = 4;
    // It detects a damaged entry. The slot is already private to the account of the site, so a slower digest would add nothing.
    public const SEAL = 'xxh128';
    private const JSON = JSON_THROW_ON_ERROR | JSON_PRESERVE_ZERO_FRACTION;

    /** Tries of a preparation, when what it depends on changes meanwhile. */
    private const PREPARING = 3;
    /** A visit without any page waits for them longer than for an ordinary answer. */
    private const SECONDS = 180;
    /** Seconds before a preparation that failed beside the visits is tried again. */
    private const PAUSE = 30;
    /** Seconds after which pages that nobody opened are removed. */
    private const UNUSED = 3 * 86400;
    /** Files kept at most, the last used ones first. Each study of a new knowledge writes one of its own. */
    private const MOST = 12;
    /** Seconds between two notes of the use of a file. */
    private const USED = 60;
    /** How many times this process prepared pages. */
    public static int $prepared = 0;

    /**
     * The prepared pages of one language. A visit opens the parts it needs.
     *
     * When the received catalogue has only grown, a visit reads the former edition while the next one is prepared beside it. A knowledge that was
     * withdrawn, corrected or restricted waits for its own pages, like any change of the rights, the decisions, the private records or the code.
     */
    public static function shelf(string $home, string $lang, bool $export): PageShelf
    {
        if (!preg_match('/^(fr|en)(-(?:[a-z]{2}|[0-9]{3}))?$/D', $lang)) {
            throw new InvalidArgumentException('Unsupported edition language.');
        }
        $home = StoragePath::instance($home);
        [$found, $fresh] = self::kept($home, $lang, StoragePath::editionCache());
        if ($found !== null) {
            if (!$fresh) {
                self::prepareBeside($home, $lang, $found->path);
            }
            return $found->for($export);
        }
        return self::prepare($home, $lang)->for($export);
    }

    /** Prepare the pages of one language now, unless they are ready. One preparation at a time: the others wait for it. */
    public static function prepare(string $home, string $lang): PageShelf
    {
        $home = StoragePath::instance($home);
        $directory = StoragePath::editionCache();
        // One preparation of one language at a time, so that the next one takes what the first one made.
        $lock = $directory === null ? null : self::openPrivateFile($directory . '/' . substr($lang, 0, 2) . '.lock', create: true);
        try {
            if ($lock !== null && flock($lock, LOCK_EX)) {
                [$found, $fresh] = self::kept($home, $lang, $directory);
                if ($fresh) {
                    return $found;
                }
            }
            if (PHP_SAPI !== 'cli') {
                set_time_limit(self::SECONDS);
            }
            for ($attempt = 0; $attempt < self::PREPARING; ++$attempt) {
                $shelf = self::write($home, $lang, $lock === null ? null : $directory);
                if ($shelf !== null) {
                    return $shelf;
                }
            }
            throw new RuntimeException('What the pages depend on changed repeatedly during their preparation.');
        } finally {
            if ($lock !== null) {
                fclose($lock);
            }
        }
    }

    /** A file is named by all that its pages depend on, except the installed knowledges. */
    private static function slot(string $directory, string $lang, string $own): string
    {
        return $directory . '/' . $lang . '-' . substr($own, 0, 32) . '.shelf';
    }

    /** Everything that a prepared page depends on: first what closes it at once, then the installed catalogue. */
    private static function dependencies(string $home, string $lang): array
    {
        $data = StoragePath::check($home . '/data');
        self::requirePrivateDirectory($home);
        self::requirePrivateDirectory($data);
        $inventories = BundledKnowledge::inventories();
        [$seal, $illustrated] = BundledKnowledge::proved();
        $decisions = Application::decisions($home);
        return [
            'own'=>static fn(): string => hash('sha256', self::made($lang, $illustrated) . "\0" . self::record($data) . "\0" . $decisions),
            'code'=>self::made($lang, $illustrated),
            'catalogue'=>hash('sha256', $seal . "\0" . InstalledCatalogue::path() . "\0" . InstalledCatalogue::seal()),
            'verify'=>static function () use ($inventories, $illustrated): void {
                BundledKnowledge::requireUnchanged($inventories, $illustrated);
            },
            'data'=>$data, 'applied'=>$decisions === '' ? [] : json_decode($decisions, true, 64, JSON_THROW_ON_ERROR),
        ];
    }

    /** @return array{?PageShelf, bool} The kept pages that this visit may read, and whether they are those of the present catalogue. */
    private static function kept(string $home, string $lang, ?string $directory): array
    {
        InstalledCatalogue::follow(null);
        $needs = self::dependencies($home, $lang);
        // The store is locked by its writers only for the time of a write.
        $lock = @fopen($needs['data'], 'rb');
        if ($lock === false || !flock($lock, LOCK_SH)) {
            throw new RuntimeException('Cannot lock the store for edition lookup.');
        }
        try {
            $own = $needs['own']();
        } finally {
            fclose($lock);
        }
        $needs['verify']();
        $path = $directory === null ? null : self::slot($directory, $lang, $own);
        $stream = $path === null ? null : self::openPrivateFile($path);
        $shelf = $stream === null ? null : PageShelf::open($stream, false);
        if ($shelf === null) {
            return [null, false];
        }
        $shelf->applied = $needs['applied'];
        $shelf->path = $path;
        if (time() - (int)@filemtime($path) > self::USED) {
            @touch($path);
        }
        $from = $shelf->meta('from');
        $until = $shelf->meta('until');
        if ($shelf->meta('own') !== $own || $shelf->meta('lang') !== $lang || !is_int($from) && !is_float($from) || !self::inWindow(microtime(true), $from, $until)) {
            return [null, false];
        }
        if ($shelf->meta('catalogue') === $needs['catalogue']) {
            return [$shelf, true];
        }
        $folder = (string)$shelf->meta('folder');
        // A release is replaced in its place, with its code. Only a received edition stays as it was, for a while. One of another folder belongs to another instance.
        if ($folder === InstalledCatalogue::release() || dirname($folder) !== dirname(InstalledCatalogue::path()) || !is_file($folder . '/knowledges.sha256')
            || !BundledKnowledge::grown($folder)) {
            return [null, false];
        }
        InstalledCatalogue::follow($folder);
        return [$shelf, false];
    }

    /** Null when something changed meanwhile. The former pages stay in place until the new ones are complete. */
    private static function write(string $home, string $lang, ?string $directory): ?PageShelf
    {
        InstalledCatalogue::follow(null);
        ++self::$prepared;
        $needs = self::dependencies($home, $lang);
        // The state is read once. Writers never wait for a preparation.
        [$state, $own] = (new Store($needs['data']))->transaction(static fn(array $state): array => [$state, $needs['own']()]);
        $pending = $directory === null ? null : $directory . '/' . substr($lang, 0, 2) . '.pending';
        $stream = false;
        if ($pending !== null) {
            clearstatcache(true, $pending);
            if (@lstat($pending) === false || @unlink($pending)) {
                $mask = umask(0077);
                $stream = @fopen($pending, 'x+b');
                umask($mask);
            }
        }
        if ($stream === false) {
            $pending = null;
            $stream = tmpfile() ?: throw new RuntimeException('Cannot prepare the pages.');
        }
        try {
            $from = PHP_INT_MIN;
            $until = null;
            $now = microtime(true);
            $rights = static function (array &$view) use ($now, $lang, &$from, &$until): void {
                self::limitRights($view, $now, $from, $until);
            };
            $assets = PageMedia::assets(substr($lang, 0, 2));
            $rights($assets);
            $writer = new PageShelfWriter($stream);
            $ground = self::ground($lang, $state, $needs['applied'], $needs['code']);
            $former = $directory === null ? null : self::former($directory, $lang, $ground, $now);
            if ($former !== null) {
                // A page taken again brings the moment when its rights end.
                $from = max($from, $former->meta('from'));
                $until = min($until ?? INF, $former->meta('until') ?? INF);
                $until = $until === INF ? null : $until;
            }
            $edition = (new PagePreparation($lang, $former))->write($writer, $state, $needs['applied'], $rights);
            $writer->finish(['lang'=>$lang, 'own'=>$own, 'ground'=>$ground, 'catalogue'=>$needs['catalogue'], 'folder'=>InstalledCatalogue::path(),
                'from'=>$from, 'until'=>$until, 'edition'=>$edition]);
            $needs['verify']();
            if ($needs['own']() !== $own || !self::inWindow(microtime(true), $from, $until)) {
                return null;
            }
            // A reviewed composition holds private files. Its pages are prepared again at each visit and never kept.
            if ($pending !== null && !PageComposition::present(($state['catalog'] ?? []) + ($needs['applied']['catalog'] ?? []))
                && @rename($pending, self::slot($directory, $lang, $own))) {
                $pending = null;
                self::tidy($directory, self::slot($directory, $lang, $own));
            }
            $shelf = PageShelf::open($stream, false) ?? throw new RuntimeException('Cannot read the prepared pages.');
            $shelf->applied = $needs['applied'];
            return $shelf;
        } finally {
            if ($pending !== null) {
                @unlink($pending);
            }
        }
    }

    /**
     * What this site adds to every page: the code, its holds and its corrections. The subjects of this site are left out: the pages of their
     * neighbours name them one by one.
     */
    private static function ground(string $lang, array $state, array $applied, string $code): string
    {
        return hash('sha256', $code . "\0" . serialize([$lang, array_diff_key($state, array_flip(['version', 'catalog', 'catalogVersions', 'pageRegistry', 'legacyPaths'])),
            array_diff_key($applied, array_flip(['catalog', 'catalogVersions', 'history', 'localArticleIds', 'reservedPaths'])),
            // An event that only tells an edition of a subject of this site changes no other page. Any other one can hold a source.
            array_values(array_filter($applied['history'] ?? [], static fn(array $event): bool => !in_array($event['op'] ?? null, ['publish', 'correct'], true) || isset($event['sourceReplacement'])))]));
    }

    /** The prepared pages whose unchanged subjects also hold under these decisions, before anyone sees them. */
    public static function under(array $state, array $applied): ?PageShelf
    {
        $directory = StoragePath::editionCache();
        return $directory === null ? null : self::former($directory, 'fr', self::ground('fr', $state, $applied, self::made('fr', BundledKnowledge::proved()[1])), microtime(true));
    }

    /** The code and the public illustrations. */
    private static function made(string $lang, array $illustrated): string
    {
        $issued = PageComposition::issuedFiles($illustrated, substr($lang, 0, 2));
        return self::code($lang) . "\0" . json_encode(array_map(static fn(array $file): array => array_diff_key($file, ['bytes'=>true]), $issued), self::JSON);
    }

    /** The last pages prepared on the same ground, whatever the instance. Those whose subject and neighbours did not change serve again. */
    private static function former(string $directory, string $lang, string $ground, float $now): ?PageShelf
    {
        $paths = glob($directory . '/' . $lang . '-*.shelf') ?: [];
        usort($paths, static fn(string $a, string $b): int => (int)@filemtime($b) <=> (int)@filemtime($a));
        foreach ($paths as $path) {
            $stream = self::openPrivateFile($path);
            $shelf = $stream === null ? null : PageShelf::open($stream, false);
            if ($shelf?->meta('ground') === $ground && self::inWindow($now, $shelf->meta('from'), $shelf->meta('until'))) {
                $shelf->path = $path;
                return $shelf;
            }
        }
        return null;
    }

    /** Remove the pages that nobody opened for some days, those above the number that is kept, and those of the former versions of this code. */
    private static function tidy(string $directory, string $new): void
    {
        $old = time() - self::UNUSED;
        $shelves = array_diff(glob($directory . '/*.shelf') ?: [], [$new]);
        usort($shelves, static fn(string $a, string $b): int => (int)@filemtime($b) <=> (int)@filemtime($a));
        array_map(static fn(string $path): bool => @unlink($path), array_slice($shelves, self::MOST - 1));
        foreach (glob($directory . '/*.{shelf,tried}', GLOB_BRACE) ?: [] as $path) {
            if ($path !== $new && (int)@filemtime($path) < $old) {
                @unlink($path);
            }
        }
        foreach (glob(dirname($directory) . '/{omniscenda-,}page-editions-*', GLOB_BRACE) ?: [] as $folder) {
            $files = glob($folder . '/{fr,en}*.{cache,lock,pending}', GLOB_BRACE) ?: [];
            if (!is_link($folder) && max([0, ...array_map(static fn(string $file): int => (int)@filemtime($file), $files)]) < time() - 86400) {
                array_map(static fn(string $file): bool => @unlink($file), $files);
                @rmdir($folder);
            }
        }
    }

    /** Start one preparation in its own process, with its own memory. The visit does not wait for it. */
    private static function prepareBeside(string $home, string $lang, string $path): void
    {
        $lock = self::openPrivateFile(dirname($path) . '/' . substr($lang, 0, 2) . '.lock', create: true);
        if ($lock === null) {
            return;
        }
        $free = flock($lock, LOCK_EX | LOCK_NB);
        fclose($lock);
        $tried = substr($path, 0, -strlen('.shelf')) . '.tried';
        clearstatcache(true, $tried);
        if (!$free || time() - (int)@filemtime($tried) < self::PAUSE) {
            return;  // Another process prepares them already, or the last one failed a moment ago.
        }
        @touch($tried);
        $env = ['PATH'=>getenv('PATH') ?: '/usr/bin:/bin', 'OS_PRIVATE_HOME'=>$home];
        $chosen = StoragePath::working() !== null;
        foreach (['OS_KNOWLEDGE_HOME', 'OS_KNOWLEDGE_ORIGIN', 'OS_PAGE_CACHE', 'TMPDIR', 'PHP_INI_SCAN_DIR'] as $name) {
            // Where the copy names its own instance, the knowledges are those that its entry chose. Everything else stays as the host gives it.
            $value = $chosen && str_starts_with($name, 'OS_KNOWLEDGE_') ? getenv($name, true) : false;
            $value = $value === false ? getenv($name) : $value;
            if ($value !== false) {
                $env[$name] = $value;
            }
        }
        $app = dirname(__DIR__, 2);
        $null = ['file', '/dev/null', 'r'];
        $process = @proc_open(['/bin/sh', '-c', 'nice -n 10 php "$0" "$1" </dev/null >/dev/null 2>&1 &', "$app/bin/prepare-pages.php", $lang],
            [$null, ['file', '/dev/null', 'a'], ['file', '/dev/null', 'a']], $pipes, $app, $env);
        if (is_resource($process)) {
            proc_close($process);  // The shell ends at once and leaves the preparation behind it.
        }
    }

    /** The private records, as they stand on the disk. */
    private static function record(string $data): string
    {
        clearstatcache(true);
        $state = $data . '/state.json';
        if (is_link($state)) {
            throw new RuntimeException('The store state file must be a regular file.');
        }
        return file_exists($state) ? self::digestFile($state) : '';
    }

    private static function code(string $lang): string
    {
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

        return hash('sha256', json_encode([self::VERSION, $lang, $files], self::JSON));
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
}

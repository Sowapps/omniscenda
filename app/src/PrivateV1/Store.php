<?php

declare(strict_types=1);

namespace App\PrivateV1;

use Closure;
use InvalidArgumentException;
use RuntimeException;
use UnexpectedValueException;

/**
 * JSON state in a pre-created private directory on a local Linux filesystem.
 * Keep the directory in place while clients use it. Callbacks run under the
 * exclusive lock and must not invoke another Store operation on that directory.
 */
final class Store
{
    private const SCHEMA_VERSION = 1;
    private const STATE_FILE = 'state.json';
    private const PENDING_FILE = '.state.json.pending';
    private const JSON_FLAGS = JSON_THROW_ON_ERROR | JSON_PRESERVE_ZERO_FRACTION;
    private const JSON_DEPTH = 512;

    private readonly string $directory;

    public function __construct(string $directory)
    {
        $path = $directory === '' ? false : realpath($directory);
        if ($path === false || !is_dir($path)) {
            throw new InvalidArgumentException('The store directory must already exist.');
        }

        $this->directory = $path;
    }

    public function transaction(callable $operation): array
    {
        return $this->locked(LOCK_EX, function ($directoryHandle) use ($operation): array {
            $current = $this->readCurrent();
            $state = $current === null ? [] : self::decode($current);
            $before = json_encode($state, self::JSON_FLAGS);
            $result = $operation($state);
            if (!is_array($result)) {
                throw new UnexpectedValueException('The transaction must return an array.');
            }
            if (!is_array($state)) {
                throw new UnexpectedValueException('The store state must be an array.');
            }

            self::validateValues($state);
            $after = json_encode($state, self::JSON_FLAGS);
            if ($before !== $after) {
                $this->writeCurrent(self::encode($after), $directoryHandle, $current === null);
            } elseif ($current !== null && !@fsync($directoryHandle)) {
                // A retry can see a published state even if the previous writer died before syncing its name.
                throw new RuntimeException('Cannot confirm durability of the current state.');
            }

            return $result;
        });
    }

    public function backup(string $file): void
    {
        [$directory, $target] = self::backupTarget($file);
        if ($directory === $this->directory && in_array(basename($target), [self::STATE_FILE, self::PENDING_FILE], true)) {
            throw new InvalidArgumentException('The backup path is reserved by the store.');
        }

        $this->locked(LOCK_SH, function () use ($directory, $target): void {
            $bytes = $this->readCurrent() ?? self::encode('[]');
            self::decode($bytes);

            $directoryHandle = self::openDirectory($directory);
            try {
                $pending = $directory . '/.v1-backup-' . bin2hex(random_bytes(16)) . '.pending';
                self::publish($bytes, $pending, $target, $directoryHandle, true);
            } finally {
                fclose($directoryHandle);
            }
        });
    }

    public function restore(string $file, ?Closure $prepare = null): void
    {
        $this->locked(LOCK_EX, function ($directoryHandle) use ($file, $prepare): void {
            $entries = @scandir($this->directory, SCANDIR_SORT_NONE);
            if ($entries === false) {
                throw new RuntimeException('Cannot list the store directory.');
            }
            // A killed writer can leave its staging file before any state is published.
            if (array_diff($entries, ['.', '..', self::PENDING_FILE]) !== []) {
                throw new RuntimeException('Restore requires an empty store directory.');
            }

            [, $source] = self::backupTarget($file);
            if ($source === $this->directory . '/' . self::PENDING_FILE) {
                throw new InvalidArgumentException('Cannot restore from the store staging file.');
            }
            $bytes = self::readFile($source);
            $state = self::decode($bytes);
            if ($prepare !== null) {
                $state = $prepare($state);
                self::validateValues($state);
                $bytes = self::encode(json_encode($state, self::JSON_FLAGS));
            }
            $this->writeCurrent($bytes, $directoryHandle, true);
        });
    }

    private function locked(int $mode, Closure $operation): mixed
    {
        $handle = self::openDirectory($this->directory);
        try {
            if (!@flock($handle, $mode)) {
                throw new RuntimeException('Cannot lock the store directory.');
            }

            return $operation($handle);
        } finally {
            fclose($handle);
        }
    }

    private static function openDirectory(string $path)
    {
        $handle = @fopen($path, 'rb');
        if ($handle === false) {
            throw new RuntimeException('Cannot open a directory for store I/O.');
        }

        return $handle;
    }

    private function readCurrent(): ?string
    {
        $file = $this->directory . '/' . self::STATE_FILE;
        clearstatcache(true, $file);
        if (!file_exists($file) && !is_link($file)) {
            return null;
        }
        if (is_link($file)) {
            throw new RuntimeException('The store state file must be a regular file.');
        }

        return self::readFile($file);
    }

    private static function readFile(string $file): string
    {
        clearstatcache(true, $file);
        if (!is_file($file) || ($bytes = @file_get_contents($file)) === false) {
            throw new RuntimeException('Cannot read the store state or backup.');
        }

        return $bytes;
    }

    private static function backupTarget(string $file): array
    {
        $directory = realpath(dirname($file));
        $name = basename($file);
        if ($directory === false || !is_dir($directory) || str_ends_with($file, '/') || in_array($name, ['', '.', '..'], true)) {
            throw new InvalidArgumentException('A backup must name a file in an existing directory.');
        }

        return [$directory, $directory . '/' . $name];
    }

    private function writeCurrent(string $bytes, $directoryHandle, bool $createOnly): void
    {
        $pending = $this->directory . '/' . self::PENDING_FILE;
        clearstatcache(true, $pending);
        if ((is_file($pending) || is_link($pending)) && !@unlink($pending)) {
            throw new RuntimeException('Cannot remove an interrupted store write.');
        }
        self::publish(
            $bytes,
            $pending,
            $this->directory . '/' . self::STATE_FILE,
            $directoryHandle,
            $createOnly,
        );
    }

    private static function publish(string $bytes, string $pending, string $target, $directoryHandle, bool $createOnly): void
    {
        // Verify support for directory synchronization before publishing anything.
        if (!@fsync($directoryHandle)) {
            throw new RuntimeException('Cannot synchronize the destination directory.');
        }

        $previousMask = umask(0077);
        try {
            $stream = @fopen($pending, 'xb');
        } finally {
            umask($previousMask);
        }
        if ($stream === false) {
            throw new RuntimeException('Cannot stage the store write.');
        }

        $staged = true;
        try {
            try {
                $length = strlen($bytes);
                for ($offset = 0; $offset < $length; $offset += $written) {
                    $written = @fwrite($stream, substr($bytes, $offset));
                    if ($written === false || $written === 0) {
                        throw new RuntimeException('Cannot write the staged state.');
                    }
                }
                if (!@fflush($stream) || !@fsync($stream)) {
                    throw new RuntimeException('Cannot synchronize the staged state.');
                }
            } finally {
                fclose($stream);
            }

            // A hard link publishes a complete file and atomically refuses an existing target.
            if ($createOnly ? !@link($pending, $target) : !@rename($pending, $target)) {
                throw new RuntimeException('Cannot publish the state or backup at the destination.');
            }
            if ($createOnly && !@unlink($pending)) {
                // Try to make the published name durable even if staging cleanup fails.
                @fsync($directoryHandle);
                throw new RuntimeException('State published but staging cleanup failed. Check the destination before retrying.');
            }
            $staged = false;
            if (!@fsync($directoryHandle)) {
                throw new RuntimeException('State published but durability is uncertain. Check the destination before retrying.');
            }
        } finally {
            // On failure or an exception, remove any staging name this call still owns.
            if ($staged) {
                @unlink($pending);
            }
        }
    }

    private static function encode(string $payload): string
    {
        $version = self::SCHEMA_VERSION;

        return json_encode([
            'version' => $version,
            'payload' => $payload,
            'sha256' => hash('sha256', $version . "\n" . $payload),
        ], self::JSON_FLAGS);
    }

    private static function decode(string $bytes): array
    {
        $envelope = json_decode($bytes, true, self::JSON_DEPTH, JSON_THROW_ON_ERROR);
        if (!is_array($envelope) || count($envelope) !== 3 || ($envelope['version'] ?? null) !== self::SCHEMA_VERSION) {
            throw new UnexpectedValueException('Unsupported store schema.');
        }

        $payload = $envelope['payload'] ?? null;
        $checksum = $envelope['sha256'] ?? null;
        if (!is_string($payload) || !is_string($checksum)
            || !hash_equals(hash('sha256', self::SCHEMA_VERSION . "\n" . $payload), $checksum)) {
            throw new UnexpectedValueException('The store integrity check failed.');
        }

        $state = json_decode($payload, true, self::JSON_DEPTH, JSON_THROW_ON_ERROR);
        if (!is_array($state)) {
            throw new UnexpectedValueException('The store payload must contain an array.');
        }
        self::validateValues($state);

        return $state;
    }

    private static function validateValues(array $state, int $depth = 1): void
    {
        // The decoder requires a limit strictly greater than the nesting depth.
        if ($depth >= self::JSON_DEPTH) {
            throw new UnexpectedValueException('The store state exceeds the JSON depth limit.');
        }
        foreach ($state as $value) {
            if (is_array($value)) {
                self::validateValues($value, $depth + 1);
            } elseif ((!is_scalar($value) && $value !== null) || (is_float($value) && !is_finite($value))) {
                throw new UnexpectedValueException('Store values must be arrays or JSON scalars.');
            }
        }
    }
}

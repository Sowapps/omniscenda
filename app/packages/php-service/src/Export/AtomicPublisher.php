<?php

declare(strict_types=1);

namespace Omniscenda\Export;

use FFI;
use RuntimeException;
use Throwable;
use Omniscenda\Json\JsonCodec;
use Omniscenda\Json\JsonObject;

interface AtomicDirectoryRename
{
    /** Atomically move a directory on the same filesystem and fail if any destination exists. */
    public function moveNew(string $staging, string $destination): void;
}

final class LinuxDirectoryRename implements AtomicDirectoryRename
{
    public function moveNew(string $staging, string $destination): void
    {
        if (PHP_OS_FAMILY !== 'Linux' || !class_exists(FFI::class)) {
            throw new RuntimeException('Atomic directory publication is unavailable.');
        }
        try {
            if (PHP_SAPI === 'cli-server') {
                $status = $this->moveWithCli($staging, $destination);
            } else {
                $libc = FFI::cdef('int renameat2(int, const char *, int, const char *, unsigned int);', 'libc.so.6');
                $status = $libc->renameat2(-100, $staging, -100, $destination, 1); // AT_FDCWD, RENAME_NOREPLACE
            }
        } catch (Throwable $error) {
            throw new RuntimeException('Atomic directory publication is unavailable.', previous: $error);
        }
        if ($status !== 0) {
            throw new RuntimeException('Atomic directory publication failed.');
        }
    }

    private function moveWithCli(string $staging, string $destination): int
    {
        // The CLI can call the same primitive with ffi.enable=preload and the server's OS permissions.
        $code = <<<'PHP'
            if (PHP_SAPI !== 'cli') {
                exit(1);
            }
            require $argv[1];
            (new \Omniscenda\Export\LinuxDirectoryRename())->moveNew($argv[2], $argv[3]);
            PHP;
        $process = @proc_open(
            [PHP_BINARY, '-r', $code, '--', __FILE__, $staging, $destination],
            [1 => ['pipe', 'w'], 2 => ['redirect', 1]],
            $pipes,
        );
        if (!is_resource($process)) {
            throw new RuntimeException('Unable to start the CLI rename helper.');
        }
        stream_get_contents($pipes[1]);
        fclose($pipes[1]);
        return proc_close($process);
    }
}

/** @internal The service calls this after scope, evidence and release checks. */
final readonly class AtomicPublisher
{
    public function __construct(private JsonCodec $codec, private AtomicDirectoryRename $rename)
    {
    }

    /** @param array<JsonObject> $records @param array<string> $passages */
    public function publish(string $destination, array $metadata, array $records, array $passages): string
    {
        $parent = dirname($destination);
        $name = basename($destination);
        if (!str_starts_with($destination, '/') || str_ends_with($destination, '/') ||
            str_contains($destination, "\0") || in_array($name, ['.', '..', ''], true) ||
            str_starts_with($name, '.ukexport-') || !is_dir($parent) || is_link($parent)) {
            throw new RuntimeException('Invalid export destination.');
        }
        clearstatcache(true, $destination);
        if (@lstat($destination) !== false) {
            throw new RuntimeException('Export destination is occupied.');
        }

        $files = $rows = $lines = [];
        ksort($records, SORT_STRING);
        foreach ($records as $id => $record) {
            $id = (string) $id;
            $bytes = Wire::recordBytes($this->codec, $record);
            $rows[] = Wire::object(['id' => $id, 'revision' => $record->get('revision'), 'sha256' => hash('sha256', $bytes)]);
            if ($metadata['format'] === 'json') {
                $files[Wire::recordPath($id)] = $bytes;
            } else {
                $lines[] = $bytes;
            }
        }
        if ($metadata['format'] === 'jsonl') {
            $files[Wire::STREAM] = implode('', $lines);
        }
        foreach ($passages as $id => $bytes) {
            Wire::check(strlen($bytes) <= Wire::MAX_BYTES);
            $files[Wire::passagePath((string) $id)] = $bytes;
        }
        $inventory = array_map(static fn (string $bytes): JsonObject =>
            Wire::object(['bytes' => strlen($bytes), 'sha256' => hash('sha256', $bytes)]), $files);
        $manifest = $this->codec->encode(Wire::object($metadata + [
            'records' => $rows,
            'files' => Wire::object($inventory),
        ])) . "\n";
        Wire::check(strlen($manifest) <= Wire::MAX_MANIFEST_BYTES);
        $pin = hash('sha256', $manifest);
        $files[Wire::INDEX] = $manifest;

        $staging = $parent . '/.ukexport-' . bin2hex(random_bytes(16));
        if (!@mkdir($staging, 0700)) {
            throw new RuntimeException('Unable to stage export.');
        }
        try {
            foreach ($files as $path => $bytes) {
                $directory = dirname($staging . '/' . $path);
                if (!is_dir($directory) && !@mkdir($directory, 0700)) {
                    throw new RuntimeException('Unable to stage export.');
                }
                $this->write($staging . '/' . $path, $bytes);
            }
            (new PortablePackage($this->codec))->read($staging, $pin);
            $this->rename->moveNew($staging, $destination);
        } catch (Throwable $error) {
            foreach (array_keys($files) as $path) {
                @unlink($staging . '/' . $path);
            }
            @rmdir($staging . '/records');
            @rmdir($staging . '/evidence');
            @rmdir($staging);
            throw $error;
        }
        return $pin;
    }

    private function write(string $path, string $bytes): void
    {
        $file = @fopen($path, 'xb');
        if ($file === false) {
            throw new RuntimeException('Unable to stage export.');
        }
        try {
            if (@fwrite($file, $bytes) !== strlen($bytes) || !@fflush($file)) {
                throw new RuntimeException('Unable to stage export.');
            }
        } finally {
            fclose($file);
        }
    }
}

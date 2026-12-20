<?php
declare(strict_types=1);

namespace Omniscenda\Proposal;

final readonly class ReceiptKey
{
    public function __construct(public string $scope, public string $owner, public string $id) {}

    public function bytes(): string
    {
        return $this->scope . "\0" . $this->owner . "\0" . $this->id;
    }
}

final readonly class StoredProposal
{
    public function __construct(
        public string $tag, public Disposition $disposition, public string $recordedAt,
        public ?string $payload, public array $fragments,
    ) {}
}

interface ReceiptStore
{
    public function find(ReceiptKey $key, string $inputRoot): ?StoredProposal;

    /** Return the existing entry, or invoke the callback and atomically publish its result. */
    public function putIfAbsent(ReceiptKey $key, string $inputRoot, \Closure $create): StoredProposal;
}

/** One atomic file per proposal. All cooperating processes use the same persistent lock inode. */
final readonly class FileReceiptStore implements ReceiptStore
{
    private const MAX_RECORD_BYTES = 65536;

    public function __construct(private string $root) {}

    public function find(ReceiptKey $key, string $inputRoot): ?StoredProposal
    {
        return $this->locked($inputRoot, false, fn(): ?StoredProposal => $this->load($key));
    }

    public function putIfAbsent(ReceiptKey $key, string $inputRoot, \Closure $create): StoredProposal
    {
        return $this->locked($inputRoot, true, function () use ($key, $create): StoredProposal {
            $pending = $this->root . '/.pending';
            $this->removePending($pending);
            $result = $this->load($key);
            if ($result !== null) {
                return $result;
            }
            $result = $create();
            $this->publish($key, $result, $pending);
            return $result;
        });
    }

    private function locked(string $inputRoot, bool $write, \Closure $action): ?StoredProposal
    {
        clearstatcache(true);
        $info = @lstat($this->root);
        $input = realpath($inputRoot);
        if (!function_exists('posix_geteuid') || realpath($this->root) !== $this->root ||
            $info === false || ($info['mode'] & 0177777) !== 0040700 || $info['uid'] !== posix_geteuid() ||
            $input === false || $input === $this->root || str_starts_with($input, $this->root . '/') ||
            str_starts_with($this->root, rtrim($input, '/') . '/')) {
            throw new \RuntimeException('Unusable staging directory.');
        }
        $lockPath = $this->root . '/.lock';
        $lockInfo = $this->regularFile($lockPath);
        if ($lockInfo === null && !$write) {
            return null;
        }
        $lock = @fopen($lockPath, $write ? 'c+b' : 'rb');
        if ($lock === false) {
            throw new \RuntimeException('Unusable staging lock.');
        }
        try {
            $opened = fstat($lock);
            $current = $this->regularFile($lockPath);
            if ($opened === false || $current === null || $opened['dev'] !== $current['dev'] ||
                $opened['ino'] !== $current['ino'] || !@flock($lock, $write ? LOCK_EX : LOCK_SH)) {
                throw new \RuntimeException('Unable to lock staging.');
            }
            return $action();
        } finally {
            fclose($lock);
        }
    }

    private function regularFile(string $path): ?array
    {
        clearstatcache(true, $path);
        $info = @lstat($path);
        if ($info === false) {
            return null;
        }
        if (($info['mode'] & 0170000) !== 0100000 || ($info['mode'] & 0022) !== 0 ||
            $info['nlink'] !== 1 || $info['uid'] !== posix_geteuid()) {
            throw new \RuntimeException('Unusable staging file.');
        }
        return $info;
    }

    private function entryPath(ReceiptKey $key): string
    {
        return $this->root . '/' . hash('sha256', $key->bytes()) . '.json';
    }

    private function load(ReceiptKey $key): ?StoredProposal
    {
        $path = $this->entryPath($key);
        $info = $this->regularFile($path);
        if ($info === null) {
            return null;
        }
        if ($info['size'] < 1 || $info['size'] > self::MAX_RECORD_BYTES) {
            throw new \RuntimeException('Invalid staging entry size.');
        }
        $bytes = @file_get_contents($path, false, null, 0, self::MAX_RECORD_BYTES + 1);
        if ($bytes === false || strlen($bytes) !== $info['size']) {
            throw new \RuntimeException('Unable to read staging entry.');
        }
        $entry = json_decode($bytes, true, 12, JSON_THROW_ON_ERROR);
        $disposition = Disposition::tryFrom($entry['disposition'] ?? '');
        if (!is_array($entry) || ($entry['version'] ?? null) !== 1 ||
            ($entry['key'] ?? null) !== [$key->scope, $key->owner, $key->id] ||
            $disposition === null || !matches('[a-f0-9]{64}', $entry['tag'] ?? null) ||
            !matches('[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{6}Z', $entry['recorded_at'] ?? null)) {
            throw new \RuntimeException('Invalid staging entry.');
        }
        $payload = $entry['payload'] ?? null;
        $fragments = $entry['fragments'] ?? null;
        if (!is_array($fragments) || ($disposition->keepsPayload() ? !is_string($payload) : ($payload !== null || $fragments !== []))) {
            throw new \RuntimeException('Invalid staging payload.');
        }
        // A prior writer may have exited after rename but before syncing the directory.
        $this->syncDirectory();
        return new StoredProposal($entry['tag'], $disposition, $entry['recorded_at'], $payload, $fragments);
    }

    private function removePending(string $pending): void
    {
        if ($this->regularFile($pending) !== null && !@unlink($pending)) {
            throw new \RuntimeException('Unable to discard an interrupted staging write.');
        }
    }

    private function publish(ReceiptKey $key, StoredProposal $result, string $pending): void
    {
        $bytes = json_encode([
            'version' => 1,
            'key' => [$key->scope, $key->owner, $key->id],
            'tag' => $result->tag,
            'disposition' => $result->disposition->value,
            'recorded_at' => $result->recordedAt,
            'payload' => $result->payload,
            'fragments' => $result->fragments,
        ], JSON_THROW_ON_ERROR | JSON_UNESCAPED_SLASHES);
        if (strlen($bytes) > self::MAX_RECORD_BYTES) {
            throw new \RuntimeException('Staging entry exceeds the byte limit.');
        }
        $stream = @fopen($pending, 'x+b');
        if ($stream === false) {
            throw new \RuntimeException('Unable to prepare staging entry.');
        }
        try {
            try {
                if (!@chmod($pending, 0600) || @fwrite($stream, $bytes) !== strlen($bytes) ||
                    !@fflush($stream) || !@fsync($stream)) {
                    throw new \RuntimeException('Unable to sync staging entry.');
                }
            } finally {
                fclose($stream);
            }
            if (!@rename($pending, $this->entryPath($key))) {
                throw new \RuntimeException('Unable to publish staging entry.');
            }
            $this->syncDirectory();
        } finally {
            $this->removePending($pending);
        }
    }

    private function syncDirectory(): void
    {
        $directory = @fopen($this->root, 'rb');
        if ($directory === false) {
            throw new \RuntimeException('Unable to open staging directory.');
        }
        try {
            if (!@fsync($directory)) {
                throw new \RuntimeException('Unable to sync staging directory.');
            }
        } finally {
            fclose($directory);
        }
    }
}

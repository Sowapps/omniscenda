<?php
declare(strict_types=1);

namespace Omniscenda\Proposal;

final class InvalidArtifact extends \RuntimeException {}

final class ArtifactReader
{
    private const MAX_BYTES = 4096;

    /** Host keeps the input tree stable and read-only throughout assessment. */
    public static function read(string $root, Artifact $artifact): string
    {
        $segments = $artifact->path === null ? [] : explode('/', $artifact->path);
        if (!$segments || count($segments) > 4 || !matches('[a-f0-9]{64}', $artifact->sha256)) {
            throw new InvalidArtifact();
        }
        clearstatcache(true);
        if (realpath($root) !== $root || !is_dir($root)) {
            throw new InvalidArtifact();
        }

        $path = $root;
        foreach ($segments as $index => $segment) {
            if (!matches('[A-Za-z0-9][A-Za-z0-9_.-]{0,63}', $segment)) {
                throw new InvalidArtifact();
            }
            $path .= '/' . $segment;
            $info = @lstat($path);
            $last = $index === count($segments) - 1;
            if ($info === false || ($info['mode'] & 0170000) !== ($last ? 0100000 : 0040000)) {
                throw new InvalidArtifact();
            }
        }
        if ($info['nlink'] !== 1 || $info['size'] < 1 || $info['size'] > self::MAX_BYTES) {
            throw new InvalidArtifact();
        }

        $stream = @fopen($path, 'rb');
        if ($stream === false) {
            throw new InvalidArtifact();
        }
        try {
            $opened = fstat($stream);
            if ($opened === false || $opened['dev'] !== $info['dev'] || $opened['ino'] !== $info['ino'] ||
                ($opened['mode'] & 0170000) !== 0100000 || $opened['nlink'] !== 1 || $opened['size'] !== $info['size']) {
                throw new InvalidArtifact();
            }
            $bytes = @stream_get_contents($stream, self::MAX_BYTES + 1);
            if ($bytes === false || strlen($bytes) !== $info['size'] ||
                !hash_equals($artifact->sha256, hash('sha256', $bytes))) {
                throw new InvalidArtifact();
            }
            return $bytes;
        } finally {
            fclose($stream);
        }
    }
}

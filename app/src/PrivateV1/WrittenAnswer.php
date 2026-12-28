<?php

declare(strict_types=1);

namespace App\PrivateV1;

use RuntimeException;
use Symfony\Component\HttpFoundation\StreamedResponse;

/** A large answer, written whole on the disk before its first byte leaves. A fault is then an ordinary answer and never a cut file. */
final class WrittenAnswer
{
    /** @param iterable<string> $pieces One is held at a time. */
    public static function of(iterable $pieces, array $headers): StreamedResponse
    {
        $file = tmpfile() ?: throw new RuntimeException('Cannot prepare the answer.');
        foreach ($pieces as $piece) {
            if (fwrite($file, $piece) !== strlen($piece)) {
                throw new RuntimeException('Cannot write the answer.');
            }
        }
        return self::from($file, $headers);
    }

    /** @param resource $file */
    public static function from($file, array $headers): StreamedResponse
    {
        rewind($file);
        return new StreamedResponse(static function () use ($file): void {
            fpassthru($file);
            fclose($file);
        }, 200, $headers);
    }
}

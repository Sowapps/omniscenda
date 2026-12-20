<?php

declare(strict_types=1);

namespace App\PrivateV1;

/**
 * Builds the two authored examples from fixed profiles. PageMedia owns use authorization.
 * The memoized entries hold immutable bytes and their measurements, independent of rights.
 *
 * The diagram places the same citation marker in an article panel and a source panel.
 * Two short synthesized tones and a pause exercise the reading guide's audio transcript.
 */
final class PageMediaSource
{
    public const REVISION = 2;

    private const WIDTH = 480;
    private const HEIGHT = 200;
    private const SAMPLE_RATE = 16000;
    private const PALETTE = [
        [244, 249, 253], // Background
        [255, 255, 255], // Panels
        [21, 48, 70],    // Text and outlines
        [16, 97, 150],   // Markers and arrow
        [149, 169, 184], // Secondary lines
    ];

    private static ?array $diagram = null;
    private static ?array $tones = null;

    /** @return array{mime: string, size: int, sha256: string, bytes: string}|null */
    public static function render(string $assetId, int $revision, string $rendition): ?array
    {
        return match ([$assetId, $revision, $rendition]) {
            ['guide-citation', self::REVISION, 'responsive_image'] =>
                self::$diagram ??= self::measure('image/png', self::diagram()),
            ['guide-tones', self::REVISION, 'audio'] =>
                self::$tones ??= self::measure('audio/wav', self::tones()),
            default => null,
        };
    }

    private static function measure(string $mime, string $bytes): array
    {
        return ['mime' => $mime, 'size' => strlen($bytes), 'sha256' => hash('sha256', $bytes), 'bytes' => $bytes];
    }

    private static function diagram(): string
    {
        $rows = array_fill(0, self::HEIGHT, str_repeat('0', self::WIDTH));
        foreach ([24, 308] as $x) {
            self::rectangle($rows, $x, 26, 148, 148, 2);
            self::rectangle($rows, $x + 3, 29, 142, 142, 1);
            self::rectangle($rows, $x + 16, 45, 70, 7, 2);
            foreach ([70, 135, 150] as $y) {
                self::rectangle($rows, $x + 16, $y, 116, 5, 4);
            }
        }
        foreach ([130, 324] as $x) {
            self::rectangle($rows, $x, 90, 26, 27, 3);
            self::rectangle($rows, $x + 11, 96, 7, 3, 1);
            self::rectangle($rows, $x + 15, 96, 3, 14, 1);
        }
        self::rectangle($rows, 175, 101, 129, 5, 3);
        for ($offset = 0; $offset < 13; $offset++) {
            self::rectangle($rows, 290 + $offset, 90 + $offset, 3, 3, 3);
            self::rectangle($rows, 290 + $offset, 114 - $offset, 3, 3, 3);
        }

        $scanlines = '';
        foreach ($rows as $row) {
            $scanlines .= chr(0) . pack('H*', $row);
        }
        $palette = '';
        foreach (self::PALETTE as $rgb) {
            $palette .= pack('C3', ...$rgb);
        }
        // Indexed scanlines fit in one stored DEFLATE block. Fix its encoding across zlib versions.
        $length = strlen($scanlines);
        $zlib = pack('CC', 0x78, 0x01) . pack('Cvv', 1, $length, 0xffff ^ $length)
            . $scanlines . hash('adler32', $scanlines, true);

        return pack('C*', 137, 80, 78, 71, 13, 10, 26, 10)
            . self::pngChunk('IHDR', pack('NNCCCCC', self::WIDTH, self::HEIGHT, 4, 3, 0, 0, 0))
            . self::pngChunk('PLTE', $palette)
            . self::pngChunk('IDAT', $zlib)
            . self::pngChunk('IEND', '');
    }

    private static function rectangle(array &$rows, int $x, int $y, int $width, int $height, int $color): void
    {
        if ($x < 0 || $y < 0 || $width < 1 || $height < 1 || $x + $width > self::WIDTH
            || $y + $height > self::HEIGHT || !isset(self::PALETTE[$color])) {
            throw new \LogicException('Invalid diagram rectangle');
        }

        $fill = str_repeat((string) $color, $width);
        for ($line = $y; $line < $y + $height; $line++) {
            $rows[$line] = substr_replace($rows[$line], $fill, $x, $width);
        }
    }

    private static function pngChunk(string $type, string $data): string
    {
        return pack('N', strlen($data)) . $type . $data . pack('N', crc32($type . $data));
    }

    private static function tones(): string
    {
        // Integer triangle waves at 440 Hz and 660 Hz, with 20 ms ramps and 200 ms silence.
        $pcm = self::tone(440) . str_repeat(chr(0), 2 * intdiv(self::SAMPLE_RATE, 5)) . self::tone(660);
        $size = strlen($pcm);
        return 'RIFF' . pack('V', 36 + $size) . 'WAVEfmt ' . pack('VvvVVvv', 16, 1, 1,
            self::SAMPLE_RATE, 2 * self::SAMPLE_RATE, 2, 16) . 'data' . pack('V', $size) . $pcm;
    }

    private static function tone(int $frequency): string
    {
        if ($frequency < 1 || $frequency >= intdiv(self::SAMPLE_RATE, 2)) {
            throw new \LogicException('Invalid tone frequency');
        }

        $length = intdiv(self::SAMPLE_RATE, 4);
        $ramp = intdiv(self::SAMPLE_RATE, 50);
        $pcm = '';
        for ($i = 0; $i < $length; $i++) {
            $phase = ($i * $frequency) % self::SAMPLE_RATE;
            $triangle = self::SAMPLE_RATE - 2 * abs(2 * $phase - self::SAMPLE_RATE);
            $envelope = min($i, $length - 1 - $i, $ramp);
            $sample = intdiv(intdiv(4000 * $triangle, self::SAMPLE_RATE) * $envelope, $ramp);
            $pcm .= pack('v', $sample & 0xffff);
        }
        return $pcm;
    }
}

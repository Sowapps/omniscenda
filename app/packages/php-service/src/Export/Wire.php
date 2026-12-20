<?php

declare(strict_types=1);

namespace Omniscenda\Export;

use DateTimeImmutable;
use DateMalformedStringException;
use RuntimeException;
use Omniscenda\Json\JsonCodec;
use Omniscenda\Json\JsonNumber;
use Omniscenda\Json\JsonObject;

final class InvalidPackage extends RuntimeException
{
}

final class Wire
{
    public const PROFILE = 'uk-export/1';
    public const OMISSION = 'supplementary_material_omitted';
    public const MAX_TARGETS = 16;
    public const MAX_RECORDS = 64;
    public const MAX_BYTES = 65536;
    public const MAX_MANIFEST_BYTES = 131072;
    public const STREAM = 'records.jsonl';
    public const INDEX = 'manifest.json';
    public const CONTEXT_KINDS = ['scope', 'part', 'software'];
    public const ROOT_KINDS = ['claim', 'scope'];
    public const LINE_BREAK = '/\r\n|[\x0A-\x0D\x1C-\x1E\x{0085}\x{2028}\x{2029}]/u';

    public static function check(bool $valid): void
    {
        if (!$valid) {
            throw new InvalidPackage('Portable package validation failed.');
        }
    }

    public static function id(mixed $value): bool
    {
        return is_string($value) && preg_match('/\A[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\z/', $value) === 1;
    }

    public static function text(mixed $value): bool
    {
        return is_string($value) && preg_match('/[^\p{Z}\x09-\x0D\x1C-\x1F\x{0085}]/u', $value) === 1;
    }

    public static function digest(mixed $value): bool
    {
        return is_string($value) && preg_match('/\A[a-f0-9]{64}\z/', $value) === 1;
    }

    public static function time(mixed $value): DateTimeImmutable
    {
        self::check(is_string($value) &&
            preg_match('/\A\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|\+00:00)\z/', $value) === 1);
        self::check(substr($value, 0, 4) !== '0000');
        try {
            $time = new DateTimeImmutable($value);
        } catch (DateMalformedStringException) {
            throw new InvalidPackage('Portable package validation failed.');
        }
        self::check(DateTimeImmutable::getLastErrors() === false);
        return $time;
    }

    public static function cut(mixed $value): array
    {
        $cut = self::fields($value, 'effective_as_of recorded_as_of');
        return array_map(self::time(...), $cut);
    }

    public static function policy(mixed $value): array
    {
        $fields = self::fields($value, 'audience purpose scope snapshot_revision evaluated_revision snapshot_cut evaluated_cut');
        foreach (['audience', 'purpose', 'scope', 'snapshot_revision', 'evaluated_revision'] as $name) {
            self::check(self::text($fields[$name]));
        }
        $saved = self::cut($fields['snapshot_cut']);
        $current = self::cut($fields['evaluated_cut']);
        foreach ($saved as $name => $time) {
            self::check($time <= $current[$name]);
        }
        return $fields;
    }

    /** For fixed protocol fields only. Opaque JSON objects retain their string keys. */
    public static function fields(mixed $value, string $names): array
    {
        self::check($value instanceof JsonObject);
        $keys = explode(' ', $names);
        self::check(count($value->members) === count($keys));
        $result = [];
        foreach ($keys as $key) {
            self::check($value->has($key));
            $result[$key] = $value->get($key);
        }
        return $result;
    }

    public static function object(array $fields): JsonObject
    {
        $members = [];
        foreach ($fields as $key => $value) {
            $members[] = [(string) $key, $value];
        }
        return new JsonObject($members);
    }

    public static function integer(mixed $value, int $min, int $max = PHP_INT_MAX): int
    {
        if ($value instanceof JsonNumber) {
            $token = $value->lexeme;
            self::check((string) (int) $token === $token);
            $value = (int) $token;
        }
        self::check(is_int($value) && $value >= $min && $value <= $max);
        return $value;
    }

    public static function recordPath(string $id): string
    {
        return 'records/' . hash('sha256', $id) . '.json';
    }

    public static function passagePath(string $id): string
    {
        return 'evidence/' . hash('sha256', $id) . '.txt';
    }

    public static function ids(mixed $values, int $limit): array
    {
        self::check(is_array($values) && array_is_list($values) && count($values) >= 1 && count($values) <= $limit);
        foreach ($values as $value) {
            self::check(self::id($value));
        }
        self::check(count(array_unique($values, SORT_STRING)) === count($values));
        return $values;
    }

    /** Record bytes must match the package reader's compact, sorted rendering. */
    public static function recordBytes(JsonCodec $codec, JsonObject $record): string
    {
        $encoded = $codec->encode(self::ordered($record));
        // Strings are already escaped by the injected codec. Visit whole escapes so a
        // literal backslash followed by u2028/u2029 remains literal.
        $pattern = <<<'REGEX'
~"(?:[^"\\]++|\\.)*"|[:,]~s
REGEX;
        $escaped = <<<'REGEX'
~\\(?:u[0-9a-fA-F]{4}|.)~s
REGEX;
        $styled = preg_replace_callback($pattern, static function (array $token) use ($escaped): string {
            return match ($token[0][0]) {
                ':', ',' => $token[0] . ' ',
                default => preg_replace_callback($escaped, static fn (array $escape): string => match ($escape[0]) {
                    '\u2028' => "\u{2028}",
                    '\u2029' => "\u{2029}",
                    default => $escape[0],
                }, $token[0]),
            };
        }, $encoded);
        self::check(is_string($styled) && strlen($styled) < self::MAX_BYTES);
        return $styled . "\n";
    }

    private static function ordered(mixed $value): mixed
    {
        if ($value instanceof JsonObject) {
            $members = $value->members;
            usort($members, static fn (array $a, array $b): int => strcmp($a[0], $b[0]));
            return new JsonObject(array_map(static fn (array $pair): array => [$pair[0], self::ordered($pair[1])], $members));
        }
        if (is_array($value)) {
            return array_map(self::ordered(...), $value);
        }
        if ($value instanceof JsonNumber) {
            return self::w05Number($value);
        }
        return $value;
    }

    private static function w05Number(JsonNumber $value): JsonNumber
    {
        $token = $value->lexeme;
        if (strpbrk($token, '.eE') === false) {
            self::check($token !== '-0' && strlen(ltrim($token, '-')) <= 4300);
            return $value;
        }

        // #110 validates and emits all tokens. This profile-level conversion reproduces
        // Canonical decimal spelling from the exact coefficient and scale, without floats.
        self::check(strlen($token) <= 4300);
        preg_match('/\A(-?)([0-9]+)(?:\.([0-9]+))?(?:[eE]([+-]?[0-9]+))?\z/', $token, $parts, PREG_UNMATCHED_AS_NULL);
        [, $sign, $whole, $fraction, $writtenExponent] = $parts;
        $fraction ??= '';
        $writtenExponent ??= '0';
        self::check(strlen(ltrim($writtenExponent, '+-0')) <= 15);
        $exponent = (int) $writtenExponent - strlen($fraction);
        $digits = ltrim($whole . $fraction, '0') ?: '0';
        $adjusted = $exponent + strlen($digits) - 1;
        if ($exponent <= 0 && $adjusted >= -6) {
            if ($exponent === 0) {
                $normalized = $digits . 'e0';
            } elseif ($adjusted >= 0) {
                $point = $adjusted + 1;
                $normalized = substr($digits, 0, $point) . '.' . substr($digits, $point);
            } else {
                $normalized = '0.' . str_repeat('0', -$adjusted - 1) . $digits;
            }
        } else {
            $coefficient = strlen($digits) === 1 ? $digits : $digits[0] . '.' . substr($digits, 1);
            $normalized = $coefficient . 'e' . $adjusted;
        }
        if (strlen($sign . $normalized) > 4300) {
            $normalized = $digits . 'e' . $exponent;
        }
        self::check(strlen($sign . $normalized) <= 4300);
        return new JsonNumber($sign . $normalized);
    }
}

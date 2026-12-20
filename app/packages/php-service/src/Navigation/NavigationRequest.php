<?php
declare(strict_types=1);

namespace Omniscenda\Knowledge\Navigation;

use stdClass;
use Omniscenda\Knowledge\{Failure, ReadRequest, Refusal, Text};

final readonly class NavigationRequest
{
    private const ROLES = ['contains', 'context', 'derived_from', 'extract', 'subject', 'tracks', 'used_software', 'uses'];
    private const DIRECTIONS = ['outgoing', 'incoming', 'both'];
    private const WHITESPACE = '[\p{Z}\x{0009}-\x{000D}\x{001C}-\x{001F}\x{0085}]';
    private const CURSOR_PATTERN = '/\A[1-9][0-9]{0,15}\.[0-9a-f]{64}\z/';

    private function __construct(
        public string $operation,
        public string $snapshot,
        public int $limit,
        public ?string $identifier = null,
        public ?string $text = null,
        public ?string $language = null,
        public ?string $cursor = null,
        public ?string $target = null,
        public ?string $role = null,
        public string $direction = 'outgoing',
        public int $depth = 2,
    ) {}

    public static function from(mixed $value): self
    {
        if (!$value instanceof stdClass || ($value->contract ?? null) !== ReadRequest::CONTRACT ||
            !self::boundedText($value->snapshot ?? null)) {
            throw new Refusal(Failure::Invalid);
        }
        $fields = get_object_vars($value);
        $limit = self::integer($fields, 'limit', 16, 1, 32);
        unset($fields['contract'], $fields['operation'], $fields['snapshot'], $fields['limit']);
        return match ($value->operation ?? null) {
            'search' => self::search($value->snapshot, $limit, $fields),
            'traverse' => self::traverse($value->snapshot, $limit, $fields),
            default => throw new Refusal(Failure::Invalid),
        };
    }

    private static function search(string $snapshot, int $limit, array $fields): self
    {
        $hasText = array_key_exists('text', $fields);
        $hasId = array_key_exists('identifier', $fields);
        $text = $fields['text'] ?? null;
        $identifier = $fields['identifier'] ?? null;
        $language = $fields['language'] ?? null;
        $cursor = $fields['cursor'] ?? null;
        if (array_diff(array_keys($fields), ['text', 'identifier', 'language', 'cursor']) ||
            $hasText === $hasId || ($hasText && !self::boundedText($text)) ||
            ($hasId && !self::identifier($identifier)) ||
            (array_key_exists('language', $fields) && !self::boundedText($language, 63)) ||
            (array_key_exists('cursor', $fields) && (!is_string($cursor) || strlen($cursor) > 81 ||
                preg_match(self::CURSOR_PATTERN, $cursor) !== 1))) {
            throw new Refusal(Failure::Invalid);
        }
        if ($hasText) {
            $whitespace = self::WHITESPACE;
            $text = preg_replace("/\A$whitespace+|$whitespace+\z/u", '', $text);
            if ($text === null) {
                throw new Refusal(Failure::Invalid);
            }
        }
        return new self('search', $snapshot, $limit, $identifier, $text, $language, $cursor);
    }

    private static function traverse(string $snapshot, int $limit, array $fields): self
    {
        $target = $fields['target'] ?? null;
        $role = $fields['role'] ?? null;
        $direction = array_key_exists('direction', $fields) ? $fields['direction'] : 'outgoing';
        if (array_diff(array_keys($fields), ['target', 'role', 'direction', 'max_depth']) ||
            !self::identifier($target) || !in_array($role, self::ROLES, true) ||
            !in_array($direction, self::DIRECTIONS, true)) {
            throw new Refusal(Failure::Invalid);
        }
        return new self('traverse', $snapshot, $limit, target: $target, role: $role,
            direction: $direction, depth: self::integer($fields, 'max_depth', 2, 0, 5));
    }

    private static function integer(array $fields, string $key, int $default, int $minimum, int $maximum): int
    {
        $value = array_key_exists($key, $fields) ? $fields[$key] : $default;
        if (!is_int($value) || $value < $minimum || $value > $maximum) {
            throw new Refusal(Failure::Invalid);
        }
        return $value;
    }

    private static function boundedText(mixed $value, int $maximum = 256): bool
    {
        return Text::nonblank($value) && mb_strlen($value, 'UTF-8') <= $maximum &&
            preg_match('/\A' . self::WHITESPACE . '*\z/u', $value) === 0;
    }

    private static function identifier(mixed $value): bool
    {
        return is_string($value) && strlen($value) <= 256 &&
            preg_match('/\A[A-Za-z0-9][A-Za-z0-9._:-]*\z/', $value) === 1;
    }
}

<?php

declare(strict_types=1);

namespace Omniscenda\Json;

use InvalidArgumentException;
use JsonException;
use OutOfBoundsException;
use RuntimeException;

interface JsonCodec
{
    public function decode(string $json): mixed;

    public function encode(mixed $value): string;
}

enum JsonFailure: string
{
    case InvalidJson = 'invalid_json';
    case DuplicateKey = 'duplicate_key';
    case InvalidNumber = 'invalid_number';
    case NumberLimit = 'number_limit';
    case DocumentLimit = 'document_limit';
    case DepthLimit = 'depth_limit';
    case InvalidValue = 'invalid_value';
}

final class JsonCodecException extends RuntimeException
{
    public function __construct(public readonly JsonFailure $reason)
    {
        parent::__construct($reason->value);
    }
}

final readonly class JsonNumber
{
    public const MAX_BYTES = 8192;
    public const MAX_EXPONENT_DIGITS = 32;

    public string $lexeme;

    public function __construct(mixed $lexeme)
    {
        if (!is_string($lexeme)) {
            throw new JsonCodecException(JsonFailure::InvalidNumber);
        }
        if (strlen($lexeme) > self::MAX_BYTES) {
            throw new JsonCodecException(JsonFailure::NumberLimit);
        }
        if (preg_match('/\A-?(?:0|[1-9][0-9]*+)(?:\.[0-9]++)?(?:[eE][+-]?([0-9]++))?\z/', $lexeme, $parts) !== 1) {
            throw new JsonCodecException(JsonFailure::InvalidNumber);
        }
        if (isset($parts[1]) && strlen($parts[1]) > self::MAX_EXPONENT_DIGITS) {
            throw new JsonCodecException(JsonFailure::NumberLimit);
        }
        $this->lexeme = $lexeme;
    }

    public function __serialize(): array
    {
        return ['lexeme' => $this->lexeme];
    }

    public function __unserialize(array $data): void
    {
        $this->__construct($data['lexeme'] ?? null);
    }
}

final readonly class JsonObject
{
    /** @var list<array{string, mixed}> */
    public array $members;

    /** @var array<string, int> */
    private array $positions;

    /** @param list<array{string, mixed}> $members */
    public function __construct(array $members = [])
    {
        if (!array_is_list($members)) {
            throw new JsonCodecException(JsonFailure::InvalidValue);
        }
        $pairs = [];
        $positions = [];
        foreach ($members as $pair) {
            if (!is_array($pair) || !array_is_list($pair) || count($pair) !== 2 || !is_string($pair[0])) {
                throw new JsonCodecException(JsonFailure::InvalidValue);
            }
            [$key, $value] = $pair;
            // The prefix keeps every PHP array index a string, including decimal-looking keys.
            $index = ':' . $key;
            if (isset($positions[$index])) {
                throw new JsonCodecException(JsonFailure::DuplicateKey);
            }
            $positions[$index] = count($pairs);
            $pairs[] = [$key, $value];
        }
        $this->members = $pairs;
        $this->positions = $positions;
    }

    public function has(string $key): bool
    {
        return isset($this->positions[':' . $key]);
    }

    public function get(string $key): mixed
    {
        $position = $this->positions[':' . $key] ?? null;
        if ($position === null) {
            throw new OutOfBoundsException('Missing JSON member.');
        }
        return $this->members[$position][1];
    }

    public function __serialize(): array
    {
        return ['members' => $this->members];
    }

    public function __unserialize(array $data): void
    {
        if (!is_array($data['members'] ?? null)) {
            throw new JsonCodecException(JsonFailure::InvalidValue);
        }
        $this->__construct($data['members']);
    }
}

final readonly class LosslessJsonCodec implements JsonCodec
{
    public const MAX_BYTES = 65536;
    public const MAX_DEPTH = 32;

    public function __construct(
        private int $maxBytes = self::MAX_BYTES,
        private int $maxDepth = self::MAX_DEPTH,
    ) {
        if ($maxBytes < 1 || $maxBytes > self::MAX_BYTES || $maxDepth < 1 || $maxDepth > self::MAX_DEPTH) {
            throw new InvalidArgumentException('JSON limits must be within the experimental bounds.');
        }
    }

    public function decode(string $json): mixed
    {
        if (strlen($json) > $this->maxBytes) {
            throw new JsonCodecException(JsonFailure::DocumentLimit);
        }
        return ValidatedJsonReader::decode($json, $this->maxDepth);
    }

    public function encode(mixed $value): string
    {
        $out = '';
        $this->write($value, $out, 0);
        return $out;
    }

    private function write(mixed $value, string &$out, int $depth): void
    {
        if ($value instanceof JsonNumber) {
            $this->append($out, $value->lexeme);
            return;
        }
        if (is_string($value)) {
            $this->writeString($value, $out);
            return;
        }
        if (is_int($value) || is_bool($value) || $value === null) {
            $this->append($out, json_encode($value, JSON_THROW_ON_ERROR));
            return;
        }
        if (!$value instanceof JsonObject && (!is_array($value) || !array_is_list($value))) {
            throw new JsonCodecException(JsonFailure::InvalidValue);
        }
        if ($depth >= $this->maxDepth) {
            throw new JsonCodecException(JsonFailure::DepthLimit);
        }
        if ($value instanceof JsonObject) {
            $this->append($out, '{');
            foreach ($value->members as $position => [$key, $child]) {
                if ($position > 0) {
                    $this->append($out, ',');
                }
                $this->writeString($key, $out);
                $this->append($out, ':');
                $this->write($child, $out, $depth + 1);
            }
            $this->append($out, '}');
            return;
        }
        $this->append($out, '[');
        foreach ($value as $position => $child) {
            if ($position > 0) {
                $this->append($out, ',');
            }
            $this->write($child, $out, $depth + 1);
        }
        $this->append($out, ']');
    }

    private function writeString(string $value, string &$out): void
    {
        // Escaping never shortens a string in bytes. Check before allocating an encoded copy.
        if (strlen($value) + 2 > $this->maxBytes - strlen($out)) {
            throw new JsonCodecException(JsonFailure::DocumentLimit);
        }
        try {
            $encoded = json_encode($value, JSON_THROW_ON_ERROR | JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
        } catch (JsonException) {
            throw new JsonCodecException(JsonFailure::InvalidValue);
        }
        $this->append($out, $encoded);
    }

    private function append(string &$out, string $part): void
    {
        if (strlen($part) > $this->maxBytes - strlen($out)) {
            throw new JsonCodecException(JsonFailure::DocumentLimit);
        }
        $out .= $part;
    }
}

/** @internal Traverses only complete documents accepted by json_validate(). */
final class ValidatedJsonReader
{
    private int $offset = 0;

    private function __construct(private readonly string $json)
    {
    }

    public static function decode(string $json, int $maxDepth): mixed
    {
        // PHP counts one extra stack level. A root container has depth one here.
        if (!json_validate($json, $maxDepth + 1)) {
            throw new JsonCodecException(
                json_last_error() === JSON_ERROR_DEPTH ? JsonFailure::DepthLimit : JsonFailure::InvalidJson,
            );
        }
        return (new self($json))->read();
    }

    private function read(): mixed
    {
        $this->skipWhitespace();
        return match ($this->json[$this->offset]) {
            '{' => $this->readObject(),
            '[' => $this->readList(),
            '"' => $this->readString(),
            't' => $this->readLiteral(true, 4),
            'f' => $this->readLiteral(false, 5),
            'n' => $this->readLiteral(null, 4),
            default => $this->readNumber(),
        };
    }

    private function readObject(): JsonObject
    {
        $members = [];
        if ($this->afterPunctuation() === '}') {
            ++$this->offset;
            return new JsonObject();
        }
        do {
            $key = $this->readString();
            $this->skipWhitespace();
            ++$this->offset; // Colon.
            $members[] = [$key, $this->read()];
            $this->skipWhitespace();
            $separator = $this->json[$this->offset++];
            $this->skipWhitespace();
        } while ($separator === ',');
        return new JsonObject($members);
    }

    private function readList(): array
    {
        $items = [];
        if ($this->afterPunctuation() === ']') {
            ++$this->offset;
            return $items;
        }
        do {
            $items[] = $this->read();
            $this->skipWhitespace();
            $separator = $this->json[$this->offset++];
        } while ($separator === ',');
        return $items;
    }

    private function readString(): string
    {
        $start = $this->offset++;
        while (true) {
            $this->offset += strcspn($this->json, '"\\', $this->offset);
            if ($this->json[$this->offset++] === '"') {
                break;
            }
            ++$this->offset; // Skip the escaped byte. PHP handles the escape's meaning.
        }
        try {
            return json_decode(substr($this->json, $start, $this->offset - $start), flags: JSON_THROW_ON_ERROR);
        } catch (JsonException) {
            throw new JsonCodecException(JsonFailure::InvalidJson);
        }
    }

    private function readNumber(): JsonNumber
    {
        $length = strspn($this->json, '0123456789.eE+-', $this->offset);
        $number = new JsonNumber(substr($this->json, $this->offset, $length));
        $this->offset += $length;
        return $number;
    }

    private function readLiteral(bool|null $value, int $length): bool|null
    {
        $this->offset += $length;
        return $value;
    }

    private function afterPunctuation(): string
    {
        ++$this->offset;
        $this->skipWhitespace();
        return $this->json[$this->offset];
    }

    private function skipWhitespace(): void
    {
        $this->offset += strspn($this->json, " \t\r\n", $this->offset);
    }
}

<?php
declare(strict_types=1);

namespace Omniscenda\Knowledge;

use JsonException;
use stdClass;
use Omniscenda\Json\JsonCodec as NativeJsonCodec;
use Omniscenda\Json\JsonCodecException;
use Omniscenda\Json\JsonNumber;
use Omniscenda\Json\JsonObject;

final readonly class ExactJson implements JsonCodec
{
    public function __construct(private NativeJsonCodec $codec) {}

    public function decode(string $bytes): mixed
    {
        try {
            return $this->toServiceValue($this->codec->decode($bytes));
        } catch (JsonCodecException $exception) {
            throw new JsonException('Invalid or unsupported JSON.', previous: $exception);
        }
    }

    public function encode(mixed $value): string
    {
        try {
            return $this->codec->encode($this->toWireValue($value));
        } catch (JsonCodecException $exception) {
            throw new JsonException('Invalid or unsupported JSON.', previous: $exception);
        }
    }

    public function toServiceValue(mixed $value): mixed
    {
        if ($value instanceof JsonNumber) {
            // Cast only when PHP can re-emit the identical token. Keep signed zero.
            if (preg_match('/\A(?:0|-?[1-9][0-9]*)\z/', $value->lexeme) === 1) {
                $number = filter_var($value->lexeme, FILTER_VALIDATE_INT);
                if ($number !== false) {
                    return $number;
                }
            }
            return $value;
        }
        if ($value instanceof JsonObject) {
            $result = new stdClass();
            foreach ($value->members as [$key, $member]) {
                if (str_starts_with($key, "\0")) {
                    throw new JsonException('Unsupported object member.');
                }
                $result->{$key} = $this->toServiceValue($member);
            }
            return $result;
        }
        return is_array($value) ? array_map($this->toServiceValue(...), $value) : $value;
    }

    private function toWireValue(mixed $value, int $depth = 0): mixed
    {
        if ($depth > 32) {
            throw new JsonException('JSON depth limit exceeded.');
        }
        if ($value instanceof stdClass || (is_array($value) && !array_is_list($value))) {
            $members = [];
            foreach ($value as $key => $member) {
                $members[] = [(string) $key, $this->toWireValue($member, $depth + 1)];
            }
            return new JsonObject($members);
        }
        if (is_array($value)) {
            return array_map(fn (mixed $member): mixed => $this->toWireValue($member, $depth + 1), $value);
        }
        return $value;
    }
}

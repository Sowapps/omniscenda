<?php
declare(strict_types=1);

namespace Omniscenda\Knowledge;

use RuntimeException;
use stdClass;
use Omniscenda\Json\JsonNumber;

enum Failure: string
{
    case Invalid = 'invalid_request';
    case Unknown = 'unknown_target';
    case Denied = 'access_denied';
    case Policy = 'policy_unknown';
    case Integrity = 'integrity_error';
    case Internal = 'internal_error';

    public function response(): array
    {
        $message = match ($this) {
            self::Invalid => 'Invalid request.',
            self::Unknown => 'Target unavailable.',
            self::Denied => 'Access denied.',
            self::Policy => 'Applicable policy or revision could not be verified.',
            self::Integrity => 'Package integrity could not be verified.',
            self::Internal => 'Unable to complete the request.',
        };
        return [
            'contract' => ReadRequest::CONTRACT, 'status' => 'error', 'result' => null,
            'error' => ['code' => $this->value, 'message' => $message],
        ];
    }
}

final class Refusal extends RuntimeException
{
    public function __construct(public readonly Failure $failure)
    {
        parent::__construct($failure->value);
    }
}

final readonly class ReadRequest
{
    public const CONTRACT = 'uk-service/1';
    public const MAX_BYTES = 16384;

    private function __construct(
        public string $operation, public string $target, public string $snapshot, public int $depth,
    ) {}

    public static function from(mixed $value): self
    {
        if (!$value instanceof stdClass) {
            throw new Refusal(Failure::Invalid);
        }
        $fields = get_object_vars($value);
        $operation = $value->operation ?? null;
        $depth = array_key_exists('max_depth', $fields) ? $fields['max_depth'] : 2;
        if ($depth instanceof JsonNumber && $depth->lexeme === '-0') {
            $depth = 0;
        }
        if (array_diff(array_keys($fields), ['contract', 'operation', 'target', 'snapshot', 'max_depth']) ||
            ($value->contract ?? null) !== self::CONTRACT ||
            !in_array($operation, ['get_knowledge', 'get_citation'], true) ||
            !Text::nonblank($value->target ?? null) || !Text::nonblank($value->snapshot ?? null) ||
            !is_int($depth) || $depth < 0 || $depth > 5 ||
            ($operation === 'get_citation' && array_key_exists('max_depth', $fields))) {
            throw new Refusal(Failure::Invalid);
        }
        return new self($operation, $value->target, $value->snapshot, $depth);
    }
}

final class Text
{
    public static function nonblank(mixed $value): bool
    {
        return is_string($value) && preg_match('/\S/u', $value) === 1;
    }

    public static function digest(mixed $value): bool
    {
        return is_string($value) && preg_match('/\A[a-f0-9]{64}\z/', $value) === 1;
    }
}

interface ReadService
{
    public function handle(mixed $request, HostContext $context): array;
}

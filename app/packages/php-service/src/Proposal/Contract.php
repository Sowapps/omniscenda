<?php
declare(strict_types=1);

namespace Omniscenda\Proposal;

use Omniscenda\Json\JsonCodec;
use Omniscenda\Json\JsonNumber;
use Omniscenda\Json\JsonObject;

const CONTRACT = 'uk-service/1';
const PROPOSAL_SCHEMA = 'uk-proposal/1';
const SUBMIT = 'submit_proposal';
const STATUS = 'get_proposal_status';

enum Failure: string
{
    case Invalid = 'invalid_request';
    case Unknown = 'unknown_target';
    case Denied = 'access_denied';
    case Policy = 'policy_unknown';
    case Internal = 'internal_error';
    case Conflict = 'proposal_conflict';

    public function response(): array
    {
        $message = match ($this) {
            self::Invalid => 'Invalid request.',
            self::Unknown => 'Target unavailable.',
            self::Denied => 'Access denied.',
            self::Policy => 'Applicable policy or revision could not be verified.',
            self::Internal => 'Unable to complete the request.',
            self::Conflict => 'Proposal ID is already bound to different content.',
        };
        return [
            'contract' => CONTRACT, 'status' => 'error', 'result' => null,
            'error' => ['code' => $this->value, 'message' => $message],
        ];
    }
}

final class Refusal extends \RuntimeException
{
    public function __construct(public readonly Failure $failure)
    {
        parent::__construct($failure->value);
    }
}

enum Disposition: string
{
    case Received = 'received';
    case NeedsQualification = 'needs_qualification';
    case Hold = 'hold';
    case Rejected = 'technical_rejection';

    public function keepsPayload(): bool
    {
        return $this === self::Received || $this === self::NeedsQualification;
    }
}

function matches(string $pattern, mixed $value): bool
{
    return is_string($value) && preg_match('~\A' . $pattern . '\z~D', $value) === 1;
}

function identifier(mixed $value): bool
{
    return matches('[A-Za-z0-9][A-Za-z0-9_-]{0,63}', $value);
}

/** Return exactly the expected members of a decoded JSON object. */
function fields(mixed $object, array $keys): array
{
    if (!$object instanceof JsonObject || count($object->members) !== count($keys)) {
        throw new Refusal(Failure::Invalid);
    }
    $values = [];
    foreach ($keys as $key) {
        if (!$object->has($key)) {
            throw new Refusal(Failure::Invalid);
        }
        $values[$key] = $object->get($key);
    }
    return $values;
}

/** Preserve the reference's integer/decimal distinction, coefficient, sign and scale. */
function measurementToken(mixed $number): JsonNumber
{
    if (is_int($number)) {
        $number = new JsonNumber((string) $number);
    }
    if (!$number instanceof JsonNumber ||
        preg_match('~\A(-?)([0-9]+)(?:\.([0-9]+))?(?:[eE]([+-]?[0-9]+))?\z~D', $number->lexeme, $parts, PREG_UNMATCHED_AS_NULL) !== 1) {
        throw new Refusal(Failure::Invalid);
    }
    [, $sign, $integer, $fraction, $writtenExponent] = $parts + [3 => null, 4 => null];
    if ($fraction === null && $writtenExponent === null) {
        if (strlen($integer) > 63) {
            throw new Refusal(Failure::Invalid);
        }
        return $integer === '0' ? new JsonNumber('0') : $number;
    }

    $unsignedExponent = ltrim($writtenExponent ?? '', '+-0');
    if (strlen($unsignedExponent) > 5) {
        throw new Refusal(Failure::Invalid);
    }
    $digits = ltrim($integer . $fraction, '0');
    $digits = $digits === '' ? '0' : $digits;
    $exponent = (int) $writtenExponent - strlen($fraction ?? '');
    if (strlen($digits) > 63 || $exponent < -10000 || $exponent > 10000) {
        throw new Refusal(Failure::Invalid);
    }
    // An unscaled coefficient times a power of ten avoids generating thousands of zeros.
    return new JsonNumber($sign . $digits . 'e' . $exponent);
}

/** Canonicalize only objects. List order remains significant. */
function sortedJson(mixed $value): mixed
{
    if ($value instanceof JsonObject) {
        $members = $value->members;
        usort($members, static fn(array $a, array $b): int => strcmp($a[0], $b[0]));
        return new JsonObject(array_map(static fn(array $pair): array => [$pair[0], sortedJson($pair[1])], $members));
    }
    return is_array($value) ? array_map(sortedJson(...), $value) : $value;
}

final readonly class ProposalRequest
{
    private function __construct(
        public string $operation, public string $id, public ?string $base = null,
        public array $target = [], public array $change = [], public array $sources = [],
    ) {}

    public static function from(mixed $value): self
    {
        if (!$value instanceof JsonObject || !$value->has('operation')) {
            throw new Refusal(Failure::Invalid);
        }
        $operation = $value->get('operation');
        $keys = ['contract', 'operation', 'proposal_id'];
        if (!in_array($operation, [SUBMIT, STATUS], true)) {
            throw new Refusal(Failure::Invalid);
        }
        if ($operation === SUBMIT) {
            $keys = [...$keys, 'proposal_schema', 'base', 'target', 'change', 'sources'];
        }
        $request = fields($value, $keys);
        if ($request['contract'] !== CONTRACT || !matches('P-[a-f0-9]{32}', $request['proposal_id'])) {
            throw new Refusal(Failure::Invalid);
        }
        if ($operation === STATUS) {
            return new self($operation, $request['proposal_id']);
        }

        $target = fields($request['target'], ['id', 'revision']);
        $change = fields($request['change'], ['kind', 'value', 'unit']);
        if ($request['proposal_schema'] !== PROPOSAL_SCHEMA || !matches('[a-f0-9]{40}', $request['base']) ||
            !identifier($target['id']) || !identifier($target['revision']) ||
            $change['kind'] !== 'replace_measurement' || !in_array($change['unit'], ['mm', 'ms'], true)) {
            throw new Refusal(Failure::Invalid);
        }
        $change['value'] = measurementToken($change['value']);
        return new self(
            $operation, $request['proposal_id'], $request['base'], $target, $change, self::sources($request['sources']),
        );
    }

    private static function sources(mixed $value): array
    {
        if (!is_array($value) || !array_is_list($value) || count($value) < 1 || count($value) > 4) {
            throw new Refusal(Failure::Invalid);
        }
        $sources = [];
        foreach ($value as $item) {
            $source = fields($item, ['source_id', 'revision', 'sha256', 'role', 'retention']);
            if (!identifier($source['source_id']) || !identifier($source['revision']) ||
                !matches('[a-f0-9]{64}', $source['sha256']) ||
                !in_array($source['role'], ['indispensable', 'supplementary'], true) ||
                !in_array($source['retention'], ['retain', 'reference_only'], true)) {
                throw new Refusal(Failure::Invalid);
            }
            $ref = $source['source_id'] . '/' . $source['revision'];
            if (isset($sources[$ref])) {
                throw new Refusal(Failure::Invalid);
            }
            $sources[$ref] = $source;
        }
        return $sources;
    }

    public function payload(JsonCodec $codec): string
    {
        $object = static fn(array $values): JsonObject => new JsonObject(array_map(
            static fn(string $key, mixed $value): array => [$key, $value], array_keys($values), $values,
        ));
        return $codec->encode(sortedJson($object([
            'contract' => CONTRACT, 'proposal_schema' => PROPOSAL_SCHEMA, 'operation' => $this->operation,
            'proposal_id' => $this->id, 'base' => $this->base, 'target' => $object($this->target),
            'change' => $object($this->change), 'sources' => array_map($object, array_values($this->sources)),
        ])));
    }
}

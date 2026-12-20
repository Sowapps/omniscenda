<?php
declare(strict_types=1);

namespace Omniscenda\Knowledge;

use DateTimeImmutable;
use JsonException;
use stdClass;

final readonly class Package
{
    private const MAX_FILE_BYTES = 65536;
    private const MAX_ENTRIES = 32;

    private function __construct(
        private HostContext $context, private array $records, private array $digests, private array $assets,
    ) {}

    public static function load(HostContext $context, JsonCodec $codec): self
    {
        clearstatcache(true);
        $root = realpath($context->root);
        if ($root === false || is_link($context->root) || !is_dir($root) ||
            !Text::digest($context->manifestSha256)) {
            throw new Refusal(Failure::Integrity);
        }
        $bytes = self::read($root, 'manifest.json');
        if (!hash_equals($context->manifestSha256, hash('sha256', $bytes))) {
            throw new Refusal(Failure::Integrity);
        }
        $manifest = self::decodeObject($codec, $bytes);
        if (($manifest->contract ?? null) !== 'ukcore-package/1' ||
            ($manifest->manifest_schema ?? null) !== 'ukcore-manifest/1' ||
            ($manifest->simulated ?? null) !== true || ($manifest->snapshot ?? null) !== $context->snapshot ||
            self::timestamp($manifest->effective_as_of ?? null) != $context->snapshotCut->effective ||
            self::timestamp($manifest->recorded_as_of ?? null) != $context->snapshotCut->recorded) {
            throw new Refusal(Failure::Integrity);
        }
        if (($manifest->audience ?? null) !== $context->audience ||
            ($manifest->purpose ?? null) !== $context->purpose ||
            ($manifest->policy_as_of ?? null) !== $context->packagePolicyRevision) {
            throw new Refusal(Failure::Policy);
        }

        $records = $digests = $assets = $assetPaths = [];
        foreach (self::entries($manifest->records ?? null) as $entry) {
            $id = $entry->id ?? null;
            $path = $entry->path ?? null;
            if (!self::identifier($id) || $path !== "records/$id.json" || isset($records[$id])) {
                throw new Refusal(Failure::Integrity);
            }
            $record = self::decodeObject($codec, self::verified($root, $entry));
            if (($record->id ?? null) !== $id ||
                !in_array($record->kind ?? null, ['claim', 'constituent', 'edition', 'scope'], true) ||
                !Text::nonblank($record->label ?? null) || !Text::nonblank($record->language ?? null) ||
                !(($record->data ?? null) instanceof stdClass) || ($record->links ?? null) !== []) {
                throw new Refusal(Failure::Integrity);
            }
            $records[$id] = $record;
            $digests[$id] = $entry->sha256;
        }
        foreach (self::entries($manifest->assets ?? null) as $entry) {
            $id = $entry->edition ?? null;
            $path = $entry->path ?? null;
            if (!self::identifier($id) || ($records[$id]->kind ?? null) !== 'edition' || !is_string($path) ||
                preg_match('~\Aevidence/[a-zA-Z0-9_-]+\.txt\z~', $path) !== 1 ||
                isset($assets[$id]) || isset($assetPaths[$path])) {
                throw new Refusal(Failure::Integrity);
            }
            $assets[$id] = self::verified($root, $entry);
            $assetPaths[$path] = true;
        }
        return new self($context, $records, $digests, $assets);
    }

    private static function read(string $root, string $relative): string
    {
        $path = "$root/$relative";
        if (realpath($path) !== $path || is_link($path) || !is_file($path)) {
            throw new Refusal(Failure::Integrity);
        }
        $bytes = @file_get_contents($path, false, null, 0, self::MAX_FILE_BYTES + 1);
        if ($bytes === false || strlen($bytes) > self::MAX_FILE_BYTES) {
            throw new Refusal(Failure::Integrity);
        }
        return $bytes;
    }

    private static function verified(string $root, stdClass $entry): string
    {
        if (!Text::digest($entry->sha256 ?? null) || !is_int($entry->bytes ?? null) ||
            $entry->bytes < 1 || $entry->bytes > self::MAX_FILE_BYTES) {
            throw new Refusal(Failure::Integrity);
        }
        $bytes = self::read($root, $entry->path);
        if (strlen($bytes) !== $entry->bytes || !hash_equals($entry->sha256, hash('sha256', $bytes))) {
            throw new Refusal(Failure::Integrity);
        }
        return $bytes;
    }

    private static function decodeObject(JsonCodec $codec, string $bytes): stdClass
    {
        try {
            $value = $codec->decode($bytes);
        } catch (JsonException) {
            throw new Refusal(Failure::Integrity);
        }
        if (!$value instanceof stdClass) {
            throw new Refusal(Failure::Integrity);
        }
        return $value;
    }

    private static function entries(mixed $value): array
    {
        if (!is_array($value) || !array_is_list($value) || count($value) > self::MAX_ENTRIES) {
            throw new Refusal(Failure::Integrity);
        }
        foreach ($value as $entry) {
            if (!$entry instanceof stdClass) {
                throw new Refusal(Failure::Integrity);
            }
        }
        return $value;
    }

    private static function identifier(mixed $value): bool
    {
        return is_string($value) && preg_match('/\A[A-Z][A-Z0-9-]{0,63}\z/', $value) === 1;
    }

    public static function timestamp(mixed $value): DateTimeImmutable
    {
        if (is_string($value) && preg_match('/\A\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ\z/', $value) === 1) {
            $date = DateTimeImmutable::createFromFormat('!Y-m-d\TH:i:s\Z', $value, new \DateTimeZone('UTC'));
            if ($date !== false && $date->format('Y-m-d\TH:i:s\Z') === $value) {
                return $date;
            }
        }
        throw new Refusal(Failure::Integrity);
    }

    public function record(mixed $id, ?string $kind = null): stdClass
    {
        if (!self::identifier($id) || !isset($this->records[$id]) ||
            ($kind !== null && $this->records[$id]->kind !== $kind)) {
            throw new Refusal(Failure::Integrity);
        }
        return $this->records[$id];
    }

    public function binding(string $id): RecordBinding
    {
        return $this->context->binding($id, $this->digests[$this->record($id)->id]);
    }

    public function requireUse(string $id, Operation $operation): string
    {
        $revision = $this->binding($id)->revision;
        $this->context->requireUse($id, $revision, $operation);
        return $revision;
    }

    public function scope(stdClass $record): stdClass
    {
        $scope = $this->record($record->data->scope ?? null, 'scope');
        if ($scope->id !== $this->context->scope) {
            throw new Refusal(Failure::Policy);
        }
        $this->binding($scope->id);
        return $scope;
    }

    public function support(stdClass $claim): stdClass
    {
        $groups = $claim->data->evidence ?? null;
        $group = is_array($groups) && count($groups) === 1 ? ($groups[0] ?? null) : null;
        $inputs = $group->inputs ?? null;
        if (!$group instanceof stdClass || ($group->role ?? null) !== 'support' ||
            !is_array($inputs) || count($inputs) !== 1) {
            throw new Refusal(Failure::Integrity);
        }
        $line = $this->record($inputs[0] ?? null, 'constituent');
        $this->scope($line);
        return $line;
    }

    public function edition(stdClass $line): stdClass
    {
        return $this->record($line->data->edition ?? null, 'edition');
    }

    /** Return the literal UTF-8 bytes at the declared LF locator, excluding its LF. */
    public function passage(stdClass $line, stdClass $edition): ?string
    {
        $data = $line->data;
        if (!is_int($data->line ?? null) || $data->line < 1 ||
            ($data->locator ?? null) !== "line {$data->line}" || !Text::digest($data->sha256 ?? null)) {
            throw new Refusal(Failure::Integrity);
        }
        $availability = $edition->data->availability ?? null;
        $bytes = $this->assets[$edition->id] ?? null;
        if ($availability === 'reference_only' && $bytes === null) {
            return null;
        }
        if ($availability !== 'retained' || $bytes === null || str_contains($bytes, "\r") ||
            preg_match('//u', $bytes) !== 1) {
            throw new Refusal(Failure::Integrity);
        }
        $lines = explode("\n", $bytes);
        if (str_ends_with($bytes, "\n")) {
            array_pop($lines);
        }
        $passage = $lines[$data->line - 1] ?? null;
        if ($passage === null || !hash_equals($data->sha256, hash('sha256', $passage))) {
            throw new Refusal(Failure::Integrity);
        }
        return $passage;
    }
}

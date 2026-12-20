<?php

declare(strict_types=1);

namespace Omniscenda\Export;

use RuntimeException;
use Throwable;
use Omniscenda\Json\JsonCodec;
use Omniscenda\Json\JsonCodecException;
use Omniscenda\Json\JsonObject;

final class Abstain extends RuntimeException
{
}

final class ExportRejection extends RuntimeException
{
}

final readonly class ExportService
{
    private const CONTRACT = 'uk-service/1';
    private const ERRORS = [
        'invalid_request' => 'Invalid request.',
        'unknown_target' => 'Target unavailable.',
        'access_denied' => 'Access denied.',
        'policy_unknown' => 'Applicable policy or revision could not be verified.',
        'integrity_error' => 'Package integrity could not be verified.',
        'internal_error' => 'Unable to complete the request.',
    ];

    public function __construct(private JsonCodec $codec, private AtomicDirectoryRename $rename)
    {
    }

    /** Request is decoded by #110. The destination comes exclusively from trusted application configuration. */
    public function handle(mixed $request, ?ExportHost $host, string $destination): JsonObject
    {
        try {
            [$snapshot, $targets, $format] = $this->request($request);
            if ($host === null) {
                throw new ExportRejection('policy_unknown');
            }
            $policy = $host->policy($snapshot);
            if ($policy === null) {
                throw new ExportRejection('policy_unknown');
            }
            $this->verifyPolicy($policy);
            if ($policy->snapshot !== $snapshot || array_diff($targets, $policy->roots) !== []) {
                throw new ExportRejection('unknown_target');
            }

            $selection = new ExportSelection($this->codec, $host, $policy);
            foreach ($targets as $id) {
                $selection->target($id);
            }
            $omissions = $selection->omissions();
            $meta = [
                'profile' => Wire::PROFILE, 'format' => $format, 'snapshot' => $snapshot,
                'targets' => $targets, 'policy' => $policy->frames, 'omissions' => $omissions,
            ];
            $pin = (new AtomicPublisher($this->codec, $this->rename))
                ->publish($destination, $meta, $selection->records(), $selection->passages());
            return $this->ok([
                'export_status' => 'exported', 'profile' => Wire::PROFILE, 'format' => $format,
                'snapshot' => $snapshot, 'manifest_sha256' => $pin, 'omissions' => $omissions,
            ]);
        } catch (Abstain) {
            return $this->ok(['export_status' => 'abstain', 'reason' => 'export_unavailable']);
        } catch (ExportRejection $error) {
            return $this->error($error->getMessage());
        } catch (InvalidPackage | JsonCodecException) {
            return $this->error('integrity_error');
        } catch (Throwable) {
            return $this->error('internal_error');
        }
    }

    private function request(mixed $request): array
    {
        try {
            $withFormat = $request instanceof JsonObject && $request->has('format');
            $fields = Wire::fields($request, 'contract operation snapshot targets' . ($withFormat ? ' format' : ''));
            Wire::check($fields['contract'] === self::CONTRACT && $fields['operation'] === 'export_package');
            Wire::check(Wire::id($fields['snapshot']));
            $targets = Wire::ids($fields['targets'], Wire::MAX_TARGETS);
            sort($targets, SORT_STRING);
            $format = $withFormat ? $fields['format'] : 'json';
            Wire::check(in_array($format, ['json', 'jsonl'], true));
            return [$fields['snapshot'], $targets, $format];
        } catch (InvalidPackage) {
            throw new ExportRejection('invalid_request');
        }
    }

    private function verifyPolicy(ExportPolicy $policy): void
    {
        try {
            Wire::check(Wire::id($policy->snapshot) && array_is_list($policy->roots));
            foreach ($policy->roots as $id) {
                Wire::check(Wire::id($id));
            }
            Wire::policy($policy->frames);
        } catch (InvalidPackage) {
            throw new ExportRejection('policy_unknown');
        }
    }

    private function ok(array $result): JsonObject
    {
        return Wire::object(['contract' => self::CONTRACT, 'status' => 'ok', 'result' => Wire::object($result), 'error' => null]);
    }

    private function error(string $code): JsonObject
    {
        if (!isset(self::ERRORS[$code])) {
            $code = 'internal_error';
        }
        return Wire::object([
            'contract' => self::CONTRACT, 'status' => 'error', 'result' => null,
            'error' => Wire::object(['code' => $code, 'message' => self::ERRORS[$code]]),
        ]);
    }
}

/** @internal Select and project a single export batch. */
final class ExportSelection
{
    private const MAX_EDITION_BYTES = 1048576;

    private array $source = [];
    private array $records = [];
    private array $passages = [];
    private array $lineages = [];
    private bool $omitted = false;

    public function __construct(
        private readonly JsonCodec $codec,
        private readonly ExportHost $host,
        private readonly ExportPolicy $policy,
    ) {
    }

    public function target(string $id): void
    {
        [$record, $binding] = $this->source($id, root: true);
        $this->requireUse($binding, ExportUse::Export);
        match ($record['kind']) {
            'claim' => $this->claim($id),
            'scope' => $this->context($id, 'scope'),
            default => throw new Abstain(),
        };
    }

    public function omissions(): array
    {
        return $this->omitted ? [Wire::OMISSION] : [];
    }

    public function records(): array
    {
        return $this->records;
    }

    public function passages(): array
    {
        return $this->passages;
    }

    private function source(mixed $id, bool $root = false): array
    {
        Wire::check(Wire::id($id));
        if (isset($this->source[$id])) {
            return $this->source[$id];
        }
        if (count($this->source) >= Wire::MAX_RECORDS) {
            throw new Abstain();
        }
        $binding = $this->host->record($this->policy, $id);
        if ($binding === null) {
            if ($root) {
                throw new ExportRejection('integrity_error');
            }
            throw new Abstain();
        }
        Wire::check($id === $binding->id && Wire::text($binding->revision) && Wire::digest($binding->sha256));
        Wire::check(strlen($binding->bytes) <= Wire::MAX_BYTES && hash_equals($binding->sha256, hash('sha256', $binding->bytes)));
        $record = Wire::fields($this->codec->decode($binding->bytes), 'id kind label language data links');
        Wire::check($record['id'] === $id && Wire::text($record['kind']) && Wire::text($record['label']) && Wire::text($record['language']));
        Wire::check($record['data'] instanceof JsonObject && is_array($record['links']));
        return $this->source[$id] = [$record, $binding];
    }

    private function requireUse(RecordBinding $binding, ExportUse ...$operations): void
    {
        foreach ($operations as $operation) {
            $this->requireAccess($this->host->authorize($this->policy, $binding, $operation));
        }
    }

    private function requireAccess(Access $access): void
    {
        match ($access) {
            Access::Allow => null,
            Access::Deny => throw new ExportRejection('access_denied'),
            Access::Unknown => throw new Abstain(),
        };
    }

    private function omit(): void
    {
        if (!$this->policy->allowSupplementaryOmissions) {
            throw new Abstain();
        }
        $this->omitted = true;
    }

    private function links(array $record, array $roles = []): array
    {
        $links = [];
        foreach ($record['links'] as $value) {
            $link = Wire::fields($value, 'role target');
            if ($link['role'] === 'context') {
                $this->omit();
                continue;
            }
            if (!is_string($link['role']) || !isset($roles[$link['role']])) {
                throw new Abstain();
            }
            Wire::check(Wire::id($link['target']));
            $links[] = $value;
        }
        return $links;
    }

    private function value(JsonObject $object, string $name): mixed
    {
        if (!$object->has($name)) {
            throw new Abstain();
        }
        return $object->get($name);
    }

    private function opaque(JsonObject $data, string ...$names): array
    {
        $fields = [];
        foreach ($names as $name) {
            $fields[$name] = $this->value($data, $name);
        }
        return $fields;
    }

    private function project(array $record, RecordBinding $binding, array $opaque, array $structural, ?string $passage = null): void
    {
        $labels = ['label' => $record['label'], 'language' => $record['language']];
        $review = $labels + $opaque + ($passage === null ? [] : ['passage' => $passage]);
        $pin = hash('sha256', Wire::recordBytes($this->codec, Wire::object($review)));
        $this->requireAccess($this->host->review($this->policy, $binding, $pin));
        $this->records[$binding->id] = Wire::object([
            'id' => $binding->id, 'revision' => $binding->revision, 'kind' => $record['kind'],
        ] + $labels + ['data' => Wire::object($opaque + $structural)]);
    }

    private function context(mixed $id, string $kind): void
    {
        [$record, $binding] = $this->source($id);
        if ($record['kind'] !== $kind) {
            throw new Abstain();
        }
        if (isset($this->records[$id])) {
            return;
        }
        $this->requireUse($binding, ExportUse::Export);
        $roles = $kind === 'scope' ? ['subject' => 'part', 'used_software' => 'software'] : [];
        $links = $this->links($record, $roles);
        foreach ($links as $link) {
            $this->context($link->get('target'), $roles[$link->get('role')]);
        }
        $this->project($record, $binding, ['value' => $record['data']], ['links' => $links]);
    }

    private function claim(string $id): void
    {
        [$record, $binding] = $this->source($id);
        $this->links($record);
        $data = $record['data'];
        $scope = $this->value($data, 'scope');
        if (!Wire::id($scope)) {
            throw new Abstain();
        }
        $this->context($scope, 'scope');
        $evidence = $this->value($data, 'evidence');
        Wire::check(is_array($evidence));
        $groups = $lineages = [];
        foreach ($evidence as $group) {
            $entry = Wire::fields($group, 'id role inputs');
            $role = $entry['role'];
            if ($role === 'context') {
                $this->omit();
                continue;
            }
            if (!in_array($role, ['support', 'independent_support', 'challenge'], true)) {
                throw new Abstain();
            }
            $members = Wire::ids($entry['inputs'], Wire::MAX_RECORDS);
            foreach ($members as $member) {
                [$constituent] = $this->source($member);
                Wire::check($constituent['kind'] === 'constituent');
                if ($this->value($constituent['data'], 'scope') !== $scope) {
                    $this->omit();
                    continue 2;
                }
            }
            $aliases = [];
            foreach ($members as $member) {
                $aliases[] = $this->passage($member);
            }
            $groups[] = Wire::object(['role' => $role, 'inputs' => $members]);
            $lineages[$role][] = $aliases;
        }
        if (!isset($lineages['support'])) {
            throw new Abstain();
        }
        $details = $this->value($data, 'details');
        Wire::check($details instanceof JsonObject);
        $opaque = ['answer' => $this->value($data, 'reported_answer')] +
            $this->opaque($details, 'observed_at', 'recorded_at', 'effective_at');
        $this->project($record, $binding, $opaque, [
            'scope' => $scope, 'groups' => $groups, 'answerability' => PortablePackage::answerability($lineages),
        ]);
    }

    private function passage(string $id): ?int
    {
        [$record, $binding] = $this->source($id);
        $data = $record['data'];
        $editionId = $this->value($data, 'edition');
        [$edition, $editionBinding] = $this->source($editionId);
        Wire::check($edition['kind'] === 'edition');
        if (isset($this->records[$id])) {
            return $this->records[$editionId]->get('data')->get('lineage');
        }
        $this->links($record);
        $editionData = $edition['data'];
        if ($this->value($editionData, 'availability') !== 'retained') {
            throw new Abstain();
        }

        $uses = [ExportUse::Export, ExportUse::Reference, ExportUse::Inspect, ExportUse::Quote];
        $this->requireUse($binding, ...$uses);
        $this->requireUse($editionBinding, ...$uses);
        $asset = $this->host->editionAsset($this->policy, $editionBinding);
        if ($asset === null || strlen($asset->bytes) > self::MAX_EDITION_BYTES) {
            throw new Abstain();
        }
        Wire::check(Wire::digest($asset->sha256) && hash_equals($asset->sha256, hash('sha256', $asset->bytes)));
        $expected = Wire::integer($this->value($data, 'line'), 1);
        $digest = $this->value($data, 'sha256');
        Wire::check(Wire::digest($digest));
        [$resolved, $text] = $this->resolvePassage($asset->bytes, $expected, $digest);
        $alias = $this->edition($edition, $editionBinding);
        $this->project($record, $binding, $this->opaque($data, 'locator'), [
            'edition' => $editionId, 'scope' => $this->value($data, 'scope'),
            'expected_line' => $expected, 'resolved_line' => $resolved,
            'source_status' => $expected === $resolved ? 'exact' : 'relocated', 'sha256' => $digest,
        ], $text);
        $this->passages[$id] = $text;
        return $alias;
    }

    private function edition(array $record, RecordBinding $binding): ?int
    {
        if (isset($this->records[$binding->id])) {
            return $this->records[$binding->id]->get('data')->get('lineage');
        }
        $this->links($record);
        $data = $record['data'];
        $lineage = $this->value($data, 'lineage');
        Wire::check($lineage === null || Wire::text($lineage));
        $alias = $lineage === null ? null : ($this->lineages[$lineage] ??= count($this->lineages) + 1);
        $this->project($record, $binding, $this->opaque($data, 'work', 'edition', 'issued_at'), ['lineage' => $alias]);
        return $alias;
    }

    private function resolvePassage(string $bytes, int $expected, string $digest): array
    {
        $lines = preg_split(Wire::LINE_BREAK, $bytes);
        Wire::check(is_array($lines));
        if (end($lines) === '') {
            array_pop($lines);
        }
        $preferred = $lines[$expected - 1] ?? null;
        if ($preferred !== null && hash_equals($digest, hash('sha256', $preferred))) {
            if (strlen($preferred) > Wire::MAX_BYTES) {
                throw new Abstain();
            }
            return [$expected, $preferred];
        }
        $matches = [];
        foreach ($lines as $offset => $line) {
            if (hash_equals($digest, hash('sha256', $line))) {
                $matches[$offset + 1] = $line;
                if (count($matches) > 1 || strlen($line) > Wire::MAX_BYTES) {
                    throw new Abstain();
                }
            }
        }
        if ($matches === []) {
            throw new Abstain();
        }
        return [array_key_first($matches), reset($matches)];
    }
}

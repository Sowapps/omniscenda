<?php
declare(strict_types=1);

namespace Omniscenda\Knowledge\Navigation;

use Omniscenda\Knowledge\{Failure, Refusal};

interface ProjectionHost
{
    /**
     * Return a stable view for this exact snapshot and caller. The host verifies package integrity,
     * applicable saved/current policy, exact revision bindings, and explicit relation disclosure.
     * Omit individual records without a verified DISPLAY grant. Return null for an unavailable
     * snapshot, or throw a uk-service Refusal for an unverifiable context or package.
     */
    public function open(string $snapshot): ?AuthorizedView;
}

final readonly class VisibleRecord
{
    public function __construct(
        public string $id,
        public string $revision,
        public string $kind,
        public string $label,
        public string $language,
    ) {}

    public function fields(): array
    {
        return get_object_vars($this);
    }
}

final readonly class VisibleRelation
{
    public function __construct(public string $source, public string $role, public string $target) {}

    public function fields(): array
    {
        return get_object_vars($this);
    }
}

final readonly class AuthorizedView
{
    /** @var array<string, VisibleRecord> */
    public array $recordsById;

    /** @param list<VisibleRecord> $records @param list<VisibleRelation> $relations */
    public function __construct(
        public string $snapshot,
        public string $audience,
        public string $scope,
        public string $purpose,
        array $records,
        public array $relations = [],
    ) {
        $byId = [];
        foreach ($records as $record) {
            // Prefix the key so identifiers such as "0" and "01" stay PHP strings.
            $key = ':' . $record->id;
            if (isset($byId[$key])) {
                throw new Refusal(Failure::Integrity);
            }
            $byId[$key] = $record;
        }
        ksort($byId, SORT_STRING);
        $this->recordsById = $byId;
    }
}

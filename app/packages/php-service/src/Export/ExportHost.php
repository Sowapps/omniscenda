<?php

declare(strict_types=1);

namespace Omniscenda\Export;

use Omniscenda\Json\JsonObject;

enum Access
{
    case Allow;
    case Deny;
    case Unknown;
}

enum ExportUse: string
{
    case Export = 'export';
    case Reference = 'reference';
    case Inspect = 'inspect';
    case Quote = 'quote';
}

final readonly class ExportPolicy
{
    /** @param list<string> $roots */
    public function __construct(
        public string $snapshot,
        public array $roots,
        public JsonObject $frames,
        public bool $allowSupplementaryOmissions = false,
    ) {
    }
}

final readonly class RecordBinding
{
    public function __construct(public string $id, public string $revision, public string $sha256, public string $bytes)
    {
    }
}

final readonly class EditionAsset
{
    public function __construct(public string $sha256, public string $bytes)
    {
    }
}

/** Trusted application boundary. Obtain all pins independently of the bytes they authorize. */
interface ExportHost
{
    /** Return a verified saved and evaluated view for the requested snapshot and the authenticated use. */
    public function policy(string $snapshot): ?ExportPolicy;

    /** Resolve immutable, approved source material within the exact policy snapshot. */
    public function record(ExportPolicy $policy, string $id): ?RecordBinding;

    /** Resolve the pinned retained edition attached to this exact record binding. */
    public function editionAsset(ExportPolicy $policy, RecordBinding $edition): ?EditionAsset;

    /**
     * Apply the host's rights gate in both frames for this exact revision, operation,
     * audience, purpose, scope and cuts, including the gate's required dependencies.
     */
    public function authorize(ExportPolicy $policy, RecordBinding $record, ExportUse $use): Access;

    /** Bind release review of the exact opaque field projection to this same scope and record. */
    public function review(ExportPolicy $policy, RecordBinding $record, string $projectionSha256): Access;
}

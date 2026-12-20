<?php
declare(strict_types=1);

namespace Omniscenda\Knowledge\Navigation;

use Omniscenda\Knowledge\{HostContext, JsonCodec, Operation, Package, Refusal};

/** Read-only bridge to the verified #109 fixture package and exact DISPLAY policy. */
final readonly class ReadPackageProjectionHost implements ProjectionHost
{
    public function __construct(private HostContext $context, private JsonCodec $codec) {}

    public function open(string $snapshot): ?AuthorizedView
    {
        $this->context->verifyPolicy();
        if ($snapshot !== $this->context->snapshot) {
            return null;
        }
        $package = Package::load($this->context, $this->codec);
        $records = [];
        foreach (array_unique($this->context->targets, SORT_STRING) as $id) {
            try {
                $record = $package->record($id);
                $revision = $package->requireUse($id, Operation::Display);
            } catch (Refusal) {
                // An unavailable or unverified individual record has no discovery projection.
                continue;
            }
            $records[] = new VisibleRecord($record->id, $revision, $record->kind, $record->label, $record->language);
        }
        // The #109 reader verifies a package format with empty explicit links.
        return new AuthorizedView($snapshot, $this->context->audience, $this->context->scope,
            $this->context->purpose, $records);
    }
}

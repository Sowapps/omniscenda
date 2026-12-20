<?php
declare(strict_types=1);

namespace Omniscenda\Service;

use Omniscenda\Knowledge\{Decision, Failure, HostContext, JsonCodec, Operation, OpticsHost, Package, PolicyFrame, Refusal};
use Omniscenda\Knowledge\Navigation\{AuthorizedView, ProjectionHost, ReadPackageProjectionHost, VisibleRelation};
use Omniscenda\Json\JsonCodec as WireCodec;
use Omniscenda\Proposal as Proposal;
use Omniscenda\Export as Export;

/** Fixed synthetic host. The request supplies references, never the applicable authority. */
final readonly class Host implements ProjectionHost, Export\ExportHost
{
    public const BASE = 'f55545aa4af227c7d87c0be87767f37ae23d61c4';
    public const ASSET = 'a5c429b7e56cfde24a394c214f0c9a2d623206fcf800498777bee4bbce8b431a';
    private const EXPORTABLE = ['BLUE-CLAIM', 'BLUE-EDITION', 'BLUE-LINE', 'OPT-SCOPE'];
    public HostContext $read;
    private Export\ExportPolicy $exportPolicy;

    public function __construct(
        private JsonCodec $codec,
        private WireCodec $wire,
        public string $state,
        public bool $extensions,
        private string $profile = 'optics',
    ) {
        $optics = OpticsHost::context($profile === 'no-authority' ? 'policy-unverified' : $profile);
        $rules = $optics->current->rules;
        $rules['HELD-CLAIM']['held-claim-r1']['display'] = Decision::Deny;
        $current = new PolicyFrame($optics->current->verified, null, $optics->currentCut,
            $optics->audience, $optics->purpose, $optics->scope, $rules);
        $this->read = new HostContext($optics->root, $optics->manifestSha256, $optics->snapshot,
            $optics->audience, $optics->purpose, $optics->scope, $optics->packagePolicyRevision,
            $optics->policyRevision, $optics->snapshotCut, $optics->currentCut,
            $optics->targets, $optics->bindings, $optics->saved, $current);
        $cut = static fn ($value) => Export\Wire::object([
            'effective_as_of' => $value->effective->format('Y-m-d\TH:i:s\Z'),
            'recorded_as_of' => $value->recorded->format('Y-m-d\TH:i:s\Z'),
        ]);
        $this->exportPolicy = new Export\ExportPolicy($optics->snapshot, self::EXPORTABLE, Export\Wire::object([
            'scope' => $optics->scope, 'audience' => $optics->audience, 'purpose' => $optics->purpose,
            'snapshot_revision' => $optics->packagePolicyRevision, 'evaluated_revision' => $optics->policyRevision,
            'snapshot_cut' => $cut($optics->snapshotCut), 'evaluated_cut' => $cut($optics->currentCut),
        ]));
    }

    public function open(string $snapshot): ?AuthorizedView
    {
        $view = (new ReadPackageProjectionHost($this->read, $this->codec))->open($snapshot);
        if ($view === null) {
            return null;
        }
        $package = Package::load($this->read, $this->codec);
        $relations = [];
        // This fixture's approved relation projection derives from the exact records' scope fields.
        foreach (['BLUE-CLAIM', 'HELD-CLAIM'] as $id) {
            $scope = $package->scope($package->record($id))->id;
            if (isset($view->recordsById[":$scope"], $view->recordsById[":$id"])) {
                $relations[] = new VisibleRelation($scope, 'contains', $id);
            }
        }
        return new AuthorizedView($view->snapshot, $view->audience, $view->scope, $view->purpose,
            array_values($view->recordsById), $relations);
    }

    public function proposal(): Proposal\HostContext
    {
        $read = $this->read;
        $verified = $read->current->verified && $this->profile !== 'integrity-mismatch';
        $cut = new Proposal\PolicyCut($read->currentCut->effective, $read->currentCut->recorded);
        $edition = $read->bindings['BLUE-EDITION']->revision;
        $reference = 'BLUE-EDITION/' . $edition;
        $rules = [];
        foreach (['retain' => Operation::Inspect, 'inspect' => Operation::Inspect, 'reference' => Operation::Reference] as $op => $required) {
            $access = $this->recordAccess('BLUE-EDITION', $edition, $required);
            if ($access !== Export\Access::Unknown) {
                $rules[$reference][$op] = $access === Export\Access::Allow ? Proposal\Decision::Allow : Proposal\Decision::Deny;
            }
        }
        $frame = new Proposal\PolicyFrame($verified, null, $cut, $read->audience, $read->purpose, $read->scope, $rules);
        return new Proposal\HostContext(
            $verified, dirname(__DIR__) . '/fixtures/proposal', self::BASE, 'demo-operator',
            $read->audience, $read->scope, $read->purpose,
            $this->extensions ? [Proposal\SUBMIT, Proposal\STATUS] : [],
            str_repeat("\x31", 32), // Public fixture key for this synthetic context only.
            ['BLUE-CLAIM' => new Proposal\Target($read->bindings['BLUE-CLAIM']->revision, new Proposal\Artifact(
                'measurement.json', '3b0eda74dc322a63f4d168a80fecf11a143e31e742f088dc492593029d55ffc2',
            ))],
            [$reference => new Proposal\Artifact('blue.txt', self::ASSET)],
            $cut, $frame, static fn () => $cut->recorded,
        );
    }

    public function policy(string $snapshot): ?Export\ExportPolicy
    {
        try {
            $this->read->verifyPolicy();
            Proposal\ArtifactReader::read($this->opticsRoot(), new Proposal\Artifact('manifest.json', $this->read->manifestSha256));
        } catch (Refusal | Proposal\InvalidArtifact) {
            return null;
        }
        return $this->exportPolicy;
    }

    public function record(Export\ExportPolicy $policy, string $id): ?Export\RecordBinding
    {
        $binding = $this->read->bindings[$id] ?? null;
        if ($policy !== $this->exportPolicy || $binding === null) {
            return null;
        }
        try {
            $bytes = Proposal\ArtifactReader::read($this->opticsRoot(),
                new Proposal\Artifact("records/$id.json", $binding->sha256));
            return new Export\RecordBinding($id, $binding->revision, $binding->sha256, $bytes);
        } catch (Proposal\InvalidArtifact) {
            return null;
        }
    }

    public function editionAsset(Export\ExportPolicy $policy, Export\RecordBinding $edition): ?Export\EditionAsset
    {
        if ($policy !== $this->exportPolicy || $edition->id !== 'BLUE-EDITION') {
            return null;
        }
        try {
            $bytes = Proposal\ArtifactReader::read($this->opticsRoot(),
                new Proposal\Artifact('evidence/blue.txt', self::ASSET));
            return new Export\EditionAsset(self::ASSET, $bytes);
        } catch (Proposal\InvalidArtifact) {
            return null;
        }
    }

    public function authorize(Export\ExportPolicy $policy, Export\RecordBinding $record, Export\ExportUse $use): Export\Access
    {
        if ($policy !== $this->exportPolicy || !in_array($record->id, self::EXPORTABLE, true)) {
            return Export\Access::Deny;
        }
        return $this->recordAccess($record->id, $record->revision, match ($use) {
            Export\ExportUse::Export => Operation::Display,
            Export\ExportUse::Reference => Operation::Reference,
            Export\ExportUse::Inspect => Operation::Inspect,
            Export\ExportUse::Quote => Operation::Quote,
        });
    }

    public function review(Export\ExportPolicy $policy, Export\RecordBinding $record, string $projectionSha256): Export\Access
    {
        if ($this->authorize($policy, $record, Export\ExportUse::Export) !== Export\Access::Allow) {
            return Export\Access::Unknown;
        }
        $expected = $this->wire->decode(file_get_contents(dirname(__DIR__) . '/fixtures/review/' . $record->id . '.json'));
        $pin = hash('sha256', Export\Wire::recordBytes($this->wire, $expected));
        return hash_equals($pin, $projectionSha256) ? Export\Access::Allow : Export\Access::Unknown;
    }

    private function opticsRoot(): string
    {
        $root = realpath($this->read->root);
        if ($root === false) {
            throw new Proposal\InvalidArtifact();
        }
        return $root;
    }

    private function recordAccess(string $id, string $revision, Operation $use): Export\Access
    {
        try {
            $this->read->verifyPolicy();
            $this->read->requireUse($id, $revision, $use);
            return Export\Access::Allow;
        } catch (Refusal $denial) {
            return $denial->failure === Failure::Denied ? Export\Access::Deny : Export\Access::Unknown;
        }
    }
}

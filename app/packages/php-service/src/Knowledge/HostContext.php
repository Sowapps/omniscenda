<?php
declare(strict_types=1);

namespace Omniscenda\Knowledge;

enum Operation: string
{
    case Display = 'display';
    case Inspect = 'inspect';
    case Reference = 'reference';
    case Quote = 'quote';
}

enum Decision
{
    case Allow;
    case Deny;
}

final readonly class RecordBinding
{
    public function __construct(public string $revision, public string $sha256) {}
}

final readonly class PolicyCut
{
    public function __construct(public \DateTimeImmutable $effective, public \DateTimeImmutable $recorded) {}
}

/** A trusted frame for one audience, purpose, scope and cut. */
final readonly class PolicyFrame
{
    /** @param array<string, array<string, array<string, Decision>>> $rules Record ID, revision, operation. */
    public function __construct(
        public bool $verified,
        public ?string $snapshot,
        public PolicyCut $cut,
        public string $audience,
        public string $purpose,
        public string $scope,
        public array $rules,
    ) {}

    public function applies(HostContext $context, ?string $snapshot, PolicyCut $cut): bool
    {
        return $this->verified && $this->snapshot === $snapshot && $this->cut == $cut
            && $this->audience === $context->audience && $this->purpose === $context->purpose
            && $this->scope === $context->scope;
    }

    public function decide(string $id, string $revision, Operation $operation): ?Decision
    {
        $decision = $this->rules[$id][$revision][$operation->value] ?? null;
        return $decision instanceof Decision ? $decision : null;
    }
}

final readonly class HostContext
{
    /** @param list<string> $targets
     *  @param array<string, RecordBinding> $bindings
     */
    public function __construct(
        public string $root,
        public string $manifestSha256,
        public string $snapshot,
        public string $audience,
        public string $purpose,
        public string $scope,
        public string $packagePolicyRevision,
        public string $policyRevision,
        public PolicyCut $snapshotCut,
        public PolicyCut $currentCut,
        public array $targets,
        public array $bindings,
        public ?PolicyFrame $saved,
        public ?PolicyFrame $current,
    ) {}

    public function verifyPolicy(): void
    {
        foreach ([
            $this->snapshot, $this->audience, $this->purpose, $this->scope,
            $this->packagePolicyRevision, $this->policyRevision,
        ] as $value) {
            if (!Text::nonblank($value)) {
                throw new Refusal(Failure::Policy);
            }
        }
        if (!$this->saved?->applies($this, $this->snapshot, $this->snapshotCut) ||
            !$this->current?->applies($this, null, $this->currentCut) ||
            $this->snapshotCut->effective > $this->currentCut->effective ||
            $this->snapshotCut->recorded > $this->currentCut->recorded) {
            throw new Refusal(Failure::Policy);
        }
    }

    public function binding(string $id, string $digest): RecordBinding
    {
        $binding = $this->bindings[$id] ?? null;
        if (!$binding instanceof RecordBinding || !Text::nonblank($binding->revision) ||
            !Text::digest($binding->sha256)) {
            throw new Refusal(Failure::Policy);
        }
        if (!hash_equals($binding->sha256, $digest)) {
            throw new Refusal(Failure::Integrity);
        }
        return $binding;
    }

    public function requireUse(string $id, string $revision, Operation $operation): void
    {
        $saved = $this->saved?->decide($id, $revision, $operation);
        $current = $this->current?->decide($id, $revision, $operation);
        if ($saved === Decision::Deny || $current === Decision::Deny) {
            throw new Refusal(Failure::Denied);
        }
        if ($saved !== Decision::Allow || $current !== Decision::Allow) {
            throw new Refusal(Failure::Policy);
        }
    }
}

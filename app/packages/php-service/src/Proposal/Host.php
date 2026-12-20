<?php
declare(strict_types=1);

namespace Omniscenda\Proposal;

enum UseRight: string
{
    case Retain = 'retain';
    case Inspect = 'inspect';
    case Reference = 'reference';
}

enum Decision
{
    case Allow;
    case Deny;
}

final readonly class Artifact
{
    public function __construct(public ?string $path, public string $sha256) {}
}

final readonly class Target
{
    public function __construct(public string $revision, public Artifact $record) {}
}

final readonly class PolicyCut
{
    public function __construct(public \DateTimeImmutable $effective, public \DateTimeImmutable $recorded) {}
}

/** Verified current decisions resolved by the host for one exact use context. */
final readonly class PolicyFrame
{
    /** @param array<string, array<string, Decision>> $rules Exact source ID/revision, then operation. */
    public function __construct(
        public bool $verified,
        public ?string $snapshot,
        public PolicyCut $cut,
        public string $audience,
        public string $purpose,
        public string $scope,
        public array $rules,
    ) {}

    public function decide(string $ref, UseRight $operation): ?Decision
    {
        $decision = $this->rules[$ref][$operation->value] ?? null;
        return $decision instanceof Decision ? $decision : null;
    }
}

final readonly class HostContext
{
    /** @param list<string> $permissions
     *  @param array<string, Target> $targets
     *  @param array<string, Artifact> $sources Exact source ID/revision.
     *  @param \Closure(): \DateTimeImmutable $now
     */
    public function __construct(
        public bool $verified,
        public string $packageRoot,
        public string $baseSha,
        public string $owner,
        public string $audience,
        public string $scope,
        public string $purpose,
        public array $permissions,
        public string $receiptKey,
        public array $targets,
        public array $sources,
        public PolicyCut $policyCut,
        public ?PolicyFrame $policy,
        public \Closure $now,
    ) {}

    public function authorize(string $operation): void
    {
        if (!$this->verified || !identifier($this->owner) || !identifier($this->audience) ||
            !identifier($this->scope) || !identifier($this->purpose) || !matches('[a-f0-9]{40}', $this->baseSha) ||
            strlen($this->receiptKey) !== 32 || !array_is_list($this->permissions)) {
            throw new Refusal(Failure::Policy);
        }
        foreach ($this->permissions as $permission) {
            if (!in_array($permission, [SUBMIT, STATUS], true)) {
                throw new Refusal(Failure::Policy);
            }
        }
        if (!in_array($operation, $this->permissions, true)) {
            throw new Refusal(Failure::Denied);
        }
    }

    public function currentPolicy(): PolicyFrame
    {
        $policy = $this->policy;
        if ($policy === null || !$policy->verified || $policy->snapshot !== null || $policy->cut != $this->policyCut ||
            $policy->audience !== $this->audience || $policy->scope !== $this->scope || $policy->purpose !== $this->purpose) {
            throw new Refusal(Failure::Policy);
        }
        return $policy;
    }
}

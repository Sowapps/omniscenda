<?php
declare(strict_types=1);

namespace Omniscenda\Proposal;

use Omniscenda\Json\JsonCodec;
use Omniscenda\Json\JsonCodecException;

final readonly class ProposalService
{
    public const MAX_REQUEST_BYTES = 16384;

    public function __construct(private JsonCodec $codec, private ReceiptStore $store) {}

    /** Local wire boundary. The caller supplies authority independently of the JSON. */
    public function handleJson(string $bytes, HostContext $context): array
    {
        if (strlen($bytes) > self::MAX_REQUEST_BYTES) {
            return Failure::Invalid->response();
        }
        try {
            return $this->handle($this->codec->decode($bytes), $context);
        } catch (JsonCodecException) {
            return Failure::Invalid->response();
        } catch (\Throwable) {
            return Failure::Internal->response();
        }
    }

    /** Transport-independent boundary for an already decoded exact value. */
    public function handle(mixed $value, HostContext $context): array
    {
        try {
            $request = ProposalRequest::from($value);
            $context->authorize($request->operation);
            $key = new ReceiptKey($context->scope, $context->owner, $request->id);
            if ($request->operation === SUBMIT) {
                $stored = $this->submit($request, $context, $key);
            } else {
                $stored = $this->store->find($key, $context->packageRoot);
                if ($stored === null) {
                    throw new Refusal(Failure::Unknown);
                }
            }
            return [
                'contract' => CONTRACT, 'status' => 'ok',
                'result' => [
                    'proposal_schema' => PROPOSAL_SCHEMA, 'proposal_id' => $key->id,
                    'disposition' => $stored->disposition->value,
                    'qualification' => $stored->disposition === Disposition::Hold ? 'abstain' : 'not_assessed',
                    'recorded_at' => $stored->recordedAt,
                ],
                'error' => null,
            ];
        } catch (Refusal $error) {
            return $error->failure->response();
        } catch (\Throwable) {
            return Failure::Internal->response();
        }
    }

    private function submit(ProposalRequest $request, HostContext $context, ReceiptKey $key): StoredProposal
    {
        $payload = $request->payload($this->codec);
        $tag = hash_hmac('sha256', $key->bytes() . "\0" . $payload, $context->receiptKey);
        $stored = $this->store->putIfAbsent($key, $context->packageRoot, function () use ($request, $context, $payload, $tag): StoredProposal {
            [$disposition, $fragments] = $this->assess($request, $context);
            $instant = ($context->now)();
            if (!$instant instanceof \DateTimeImmutable) {
                throw new Refusal(Failure::Policy);
            }
            return new StoredProposal(
                $tag, $disposition, $instant->setTimezone(new \DateTimeZone('UTC'))->format('Y-m-d\TH:i:s.u\Z'),
                $disposition->keepsPayload() ? $payload : null,
                $fragments,
            );
        });
        if (!hash_equals($stored->tag, $tag)) {
            throw new Refusal(Failure::Conflict);
        }
        return $stored;
    }

    private function assess(ProposalRequest $request, HostContext $context): array
    {
        $policy = $context->currentPolicy();
        $target = $context->targets[$request->target['id']] ?? null;
        if ($request->base !== $context->baseSha || !$target instanceof Target ||
            $request->target['revision'] !== $target->revision) {
            return [Disposition::Rejected, []];
        }

        $decisive = false;
        $missingCustody = false;
        $denied = false;
        $unknown = false;
        $retained = [];
        foreach ($request->sources as $ref => $source) {
            $artifact = $context->sources[$ref] ?? null;
            if (!$artifact instanceof Artifact || $artifact->sha256 !== $source['sha256']) {
                return [Disposition::Rejected, []];
            }
            $retain = $source['retention'] === 'retain';
            $operations = $retain ? [UseRight::Retain, UseRight::Inspect] : [UseRight::Reference];
            foreach ($operations as $operation) {
                $decision = $policy->decide($ref, $operation);
                $denied = $denied || $decision === Decision::Deny;
                $unknown = $unknown || $decision === null;
            }
            if ($source['role'] === 'indispensable') {
                $decisive = true;
                $missingCustody = $missingCustody || !$retain || $artifact->path === null;
            }
            if ($retain) {
                $retained[$ref] = $artifact;
            }
        }
        if ($unknown) {
            throw new Refusal(Failure::Policy);
        }
        if ($denied) {
            return [Disposition::Rejected, []];
        }

        try {
            $record = fields($this->codec->decode(ArtifactReader::read($context->packageRoot, $target->record)),
                ['id', 'revision', 'kind', 'value', 'unit']);
            if ($record['id'] !== $request->target['id'] || $record['revision'] !== $target->revision ||
                $record['kind'] !== 'measurement' || $record['unit'] !== $request->change['unit']) {
                throw new InvalidArtifact();
            }
            measurementToken($record['value']);
            if ($missingCustody) {
                return [Disposition::Hold, []];
            }
            $fragments = [];
            foreach ($retained as $ref => $artifact) {
                $fragments[$ref] = base64_encode(ArtifactReader::read($context->packageRoot, $artifact));
            }
            return [$decisive ? Disposition::Received : Disposition::NeedsQualification, $fragments];
        } catch (InvalidArtifact | Refusal | JsonCodecException) {
            return [Disposition::Rejected, []];
        }
    }
}

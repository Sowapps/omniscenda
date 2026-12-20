<?php
declare(strict_types=1);

namespace Omniscenda\Knowledge;

use stdClass;
use Throwable;
use Omniscenda\Json\JsonNumber;

final readonly class KnowledgeService implements ReadService
{
    public function __construct(private JsonCodec $codec) {}

    public function handle(mixed $request, HostContext $context): array
    {
        try {
            $read = ReadRequest::from($request);
            $context->verifyPolicy();
            if ($read->snapshot !== $context->snapshot || !in_array($read->target, $context->targets, true)) {
                throw new Refusal(Failure::Unknown);
            }
            $package = Package::load($context, $this->codec);
            $root = $package->record($read->target);
            $binding = $package->binding($root->id);
            $projection = $read->operation === 'get_knowledge'
                ? $this->knowledge($package, $root, $read->depth)
                : $this->citationResult($package, $root);

            return [
                'contract' => ReadRequest::CONTRACT, 'status' => 'ok',
                'result' => [
                    'snapshot' => $read->snapshot, 'target' => $root->id, 'revision' => $binding->revision,
                    'provenance' => [
                        'manifest_sha256' => $context->manifestSha256,
                        'record_sha256' => $binding->sha256,
                        'policy_revision' => $context->policyRevision,
                    ],
                    ...$projection,
                ],
                'error' => null,
            ];
        } catch (Refusal $error) {
            return $error->failure->response();
        } catch (Throwable) {
            return Failure::Internal->response();
        }
    }

    private function citationResult(Package $package, stdClass $root): array
    {
        if ($root->kind !== 'constituent') {
            throw new Refusal(Failure::Unknown);
        }
        $citation = $this->citation($package, $root, true);
        $exact = $citation['status'] === 'exact';
        return [
            'citation' => $citation, 'answerability' => $exact ? 'supported' : 'abstain',
            'omissions' => $exact ? [] : ['reference_only'],
        ];
    }

    private function citation(Package $package, stdClass $line, bool $quote): array
    {
        $package->scope($line);
        $edition = $package->edition($line);
        $revision = $package->requireUse($line->id, Operation::Reference);
        $editionRevision = $package->requireUse($edition->id, Operation::Reference);
        if ($quote && ($edition->data->availability ?? null) === 'retained') {
            $package->requireUse($line->id, Operation::Quote);
            $package->requireUse($edition->id, Operation::Quote);
        }
        $passage = $package->passage($line, $edition);
        $citation = [
            'constituent_id' => $line->id, 'edition_id' => $edition->id,
            'revision' => $revision, 'edition_revision' => $editionRevision,
        ];
        foreach (['work', 'edition', 'issued_at', 'origin_locator'] as $field) {
            $value = $edition->data->$field ?? null;
            if (!Text::nonblank($value)) {
                throw new Refusal(Failure::Integrity);
            }
            $citation[$field] = $value;
        }
        Package::timestamp($citation['issued_at']);
        $citation += [
            'locator' => $line->data->locator, 'language' => $line->language, 'sha256' => $line->data->sha256,
            'resolved_line' => $passage === null ? null : $line->data->line,
            'status' => $passage === null ? 'reference_only' : 'exact',
        ];
        if ($quote) {
            $citation['quote'] = $passage;
        }
        return $citation;
    }

    private function knowledge(Package $package, stdClass $root, int $depth): array
    {
        $package->requireUse($root->id, Operation::Display);
        // A claim's display grant alone cannot clear its required dependencies,
        // even when a shallow request leaves those dependencies out of the result.
        if ($root->kind === 'claim') {
            $line = $package->support($root);
            foreach ([$package->scope($root), $line, $package->edition($line)] as $dependency) {
                $package->requireUse($dependency->id, Operation::Display);
            }
        }

        $queue = [$root];
        $depths = [$root->id => 0];
        $records = $edges = $citations = $omissions = [];
        for ($index = 0; $index < count($queue); $index++) {
            $record = $queue[$index];
            $id = $record->id;
            $level = $depths[$id];
            $records[] = [
                'id' => $id, 'revision' => $package->requireUse($id, Operation::Display),
                'kind' => $record->kind, 'depth' => $level,
                'label' => $record->label, 'language' => $record->language,
            ];
            $related = match ($record->kind) {
                'claim' => ['scope' => $package->scope($record), 'support' => $package->support($record)],
                'constituent' => ['scope' => $package->scope($record), 'edition' => $package->edition($record)],
                default => [],
            };
            foreach ($related as $role => $child) {
                if ($level < $depth && !isset($depths[$child->id])) {
                    $depths[$child->id] = $level + 1;
                    $queue[] = $child;
                }
                $edges[] = ['source' => $id, 'role' => $role, 'target' => $child->id];
            }
        }
        $edges = array_values(array_filter($edges, static fn (array $edge): bool => isset($depths[$edge['target']])));
        foreach ($queue as $record) {
            if ($record->kind === 'constituent' && isset($depths[$package->edition($record)->id])) {
                $citation = $this->citation($package, $record, false);
                $citations[$record->id] = $citation;
                if ($citation['status'] === 'reference_only') {
                    $omissions[] = 'reference_only';
                }
            }
        }

        $answerability = 'not_applicable';
        $answer = null;
        if ($root->kind === 'claim') {
            $answerability = 'abstain';
            $support = $package->support($root);
            if ($depth === 0) {
                $omissions[] = 'claim_scope_outside_depth';
            } elseif (($citations[$support->id]['status'] ?? null) !== 'exact') {
                $omissions[] = 'decisive_support_unavailable_or_unestablished';
            } else {
                $package->requireUse($support->id, Operation::Inspect);
                $package->requireUse($package->edition($support)->id, Operation::Inspect);
                $answerability = 'supported';
                $answer = $this->answer($root->data->reported_answer ?? null);
            }
        }
        sort($omissions, SORT_STRING);
        return [
            'max_depth' => $depth, 'records' => $records, 'dependencies' => $edges,
            'citations' => array_values($citations), 'omissions' => $omissions,
            'answerability' => $answerability, 'answer' => $answer,
        ];
    }

    private function answer(mixed $value): string|stdClass
    {
        if (Text::nonblank($value)) {
            return $value;
        }
        if (!$value instanceof stdClass || !Text::nonblank($value->unit ?? null)) {
            throw new Refusal(Failure::Integrity);
        }
        $fields = ['unit' => $value->unit];
        foreach (['reading', 'serial', 'uncertainty'] as $field) {
            $number = $value->$field ?? null;
            if (!is_int($number) && !$number instanceof JsonNumber) {
                throw new Refusal(Failure::Integrity);
            }
            $fields[$field] = $number;
        }
        return (object) $fields;
    }
}

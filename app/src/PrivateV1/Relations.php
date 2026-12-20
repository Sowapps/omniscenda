<?php

declare(strict_types=1);

namespace App\PrivateV1;

final class Relations
{
    private const INVERSE_KINDS = [
        'is_a' => 'has_subtype',
        'instance_of' => 'has_instance',
        'part_of' => 'has_part',
        'uses' => 'used_by',
        'located_in' => 'location_of',
        'took_part_in' => 'had_participant',
        'about' => 'subject_of',
        'created_by' => 'created',
        'occurred_on' => 'date_of_occurrence',
        'includes' => 'included_in',
        'performed_by' => 'performed',
        'recorded_as' => 'recording_of',
        'issued_on' => 'date_of_issue',
        'member_of' => 'has_member',
        'related_to' => 'related_to',
    ];

    /** Connect an already public list with one article per stable ID. */
    public static function connect(array $articles): array
    {
        $indexById = [];
        foreach ($articles as $index => $article) {
            $id = $article['id'] ?? null;
            if (is_string($id) && $id !== '') {
                $indexById[$id] ??= $index;
            }
        }

        $inverseKinds = self::INVERSE_KINDS + array_flip(self::INVERSE_KINDS);
        $direct = [];
        $inverse = [];
        foreach ($articles as $index => $article) {
            $source = $article['id'] ?? null;
            $relations = $article['relations'] ?? null;
            if (!is_string($source) || $source === '' || !is_array($relations)) {
                continue;
            }

            foreach ($relations as $relation) {
                if (!is_array($relation)) {
                    continue;
                }
                $kind = $relation['kind'] ?? null;
                $target = $relation['target'] ?? null;
                if (!is_string($kind) || !is_string($target) || !isset($indexById[$target])) {
                    continue;
                }

                $kind = strtolower(str_replace([' ', '-'], '_', trim($kind)));
                $inverseKind = $inverseKinds[$kind] ?? null;
                if ($inverseKind === null) {
                    continue;
                }

                $key = $kind . ':' . $target;
                if (($direct[$index][$key]['label'] ?? '') !== '') {
                    continue;
                }

                $label = $relation['label'] ?? null;
                $direct[$index][$key] = [
                    'kind' => $kind,
                    'target' => $target,
                    'label' => is_string($label) ? trim($label) : '',
                ];

                // The reader can render the inverse kind in its own language.
                $inverse[$indexById[$target]][$inverseKind . ':' . $source] = [
                    'kind' => $inverseKind,
                    'target' => $source,
                    'label' => '',
                ];
            }
        }

        foreach ($articles as $index => $article) {
            // An explicit reciprocal relation retains its public label and position.
            $edges = ($direct[$index] ?? []) + ($inverse[$index] ?? []);
            foreach ($edges as $edge) {
                $target = $edge['target'];
                if ($edge['kind'] !== 'related_to') {
                    unset($edges['related_to:' . $target]);
                }
                if ($edge['kind'] === 'has_part') {
                    unset($edges['includes:' . $target]);
                } elseif ($edge['kind'] === 'part_of') {
                    unset($edges['included_in:' . $target]);
                }
            }
            $articles[$index]['relations'] = array_values($edges);
        }

        return $articles;
    }
}

<?php

declare(strict_types=1);

namespace App\PrivateV1;

final class Citations
{
    /** Scope a readable article to independent, explicitly supported selections only. */
    public static function forExtract(array $visible, array $original): ?array
    {
        if (!self::allowsProjection($original['policy'] ?? null, true)) {
            return null;
        }
        $allowed = [];
        $seen = [];
        foreach ($original['sources'] as $source) {
            $id = $source['id'] ?? null;
            if (!is_string($id) || isset($seen[$id])) {
                return null;
            }
            $seen[$id] = true;
            if (self::allowsProjection($source['policy'] ?? null, true)) {
                $allowed[$id] = true;
            }
        }
        $visible['sources'] = array_values(array_filter($visible['sources'],
            static fn(array $source): bool => isset($allowed[$source['id']])));
        $ids = array_column($visible['sources'], 'id');
        $supported = static fn(array $refs): bool => $refs !== [] && !array_diff($refs, $ids);
        if (!$supported($visible['_leadRefs'] ?? [])) {
            $visible['lead'] = '';
            unset($visible['_leadRefs']);
        }
        // Sections have individual anchors. Facts are exported together.
        $visible['sections'] = array_values(array_filter($visible['sections'],
            static fn(array $row): bool => $supported($row['refs'] ?? [])));
        foreach ($visible['facts'] as $row) {
            // Partial extracts omit relations, so linked facts lose their subject.
            if (isset($row['target']) || !$supported($row['refs'] ?? [])) {
                $visible['facts'] = [];
                break;
            }
        }
        $visible['relations'] = [];
        return $visible['lead'] !== '' || $visible['facts'] || $visible['sections'] ? $visible : null;
    }

    /** Return the authorized internal article for PublicRead, or null if reuse is denied. */
    public static function project(array $article, bool $export): ?array
    {
        if (!self::allowsProjection($article['policy'] ?? null, $export)
            || !is_array($article['sources'] ?? null)) {
            return null;
        }

        $sources = [];
        $unavailable = [];
        foreach ($article['sources'] as $key => $source) {
            $researchCase = $source['researchCase'] ?? null;
            $added = is_string($researchCase) && trim($researchCase) !== '';
            if (!is_array($source) || ($source['held'] ?? false) !== false
                || ($source['researchHeld'] ?? false) !== false
                || !self::allowsProjection($source['policy'] ?? null, $export)
                || ($added && array_key_exists('allowed', $source) && $source['allowed'] !== true)) {
                // The lead can depend on any original. Research sources only support cited additions.
                if (!$added) {
                    return null;
                }
                if (is_string($source['id'] ?? null)) {
                    $unavailable[$source['id']] = true;
                }
                continue;
            }

            if (array_key_exists('quote', $source)
                && !ReusePolicy::allows($source['policy'], 'visitor', 'quote')) {
                unset($source['quote']);
            }
            unset($source['policy'], $source['researchCase'], $source['researchHeld'], $source['publicationCase']);
            $sources[$key] = $source;
        }

        if (count($sources) !== count($article['sources'])) {
            // Removing one duplicate must never make an ambiguous citation usable.
            $ambiguous = [];
            foreach ($sources as $key => $source) {
                if (is_string($source['id'] ?? null) && isset($unavailable[$source['id']])) {
                    $ambiguous[$source['id']] = true;
                    unset($sources[$key]);
                }
            }
            $unavailable = array_diff_key($unavailable, $ambiguous);
            if (array_is_list($article['sources'])) {
                $sources = array_values($sources);
            }
            foreach (['facts', 'sections'] as $field) {
                if (is_array($article[$field] ?? null) && array_is_list($article[$field])) {
                    $article[$field] = self::retainSupported($article[$field], $unavailable);
                }
            }
        }

        foreach ($article['facts'] ?? [] as $fact) {
            $value = $fact['value'] ?? null;
            if (is_string($value) && preg_match('/^(\d{4})-(\d{2})-(\d{2})$/D', $value, $parts)
                && !checkdate((int)$parts[2], (int)$parts[3], (int)$parts[1])) {
                return null;
            }
        }
        unset($article['policy'], $article['quote']);

        return array_replace($article, ['sources' => $sources]);
    }

    private static function retainSupported(array $rows, array $unavailable): array
    {
        $retained = [];
        foreach ($rows as $row) {
            $refs = $row['refs'] ?? null;
            if (is_array($refs) && array_is_list($refs) && $refs !== []) {
                $refs = array_values(array_filter(
                    $refs,
                    static fn(mixed $id): bool => !is_string($id) || !isset($unavailable[$id]),
                ));
                if ($refs === []) {
                    continue;
                }
                $row['refs'] = $refs;
            }
            $retained[] = $row;
        }
        return $retained;
    }

    private static function allowsProjection(mixed $policy, bool $export): bool
    {
        return is_array($policy)
            && ReusePolicy::allows($policy, 'visitor', 'read')
            && ReusePolicy::allows($policy, 'visitor', 'reference')
            && (!$export || ReusePolicy::allows($policy, 'visitor', 'export'));
    }
}

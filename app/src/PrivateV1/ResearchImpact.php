<?php

declare(strict_types=1);

namespace App\PrivateV1;

final class ResearchImpact
{
    /**
     * Simulate an online source hold against the current visitor view.
     * Call inside the caller's Store transaction. The state is never changed.
     * Counts concern currently visible facts on articles directly affected by this hold.
     *
     * @return array{affected: list<string>, hidden: list<string>, removedFacts: int, retainedFacts: int}
     */
    public static function preview(array $state, string $url): array
    {
        $result = ['affected' => [], 'hidden' => [], 'removedFacts' => 0, 'retainedFacts' => 0];
        $target = PageAdmission::urlKey($url);
        if ($target === '') {
            return $result;
        }

        $catalog = PageAdmission::catalog($state);
        $held = $catalog;
        $placements = [];
        foreach ($catalog as $id => $row) {
            foreach ($row['sources'] ?? [] as $key => $source) {
                if (PageAdmission::urlKey($source['url'] ?? null) === $target) {
                    $held[$id]['sources'][$key]['held'] = true;
                    $placements[$id] = true;
                }
            }
        }
        if ($placements === []) {
            return $result;
        }

        // Admission already enforces other restrictions. Apply the simulated hold
        // to the eligible inputs so Citations can preserve independent support.
        $before = self::view($catalog);
        $after = self::view($held);
        foreach (array_intersect_key($before, $placements) as $id => $article) {
            $remaining = $after[$id] ?? null;
            if ($remaining !== null && $article['sources'] === $remaining['sources']
                && $article['facts'] === $remaining['facts'] && $article['sections'] === $remaining['sections']) {
                continue;
            }
            $result['affected'][] = $article['id'];
            if ($remaining === null) {
                $result['hidden'][] = $article['id'];
            }
            $retained = count($remaining['facts'] ?? []);
            $result['removedFacts'] += count($article['facts']) - $retained;
            $result['retainedFacts'] += $retained;
        }

        sort($result['affected'], SORT_STRING);
        sort($result['hidden'], SORT_STRING);
        return $result;
    }

    private static function view(array $catalog): array
    {
        $rows = [];
        foreach ($catalog as $id => $row) {
            if (!is_array($row) || ($row['id'] ?? null) !== (string)$id
                || ($row['published'] ?? null) !== true || ($row['allowed'] ?? null) !== true
                || ($row['kind'] ?? null) !== 'subject') {
                continue;
            }
            $article = Citations::project($row, false);
            if ($article !== null) {
                $rows[] = $article;
            }
        }
        return Subject::index(PublicRead::project($rows));
    }

    /** Match the online identity used by PageAdmission for catalogue-wide holds. */
    public static function sameOriginal(string $a, string $b): bool
    {
        return $a === $b || (PageAdmission::urlKey($a) !== '' && PageAdmission::urlKey($a) === PageAdmission::urlKey($b));
    }
}

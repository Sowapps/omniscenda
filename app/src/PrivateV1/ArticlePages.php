<?php

declare(strict_types=1);

namespace App\PrivateV1;

final class ArticlePages
{
    private const MCCARTNEY = 'osdemo-022';
    private const DISCOGRAPHY = 'osdemo-024';
    // The pilot has no typed release IDs on its facts. Each reviewed association
    // binds a discography citation and date to one album ID and album revision.
    // Recheck those inputs in the current projection after a discography edit.
    private const PILOT_RELEASES = [
        'osdemo-031' => ['ref' => 'm1', 'catalogue' => 'mccartney', 'date' => '1970-04-17', 'revision' => 1],
        'osdemo-032' => ['ref' => 'm2', 'catalogue' => 'mccartney-ii', 'date' => '1980-05-16', 'revision' => 1],
        'osdemo-033' => ['ref' => 'm3', 'catalogue' => 'mccartney-iii', 'date' => '2020-12-18', 'revision' => 1],
    ];

    private const INCLUSIONS = [
        self::MCCARTNEY => ['key' => 'biographie', 'target' => 'osdemo-023'],
        'osdemo-001' => ['key' => 'history', 'target' => 'osdemo-015'],
        'osdemo-019' => ['key' => 'extinction', 'target' => 'osdemo-020'],
    ];

    /** Build an authoring document from one already authorized, localized snapshot. */
    public static function document(array $article, array $articles, string $lang): array
    {
        $id = $article['id'];
        // Field providers read the caller's localized projection. Keys and
        // selectors stay stable across translations and fallback.
        $body = [
            [
                'key' => 'introduction',
                'kind' => 'paragraph',
                'source' => ['provider' => 'knowledge.field', 'field' => 'lead'],
            ],
            ['key' => 'sections', 'kind' => 'sections', 'source' => ['provider' => 'knowledge.sections']],
            ['key' => 'facts', 'kind' => 'facts', 'source' => ['provider' => 'knowledge.facts']],
        ];
        if (self::hasTimeline($article)) {
            $body[] = ['key' => 'timeline', 'kind' => 'timeline', 'source' => ['provider' => 'knowledge.timeline']];
        }

        // These explicit host-to-child choices never follow reciprocal links.
        $inclusion = self::INCLUSIONS[$id] ?? null;
        if ($inclusion !== null && self::related($article, $articles, 'subject_of', $inclusion['target']) !== null) {
            $body[] = [
                'key' => $inclusion['key'],
                'kind' => 'include_page',
                'source' => [
                    'provider' => 'knowledge.related_page',
                    'relation' => 'subject_of',
                    'target_id' => $inclusion['target'],
                    'page_role' => 'article',
                ],
                'select' => ['parts' => ['title', 'body']],
                'display' => ['heading' => 'source_title', 'original_link' => true],
            ];
        }

        $discography = $id === self::MCCARTNEY
            ? self::related($article, $articles, 'subject_of', self::DISCOGRAPHY)
            : null;
        if ($discography !== null && self::releases($discography, $articles) !== []) {
            $body[] = [
                'key' => 'discographie',
                'kind' => 'list',
                'source' => [
                    'provider' => 'knowledge.related_collection',
                    'relation' => 'subject_of',
                    'target_id' => self::DISCOGRAPHY,
                    'collection' => 'releases',
                ],
                'select' => [
                    'fields' => ['release_date', 'title', 'record_type'],
                    'order' => [['field' => 'release_date', 'direction' => 'ascending']],
                ],
                'display' => ['heading' => 'source_title', 'scope_note' => true, 'original_link' => true],
            ];
        }

        return [
            'schema_version' => 1,
            'page_id' => $id,
            'revision' => $article['revision'],
            'purpose' => 'article',
            'subject' => ['provider' => 'knowledge.record', 'id' => $id],
            'title' => ['provider' => 'knowledge.field', 'field' => 'title'],
            'body' => $body,
        ];
    }

    /** References in each row are local to the supplied discography revision. */
    public static function releases(array $discography, array $articles): array
    {
        $id = $discography['id'];
        $current = $articles[$id] ?? $discography;
        if ($current['id'] !== $id || $current['revision'] !== $discography['revision']) {
            return [];
        }
        if ($id !== self::DISCOGRAPHY) {
            return self::unmappedReleases($discography);
        }
        if (!isset($articles[$id])) {
            return [];
        }

        $rows = [];
        $discography = $current;
        $sources = array_column($discography['sources'], 'url', 'id');
        foreach (self::PILOT_RELEASES as $id => $mapping) {
            $url = 'https://www.paulmccartney.com/discography/albums/' . $mapping['catalogue'];
            $ref = $mapping['ref'];
            if (($sources[$ref] ?? null) !== $url) {
                continue;
            }
            $facts = self::matchingDates($discography, $mapping['date'], [$ref]);
            if (count($facts) !== 1 || ($facts[0]['presentation'] ?? 'release') !== 'release'
                || ($facts[0]['target'] ?? $id) !== $id
                || array_diff($facts[0]['refs'], array_keys($sources)) !== []) {
                continue;
            }
            $fact = $facts[0];
            $album = self::related($discography, $articles, 'includes', $id);
            if ($album !== null && $album['revision'] === $mapping['revision']) {
                $albumSources = array_column($album['sources'], 'url', 'id');
                $albumRefs = array_keys($albumSources, $url, true);
                $albumFacts = self::matchingDates($album, $mapping['date'], $albumRefs);
                if (count($albumFacts) === 1 && !isset($albumFacts[0]['target'])
                    && array_diff($albumFacts[0]['refs'], array_keys($albumSources)) === []) {
                    $rows[$id] = self::releaseRow($fact, $mapping['date'], $album);
                    continue;
                }
            }
            $rows[$id] = self::releaseRow($fact, $mapping['date'], null);
        }

        ksort($rows, SORT_STRING);
        usort($rows, static fn(array $left, array $right): int => strcmp($left['release_date'], $right['release_date']));
        return $rows;
    }

    private static function related(array $article, array $articles, string $relation, string $id): ?array
    {
        $target = $articles[$id] ?? null;
        if (($target['id'] ?? null) !== $id || $article['id'] === $id) {
            return null;
        }
        $matches = array_filter(
            $article['relations'],
            static fn(array $edge): bool => $edge['kind'] === $relation && $edge['target'] === $id,
        );
        return count($matches) === 1 ? $target : null;
    }

    private static function matchingDates(array $article, string $date, array $refs): array
    {
        return array_values(array_filter(
            $article['facts'],
            static fn(array $fact): bool => $fact['status'] === 'documented'
                && $fact['value'] === $date && array_intersect($fact['refs'], $refs) !== [],
        ));
    }

    private static function unmappedReleases(array $discography): array
    {
        $rows = [];
        foreach ($discography['facts'] as $fact) {
            if (($fact['presentation'] ?? null) !== 'release' || $fact['refs'] === []) {
                continue;
            }
            $date = self::calendarDate($fact['value'], true);
            if (($fact['status'] === 'documented' && $date !== null)
                || ($fact['status'] === 'unknown' && $fact['value'] === null)) {
                $rows[] = self::releaseRow($fact, $date, null);
            }
        }
        usort($rows, static fn(array $left, array $right): int =>
            strcmp($left['release_date'] ?? '9999-12-32', $right['release_date'] ?? '9999-12-32'));
        return $rows;
    }

    private static function releaseRow(array $fact, ?string $date, ?array $album): array
    {
        return [
            'title' => $album['title'] ?? $fact['label'],
            'release_date' => $date,
            'record_type' => $album['type'] ?? null,
            'target' => $album['id'] ?? null,
            'refs' => $fact['refs'],
        ];
    }

    private static function hasTimeline(array $article): bool
    {
        foreach ($article['facts'] as $fact) {
            $presentation = $fact['presentation'] ?? null;
            if ($presentation !== 'release' && $fact['status'] !== 'unknown' && $fact['refs'] !== []
                && self::calendarDate($fact['value'], $presentation === 'year') !== null) {
                return true;
            }
        }
        return false;
    }

    private static function calendarDate(mixed $value, bool $allowYear): ?string
    {
        if ($allowYear && (is_int($value) || is_string($value))
            && preg_match('/\A[0-9]{4}\z/', (string)$value) && (int)$value !== 0) {
            return (string)$value;
        }
        if (!is_string($value) || !preg_match('/\A([0-9]{4})-([0-9]{2})(?:-([0-9]{2}))?\z/', $value, $parts)) {
            return null;
        }
        return checkdate((int)$parts[2], (int)($parts[3] ?? 1), (int)$parts[1]) ? $value : null;
    }
}

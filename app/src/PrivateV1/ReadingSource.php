<?php

declare(strict_types=1);

namespace App\PrivateV1;

/** Source editions and citation context for the current visitor catalogue. */
final class ReadingSource
{
    public static function index(array $state, string $lang): array
    {
        $catalog = PageAdmission::catalog($state);
        ksort($catalog, SORT_STRING);

        $index = [];
        $credits = [];
        foreach (Visitor::project($catalog, $lang, false) as $article) {
            $articleId = $article['id'];
            $revision = $article['revision'];
            $stored = $catalog[$articleId]['sources'];
            foreach ($stored as $record) {
                if (($record['researchHeld'] ?? false) !== false && empty($record['researchCase'])) {
                    // A held source can also support the article's title or lead.
                    continue 2;
                }
            }
            $stored = array_column($stored, null, 'id');
            $facts = self::factsBySource($article['facts'], $article['lang']);
            $publicSources = array_column($article['sources'], null, 'id');
            ksort($publicSources, SORT_STRING);
            foreach ($publicSources as $source) {
                $sourceId = $source['id'];
                $record = $stored[$sourceId];
                $url = $source['url'];
                $citationId = rawurlencode($articleId) . ':' . $revision . ':' . rawurlencode($sourceId);
                $edition = $record['edition'] ?? null;
                $known = is_string($edition) && trim($edition) !== '';
                $fingerprint = $known && preg_match('/\A[0-9a-f]{64}\z/i', $edition) === 1;
                $editionLabel = $known && !$fingerprint ? $edition : null;
                $editionKey = $fingerprint ? strtolower($edition) : ($known ? "label\0" . $edition : '');
                $original = $url === '' ? '' : self::originalUrl($url);

                // Merge only citations of the same public original and recorded edition.
                $location = $url === '' ? $source['title'] . "\0" . $source['locator'] : $original;
                $identity = $known && $original !== ''
                    ? $original . "\0" . $editionKey
                    : rawurlencode($articleId) . ':' . rawurlencode($sourceId) . "\0" . $location
                        . "\0" . $editionKey;
                $id = hash('sha256', "reading-source\0" . $identity);
                $uses = self::uses($record['policy']);
                $index[$id] ??= [
                    'id' => $id,
                    'title' => $source['title'],
                    'url' => $url,
                    'edition' => $known ? hash('sha256', "reading-source-edition\0" . $identity) : null,
                    'attribution' => '',
                    'uses' => $uses,
                    'references' => [],
                ] + ($editionLabel === null ? [] : ['editionLabel'=>$editionLabel]);
                // A group-level use must be authorized for every visible citation.
                $index[$id]['uses'] = array_values(array_intersect($index[$id]['uses'], $uses));
                if (trim($source['attribution']) !== '') {
                    $credits[$id][$source['attribution']] = $source['attribution'];
                }
                $index[$id]['references'][] = [
                    'id' => $articleId,
                    'title' => $article['title'],
                    'sourceId' => $sourceId,
                    'locator' => $source['locator'],
                    'facts' => array_values($facts[$sourceId] ?? []),
                    'revision' => $revision,
                    'citationId' => $citationId,
                    'titleLanguage' => $article['languages']['title'],
                    'factsLanguage' => [
                        'lang' => $article['lang'],
                        'fallback' => strcasecmp($article['lang'], $lang) !== 0,
                    ],
                    'attribution' => $source['attribution'],
                ];
            }
        }
        foreach ($credits as $id => $values) {
            $index[$id]['attribution'] = implode(' · ', $values);
        }
        ksort($index, SORT_STRING);

        return $index;
    }

    private static function originalUrl(string $url): string
    {
        // The visitor projection has already validated the URL. Keep its scheme,
        // path and query, which can distinguish different publications or editions.
        $parts = parse_url($url);
        $scheme = strtolower($parts['scheme']);
        $port = $parts['port'] ?? null;
        $defaultPort = $scheme === 'https' ? 443 : 80;

        return $scheme . '://' . strtolower($parts['host'])
            . ($port === null || $port === $defaultPort ? '' : ':' . $port)
            . ($parts['path'] ?? '/')
            . (isset($parts['query']) ? '?' . $parts['query'] : '');
    }

    private static function uses(array $policy): array
    {
        return array_values(array_filter(
            ['read', 'reference', 'quote', 'export'],
            static fn(string $use): bool => ReusePolicy::allows($policy, 'visitor', $use),
        ));
    }

    private static function factsBySource(array $facts, string $lang): array
    {
        $bySource = [];
        $fr = $lang === 'fr';
        foreach ($facts as $fact) {
            $status = match ($fact['status']) {
                'estimated' => $fr ? 'Estimation' : 'Estimated',
                'disputed' => $fr ? 'Contesté' : 'Disputed',
                'unknown' => $fr ? 'Inconnu' : 'Unknown',
                'documented' => '',
            };
            $value = match ($fact['value']) {
                null => '',
                true => $fr ? 'Oui' : 'Yes',
                false => $fr ? 'Non' : 'No',
                default => (string) $fact['value'],
            };
            // Use public claim wording, never copy the source quote or a decision reason.
            $text = $fact['label'] . ($value === '' ? '' : ' — ' . $value)
                . ($status === '' ? '' : ' (' . $status . ')');
            $text = trim(preg_replace('/\s+/u', ' ', $text));
            if (mb_strlen($text, 'UTF-8') > 240) {
                continue;
            }
            foreach ($fact['refs'] as $sourceId) {
                $bySource[$sourceId][$text] = $text;
            }
        }

        return $bySource;
    }
}

<?php

declare(strict_types=1);

namespace App\PrivateV1;

/** Source editions and citation context for the current visitor catalogue. */
final class ReadingSource
{
    public static function index(array $state, string $lang): array
    {
        PageLibrary::build($state, $lang, false, $sources);
        return $sources;
    }

    /** The caller supplies only resolved pages from the reading edition. */
    public static function fromPages(array $catalog, array $pages, string $lang): array
    {
        ksort($pages, SORT_STRING);
        $index = [];
        $credits = [];
        foreach ($pages as $articleId => $page) {
            $article = $page['technical'];
            if ($article === null || !$article['sources']) {
                continue;
            }
            $stored = $catalog[$articleId]['sources'];
            foreach ($stored as $record) {
                if (($record['researchHeld'] ?? false) !== false && empty($record['researchCase'])) {
                    // A held source can also support the article's title or lead.
                    continue 2;
                }
            }
            $stored = array_column($stored, null, 'id');
            $facts = self::factsBySource($article);
            $publicSources = array_column($article['sources'], null, 'id');
            ksort($publicSources, SORT_STRING);
            foreach ($publicSources as $source) {
                $sourceId = $source['id'];
                $record = $stored[$sourceId];
                $url = $source['url'];
                // Citation anchors identify the underlying subject revision.
                $citationId = rawurlencode((string) $articleId) . ':' . $article['revision'] . ':' . rawurlencode($sourceId);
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
                    : rawurlencode((string) $articleId) . ':' . rawurlencode($sourceId) . "\0" . $location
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
                $sourceFacts = $facts[$sourceId] ?? [];
                $factLanguages = array_column($sourceFacts, 'lang');
                $languageCount = count(array_unique($factLanguages));
                $factsLang = $languageCount === 1 ? $factLanguages[0] : $article['lang'];
                $reference = [
                    'id' => $page['id'],
                    'title' => $page['title'],
                    'sourceId' => $sourceId,
                    'locator' => $source['locator'],
                    'facts' => array_column($sourceFacts, 'text'),
                    'revision' => $page['revision'],
                    'citationId' => $citationId,
                    'titleLanguage' => [
                        'lang' => $page['lang'],
                        'fallback' => strcasecmp($page['lang'], $lang) !== 0,
                    ],
                    'factsLanguage' => [
                        'lang' => $factsLang,
                        'fallback' => strcasecmp($factsLang, $lang) !== 0,
                    ],
                    'attribution' => $source['attribution'],
                ];
                // Mixed references retain the article default and supply languages in fact order.
                if ($languageCount > 1) {
                    $reference['factLanguages'] = $factLanguages;
                }
                $index[$id]['references'][] = $reference;
            }
        }
        foreach ($credits as $id => $values) {
            $index[$id]['attribution'] = implode(' · ', $values);
        }
        ksort($index, SORT_STRING);

        return $index;
    }

    /** One source cited by two groups of subjects, as if both had been read together. The first subject in order names it. */
    public static function join(array $one, array $other): array
    {
        if (strcmp($other['references'][0]['id'], $one['references'][0]['id']) < 0) {
            [$one, $other] = [$other, $one];
        }
        array_push($one['references'], ...$other['references']);
        usort($one['references'], static fn(array $a, array $b): int => strcmp($a['id'], $b['id']));
        $one['uses'] = array_values(array_intersect($one['uses'], $other['uses']));
        $credits = array_filter(array_column($one['references'], 'attribution'), static fn(string $credit): bool => trim($credit) !== '');
        $one['attribution'] = implode(' · ', array_unique($credits));
        return $one;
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

    private static function factsBySource(array $article): array
    {
        $bySource = [];
        foreach ($article['facts'] as $fact) {
            $lang = $article['lang'];
            if (isset($fact['id'])) {
                $lang = $article['languages']['fact.' . $fact['id'] . '.label']['lang'] ?? $lang;
            }
            $fr = str_starts_with($lang, 'fr');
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
                $bySource[$sourceId][$text] ??= ['text' => $text, 'lang' => $lang];
            }
        }

        return $bySource;
    }
}

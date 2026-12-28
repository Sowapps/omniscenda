<?php

declare(strict_types=1);

namespace App\PrivateV1;

/** Combine a bound SQLite editorial decision with the historical reader state in memory. */
final class ArticleOverlay
{
    /** Resolve the same technical article and paths used by R01's identifier lookup. */
    public static function origin(array $state, string $id): ?array
    {
        $origin = self::describe(self::reader($state), $id);
        if ($origin === null) {
            return null;
        }
        $origin['protectedReason'] = Research::protectedReason($state, $id);
        $row = $state['catalog'][$id];
        if (array_key_exists('_composition', $row)) {
            $origin['enrichmentBlock'] = 'A reviewed page composition requires separate review.';
        } elseif ($row['lead'] !== '' && !array_key_exists('leadRefs', $row) && $origin['references'] === []) {
            $origin['enrichmentBlock'] = 'The legacy introduction has no readable bibliography.';
        }
        if (isset($state['_bundledIllustrations'][$id]['issuedDigest'])) {
            $origin['enrichmentIllustration'] = $state['_bundledIllustrations'][$id]['issuedDigest'];
        }
        return $origin;
    }

    /** Called before the independent SQLite article maps are merged. */
    public static function merge(array $state, array $applied): array
    {
        $overlays = $applied['legacyOverlays'] ?? [];
        if ($overlays === []) {
            return $state;
        }
        if (array_intersect_key($overlays, $applied['catalog'] ?? [])
            || array_intersect_key($overlays, $applied['catalogVersions'] ?? [])) {
            throw new \RuntimeException('Ambiguous article identity.');
        }
        $state = self::reserved($state, $overlays);
        // A preparation holds the neighbours only, and gives the addresses that it computed for the whole catalogue.
        $reader = array_replace(self::reader($state), isset($applied['originPaths']) ? ['paths'=>$applied['originPaths']] : []);
        $bundle = $applied['bundle'] ?? null;
        foreach ($overlays as $key => $overlay) {
            $id = (string) $key;
            $origin = $overlay['origin'];
            $current = $overlay['current'];
            $actual = self::describe($reader, $id);
            $protected = Research::protectedReason($state, $id) !== null;
            if ($current['mode'] === 'hidden' || $actual === null || $origin['id'] !== $id
                || ($protected && ($current['founder'] ?? false) !== true)
                || $actual['fingerprint'] !== $origin['fingerprint'] || $actual['paths'] !== $origin['paths']
                || array_diff($origin['references'], $actual['references'])) {
                self::mask($state, $id);
                continue;
            }
            $base = $reader['catalog'][$id];
            $sourceIds = array_column($reader['articles'][$base['lang']][$id]['sources'], 'id');
            $head = self::revision($base, $current, $sourceIds);
            $issued = $state['_installedAdditions'][$id] ?? null;
            if ($head === null || ($issued !== null && self::ordered($issued) !==
                    self::ordered([$head, self::event($id, $current)]))) {
                self::mask($state, $id);
                continue;
            }
            $state['catalogVersions'][$id][] = $base;
            foreach ($overlay['versions'] as $edition) {
                if ($protected && ($edition['founder'] ?? false) !== true) {
                    continue;
                }
                $copy = self::revision($base, $edition, $sourceIds);
                if ($copy === null) {
                    continue;
                }
                $state['catalogVersions'][$id][] = $copy;
                $state['history'][] = self::event($id, $edition);
            }
            $state['catalog'][$id] = $head;
            $state['history'][] = self::event($id, $current);
            if ((($current['enrichment'] ?? false) === true || $current['mode'] === 'origin')
                && isset($origin['enrichmentIllustration'])
                && empty($state['bundleHolds'][$id]) && empty($state['pageBodies'][$id])) {
                // The pinned, already placed illustration is independent of the added prose.
                $entry = ($bundle ?? iterator_to_array(BundledKnowledge::some([$id=>true])))[$id] ?? [];
                $illustration = $entry['illustration'] ?? null;
                if (($illustration['issuedDigest'] ?? null) === $origin['enrichmentIllustration']
                    && $entry['article'] === $reader['raw'][$id]) {
                    $illustration['revision'] = $head['revision'];
                    $state['_bundledIllustrations'][$id] = $illustration;
                }
            }
        }
        unset($state['_installedAdditions']);
        return $state;
    }

    /** The same state, where each corrected subject keeps the address of its origin. */
    public static function reserved(array $state, array $overlays): array
    {
        foreach ($overlays as $key => $overlay) {
            self::reservePaths($state, (string) $key, $overlay['origin']['paths']);
        }
        return $state;
    }

    private static function reader(array $state): array
    {
        $catalog = PageAdmission::catalog($state);
        $articles = $paths = [];
        foreach (['fr', 'en'] as $lang) {
            $articles[$lang] = Subject::index(Visitor::project($catalog, $lang, false));
            $paths[$lang] = PagePaths::build($articles[$lang], $lang, $state['pageRegistry'][$lang] ?? [])['byId'];
        }
        return ['raw'=>$state['catalog'] ?? [], 'catalog'=>$catalog, 'articles'=>$articles, 'paths'=>$paths];
    }

    private static function describe(array $reader, string $id): ?array
    {
        $fr = $reader['articles']['fr'][$id] ?? null;
        $en = $reader['articles']['en'][$id] ?? null;
        $frPath = $reader['paths']['fr'][$id] ?? null;
        $enPath = $reader['paths']['en'][$id] ?? null;
        if ($fr === null || $en === null || $frPath === null || $enPath === null) {
            return null;
        }
        $raw = $reader['raw'][$id];
        $references = array_column($fr['sources'], 'id');
        sort($references, SORT_STRING);
        return [
            'id'=>$id, 'revision'=>$raw['revision'], 'lang'=>$raw['lang'], 'references'=>$references,
            'paths'=>['en'=>$enPath, 'fr'=>$frPath],
            'fingerprint'=>hash('sha256', json_encode(self::ordered($raw),
                JSON_THROW_ON_ERROR | JSON_PRESERVE_ZERO_FRACTION)),
        ];
    }

    private static function ordered(array $value): array
    {
        if (!array_is_list($value)) {
            ksort($value, SORT_STRING);
        }
        return array_map(static fn($item) => is_array($item) ? self::ordered($item) : $item, $value);
    }

    private static function reservePaths(array &$state, string $id, array $paths): void
    {
        foreach ($paths as $lang => $slug) {
            $registry = $state['pageRegistry'][$lang] ?? [];
            if (!isset($registry['byId'][$id]) && !in_array($slug, $registry['byId'] ?? [], true)
                && (!isset($registry['aliases'][$slug]) || $registry['aliases'][$slug] === $id)) {
                $state['pageRegistry'][$lang]['byId'][$id] = $slug;
            }
        }
    }

    private static function mask(array &$state, string $id): void
    {
        // Keep source-hold declarations in the input to PageAdmission for other articles.
        if (isset($state['catalog'][$id])) {
            $state['catalog'][$id]['published'] = false;
            $state['catalog'][$id]['allowed'] = false;
        }
        unset($state['catalogVersions'][$id]);
    }

    private static function event(string $id, array $edition): array
    {
        return ['op'=>'correct', 'id'=>$id, 'revision'=>$edition['revision'], 'at'=>$edition['at']];
    }

    private static function revision(array $base, array $edition, array $sourceIds): ?array
    {
        if ($edition['revision'] <= $base['revision']) {
            return null;
        }
        $article = $base;
        $article['revision'] = $edition['revision'];
        if ($edition['mode'] === 'corrected') {
            $change = $edition['article'];
            if (($change['id'] ?? null) !== $base['id'] || ($change['revision'] ?? null) !== $edition['revision']
                || ($change['lang'] ?? null) !== $base['lang']) {
                return null;
            }
            $ids = array_column($change['sources'], 'id');
            if ($ids === [] || array_intersect($ids, array_column($base['sources'], 'id'))) {
                return null;
            }
            if (($edition['enrichment'] ?? false) === true) {
                if (!self::appendEnrichment($article, $change, $sourceIds, ($edition['extendIntro'] ?? false) === true)) {
                    return null;
                }
            } else {
                // Older projections without leadRefs used the correction's bibliography.
                $leadRefs = array_key_exists('leadRefs', $change) ? $change['leadRefs'] : $ids;
                if (!is_array($leadRefs) || !array_is_list($leadRefs)
                    || ($change['lead'] !== '' && $leadRefs === [])) {
                    return null;
                }
                foreach ($leadRefs as $ref) {
                    if (!is_string($ref) || !in_array($ref, $ids, true)) {
                        return null;
                    }
                }
                if (count($leadRefs) !== count(array_unique($leadRefs))) {
                    return null;
                }
                $article['lead'] = $change['lead'];
                $article['leadRefs'] = $leadRefs;
                $article['sections'] = $change['sections'];
                $article['facts'] = $change['facts'];
                $article['variants'] = array_intersect_key($base['variants'] ?? [], ['title'=>true]);
            }
            $article['policy']['export'] = $base['policy']['export'] && $change['policy']['export'];
            array_push($article['sources'], ...$change['sources']);
        } elseif ($edition['mode'] !== 'origin') {
            return null;
        }
        // Only carry forward variants of fields copied verbatim from the base revision.
        foreach ($article['variants'] ?? [] as $field => $variants) {
            if (!is_array($variants) || !array_is_list($variants)) {
                continue;
            }
            $article['variants'][$field] = array_map(static function ($variant) use ($base, $edition) {
                if (($variant['revision'] ?? null) === $base['revision']) {
                    $variant['revision'] = $edition['revision'];
                }
                return $variant;
            }, $variants);
        }
        return $article;
    }

    private static function appendEnrichment(array &$article, array $change, array $sourceIds, bool $extendIntro): bool
    {
        if (array_key_exists('_composition', $article) || $change['sections'] === []) {
            return false;
        }
        // Check the delta with the same citation and section filters as the reader.
        $delta = array_replace($change, ['relations'=>[], 'facts'=>[]]);
        if ($extendIntro) {
            $lead = is_string($delta['lead'] ?? null) ? preg_replace('/\A\s+|\s+\z/u', '', $delta['lead']) : null;
            $refs = $delta['leadRefs'] ?? null;
            if ($lead === null || $lead === '' || !is_array($refs) || !array_is_list($refs)
                || $refs === [] || count(array_filter($refs, 'is_string')) !== count($refs)
                || count(array_unique($refs)) !== count($refs)) {
                return false;
            }
            $delta['lead'] = $lead;
        } else {
            $delta['lead'] = '';
        }
        $visible = Visitor::project([$delta['id']=>$delta], $delta['lang'], false)[0] ?? null;
        if ($visible === null || count($visible['sections']) !== count($delta['sections'])
            || count($visible['sources']) !== count($delta['sources'])) {
            return false;
        }
        $keys = [];
        $ids = [];
        foreach ($article['sections'] as $part) {
            if (is_string($part['heading'] ?? null) && is_string($part['text'] ?? null)) {
                $keys[Visitor::sectionKey($part)] = true;
            }
            if (is_string($part['id'] ?? null)) {
                $ids[$part['id']] = true;
            }
        }
        foreach ($delta['sections'] as $part) {
            $key = Visitor::sectionKey($part);
            if (isset($keys[$key]) || (isset($part['id']) && isset($ids[$part['id']]))) {
                return false;
            }
            $keys[$key] = true;
            if (isset($part['id'])) {
                $ids[$part['id']] = true;
            }
        }
        if ($article['lead'] !== '' && !array_key_exists('leadRefs', $article)) {
            if ($sourceIds === []) {
                return false;
            }
            $article['leadRefs'] = $sourceIds;
        }
        if ($extendIntro) {
            $normalize = static fn(string $text): string => trim(mb_strtolower(preg_replace('/\s+/u', ' ', $text)));
            if (str_contains(' ' . $normalize($article['lead']) . ' ', ' ' . $normalize($delta['lead']) . ' ')) {
                return false;
            }
            $leadRefs = $article['lead'] === '' ? [] : $article['leadRefs'];
            $article['lead'] = ltrim(preg_replace('/\s+\z/u', '', $article['lead']) . ' ' . $delta['lead'], ' ');
            $article['leadRefs'] = array_values(array_unique([...$leadRefs, ...$delta['leadRefs']]));
            unset($article['variants']['lead']);
        }
        array_push($article['sections'], ...$delta['sections']);
        return true;
    }
}

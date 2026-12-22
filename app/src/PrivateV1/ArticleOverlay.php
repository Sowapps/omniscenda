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
        return $origin === null ? null : $origin + ['protectedReason'=>Research::protectedReason($state, $id)];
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
        foreach ($overlays as $key => $overlay) {
            self::reservePaths($state, (string) $key, $overlay['origin']['paths']);
        }
        $reader = self::reader($state);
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
            $head = self::revision($base, $current);
            if ($head === null) {
                self::mask($state, $id);
                continue;
            }
            $state['catalogVersions'][$id][] = $base;
            foreach ($overlay['versions'] as $edition) {
                if ($protected && ($edition['founder'] ?? false) !== true) {
                    continue;
                }
                $copy = self::revision($base, $edition);
                if ($copy === null) {
                    continue;
                }
                $state['catalogVersions'][$id][] = $copy;
                $state['history'][] = self::event($id, $edition);
            }
            $state['catalog'][$id] = $head;
            $state['history'][] = self::event($id, $current);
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

    private static function revision(array $base, array $edition): ?array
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
            $article['policy']['export'] = $base['policy']['export'] && $change['policy']['export'];
            array_push($article['sources'], ...$change['sources']);
            $article['variants'] = array_intersect_key($base['variants'] ?? [], ['title'=>true]);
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
}

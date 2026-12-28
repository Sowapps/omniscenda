<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DomainException;

/** Resolve the selected revisions inside today's composed reader. */
final class ReadingHistoryImpact
{
    public static function compare(
        array $state, array $current, string $lang, string $id, array $before, array $after,
        array $beforeOmissions, array $afterOmissions, ?array $paths = null,
    ): array {
        $requested = strtolower($lang);
        $lang = substr($requested, 0, 2);
        $omitted = $beforeOmissions + $afterOmissions;
        // Compare only surviving pairs in incomplete collections. Absence of
        // an archived field is not evidence that an inclusion gained content.
        foreach (array_intersect(['sections', 'facts'], array_keys($omitted)) as $collection) {
            $matches = ReadingHistoryFields::acrossRevisions(
                $before[$id][$collection], $after[$id][$collection], $current[$id][$collection], $collection
            );
            $before[$id][$collection] = array_values(array_intersect_key($before[$id][$collection], $matches));
            $after[$id][$collection] = array_values(array_intersect_key($after[$id][$collection], array_flip($matches)));
        }
        if (isset($omitted['lead'])) {
            $before[$id]['lead'] = $after[$id]['lead'] = '';
        }
        if (isset($omitted['sources'])) {
            $common = array_fill_keys(array_intersect(array_column($before[$id]['sources'], 'id'),
                array_column($after[$id]['sources'], 'id')), true);
            $retained = static fn(array $sources): array =>
                array_values(array_filter($sources, static fn(array $source): bool => isset($common[$source['id']])));
            $before[$id]['sources'] = $retained($before[$id]['sources']);
            $after[$id]['sources'] = $retained($after[$id]['sources']);
        }

        if ($paths === null) {
            $canonical = $requested === $lang ? $current
                : Subject::index(Visitor::project(PageAdmission::catalog($state), $lang, false));
            $paths = PagePaths::build($canonical, $lang, $state['pageRegistry'][$lang] ?? []);
        }
        // The caller can hold the neighbours of this subject only. A group of homonyms never holds a part of another page.
        $groups = array_filter($paths['groups'], static fn(array $group): bool => array_all($group['members'], static fn(string $member): bool => isset($current[$member])));
        $compositions = PageComposition::prepare(PageAdmission::catalog($state), $current,
            $state['mediaHolds'] ?? [], $lang);
        $currentDocuments = PageLibrary::documents($state, $current, $groups, $lang, $compositions);
        $oldDocuments = PageLibrary::documents($state, $before, $groups, $lang, $compositions);
        $newDocuments = PageLibrary::documents($state, $after, $groups, $lang, $compositions);
        $assets = PageLibrary::assets($state, $lang);
        $pages = [];
        $incomplete = false;
        foreach (array_keys($currentDocuments) as $parent) {
            $parent = (string)$parent;
            $slug = $paths['byId'][$parent] ?? null;
            if ($parent === $id || $slug === null) {
                continue;
            }
            $keys = self::selectionKeys($oldDocuments[$parent]['body'] ?? [])
                + self::selectionKeys($newDocuments[$parent]['body'] ?? []);
            if ($keys === []) {
                continue;
            }
            try {
                $old = PageResolver::resolve($parent, $oldDocuments, $before, $groups, $assets, $lang, false, $compositions);
                $new = PageResolver::resolve($parent, $newDocuments, $after, $groups, $assets, $lang, false, $compositions);
                $live = PageResolver::resolve($parent, $currentDocuments, $current, $groups, $assets, $lang, false, $compositions);
            } catch (DomainException) {
                $incomplete = true;
                continue;
            }
            $previous = self::selections($old['body'], $keys);
            $next = self::selections($new['body'], $keys);
            $liveSelections = self::selections($live['body'], $keys);
            $url = "/$lang/wiki/" . rawurlencode((string)$slug)
                . ($requested === $lang ? '' : '?lang=' . rawurlencode($requested));
            $selections = [];
            $oldSources = array_column($old['sources'], null, 'id');
            $newSources = array_column($new['sources'], null, 'id');
            foreach ($keys as $key => $_) {
                $key = (string)$key;
                if (self::comparable($previous[$key] ?? [], $oldSources)
                    === self::comparable($next[$key] ?? [], $newSources)) {
                    continue;
                }
                $selection = $liveSelections[$key] ?? null;
                $selections[] = [
                    'node' => $key,
                    'label' => $selection['heading'] ?? null,
                    'url' => $selection === null ? $url : $url . '#' . rawurlencode($key),
                ];
            }
            if ($selections !== []) {
                $pages[] = ['id' => $parent, 'title' => $live['title'], 'url' => $url, 'selections' => $selections];
            }
        }
        return [$pages, $incomplete];
    }

    private static function selectionKeys(array $nodes): array
    {
        $keys = [];
        foreach ($nodes as $node) {
            if (in_array($node['source']['provider'] ?? null,
                ['pages.by_id', 'pages.fragment', 'knowledge.related_page', 'knowledge.related_collection'], true)) {
                $keys[$node['key']] = true;
            }
            $keys += self::selectionKeys($node['children'] ?? []);
        }
        return $keys;
    }

    private static function selections(array $nodes, array $keys): array
    {
        $selected = [];
        foreach ($nodes as $node) {
            if (isset($keys[$node['key']])) {
                $selected[$node['key']] = $node;
            }
            $selected += self::selections($node['children'] ?? [], $keys);
        }
        return $selected;
    }

    private static function comparable(array $node, array $sources): array
    {
        foreach (['children', 'items'] as $field) {
            if (isset($node[$field])) {
                $node[$field] = array_map(static fn(array $child): array => self::comparable($child, $sources), $node[$field]);
            }
        }
        if (isset($node['refs'])) {
            $node['refs'] = array_map(static function (string $ref) use ($sources): array {
                // The resolver qualifies citations with a revision even when
                // the rendered evidence and local citation are unchanged.
                [$subject, , $local] = explode(':', $ref, 3);
                return [$subject, $local, array_diff_key($sources[$ref], ['id' => true])];
            }, $node['refs']);
        }
        return $node;
    }
}

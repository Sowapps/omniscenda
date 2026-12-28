<?php

declare(strict_types=1);

namespace App\PrivateV1;

/** The records that some subjects need to be told: their own, whole, then what their neighbours show of themselves. */
final class ReadingRecords
{
    /** Subjects held whole at the same time. */
    private const TOGETHER = 40;

    /**
     * @param array $state The private state of this moment, with its present rights.
     * @return array The same state with these installed subjects only.
     */
    public static function around(PageShelf $shelf, array $state, string ...$ids): array
    {
        $applied = $shelf->applied;
        if (($applied['legacyOverlays'] ?? []) !== []) {
            $applied['originPaths'] = $shelf->section('originPaths');
        }
        $graph = $shelf->section('graph');
        $own = self::own($state, $applied);
        $beside = self::beside($state, $applied);
        $neighbours = new Neighbours($own + $graph);
        $entries = [];
        foreach (array_intersect_key($graph, array_fill_keys([...$ids, ...$beside['whole']], true)) as $key => $place) {
            $entries[$key] = BundledKnowledge::one($place['file'], $place['digest']);
        }
        $near = array_fill_keys($beside['near'], true) + $entries;
        foreach ($entries as $key => $entry) {
            $near += $neighbours->keys((string)$key, ...[...$entry['versions'], $entry['article']]);
        }
        foreach (array_intersect_key($own, array_fill_keys($ids, true)) as $key => $_) {
            $near += $neighbours->keys((string)$key, ...self::revisions($state, $applied, (string)$key));
        }
        $bundle = [];
        foreach (array_intersect_key($graph, $near) as $key => $_) {
            $bundle[$key] = $entries[$key] ?? $shelf->part('outline', (string)$key);
        }
        return Application::merge($state, $applied + ['bundle'=>$bundle]);
    }

    /** @return \Generator<string, array> Every public subject in its order, some of them at a time. */
    public static function visible(PageShelf $shelf, array $state, string $lang, bool $export): \Generator
    {
        $order = array_map('strval', array_keys(($state['catalog'] ?? []) + $shelf->section('graph') + ($shelf->applied['catalog'] ?? [])));
        foreach (array_chunk($order, self::TOGETHER) as $ids) {
            $articles = Subject::index(Visitor::project(PageAdmission::catalog(self::around($shelf, $state, ...$ids)), $lang, $export));
            foreach ($ids as $id) {
                if (isset($articles[$id])) {
                    yield $id => $articles[$id];
                }
            }
        }
    }

    /** The subjects of this site, beside the installed ones. */
    public static function own(array $state, array $applied): array
    {
        return ($state['catalog'] ?? []) + ($applied['catalog'] ?? []);
    }

    /** Every edition of a subject of this site, the present one last. */
    public static function revisions(array $state, array $applied, string $id): array
    {
        return [...($state['catalogVersions'][$id] ?? []), ...($applied['catalogVersions'][$id] ?? []), self::own($state, $applied)[$id]];
    }

    /**
     * What this site holds beside the installed subjects always needs some of them: whole when it corrects them or shows a part of them, else in outline.
     *
     * @return array{whole: list<string>, near: list<string>}
     */
    public static function beside(array $state, array $applied): array
    {
        $own = self::own($state, $applied);
        $near = [];
        foreach ($own as $row) {
            array_push($near, ...array_filter(array_column(is_array($row['relations'] ?? null) ? $row['relations'] : [], 'target'), 'is_string'));
        }
        // A page of this site can hold a part of another one without any relation.
        $bodies = array_filter([$state['pageBodies'] ?? [], array_filter(array_column($own, '_composition'))]);
        preg_match_all('/"([A-Za-z0-9-]{1,64})"/', $bodies === [] ? '' : json_encode($bodies, JSON_THROW_ON_ERROR), $named);
        return ['whole'=>array_map('strval', [...array_keys($applied['legacyOverlays'] ?? []), ...array_unique($named[1])]), 'near'=>$near];
    }

    /** The relations that a subject declares and that readers see, in their stored direction, with what proves each one. */
    public static function edges(array $row, array $visible): array
    {
        $declared = $shown = [];
        foreach ($row['relations'] as $edge) {
            if (is_array($edge) && is_string($edge['kind'] ?? null) && is_string($edge['target'] ?? null)) {
                $declared[$edge['kind']][$edge['target']][] = $edge;
            }
        }
        $candidate = Citations::project($row, false);
        // Its neighbours were already accepted, since the page shows the relation.
        foreach ($visible['relations'] as $relation) {
            $shown[$relation['kind']][$relation['target']] = true;
        }
        $sources = array_column($visible['sources'], 'id');
        $edges = [];
        foreach ($candidate['relations'] ?? [] as $edge) {
            $kind = strtolower(str_replace([' ', '-'], '_', trim($edge['kind'] ?? '')));
            if (!isset($shown[$kind][$edge['target'] ?? '']) || ($edge['allowed'] ?? true) !== true) {
                continue;
            }
            $matches = $declared[$edge['kind']][$edge['target']];
            $refs = count($matches) === 1 ? array_values(array_intersect($matches[0]['refs'] ?? [], $sources)) : [];
            $edges[] = [$edge['target'], $kind, $refs];
        }
        return $edges;
    }

    /** When each revision that readers can open was published. */
    public static function dates(array $state, string $lang, array $pages): array
    {
        $events = $dates = [];
        foreach ($state['history'] ?? [] as $event) {
            // A source held again holds for every subject.
            $events[($event['op'] ?? null) === 'reconsider' ? '' : $event['id'] ?? ''][] = $event;
        }
        $neighbours = new Neighbours($state['catalog']);
        foreach ($pages as $id => $page) {
            if (!isset($page['technical'])) {
                continue;
            }
            $versions = $state['catalogVersions'][$id] ?? [];
            $history = [...$events[''] ?? [], ...$events[$id] ?? []];
            try {
                $found = (array)($versions === [] ? ReadingHistory::dates(['history'=>$history], (string)$id, [$page['technical']['revision']])
                    : ReadingHistory::read(array_replace($state, ['catalog'=>$neighbours->of((string)$id, ...[...$versions, $state['catalog'][$id]]), 'history'=>$history]),
                        $lang, (string)$id, null, null, null, ['byId'=>[], 'groups'=>[]])['dates']);
            } catch (\DomainException) {
                continue;
            }
            if ($found !== []) {
                $dates[$id] = $found;
            }
        }
        return $dates;
    }

    /** The history of one subject under the present rights. */
    public static function history(string $home, PageShelf $shelf, string $lang, string $id, ?int $from = null, ?int $to = null,
        ?callable $formatFact = null, bool $toHead = false): array
    {
        return (new Store($home . '/data'))->transaction(static function (array $state) use ($shelf, $lang, $id, $from, $to, $formatFact, $toHead): array {
            $state = self::around($shelf, $state, $id);
            $paths = $shelf['registry'];
            $history = ReadingHistory::read($state, $lang, $id, $from, $to, $formatFact, $paths);
            return $toHead && $history['to'] !== $history['current']
                ? ReadingHistory::read($state, $lang, $id, $history['to'], $history['current'], $formatFact, $paths) : $history;
        });
    }
}

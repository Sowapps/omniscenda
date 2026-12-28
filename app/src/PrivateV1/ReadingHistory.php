<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DomainException;

final class ReadingHistory
{
    private const UNAVAILABLE = 'Article or revision unavailable.';
    private const DIFF_LIMIT = 240;

    public static function read(array $state, string $lang, string $id, ?int $from = null, ?int $to = null,
        ?callable $formatFact = null, ?array $paths = null,
    ): array
    {
        $referenceHolds = [];
        $publications = [];
        foreach ($state['history'] ?? [] as $event) {
            if (($event['op'] ?? null) === 'reconsider' && isset($event['url'], $event['published'])) {
                $referenceHolds[PageAdmission::urlKey($event['url'])] = $event['published'] === false;
            }
            if (($event['op'] ?? null) === 'publish' && ($event['id'] ?? null) === $id
                && ($event['status'] ?? null) === 'published' && isset($event['proposal'], $event['revision'])) {
                $publications[$event['proposal']][$event['revision']] = true;
            }
        }

        $state['catalog'] = array_map(static fn($row) => is_array($row)
            ? self::withoutLocalHolds($row, $referenceHolds) : $row, $state['catalog'] ?? []);
        $catalog = PageAdmission::catalog($state);
        $visible = Subject::index(Visitor::project($catalog, $lang, false));
        $head = $visible[$id] ?? throw new DomainException(self::UNAVAILABLE);
        $evidenceHead = $head;
        if (!empty($catalog[$id]['variants'])) {
            $untranslated = $catalog;
            unset($untranslated[$id]['variants']);
            $evidenceHead = Subject::index(Visitor::project($untranslated, $lang, false))[$id];
        }
        $current = $head['revision'];
        $articles = [$current => $head];
        $snapshots = [$current => $catalog[$id]];
        $omissions = [];

        $versions = [];
        foreach ($state['catalogVersions'][$id] ?? [] as $row) {
            $revision = $row['revision'] ?? null;
            if (($row['id'] ?? null) !== $id || !is_int($revision) || $revision < 1 || $revision >= $current) {
                continue;
            }
            // Duplicate archive entries have no unambiguous revision to serve.
            $versions[$revision] = array_key_exists($revision, $versions) ? null : $row;
        }

        foreach ($versions as $revision => $row) {
            if ($row === null || !self::keepsQuoteRights($row['policy'] ?? [], $catalog[$id]['policy'])) {
                continue;
            }
            // Archived attachments carry no authorization for current media use.
            unset($row['_composition']);
            $original = $row;
            $row = self::underCurrentRights(self::maskHeldFields($row), $catalog[$id], $head, $evidenceHead);
            if ($row === null) {
                continue;
            }
            $permitted = self::historicalCatalog($state, $id, $row, $publications);
            if (!isset($permitted[$id])) {
                continue;
            }
            $candidate = Subject::index(Visitor::project(array_replace($catalog, [$id => $permitted[$id]]), $lang, false));
            if (isset($candidate[$id])) {
                $articles[$revision] = $candidate[$id];
                $snapshots[$revision] = $permitted[$id];
                foreach (['facts', 'sections', 'sources'] as $collection) {
                    if (count($original[$collection] ?? []) > count($candidate[$id][$collection])) {
                        $omissions[$revision][$collection] = true;
                    }
                }
                if ($row['lead'] === '' && ($original['lead'] ?? '') !== '') {
                    $omissions[$revision]['lead'] = true;
                }
            }
        }

        ksort($articles, SORT_NUMERIC);
        $revisions = array_keys($articles);
        $to ??= $current;
        $article = $articles[$to] ?? throw new DomainException(self::UNAVAILABLE);
        if ($from === null) {
            $previous = null;
            foreach ($revisions as $revision) {
                if ($revision === $to) {
                    break;
                }
                $previous = $revision;
            }
            $from = $previous;
        }
        $before = $from === null ? null : ($articles[$from] ?? throw new DomainException(self::UNAVAILABLE));

        $related = [];
        foreach (array_merge($article['relations'], $before['relations'] ?? []) as $edge) {
            $target = $edge['target'];
            if ($target !== $id && isset($visible[$target])) {
                $related[$target] = ['id' => $target, 'title' => $visible[$target]['title']];
            }
        }

        $changes = $impact = [];
        $comparisonOmitted = $impactIncomplete = false;
        if ($before !== null && $from !== $to) {
            $beforeOmissions = $omissions[$from] ?? [];
            $afterOmissions = $omissions[$to] ?? [];
            $changes = self::changes($before, $article, $head, $beforeOmissions, $afterOmissions, $formatFact);
            $comparisonOmitted = $beforeOmissions !== [] || $afterOmissions !== [];
            $project = static fn(int $revision): array => $revision === $current ? $visible
                : Subject::index(Visitor::project(array_replace($catalog, [$id => $snapshots[$revision]]), $lang, false));
            [$impact, $unresolved] = ReadingHistoryImpact::compare(
                $state, $visible, $lang, $id, $project($from), $project($to), $beforeOmissions, $afterOmissions, $paths
            );
            $impactIncomplete = $comparisonOmitted || $unresolved;
        }

        return [
            'id' => $id,
            'title' => $head['title'],
            'titleLang' => $head['languages']['title']['lang'] ?? $head['lang'] ?? null,
            'current' => $current,
            'revisions' => $revisions,
            'dates' => self::dates($state, $id, $revisions),
            'article' => $article,
            'from' => $from,
            'to' => $to,
            'changes' => $changes,
            'comparisonOmitted' => $comparisonOmitted,
            'impact' => $impact,
            'impactIncomplete' => $impactIncomplete,
            'related' => array_values($related),
        ];
    }

    public static function dates(array $state, string $id, array $visible): object
    {
        $dates = [];
        foreach ($state['history'] ?? [] as $event) {
            if ((($event['op'] ?? null) === 'correct'
                || (($event['op'] ?? null) === 'publish' && ($event['status'] ?? null) === 'published'))
                && ($event['id'] ?? null) === $id && in_array($event['revision'] ?? null, $visible, true)
                && is_string($event['at'] ?? null)) {
                $dates[$event['revision']] = $event['at'];
            }
        }
        return (object)$dates;
    }

    private static function withoutLocalHolds(array $row, array $referenceHolds): array
    {
        $row = self::maskHeldFields($row);
        if (!is_array($row['sources'] ?? null) || !array_is_list($row['sources'])) {
            return $row;
        }
        $sources = [];
        foreach ($row['sources'] as $source) {
            // Reapply catalogue-wide holds even if an older row lost its hold marker.
            if (is_array($source) && !empty($referenceHolds[PageAdmission::urlKey($source['url'] ?? '')])) {
                $source['held'] = true;
            } elseif (is_array($source) && ($source['allowed'] ?? true) !== true) {
                $source['held'] = true;
            }
            $sources[] = $source;
        }
        $row['sources'] = $sources;
        return $row;
    }

    private static function maskHeldFields(array $row): array
    {
        foreach (['facts', 'sections', 'relations'] as $collection) {
            if (!is_array($row[$collection] ?? null)) {
                continue;
            }
            $row[$collection] = array_map(static function ($field) {
                if (!empty($field['held']) || !empty($field['researchHeld'])) {
                    $field['allowed'] = false;
                }
                return $field;
            }, $row[$collection]);
        }
        return $row;
    }

    private static function underCurrentRights(array $row, array $head, array $publicHead, array $evidenceHead): ?array
    {
        if (!is_array($row['sources'] ?? null) || !array_is_list($row['sources'])) {
            return null;
        }
        $publicSources = array_column($publicHead['sources'], null, 'id');
        $headSources = array_column($head['sources'], null, 'id');
        $sources = [];
        foreach ($row['sources'] as $source) {
            $id = $source['id'] ?? '';
            $public = $publicSources[$id] ?? null;
            // A reused local citation ID cannot reauthorize an older document or passage.
            if ($public !== null && ($source['url'] ?? null) === $public['url']
                && ($source['edition'] ?? null) === ($headSources[$id]['edition'] ?? null)
                && ($source['locator'] ?? null) === $public['locator']
                && ($public['url'] !== '' || ($source['title'] ?? null) === $public['title'])
                && ($source['allowed'] ?? true) === true && ($source['held'] ?? false) === false
                && empty($source['researchHeld'])
                && ReusePolicy::allows($source['policy'] ?? [], 'visitor', 'read')
                && ReusePolicy::allows($source['policy'] ?? [], 'visitor', 'reference')
                && self::keepsQuoteRights($source['policy'], $headSources[$id]['policy'])) {
                $sources[] = $source;
            }
        }
        if (count($sources) !== count($row['sources'])) {
            if ($sources === []) {
                return null;
            }
            $row['sources'] = $sources;
            self::clearLead($row);
            // The archive cannot establish which unreferenced prose depended on a lost source.
            $row['title'] = $head['title'];
            $row['variants']['title'] = [];
        }

        if ($publicHead['lead'] === '') {
            self::clearLead($row);
        }
        self::retainPublicFields($row, $head, $evidenceHead, 'facts');
        self::retainPublicFields($row, $head, $evidenceHead, 'sections');

        $deniedRelations = [];
        foreach ($head['relations'] ?? [] as $edge) {
            if (($edge['allowed'] ?? true) !== true) {
                $deniedRelations[$edge['kind'] ?? ''][$edge['target'] ?? ''] = true;
            }
        }
        if (is_array($row['relations'] ?? null)) {
            $row['relations'] = array_values(array_filter($row['relations'], static fn($edge) =>
                !isset($deniedRelations[$edge['kind'] ?? ''][$edge['target'] ?? ''])));
        }
        return $row;
    }

    private static function keepsQuoteRights(mixed $older, array $current): bool
    {
        return is_array($older) && (!ReusePolicy::allows($older, 'visitor', 'quote')
            || ReusePolicy::allows($current, 'visitor', 'quote'));
    }

    private static function clearLead(array &$row): void
    {
        $row['lead'] = '';
        unset($row['variants']['lead']);
    }

    private static function retainPublicFields(
        array &$row,
        array $head,
        array $publicHead,
        string $collection,
    ): void {
        if (!is_array($row[$collection] ?? null) || !array_is_list($row[$collection])) {
            return;
        }
        $current = $head[$collection];
        // Include held items in the identity checks. Hiding one duplicate
        // cannot turn the other into permission to disclose old material.
        $public = ReadingHistoryFields::matches($current, $publicHead[$collection], $collection);
        $matches = ReadingHistoryFields::matches($row[$collection], $current, $collection);
        $fieldsToVerify = array_fill_keys($collection === 'sections' ? ['heading', 'text', 'refs']
            : ['label', 'value', 'status', 'reason', 'refs'], null);
        $fields = [];
        foreach ($matches as $older => $newer) {
            $item = $current[$newer];
            $old = $row[$collection][$older];
            if (isset($public[$newer]) && ($item['allowed'] ?? true) === true && ($old['allowed'] ?? true) === true
                && (($item['status'] ?? null) !== 'unknown' || ($old['status'] ?? null) === 'unknown')
                && array_replace($fieldsToVerify, array_intersect_key($item, $fieldsToVerify))
                    === array_replace($fieldsToVerify, array_intersect_key($publicHead[$collection][$public[$newer]], $fieldsToVerify))) {
                $fields[$older] = $old;
            }
        }
        ksort($fields, SORT_NUMERIC);
        if (count($fields) !== count($row[$collection])) {
            self::clearLead($row);
        }
        $row[$collection] = array_values($fields);
    }

    private static function historicalCatalog(array $state, string $id, array $row, array $publications): array
    {
        if (array_key_exists('admission', $row)) {
            $proposal = $row['admission']['proposal'] ?? '';
            $revision = $row['admission']['publishedRevision'] ?? $row['revision'];
            if (!isset($publications[$proposal][$revision])
                || !in_array($state['queue'][$proposal]['status'] ?? null, ['approved', 'superseded'], true)) {
                return [];
            }
            // A publish receipt proves that a superseded approval reached the reader.
            // Reuse the admission gate with that historical head and today's restrictions.
            $state['heads'] = array_replace($state['heads'] ?? [], [$id => $proposal]);
            $state['generation'] = array_replace($state['generation'] ?? [], [$id => $row['admission']['recordRevision'] ?? $revision]);
            $state['queue'] = array_replace($state['queue'], [
                $proposal => array_replace($state['queue'][$proposal], ['status' => 'approved']),
            ]);
        }
        $state['catalog'] = array_replace($state['catalog'], [$id => $row]);
        return PageAdmission::catalog($state);
    }

    private static function changes(
        array $before, array $after, array $head, array $beforeOmissions, array $afterOmissions, ?callable $formatFact,
    ): array
    {
        $previous = self::fields($before);
        $next = self::fields($after);
        if (isset($beforeOmissions['lead']) || isset($afterOmissions['lead'])) {
            unset($previous['lead'], $next['lead']);
        }
        $changes = [];
        foreach ($previous + $next as $key => [$kind, $field]) {
            $old = $previous[$key][2] ?? '';
            $new = $next[$key][2] ?? '';
            $sourceOmitted = $kind === 'source' && (
                !isset($previous[$key]) && isset($beforeOmissions['sources'])
                || !isset($next[$key]) && isset($afterOmissions['sources'])
            );
            if ($old !== $new && !$sourceOmitted) {
                $changes[] = ['kind' => $kind, 'field' => self::bounded($field),
                    'before' => self::bounded($old), 'after' => self::bounded($new)];
            }
        }
        foreach (['sections', 'facts'] as $collection) {
            $oldItems = $before[$collection];
            $newItems = $after[$collection];
            $matches = ReadingHistoryFields::acrossRevisions($oldItems, $newItems, $head[$collection], $collection);
            foreach ($oldItems as $index => $item) {
                if (isset($matches[$index]) || !isset($afterOmissions[$collection])) {
                    $change = self::fieldChange($collection, $item, $newItems[$matches[$index] ?? -1] ?? null, $formatFact);
                    if ($change !== null) {
                        $changes[] = $change;
                    }
                }
            }
            if (!isset($beforeOmissions[$collection])) {
                foreach (array_diff_key($newItems, array_flip($matches)) as $item) {
                    $changes[] = self::fieldChange($collection, null, $item, $formatFact);
                }
            }
        }
        return $changes;
    }

    private static function fieldChange(string $collection, ?array $before, ?array $after, ?callable $formatFact): ?array
    {
        $label = $collection === 'sections' ? 'heading' : 'label';
        $old = self::fieldValue($collection, $before);
        $new = self::fieldValue($collection, $after);
        if ($old === $new && ($before[$label] ?? null) === ($after[$label] ?? null)) {
            return null;
        }
        // Detect changes on the complete record. Format the public comparison before truncation.
        if ($collection === 'facts' && $formatFact !== null) {
            $old = self::fieldValue($collection, $before, $formatFact);
            $new = self::fieldValue($collection, $after, $formatFact);
        }
        $change = ['kind' => $collection === 'sections' ? 'text' : 'fact',
            'field' => self::bounded($after[$label] ?? $before[$label]),
            'before' => self::bounded($old), 'after' => self::bounded($new)];
        if ($before !== null && $after !== null && $before[$label] !== $after[$label]) {
            $change['beforeField'] = self::bounded($before[$label]);
            $change['afterField'] = self::bounded($after[$label]);
        }
        return $change;
    }

    private static function fieldValue(string $collection, ?array $item, ?callable $formatFact = null): string
    {
        if ($item === null) {
            return '';
        }
        $refs = implode(', ', $item['refs']);
        if ($collection === 'sections') {
            return $item['text'] . ' [' . $refs . ']';
        }
        $value = is_bool($item['value']) ? ($item['value'] ? 'true' : 'false') : (string)$item['value'];
        if ($formatFact !== null) {
            return $formatFact($value, $item);
        }
        $qualifiers = array_filter([$item['status'], $item['reason'], $item['presentation'] ?? '', $refs],
            static fn(string $part): bool => $part !== '');
        return $value . ' [' . implode(' · ', $qualifiers) . ']';
    }

    private static function fields(array $article): array
    {
        $fields = [
            'title' => ['text', 'title', $article['title']],
            'lead' => ['text', 'lead', $article['lead']],
        ];
        foreach ($article['relations'] as $edge) {
            $fields[serialize(['relation', $edge['kind'], $edge['target']])] =
                ['relation', str_replace('_', ' ', $edge['kind']), $edge['label'] . ' (' . $edge['target'] . ')'];
        }
        foreach ($article['sources'] as $source) {
            $fields[serialize(['source', $source['id']])] = ['source', $source['id'], implode(' · ', array_filter([
                $source['title'], $source['locator'], $source['url'], $source['attribution'],
            ], static fn(string $part): bool => $part !== ''))];
        }
        return $fields;
    }

    private static function bounded(string $text): string
    {
        return mb_strlen($text, 'UTF-8') > self::DIFF_LIMIT
            ? mb_substr($text, 0, self::DIFF_LIMIT - 1, 'UTF-8') . '…'
            : $text;
    }
}

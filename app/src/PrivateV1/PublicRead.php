<?php

declare(strict_types=1);

namespace App\PrivateV1;

final class PublicRead
{
    private const CHILDREN = ['sections', 'facts', 'sources', 'relations'];

    /** Offline audit of the supplied snapshot. Only return projection indices and bindings. */
    public static function trace(array $state): array
    {
        $result = ['proposals' => [], 'assessments' => [], 'projection' => null];
        foreach ($state['queue'] ?? [] as $id => $proposal) {
            $record = $proposal['record'] ?? null;
            if (is_array($record)) {
                $supported = false;
                try {
                    $supported = Workflow::supported($proposal);
                } catch (\Throwable) {
                    // Incomplete or invalid historical proposals have no supported binding.
                }
                $result['proposals'][$id] = ['digest' => hash('sha256', serialize($record)), 'supported' => $supported];
            }
        }
        foreach ($state['researchRuns'] ?? [] as $id => $run) {
            if (!isset($run['draft'], $run['targetRevision'], $run['configRevision'],
                $run['reference']['digest'], $run['reports']['assess'])) {
                continue;
            }
            $dependencies = $run['dependencies'] ?? [];
            foreach ($dependencies as &$child) {
                if (($child['status'] ?? '') === 'applied') {
                    $child['status'] = 'supported';
                }
            }
            unset($child);
            $result['assessments'][$id] = hash('sha256', serialize([$run['id'], $run['draft'],
                $run['submitted'] ?? null, $run['targetRevision'], $run['configRevision'],
                $run['reference']['digest'], $run['reports']['assess'], $dependencies,
                $run['reports']['assess_link'] ?? null]));
        }
        try {
            $catalog = PageAdmission::catalog($state);
            $candidates = [];
            foreach ($catalog as $key => $row) {
                if (is_array($row) && ($row['id'] ?? '') === (string)$key
                    && ($row['allowed'] ?? null) === true && ($row['published'] ?? null) === true
                    && ($row['kind'] ?? '') === 'subject') {
                    $candidate = Citations::project($row, false);
                    if ($candidate !== null) {
                        $candidates[] = $candidate;
                    }
                }
            }
            $visible = array_column(PublicRead::project($candidates), null, 'id');
            $result['projection'] = [];
            foreach ($state['catalog'] ?? [] as $key => $row) {
                if (!is_array($row)) {
                    continue;
                }
                $projected = $visible[$key] ?? null;
                $indices = ['facts' => [], 'sections' => [], 'sources' => []];
                $effective = $catalog[$key] ?? [];
                $held = [];
                $pruned = [];
                $heldOriginal = false;
                $sourceIds = array_column($projected['sources'] ?? [], 'id');
                foreach ($row['sources'] ?? [] as $i => $source) {
                    $rule = $source['policy'] ?? [];
                    $hasRules = is_string($rule['attribution'] ?? null);
                    foreach (['revoked', 'read', 'reference', 'quote', 'export'] as $term) {
                        $hasRules = $hasRules && is_bool($rule[$term] ?? null);
                    }
                    if (($hasRules && (!ReusePolicy::allows($rule, 'visitor', 'read')
                        || !ReusePolicy::allows($rule, 'visitor', 'reference')))
                        || ($effective['sources'][$i]['held'] ?? $source['held'] ?? false) !== false
                        || ($source['researchHeld'] ?? false) !== false || ($source['allowed'] ?? true) !== true
                        || ($effective === [] && PageAdmission::heldUrl($state, $source['url'] ?? ''))) {
                        $held[] = $i;
                        if (!empty($source['researchCase']) && is_string($source['id'] ?? null)) {
                            $pruned[] = $source['id'];
                        } elseif (($source['allowed'] ?? true) === true) {
                            $heldOriginal = true;
                        }
                    }
                    if (in_array($source['id'] ?? null, $sourceIds, true)) {
                        $indices['sources'][] = $i;
                    }
                }
                $remainingEdges = $projected['relations'] ?? [];
                foreach ($row['relations'] ?? [] as $i => $relation) {
                    if (($relation['allowed'] ?? true) !== true) {
                        continue;
                    }
                    foreach ($remainingEdges as $offset => $edge) {
                        if (array_intersect_key($relation, $edge) == $edge) {
                            $indices['relations'][] = $i;
                            unset($remainingEdges[$offset]);
                            break;
                        }
                    }
                }
                foreach (['facts' => ['label', 'value', 'status', 'reason', 'presentation', 'target'],
                    'sections' => ['heading', 'text']] as $group => $fields) {
                    $remaining = $projected[$group] ?? [];
                    $keys = array_flip($fields);
                    foreach ($row[$group] ?? [] as $i => $item) {
                        if (!is_array($item) || (array_key_exists('allowed', $item) && $item['allowed'] !== true)
                            || !is_array($item['refs'] ?? null) || !array_is_list($item['refs'])) {
                            continue;
                        }
                        $refs = array_values(array_filter($item['refs'],
                            static fn($ref) => !in_array($ref, $pruned, true)));
                        if ($item['refs'] !== [] && $refs === []) {
                            continue;
                        }
                        $item = array_intersect_key($item, $keys);
                        if (!in_array($item['presentation'] ?? null, ['year', 'release'], true)) {
                            unset($item['presentation']);
                        }
                        foreach ($remaining as $index => $output) {
                            $visibleItem = array_intersect_key($output, $keys);
                            ksort($visibleItem);
                            ksort($item);
                            if ($refs === $output['refs'] && $visibleItem === $item) {
                                $indices[$group][] = $i;
                                unset($remaining[$index]);
                                break;
                            }
                        }
                    }
                }
                $binding = $row['admission'] ?? [];
                $proposal = $state['queue'][$binding['proposal'] ?? ''] ?? [];
                $record = $proposal['record'] ?? null;
                $restricted = $heldOriginal || in_array($proposal['status'] ?? null, ['withdrawn', 'excluded'], true)
                    || ($proposal['sourceStatus'] ?? null) === 'excluded'
                    || ($state['researchRuns'][$binding['research'] ?? '']['held'] ?? false) === true
                    || (is_array($record) && !empty($state['restricted'][Workflow::source($record)]));
                $result['projection'][$key] = [
                    'article' => $projected !== null, 'catalogue' => isset($catalog[$key]),
                    'restricted' => $restricted, 'held_sources' => $held, 'items' => $indices,
                ];
            }
        } catch (\Throwable) {
            $result['projection'] = null;
        }
        return $result;
    }

    /**
     * Project one server-selected snapshot, with one record per subject ID.
     * The caller resolves revisions and languages and owns publication, subject
     * classification and access decisions. Every candidate carries the three
     * explicit article gates. The snapshot uses positive integer revisions and
     * fr/en text. An explicit child gate must be true. Passing no child gate
     * inherits article access. Duplicate subject IDs invalidate every match.
     * Duplicate slugs among otherwise eligible subjects invalidate those rows.
     *
     * Public text and scalar values must already be cleared for release. Source
     * IDs are article-local and a cited fragment requires every listed source.
     * An unknown fact can report a gap with a null value and no citations.
     * An offline citation can use an empty URL and a nonempty public locator.
     * Relations use subject IDs within this snapshot. Paragraph links use
     * [label](subject-id) and require a surviving relation to that subject.
     *
     * @return list<array<string, mixed>>
     */
    public static function project(array $records, bool $sectionAnchors = false): array
    {
        $idCounts = self::counts($records, 'id');
        $candidates = [];
        foreach ($records as $record) {
            if (!is_array($record) || ($record['published'] ?? null) !== true
                || ($record['kind'] ?? null) !== 'subject' || ($record['allowed'] ?? null) !== true
                || !self::subjectId($record['id'] ?? null) || $idCounts[$record['id']] !== 1
                || !self::hasText($record, ['slug', 'title', 'type'])
                || !self::hasText($record, ['lead'], true)
                || !in_array($record['lang'] ?? null, ['fr', 'en'], true)
                || !is_int($record['revision'] ?? null) || $record['revision'] < 1
                || !self::hasLists($record)) {
                continue;
            }
            $candidates[] = $record;
        }

        $slugCounts = self::counts($candidates, 'slug');
        $visible = [];
        foreach ($candidates as $record) {
            if ($record['lead'] !== '' && array_key_exists('leadRefs', $record)
                && !self::hasEvidence($record['leadRefs'], self::sources($record['sources']), false)) {
                continue;
            }
            if ($slugCounts[$record['slug']] === 1) {
                $visible[$record['id']] = $record;
            }
        }

        $articles = [];
        foreach ($visible as $record) {
            $sources = self::sources($record['sources']);
            $relations = self::relations($record['relations'], $visible, $sources);
            $targets = array_fill_keys(array_column($relations, 'target'), true);
            $article = self::pick($record, ['id', 'slug', 'title', 'type', 'lang', 'revision', 'lead']);
            if ($sectionAnchors && $record['lead'] !== '' && isset($record['leadRefs'])) {
                $article['_leadRefs'] = $record['leadRefs'];
            }
            $article['sections'] = self::sections($record['sections'], $sources, $targets, $sectionAnchors);
            $article['facts'] = self::facts($record['facts'], $sources, $targets);
            $article['sources'] = array_values($sources);
            $article['relations'] = $relations;
            $articles[] = $article;
        }

        return $articles;
    }

    private static function sources(array $rows): array
    {
        $counts = self::counts($rows, 'id');
        $sources = [];
        foreach ($rows as $row) {
            if (!self::allowedChild($row) || !self::hasText($row, ['id', 'title'])
                || $counts[$row['id']] !== 1 || !self::hasText($row, ['url', 'locator'], true)
                || !self::citationLocation($row['url'], $row['locator'])) {
                continue;
            }
            $sources[$row['id']] = self::pick($row, ['id', 'title', 'url', 'locator']);
        }

        return $sources;
    }

    private static function citationLocation(string $url, string $locator): bool
    {
        if ($url === '') {
            return trim($locator) !== '';
        }

        $parts = parse_url($url);
        return filter_var($url, FILTER_VALIDATE_URL) !== false
            && in_array(strtolower($parts['scheme'] ?? ''), ['http', 'https'], true)
            && isset($parts['host']) && !isset($parts['user']) && !isset($parts['pass']);
    }

    private static function relations(array $rows, array $visible, array $sources): array
    {
        $relations = [];
        foreach ($rows as $row) {
            if (self::allowedChild($row) && self::hasText($row, ['kind', 'label'])
                && (!array_key_exists('refs', $row) || self::hasEvidence($row['refs'], $sources, false))
                && self::subjectId($row['target'] ?? null) && isset($visible[$row['target']])) {
                $relations[] = self::pick($row, ['kind', 'target', 'label']);
            }
        }

        return $relations;
    }

    private static function sections(array $rows, array $sources, array $targets, bool $sectionAnchors): array
    {
        $sections = [];
        $ids = array_count_values(array_filter(array_column($rows, 'id'), 'is_string'));
        foreach ($rows as $row) {
            if (!self::allowedChild($row) || !self::hasText($row, ['heading', 'text'])
                || !self::hasEvidence($row['refs'] ?? null, $sources, false)) {
                continue;
            }
            $matches = preg_match_all('/\[[^\]\r\n]+\]\(([^)\r\n]+)\)/u', $row['text'], $links);
            if ($matches !== false && array_diff_key(array_fill_keys($links[1], true), $targets) === []) {
                $part = self::pick($row, ['heading', 'text', 'refs']);
                $id = $row['id'] ?? null;
                if (is_string($id) && preg_match('/\A[A-Za-z0-9][A-Za-z0-9_-]{0,63}\z/', $id) && $ids[$id] === 1) {
                    $part['id'] = $id;
                }
                if ($sectionAnchors && isset($row['_anchor_row'])) {
                    $part['_anchor_row'] = $row['_anchor_row'];
                }
                $sections[] = $part;
            }
        }

        return $sections;
    }

    private static function facts(array $rows, array $sources, array $targets): array
    {
        $facts = [];
        foreach ($rows as $row) {
            if (!self::allowedChild($row) || !self::hasText($row, ['label'])
                || !self::hasText($row, ['reason'], true)
                || !in_array($row['status'] ?? null, ['documented', 'estimated', 'disputed', 'unknown'], true)
                || !array_key_exists('value', $row)) {
                continue;
            }
            $unknown = $row['status'] === 'unknown';
            $value = $row['value'];
            if (($unknown ? $value === null : self::publicValue($value))
                && self::hasEvidence($row['refs'] ?? null, $sources, $unknown)) {
                // Dropping the target would turn a related subject's value into a direct fact.
                $fact = self::pick($row, ['label', 'value', 'status', 'reason', 'refs']);
                if (array_key_exists('target', $row)) {
                    if (!self::subjectId($row['target']) || !isset($targets[$row['target']])) {
                        continue;
                    }
                    $fact['target'] = $row['target'];
                }
                if (is_string($row['id'] ?? null) && preg_match('/\A[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\z/', $row['id'])) {
                    $fact['id'] = $row['id'];
                }
                if (in_array($row['presentation'] ?? null, ['year', 'release'], true)) {
                    $fact['presentation'] = $row['presentation'];
                }
                $facts[] = $fact;
            }
        }

        return $facts;
    }

    private static function hasEvidence(mixed $refs, array $sources, bool $allowEmpty): bool
    {
        if (!is_array($refs) || !array_is_list($refs) || (!$allowEmpty && $refs === [])) {
            return false;
        }
        foreach ($refs as $id) {
            if (!is_string($id) || !isset($sources[$id])) {
                return false;
            }
        }

        return true;
    }

    private static function counts(array $rows, string $key): array
    {
        $counts = [];
        foreach ($rows as $row) {
            if (is_array($row) && is_string($row[$key] ?? null)) {
                $value = $row[$key];
                $counts[$value] = ($counts[$value] ?? 0) + 1;
            }
        }

        return $counts;
    }

    private static function allowedChild(mixed $row): bool
    {
        return is_array($row) && (!array_key_exists('allowed', $row) || $row['allowed'] === true);
    }

    private static function subjectId(mixed $id): bool
    {
        return is_string($id) && preg_match('/\A[A-Za-z0-9-]{1,64}\z/', $id) === 1;
    }

    private static function hasLists(array $record): bool
    {
        foreach (self::CHILDREN as $key) {
            if (!is_array($record[$key] ?? null) || !array_is_list($record[$key])) {
                return false;
            }
        }

        return true;
    }

    private static function hasText(array $row, array $keys, bool $allowEmpty = false): bool
    {
        foreach ($keys as $key) {
            $value = $row[$key] ?? null;
            if (!self::text($value) || (!$allowEmpty && trim($value) === '')) {
                return false;
            }
        }

        return true;
    }

    private static function text(mixed $value): bool
    {
        return is_string($value) && preg_match('/\A[^\x00-\x08\x0B\x0C\x0E-\x1F\x7F]*\z/u', $value) === 1;
    }

    private static function publicValue(mixed $value): bool
    {
        return is_int($value) || is_bool($value) || (is_float($value) && is_finite($value)) || self::text($value);
    }

    private static function pick(array $row, array $keys): array
    {
        $result = [];
        foreach ($keys as $key) {
            $result[$key] = $row[$key];
        }

        return $result;
    }
}

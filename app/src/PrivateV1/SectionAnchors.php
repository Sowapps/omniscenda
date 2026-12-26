<?php

declare(strict_types=1);

namespace App\PrivateV1;

/** Reconstruct public section anchors from the catalogue and its retained revisions. */
final class SectionAnchors
{
    public static function apply(array &$articles, array $catalog, array $archive, string $locale, bool $export): void
    {
        [$slugs, $incoming] = $export ? [[], []] : self::links($catalog);
        foreach ($articles as &$article) {
            if ($article['sections'] === []) {
                continue;
            }
            $id = $article['id'];
            $head = $catalog[$id];
            $revision = $article['revision'];
            $versions = self::versions($head, $archive[$id] ?? []);
            $keys = self::keys($versions);
            $legacy = [];
            $permitted = [];
            $currentSources = array_intersect_key(self::sources($head), array_column($article['sources'], null, 'id'));
            foreach ($export ? [] : $versions as $number => $row) {
                if ($row === null) {
                    continue;
                }
                foreach (Visitor::legacyCandidates($row) as $index => $hashes) {
                    $entry = $keys[$number][$index];
                    $explicit = $row['sections'][$index]['id'] ?? null;
                    if (is_string($explicit) && $entry['id'] === 'id-' . $explicit) {
                        continue;
                    }
                    foreach ($hashes as $hash) {
                        self::claimLegacy($legacy, $hash, $entry['owner']);
                    }
                }
                $projected = $number === $revision ? $article : (Subject::index(Visitor::project(
                    self::surroundings($catalog, $id, $row, $slugs, $incoming), $locale, false, true
                ))[$id] ?? null);
                $oldSources = self::sources($row);
                foreach ($projected['sections'] ?? [] as $section) {
                    if (isset($section['id'])) {
                        continue;
                    }
                    $anchor = $keys[$number][$section['_anchor_row']]['owner'];
                    $refs = self::refs($row['sections'][$section['_anchor_row']]['refs'] ?? null);
                    $bindings = self::bindings($refs, $oldSources);
                    $sameSources = $bindings !== null && $bindings === self::bindings($refs, $currentSources);
                    foreach ($section['_legacy_hashes'] as $hash) {
                        self::claimLegacy($legacy, $hash, $anchor);
                        if ($sameSources) {
                            $permitted[$hash][$anchor] = true;
                        }
                    }
                }
            }

            $aliases = [];
            foreach ($legacy as $hash => $anchor) {
                if ($anchor !== null && isset($permitted[$hash][$anchor])) {
                    $aliases[$anchor][] = 'text-' . $hash . '~1';
                }
            }
            foreach ($article['sections'] as &$section) {
                $entry = $keys[$revision][$section['_anchor_row']];
                $section['_anchor'] = $entry['key'];
                $section['_aliases'] = array_merge($entry['former'], $aliases[$entry['owner']] ?? []);
                unset($section['_anchor_row'], $section['_legacy_hashes']);
            }
            unset($section);
        }
        unset($article);
    }

    /**
     * The records that can change how one revision reads: the subjects it links to, those that link to it,
     * and any that share an address with one of them. Projecting the whole catalogue for each revision
     * made every reading grow with the square of the catalogue.
     */
    private static function surroundings(array $catalog, string $id, array $row, array $slugs, array $incoming): array
    {
        $near = [...self::targets($row), ...($incoming[$id] ?? [])];
        $addresses = [$row['slug'] ?? null];
        foreach ($near as $key) {
            $addresses[] = $catalog[$key]['slug'] ?? null;
        }
        foreach (array_filter($addresses, 'is_string') as $slug) {
            array_push($near, ...($slugs[$slug] ?? []));
        }
        $records = [];
        foreach ($near as $key) {
            if (isset($catalog[$key])) {
                $records[$key] = $catalog[$key];
            }
        }
        $records[$id] = $row;
        return $records;
    }

    /** The records of each address and those that link to each subject. */
    private static function links(array $catalog): array
    {
        $slugs = $incoming = [];
        foreach ($catalog as $key => $row) {
            if (is_string($row['slug'] ?? null)) {
                $slugs[$row['slug']][] = $key;
            }
            foreach (self::targets($row) as $target) {
                $incoming[$target][] = $key;
            }
        }
        return [$slugs, $incoming];
    }

    private static function targets(mixed $row): array
    {
        $relations = is_array($row) && is_array($row['relations'] ?? null) ? $row['relations'] : [];
        return array_values(array_filter(array_column($relations, 'target'), 'is_string'));
    }

    private static function claimLegacy(array &$legacy, string $hash, string $owner): void
    {
        // A legacy fragment cannot be assigned if two passages could have used it.
        $legacy[$hash] = !array_key_exists($hash, $legacy) || $legacy[$hash] === $owner ? $owner : null;
    }

    private static function versions(array $head, array $archive): array
    {
        $versions = [];
        foreach ($archive as $row) {
            $revision = $row['revision'] ?? null;
            if (($row['id'] ?? null) === $head['id'] && is_int($revision) && $revision > 0
                && $revision < $head['revision']) {
                $versions[$revision] = array_key_exists($revision, $versions) ? null : $row;
            }
        }
        $versions[$head['revision']] = $head;
        ksort($versions, SORT_NUMERIC);
        return $versions;
    }

    private static function keys(array $versions): array
    {
        $keys = [];
        $previousIds = $previousRefs = [];
        $explicit = $seenReferences = [];
        $last = 0;
        foreach ($versions as $revision => $row) {
            // A missing revision or a removed section ends inferred continuity.
            if ($revision !== $last + 1) {
                $previousIds = $previousRefs = [];
            }
            $ids = $refs = [];
            $unmatched = [];
            $identities = self::identities($row ?? []);
            $claimedIds = array_fill_keys(array_filter(array_column($identities, 'id')), true);
            foreach ($identities as $index => ['id' => $id, 'refs' => $reference]) {
                $section = $row['sections'][$index];
                if ($id === null && $reference === null) {
                    $fingerprint = hash('sha256', serialize([
                        $row['id'], $section['heading'] ?? null, $section['text'] ?? null, $section['refs'] ?? null,
                    ]));
                    $occurrence = ($unmatched[$fingerprint] ?? 0) + 1;
                    $unmatched[$fingerprint] = $occurrence;
                    $key = "local-$revision-$fingerprint~$occurrence";
                    $keys[$revision][$index] = ['id' => null, 'key' => $key, 'owner' => $key, 'former' => []];
                    continue;
                }

                $prior = $previousIds[$id] ?? null;
                $byRefs = $previousRefs[$reference] ?? null;
                // A unique retained citation set can bridge the adoption of an explicit ID.
                if ($prior === null && $byRefs !== null && ($byRefs['id'] === null
                    || ($id === null && !isset($claimedIds[$byRefs['id']])))) {
                    $prior = $byRefs;
                }
                $first = isset($seenReferences[$reference]) ? $revision : 1;
                $key = $prior['key'] ?? "$reference~$first";
                $former = $prior['former'] ?? [];
                if ($id !== null && ($prior['id'] ?? null) !== $id) {
                    if ($prior !== null) {
                        $former[] = $key;
                    }
                    $key = $id . '~' . (isset($explicit[$id]) ? $revision : 1);
                }
                $entry = $keys[$revision][$index] = [
                    'id' => $id ?? $prior['id'] ?? null,
                    'key' => $key, 'owner' => $prior['owner'] ?? $key, 'former' => $former,
                ];
                if ($id !== null) {
                    $explicit[$id] = true;
                }
                if ($reference !== null) {
                    $seenReferences[$reference] = true;
                }
                if (($section['allowed'] ?? true) === true) {
                    if ($entry['id'] !== null) {
                        $ids[$entry['id']] = $entry;
                    }
                    if ($reference !== null) {
                        $refs[$reference] = $entry;
                    }
                }
            }
            $previousIds = $ids;
            $previousRefs = $refs;
            $last = $revision;
        }
        return $keys;
    }

    private static function identities(array $row): array
    {
        $sections = is_array($row['sections'] ?? null) ? $row['sections'] : [];
        $ids = array_count_values(array_filter(array_column($sections, 'id'), 'is_string'));
        $sources = self::sources($row);
        $references = [];
        $counts = [];
        foreach ($sections as $index => $section) {
            $bindings = self::bindings(self::refs($section['refs'] ?? null), $sources);
            if ($bindings !== null) {
                $key = 'refs-' . hash('sha256', serialize([$row['id'], $bindings]));
                $references[$index] = $key;
                $counts[$key] = ($counts[$key] ?? 0) + 1;
            }
        }

        $identities = [];
        foreach ($sections as $index => $section) {
            $id = $section['id'] ?? null;
            $key = $references[$index] ?? '';
            // Count all siblings before visibility filtering. A hold cannot disambiguate identity.
            $validId = is_string($id) && preg_match('/\A[A-Za-z0-9][A-Za-z0-9_-]{0,63}\z/', $id);
            $identities[$index] = [
                'id' => $validId && $ids[$id] === 1 ? 'id-' . $id : null,
                'refs' => (!$validId || $ids[$id] === 1) && ($counts[$key] ?? 0) === 1 ? $key : null,
            ];
        }
        return $identities;
    }

    private static function refs(mixed $refs): array
    {
        if (!is_array($refs) || !array_is_list($refs) || array_filter($refs, 'is_string') !== $refs) {
            return [];
        }
        $refs = array_unique($refs);
        sort($refs, SORT_STRING);
        return $refs;
    }

    private static function sources(array $row): array
    {
        $sources = [];
        foreach ($row['sources'] ?? [] as $source) {
            $id = $source['id'] ?? null;
            if (is_string($id)) {
                $sources[$id] = array_key_exists($id, $sources) ? null : [
                    $id, $source['url'] ?? '', $source['edition'] ?? null, $source['locator'] ?? '',
                    ($source['url'] ?? '') === '' ? ($source['title'] ?? '') : null,
                ];
            }
        }
        return $sources;
    }

    private static function bindings(array $refs, array $sources): ?array
    {
        $result = [];
        foreach ($refs as $id) {
            if (!isset($sources[$id])) {
                return null;
            }
            $result[] = $sources[$id];
        }
        return $result === [] ? null : $result;
    }
}

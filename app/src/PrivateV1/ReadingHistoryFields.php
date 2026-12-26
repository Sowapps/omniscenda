<?php

declare(strict_types=1);

namespace App\PrivateV1;

/** Match fields using evidence local to one subject. Indices only address matched items. */
final class ReadingHistoryFields
{
    public static function matches(array $before, array $after, string $collection): array
    {
        $older = self::index($before, $collection);
        $newer = self::index($after, $collection);
        $matches = [];
        $used = [];
        foreach (['id', 'exact', 'label', 'refs'] as $basis) {
            foreach ($older[$basis] as $key => $previous) {
                $next = $newer[$basis][$key] ?? null;
                if ($previous === null || $next === null || isset($matches[$previous]) || isset($used[$next])) {
                    continue;
                }
                $previousId = self::id($before[$previous], $collection);
                $nextId = self::id($after[$next], $collection);
                if ($previousId !== null && $nextId !== null && $previousId !== $nextId) {
                    continue;
                }
                $matches[$previous] = $next;
                $used[$next] = true;
            }
        }
        return $matches;
    }

    public static function acrossRevisions(array $before, array $after, array $head, string $collection): array
    {
        // Both archived sides were checked against this same current revision.
        // Keep that correspondence when only one archive had a stable ID.
        $previous = self::matches($before, $head, $collection);
        $next = array_flip(self::matches($after, $head, $collection));
        $pairs = [];
        foreach ($previous as $offset => $currentOffset) {
            if (isset($next[$currentOffset])) {
                $pairs[$offset] = $next[$currentOffset];
            }
        }
        return $pairs;
    }

    private static function index(array $items, string $collection): array
    {
        $index = ['id' => [], 'exact' => [], 'refs' => [], 'label' => []];
        foreach ($items as $offset => $item) {
            if (!is_array($item)) {
                continue;
            }
            $id = self::id($item, $collection);
            if ($id !== null) {
                self::add($index['id'], $id, $offset);
            }
            $refs = $item['refs'] ?? null;
            if (!is_array($refs) || !array_is_list($refs) || array_filter($refs, 'is_string') !== $refs) {
                continue;
            }
            $refs = array_values(array_unique($refs));
            sort($refs, SORT_STRING);
            if ($refs !== []) {
                self::add($index['refs'], serialize($refs), $offset);
                // Two sections can cite the same works. One that kept its heading, its whole text and its evidence is still itself.
                if ($collection === 'sections' && is_string($item['heading'] ?? null) && is_string($item['text'] ?? null) && $item['text'] !== '') {
                    self::add($index['exact'], serialize([$item['heading'], $item['text'], $refs]), $offset);
                }
            }
            // Legacy facts can share a citation. In that case the same unique
            // label and evidence still identify the fact, including an unknown.
            if ($collection === 'facts' && is_string($item['label'] ?? null)
                && ($refs !== [] || ($item['status'] ?? null) === 'unknown')) {
                self::add($index['label'], serialize([$item['label'], $refs]), $offset);
            }
        }
        // A duplicate explicit section ID stays ambiguous, even if a citation
        // would otherwise pick one of those sections.
        foreach (['refs', 'label', 'exact'] as $basis) {
            foreach ($index[$basis] as $key => $offset) {
                if ($offset !== null && ($id = self::id($items[$offset], $collection)) !== null
                    && $index['id'][$id] === null) {
                    $index[$basis][$key] = null;
                }
            }
        }
        return $index;
    }

    private static function id(array $item, string $collection): ?string
    {
        $id = $item['id'] ?? null;
        return $collection === 'sections' && is_string($id) && preg_match('/\A[A-Za-z0-9][A-Za-z0-9_-]{0,63}\z/', $id)
            ? $id : null;
    }

    private static function add(array &$offsets, string $key, int $offset): void
    {
        $offsets[$key] = array_key_exists($key, $offsets) ? null : $offset;
    }
}

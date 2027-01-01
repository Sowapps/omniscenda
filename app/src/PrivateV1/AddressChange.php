<?php

declare(strict_types=1);

namespace App\PrivateV1;

use RuntimeException;

/** Bilingual address moves. The old owner survives a promotion and its reversal. */
final class AddressChange
{
    /** A proposal never contains drafts, private sources or the full application state. */
    public static function propose(array $state, array $applied, bool $reverse): array
    {
        [$prior, $rows, $eligible] = PagePreparation::inventory($state, $applied);
        $delta = $state['portableMoves'] ?? [];
        $registry = $state['pageRegistry'] ?? [];
        $summary = $report = [];
        $rules = PagePaths::rules($state);
        foreach ($rows as $language => $named) {
            $history = $prior[$language] ?? [];
            $selection = array_keys($eligible[$language] ?? []);
            $fresh = ($state['portableVersion'] ?? null) === 1 ? array_diff($selection, array_keys($history['byId'] ?? [])) : [];
            $old = PagePaths::build($named, $language, $history,
                PagePaths::selection($named, $language, $history, $eligible[$language] ?? [], $fresh, $rules), $rules, isset($state['portableVersion']) ? ($eligible[$language] ?? []) : null);
            $offered = $reverse ? $old : PagePaths::build($named, $language, $history, $selection, $rules, $eligible[$language] ?? []);
            $claims = $old['bySlug'] + $old['aliases'] + ($state['legacyPaths'] ?? []);
            $paths = $registry[$language] ?? [];
            // Pin computed routes too. Unselected old subjects must not be mistaken for future arrivals.
            foreach ($old as $field=>$entries) {
                $paths[$field] = $entries + ($paths[$field] ?? []);
            }
            $report[$language] = [];
            $candidates = PagePaths::candidates(array_intersect_key($named, $eligible[$language] ?? []), $language, $rules);
            foreach ($named as $id => $subject) {
                $from = $old['byId'][$id] ?? null;
                if ($from === null || isset($old['groups'][$id])) {
                    continue;
                }
                $saved = $delta[$language][$id] ?? null;
                $target = $reverse ? ($saved['from'] ?? $from) : ($candidates[$id] ?? null);
                $reason = match (true) {
                    $reverse && $saved && !PagePaths::retainsMove($old, $subject, $saved['to']) => 'changed',
                    !$reverse && !isset($eligible[$language][$id]) => 'projection',
                    $target === null => 'insufficient',
                    $from === $target => 'unchanged',
                    !$reverse && $saved !== null => 'changed',
                    !$reverse && $offered['byId'][$id] !== $target => 'conflict',
                    isset($claims[$target]) && (string)$claims[$target] !== (string)$id => 'conflict',
                    isset($state['legacyPaths'][$target]) && (string)$state['legacyPaths'][$target] !== (string)$id => 'conflict',
                    default => 'move',
                };
                $entry = compact('id', 'from', 'target', 'reason');
                if ($reason === 'insufficient' || (!$reverse && $rules && $reason !== 'projection')) {
                    PagePaths::portable($subject, $language, $rules, $detail);
                    if ($detail !== 'matched') {
                        $entry['detail'] = $detail;
                    }
                }
                $report[$language][] = $entry;
                if ($reason !== 'move') {
                    continue;
                }
                if ($reverse) {
                    unset($delta[$language][$id]);
                } else {
                    $delta[$language][$id] = ['from'=>$from, 'to'=>$target];
                }
                $paths['byId'][$id] = $target;
                unset($paths['aliases'][$target], $paths['bySlug'][$from]);
                $paths['aliases'][$from] = (string)$id;
                $paths['bySlug'][$target] = (string)$id;
            }
            $summary[$language] = array_count_values(array_column($report[$language], 'reason'));
            if ($paths !== []) {
                $registry[$language] = $paths;
            }
            // Recompute the actual projection. Reject a changed chooser or hidden claim as well.
            foreach ($paths as $field=>$entries) {
                $history[$field] = $entries + ($history[$field] ?? []);
            }
            $after = PagePaths::build($named, $language, $history);
            $owners = $after['bySlug'] + $after['aliases'];
            foreach ($old['bySlug'] + $old['aliases'] as $slug=>$id) {
                if (($owners[$slug] ?? null) !== $id) {
                    throw new RuntimeException("Address ownership changed in $language for $slug");
                }
            }
            foreach ($report[$language] as $entry) {
                $expected = $entry['reason'] === 'move' ? $entry['target'] : $entry['from'];
                if (($after['byId'][$entry['id']] ?? null) !== $expected) {
                    throw new RuntimeException('Proposed route cannot be retained');
                }
            }
        }
        if ($reverse && array_filter($delta)) {
            throw new RuntimeException('Cannot reverse a withdrawn or changed claim automatically');
        }
        return compact('registry', 'delta', 'report', 'summary');
    }

    /** Rebuild from current inputs for both preview and execution. Trust no plan file. */
    public static function run(string $home, bool $reverse, ?string $expected): array
    {
        $home = StoragePath::instance($home);
        $store = new Store($home . '/data');
        $state = $store->transaction(static fn(array $state): array => [$state])[0];
        $decisions = Application::decisions($home);
        $edition = InstalledCatalogue::path();
        $proposal = self::propose($state, $decisions === '' ? [] : json_decode($decisions, true, 64, JSON_THROW_ON_ERROR), $reverse);
        $receipt = hash('sha256', serialize(['portable-v1', $home, $reverse, $edition, $decisions, $state, $proposal]));
        $result = ['receipt'=>$receipt, 'summary'=>$proposal['summary'], 'changes'=>$proposal['report']];
        if ($expected === null) {
            return $result;
        }
        if (!hash_equals($receipt, $expected)) {
            throw new RuntimeException('Stale or mismatched preview. Preview the intended operation again.');
        }
        $folder = InstalledCatalogue::folder();
        $lock = null;
        try {
            if ($folder !== null && is_file("$folder/lock")) {
                $lock = fopen(StoragePath::check("$folder/lock"), 'rb');
                if (!$lock || !flock($lock, LOCK_SH | LOCK_NB)) {
                    throw new RuntimeException('The catalogue is changing. Try later.');
                }
            }
            $store->transaction(static function (array &$current) use ($state, $proposal, $edition, $folder, $home, $decisions): array {
                if ($current !== $state || InstalledCatalogue::resolve($folder) !== $edition
                    || Application::decisions($home) !== $decisions) {
                    throw new RuntimeException('The installation changed during preparation.');
                }
                if (array_sum(array_column($proposal['summary'], 'move')) > 0 || !empty($current['portableVersion'])) {
                    $current['pageRegistry'] = $proposal['registry'];
                    $current['portableMoves'] = array_filter($proposal['delta']);
                    if ($current['portableMoves']) {
                        $current['portableVersion'] = 1;
                    } else {
                        unset($current['portableVersion'], $current['portableMoves']);
                    }
                }
                return [];
            });
        } finally {
            if (is_resource($lock)) {
                fclose($lock);
            }
        }
        return $result;
    }
}

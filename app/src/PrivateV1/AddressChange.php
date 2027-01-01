<?php

declare(strict_types=1);

namespace App\PrivateV1;

use RuntimeException;

/** Bilingual slug changes. Only the current instance owner can commit a preview. */
final class AddressChange
{
    /** A proposal never contains drafts, private sources or the full application state. */
    public static function propose(array $state, array $applied, bool $reverse, ?array $input = null): array
    {
        $command = SlugEdit::command($state, $reverse, $input);
        $action = $command['action'];
        $active = $state['slugRevision'] ?? 0;
        $version = $command['revision'] ?? $active;
        $priorRules = PagePaths::rules($state);
        $next = array_replace($state, ['slugRevision'=>$version]);
        $rules = PagePaths::rules($next);
        [$prior, $rows, $eligible] = PagePreparation::inventory($state, $applied);
        $afterRights = $eligible;
        if ($version !== $active) {
            [, , $afterRights] = PagePreparation::inventory($next, $applied);
        }
        $registry = $state['pageRegistry'] ?? [];
        $exceptions = $state['slugExceptions'] ?? [];
        $summary = $report = $moves = $pending = [];
        $undo = $command['restore'] ?? [];
        $manual = isset($command['id']);
        $found = false;
        foreach ($rows as $language => $named) {
            $history = $prior[$language] ?? [];
            $selection = array_keys($afterRights[$language] ?? []);
            $fresh = ($state['portableVersion'] ?? null) === 1
                ? array_keys(array_diff_key($eligible[$language] ?? [], $history['byId'] ?? [])) : [];
            $old = PagePaths::build($named, $language, $history,
                PagePaths::selection($named, $language, $history, $eligible[$language] ?? [], $fresh, $priorRules), $priorRules,
                isset($state['portableVersion']) ? ($eligible[$language] ?? []) : null);
            $offered = $reverse ? $old : PagePaths::build($named, $language, $history, $selection, $rules, $afterRights[$language] ?? []);
            $paths = $registry[$language] ?? [];
            foreach ($old as $field=>$entries) {
                $paths[$field] = $entries + ($paths[$field] ?? []);
            }
            $report[$language] = [];
            $reserved = SlugEdit::claims($history, $paths, $state, $named);
            $candidates = PagePaths::candidates(array_intersect_key($named, $afterRights[$language] ?? []), $language, $rules);
            $priorOffers = $action === 'activate' ? PagePaths::candidates(array_intersect_key($named, $eligible[$language] ?? []), $language, $priorRules) : [];
            foreach ($named as $id => $subject) {
                $from = $old['byId'][$id] ?? null;
                if ($from === null || isset($old['groups'][$id])) {
                    continue;
                }
                $saved = $undo[$language][$id] ?? null;
                if (($reverse && !$saved) || ($manual && ($command['lang'] !== $language || $command['id'] !== (string)$id))) {
                    continue;
                }
                $found = true;
                $pinned = isset($exceptions[$language][$id]);
                $target = $command['slug'] ?? $saved['from'] ?? $candidates[$id] ?? null;
                if ($action === 'activate' && ($priorOffers[$id] ?? null) === $target) {
                    $before = array_replace($subject, ['type'=>PagePaths::namingType($subject, $priorRules)]);
                    $type = array_replace($subject, ['type'=>PagePaths::namingType($subject, $rules)]);
                    if (SlugRules::resolve($priorRules, $before, $language) === SlugRules::resolve($rules, $type, $language)) {
                        if ($target === null) {
                            if (!isset($afterRights[$language][$id])) {
                                $pending[$language]['projection'][] = $id;
                            } else {
                                PagePaths::portable($subject, $language, $rules, $detail);
                                $pending[$language][$detail][] = $id;
                            }
                        }
                        continue;
                    }
                }
                $alias = $action === 'alias';
                $conflict = $target !== null && isset($reserved[$target]) && $reserved[$target] !== (string)$id;
                $reason = match (true) {
                    $reverse && !PagePaths::retainsMove($old, $subject, $saved['to']) => 'changed',
                    !$reverse && !$manual && $pinned => 'exception',
                    !$reverse && !isset($afterRights[$language][$id])
                        && !(isset($command['slug']) && PagePaths::publicLabel($subject, $language, $target)
                            && (!$alias || PagePaths::publicLabel($subject, $language, $from))) => 'projection',
                    $reverse && (!isset($eligible[$language][$id]) || !isset($afterRights[$language][$id]))
                        && !PagePaths::publicLabel($subject, $language, $target) => 'projection',
                    $target === null => 'insufficient',
                    $manual && !PagePaths::editable($from, true) => 'reserved',
                    $from === $target && (($action === 'correct' && !$pinned) || ($action === 'release' && $pinned)
                        || ($reverse && $pinned !== ($saved['pinned'] ?? false))) => 'policy',
                    $from === $target || ($alias && isset($paths['aliases'][$target]) && !$conflict) => 'unchanged',
                    $conflict => 'conflict',
                    (!$manual || $action === 'release') && !$reverse && $offered['byId'][$id] !== $target => 'conflict',
                    $alias => 'alias',
                    default => 'move',
                };
                if (($manual || $reverse) && !in_array($reason, ['move','alias','unchanged','policy'], true)) {
                    throw new RuntimeException("Cannot change this slug ($reason).");
                }
                $entry = compact('id', 'from', 'target', 'reason');
                if ($reason === 'insufficient' || (!$reverse && $rules && !$manual && $reason !== 'projection')) {
                    PagePaths::portable($subject, $language, $rules, $detail);
                    if ($detail !== 'matched') {
                        $entry['detail'] = $detail;
                    }
                }
                $report[$language][] = $entry;
                if ($saved) {
                    unset($undo[$language][$id]);
                }
                if ($reason === 'alias') {
                    $reserved[$target] = $paths['aliases'][$target] = (string)$id;
                    continue;
                }
                if ($reason !== 'move' && $reason !== 'policy') {
                    continue;
                }
                $moves[$language][$id] = ['from'=>$from, 'to'=>$target, 'pinned'=>$pinned];
                if ($action === 'correct' || ($reverse && !empty($saved['pinned']))) {
                    $exceptions[$language][$id] = true;
                } else {
                    unset($exceptions[$language][$id]);
                }
                if ($reason === 'policy') {
                    continue;
                }
                $paths['byId'][$id] = $target;
                unset($paths['aliases'][$target], $paths['bySlug'][$from]);
                $paths['aliases'][$from] = (string)$id;
                $reserved[$target] = $paths['bySlug'][$target] = (string)$id;
            }
            $summary[$language] = array_count_values(array_column($report[$language], 'reason'));
            if ($paths !== []) {
                $registry[$language] = $paths;
            }
            self::verify($language, $named, $old, $paths, $history, $report[$language]);
        }
        if (($manual && !$found) || array_filter($undo)) {
            throw new RuntimeException('Cannot change a withdrawn, hidden or unknown subject.');
        }
        $delta = $moves;
        return compact('registry','delta','report','summary','exceptions','command','pending');
    }

    private static function verify(string $language, array $named, array $old, array $paths, array $history, array $entries): void
    {
        foreach ($paths as $field=>$members) {
            $history[$field] = $members + ($history[$field] ?? []);
        }
        $after = PagePaths::build($named, $language, $history);
        $owners = $after['bySlug'] + $after['aliases'];
        foreach ($old['bySlug'] + $old['aliases'] as $slug=>$id) {
            if (($owners[$slug] ?? null) !== $id) {
                throw new RuntimeException("Slug ownership changed in $language for $slug");
            }
        }
        foreach ($entries as $entry) {
            $expected = $entry['reason'] === 'move' ? $entry['target'] : $entry['from'];
            if (($after['byId'][$entry['id']] ?? null) !== $expected
                || ($entry['reason'] === 'alias' && ($owners[$entry['target']] ?? null) !== (string)$entry['id'])) {
                throw new RuntimeException('Proposed route cannot be retained');
            }
        }
    }

    /** Rebuild from current inputs for both preview and execution. Trust no plan file. */
    public static function run(string $home, bool $reverse, ?string $expected, ?array $input = null): array
    {
        $home = SlugCatalog::home($home);
        $store = new Store($home . '/data');
        $state = $store->transaction(static fn(array $state): array => [$state])[0];
        $decisions = Application::decisions($home);
        $edition = InstalledCatalogue::path();
        $proposal = self::propose($state, $decisions === '' ? [] : json_decode($decisions, true, 64, JSON_THROW_ON_ERROR), $reverse, $input);
        $receipt = hash('sha256', serialize(['slug-change-v2', $home, $reverse, $edition, $decisions, $state, $proposal]));
        $result = ['receipt'=>$receipt, 'intent'=>array_diff_key($proposal['command'], ['restore'=>true]), 'summary'=>$proposal['summary'], 'changes'=>$proposal['report'],
            'pending'=>$proposal['pending']];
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
            $store->transaction(static function (array &$current) use ($state, $proposal, $edition, $folder, $home, $decisions, $receipt): array {
                if ($current !== $state || InstalledCatalogue::resolve($folder) !== $edition
                    || Application::decisions($home) !== $decisions) {
                    throw new RuntimeException('The installation changed during preparation.');
                }
                SlugEdit::install($current, $proposal, $receipt);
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

<?php

declare(strict_types=1);

namespace App\PrivateV1;

use InvalidArgumentException;
use RuntimeException;

/** Administrative intent, permanent ownership and a stack of reversible changes. */
final class SlugEdit
{
    public static function command(array $state, bool $reverse, ?array $input): array
    {
        if ($reverse) {
            $stack = $state['slugUndo'] ?? [];
            if (!$stack) {
                return ['action'=>'legacy-undo', 'reason'=>'Restore the previous allocation.',
                    'restore'=>$state['portableMoves'] ?? []];
            }
            $number = end($stack);
            $last = $state['slugLog'][$number-1] ?? throw new RuntimeException('Unknown operation.');
            return ['action'=>'undo', 'operation'=>$number, 'reason'=>"Reverse operation $number.",
                'restore'=>$last['moves'], 'revision'=>$last['previous'], 'enabled'=>$last['enabled']];
        }
        if ($input === null) {
            return ['action'=>'refresh', 'reason'=>'Reconcile the current public facts with the active rules.'];
        }
        $action = $input['action'] ?? null;
        $reason = SlugCatalog::reason($input['reason'] ?? null);
        if ($action === 'activate' && count($input) === 3 && is_int($input['revision'] ?? null)) {
            SlugCatalog::revision($state, $input['revision']);
            return compact('action','reason') + ['revision'=>$input['revision']];
        }
        if (!in_array($action, ['correct','alias','release'], true)
            || !in_array($input['lang'] ?? null, ['fr','en'], true)
            || !is_string($input['id'] ?? null) || $input['id'] === ''
            || count($input) !== ($action === 'release' ? 4 : 5)) {
            throw new InvalidArgumentException('Use activate, correct, alias or release with the documented fields.');
        }
        $command = compact('action','reason') + ['lang'=>$input['lang'], 'id'=>$input['id']];
        if ($action !== 'release') {
            if (!is_string($input['slug'] ?? null) || !PagePaths::editable($input['slug'])) {
                throw new InvalidArgumentException('Invalid or reserved slug.');
            }
            $command['slug'] = $input['slug'];
        }
        return $command;
    }

    /** Test distinct, even withdrawn, claims separately. A union can conceal a conflicting owner. */
    public static function claims(array $history, array $paths, array $state, array $named): array
    {
        $reserved = [];
        $add = static function (string $slug, string $owner) use (&$reserved): void {
            $reserved[$slug] = isset($reserved[$slug]) && $reserved[$slug] !== $owner ? '' : $owner;
        };
        foreach ($named as $id=>$row) {
            $add((string)$id, (string)$id);
        }
        foreach ($state['legacyPaths'] ?? [] as $slug=>$id) {
            $add((string)$slug, (string)$id);
        }
        foreach ([$history, $paths] as $registry) {
            foreach (['bySlug','aliases'] as $map) {
                foreach ($registry[$map] ?? [] as $slug=>$id) {
                    $add((string)$slug, (string)$id);
                }
            }
            foreach ($registry['byId'] ?? [] as $id=>$slug) {
                $add((string)$slug, (string)$id);
            }
        }
        return $reserved;
    }

    /** Write only reviewed changes. Aliases never return to the available pool. */
    public static function install(array &$state, array $proposal, string $receipt): void
    {
        $command = $proposal['command'];
        $action = $command['action'];
        $previous = $state['slugRevision'] ?? 0;
        $enabled = ($state['portableVersion'] ?? null) === 1;
        $next = $command['revision'] ?? $previous;
        $moves = $proposal['delta'];
        $undo = $action === 'undo';
        $alias = array_sum(array_column($proposal['summary'], 'alias')) > 0;
        if (!$undo && !$moves && !$alias && $previous === $next && !($action === 'activate' && !$enabled)) {
            return;
        }

        $state['pageRegistry'] = $proposal['registry'];
        $state['slugExceptions'] = array_filter($proposal['exceptions']);
        $state['slugRevision'] = $next;
        $number = count($state['slugLog'] ?? []) + 1;
        if ($undo) {
            array_pop($state['slugUndo']);
        } elseif ($action === 'legacy-undo') {
            unset($state['portableMoves']);
        } elseif (!$alias) {
            $state['slugUndo'][] = $number;
        }
        if ($undo ? $command['enabled'] : ($action !== 'legacy-undo' && ($enabled || in_array($action, ['refresh','activate'], true)))) {
            $state['portableVersion'] = 1;
        } else {
            unset($state['portableVersion']);
        }
        unset($command['restore']);
        $state['slugLog'][] = compact('number','command','previous','enabled','moves','receipt')
            + ['time'=>gmdate('c'), 'uid'=>posix_geteuid()];
    }
}

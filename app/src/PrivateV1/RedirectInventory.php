<?php

declare(strict_types=1);

namespace App\PrivateV1;

use RuntimeException;

/** Administrative view of the same prepared routes as the reader, without private page data. */
final class RedirectInventory
{
    /** A cache can serve an older edition during growth. Ask for the current preparation explicitly. */
    public static function read(string $home): array
    {
        $home = SlugCatalog::home($home);
        $store = new Store($home . '/data');
        $state = $store->transaction(static fn(array $state): array => [$state])[0];
        $edition = InstalledCatalogue::path();
        $decisions = Application::decisions($home);
        $views = [];
        foreach (['fr','en'] as $lang) {
            $shelf = PageEdition::prepare($home, $lang);
            $views[$lang] = [$shelf['registry'], $shelf->for(true)['registry']];
        }
        if ($edition !== InstalledCatalogue::resolve(InstalledCatalogue::folder()) || $decisions !== Application::decisions($home)
            || !$store->transaction(static fn(array $latest): array => [$latest === $state])[0]) {
            throw new RuntimeException('Catalogue changed during inspection. Retry.');
        }
        return self::report($state, $views);
    }

    /** Hidden claims are counted, never disclosed. Absence from the export view is not a redirect. */
    public static function report(array $state, array $views): array
    {
        $summary = $rows = [];
        foreach ($views as $lang=>[$read, $export]) {
            $totals = ['primary'=>0, 'redirect'=>0, 'reserved'=>0];
            $claims = $state['pageRegistry'][$lang] ?? [];
            $stored = SlugEdit::claims($claims, [], [], []);
            $totals['reserved'] = count(array_diff_key($stored, $read['bySlug'], $read['aliases']));
            if (array_intersect_key($read['bySlug'], $read['aliases'])
                || array_intersect_key($export['bySlug'], $export['aliases'])) {
                throw new RuntimeException('Ambiguous route.');
            }
            $routes = $read['bySlug'] + $read['aliases'];
            ksort($routes, SORT_STRING);
            foreach ($routes as $path=>$owner) {
                $id = (string)$owner;
                $slug = (string)$path;
                $primary = $read['byId'][$id] ?? null;
                if ($primary === null || (string)($read['bySlug'][$primary] ?? '') !== $id
                    || (isset($stored[$slug]) && (string)$stored[$slug] !== $id)
                    || (isset($read['bySlug'][$slug]) && $primary !== $slug)) {
                    throw new RuntimeException('Inconsistent slug owner.');
                }
                $kind = $slug === $primary ? 'primary' : 'redirect';
                $exportOwner = $export['bySlug'][$slug] ?? $export['aliases'][$slug] ?? null;
                if ($exportOwner !== null && ((string)$exportOwner !== $id || !isset($export['byId'][$id])
                    || (string)($export['bySlug'][$export['byId'][$id]] ?? '') !== $id)) {
                    throw new RuntimeException('Conflicting export owner.');
                }
                ++$totals[$kind];
                $rows[] = compact('lang','id','slug','kind','primary') + [
                    'export'=>$exportOwner !== null,
                    'exportPrimary'=>$exportOwner === null ? null : $export['byId'][$id],
                ];
            }
            $summary[$lang] = $totals;
        }
        return compact('summary','rows');
    }
}

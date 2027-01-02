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

    private static function check(array $registry): void
    {
        $primary = $registry['bySlug'];
        if (array_intersect_key($primary, $registry['aliases'])
            || count($primary) !== count($registry['byId'])) {
            throw new RuntimeException('Ambiguous route.');
        }
        foreach ($primary as $slug=>$id) {
            if (($registry['byId'][$id] ?? null) !== (string)$slug) {
                throw new RuntimeException('Inconsistent primary slug.');
            }
        }
        foreach ($registry['aliases'] as $id) {
            if (!isset($registry['byId'][$id])) {
                throw new RuntimeException('Unknown alias target.');
            }
        }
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
            self::check($read);
            self::check($export);
            $routes = $read['bySlug'] + $read['aliases'];
            ksort($routes, SORT_STRING);
            foreach ($routes as $path=>$owner) {
                $id = (string)$owner;
                $slug = (string)$path;
                $primary = $read['byId'][$id];
                if (isset($stored[$slug]) && (string)$stored[$slug] !== $id) {
                    throw new RuntimeException('Inconsistent slug owner.');
                }
                $kind = $slug === $primary ? 'primary' : 'redirect';
                $exportOwner = $export['bySlug'][$slug] ?? $export['aliases'][$slug] ?? null;
                if ($exportOwner !== null && (string)$exportOwner !== $id) {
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

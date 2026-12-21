<?php

declare(strict_types=1);

namespace App\PrivateV1;

/** Localized query examples, comparison labels and explanations. */
final class MeasureGuide
{
    /** Paired groups in reading order. Keep the two languages independently usable. */
    private const EXAMPLES = [
        ['Relief et eaux', 'Land and water', [
            ['montagnes de plus de 4 000 m', 'mountains over 4 000 m'],
            ['montagne altitude ≥ 2 500 m', 'mountain elevation ≥ 2 500 m'],
            ['montagne altitude < 1,5 km', 'mountain elevation < 1.5 km'],
            ['fleuves de plus de 1 000 km', 'rivers over 1 000 km'],
            ["cours d’eau longueur ≤ 500 km", 'river length ≤ 500 km'],
            ['rivière longueur > 20 km', 'river length > 20 km'],
            ['lac profondeur > 100 m', 'lake depth > 100 m'],
            ['lac profondeur ≤ 25 m', 'lake depth ≤ 25 m'],
        ]],
        ['Villes et monuments', 'Cities and landmarks', [
            ['monument > 300 m', 'monument > 300 m'],
            ['monument hauteur d’origine < 100 m', 'monument original height < 100 m'],
            ['monument hauteur actuelle ≥ 150 m', 'monument current height ≥ 150 m'],
            ['bâtiment hauteur > 200 m', 'building height > 200 m'],
            ['bâtiment hauteur ≤ 50 m', 'building height ≤ 50 m'],
            ['bâtiment hauteur d’origine > 80 m', 'building original height > 80 m'],
            ['tour hauteur ≥ 0,5 km', 'tower height ≥ 0.5 km'],
            ['tour hauteur < 120 m', 'tower height < 120 m'],
        ]],
        ['Ponts et tunnels', 'Bridges and tunnels', [
            ['pont > 100 m', 'bridge > 100 m'],
            ['pont hauteur > 100 m', 'bridge height > 100 m'],
            ['pont longueur > 100 m', 'bridge length > 100 m'],
            ['pont longueur ≥ 2 km', 'bridge length ≥ 2 km'],
            ['pont hauteur ≤ 30 m', 'bridge height ≤ 30 m'],
            ['tunnel longueur > 10 km', 'tunnel length > 10 km'],
            ['tunnel longueur < 800 m', 'tunnel length < 800 m'],
            ['tunnel longueur ≥ 1,5 km', 'tunnel length ≥ 1.5 km'],
        ]],
        ['À une date donnée', 'At a given date', [
            ['monument > 300 m @ 2000-01-01', 'monument > 300 m @ 2000-01-01'],
            ['tour hauteur > 200 m @ 1990-12-31', 'tower height > 200 m @ 1990-12-31'],
            ['bâtiment hauteur ≥ 50 m @ 1950-06-30', 'building height ≥ 50 m @ 1950-06-30'],
            ['lac profondeur > 50 m @ 2010-03-01', 'lake depth > 50 m @ 2010-03-01'],
            ['fleuve longueur ≥ 800 km @ 2020-01-01', 'river length ≥ 800 km @ 2020-01-01'],
            ['pont longueur > 1 km @ 1980-12-31', 'bridge length > 1 km @ 1980-12-31'],
            ['montagne altitude > 3 km @ 2015-09-01', 'mountain elevation > 3 km @ 2015-09-01'],
            ['tunnel longueur ≥ 5 km @ 2005-01-01', 'tunnel length ≥ 5 km @ 2005-01-01'],
        ]],
        ['Planètes', 'Planets', [
            ['planète rayon moyen volumétrique > 6 000 km', 'planet volumetric mean radius > 6 000 km'],
            ['planètes rayon moyen volumétrique ≤ 6 371,000 km', 'planets volumetric mean radius ≤ 6 371.000 km'],
        ]],
    ];

    /** Syntax candidates. PageSearch checks them against the active reading edition. */
    public static function examples(string $lang): array
    {
        $index = $lang === 'fr' ? 0 : 1;
        $groups = [];
        foreach (self::EXAMPLES as $group) {
            $groups[$group[$index]] = array_column($group[2], $index);
        }
        return $groups;
    }

    /** Clarify the property without changing the comparison, its scope or the date. */
    public static function choices(array $filter, string $lang): array
    {
        $fr = $lang === 'fr';
        $suffix = ' ' . $filter['operator'] . ' ' . self::amount($filter['metres'], $fr) . ' m'
            . ($filter['asOf'] === null ? '' : ' @ ' . $filter['asOf']);
        if (mb_strlen('pont longueur' . $suffix) > 512) {
            $suffix = str_replace(' ', '', $suffix);
            if (mb_strlen('pont longueur' . $suffix) > 512) {
                throw new \InvalidArgumentException($fr
                    ? 'Réduisez la précision du seuil pour préciser la mesure du pont.'
                    : 'Shorten the threshold to select a bridge measurement.');
            }
        }
        return [
            ['property'=>'length', 'query'=>($fr ? 'pont longueur' : 'bridge length') . $suffix],
            ['property'=>'height', 'query'=>($fr ? 'pont hauteur' : 'bridge height') . $suffix],
        ];
    }

    public static function amount(string $metres, bool $fr): string
    {
        [$integer, $fraction] = explode('.', $metres, 2) + [1=>''];
        $grouped = strrev(implode(' ', str_split(strrev($integer), 3)));
        return $grouped . ($fraction === '' ? '' : ($fr ? ',' : '.') . $fraction);
    }

    /** Keep large thresholds readable without using binary floating point. */
    public static function distance(string $metres, bool $fr): string
    {
        [$integer, $fraction] = explode('.', $metres, 2) + [1=>''];
        if (strlen($integer) <= 3) {
            return self::amount($metres, $fr) . ' m';
        }
        $decimal = rtrim(substr($integer, -3) . $fraction, '0');
        $km = substr($integer, 0, -3) . ($decimal === '' ? '' : '.' . $decimal);
        return self::amount($km, $fr) . ' km';
    }

    public static function description(array $filter, string $lang): string
    {
        $fr = $lang === 'fr';
        $names = $fr
            ? ['monument'=>'Monuments', 'building'=>'Bâtiments', 'tower'=>'Tours', 'mountain'=>'Montagnes',
                'river'=>'Cours d’eau', 'bridge'=>'Ponts', 'tunnel'=>'Tunnels', 'lake'=>'Lacs', 'planet'=>'Planètes']
            : ['monument'=>'Monuments', 'building'=>'Buildings', 'tower'=>'Towers', 'mountain'=>'Mountains',
                'river'=>'Rivers', 'bridge'=>'Bridges', 'tunnel'=>'Tunnels', 'lake'=>'Lakes', 'planet'=>'Planets'];
        $labels = $fr
            ? ['length'=>'Longueur totale', 'height'=>'Hauteur totale', 'elevation'=>'Altitude',
                'depth'=>'Profondeur maximale', 'volumetric_mean_radius'=>'Rayon moyen volumétrique']
            : ['length'=>'Total length', 'height'=>'Overall height', 'elevation'=>'Elevation',
                'depth'=>'Maximum depth', 'volumetric_mean_radius'=>'Volumetric mean radius'];
        $property = $filter['scope'] === 'original' ? ($fr ? 'Hauteur d’origine' : 'Original height')
            : $labels[$filter['property']];
        $op = ['<='=>'≤', '>='=>'≥'][$filter['operator']] ?? $filter['operator'];
        $name = match ($filter['subtype'] ?? null) {
            'fleuve' => $fr ? 'Fleuves' : 'Rivers flowing to the sea',
            'riviere' => $fr ? 'Rivières' : 'Rivers classified as rivières',
            default => $names[$filter['category']],
        };
        return $name . ' · ' . $property . ' ' . $op . ' '
            . self::distance($filter['metres'], $fr)
            . ($filter['asOf'] === null ? '' : ($fr ? ' au ' : ' as of ') . $filter['asOf']);
    }

    public static function explanation(string $code, string $lang): string
    {
        [$fr, $en] = match ($code) {
            'attributed' => ['Cette mesure est attribuée à une source précise.', 'This measurement is attributed to a specific source.'],
            'approximate' => ['La valeur publiée est approximative.', 'The published value is approximate.'],
            'disputed' => ['La mesure publiée est contestée.', 'The published measurement is disputed.'],
            'conflicting' => [
                'Les mesures publiées diffèrent par leur valeur, leur date ou leur périmètre.',
                'The published measurements differ in value, date or scope.',
            ],
            'after_cutoff' => [
                'La date attestée de la mesure est postérieure à la date de comparaison.',
                'The recorded measurement date is later than the comparison date.',
            ],
            'missing_date' => [
                'La date requise pour la comparaison n’est pas indiquée.',
                'The date required for the comparison is missing.',
            ],
        };
        return $lang === 'fr' ? $fr : $en;
    }
}

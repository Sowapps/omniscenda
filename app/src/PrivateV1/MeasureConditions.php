<?php

declare(strict_types=1);

namespace App\PrivateV1;

final class MeasureConditions
{
    // Reviewed readings of existing prose. Match the exact wording and value
    // in the authorized projection before attaching any of these conditions.
    private const HEIGHTS = [
        // Statue of Liberty
        'article-cda367cd88bd13ff89a6d50e' => ['92,99 m',
            'Le monument mesure 92,99 m du sol à la pointe de la torche, dont 46,05 m au-dessus du piédestal.',
            ['heightConvention'=>'ground_to_torch_tip']],
        // Gateway Arch
        'article-f1d55dc9cf036841aabb9d35' => ['192 m',
            'La hauteur maximale et la largeur mesurée entre les faces extérieures des deux pieds valent chacune 192 m, selon l’arrondi du National Park Service.',
            ['heightConvention'=>'maximum_height', 'qualifiers'=>['rounded']]],
        // Washington Monument
        'article-5b49a198ff723c47150faca0' => ['169,29 m',
            'La FAQ du National Park Service indique une hauteur de 555 pieds et 5⅛ pouces, soit environ 169,29 m',
            ['qualifiers'=>['approximate']]],
        // Eiffel Tower
        'article-37bb9179d0fa202e6518efaa' => ['330 m',
            'La pose d’une antenne de radio numérique DAB+ en mars 2022 a relevé le point culminant à 330 m.',
            ['heightConvention'=>'including_antenna', 'documentedFrom'=>'2022-03']],
        // CN Tower
        'article-7e9f23fba04a52ca1100dfca' => ['553,33 m',
            'La hauteur de la base au sommet de cette antenne est de 553,33 m.',
            ['heightConvention'=>'base_to_antenna_tip']],
        // Empire State Building
        'article-d4189714bdffa764b63caee9' => ['443 m',
            'La hauteur de 443 m se mesure du sol à la pointe de l’antenne, au-dessus des observatoires.',
            ['heightConvention'=>'ground_to_antenna_tip']],
    ];

    public static function forFact(
        array $page, array $item, ?string $date, array $cited, array $filter,
        bool $antenna, array $qualifiers = []
    ): array {
        $conditions = [];
        if ($date !== null) {
            $conditions['datePrecision'] = match (strlen($date)) {
                4 => 'year', 7 => 'month', 10 => 'day',
            };
        }
        if ($antenna) {
            $conditions['heightConvention'] = 'including_antenna';
        }
        if ($qualifiers !== []) {
            $conditions['qualifiers'] = $qualifiers;
        }
        $context = self::context($page, $item, $cited, $filter);
        if ($context !== null) {
            $qualifiers = array_unique([...$qualifiers, ...($context['qualifiers'] ?? [])]);
            $conditions = $context + $conditions;
            if ($qualifiers !== []) {
                $conditions['qualifiers'] = array_values($qualifiers);
            }
        }
        return $conditions === [] ? [] : ['conditions'=>$conditions];
    }

    private static function context(array $page, array $item, array $cited, array $filter): ?array
    {
        $value = $item['value'];
        $label = MeasureQuery::normalize($item['title']);
        $match = null;
        if ($filter['property'] === 'height' && $filter['scope'] === 'current' && $label === 'hauteur') {
            [$expected, $excerpt, $conditions] = self::HEIGHTS[$page['subject_id']] ?? [null, '', []];
            if ($expected !== null && $value === $expected) {
                $match = static fn(string $text): bool => str_contains($text, $excerpt);
            }
        } elseif ($filter['property'] === 'depth' && $label === 'profondeur maximale'
            && is_string($value) && preg_match('/\A[0-9]+ m\z/', $value) === 1) {
            // Require the maximum, the value and the water level in one sentence.
            $number = preg_quote($value, '~');
            $pattern = "~(?:À basses eaux, sa profondeur maximale (?:atteint|est de) $number"
                . "|Sa profondeur maximale (?:est de $number à basses eaux|à basses eaux est de $number))\\.~u";
            $match = static fn(string $text): bool => preg_match($pattern, $text) === 1;
            $conditions = ['waterLevelReference'=>'low_water'];
        }
        if ($match === null) {
            return null;
        }

        $sourceIds = array_column($page['sources'], 'id');
        $factRefs = array_keys($cited);
        foreach (self::paragraphs($page['body']) as $paragraph) {
            $refs = $paragraph['refs'] ?? [];
            if (($paragraph['key'] ?? '') === '' || $refs === []
                || array_diff($refs, $sourceIds) !== []
                || array_diff($factRefs, $refs) !== [] || !$match($paragraph['text'])) {
                continue;
            }
            $alternate = self::alternateHeight($page['subject_id'], $paragraph, $cited);
            if ($alternate !== null) {
                $conditions['alternateHeight'] = $alternate;
            }
            return $conditions + ['contextEvidence'=>[
                'anchor'=>$paragraph['key'],
                'sources'=>$factRefs,
            ]];
        }
        return null;
    }

    private static function alternateHeight(string $subject, array $paragraph, array $cited): ?array
    {
        if ($subject === 'article-cda367cd88bd13ff89a6d50e') {
            return ['metres'=>'46.05', 'heightConvention'=>'pedestal_to_torch_tip', 'sources'=>array_keys($cited)];
        }
        if ($subject !== 'article-5b49a198ff723c47150faca0'
            || !str_contains($paragraph['text'], 'Pour son relevé de 2013–2014, le National Geodetic Survey publie une hauteur architecturale de 169,046 m selon les critères du CTBUH.')) {
            return null;
        }
        foreach ($paragraph['refs'] as $ref) {
            if (str_starts_with($ref, $subject . ':') && str_ends_with($ref, ':source-ce26d74dfe61cfa032a7e269')) {
                return [
                    'metres'=>'169.046', 'heightConvention'=>'architectural_ctbuh',
                    'surveyYears'=>['2013', '2014'], 'sources'=>[$ref],
                ];
            }
        }
        return null;
    }

    private static function paragraphs(array $nodes): \Generator
    {
        foreach ($nodes as $node) {
            if ($node['kind'] === 'paragraph') {
                yield $node;
            } elseif (in_array($node['kind'], ['section', 'layout'], true)) {
                yield from self::paragraphs($node['children'] ?? []);
            }
        }
    }
}

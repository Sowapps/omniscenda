<?php

declare(strict_types=1);

namespace App\PrivateV1;

final class MeasureConditions
{
    // Each entry records the reviewed value, revision-qualified citation and complete public paragraph.
    private const HEIGHTS = [
        // Statue of Liberty
        'article-cda367cd88bd13ff89a6d50e' => [
            '92,99 m',
            'article-cda367cd88bd13ff89a6d50e:1:source-515e2a099ca0bce5c1f02654',
            'Le monument mesure 92,99 m du sol à la pointe de la torche, dont 46,05 m au-dessus du piédestal. La torche en place date de 1986 et l’originale est conservée au musée de la Statue de la Liberté.',
            ['heightConvention'=>'ground_to_torch_tip'],
        ],
        // Gateway Arch
        'article-f1d55dc9cf036841aabb9d35' => [
            '192 m',
            'article-f1d55dc9cf036841aabb9d35:1:source-706f57651a4f7bb0ac38a3e1',
            'La hauteur maximale et la largeur mesurée entre les faces extérieures des deux pieds valent chacune 192 m, selon l’arrondi du National Park Service. Des navettes à capsules desservent la salle d’observation aménagée au sommet.',
            ['heightConvention'=>'maximum_height', 'qualifiers'=>['rounded']],
        ],
        // Washington Monument
        'article-5b49a198ff723c47150faca0' => [
            '169,29 m',
            'article-5b49a198ff723c47150faca0:2:source-deb7b0c46bbdd74f8c43fd75',
            'La FAQ du National Park Service indique une hauteur de 555 pieds et 5⅛ pouces, soit environ 169,29 m, et situe la salle d’observation à 152,4 m. Pour son relevé de 2013–2014, le National Geodetic Survey publie une hauteur architecturale de 169,046 m selon les critères du CTBUH.',
            ['qualifiers'=>['approximate']],
        ],
        // Eiffel Tower
        'article-37bb9179d0fa202e6518efaa' => [
            '330 m',
            [
                'article-37bb9179d0fa202e6518efaa:1:source-74a1b502c8873e4898607bf0',
                'article-37bb9179d0fa202e6518efaa:2:source-74a1b502c8873e4898607bf0',
            ],
            'En 2000, l’ajout d’une antenne UHF et de son support pour la télévision numérique terrestre a porté la hauteur à 324 m. La pose d’une antenne de radio numérique DAB+ en mars 2022 a relevé le point culminant à 330 m.',
            ['heightConvention'=>'including_antenna', 'documentedFrom'=>'2022-03'],
        ],
        // CN Tower
        'article-7e9f23fba04a52ca1100dfca' => [
            '553,33 m',
            'article-7e9f23fba04a52ca1100dfca:1:source-6677c777419a13e07821ea8f',
            'L’antenne sommitale a été assemblée en 39 éléments mis en place par hélicoptère en 1975. La hauteur de la base au sommet de cette antenne est de 553,33 m. La tour a ouvert au public le 26 juin 1976.',
            ['heightConvention'=>'base_to_antenna_tip'],
        ],
        // Empire State Building
        'article-d4189714bdffa764b63caee9' => [
            '443 m',
            'article-d4189714bdffa764b63caee9:1:source-dc0dfe113847e3560a5fe51a',
            'L’observatoire du 86e étage est à ciel ouvert, tandis que celui du 102e étage est aménagé dans un espace fermé. La hauteur de 443 m se mesure du sol à la pointe de l’antenne, au-dessus des observatoires.',
            ['heightConvention'=>'ground_to_antenna_tip'],
        ],
    ];

    private const LOW_WATER_DEPTHS = [
        // Lake Superior
        'article-57ef3a841a3aeaed00e8009f' => [
            '406 m',
            'article-57ef3a841a3aeaed00e8009f:1:source-7a05049a10e3beb110624653',
            'Le lac Supérieur est l’un des Grands Lacs d’Amérique du Nord, façonnés par les glaciers de la dernière période glaciaire. À basses eaux, sa profondeur maximale atteint 406 m.',
        ],
        // Lake Michigan
        'article-f1fa96925deee379f7343acd' => [
            '282 m',
            // Bind each complete introduction to its own EPA citation.
            [
                'article-f1fa96925deee379f7343acd:1:source-2dff1f45c01c4c73175850b5' =>
                    '5824c062ab6011c4e8fd6ac319acbeaef13e13c451968836f604d4870f799d07',
                'article-f1fa96925deee379f7343acd:2:source-2dff1f45c01c4c73175850b5' =>
                    '66c2649c2e1b9da44ef8844dd0be259ced3cb63e376e75b45e346a8e19292ead',
                'article-f1fa96925deee379f7343acd:3:source-2dff1f45c01c4c73175850b5' =>
                    '6c117ec6d3aeaa03c38f462d33e9dc271704637a07fafd564e42109650082994',
            ],
            null,
        ],
        // Lake Huron
        'article-d99146fcd691b7c78f901bae' => [
            '229 m',
            [
                'article-d99146fcd691b7c78f901bae:1:source-874c2dba0f0f18453cb90a90' =>
                    'e1c8ccb665d5e96c789e87fbeee6a659309129de4e62109a79414c1adafdd96d',
                'article-d99146fcd691b7c78f901bae:2:source-874c2dba0f0f18453cb90a90' =>
                    '5274d5aa705fb944ed4621360e5ee1123d765de4f6003357eacacb585d854bf9',
            ],
            null,
        ],
        // Lake Erie
        'article-b6f72af825c7832a1e3e4e38' => [
            '64 m',
            'article-b6f72af825c7832a1e3e4e38:1:source-022e49d3ffa2c4c4a1274d40',
            'Le lac Érié fait partie des Grands Lacs d’Amérique du Nord. À basses eaux, sa profondeur maximale est de 64 m.',
        ],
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
        $subject = $page['subject_id'];
        $label = MeasureQuery::normalize($item['title']);
        $review = match (true) {
            $filter['property'] === 'height' && $filter['scope'] === 'current' && $label === 'hauteur'
                => self::HEIGHTS[$subject] ?? null,
            $filter['property'] === 'depth' && $label === 'profondeur maximale'
                => self::LOW_WATER_DEPTHS[$subject] ?? null,
            default => null,
        };
        if ($review === null) {
            return null;
        }
        [$value, $citations, $text] = $review;
        $digests = $text === null ? array_intersect_key($citations, $cited) : [];
        $reviewed = $text === null ? $digests : array_intersect_key($cited, array_flip((array) $citations));
        if ($item['value'] !== $value || $reviewed === []) {
            return null;
        }

        $conditions = $review[3] ?? ['waterLevelReference'=>'low_water'];
        $sourceIds = array_column($page['sources'], 'id');
        $factRefs = array_keys($cited);
        foreach (self::paragraphs($page['body']) as $paragraph) {
            $refs = $paragraph['refs'] ?? [];
            $matches = $text === null
                ? in_array(hash('sha256', $paragraph['text']), $digests, true)
                : $paragraph['text'] === $text;
            if (!$matches || ($paragraph['key'] ?? '') === ''
                || array_diff($refs, $sourceIds) !== [] || array_diff($factRefs, $refs) !== []) {
                continue;
            }
            $alternate = self::alternateHeight($subject, $refs, $factRefs);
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

    private static function alternateHeight(string $subject, array $refs, array $factRefs): ?array
    {
        if ($subject === 'article-cda367cd88bd13ff89a6d50e') {
            return ['metres'=>'46.05', 'heightConvention'=>'pedestal_to_torch_tip', 'sources'=>$factRefs];
        }
        $survey = 'article-5b49a198ff723c47150faca0:2:source-ce26d74dfe61cfa032a7e269';
        if ($subject === 'article-5b49a198ff723c47150faca0' && in_array($survey, $refs, true)) {
            return [
                'metres'=>'169.046', 'heightConvention'=>'architectural_ctbuh',
                'surveyYears'=>['2013', '2014'], 'sources'=>[$survey],
            ];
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

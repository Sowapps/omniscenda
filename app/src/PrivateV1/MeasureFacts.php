<?php

declare(strict_types=1);

namespace App\PrivateV1;

final class MeasureFacts
{
    private const EXPLANATION_LIMIT = 20;
    private const NUMBER = '[0-9]+(?:[.,][0-9]+)?|[0-9]{1,3}(?:\h[0-9]{3})+(?:[.,][0-9]+)?';
    private const UNIT = 'km|kilometres?|kilometers?|m|metres?|meters?';
    private const DATE = '[0-9]{4}(?:-[0-9]{2}(?:-[0-9]{2})?)?|[a-z]+ [0-9]{4}';
    private const ORIGINAL_HEIGHT = "(?:hauteur (?:d'|a l')origine|hauteur (?:initiale|originale)|original height)";
    private const ANTENNA = 'avec antenne|including (?:the )?antenna';
    private const MONTHS = [
        'janvier' => 1, 'fevrier' => 2, 'mars' => 3, 'avril' => 4, 'mai' => 5, 'juin' => 6,
        'juillet' => 7, 'aout' => 8, 'septembre' => 9, 'octobre' => 10, 'novembre' => 11, 'decembre' => 12,
        'january' => 1, 'february' => 2, 'march' => 3, 'april' => 4, 'may' => 5, 'june' => 6,
        'july' => 7, 'august' => 8, 'september' => 9, 'october' => 10, 'november' => 11, 'december' => 12,
    ];

    /**
     * Compare facts in one authorized, localized projection keyed by page ID.
     *
     * @param array{category: string, property: string, operator: string, metres: string,
     *     scope: 'current'|'original', asOf: ?string} $filter
     */
    public static function find(
        array|PageRows $pages,
        array $filter,
        string $lang,
        bool &$comparable = false,
        ?array &$explanations = null
    ): array {
        $comparable = false;
        $explanations = ['items'=>[], 'truncated'=>false];
        $category = $filter['category'];
        $property = $filter['property'];
        $original = $filter['scope'] === 'original';
        $monument = $category === 'monument';
        $pattern = self::labelPattern($category, $property, $original);
        if ($pattern === null) {
            return [];
        }

        $asOf = $filter['asOf'];
        $cutoff = $filter['evaluatedOn'] ?? $asOf ?? gmdate('Y-m-d');
        $french = $lang === 'fr';
        $needsStart = $monument && !$original;
        $undatedPattern = $needsStart ? self::labelPattern($category, $property, false, true) : null;
        $hits = [];
        $lights = PageSearch::lights($pages);
        ksort($lights, SORT_STRING);
        foreach ($lights as $id => $light) {
            // The type tells which pages can answer. Only these are opened.
            if (!$light['technical'] || MeasureQuery::category($light['type'] ?? '') !== $category) {
                continue;
            }
            $page = $pages[$id];
            $type = $page['technical']['type'] ?? '';
            if (($page['subject_id'] ?? '') === '' || $type === '') {
                continue;
            }
            if (MeasureQuery::category($type) !== $category
                || (isset($filter['subtype']) && MeasureQuery::normalize($type) !== $filter['subtype'])) {
                continue;
            }

            $sources = array_column($page['sources'] ?? [], null, 'id');
            $facts = [];
            $disputed = false;
            $seen = [];
            foreach (self::directFacts($page['body']) as [$node, $item]) {
                $refs = array_fill_keys($item['refs'] ?? [], true);
                $cited = array_intersect_key($sources, $refs);
                $titles = array_column($cited, 'title');
                if ($refs === [] || count($titles) !== count($refs)) {
                    continue;
                }
                $label = MeasureQuery::normalize($item['title']);
                // An explicit attribution is context, never a strict measurement.
                $unqualified = self::unattributedLabel($label);
                $attributed = $unqualified !== null;
                $label = $unqualified ?? $label;
                if (preg_match($pattern, $label, $parts, PREG_UNMATCHED_AS_NULL) !== 1
                    && ($undatedPattern === null
                        || preg_match($undatedPattern, $label, $parts, PREG_UNMATCHED_AS_NULL) !== 1)) {
                    continue;
                }
                $date = isset($parts['date']) ? self::date($parts['date']) : null;
                if (isset($parts['date']) && $date === null) {
                    continue;
                }
                // A dispute can use a range or words instead of a single number.
                $value = $item['value'] ?? null;
                $isDisputed = $item['status'] === 'disputed';
                $fact = self::measurement($label, $parts, $value, $monument);
                // A year or month is compared at the precision attested by the source.
                $dateReason = $date === null
                    ? ($asOf !== null || $needsStart ? 'missing_date' : null)
                    : ($date > substr($cutoff, 0, strlen($date)) ? 'after_cutoff' : null);
                $disputed = $disputed || (!$attributed && $isDisputed && $dateReason === null);
                $approximate = $fact !== null
                    ? $item['status'] === 'estimated'
                    : (!$isDisputed && is_string($value) && self::qualifiedValue($label, $parts, $value, $monument));
                $reason = $attributed ? 'attributed'
                    : ($dateReason ?? ($isDisputed ? 'disputed' : ($approximate ? 'approximate' : null)));
                if ($reason !== null) {
                    $qualifiers = array_keys(array_filter([
                        'attributed'=>$attributed, 'disputed'=>$isDisputed, 'approximate'=>$approximate,
                    ]));
                    if (!$explanations['truncated'] && ($fact !== null || $isDisputed || $approximate)
                        && (is_int($value) || is_float($value) || (is_string($value) && trim($value) !== ''))) {
                        // The same facts may appear in multiple direct facts blocks.
                        $key = serialize([$reason, $item['title'], $value, $item['status'], $date, $refs]);
                        if (!isset($seen[$key])) {
                            $seen[$key] = true;
                            self::explain($explanations, $page, (string) $id, $reason, [
                                self::evidence($page, $node, $item, $date, $cited)
                                + MeasureConditions::forFact($date, $fact[1] ?? false, $qualifiers),
                            ], $lang);
                        }
                    }
                    continue;
                }
                if ($fact === null || count($facts) >= 2) {
                    continue;
                }
                [$metres, $antenna] = $fact;
                $key = implode(':', [$metres, $date, $antenna]);
                $facts[$key] ??= [$metres, $date, $antenna, $node, $item, $cited, $titles];
                if (count($facts) === 2) {
                    $pair = [];
                    foreach ($facts as [, $start, $includesAntenna, $anchor, $statement, $citations]) {
                        $pair[] = self::evidence($page, $anchor, $statement, $start, $citations)
                            + MeasureConditions::forFact($start, $includesAntenna);
                    }
                    self::explain($explanations, $page, (string) $id, 'conflicting', $pair, $lang);
                }
            }
            if ($facts === [] || $disputed || count($facts) > 1) {
                continue;
            }
            [$metres, $date, $antenna, $anchor, $item, $cited, $titles] = reset($facts);
            $comparable = true;
            if (!self::matches($metres, $filter['metres'], $filter['operator'])) {
                continue;
            }

            $context = $monument
                ? self::monumentContext($metres, $date, $antenna, $original, $french)
                : "{$item['title']} – " . self::valueText($item['value']);
            $hits[$id] = [
                'id' => (string) $id,
                'title' => $page['title'],
                'type' => $type,
                'context' => $context . ' · ' . implode(' · ', array_unique($titles)),
                // The projection does not assign a language to source titles.
                'context_lang' => 'und',
                'anchor' => $anchor,
                'reason' => $french ? 'Mesure attestée' : 'Documented measurement',
                'measurement' => [
                    'originalValue' => $item['value'],
                    'originalLabel' => $item['title'],
                    'metres' => $metres,
                    'property' => $property,
                    'scope' => $filter['scope'],
                    'validFrom' => $date,
                    'sources' => self::sourceTitles($cited),
                    'language' => $item['lang'] ?? 'und',
                ] + MeasureConditions::forFact($date, $antenna),
            ];
        }
        return array_values($hits);
    }

    private static function explain(
        array &$explanations, array $page, string $id, string $reason, array $evidence, string $lang
    ): void {
        if (count($explanations['items']) >= self::EXPLANATION_LIMIT) {
            $explanations['truncated'] = true;
            return;
        }
        $explanations['items'][] = [
            'id'=>$id, 'title'=>$page['title'], 'language'=>$page['lang'] ?? 'und',
            'code'=>$reason, 'reason'=>MeasureGuide::explanation($reason, $lang), 'evidence'=>$evidence,
        ];
    }

    private static function evidence(array $page, string $anchor, array $item, ?string $date, array $cited): array
    {
        return [
            'anchor'=>$anchor, 'originalLabel'=>$item['title'], 'originalValue'=>$item['value'],
            'language'=>$item['lang'] ?? 'und', 'validFrom'=>$date, 'status'=>$item['status'],
            'sources'=>self::sourceTitles($cited),
        ] + (isset($page['url']) ? ['url'=>$page['url'] . '#' . rawurlencode($anchor)] : []);
    }

    private static function sourceTitles(array $cited): array
    {
        return array_values(array_map(
            static fn (array $source): array => ['id'=>$source['id'], 'title'=>$source['title']],
            $cited
        ));
    }

    /** The facts that a page states of its own subject. */
    public static function directFacts(array $nodes): \Generator
    {
        foreach ($nodes as $node) {
            if (in_array($node['kind'], ['section', 'layout'], true)) {
                yield from self::directFacts($node['children'] ?? []);
                continue;
            }
            if ($node['kind'] !== 'facts' || ($node['key'] ?? '') === '') {
                continue;
            }
            foreach ($node['items'] as $item) {
                if (in_array($item['status'] ?? '', ['documented', 'estimated', 'disputed'], true)
                    && !isset($item['target'])) {
                    yield [$node['key'], $item];
                }
            }
        }
    }

    private static function unattributedLabel(string $label): ?string
    {
        $unit = ' *\((?:' . self::UNIT . ')\)';
        $pattern = '~\A(?<baseLabel>.+?)(?:(?<wrapped> *,? *\() *| *, *| )'
            . '(?:selon|according to) +(?<source>.*?)(?<sourceUnit>' . $unit . ')?'
            . '(?(wrapped) *\)(?<outerUnit>' . $unit . ')?)\z~u';
        if (preg_match($pattern, $label, $parts, PREG_UNMATCHED_AS_NULL) !== 1
            || preg_match('/[\p{L}\p{N}]/u', $parts['source']) !== 1) {
            return null;
        }

        // Keep units in the label passed to the existing property and measurement grammar.
        return $parts['baseLabel'] . $parts['sourceUnit'] . $parts['outerUnit'];
    }

    private static function labelPattern(
        string $category, string $property, bool $original, bool $undatedMonument = false
    ): ?string {
        $label = match ("$category:$property") {
            'monument:height', 'building:height', 'tower:height', 'bridge:height' =>
                'hauteur(?: totale)?(?: actuelle)?|(?:current )?(?:(?:overall|total) )?height',
            'river:length', 'bridge:length', 'tunnel:length' => 'longueur(?: totale)?|(?:(?:overall|total) )?length',
            'mountain:elevation' => 'altitude|elevation',
            'lake:depth' => 'profondeur max(?:imale|imum|\.?)|(?:maximum|max\.?) depth',
            'planet:volumetric_mean_radius' => MeasureQuery::VOLUMETRIC_MEAN_RADIUS_LABEL_PATTERN,
            default => null,
        };
        if ($label === null || ($original && $property !== 'height')) {
            return null;
        }

        $unit = self::UNIT;
        $suffix = "(?: (?:en|in) (?<labelUnit>$unit)| *\((?<bracketUnit>$unit)\))?";
        if ($category === 'monument' && !$undatedMonument) {
            // Preserve the label and period grammar used by PageSearch::findByHeight.
            $period = $original
                ? self::ORIGINAL_HEIGHT . '(?: (?:en|in) (?<date>.+?))?'
                : '(?:hauteur (?:totale(?: actuelle)?(?: avec antenne)?|avec antenne)|'
                    . '(?:current )?(?:(?:overall|total) height(?: including (?:the )?antenna)?|'
                    . 'height including (?:the )?antenna))'
                    . ' (?:depuis|since) (?<date>.+?)';
            return "~\A$period$suffix\z~";
        }

        if ($original) {
            $label = "hauteur(?: totale)? (?:(?:d'|a l')origine|initiale|originale)"
                . '|(?:original|initial) (?:(?:overall|total) )?height';
        } elseif ($property === 'height') {
            $label = "(?:$label)(?: (?<antenna>" . self::ANTENNA . '))?';
        }
        if ($undatedMonument) {
            return "~\A(?:$label)$suffix\z~";
        }
        $date = self::DATE;
        $marker = $original ? 'depuis|since|en|in' : 'depuis|since';
        $earlyUnit = "(?: (?:en|in) (?<earlyLabelUnit>$unit)| *\((?<earlyBracketUnit>$unit)\))?";
        return "~\A(?:$label)$earlyUnit(?: (?:$marker) (?<date>$date)$suffix)?\z~";
    }

    /** Expand numeric JSON without display rounding. Text facts keep their original spelling. */
    public static function valueText(string|int|float $value): string
    {
        if (!is_float($value)) {
            return (string) $value;
        }
        $json = json_encode($value, JSON_THROW_ON_ERROR);
        if (!str_contains($json, 'e')) {
            return $json;
        }
        [$mantissa, $exponent] = explode('e', $json);
        $sign = str_starts_with($mantissa, '-') ? '-' : '';
        [$whole, $fraction] = explode('.', ltrim($mantissa, '-')) + [1=>''];
        $digits = $whole . rtrim($fraction, '0');
        $point = strlen($whole) + (int) $exponent;
        if ($point <= 0) {
            return $sign . '0.' . str_repeat('0', -$point) . $digits;
        }
        if ($point >= strlen($digits)) {
            return $sign . str_pad($digits, $point, '0');
        }
        return $sign . substr($digits, 0, $point) . '.' . substr($digits, $point);
    }

    private static function measurement(string $label, array $labelParts, mixed $value, bool $monument): ?array
    {
        if (!is_string($value) && !is_int($value) && !is_float($value)) {
            return null;
        }
        $number = MeasureQuery::normalize(self::valueText($value));
        $unit = self::UNIT;
        $valuePattern = '~\A(?<amount>' . self::NUMBER . ")\h*(?<unit>$unit)?\z~u";
        if (preg_match($valuePattern, $number, $valueParts, PREG_UNMATCHED_AS_NULL) !== 1) {
            return null;
        }
        $units = array_filter([
            $valueParts['unit'],
            $labelParts['labelUnit'] ?? $labelParts['bracketUnit'] ?? null,
            $labelParts['earlyLabelUnit'] ?? $labelParts['earlyBracketUnit'] ?? null,
        ]);
        if ($units === [] || count(array_unique(array_map(static fn (string $unit): string => $unit[0], $units))) > 1) {
            return null;
        }
        $metres = MeasureQuery::metres($valueParts['amount'], reset($units));
        if ($monument && $metres === '0') {
            return null;
        }
        $antenna = $monument
            ? str_contains($label, 'avec antenne') || str_contains($label, 'including')
            : isset($labelParts['antenna']);
        return [$metres, $antenna];
    }

    private static function qualifiedValue(string $label, array $parts, string $value, bool $monument): bool
    {
        $text = MeasureQuery::normalize($value);
        $prefix = 'environ|approximativement|approximat(?:ely|e)|about|around|roughly|circa|ca\.|approx\.?|~|≈';
        if (preg_match("/\A(?:$prefix) *(?<value>.+)\z/u", $text, $match) === 1) {
            return self::measurement($label, $parts, $match['value'], $monument) !== null;
        }
        $number = self::NUMBER;
        $unit = self::UNIT;
        if (preg_match("~\A(?:(?:de|entre|from|between) )?(?<low>$number) *(?<lowUnit>$unit)?"
            . "(?: *[-–—] *| (?:a|et|to|and) )(?<high>$number) *(?<highUnit>$unit)?\z~u", $text, $match) !== 1) {
            return false;
        }
        $lowUnit = $match['lowUnit'] ?: ($match['highUnit'] ?? '');
        return self::measurement($label, $parts, $match['low'] . $lowUnit, $monument) !== null
            && self::measurement($label, $parts, $match['high'] . ($match['highUnit'] ?? $lowUnit), $monument) !== null;
    }

    private static function date(string $date): ?string
    {
        if (preg_match('/\A([a-z]+) ([0-9]{4})\z/', $date, $parts) === 1 && isset(self::MONTHS[$parts[1]])) {
            $date = sprintf('%s-%02d', $parts[2], self::MONTHS[$parts[1]]);
        }
        if (preg_match('/\A([0-9]{4})(?:-([0-9]{2})(?:-([0-9]{2}))?)?\z/', $date, $parts) !== 1
            || !checkdate((int) ($parts[2] ?? 1), (int) ($parts[3] ?? 1), (int) $parts[1])) {
            return null;
        }
        return $date;
    }

    private static function matches(string $value, string $threshold, string $operator): bool
    {
        $valueWhole = explode('.', $value, 2)[0];
        $thresholdWhole = explode('.', $threshold, 2)[0];
        $comparison = strlen($valueWhole) <=> strlen($thresholdWhole) ?: strcmp($value, $threshold);
        return match ($operator) {
            '<' => $comparison < 0,
            '>' => $comparison > 0,
            '<=' => $comparison <= 0,
            '>=' => $comparison >= 0,
        };
    }

    private static function monumentContext(
        string $metres,
        ?string $date,
        bool $antenna,
        bool $original,
        bool $french
    ): string {
        $label = $original
            ? ($french ? 'Hauteur d’origine' : 'Original height')
            : ($french ? 'Hauteur totale actuelle' : 'Current overall height');
        $value = $french ? str_replace('.', ',', $metres) : $metres;
        $extent = $antenna ? ($french ? ' avec antenne' : ' including antenna') : '';
        $period = $date === null ? '' : ($original ? " ($date)" : ($french ? " depuis $date" : " since $date"));
        return "$label – $value m$extent$period";
    }
}

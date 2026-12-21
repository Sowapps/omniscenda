<?php

declare(strict_types=1);

namespace App\PrivateV1;

final class MeasureFacts
{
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
    public static function find(array $pages, array $filter, string $lang, bool &$comparable = false): array
    {
        $comparable = false;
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
        $hits = [];
        foreach ($pages as $id => $page) {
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
            foreach (self::directFacts($page['body']) as [$node, $item]) {
                $refs = array_fill_keys($item['refs'] ?? [], true);
                $cited = array_intersect_key($sources, $refs);
                $titles = array_column($cited, 'title');
                if ($refs === [] || count($titles) !== count($refs)) {
                    continue;
                }
                $label = MeasureQuery::normalize($item['title']);
                if (preg_match($pattern, $label, $parts, PREG_UNMATCHED_AS_NULL) !== 1) {
                    continue;
                }
                $date = isset($parts['date']) ? self::date($parts['date']) : null;
                if (isset($parts['date']) && $date === null) {
                    continue;
                }
                // A year or month is compared at the precision attested by the source.
                if ($date === null ? $asOf !== null : $date > substr($cutoff, 0, strlen($date))) {
                    continue;
                }
                if ($item['status'] === 'disputed') {
                    continue 2;
                }
                // A dispute can use a range or words instead of a single number.
                $fact = self::measurement($label, $parts, $item['value'] ?? null, $monument);
                if ($fact === null) {
                    continue;
                }
                [$metres, $antenna] = $fact;
                $key = implode(':', [$metres, $date, $antenna]);
                $facts[$key] ??= [$metres, $date, $antenna, $node, $item, $cited, $titles];
                if (count($facts) > 1) {
                    continue 2;
                }
            }
            if ($facts === []) {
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
                    'sources' => array_values(array_map(
                        static fn (array $source): array => ['id' => $source['id'], 'title' => $source['title']],
                        $cited
                    )),
                    'language' => $item['lang'] ?? 'und',
                ],
            ];
        }
        ksort($hits, SORT_STRING);
        return array_values($hits);
    }

    private static function directFacts(array $nodes): \Generator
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
                if (in_array($item['status'] ?? '', ['documented', 'disputed'], true) && !isset($item['target'])) {
                    yield [$node['key'], $item];
                }
            }
        }
    }

    private static function labelPattern(string $category, string $property, bool $original): ?string
    {
        $label = match ("$category:$property") {
            'monument:height', 'building:height', 'tower:height', 'bridge:height' =>
                'hauteur(?: totale)?(?: actuelle)?|(?:current )?(?:(?:overall|total) )?height',
            'river:length', 'bridge:length', 'tunnel:length' => 'longueur(?: totale)?|(?:(?:overall|total) )?length',
            'mountain:elevation' => 'altitude|elevation',
            'lake:depth' => 'profondeur max(?:imale|imum|\.?)|(?:maximum|max\.?) depth',
            default => null,
        };
        if ($label === null || ($original && $property !== 'height')) {
            return null;
        }

        $unit = self::UNIT;
        $suffix = "(?: (?:en|in) (?<labelUnit>$unit)| *\((?<bracketUnit>$unit)\))?";
        if ($category === 'monument') {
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

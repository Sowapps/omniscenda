<?php

declare(strict_types=1);

namespace App\PrivateV1;

final class MeasureQuery
{
    public const VOLUMETRIC_MEAN_RADIUS_LABEL_PATTERN = 'rayon moyen volumetrique|volumetric mean radius';

    private const HEIGHT_HINT = 'Essayez « monument > 300 m ».';
    private const HEIGHT_ERROR = 'Contrainte de hauteur invalide. ' . self::HEIGHT_HINT;

    private const CLASSES = [
        'monument' => 'monument',
        'building' => 'building',
        'batiment' => 'building',
        'edifice' => 'building',
        'tower' => 'tower',
        'tour' => 'tower',
        'mountain' => 'mountain',
        'montagne' => 'mountain',
        'river' => 'river',
        "cours d'eau" => 'river',
        'fleuve' => 'river',
        'riviere' => 'river',
        'bridge' => 'bridge',
        'pont' => 'bridge',
        'tunnel' => 'tunnel',
        'lake' => 'lake',
        'lac' => 'lake',
        'planet' => 'planet',
        'planete' => 'planet',
    ];

    private const LEGACY_MONUMENT_CLASSES = [
        'monument parisien', 'parisian monument', 'monument historique', 'historic monument',
    ];

    private const PROPERTIES = [
        'monument' => ['height'],
        'building' => ['height'],
        'tower' => ['height'],
        'mountain' => ['elevation'],
        'river' => ['length'],
        'bridge' => ['length', 'height'],
        'tunnel' => ['length'],
        'lake' => ['depth'],
        'planet' => ['volumetric_mean_radius'],
    ];

    private const PROPERTY_WORDS = [
        'height' => 'height|hauteur|haut\.',
        'elevation' => 'elevation|altitude|alt\.',
        'length' => 'length|longueur|long\.',
        'depth' => 'depth|(?:max\.?|maximum|maximal) depth|profondeur(?: (?:max\.?|maximum|maximale))?|prof\.',
        'volumetric_mean_radius' => self::VOLUMETRIC_MEAN_RADIUS_LABEL_PATTERN,
    ];

    private const SCOPES = [
        'current' => 'current|actuels?|actuelles?',
        'original' => "originale?s?|origine|d'origine|a l'origine|initiale?",
    ];

    public const COMPARISONS = [
        '>' => 'over|above|more than|greater than|(?:de )?plus de|superieur(?:e)? a',
        '<' => 'under|below|less than|(?:de )?moins de|inferieur(?:e)? a',
        '>=' => 'at least|(?:d\x{27})?au moins|superieur(?:e)? ou egal(?:e)? a',
        '<=' => 'at most|(?:d\x{27})?au plus|inferieur(?:e)? ou egal(?:e)? a',
    ];

    private const AMOUNT = '[0-9]+(?:[.,][0-9]+)?|[0-9]{1,3}(?: [0-9]{3})+(?:[.,][0-9]+)?';
    private const UNIT = 'km|kilomet(?:re|er)s?|m|met(?:re|er)s?|cm|centimet(?:re|er)s?|mm|millimet(?:re|er)s?';

    /** @return array{category: string, property: ?string, operator: string, metres: string, scope: string, asOf: ?string}|null */
    public static function parse(string $q, string $lang): ?array
    {
        $query = self::normalize($q);
        $names = implode('|', array_keys(self::CLASSES));
        if (preg_match("~\A(?<class>$names)s?\b(?<rest>.*)\z~su", $query, $head) !== 1) {
            return null;
        }

        $category = self::CLASSES[$head['class']];
        $rest = $head['rest'];
        if (preg_match('~<=|>=|[<>≤≥=]~u', $rest, $comparison, PREG_OFFSET_CAPTURE) === 1) {
            [$word, $offset] = $comparison[0];
            $operator = strtr($word, ['≤' => '<=', '≥' => '>=']);
        } else {
            $words = implode('|', self::COMPARISONS);
            if (preg_match("~(?<= )($words)(?= [+-−]?(?:[.,])?[0-9])~u", $rest, $comparison, PREG_OFFSET_CAPTURE) !== 1) {
                return null;
            }
            [$word, $offset] = $comparison[0];
            if (preg_match('~\A [0-9]+(?:st|nd|rd|th|er|e|eme)\b~u', substr($rest, $offset + strlen($word)))) {
                return null;
            }
            foreach (self::COMPARISONS as $symbol => $variants) {
                if (preg_match("~\A(?:$variants)\z~u", $word) === 1) {
                    $operator = $symbol;
                    break;
                }
            }
        }

        $qualifier = substr($rest, 0, $offset);
        $threshold = substr($rest, $offset + strlen($word));
        $amount = self::AMOUNT;
        $unit = self::UNIT;
        if ($operator === '=' || preg_match(
            "~\A *(?<amount>$amount) *(?<unit>$unit)(?: *@ *(?<date>[0-9]{4}-[0-9]{2}-[0-9]{2}))?\z~u",
            $threshold,
            $measure
        ) !== 1) {
            throw self::invalidConstraint($category, $lang);
        }

        $date = $measure['date'] ?? null;
        if ($date !== null) {
            [$year, $month, $day] = explode('-', $date);
            if ($date > gmdate('Y-m-d')) {
                throw new \InvalidArgumentException(str_starts_with($lang, 'fr')
                    ? 'Choisissez une date passée ou la date du jour.'
                    : 'Choose today or a date in the past.');
            }
            if (!checkdate((int) $month, (int) $day, (int) $year)) {
                throw self::invalidConstraint($category, $lang);
            }
        }

        [$property, $scope] = self::qualifier($category, $qualifier, $lang);
        return [
            'category' => $category,
            'property' => $property,
            'operator' => $operator,
            'metres' => self::metres($measure['amount'], $measure['unit']),
            'scope' => $scope,
            'asOf' => $date,
        ] + (in_array($head['class'], ['fleuve', 'riviere'], true) ? ['subtype'=>$head['class']] : []);
    }

    /** Whether these words are the ones of the strict comparison: a group alone, or with one of its own measures. */
    public static function owns(string $query): bool
    {
        $text = self::normalize($query);
        if (preg_match('~\A(?<class>' . implode('|', array_keys(self::CLASSES)) . ')s?\b(?<rest>[^<>≤≥=0-9]*)~u', $text, $head) !== 1) {
            return false;
        }
        $rest = trim(preg_replace('~\b(?:' . implode('|', self::COMPARISONS) . ')~u', ' ', $head['rest']) ?? $head['rest']);
        $words = implode('|', array_map(static fn(string $property): string => self::PROPERTY_WORDS[$property], self::PROPERTIES[self::CLASSES[$head['class']]]));
        return $rest === '' || preg_match("~(?:\A|[ '])(?:$words)(?!\p{L})~u", $rest) === 1;
    }

    public static function category(string $type): ?string
    {
        $type = self::normalize($type);
        return self::CLASSES[$type] ?? (in_array($type, self::LEGACY_MONUMENT_CLASSES, true) ? 'monument' : null);
    }

    public static function normalize(string $text): string
    {
        $text = \Normalizer::normalize($text, \Normalizer::FORM_D) ?: $text;
        $text = str_replace(['’', '‘', 'ʼ'], "'", mb_strtolower($text, 'UTF-8'));
        $text = preg_replace('/\p{M}+/u', '', $text) ?? '';
        return trim(preg_replace('/\h+/u', ' ', $text) ?? '');
    }

    public static function metres(string $amount, string $unit): string
    {
        $amount = preg_replace('/\h+/u', '', $amount) ?? $amount;
        [$whole, $fraction] = explode('.', str_replace(',', '.', $amount), 2) + [1 => ''];
        $unit = self::normalize($unit);
        $shift = match (true) {
            str_starts_with($unit, 'k') => 3,
            str_starts_with($unit, 'c') => -2,
            $unit === 'mm' || str_starts_with($unit, 'milli') => -3,
            default => 0,
        };
        // Move the decimal point in the digit string to preserve strict bounds.
        $digits = $whole . $fraction;
        $point = strlen($whole) + $shift;
        if ($point <= 0) {
            $whole = '0';
            $fraction = str_repeat('0', -$point) . $digits;
        } else {
            $whole = str_pad(substr($digits, 0, $point), $point, '0');
            $fraction = substr($digits, $point);
        }
        $whole = ltrim($whole, '0') ?: '0';
        $fraction = rtrim($fraction, '0');
        return $fraction === '' ? $whole : "$whole.$fraction";
    }

    /** @return array{?string, string} */
    private static function qualifier(string $category, string $text, string $lang): array
    {
        $properties = self::PROPERTIES[$category];
        if (trim($text, ' ') === '') {
            if ($category === 'planet') {
                throw self::invalidConstraint($category, $lang);
            }
            return [count($properties) === 1 ? $properties[0] : null, 'current'];
        }

        foreach ($properties as $property) {
            $label = self::PROPERTY_WORDS[$property];
            if (preg_match("~\A(?: *: *| )(?:(?:de |d'une |of |with |avec )(?:an? |une? )?)?(?:$label) *\z~u", $text) === 1) {
                return [$property, 'current'];
            }
            if ($property !== 'height') {
                continue;
            }
            foreach (self::SCOPES as $scope => $selector) {
                $scopedHeight = "(?:$label) (?:$selector)|(?:$selector) (?:$label)";
                if ($category !== 'bridge') {
                    $scopedHeight .= "|$selector";
                }
                if (preg_match("~\A(?: *: *| )(?:$scopedHeight) *\z~u", $text) === 1) {
                    return [$property, $scope];
                }
            }
        }
        throw self::invalidConstraint($category, $lang);
    }

    /** Keep the API wording stable while using a sentence in the search form. */
    public static function explanation(\InvalidArgumentException $error): string
    {
        return $error->getMessage() === self::HEIGHT_ERROR
            ? 'La contrainte de hauteur est invalide. ' . self::HEIGHT_HINT
            : $error->getMessage();
    }

    private static function invalidConstraint(string $category, string $lang): \InvalidArgumentException
    {
        $french = preg_match('/\Afr(?:[-_]|\z)/i', $lang) === 1;
        if ($category === 'monument') {
            return new \InvalidArgumentException($french
                ? self::HEIGHT_ERROR
                : 'Invalid height constraint. Try “monument > 300 m”.');
        }
        if ($category === 'bridge') {
            return new \InvalidArgumentException($french
                ? 'Comparaison de pont invalide. Essayez « pont longueur > 100 m » ou « pont hauteur > 100 m ».'
                : 'Invalid bridge comparison. Try “bridge length > 100 m” or “bridge height > 100 m”.');
        }
        $example = match ($category) {
            'building' => $french ? 'bâtiment hauteur > 200 m' : 'building height > 200 m',
            'tower' => $french ? 'tour hauteur ≥ 50 m' : 'tower height ≥ 50 m',
            'mountain' => $french ? 'montagne altitude > 4 000 m' : 'mountain elevation > 4 000 m',
            'river' => $french ? 'fleuve longueur > 1 000 km' : 'river length > 1 000 km',
            'tunnel' => $french ? 'tunnel longueur ≥ 1,5 km' : 'tunnel length ≥ 1.5 km',
            'lake' => $french ? 'lac profondeur > 100 m' : 'lake depth > 100 m',
            'planet' => $french ? 'planète rayon moyen volumétrique > 6 000 km' : 'planet volumetric mean radius > 6 000 km',
        };
        return new \InvalidArgumentException($french
            ? "Comparaison invalide. Essayez « $example »."
            : "Invalid comparison. Try “{$example}”.");
    }
}

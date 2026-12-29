<?php

declare(strict_types=1);

namespace App\PrivateV1;

/**
 * Read a figure or a date as a text writes it, without changing it: « environ 140 m », « moins de 1 % », « années 1950 », « 16 octobre 1846 ».
 *
 * A reading is a kind and an interval. Two values are compared only when their kind is the same, so a length never meets a mass, nor a number of species a number of
 * countries. A text that says less than a number, such as « moins de 5 m », leaves that side of the interval open and proves nothing on it.
 */
final class StatedValue
{
    public const DATE = 'date';
    public const NUMBER = 'number';
    private const AMOUNT = '[+−-]?[0-9]{1,3}(?: [0-9]{3})+(?:[.,][0-9]+)?|[+−-]?[0-9]+(?:[.,][0-9]+)?';
    /** Units after normalization, by kind, with their size. The others are compared with themselves only. */
    private const UNITS = [
        'length'=>['nm|nanom[eè]tres?|nanometers?'=>1e-9, 'µm|μm|microm[eè]tres?|micrometers?|microns?'=>1e-6, 'mm|millimetres?|millimeters?'=>1e-3,
            'cm|centimetres?|centimeters?'=>1e-2, 'm|metres?|meters?'=>1.0, 'km|kilometres?|kilometers?'=>1e3],
        'area'=>['cm²|cm2|centimetres? carres?|square centimet(?:re|er)s?'=>1e-4, 'm²|m2|metres? carres?|square met(?:re|er)s?'=>1.0, 'ha|hectares?'=>1e4,
            'km²|km2|kilometres? carres?|square kilomet(?:re|er)s?'=>1e6],
        'volume'=>['ml|millilitres?|milliliters?'=>1e-6, 'cl|centilitres?|centiliters?'=>1e-5, 'l|litres?|liters?'=>1e-3, 'm³|m3|metres? cubes?|cubic met(?:re|er)s?'=>1.0,
            'hm³|hm3|hectometres? cubes?'=>1e6, 'km³|km3|kilometres? cubes?|cubic kilomet(?:re|er)s?'=>1e9],
        'mass'=>['µg|μg|microgrammes?|micrograms?'=>1e-9, 'mg|milligrammes?|milligrams?'=>1e-6, 'g|grammes?|grams?'=>1e-3, 'kg|kilos?|kilogrammes?|kilograms?'=>1.0,
            't|tonnes?|tons?'=>1e3],
        'duration'=>['ms|millisecondes?|milliseconds?'=>1e-3, 's|sec|secondes?|seconds?'=>1.0, 'min|minutes?'=>60.0, 'h|heures?|hours?'=>3600.0, 'jours?|days?'=>86400.0,
            'semaines?|weeks?'=>604800.0, 'mois|months?'=>2629800.0, 'ans?|annees?|years?'=>31557600.0],
        'temperature'=>['° ?c|degres? celsius|degrees? celsius'=>1.0],
        'share'=>['%|pour ?cent|per ?cent'=>1.0],
        'speed'=>['km/h|kilometres? (?:par|a l\') ?heure|kilometers? per hour'=>1.0],
        'energy'=>['kcal|kilocalories?'=>4184.0, 'kj|kilojoules?'=>1e3],
    ];
    private const MONTHS = ['janvier'=>1, 'fevrier'=>2, 'mars'=>3, 'avril'=>4, 'mai'=>5, 'juin'=>6, 'juillet'=>7, 'aout'=>8, 'septembre'=>9, 'octobre'=>10, 'novembre'=>11, 'decembre'=>12,
        'january'=>1, 'february'=>2, 'march'=>3, 'april'=>4, 'may'=>5, 'june'=>6, 'july'=>7, 'august'=>8, 'september'=>9, 'october'=>10, 'november'=>11, 'december'=>12];
    private const ABOUT = 'environ|pres de|quelque|autour de|approximativement|a peu pres|vers|about|around|nearly|almost|approximately|roughly|circa|ca\.|~|≈';
    /** « environ 442 m » proves nothing between 419 and 465 m, and « vers 1850 » nothing between 1845 and 1855. */
    private const NEAR = .05;
    private const YEARS = 5;
    /** What follows « au » or « le » in a rate, such as « 5 g au litre ». */
    private const PER = '(?:litres?|l|dl|cl|ml|kilos?|kilogrammes?|kg|grammes?|g|metres?|m|kilometres?|km|hectares?|ha|tonnes?|heures?|h|secondes?|s|minutes?|min|jours?|semaines?|mois|ans?|annees?|personnes?|habitants?|tetes?|unites?|cent|mille)';
    private const POINT = self::ABOUT . '|au moins depuis|at least since|a partir d(?:e|es|u)|depuis|des|from|since|en|in|le|la|les|l\'|the|au|aux|a la|on';
    private const LEAST = 'plus d(?:e |es |u |\')|au moins|au-dela d(?:e|es|u)|superieure? a|more than|over|at least|greater than';
    /** « jusqu'à 5 m » is a ceiling. « jusqu'au début de 1969 » is a date. */
    private const REACH = 'jusqu\'(?:a|au|aux|en)|up to|until';
    private const MOST = 'moins d(?:e |\')|au plus|au maximum|inferieure? a|less than|under|at most|fewer than';

    /** @return list<array{kind: string, low: ?float, high: ?float, openLow: bool, openHigh: bool, said?: array{float, float}}> What this text can mean. A bare year is also a number. */
    public static function read(mixed $value, string $lang, string $label = ''): array
    {
        if (!is_string($value) && !is_int($value) && !is_float($value)) {
            return [];
        }
        $text = MeasureQuery::normalize(MeasureFacts::valueText($value));
        $text = trim(preg_replace('/ *\([^()]*\)/u', '', $text) ?? '', ' .');
        if ($text === '' || strlen($text) > 200) {
            return [];
        }
        if (!str_starts_with($lang, 'fr')) {
            $text = preg_replace('/(?<=[0-9]),(?=[0-9]{3}(?![0-9]))/', '', $text) ?? $text;
        }
        $found = self::range($text) ?? self::one($text);
        if ($found === null) {
            return [];
        }
        $counted = ['kind'=>self::NUMBER] + $found;
        if ($found['kind'] === self::DATE && preg_match('/\A[0-9]{4}\z/', $text) === 1) {
            $counted['low'] = $counted['high'] = (float)$text;
            if ($label === '') {
                return [$found, $counted];
            }
            return [preg_match('/\A(?:nombre|total|effectif|population|number)\b/u', MeasureQuery::normalize($label)) === 1 ? $counted : $found];
        }
        // An older record can hold the unit in the label: « Hauteur (m) », 330.
        $unit = implode('|', array_merge(...array_values(array_map(array_keys(...), self::UNITS))));
        if ($found['kind'] === self::NUMBER && preg_match("~(?:\((?<a>$unit)\)|\b(?:en|in) (?<b>$unit))\z~u", MeasureQuery::normalize($label), $parts) === 1) {
            return array_filter([self::one($text . ' ' . ($parts['b'] ?? $parts['a']))]);
        }
        return [$found];
    }

    /** Whether a text proves the comparison. An open side proves nothing. */
    public static function proves(array $value, string $operator, array $asked): bool
    {
        if ($value['kind'] !== $asked['kind'] && !($asked['kind'] === self::NUMBER && str_starts_with($value['kind'], self::NUMBER . ' '))) {
            return false;
        }
        [$low, $high] = [$value['low'], $value['high']];
        return match ($operator) {
            '>' => $low !== null && ($low > $asked['high'] || ($low === $asked['high'] && $value['openLow'])),
            '>=' => $low !== null && $low >= $asked['low'],
            '<' => $high !== null && ($high < $asked['low'] || ($high === $asked['low'] && $value['openHigh'])),
            '<=' => $high !== null && $high <= $asked['high'],
            // The figure that the text writes, « environ » included: the reader sees this word in the answer.
            '=' => $low !== null && $high !== null && ($value['said'][0] ?? $low) >= $asked['low'] && ($value['said'][1] ?? $high) <= $asked['high'],
            default => false,
        };
    }

    /** One interval from the start of the first reading to the end of the second one. */
    public static function between(array $first, array $second): ?array
    {
        return $first['kind'] === $second['kind'] && $first['low'] !== null && $second['high'] !== null && $first['low'] <= $second['high']
            ? ['kind'=>$first['kind'], 'low'=>$first['low'], 'high'=>$second['high'], 'openLow'=>$first['openLow'], 'openHigh'=>$second['openHigh']] : null;
    }

    private static function range(string $text): ?array
    {
        if (preg_match('/\A(?:(?:entre|between) (?<a>.+?) (?:et|and)|(?:de|du|des|from) (?<b>.+?) (?:a|au|aux|to)) (?<z>.+)\z/u', $text, $parts, PREG_UNMATCHED_AS_NULL) !== 1
            && preg_match('/\A(?<a>[0-9][0-9 .,]*?)(?<b>)? ?[-–—] ?(?<z>[0-9].*)\z/u', $text, $parts, PREG_UNMATCHED_AS_NULL) !== 1) {
            return null;
        }
        if (preg_match('/\A[0-9]{4}-[0-9]{2}(?:-[0-9]{2})?\z/', $text) === 1) {
            return null;  // One date, not two years.
        }
        $start = $parts['a'] ?? $parts['b'];
        $last = self::one($parts['z']);
        if ($last === null) {
            return null;
        }
        $first = self::one($start);
        if ($first !== null && $first['kind'] !== $last['kind'] && preg_match('/\A(?:' . self::AMOUNT . ')\z/u', $start) === 1
            && preg_match('/\A(?:' . self::AMOUNT . ')(?<rest>.*)\z/u', $parts['z'], $unit) === 1) {
            $first = self::one($start . $unit['rest']);  // « entre 5 et 7 m »: the unit is said once.
        }
        return $first === null ? null : self::between($first, $last);
    }

    private static function one(string $text): ?array
    {
        $side = '';
        $about = false;
        for ($turn = 0; $turn < 4; ++$turn) {
            // The words that change nothing first: « au moins depuis » is a start, not a least value.
            if (preg_match('/\A(?:(?:' . self::POINT . ')(?<=[\'~≈])|(?:' . self::POINT . ') ) *(?<rest>.+)\z/u', $text, $parts) === 1) {
                $about = $about || preg_match('/\A(?:' . self::ABOUT . ')/u', $text) === 1;
                $text = $parts['rest'];
            } elseif ($side === '' && preg_match('/\A(?:' . self::LEAST . ') *(?<rest>[^ ].*)\z/u', $text, $parts) === 1) {
                [$side, $text] = ['least', $parts['rest']];
            } elseif ($side === '' && preg_match('/\A(?:' . self::MOST . ') *(?<rest>[^ ].*)\z/u', $text, $parts) === 1) {
                [$side, $text] = ['most', $parts['rest']];
            } elseif ($side === '' && preg_match('/\A(?:' . self::REACH . ') (?<rest>.+)\z/u', $text, $parts) === 1) {
                [$side, $text] = ['reach', $parts['rest']];
            } elseif ($side === '' && preg_match('/\A(?:avant|before) (?<rest>.+)\z/u', $text, $parts) === 1) {
                [$side, $text] = ['before', $parts['rest']];
            } elseif ($side === '' && preg_match('/\A(?:apres|after) (?<rest>.+)\z/u', $text, $parts) === 1) {
                [$side, $text] = ['after', $parts['rest']];
            } else {
                break;
            }
        }
        $dates = self::date($text);
        [$kind, $low, $high] = $dates === null ? self::amount($text) ?? [null, null, null] : [self::DATE, ...$dates];
        if ($kind === null || (in_array($side, ['before', 'after'], true) && $dates === null)) {
            return null;
        }
        $said = [$low, $high];
        if ($about) {
            $low -= $dates === null ? abs($low) * self::NEAR : self::YEARS * 372;
            $high += $dates === null ? abs($high) * self::NEAR : self::YEARS * 372;
        }
        return match ($side) {
            'reach' => ['kind'=>$kind, 'low'=>$dates === null ? null : $low, 'high'=>$high, 'openLow'=>false, 'openHigh'=>false],
            'least' => ['kind'=>$kind, 'low'=>$low, 'high'=>null, 'openLow'=>true, 'openHigh'=>false],
            'most' => ['kind'=>$kind, 'low'=>null, 'high'=>$high, 'openLow'=>false, 'openHigh'=>true],
            'after' => ['kind'=>$kind, 'low'=>$high, 'high'=>null, 'openLow'=>true, 'openHigh'=>false],
            'before' => ['kind'=>$kind, 'low'=>null, 'high'=>$low, 'openLow'=>false, 'openHigh'=>true],
            default => ['kind'=>$kind, 'low'=>$low, 'high'=>$high, 'openLow'=>false, 'openHigh'=>false] + ($about ? ['said'=>$said] : []),
        };
    }

    /** @return array{string, float, float}|null */
    private static function amount(string $text): ?array
    {
        if (preg_match('/\A(?<number>' . self::AMOUNT . ')(?: ?(?<scale>milliers?|thousands?|millions?|milliards?|billions?)(?: d(?:e |\'))?)?(?<rest>.*)\z/u', $text, $parts) !== 1) {
            return null;
        }
        $scale = match (substr($parts['scale'], 0, 5)) {
            '' => 1.0, 'milli' => str_starts_with($parts['scale'], 'millier') ? 1e3 : (str_starts_with($parts['scale'], 'milliard') ? 1e9 : 1e6), 'thous' => 1e3, default => 1e9,
        };
        $number = (float)strtr($parts['number'], [' '=>'', ','=>'.', '−'=>'-']) * $scale;
        $rest = trim($parts['rest']);
        if (preg_match('/[0-9]/', strtr($rest, ['m2'=>'', 'm3'=>''])) === 1) {
            return null;  // « 1 h 30 » and « 14 g pour 1000 kcal » are not one amount.
        }
        // « 5 g de sel par litre » and « 5 g pour un litre » are no mass. Only the rates that a unit names itself are known, such as km/h.
        $rated = static fn(string $text): bool => preg_match('~ (?:par|per|pour) |/| a l\'| l\'' . self::PER . '\b| (?:au|aux|a la|le|la|chaque|the|an?) ' . self::PER . '\b~u', $text) === 1;
        foreach (self::UNITS as $kind => $units) {
            foreach ($units as $names => $size) {
                if (preg_match("~\A(?:$names)(?![\p{L}\p{N}/²³·])~u", $rest, $unit) === 1 && !$rated(substr($rest, strlen($unit[0])))) {
                    $value = (float)sprintf('%.12g', $number * $size);
                    return [$kind, $value, $value];
                }
            }
        }
        $number = (float)sprintf('%.12g', $number);
        $noun = preg_match($rated($rest) ? '~\A.+\z~u' : '~\A[^ ]+~u', $rest, $word) === 1 ? rtrim(strtr($word[0], ['€'=>'euro', '$'=>'dollar']), 'sx.,;:') : '';
        return [self::NUMBER . ($noun === '' ? '' : " $noun"), $number, $number];
    }

    /** @return array{float, float}|null The first and the last day of a date, a month, a year, a decade or a century. */
    private static function date(string $text): ?array
    {
        $text = preg_replace("/\A(?:(?:tout )?(?:debut|fin|milieu|courant|ete|hiver|printemps|automne|early|late|mid|summer|winter|spring|autumn)[ -](?:d(?:e |u |es )|l'|of )?(?:the )?)(?:annee )?/u", '', $text) ?? $text;
        $text = preg_replace("/\A(?:l'annee|annee|l'an|an|year) (?=[0-9])/u", '', $text) ?? $text;
        $sign = 1;
        if (preg_match('/\A(?<rest>.+?) (?:av\.? ?j\.?-?c\.?|avant (?:notre ere|j\.?-?c\.?)|bce?)\z/u', $text, $parts) === 1) {
            [$sign, $text] = [-1, $parts['rest']];
        }
        $years = null;
        if (preg_match('/\A(?:les )?annees (?<ten>[0-9]{3}0)\z|\A(?<tens>[0-9]{3}0)s\z/u', $text, $parts) === 1) {
            $ten = (int)($parts['tens'] ?? $parts['ten']);
            $years = [$ten, $ten + 9];
        } elseif (preg_match('/\A(?:(?<roman>[ivx]+)|(?<number>[0-9]{1,2}))(?:er|e|eme|st|nd|rd|th) (?:siecle|century)\z/u', $text, $parts) === 1) {
            $century = $parts['roman'] === '' ? (int)$parts['number'] : self::roman($parts['roman']);
            $years = $century < 1 || $century > 30 ? null : [($century - 1) * 100 + 1, $century * 100];
        } elseif (preg_match('/\A[0-9]{4}\z/', $text) === 1 || ($sign < 0 && preg_match('/\A[0-9]{1,4}\z/', $text) === 1)) {
            $years = [(int)$text, (int)$text];
        }
        if ($years !== null) {
            if ($sign > 0 && $years[1] > 2200) {
                return null;
            }
            return $sign > 0 ? [self::day($years[0], 1, 1), self::day($years[1], 12, 31)] : [self::day(-$years[1], 1, 1), self::day(-$years[0], 12, 31)];
        }
        $names = implode('|', array_keys(self::MONTHS));
        if (preg_match('/\A(?<year>[0-9]{4})-(?<month>[0-9]{2})(?:-(?<day>[0-9]{2}))?\z/', $text, $parts) !== 1
            && preg_match("/\A(?:(?<day>[0-9]{1,2})(?:er|st|nd|rd|th)? )?(?<name>$names) (?<year>[0-9]{3,4})\z/u", $text, $parts) !== 1
            && preg_match("/\A(?<name>$names) (?<day>[0-9]{1,2})(?:st|nd|rd|th)?,? (?<year>[0-9]{3,4})\z/u", $text, $parts) !== 1) {
            return null;
        }
        $month = isset($parts['name']) ? self::MONTHS[$parts['name']] : (int)$parts['month'];
        $day = ($parts['day'] ?? '') === '' ? null : (int)$parts['day'];
        $year = (int)$parts['year'];
        if (!checkdate($month, $day ?? 1, max(1, $year))) {
            return null;
        }
        return [self::day($sign * $year, $month, $day ?? 1), self::day($sign * $year, $month, $day ?? 31)];
    }

    /** An order of the days. It counts nothing. */
    private static function day(int $year, int $month, int $day): float
    {
        return (float)($year * 372 + ($month - 1) * 31 + $day - 1);
    }

    private static function roman(string $text): int
    {
        $total = $former = 0;
        foreach (array_reverse(str_split($text)) as $sign) {
            $value = ['i'=>1, 'v'=>5, 'x'=>10][$sign];
            $total += $value < $former ? -$value : $value;
            $former = max($former, $value);
        }
        return $total;
    }
}

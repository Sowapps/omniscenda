<?php

declare(strict_types=1);

namespace App\PrivateV1;

use Normalizer;

final class ClaimComparison
{
    private const UNITS = [
        'mm' => ['length', -3], 'cm' => ['length', -2], 'm' => ['length', 0], 'km' => ['length', 3],
        'mg' => ['mass', -3], 'g' => ['mass', 0], 'kg' => ['mass', 3],
        '%' => ['percent', 0],
    ];

    private const UNIT_NAMES = [
        'millimetre' => 'mm', 'centimetre' => 'cm', 'metre' => 'm', 'kilometre' => 'km',
        'milligram' => 'mg', 'gram' => 'g', 'kilogram' => 'kg',
    ];

    /**
     * Compare the draft with one visitor projection. Evidence review and
     * edition changes belong to the caller. A refinement retains the prior fact.
     *
     * @return array{status: string, index: ?int, reason: string}
     */
    public static function compare(array $article, array $draft): array
    {
        foreach (['subject', 'subject_title', 'subject_type', 'predicate', 'claim', 'evidence', 'locator', 'uncertainty'] as $field) {
            if (!is_string($draft[$field] ?? null) || self::text($draft[$field]) === '') {
                return self::result('uncertain', 'The draft is incomplete.');
            }
        }
        if ($draft['subject'] !== ($article['id'] ?? null)
            || !is_string($article['type'] ?? null)
            || self::label($draft['subject_type']) !== self::label($article['type'])) {
            return self::result('uncertain', 'The subject ID or type does not match the article.');
        }
        if (self::label($draft['uncertainty']) !== 'none') {
            return self::result('uncertain', 'The draft records unresolved uncertainty.');
        }
        if (!is_array($article['facts'] ?? null) || !array_is_list($article['facts'])
            || !is_string($article['lead'] ?? null)
            || !is_array($article['sections'] ?? null) || !array_is_list($article['sections'])) {
            return self::result('uncertain', 'The projected facts or prose are unavailable.');
        }

        [$predicate, $unit, $temporal] = self::predicate($draft['predicate']);
        $claim = self::text($draft['claim']);
        $date = $temporal ? self::date($claim) : null;
        $matches = [];
        $related = [];
        foreach ($article['facts'] as $index => $fact) {
            if (!is_array($fact) || !is_string($fact['label'] ?? null)
                || !array_key_exists('value', $fact)) {
                return self::result('uncertain', 'A projected fact is incomplete.', $index);
            }
            [$label, $existingUnit] = self::predicate($fact['label']);
            if ($label === $predicate) {
                $matches[$index] = self::fact($fact, $claim, $date, $temporal, $unit, $existingUnit, $index);
            } elseif (self::related($label, $predicate)) {
                $related[] = $index;
            }
        }

        $match = count($matches) === 1 ? reset($matches) : null;
        if (count($matches) > 1) {
            // A refinement preserves the original, less precise calendar fact.
            if ($date !== null && !$related) {
                $exact = [];
                foreach ($matches as $i => $candidate) {
                    if (!in_array($candidate['status'], ['refinement', 'duplicate'], true)) {
                        return self::result('uncertain', 'Several dates require joint review.');
                    }
                    if (self::date((string)$article['facts'][$i]['value']) === $date) {
                        $exact[] = $candidate;
                    }
                }
                if (count($exact) === 1) {
                    return $exact[0];
                }
            }
            return self::result('uncertain', 'Several projected facts share the predicate and require joint review.');
        }
        if ($match !== null && $match['status'] === 'duplicate') {
            return $match;
        }
        if ($related !== []) {
            return self::result('uncertain', 'An existing predicate may overlap but has a different scope or qualification.',
                $match['index'] ?? (count($related) === 1 ? $related[0] : null));
        }

        $prose = self::prose($article, $predicate, $claim, $match, $date);
        if ($prose !== null) {
            return $prose;
        }
        if ($match === null && $temporal && $date === null) {
            return self::result('uncertain', 'The date or time lacks a supported calendar value or an explicit day.');
        }
        return $match ?? self::result('add', 'No comparable assertion was found in the projected article.');
    }

    private static function fact(
        array $fact,
        string $claim,
        ?string $date,
        bool $temporal,
        ?string $unit,
        ?string $existingUnit,
        int $index,
    ): array {
        if (($fact['status'] ?? null) !== 'documented' || !is_scalar($fact['value'])) {
            return self::result('uncertain', 'The existing fact has unresolved uncertainty or lacks a value.', $index);
        }
        $value = is_bool($fact['value']) ? ($fact['value'] ? 'true' : 'false') : self::text((string) $fact['value']);
        if ($temporal) {
            $existingDate = self::date($value);
            if ($existingDate !== null && $date !== null) {
                if ($date === $existingDate || str_starts_with($existingDate, $date)) {
                    return self::result('duplicate', 'The existing date already covers the proposed precision.', $index);
                }
                if (str_starts_with($date, $existingDate)) {
                    return self::result('refinement', 'The proposed date or time narrows the compatible existing date.', $index);
                }
                return self::result('conflict', 'The dates or times disagree for the same predicate.', $index);
            }
        }
        $oldQuantity = self::quantity($value, $existingUnit);
        $newQuantity = self::quantity($claim, $unit);
        if (!$temporal && $oldQuantity !== null && $newQuantity !== null
            && $oldQuantity[0] === $newQuantity[0]) {
            return $oldQuantity === $newQuantity
                ? self::result('duplicate', 'The quantities agree in a common unit.', $index)
                : self::result('conflict', 'The quantities disagree in a common unit.', $index);
        }
        $title = static fn(string $v): string => preg_replace('/ \(([^()]+)\)$/u', ', $1', $v);
        if ($existingUnit === $unit && ($value === $claim ||
            (self::predicate($fact['label'])[0] === 'b-side' && $title($value) === $title($claim)))) {
            return self::result('duplicate', 'The projected fact already records the same value and qualification.', $index);
        }

        return self::result('uncertain', 'The values, units or qualifications cannot be compared safely.', $index);
    }

    /** @return array{string, ?string, bool} */
    private static function predicate(string $label): array
    {
        $unit = null;
        $label = self::text($label);
        if (preg_match('/\A(.+?)(?:\s*\(([^()]+)\)|\s+(?:en|in) (\S+))\z/u', $label, $parts)) {
            $unit = self::unit($parts[2] !== '' ? $parts[2] : $parts[3]);
            if ($unit !== null) {
                $label = $parts[1];
            }
        }
        $label = self::label($label);
        if (preg_match('/\A(?:(?:titre (?:de la )?|chanson (?:de la )?|morceau (?:de la )?)?(?:face[ -]b|verso)|b[ -]side(?: (?:track|title|song))?)\z/u', $label)) {
            return ['b-side', $unit, false];
        }
        $label = preg_replace('/\b(?:face[ -]b|b side)\b/u', 'b-side', $label);

        $temporal = preg_match('/\b(?:date|heure|horaire|time|année|year)\b/u', $label) === 1;
        $role = preg_replace("/^(?:date|heure|horaire|time|année|year) (?:(?:of |du |des |de (?:la |l')?|d'))?/u", '', $label);
        if (preg_match("/^(?:(?:la |l')?(?:cérémonie(?: d'inauguration)?|inauguration)|(?:inauguration )?ceremony(?: (?:date|time))?)$/u", $role)) {
            return ['ceremony', $unit, true];
        }
        $role = preg_replace('/\b(?:entrée en service|mise en service|entry into service)\b/u', 'commissioning', $role);
        if (str_contains($role, 'commissioning')) {
            $temporal = true;
        }
        return [$temporal ? $role : $label, $unit, $temporal];
    }

    private static function related(string $a, string $b): bool
    {
        $words = '/[\p{L}\p{M}\p{N}]+/u';
        preg_match_all($words, $a, $left);
        preg_match_all($words, $b, $right);
        $stop = ['a', 'd', 'de', 'du', 'des', 'l', 'la', 'le', 'les', 'of', 'the'];
        $left = array_diff($left[0], $stop);
        $right = array_diff($right[0], $stop);
        return $left !== [] && $right !== []
            && (array_diff($left, $right) === [] || array_diff($right, $left) === []);
    }

    private static function prose(array $article, string $predicate, string $claim, ?array $match, ?string $date): ?array
    {
        $paragraphs = [$article['lead']];
        foreach ($article['sections'] as $section) {
            if (!is_array($section) || !is_string($section['text'] ?? null)) {
                return self::result('uncertain', 'A projected section is incomplete.', $match['index'] ?? null);
            }
            $paragraphs[] = $section['text'];
        }
        $overlap = false;
        $duplicate = false;
        $role = match (true) {
            str_contains($predicate, 'b-side') => '(?:face[ -]b|verso|b[ -]side)',
            $predicate === 'ceremony' => '(?:cérémonie|inaugur(?:ation|e|ent|ated)|ceremony)',
            str_contains($predicate, 'commissioning') =>
                '(?:mise en service|entrée en service|entrent(?: progressivement)? en service|commission(?:ing|ed)|enter(?:ed)? service)',
            default => preg_quote($predicate, '~'),
        };
        $claimText = self::sentence($claim);
        $literal = preg_quote($claimText, '~');
        $distinctiveValue = preg_match('/\p{L}{3,}(?:\s+\p{L}{2,}){2}/u', $claimText) === 1;
        foreach ($paragraphs as $paragraph) {
            $paragraph = preg_replace('/\[([^\]\r\n]+)\]\([^)\r\n]+\)/u', '$1', self::text($paragraph, false));
            foreach (preg_split('/(?<=[.!?;])\s+|\R/u', $paragraph) as $sentence) {
                $question = str_ends_with(trim($sentence), '?');
                $sentence = self::sentence($sentence);
                if ($sentence === '') {
                    continue;
                }
                if (!preg_match("~(?<![\p{L}\p{N}])$role(?![\p{L}\p{N}])~iu", $sentence)) {
                    $overlap = $overlap || ($distinctiveValue
                        && preg_match("~(?<![\p{L}\p{N}])$literal(?![\p{L}\p{N}])~iu", $sentence) === 1);
                    continue;
                }
                if (!$question && self::asserts($sentence, $predicate, $role, $literal)) {
                    $duplicate = true;
                    continue;
                }
                if (!$question && $predicate === 'ceremony' && ($match['status'] ?? null) === 'refinement'
                    && self::compatibleDateContext($sentence, $date)) {
                    continue;
                }
                $overlap = true;
            }
        }
        if (!$duplicate && ($match['status'] ?? null) === 'conflict') {
            return null;
        }
        $overlap = $overlap || ($duplicate && in_array($match['status'] ?? null, ['conflict', 'uncertain'], true));
        if ($overlap) {
            return self::result('uncertain', 'Related article prose needs review before this assertion can be classified.', $match['index'] ?? null);
        }
        return $duplicate ? self::result('duplicate', 'The claim already appears in the article prose.') : null;
    }

    private static function compatibleDateContext(string $sentence, string $date): bool
    {
        if (preg_match('/(?<!\d)\d{1,2}\s*(?:[h:]\s*\d{0,2}|am|pm)\b|\b(?:midi|minuit|noon|midnight)\b/iu', $sentence)) {
            return false;
        }
        preg_match_all('/\b(?:\d{4}-\d{2}(?:-\d{2})?|\d{1,2}(?:er)? \p{L}+ \d{4}|\p{L}+ \d{1,2},? \d{4}|\d{4})\b/u', $sentence, $mentions);
        foreach ($mentions[0] as $mention) {
            $mentionedDate = self::date($mention);
            if ($mentionedDate !== null && !str_starts_with($date, $mentionedDate)) {
                return false;
            }
        }
        return true;
    }

    private static function asserts(string $sentence, string $predicate, string $role, string $literal): bool
    {
        $label = preg_quote($predicate, '~');
        if (preg_match("~^(?i:$label)\\s*(?::\\s*| (?:is|est) )$literal$~u", $sentence)) {
            return true;
        }
        if ($predicate !== 'b-side') {
            return false;
        }

        // Bind the recording to the side within an affirmative clause.
        if (preg_match('/\b(?:supposé|supposed|aurait|might|maybe|peut-être|conteste|disputed)\b/iu', $sentence)) {
            return false;
        }
        return preg_match("~^(?i:$role)\\s*:\\s*$literal$~u", $sentence) === 1
            || preg_match('~^(?:.*\b(?i:face[ -]a|a[ -]side) (?:et|and) )?' . $literal
            . " (?:figure|se trouve|appears|is) (?:au |on the )?(?i:$role)$~u", $sentence) === 1
            || preg_match("~^(?i:(?:la |the )?$role (?:est|is|contient|features)) $literal$~u", $sentence) === 1;
    }

    private static function date(string $value): ?string
    {
        $value = self::label($value);
        $months = [
            'janvier' => '01', 'février' => '02', 'mars' => '03', 'avril' => '04', 'mai' => '05', 'juin' => '06',
            'juillet' => '07', 'août' => '08', 'septembre' => '09', 'octobre' => '10', 'novembre' => '11', 'décembre' => '12',
            'january' => '01', 'february' => '02', 'march' => '03', 'april' => '04', 'may' => '05', 'june' => '06',
            'july' => '07', 'august' => '08', 'september' => '09', 'october' => '10', 'november' => '11', 'december' => '12',
        ];
        if (preg_match('/\A(?:le )?(\d{1,2})(?:er)? (\p{L}+) (\d{4})(.*)\z/u', $value, $part)
            && isset($months[$part[2]])) {
            $value = sprintf('%s-%s-%02d%s', $part[3], $months[$part[2]], $part[1], $part[4]);
        } elseif (preg_match('/\A(\p{L}+) (\d{1,2}),? (\d{4})(.*)\z/u', $value, $part)
            && isset($months[$part[1]])) {
            $value = sprintf('%s-%s-%02d%s', $part[3], $months[$part[1]], $part[2], $part[4]);
        } elseif (preg_match('/\A(\p{L}+) (\d{4})\z/u', $value, $part) && isset($months[$part[1]])) {
            $value = $part[2] . '-' . $months[$part[1]];
        }
        if (!preg_match('/\A(\d{4})(?:-(\d{2})(?:-(\d{2})(?:(?:t| (?:à |at )?)(\d{1,2})(?::(\d{2})| ?h(?: ?(\d{2}))?))?)?)?\z/u', $value, $part, PREG_UNMATCHED_AS_NULL)) {
            return null;
        }
        [$unused, $year, $month, $day, $hour, $colonMinutes, $letterMinutes] = $part;
        $minutes = $colonMinutes ?? $letterMinutes;
        if (!checkdate((int) ($month ?? 1), (int) ($day ?? 1), (int) $year)
            || ($hour !== null && ((int) $hour > 23 || (int) $minutes > 59))) {
            return null;
        }
        $date = $year . ($month === null ? '' : '-' . $month) . ($day === null ? '' : '-' . $day);
        if ($hour === null) {
            return $date;
        }
        return $date . sprintf('T%02d', $hour) . ($minutes === null ? '' : ':' . $minutes);
    }

    private static function unit(string $unit): ?string
    {
        if (isset(self::UNITS[$unit])) {
            return $unit;
        }
        $name = strtr(self::label($unit), ['è' => 'e', 'meter' => 'metre']);
        return self::UNIT_NAMES[rtrim($name, 's')] ?? null;
    }

    /** @return array{string, string, int}|null */
    private static function quantity(string $value, ?string $labelUnit): ?array
    {
        // A comma followed by three digits may be a grouping separator.
        if (preg_match('/\A[+-]?[1-9]\d{0,2},\d{3}(?!\d)/u', $value)
            || !preg_match('/\A([+-]?)(\d+)(?:[.,](\d+))?\s*([\p{L}%]+)?\z/u', $value, $parts, PREG_UNMATCHED_AS_NULL)) {
            return null;
        }
        [$unused, $sign, $whole, $fraction, $suffix] = $parts;
        $unit = $suffix === null ? $labelUnit : self::unit($suffix);
        if (($suffix !== null && $unit === null) || ($labelUnit !== null && $labelUnit !== $unit)) {
            return null;
        }
        [$dimension, $shift] = self::UNITS[$unit] ?? ['unitless', 0];
        $digits = ltrim($whole . $fraction, '0');
        if ($digits === '') {
            return [$dimension, '0', 0];
        }
        $significant = rtrim($digits, '0');
        return [$dimension, ($sign === '-' ? '-' : '') . $significant,
            $shift - strlen($fraction ?? '') + strlen($digits) - strlen($significant)];
    }

    private static function sentence(string $value): string
    {
        return rtrim(self::text($value), '.!?; ');
    }

    private static function label(string $value): string
    {
        return mb_strtolower(self::text($value), 'UTF-8');
    }

    private static function text(string $value, bool $collapse = true): string
    {
        $normalized = Normalizer::normalize($value);
        if ($normalized === false) {
            return '';
        }
        $normalized = str_replace(['’', '‘', '‑'], ["'", "'", '-'], $normalized);
        return trim($collapse ? preg_replace('/[\p{Z}\s]+/u', ' ', $normalized) : $normalized);
    }

    private static function result(string $status, string $reason, ?int $index = null): array
    {
        return ['status' => $status, 'index' => $index, 'reason' => $reason];
    }
}

<?php

declare(strict_types=1);

namespace App\PrivateV1;

/**
 * What a published text states of its subject, found once and kept beside it: its nature, its figures and dates, its relations.
 *
 * Each one holds the digest of its passage and, for a figure, the place where it stands there. So the value shown is always the one of the text, with the sources of its
 * passage, and a corrected passage shows nothing until it is read again. Only the pages receive them: the accepted record, its history and its address stay as they are.
 */
final class StatedFacts
{
    private const DIRECTORY = '/details/';
    /** The type of a record that nobody named. */
    private const UNNAMED = 'Article';
    /** The type of each record before its page received the one of its text. */
    private static array $types = [];
    /** The relations that its page received, by subject and target. */
    private static array $edges = [];

    public static function digest(string $id): string
    {
        $path = InstalledCatalogue::path() . self::DIRECTORY . $id . '.json';
        return is_file($path) ? (string)hash_file(PageEdition::SEAL, $path) : '';
    }

    /** What the catalogue of a release holds of them, for the pages prepared from it. */
    public static function seal(): string
    {
        $files = glob(InstalledCatalogue::path() . self::DIRECTORY . '*.json') ?: [];
        return $files === [] ? '' : hash('sha256', implode("\n", array_map(static fn(string $file): string => basename($file) . ' ' . hash_file('sha256', $file), $files)));
    }

    private static function file(string $id): array
    {
        $path = InstalledCatalogue::path() . self::DIRECTORY . $id . '.json';
        $data = preg_match('/\A[a-z0-9-]{1,64}\z/', $id) === 1 && is_file($path) ? json_decode((string)file_get_contents($path), true, 8) : null;
        return is_array($data) ? $data : [];
    }

    private const SPACE = '[ \x{A0}\x{202F}]';
    /** What still belongs to the figure before it, as in v1_details.py. */
    private const SCALE = '(?:milliers?|millions?|milliards?|billions?|trillions?)';
    private const UNIT = '(?:°|%|‰|€|\$|£|(?:[nµμmcdhk]?m|[µμmk]?g|t|[mcd]?[lL]|ha|ms|s|min|h|[kMG]?Hz|[mkMGT]?W|[kMGT]?Wh|k?V|mA|[hkM]?Pa|bars?|K|[kM]?J|k?cal|eV|mol|ppm|dB|pour ?cent|pour ?mille'
        . '|(?:nano|micro|milli|centi|déci|hecto|kilo|méga|giga|téra)?(?:mètres?|grammes?|litres?|secondes?|watts?|hertz|joules?|calories?|pascals?|volts?|octets?)|kilos?|tonnes?|hectares?|minutes?|heures?|jours?|semaines?|mois|ans?|années?|siècles?'
        . '|degrés?|kelvins?|bars?|moles?|euros?|dollars?|francs?|milliers?|millions?|milliards?|billions?|trillions?)[²³]?(?![\p{L}\p{N}_\'’]))';
    private const PER = '(?:litres?|kilos?|kilogrammes?|grammes?|mètres?|kilomètres?|hectares?|tonnes?|heures?|secondes?|minutes?|jours?|semaines?|mois|an|année|personnes?|habitants?|tête|unité|k?m[²³]?|k?g|[mcd]?[lL]|h|s|min|ha)\b';

    /** What this subject is, in the words of the passage that says it. Another passage says nothing of it. */
    private static function nature(array $data, array $passages): ?string
    {
        [$mark, $nature] = is_array($data['nature'] ?? null) && count($data['nature']) === 2 ? array_values($data['nature']) : [null, null];
        return is_string($mark) && isset($passages[$mark]) && is_string($nature) && $nature !== '' && mb_check_encoding($nature, 'UTF-8') ? $nature : null;
    }

    /** @return list<string> The subjects that this text binds to its own. */
    public static function targets(string $id): array
    {
        return array_values(array_filter(array_map(static fn(mixed $row): mixed => is_array($row) ? $row[2] ?? null : null, self::rows(self::file($id), 'relations')), 'is_string'));
    }

    private static function rows(array $data, string $name): array
    {
        return is_array($data[$name] ?? null) && array_is_list($data[$name]) ? $data[$name] : [];
    }

    /** The records of a page with what their texts state. */
    public static function added(array $catalog): array
    {
        $accepted = $catalog;
        foreach ($catalog as $id => $row) {
            $data = is_array($row) && ($row['kind'] ?? '') === 'subject' ? self::file((string)$id) : [];
            if ($data === []) {
                continue;
            }
            $passages = self::passages($row);
            $read = array_intersect_key($passages, array_fill_keys(array_filter(self::rows($data, 'read'), 'is_string'), true));
            if ($read === []) {
                continue;  // Another text, or an outline that a neighbour needs.
            }
            unset(self::$types[$id]);
            self::$edges[$id] = [];
            $nature = self::nature($data, $read);
            if ($nature !== null && ($row['type'] ?? null) === self::UNNAMED) {
                self::$types[$id] = $nature;
                $catalog[$id]['type'] = $nature;
            }
            $known = [];
            foreach ($row['facts'] ?? [] as $fact) {
                $known[self::plain(MeasureFacts::valueText($fact['value'] ?? ''))][] = self::words($fact['label'] ?? '');
            }
            foreach (self::rows($data, 'facts') as $fact) {
                [$mark, $from, $to, $label] = is_array($fact) && count($fact) === 4 ? $fact : [null, 0, 0, null];
                [$text, $refs] = is_string($mark) ? $read[$mark] ?? ['', []] : ['', []];
                $value = is_int($from) && is_int($to) && 0 <= $from && $from < $to && $to <= strlen($text) ? substr($text, $from, $to - $from) : '';
                if ($value !== '' && self::whole($text, $from, $to) && $refs !== [] && is_string($label) && mb_check_encoding($value, 'UTF-8') && !self::impossible($value)
                    && !array_any($known[self::plain($value)] ?? [], static fn(array $words): bool => $words === [] || array_intersect($words, self::words($label)) !== [])) {
                    $catalog[$id]['facts'][] = ['id'=>'stated-' . substr($mark, 0, 12) . '-' . $from, 'label'=>$label, 'value'=>$value, 'status'=>'documented', 'reason'=>'', 'refs'=>$refs];
                }
            }
            $bound = array_fill_keys(array_column($row['relations'] ?? [], 'target'), true);
            foreach (self::rows($data, 'relations') as $edge) {
                [$mark, $kind, $target] = is_array($edge) && count($edge) === 3 ? $edge : [null, null, null];
                $refs = is_string($mark) ? $read[$mark][1] ?? [] : [];
                // The other subject can already say how it is bound to this one. Its accepted words stay.
                if ($refs !== [] && is_string($kind) && is_string($target) && !isset($bound[$target]) && !in_array($id, array_column($accepted[$target]['relations'] ?? [], 'target'), true)) {
                    $bound[$target] = true;
                    self::$edges[$id][$target] = $kind;
                    $catalog[$id]['relations'][] = ['kind'=>$kind, 'target'=>$target, 'label'=>$kind, 'refs'=>$refs];
                }
            }
        }
        return $catalog;
    }

    /** A page whose extract keeps its accepted facts. They leave together, so one that a text states and that cannot leave would hold back all the others. */
    public static function accepted(array $visible, array $row): array
    {
        $stated = [];
        foreach ($row['facts'] ?? [] as $fact) {
            if (str_starts_with((string)($fact['id'] ?? ''), 'stated-')) {
                $stated[$fact['label'] . "\0" . $fact['value']] = true;
            }
        }
        $visible['facts'] = array_values(array_filter($visible['facts'] ?? [], static fn(array $fact): bool => !isset($stated[($fact['label'] ?? '') . "\0" . (is_scalar($fact['value'] ?? null) ? $fact['value'] : '')])));
        return $visible;
    }

    /** What decides an address: the record as it was accepted. What a text states can be found or lost later, and an address never moves for it. */
    public static function bare(array $article): array
    {
        $id = $article['id'];
        if (isset(self::$types[$id]) && $article['type'] === self::$types[$id]) {
            $article['type'] = self::UNNAMED;
        }
        if (isset(self::$edges[$id])) {
            $article['relations'] = array_values(array_filter($article['relations'], static fn(array $edge): bool => (self::$edges[$id][$edge['target']] ?? null) !== $edge['kind']));
        }
        return $article;
    }

    /** @return array<string, array{string, list<string>}> The passages of a record with their sources, by digest. */
    private static function passages(array $row): array
    {
        $passages = [];
        foreach ([['text'=>$row['lead'] ?? '', 'refs'=>$row['leadRefs'] ?? []], ...array_filter($row['sections'] ?? [], 'is_array')] as $part) {
            $text = is_string($part['text'] ?? null) ? trim($part['text']) : '';
            if ($text !== '') {
                $passages[hash('sha256', $text)] = [$text, array_values($part['refs'] ?? [])];
            }
        }
        return $passages;
    }

    /** The words of a label that say what is measured. @return list<string> */
    private static function words(string $label): array
    {
        return array_values(array_unique(array_map(static fn(string $word): string => mb_substr($word, 0, 5), array_filter(preg_split('/[^\p{L}]+/u', self::plain($label)) ?: [],
            static fn(string $word): bool => mb_strlen($word) > 3))));
    }

    /** A date that no calendar has. In an accepted record it closes the subject, and a text can only speak of it. */
    private static function impossible(string $value): bool
    {
        return preg_match('/\A(\d{4})-(\d{2})-(\d{2})\z/', $value, $parts) === 1 && !checkdate((int)$parts[2], (int)$parts[3], (int)$parts[1]);
    }

    /** Whether these bytes are a whole number of the text. « 407 m » cut out of « 1 407 m » states something else. */
    private static function whole(string $text, int $from, int $to): bool
    {
        [$before, $value, $after] = [substr($text, 0, $from), substr($text, $from, $to - $from), substr($text, $to)];
        $dated = preg_match('/(?:\A|[ \x{A0}])(?:1\p{Nd}{3}|20\p{Nd}{2})\z/u', $value) === 1;
        $month = '(?:janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre)';
        if (preg_match('/\A\s?(?:±|\+\/-)|\A[–−-]\p{Nd}/u', $after) === 1
            || $dated && preg_match("/\\b$month\\s\\z/u", $before) === 1 || preg_match("/\\A$month/iu", $value) === 1 && preg_match('/\p{Nd}(?:er)?\s\z/u', $before) === 1
            || preg_match("/\\b$month\\z/u", $value) === 1 && preg_match('/\A\s\p{Nd}{4}/u', $after) === 1 || preg_match('/\A\p{Nd}{1,2}(?:er)?\z/u', $value) === 1 && preg_match("/\\A\\s$month\\b/u", $after) === 1
            || !$dated && preg_match('/(?:\A|\s)[+−-]?\p{Nd}[\p{Nd}\s,.]*\z/u', $value) === 1 && preg_match('/\A\s(?!(?:dans|avec|pour|sous|selon|contre|entre|depuis|mais|soit|dont|environ|lors|puis|chez|vers|sans|après|avant|pendant|quand|alors|ainsi|comme|parce|tandis|jusqu)\b)\p{L}{4,}/u', $after) === 1
            || preg_match('/\b(?:environ|près de|presque|plus de|moins de|au moins|au plus|jusqu[\'’]à|jusqu[\'’]au|autour de|quelque|vers|entre|à peu près)\s+\z/iu', $before) === 1) {
            return false;
        }
        if (preg_match('/(?:(?:dépass|excéd|excèd|atteign|atteint)[\p{L}]*(?: \p{L}+){0,2} |(?:inférieure?s?|supérieure?s?|égale?s?) (?:ou égale?s? )?(?:à|aux?) |\b(?:pas|sous|au-dessus de|en dessous de|au-dessous de) )\z/iu', $before) === 1
            && preg_match('/\b(?:pas|dépass|excéd|excèd|inférieur|supérieur|sous|dessus|dessous)/iu', mb_substr($before, -60)) === 1) {
            return false;  // « ne dépasse pas 10 m » is no value of 10 m.
        }
        return preg_match('/(?:[\p{L}\p{N}_,.+−–-]|\p{Nd}[^.;:()]{0,12} à |\b[Ee]ntre [^.;:()]{1,30} et )\z/u', $before) === 0
            && preg_match('/\A(?:[\p{L}\p{N}_\/]|[,.]\p{Nd}| (?:à|–|−|-|ou) ?\p{Nd})/u', $after) === 0
            && (preg_match('/(?:\A|[ \x{A0}])1\p{Nd}{3}\z|(?:\A|[ \x{A0}])20\p{Nd}{2}\z/u', $value) === 1 || preg_match('/\A(?:' . self::SPACE . self::SCALE . ')?(?:' . self::SPACE . 'd[e\'’]' . self::SPACE . '?\p{L}+)?' . self::SPACE . '(?:(?:par|pour) (?:un|une|chaque|cent|mille|\p{Nd}|' . self::PER . ')|(?:au|aux|à la|le|la|chaque) ' . self::PER . '|(?:à )?l[\'’]' . self::PER . ')/u', $after) === 0)
            && !(preg_match('/\p{Nd}\z/u', $value) === 1 && preg_match('/\A' . self::SPACE . '?' . self::UNIT . '/u', $after) === 1)
            && !(preg_match('/\b' . self::SCALE . '\z/u', $value) === 1 && preg_match('/\A' . self::SPACE . '(?:de' . self::SPACE . '|d[\'’])/u', $after) === 1)
            && preg_match('/\A' . self::SPACE . '(?:carrés?|cubes?|Celsius|Fahrenheit|et demie?)\b/u', $after) === 0
            && !(preg_match('/\bh\z/u', $value) === 1 && preg_match('/\A' . self::SPACE . '?\p{Nd}/u', $after) === 1)
            && !(preg_match('/\A\p{Nd}{3}(?!\p{Nd})/u', $value) === 1 && preg_match('/\p{Nd}[ \x{A0}\x{202F}]\z/u', $before) === 1)
            && !(preg_match('/\p{Nd}\z/u', $value) === 1 && preg_match('/\A[ \x{A0}\x{202F}]\p{Nd}{3}(?!\p{Nd})/u', $after) === 1);
    }

    private static function plain(string $value): string
    {
        return mb_strtolower(trim(preg_replace('/\s+/u', ' ', $value) ?? $value));
    }
}

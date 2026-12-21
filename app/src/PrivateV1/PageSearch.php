<?php

declare(strict_types=1);

namespace App\PrivateV1;

final class PageSearch
{
    private const EXACT_TITLE = 5;
    private const TITLE_TERMS = 4;
    private const DIRECT_PASSAGE = 3;
    private const CONTAINED_PASSAGE = 2;
    private const PARENT_CONTEXT = 1;
    private const LENGTH_NUMBER = '[0-9]+(?:[.,][0-9]+)?|[0-9]{1,3}(?:\h[0-9]{3})+(?:[.,][0-9]+)?';
    private const LENGTH_UNIT = 'km|kilometres?|kilometers?|m|metres?|meters?';
    private const MONTHS = [
        'janvier' => 1, 'fevrier' => 2, 'mars' => 3, 'avril' => 4, 'mai' => 5, 'juin' => 6,
        'juillet' => 7, 'aout' => 8, 'septembre' => 9, 'octobre' => 10, 'novembre' => 11, 'decembre' => 12,
        'january' => 1, 'february' => 2, 'march' => 3, 'april' => 4, 'may' => 5, 'june' => 6,
        'july' => 7, 'august' => 8, 'september' => 9, 'october' => 10, 'november' => 11, 'december' => 12,
    ];

    /**
     * Search one already authorized, localized set of resolved pages, keyed by page ID.
     *
     * @return list<array{id: string, title: string, type: string, context: string, context_lang?: string, anchor: string, reason: string}>
     */
    public static function find(array $pages, string $query, string $lang): array
    {
        if (preg_match('/\A\s*monuments?\b.*[<>≤≥=]/isu', $query) === 1) {
            return self::findByHeight($pages, $query, $lang === 'fr');
        }
        $phrase = self::tokens($query);
        if ($phrase === []) {
            return [];
        }

        $terms = array_fill_keys($phrase, true);
        $prefixes = array_filter(
            $terms,
            static fn ($term): bool => preg_match('/^\p{L}[\p{L}\p{M}]{2,}$/uD', (string) $term) === 1,
            ARRAY_FILTER_USE_KEY
        );
        $needles = array_map(static function (int|string $term): string {
            $term = (string) $term;
            if (str_ends_with($term, ' m') && preg_match('/\p{Nd}+/u', $term, $digits) === 1) {
                return $digits[0];
            }
            return $term;
        }, array_keys($terms));
        $matchText = static fn (string $text): array => self::match(self::tokens($text, $needles), $terms, $prefixes);
        $french = $lang === 'fr';
        $reasons = $french
            ? [
                self::EXACT_TITLE => 'Titre exact',
                self::TITLE_TERMS => 'Termes du titre',
                self::DIRECT_PASSAGE => 'Passage de la page',
                self::CONTAINED_PASSAGE => 'Passage inclus',
            ]
            : [
                self::EXACT_TITLE => 'Exact title',
                self::TITLE_TERMS => 'Title terms',
                self::DIRECT_PASSAGE => 'Page passage',
                self::CONTAINED_PASSAGE => 'Included passage',
            ];

        $titles = $calendarYears = [];
        foreach ($pages as $id => $page) {
            if (is_string($page['subject_id'] ?? null) && $page['subject_id'] !== '') {
                $titles[$id] = self::tokens($page['title']);
            } elseif (($page['subject_id'] ?? null) === null && isset($terms[$page['title']])
                && self::isCalendarYear((string) $id, $page)) {
                $titles[$id] = self::tokens($page['title']);
                $calendarYears[$id] = true;
            }
        }

        $hits = [];
        foreach ($titles as $id => $titleTokens) {
            $page = $pages[$id];
            $title = $page['title'];
            $titleMatches = self::match($titleTokens, $terms, $prefixes);
            $best = null;

            if (count($titleMatches) === count($terms)) {
                $rank = $titleTokens === $phrase ? self::EXACT_TITLE : self::TITLE_TERMS;
                $best = [$rank, '', '', $reasons[$rank], null];
            } else {
                $parents = [];
                foreach ($page['parents'] ?? [] as $parent) {
                    $parentId = $parent['id'];
                    if ((string) $id === $parentId || !isset($titles[$parentId]) || $parent['anchor'] === '') {
                        continue;
                    }
                    $matches = self::match($titles[$parentId], $terms, $prefixes);
                    if ($matches !== []) {
                        $parentTitle = $pages[$parentId]['title'];
                        $parents[] = [$matches, $french ? "Dans $parentTitle" : "In $parentTitle"];
                    }
                }

                self::consider($best, $titleMatches, $terms, $parents, [], '', false, $reasons);
                self::walk($page['body'], $titleMatches, [], false, $terms, $matchText, $parents, $reasons, $best);
            }

            if ($best !== null) {
                [$rank, $context, $anchor, $reason, $contextLang] = $best;
                $type = isset($calendarYears[$id]) ? ($french ? 'Année du calendrier' : 'Calendar year')
                    : ($page['technical']['type'] ?? '');
                $type = trim(preg_replace('/\s+/u', ' ', $type) ?? '');
                if ($context === '' && !isset($calendarYears[$id])) {
                    [$context, $contextLang] = self::introContext($page);
                }
                $context = trim(preg_replace('/\s+/u', ' ', $context) ?? '');
                $hits[] = [$rank, [
                    'id' => (string) $id,
                    'title' => $title,
                    'type' => $type,
                    'context' => $context,
                    'anchor' => $anchor,
                    'reason' => $reason,
                ] + ($context === '' ? [] : ['context_lang' => $contextLang ?? 'und'])];
            }
        }

        usort($hits, static fn (array $a, array $b): int => $b[0] <=> $a[0]
            ?: strcmp($a[1]['id'], $b[1]['id']));
        return array_column($hits, 1);
    }

    private static function findByHeight(array $pages, string $query, bool $french): array
    {
        $selector = 'current|actuels?|actuelles?|originale?s?|origine|d\x{27}origine|a l\x{27}origine';
        $qualifier = "(?:(?:height|hauteur)(?: (?<after>$selector))?|(?<before>$selector)(?: (?:height|hauteur))?)";
        $pattern = "~\Amonuments?(?: $qualifier)?\h*(?<operator><=|>=|<|>|≤|≥)\h*"
            . '(?<amount>' . self::LENGTH_NUMBER . ')\h*(?<unit>' . self::LENGTH_UNIT . ')\z~u';
        if (preg_match($pattern, self::heightText($query), $parts) !== 1) {
            throw new \InvalidArgumentException($french
                ? 'Contrainte de hauteur invalide. Essayez « monument > 300 m ».'
                : 'Invalid height constraint. Try “monument > 300 m”.');
        }
        $scope = ($parts['after'] ?? '') ?: ($parts['before'] ?? '');
        $original = $scope !== '' && !in_array($scope, ['current', 'actuel', 'actuels', 'actuelle', 'actuelles'], true);
        $threshold = self::metres($parts['amount'], $parts['unit']);
        $today = gmdate('Y-m-d');
        $hits = [];
        foreach ($pages as $id => $page) {
            $type = $page['technical']['type'] ?? '';
            // Legacy editions expose a display type, with no machine-readable monument class.
            if (($page['subject_id'] ?? '') === '' || !in_array(self::heightText($type), [
                'monument', 'monument parisien', 'parisian monument', 'monument historique', 'historic monument',
            ], true)) {
                continue;
            }
            $facts = self::heightFacts($page['body'], array_column($page['sources'] ?? [], 'title', 'id'), $original, $today);
            // Conflicting measurements or scopes need a reviewed disposition before comparison.
            if (count($facts) !== 1 || array_key_exists('disputed', $facts)) {
                continue;
            }
            [$value, $date, $antenna, $anchor, $sources] = reset($facts);
            $comparison = self::compareMetres($value, $threshold);
            $matches = match ($parts['operator']) {
                '<' => $comparison < 0,
                '>' => $comparison > 0,
                '<=', '≤' => $comparison <= 0,
                '>=', '≥' => $comparison >= 0,
            };
            if (!$matches) {
                continue;
            }

            $label = $original
                ? ($french ? 'Hauteur d’origine' : 'Original height')
                : ($french ? 'Hauteur totale actuelle' : 'Current overall height');
            $unitValue = ($french ? str_replace('.', ',', $value) : $value) . ' m';
            $extent = $antenna ? ($french ? ' avec antenne' : ' including antenna') : '';
            $period = $date === '' ? '' : ($original ? " ($date)" : ($french ? " depuis $date" : " since $date"));
            $hits[$id] = [
                'id' => (string) $id, 'title' => $page['title'], 'type' => $type,
                'context' => "$label – $unitValue$extent$period · " . implode(' · ', $sources),
                // The measurement wording is localized, but cited titles have no language in this projection.
                'context_lang' => 'und',
                'anchor' => $anchor,
                'reason' => $french ? 'Mesure attestée' : 'Documented measurement',
            ];
        }
        ksort($hits, SORT_STRING);
        return array_values($hits);
    }

    private static function heightFacts(array $nodes, array $sources, bool $original, string $today): array
    {
        $facts = [];
        foreach ($nodes as $node) {
            if (in_array($node['kind'], ['section', 'layout'], true)) {
                $facts += self::heightFacts($node['children'] ?? [], $sources, $original, $today);
                continue;
            }
            if ($node['kind'] !== 'facts' || ($node['key'] ?? '') === '') {
                continue;
            }
            foreach ($node['items'] as $item) {
                $refs = array_fill_keys($item['refs'] ?? [], true);
                $titles = array_intersect_key($sources, $refs);
                if (!in_array($item['status'] ?? '', ['documented', 'disputed'], true)
                    || $refs === [] || count($titles) !== count($refs)
                    || isset($item['target'])) {
                    continue;
                }
                $height = self::heightFact($item['title'], $item['value'] ?? null, $original);
                // Compare at the recorded precision, including a month or year already under way.
                if ($height !== null && $height[1] <= substr($today, 0, strlen($height[1]))) {
                    if ($item['status'] === 'disputed') {
                        // A disputed measurement cannot qualify or silently break a tie.
                        $facts['disputed'] = null;
                    } else {
                        $facts[implode(':', $height)] ??= [...$height, $node['key'], array_unique($titles)];
                    }
                }
            }
        }
        return $facts;
    }

    /** Interpret directly cited legacy labels for the whole monument and a stated period. */
    private static function heightFact(string $title, mixed $value, bool $original): ?array
    {
        if (!is_string($value) && !is_int($value) && !is_float($value)) {
            return null;
        }
        $period = $original
            ? "(?:hauteur (?:d'|a l')origine|hauteur (?:initiale|originale)|original height)"
                . '(?: (?:en|in) (?<date>.+?))?'
            : '(?:hauteur (?:totale(?: actuelle)?(?: avec antenne)?|avec antenne)|'
                . '(?:current )?(?:(?:overall|total) height(?: including (?:the )?antenna)?|'
                . 'height including (?:the )?antenna))'
                . ' (?:depuis|since) (?<date>.+?)';
        $unit = self::LENGTH_UNIT;
        $label = "~\A$period(?: (?:en|in) (?<labelUnit>$unit)| *\((?<bracketUnit>$unit)\))?\z~";
        $measurement = '~\A(?<amount>' . self::LENGTH_NUMBER . ")\h*(?<valueUnit>$unit)?\z~u";
        if (preg_match($label, self::heightText($title), $labelParts) !== 1
            || preg_match($measurement, self::heightText((string) $value), $valueParts) !== 1) {
            return null;
        }
        $labelUnit = ($labelParts['labelUnit'] ?? '') ?: ($labelParts['bracketUnit'] ?? '');
        $valueUnit = $valueParts['valueUnit'] ?? '';
        $unit = $valueUnit ?: $labelUnit;
        $dateText = $labelParts['date'] ?? '';
        $date = $dateText === '' ? '' : self::heightDate($dateText);
        if ($unit === '' || $date === null || (!$original && $date === '')
            || ($valueUnit !== '' && $labelUnit !== '' && $valueUnit[0] !== $labelUnit[0])) {
            return null;
        }
        $metres = self::metres($valueParts['amount'], $unit);
        $antenna = !$original && (str_contains($labelParts[0], 'avec antenne')
            || str_contains($labelParts[0], 'including'));
        return $metres === '0' ? null : [$metres, $date, $antenna];
    }

    private static function heightDate(string $date): ?string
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

    private static function heightText(string $text): string
    {
        $text = \Normalizer::normalize($text, \Normalizer::FORM_D) ?: $text;
        $text = str_replace('’', "'", mb_strtolower($text, 'UTF-8'));
        $text = preg_replace('/\p{M}+/u', '', $text) ?? '';
        return trim(preg_replace('/\h+/u', ' ', $text) ?? '');
    }

    private static function metres(string $amount, string $unit): string
    {
        [$whole, $fraction] = explode('.', str_replace([' ', ','], ['', '.'], $amount), 2) + [1 => ''];
        if ($unit[0] === 'k') {
            $shifted = str_pad($fraction, 3, '0');
            $whole .= substr($shifted, 0, 3);
            $fraction = substr($shifted, 3);
        }
        $whole = ltrim($whole, '0') ?: '0';
        $fraction = rtrim($fraction, '0');
        return $fraction === '' ? $whole : "$whole.$fraction";
    }

    private static function compareMetres(string $left, string $right): int
    {
        // Compare decimals exactly, including thresholds immediately beside an attested value.
        $leftWhole = explode('.', $left, 2)[0];
        $rightWhole = explode('.', $right, 2)[0];
        return strlen($leftWhole) <=> strlen($rightWhole) ?: strcmp($left, $right);
    }

    public static function introduction(array $page): string
    {
        return self::introContext($page)[0];
    }

    /** @return array{string, ?string} Displayed introduction and its language, absent for empty text. */
    public static function introContext(array $page): array
    {
        foreach ($page['body'] as $node) {
            if ($node['key'] !== 'introduction' || $node['kind'] !== 'paragraph') {
                continue;
            }
            $lead = preg_replace('/\[([^\]\r\n]+)\]\([^)\r\n]+\)/u', '$1', $node['text'] ?? '') ?? '';
            $paragraph = preg_split('/\R\h*\R/u', trim($lead), 2)[0] ?? '';
            $paragraph = trim(preg_replace('/\s+/u', ' ', $paragraph) ?? '');
            $sentence = preg_split('/(?<=[.!?])\s+/u', $paragraph, 2)[0] ?? '';
            if (mb_strlen($sentence) <= 180) {
                return self::context([[$sentence, $node['lang'] ?? null]]);
            }
            // End the extract at a complete word. The full introduction is on the page.
            if (preg_match('/\A(.{1,179})\s/u', $sentence, $match) === 1) {
                return self::context([[$match[1] . '…', $node['lang'] ?? null]]);
            }
        }
        return ['', null];
    }

    private static function isCalendarYear(string $id, array $page): bool
    {
        $year = $page['title'];
        if ($id !== 'year-' . $year || preg_match('/\A[0-9]{4}\z/', $year) !== 1) {
            return false;
        }
        // A generated year has no subject. Require the calendar's dated evidence.
        foreach ($page['body'] as $node) {
            if ($node['kind'] !== 'timeline'
                || !in_array($node['key'], ['calendar-day', 'calendar-month', 'calendar-year', 'calendar-uncertain'], true)) {
                continue;
            }
            foreach ($node['items'] ?? [] as $item) {
                if (preg_match('/\A' . $year . '(?:-[0-9]{2}(?:-[0-9]{2})?)?\z/', $item['date'] ?? '') === 1) {
                    return true;
                }
            }
        }
        return false;
    }

    private static function walk(
        array $nodes,
        array $scope,
        array $headings,
        bool $included,
        array $terms,
        \Closure $matchText,
        array $parents,
        array $reasons,
        ?array &$best
    ): void {
        foreach ($nodes as $node) {
            if (($best[0] ?? 0) === self::DIRECT_PASSAGE) {
                return;
            }
            $kind = $node['kind'];
            $anchor = $node['key'];
            $contained = $included || $kind === 'include_page'
                || ($kind === 'list' && isset($node['target']));
            $nodeScope = $scope;
            $nodeHeadings = $headings;
            if (($node['heading'] ?? '') !== '') {
                $nodeHeadings[] = [$node['heading'], $node['lang'] ?? null];
                $nodeScope += $matchText($node['heading']);
            }

            $text = self::visibleText($node['text'] ?? '');
            $media = $node['media'] ?? [];
            $passage = self::context([
                [$text, $node['lang'] ?? null],
                [$media['alt'] ?? '', $media['languages']['alt'] ?? null],
                [$media['caption'] ?? '', $media['languages']['caption'] ?? null],
                [$media['transcript'] ?? '', $media['languages']['transcript'] ?? null],
            ]);
            if ($passage[0] !== '' || $nodeHeadings !== $headings) {
                $matches = $nodeScope + $matchText($passage[0]);
                self::consider($best, $matches, $terms, $parents, [...$nodeHeadings, $passage], $anchor, $contained, $reasons);
            }

            foreach ($node['items'] ?? [] as $item) {
                $value = ($item['status'] ?? '') === 'unknown' ? null : ($item['value'] ?? null);
                $row = self::context([
                    [$item['title'] ?? '', $item['lang'] ?? null],
                    [self::visibleText($item['context'] ?? ''), $item['context_lang'] ?? null],
                    [$item['date'] ?? '', 'zxx'],
                    [$value, $item['lang'] ?? null],
                ]);
                if ($row[0] === '') {
                    continue;
                }
                $matches = $nodeScope + $matchText($row[0]);
                if ($kind === 'facts' && $value !== null) {
                    $metres = self::metreValue($item['title'] ?? '', $value);
                    if ($metres !== null) {
                        $matches += $matchText($metres);
                    }
                }
                $selected = $contained || ($kind === 'list' && isset($item['target']));
                self::consider($best, $matches, $terms, $parents, [...$nodeHeadings, $row], $anchor, $selected, $reasons);
            }

            if (!empty($node['children'])) {
                self::walk(
                    $node['children'], $nodeScope, $nodeHeadings, $contained,
                    $terms, $matchText, $parents, $reasons, $best
                );
            }
        }
    }

    private static function metreValue(string $label, mixed $value): ?string
    {
        if (!is_string($value) && !is_int($value) && !is_float($value)) {
            return null;
        }
        $number = trim((string) $value);
        // Resolved legacy facts can put the unit in the label and the number in the value.
        if (preg_match('/\A[+\x{2212}-]?[0-9]+(?:[.,][0-9]+)?\z/u', $number) !== 1
            || preg_match('/(?:\b(?:en|in)\h+(?:m[eè]tres?|meters?)|\(\h*(?:m|m[eè]tres?|meters?)\h*\))\h*:?\h*\z/iu', $label) !== 1) {
            return null;
        }
        return $number . ' m';
    }

    private static function consider(
        ?array &$best,
        array $matches,
        array $terms,
        array $parents,
        array $passage,
        string $anchor,
        bool $contained,
        array $reasons
    ): void {
        $rank = $contained ? self::CONTAINED_PASSAGE : self::DIRECT_PASSAGE;
        if ($rank <= ($best[0] ?? 0)) {
            return;
        }
        if (count($matches) === count($terms)) {
            [$text, $language] = self::context($passage, ' › ');
            $best = [$rank, $text, $anchor, $reasons[$rank], $language];
            return;
        }

        if ($contained || $matches === [] || ($best[0] ?? 0) > self::PARENT_CONTEXT) {
            return;
        }
        // Keep the first equally ranked passage. Prefer a linkable one to title-only evidence.
        if (($best[2] ?? '') !== '' || ($best !== null && $anchor === '')) {
            return;
        }
        foreach ($parents as [$parentMatches, $reason]) {
            if (count($matches + $parentMatches) === count($terms)) {
                [$text, $language] = self::context($passage, ' › ');
                $best = [self::PARENT_CONTEXT, $text, $anchor, $reason, $language];
                return;
            }
        }
    }

    private static function visibleText(string $text): string
    {
        // Inline navigation contributes neither its label nor its destination to relevance.
        return preg_replace('/\[[^\]\r\n]+\]\([^)\r\n]+\)/u', ' ', $text) ?? '';
    }

    /** Join the displayed fields and account only for language-bearing text. */
    private static function context(array $parts, string $separator = ' '): array
    {
        $strings = [];
        $languages = [];
        foreach ($parts as [$part, $language]) {
            if (is_string($part) || is_int($part) || is_float($part)) {
                $string = trim((string) $part);
                if ($string !== '') {
                    $strings[] = $string;
                    if (preg_match('/\p{L}/u', $string) === 1 && $language !== 'zxx') {
                        $language = $language ?: 'und';
                        $languages[strtolower($language)] ??= $language;
                    }
                }
            }
        }
        $text = implode($separator, $strings);
        if ($languages === []) {
            return [$text, $text === '' ? null : 'zxx'];
        }
        if (count($languages) === 1) {
            return [$text, reset($languages)];
        }

        $unknown = isset($languages['und']);
        unset($languages['und']);
        // The Reader accepts French and English regional variants of the same language.
        $families = array_unique(preg_replace('/\A(fr|en)-(?:[a-z]{2}|[0-9]{3})\z/', '$1', array_keys($languages)));
        return [$text, count($families) > 1 || isset($languages['mul']) ? 'mul' : ($unknown ? 'und' : reset($families))];
    }

    /** Normalize selected text without translating it or indexing other variants. */
    private static function tokens(string $text, array $needles = []): array
    {
        $normalized = \Normalizer::normalize($text, \Normalizer::FORM_KD);
        if ($normalized === false) {
            return [];
        }
        $normalized = mb_convert_case($normalized, MB_CASE_FOLD, 'UTF-8');
        $normalized = strtr($normalized, ['œ' => 'oe', 'æ' => 'ae']);
        $normalized = preg_replace('/(?<=\p{Latin})\p{M}+/u', '', $normalized);
        // Avoid allocating token arrays for passages with no possible query match.
        if ($needles !== []) {
            $possible = false;
            foreach ($needles as $needle) {
                if (str_contains($normalized, $needle)) {
                    $possible = true;
                    break;
                }
            }
            if (!$possible) {
                return [];
            }
        }
        // Keep a number and its metre unit together, including compact and decimal forms.
        preg_match_all(
            '/(?<![\p{L}\p{M}\p{N}.,])([+\x{2212}-]?\p{Nd}+(?:[.,]\p{Nd}+)?)\h*(?:metres?|meters?|m)(?![\p{L}\p{M}\p{N}]|[\x{00B7}\/][\p{L}\p{N}])|[\p{L}\p{M}\p{N}]+/u',
            $normalized,
            $matches,
            PREG_SET_ORDER
        );

        $tokens = [];
        foreach ($matches as $match) {
            $tokens[] = isset($match[1]) ? strtr($match[1], [',' => '.', '−' => '-']) . ' m' : $match[0];
        }
        return $tokens;
    }

    private static function match(array $tokens, array $terms, array $prefixes): array
    {
        $matches = [];
        foreach ($tokens as $token) {
            if (isset($terms[$token])) {
                $matches[$token] = true;
            }
            if (str_ends_with($token, ' m')) {
                $number = substr($token, 0, -2);
                if (isset($terms[$number])) {
                    $matches[$number] = true;
                }
            }
            foreach ($prefixes as $prefix => $unused) {
                if (str_starts_with($token, $prefix)) {
                    $matches[$prefix] = true;
                }
            }
            if (count($matches) === count($terms)) {
                break;
            }
        }
        return $matches;
    }
}

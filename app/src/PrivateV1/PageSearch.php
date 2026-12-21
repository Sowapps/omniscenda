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

    /** Return the same comparison and choices to every reader of a single authorized projection. */
    public static function lookup(array $pages, string $query, string $lang): array
    {
        $filter = MeasureQuery::parse($query, $lang);
        if ($filter === null) {
            return ['hits'=>self::textMatches($pages, $query, $lang)];
        }
        if ($filter['property'] === null) {
            return ['hits'=>[], 'comparison'=>$filter, 'choices'=>MeasureGuide::choices($filter, $lang)];
        }
        $filter['evaluatedOn'] = $filter['asOf'] ?? gmdate('Y-m-d');
        $comparable = false;
        $explanations = null;
        $hits = MeasureFacts::find($pages, $filter, $lang, $comparable, $explanations);
        return [
            'hits'=>$hits,
            'comparison'=>$filter + ['comparable'=>$comparable],
            'comparisonExplanations'=>$explanations,
        ];
    }

    /** @return list<array<string,mixed>> */
    public static function find(array $pages, string $query, string $lang): array
    {
        return self::lookup($pages, $query, $lang)['hits'];
    }

    /** Select comparison examples from the same authorized pages used by lookup. */
    public static function suggestions(array $pages, string $lang): array
    {
        $byCategory = [];
        foreach ($pages as $id => $page) {
            if (!isset($page['technical']['type'])) {
                continue;
            }
            $category = MeasureQuery::category($page['technical']['type']);
            if ($category !== null) {
                $byCategory[$category][$id] = $page;
            }
        }
        if ($byCategory === []) {
            return [];
        }
        // Check only the relevant class and stop once two distinct pages qualify.
        $batches = array_map(static fn(array $group): array => array_chunk($group, 32, true), $byCategory);
        $today = gmdate('Y-m-d');
        $qualified = $covered = [];
        $multiple = 0;
        foreach (MeasureGuide::examples($lang) as $group => $queries) {
            foreach ($queries as $query) {
                $filter = MeasureQuery::parse($query, $lang);
                if (!isset($filter['property'])) {
                    continue;
                }
                $category = $filter['category'];
                $filter['evaluatedOn'] = $filter['asOf'] ?? $today;
                $count = 0;
                foreach ($batches[$category] ?? [] as $batch) {
                    $count += count(MeasureFacts::find($batch, $filter, $lang));
                    if ($count >= 2) {
                        ++$multiple;
                        $covered[$category] = true;
                        break;
                    }
                }
                if ($count > 0) {
                    $qualified[] = [$group, $query, $category, $count];
                }
            }
        }

        // One singleton per uncovered class adds variety. At most one in five displayed links
        // may be a singleton. Keep ordinary search available on a sparse edition.
        $singleSlots = intdiv($multiple, 4);
        $groups = [];
        foreach ($qualified as [$group, $query, $category, $count]) {
            if ($count === 1) {
                if ($singleSlots === 0 || isset($covered[$category])) {
                    continue;
                }
                --$singleSlots;
                $covered[$category] = true;
            }
            $groups[$group][] = $query;
        }
        return $groups;
    }

    private static function textMatches(array $pages, string $query, string $lang): array
    {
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

    /** Enrich just the requested slice using the same public edition index as the reader. */
    public static function addMeasureSources(array &$hit, array $library, string $requested): void
    {
        if (!isset($hit['measurement'])) {
            return;
        }
        $lang = substr($requested, 0, 2);
        foreach ($hit['measurement']['sources'] as &$source) {
            $key = $library['sourceKeys'][$source['id']] ?? null;
            if ($key !== null) {
                $source += $library['sourceEditions'][$key] ?? [];
                $source['url'] = PagePaths::withLanguage("/$lang/sources/$key", $requested);
            }
        }
        unset($source);
    }

    public static function entryPaths(array $pages, string $id): array
    {
        $pending = [[$id, []]];
        $paths = [];
        $incomplete = false;
        while ($pending !== [] && count($paths) < 16) {
            [$current, $path] = array_shift($pending);
            $parents = $pages[$current]['parents'];
            foreach ($parents as $parent) {
                if ($parent['id'] === $id || in_array($parent['id'], array_column($path, 'id'), true)
                    || count($path) >= 8 || count($pending) >= 64) {
                    $incomplete = true;
                    continue;
                }
                $pending[] = [$parent['id'], [$parent + ['url'=>$pages[$parent['id']]['url']], ...$path]];
            }
            if ($parents === []) {
                $paths[] = [...$path, ['id'=>$id, 'title'=>$pages[$id]['title'], 'url'=>$pages[$id]['url']]];
            }
        }
        return [$paths, $incomplete || $pending !== []];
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

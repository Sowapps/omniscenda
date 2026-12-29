<?php

declare(strict_types=1);

namespace App\PrivateV1;

final class PageSearch
{
    private const EXACT_TITLE = 6;
    private const OTHER_NAME = 5;
    private const TITLE_TERMS = 4;
    private const DIRECT_PASSAGE = 3;
    private const CONTAINED_PASSAGE = 2;
    private const PARENT_CONTEXT = 1;
    /** About three lines on a desktop page. */
    private const EXCERPT = 240;

    /** Return the same comparison and choices to every reader of a single authorized projection. */
    public static function lookup(array|PageRows $pages, string $query, string $lang, ?int $enough = null): array
    {
        $refused = null;
        try {
            $filter = MeasureQuery::parse($query, $lang);
        } catch (\InvalidArgumentException $error) {
            [$filter, $refused] = [null, $error];
        }
        if ($filter === null) {
            $asked = FactSearch::parse($query, $lang);
            if ($asked === null) {
                return $refused === null ? ['hits'=>self::textMatches($pages, $query, $lang, $enough)] : throw $refused;
            }
            // A comparison that the strict grammar refuses stays refused for the subjects of its groups.
            $found = FactSearch::find($pages, $asked, $lang, $enough, $refused !== null && MeasureQuery::owns($query));
            if ($refused !== null && $found['hits'] === []) {
                throw $refused;
            }
            // A condition written with a sign wants values. In words it is also an ordinary question, so its passages follow.
            $texts = $asked['sign'] || $refused !== null ? [] : self::textMatches($pages, $query, $lang, $enough);
            return ['hits'=>self::together($texts, $found['hits']), 'stated'=>['condition'=>$asked['condition'], 'near'=>$found['hits'] === [] && $texts === [] ? $found['near'] : []]];
        }
        if ($filter['property'] === null) {
            return ['hits'=>[], 'comparison'=>$filter, 'choices'=>MeasureGuide::choices($filter, $lang)];
        }
        $filter['evaluatedOn'] = $filter['asOf'] ?? gmdate('Y-m-d');
        $comparable = false;
        $explanations = null;
        $hits = MeasureFacts::find($pages, $filter, $lang, $comparable, $explanations);
        // A subject whose text gives a more precise nature, such as an artificial lake, stands outside the strict groups. A dwarf planet is no planet.
        $asked = $filter['asOf'] === null && $filter['scope'] === 'current' && $filter['category'] !== 'planet' ? FactSearch::parse($query, $lang) : null;
        if ($asked !== null) {
            $hits = [...$hits, ...FactSearch::find($pages, $asked, $lang, $enough, true)['hits']];
        }
        return [
            'hits'=>$hits,
            'comparison'=>$filter + ['comparable'=>$comparable],
            'comparisonExplanations'=>$explanations,
        ];
    }

    /** A page that bears the words of the question comes first, then the facts, then the other passages. A page stands once. */
    private static function together(array $texts, array $facts): array
    {
        $rows = [];
        $names = ['Titre exact', 'Autre nom', 'Exact title', 'Other name'];
        foreach ([array_filter($texts, static fn(array $hit): bool => in_array($hit['reason'], $names, true)), $facts, $texts] as $part) {
            foreach ($part as $hit) {
                $rows[$hit['id']] ??= $hit;
            }
        }
        return array_values($rows);
    }

    /** @return list<array<string,mixed>> */
    public static function find(array|PageRows $pages, string $query, string $lang): array
    {
        return self::lookup($pages, $query, $lang)['hits'];
    }

    /** What a list, a search or a link shows of one page without opening it. */
    public static function light(string $id, array $page): array
    {
        $article = $page['technical'] ?? null;
        return [
            'id'=>$id, 'slug'=>$article['slug'] ?? null, 'title'=>$page['title'], 'lang'=>$page['lang'], 'subject_id'=>$page['subject_id'] ?? null,
            'technical'=>$article !== null, 'revision'=>$article['revision'] ?? null, 'type'=>$article['type'] ?? null,
            'typeLang'=>$article['languages']['type']['lang'] ?? $article['lang'] ?? null, 'intro'=>self::introContext($page),
            'names'=>$page['names'] ?? [], 'year'=>self::isCalendarYear($id, $page), 'parents'=>array_column($page['parents'] ?? [], 'anchor', 'id'),
        ];
    }

    /** @return array<string, array> */
    public static function lights(array|PageRows $pages): array
    {
        if ($pages instanceof PageRows) {
            return $pages->light();
        }
        $lights = [];
        foreach ($pages as $id => $page) {
            $lights[$id] = self::light((string)$id, $page + ['title'=>'', 'lang'=>null, 'body'=>[]]);
        }
        return $lights;
    }

    /** Select comparison examples from the same authorized pages used by lookup. */
    public static function suggestions(array|PageRows $pages, string $lang): array
    {
        $byCategory = [];
        foreach (self::lights($pages) as $id => $light) {
            $category = $light['technical'] ? MeasureQuery::category($light['type'] ?? '') : null;
            if ($category !== null) {
                $byCategory[$category][$id] = $pages[$id];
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

    private static function textMatches(array|PageRows $pages, string $query, string $lang, ?int $enough = null): array
    {
        $phrase = self::tokens($query);
        if ($phrase === []) {
            return [];
        }

        $signs = self::signs($query);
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
                self::OTHER_NAME => 'Autre nom',
                self::TITLE_TERMS => 'Termes du titre',
                self::DIRECT_PASSAGE => 'Passage de la page',
                self::CONTAINED_PASSAGE => 'Passage inclus',
            ]
            : [
                self::EXACT_TITLE => 'Exact title',
                self::OTHER_NAME => 'Other name',
                self::TITLE_TERMS => 'Title terms',
                self::DIRECT_PASSAGE => 'Page passage',
                self::CONTAINED_PASSAGE => 'Included passage',
            ];

        $lights = self::lights($pages);
        $titles = $calendarYears = [];
        foreach ($lights as $id => $light) {
            if (is_string($light['subject_id']) && $light['subject_id'] !== '') {
                $titles[$id] = self::tokens($light['title']);
            } elseif ($light['subject_id'] === null && isset($terms[$light['title']]) && $light['year']) {
                $titles[$id] = self::tokens($light['title']);
                $calendarYears[$id] = true;
            }
        }
        // A term of letters is a whole word or the start of one. A number can also stand inside a measure.
        $starts = array_map(static fn(string $needle): string => preg_match('/\A\p{L}/u', $needle) === 1 ? ' ' . $needle : $needle, $needles);

        // Every term must occur somewhere in the page or in the title of a parent. Otherwise nothing below can match.
        $possible = [];
        foreach ($pages instanceof PageRows ? $pages->words() : array_map(static fn(array $page): ?string => $page['words'] ?? null, $pages) as $id => $known) {
            if ($known === null || array_all($starts, static fn(string $start): bool => str_contains(' ' . $known, $start))) {
                $possible[$id] = true;
            }
        }

        $hits = $within = [];
        foreach (array_intersect_key($titles, $possible) as $id => $titleTokens) {
            $light = $lights[$id];
            $title = $light['title'];
            $titleMatches = self::match($titleTokens, $terms, $prefixes);

            // « DOM » is also what readers call an overseas department. Only the whole name counts.
            $named = array_any($light['names'], static fn(string $name): bool => self::tokens($name) === $phrase && self::signs($name) === $signs);
            $within[$id] = [$light, $title, $titleTokens, $titleMatches, $named, $named || count($titleMatches) === count($terms)];
        }
        // A page found by its name comes first and needs no opening. The others are opened in the order of the results.
        uksort($within, static fn(int|string $a, int|string $b): int => $within[$b][5] <=> $within[$a][5] ?: strcmp((string)$a, (string)$b));
        $first = 0;
        foreach ($within as $id => [$light, $title, $titleTokens, $titleMatches, $named, $whole]) {
            if ($enough !== null && $first >= $enough) {
                break;  // Nothing that is left can come before these.
            }
            $best = null;
            if ($whole) {
                $rank = $titleTokens === $phrase && self::signs($title) === $signs ? self::EXACT_TITLE : ($named ? self::OTHER_NAME : self::TITLE_TERMS);
                $best = [$rank, '', '', $reasons[$rank], null];
            } else {
                $page = $pages[$id];
                $parents = [];
                foreach ($page['parents'] ?? [] as $parent) {
                    $parentId = $parent['id'];
                    if ((string) $id === $parentId || !isset($titles[$parentId]) || $parent['anchor'] === '') {
                        continue;
                    }
                    $matches = self::match($titles[$parentId], $terms, $prefixes);
                    if ($matches !== []) {
                        $parentTitle = $lights[$parentId]['title'];
                        $parents[] = [$matches, $french ? "Dans $parentTitle" : "In $parentTitle"];
                    }
                }

                self::consider($best, $titleMatches, $terms, $parents, [], '', false, $reasons);
                self::walk($page['body'], $titleMatches, [], false, $terms, $matchText, $parents, $reasons, $best);
            }

            if ($best !== null) {
                $first += $best[0] >= self::DIRECT_PASSAGE ? 1 : 0;
                [$rank, $context, $anchor, $reason, $contextLang] = $best;
                if (isset($best[5])) {
                    $passage = $best[5];
                    $last = array_key_last($passage);
                    $passage[$last][0] = self::excerpt((string) $passage[$last][0], $terms, $prefixes);
                    [$context] = self::context($passage, ' › ');
                }
                $type = isset($calendarYears[$id]) ? ($french ? 'Année du calendrier' : 'Calendar year')
                    : ($light['type'] ?? '');
                $type = trim(preg_replace('/\s+/u', ' ', $type) ?? '');
                if ($context === '' && !isset($calendarYears[$id])) {
                    [$context, $contextLang] = $light['intro'];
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

    /** Each different word that a search of this page can meet, once. It only tells which pages cannot answer. */
    public static function words(array $page, array $pages): string
    {
        $texts = [$page['title'], ...($page['names'] ?? [])];
        foreach ($page['parents'] ?? [] as $parent) {
            $texts[] = $pages[$parent['id']]['title'] ?? '';
        }
        $collect = static function (array $nodes) use (&$collect, &$texts): void {
            foreach ($nodes as $node) {
                $media = $node['media'] ?? [];
                array_push($texts, $node['heading'] ?? '', self::visibleText($node['text'] ?? ''),
                    $media['alt'] ?? '', $media['caption'] ?? '', $media['transcript'] ?? '');
                foreach ($node['items'] ?? [] as $item) {
                    array_push($texts, $item['title'] ?? '', self::visibleText($item['context'] ?? ''), $item['date'] ?? '', $item['value'] ?? '');
                }
                $collect($node['children'] ?? []);
            }
        };
        $collect($page['body']);
        array_push($texts, ...FactSearch::marks($page, $page['lang'] ?? 'fr'));
        $texts = array_filter($texts, static fn(mixed $text): bool => is_string($text) || is_int($text) || is_float($text));
        return implode(' ', array_unique(self::tokens(implode("\n", $texts))));
    }

    /** Enrich just the requested slice using the same public edition index as the reader. */
    public static function addMeasureSources(array &$hit, PageShelf $library, string $requested): void
    {
        if (!isset($hit['measurement'])) {
            return;
        }
        $lang = substr($requested, 0, 2);
        foreach ($hit['measurement']['sources'] as &$source) {
            $key = $library->sourceKey($source['id']);
            if ($key !== null) {
                $source += array_intersect_key($library->source($key) ?? [], ['edition'=>true, 'editionLabel'=>true]);
                $source['url'] = PagePaths::withLanguage("/$lang/sources/$key", $requested);
            }
        }
        unset($source);
    }

    public static function entryPaths(array|PageRows $pages, string $id): array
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
            $best = [$rank, $text, $anchor, $reasons[$rank], $language, $passage];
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
                $best = [self::PARENT_CONTEXT, $text, $anchor, $reason, $language, $passage];
                return;
            }
        }
    }

    private static function visibleText(string $text): string
    {
        // Inline navigation contributes neither its label nor its destination to relevance.
        return preg_replace('/\[[^\]\r\n]+\]\([^)\r\n]+\)/u', ' ', $text) ?? '';
    }

    /** Show the sentences that answer the query, never a whole passage. */
    private static function excerpt(string $text, array $terms, array $prefixes): string
    {
        $text = trim(preg_replace('/\s+/u', ' ', $text) ?? '');
        if (mb_strlen($text) <= self::EXCERPT) {
            return $text;
        }
        $sentences = preg_split('/(?<=[.!?…])\s+(?=[\p{Lu}\p{N}«“(])/u', $text) ?: [$text];
        $chosen = 0;
        $most = 0;
        foreach ($sentences as $index => $sentence) {
            $count = count(self::match(self::tokens($sentence), $terms, $prefixes));
            if ($count > $most) {
                [$chosen, $most] = [$index, $count];
            }
        }
        $shown = $sentences[$chosen];
        $last = $chosen;
        while (isset($sentences[$last + 1]) && mb_strlen($shown . ' ' . $sentences[$last + 1]) <= self::EXCERPT) {
            $shown .= ' ' . $sentences[++$last];
        }
        $before = $chosen > 0;
        $after = isset($sentences[$last + 1]);
        if (mb_strlen($shown) > self::EXCERPT) {
            // One long sentence: keep whole words around the first match. A number stays with all its digits and the word after it.
            $words = preg_split('/(?<!\p{N}) /u', $shown) ?: [$shown];
            $from = 0;
            foreach ($words as $index => $word) {
                if (self::match(self::tokens($word), $terms, $prefixes) !== []) {
                    $from = $index;
                    break;
                }
            }
            $to = $from;
            $size = mb_strlen($words[$from]);
            $room = self::EXCERPT - 4;
            for ($step = 0; $from > 0 && $step < 12 && $size + mb_strlen($words[$from - 1]) + 1 <= $room; ++$step) {
                $size += mb_strlen($words[--$from]) + 1;
            }
            while (isset($words[$to + 1]) && $size + mb_strlen($words[$to + 1]) + 1 <= $room) {
                $size += mb_strlen($words[++$to]) + 1;
            }
            $before = $before || $from > 0;
            $after = $after || isset($words[$to + 1]);
            $shown = implode(' ', array_slice($words, $from, $to - $from + 1));
        }
        return ($before ? '… ' : '') . $shown . ($after ? ' …' : '');
    }

    /** The excerpt already shows a match in the title or in the page itself. Only another origin needs words. */
    public static function obvious(string $reason): bool
    {
        return in_array($reason, ['Termes du titre', 'Passage de la page', 'Title terms', 'Page passage'], true);
    }

    /** @return list<array{string, bool}> The text in pieces. True marks a word of the query. */
    public static function marked(string $text, string $query): array
    {
        $terms = $prefixes = [];
        foreach (self::tokens($query) as $token) {
            // Short words such as « de » would mark half of the text.
            if (preg_match('/\A(?:\p{N}+|\p{L}[\p{L}\p{M}\p{N}]{2,})\z/u', (string) $token) === 1) {
                $terms[$token] = true;
                // A number matches whole, as in the search itself. PHP turns its key into an integer.
                if (preg_match('/\A\p{L}/u', (string) $token) === 1) {
                    $prefixes[$token] = true;
                }
            }
        }
        $pieces = [];
        foreach (preg_split('/([\p{L}\p{M}\p{N}]+)/u', $text, -1, PREG_SPLIT_DELIM_CAPTURE) ?: [$text] as $index => $piece) {
            if ($piece === '') {
                continue;
            }
            $pieces[] = [$piece, $terms !== [] && $index % 2 === 1 && self::match(self::tokens($piece), $terms, $prefixes) !== []];
        }
        return $pieces;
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

    /** The signs that make another name of the same letters: « C », « C++ » and « C# ». */
    private static function signs(string $text): string
    {
        return preg_replace('/[^+#]+/u', '', $text) ?? '';
    }

    /** Normalize selected text without translating it or indexing other variants. */
    public static function tokens(string $text, array $needles = []): array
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

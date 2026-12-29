<?php

declare(strict_types=1);

namespace App\PrivateV1;

/**
 * Ask for a figure or a date in any subject: « mangrove hauteur > 30 m », « anesthésie avant 1900 », « travaux entre 1960 et 1970 ».
 *
 * Each word of the question stands in the name or the nature of the subject, or in the label of the fact. The value of the text must prove the condition, in the same kind
 * of measure. Results follow their names and never the size of their values, because two labels can measure different things.
 */
final class FactSearch
{
    private const MOST = 3;
    private const EMPTY_WORDS = 'le|la|les|l|un|une|des|de|du|d|et|ou|a|au|aux|en|dans|sur|par|pour|avec|dont|qui|que|quoi|est|sont|ont|quel|quelle|quels|quelles|quand|combien|date|annee|s|se|ce|son|sa'
        . '|the|an|of|and|or|in|on|with|which|what|when|how|many|much|is|are|has|have|year|was|were';
    /** What a date word asks. */
    private const TIMES = ['avant'=>'<', 'before'=>'<', 'apres'=>'>', 'after'=>'>', 'depuis'=>'>=', 'since'=>'>=', "jusqu'en"=>'<=', 'until'=>'<=',
        'en'=>'=', 'in'=>'=', 'dans les'=>'=', 'in the'=>'=', 'au'=>'=', 'pendant les'=>'=', 'during the'=>'=', 'le'=>'=', 'on'=>'='];

    /** @return array{words: list<string>, operator: string, asked: list<array>, sign: bool, condition: string}|null */
    public static function parse(string $query, string $lang): ?array
    {
        $text = rtrim(MeasureQuery::normalize($query), ' ?.');
        if (strlen($text) > 512) {
            return null;
        }
        $asked = [];
        $sign = false;
        if (preg_match('/\A(?<subject>[^<>≤≥=]+?) *(?<operator><=|>=|[<>≤≥=]) *(?<value>[^<>≤≥=]+)\z/u', $text, $parts) === 1) {
            $sign = true;
            $operator = strtr($parts['operator'], ['≤'=>'<=', '≥'=>'>=']);
            $asked = StatedValue::read($parts['value'], $lang);
        } elseif (preg_match('/\A(?<subject>.+?) (?:(?:entre|between) (?<a>.+?) (?:et|and)|(?:de|from) (?<b>[0-9].*?) (?:a|to)) (?<z>.+)\z/u', $text, $parts, PREG_UNMATCHED_AS_NULL) === 1) {
            $operator = '=';
            $asked = StatedValue::read('entre ' . ($parts['a'] ?? $parts['b']) . ' et ' . $parts['z'], $lang);
        } else {
            foreach (MeasureQuery::COMPARISONS as $symbol => $words) {
                if (preg_match("/\A(?<subject>.+?) (?:$words) ?(?<value>[+−-]?[0-9].*)\z/u", $text, $parts) === 1) {
                    [$operator, $asked] = [$symbol, StatedValue::read($parts['value'], $lang)];
                    break;
                }
            }
            if ($asked === [] && preg_match('/\A(?<subject>.+?) (?<word>' . implode('|', array_reverse(array_keys(self::TIMES))) . ') (?<value>.+)\z/u', $text, $parts) === 1) {
                $operator = self::TIMES[$parts['word']];
                $value = in_array($parts['word'], ['dans les', 'pendant les'], true) ? 'les ' . $parts['value'] : $parts['value'];
                $asked = array_values(array_filter(StatedValue::read($value, $lang), static fn(array $one): bool => $one['kind'] === StatedValue::DATE));
            }
        }
        $asked = array_values(array_filter($asked, static fn(array $one): bool => $one['low'] !== null && $one['high'] !== null));
        $words = $asked === [] ? [] : self::words($parts['subject']);
        return $words === [] ? null : ['words'=>$words, 'operator'=>$operator, 'asked'=>$asked, 'sign'=>$sign, 'condition'=>trim(mb_substr($query, 0, 512))];
    }

    /** @return list<string> */
    private static function words(string $text): array
    {
        $skipped = array_fill_keys(explode('|', self::EMPTY_WORDS), true);
        $words = array_filter(PageSearch::tokens($text), static fn(string $word): bool => !isset($skipped[$word]));
        return array_values(array_unique(array_map(static fn(string $word): string => mb_strlen($word) > 3 ? rtrim($word, 'sx') : $word, $words)));
    }

    /** The kinds of measure of a page, as words that no reader types. A search opens only the pages that can answer. */
    public static function marks(array $page, string $lang): array
    {
        $marks = [];
        foreach (MeasureFacts::directFacts($page['body']) as [, $item]) {
            foreach (StatedValue::read($item['value'] ?? null, $item['lang'] ?? $lang, $item['title'] ?? '') as $value) {
                $marks[self::mark($value['kind'])] = true;
            }
        }
        return array_keys($marks);
    }

    /** The words of a page as anyone may read them. The marks serve the search only. */
    public static function unmarked(string $words): string
    {
        return trim(preg_replace('/(?:^| )osmeasure\w+/', '', $words) ?? $words);
    }

    private static function mark(string $kind): string
    {
        return 'osmeasure' . strtok($kind, ' ');
    }

    /** The place of one fact in its page. It stays when other facts come or leave. */
    public static function anchor(array $item): string
    {
        $value = $item['value'] ?? '';
        return 'fact-' . substr(hash('sha256', ($item['title'] ?? '') . "\0" . (is_scalar($value) ? MeasureFacts::valueText(is_bool($value) ? '' : $value) : '')), 0, 12);
    }

    /** « Lac artificiel » is a lake. « Musée de la tour » is no tower, and a type of the strict groups already has its answer. */
    private static function near(string $type, string $class, bool $french): bool
    {
        // The noun leads in French and ends in English: « lac artificiel », “artificial lake”.
        return MeasureQuery::category($type) === null && self::holds(array_slice(PageSearch::tokens($type), $french ? 0 : -1, 1), $class);
    }

    /**
     * @param bool $strict Only the subjects whose nature is a kind of the first word of the question and that the strict comparison leaves out
     * @return array{hits: list<array>, near: list<array{string, string, string}>} The facts that prove the condition, then a few that bear the words only
     */
    public static function find(array|PageRows $pages, array $asked, string $lang, ?int $enough = null, bool $strict = false): array
    {
        $marks = array_map(static fn(array $one): string => ' ' . self::mark($one['kind']), $asked['asked']);
        $lights = PageSearch::lights($pages);
        $planets = array_values(array_filter($asked['words'], static fn(string $word): bool => MeasureQuery::category($word) === 'planet'));
        $candidates = [];
        foreach ($pages instanceof PageRows ? $pages->words() : array_map(static fn(array $page): ?string => $page['words'] ?? null, $pages) as $id => $known) {
            $light = $lights[$id] ?? null;
            if ($light === null || !$light['technical'] || !is_string($light['subject_id']) || ($strict && !self::near($light['type'] ?? '', $asked['words'][0], str_starts_with($light['typeLang'] ?? $lang, 'fr')))) {
                continue;
            }
            if ($planets !== [] && MeasureQuery::category($light['type'] ?? '') !== 'planet' && self::holds(PageSearch::tokens($light['type'] ?? ''), $planets[0])) {
                continue;  // A dwarf planet is no planet, whatever the measure.
            }
            $names = PageSearch::tokens($light['title'] . "\n" . ($light['type'] ?? '') . "\n" . implode("\n", $light['names']));
            $left = array_values(array_filter($asked['words'], static fn(string $word): bool => !self::holds($names, $word)));
            if ($known === null || array_all($left, static fn(string $word): bool => str_contains(' ' . $known, ' ' . $word))) {
                // A unit that was forgotten is worth a word to the reader, so every kind stays a candidate for a bare number.
                $candidates[$id] = [count($left), $left, $known === null || array_any($marks, static fn(string $mark): bool => str_contains(' ' . $known, $mark))];
            }
        }
        uksort($candidates, static fn(int|string $a, int|string $b): int => $candidates[$a][0] <=> $candidates[$b][0] ?: strcmp((string)$a, (string)$b));
        $hits = $near = [];
        $opened = 0;
        foreach ($candidates as $id => [, $left, $answers]) {
            if ($enough !== null && count($hits) >= $enough) {
                break;
            }
            if (!$answers && ($hits !== [] || ++$opened > 20)) {
                continue;  // Its measures are of another kind: only a few of them explain an empty answer.
            }
            $page = $pages[$id];
            $proved = [];
            foreach (MeasureFacts::directFacts($page['body']) as [, $item]) {
                if ($item['status'] === 'disputed' || ($item['refs'] ?? []) === []) {
                    continue;
                }
                $label = PageSearch::tokens($item['title'] . "\n" . (is_string($item['value'] ?? null) ? preg_replace('/[0-9]+/', ' ', $item['value']) : ''));
                if (!array_all($left, static fn(string $word): bool => self::holds($label, $word))) {
                    continue;
                }
                $shown = [$page['title'], $item['title'], MeasureFacts::valueText($item['value'] ?? '')];
                if (!array_any(StatedValue::read($item['value'] ?? null, $item['lang'] ?? $lang, $item['title']), static fn(array $value): bool => array_any($asked['asked'],
                    static fn(array $one): bool => StatedValue::proves($value, $asked['operator'], $one)))) {
                    if (count($near) < self::MOST) {
                        $near[] = $shown;
                    }
                    continue;
                }
                $proved[] = $item;
            }
            if ($proved === []) {
                continue;
            }
            // They follow the order of the text.
            $proofs = $pages instanceof PageRows ? $pages->proofs((string)$id) : $page['proofs'] ?? [];
            $stated = array_map(static fn(array $item): array => self::stated($page, $item, $proofs), array_slice($proved, 0, self::MOST));
            $hits[] = ['id'=>(string)$id, 'title'=>$page['title'], 'type'=>$lights[$id]['type'] ?? '', 'context'=>$stated[0]['label'] . ' · ' . $stated[0]['value'],
                'anchor'=>$stated[0]['anchor'], 'reason'=>str_starts_with($lang, 'fr') ? 'Valeur du texte' : 'Value of the text', 'context_lang'=>$stated[0]['language'],
                'stated'=>$stated, 'more'=>count($proved) - count($stated)];
        }
        return ['hits'=>$hits, 'near'=>$near];
    }

    /** One fact with its place and the sentence that states it. A fact that no text of ours states shows its sources only. */
    private static function stated(array $page, array $item, array $proofs): array
    {
        $anchor = self::anchor($item);
        $sentence = $proofs[$anchor] ?? '';
        return ['label'=>$item['title'], 'value'=>MeasureFacts::valueText($item['value']), 'anchor'=>$anchor, 'language'=>$item['lang'] ?? 'und', 'sentence'=>$sentence,
            'passage'=>$sentence === '' ? '' : self::passage($page['body'], $sentence)];
    }

    /** The passage of the page where this sentence stands. */
    private static function passage(array $nodes, string $sentence): string
    {
        foreach ($nodes as $node) {
            if (in_array($node['kind'], ['paragraph', 'section'], true)) {
                $text = preg_replace(['/\[([^\]\r\n]+)\]\([^)\r\n]+\)/u', '/\s+/u'], ['$1', ' '], $node['text'] ?? '') ?? '';
                if (str_contains($text, $sentence)) {
                    return $node['key'] ?? '';
                }
            }
            if (in_array($node['kind'], ['section', 'layout'], true) && ($found = self::passage($node['children'] ?? [], $sentence)) !== '') {
                return $found;
            }
        }
        return '';
    }

    private static function holds(array $tokens, string $word): bool
    {
        $long = mb_strlen($word) > 3;
        return array_any($tokens, static fn(string $token): bool => $token === $word || ($long && str_starts_with($token, $word)));
    }
}

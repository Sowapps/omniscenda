<?php

declare(strict_types=1);

namespace App\PrivateV1;

/**
 * Where a published text is cut for reading. A layout holds positions only, so it can never add, remove or change a word.
 * It belongs to one exact text. A corrected text shows its own paragraphs until it receives another layout.
 */
final class TextLayout
{
    private const DIRECTORY = '/layouts/';
    // A link belongs to the word it touches, whatever its label. No position can fall inside it.
    private const WORD = '/(?:\[[^\[\]\r\n]+\]\([^()\s]+\)|\S)+/u';
    // The space inside a number, or before a known unit symbol. An elided word such as l’ or s’ is not a unit.
    private const INSIDE = '/(?<=[0-9]) (?=[0-9]{3}(?![0-9])|(?:[%‰€$]|°[CF]?|(?:[kcmµn]?m[²³]?|ha|[kmµ]?g|t|[cm]?[lL]|m?s|min|h|[kMGT]?(?:Hz|Wh?|V|J|eV|o)|[hkM]?Pa|mmHg|K)(?![\p{L}\p{N}\'’])))/u';

    /** @return array<string, list<array{int, string}>> The layouts of the given subjects, by digest of their text. */
    public static function read(array $ids): array
    {
        $layouts = [];
        foreach (array_unique($ids) as $id) {
            if (!is_string($id) || preg_match('/\A[a-z0-9-]{1,64}\z/', $id) !== 1) {
                continue;
            }
            $path = InstalledCatalogue::path() . self::DIRECTORY . $id . '.json';
            $bytes = is_file($path) ? file_get_contents($path) : false;
            $data = $bytes === false ? null : json_decode($bytes, true, 8);
            foreach (is_array($data['texts'] ?? null) ? $data['texts'] : [] as $digest => $breaks) {
                if (is_array($breaks) && array_is_list($breaks)) {
                    $layouts[$digest] = $breaks;
                }
            }
        }
        return $layouts;
    }

    /** The list already marks its items. A dash typed by the writer would show twice. */
    public static function item(string $piece): string
    {
        return preg_replace('/\A[-–•]\h+(?!\d)/u', '', $piece) ?? $piece;
    }

    /** Show a number and its unit on one line. Only the kind of space changes, and only on the page. */
    public static function together(string $text): string
    {
        return preg_replace(self::INSIDE, "\u{00A0}", $text) ?? $text;
    }

    /** Use a layout entirely or not at all: whole positions, in order, inside the text. */
    private static function positions(array $layout, int $count): array
    {
        $breaks = [];
        $last = 0;
        foreach ($layout as $break) {
            if (!is_array($break) || count($break) !== 2 || !is_int($break[0] ?? null) || !in_array($break[1] ?? null, ['p', 'li'], true)
                || $break[0] <= $last || $break[0] >= $count) {
                return [];
            }
            $last = $break[0];
            $breaks[$last] = $break[1];
        }
        return $breaks;
    }

    /**
     * Cut a text into paragraphs and lists. Joined again, the blocks give every word of the text in its order.
     *
     * @return list<array{string, list<string>}> 'p' with one text, 'ul' with one text per item.
     */
    public static function blocks(string $text, array $layouts, array $links = []): array
    {
        $text = trim($text);
        if (preg_match_all(self::WORD, $text, $found, PREG_OFFSET_CAPTURE) < 1) {
            return [['p', [$text]]];
        }
        $words = $found[0];
        $digest = hash('sha256', $text);
        $breaks = self::positions($layouts[$digest] ?? [], count($words));
        $blocks = [];
        $start = $words[0][1];
        $kind = 'p';
        foreach ($words as $index => [$word, $offset]) {
            $next = $words[$index + 1] ?? null;
            $end = $offset + strlen($word);
            $own = $next === null || preg_match('/\R[ \t]*\R/u', substr($text, $end, $next[1] - $end)) === 1;
            $cut = $breaks[$index + 1] ?? null;
            if (!$own && $cut === null) {
                continue;
            }
            $piece = TextLinks::write(substr($text, $start, $end - $start), $start, $links[$digest] ?? []);
            if ($kind === 'li' && $blocks !== [] && $blocks[array_key_last($blocks)][0] === 'ul') {
                $blocks[array_key_last($blocks)][1][] = $piece;
            } else {
                $blocks[] = [$kind === 'li' ? 'ul' : 'p', [$piece]];
            }
            $kind = $cut ?? 'p';
            $start = $next[1] ?? $end;
        }
        return $blocks;
    }

    /**
     * Show a generated Markdown copy with the blocks of the page. The copy joins the paragraphs of a text on one line.
     * A line is cut only when it holds exactly the words of its text, whatever follows them, such as its references.
     */
    public static function markdown(string $source, array $texts, array $layouts): string
    {
        $lines = preg_split('/\r\n|\n|\r/', $source);
        $label = static fn(string $word): string => preg_replace('/\[([^\[\]\r\n]+)\]\([^()\s]+\)/u', '$1', $word) ?? $word;
        foreach ($texts as $text) {
            $pieces = [];
            foreach (self::blocks($text, $layouts) as [$kind, $parts]) {
                foreach ($parts as $part) {
                    $pieces[] = [$kind, preg_match_all(self::WORD, $part, $found), array_map($label, $found[0])];
                }
            }
            $words = array_merge(...array_column($pieces, 2));
            foreach (count($pieces) < 2 ? [] : $lines as $number => $line) {
                $written = preg_match_all(self::WORD, $line, $found, PREG_OFFSET_CAPTURE) < count($words) ? [] : $found[0];
                if ($written === [] || $words !== array_map(static fn(array $word): string => MarkdownView::plain($label($word[0])),
                    array_slice($written, 0, count($words)))) {
                    continue;
                }
                $shown = [];
                $from = $first = 0;
                foreach ($pieces as $index => [$kind, $count]) {
                    $first += $count;
                    $to = isset($pieces[$index + 1]) ? $written[$first][1] : strlen($line);
                    $piece = rtrim(substr($line, $from, $to - $from));
                    $piece = $kind === 'ul' ? self::item($piece) : $piece;
                    if (preg_match('/\A(?:#{1,2} |- |[0-9]+\. )/', $piece) === 1) {
                        continue 2; // It would read as another kind of block.
                    }
                    // A blank line separates blocks. The items of one list follow each other.
                    $shown[] = ($index === 0 || ($kind === 'ul' && $pieces[$index - 1][0] === 'ul') ? '' : "\n") . ($kind === 'ul' ? '- ' : '') . $piece;
                    $from = $to;
                }
                $lines[$number] = implode("\n", $shown);
                break;
            }
        }
        return implode("\n", $lines);
    }
}

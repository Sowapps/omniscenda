<?php

declare(strict_types=1);

namespace App\PrivateV1;

/** Render the reading subset produced by the knowledge catalogue. */
final class MarkdownView
{
    private const TEXT_ESCAPES = [
        '\\\\' => '\\', '\[' => '[', '\]' => ']', '\#' => '#', '\!' => '!',
        '\*' => '*', '\_' => '_', '\~' => '~', '\|' => '|', '\`' => '`',
        '&amp;' => '&', '&lt;' => '<', '&gt;' => '>',
    ];

    /**
     * @param array<string, string|null> $links Exact relative hrefs mapped to authorized wiki URLs.
     */
    public static function render(string $source, array $links, bool $raw): string
    {
        if ($raw) {
            return '<pre><code>' . self::escape($source) . '</code></pre>';
        }

        $html = '';
        $open = null;
        foreach (preg_split('/\r\n|\n|\r/', $source) as $line) {
            $content = $line;
            $start = '';
            if (trim($line, " \t") === '') {
                $tag = null;
            } elseif (preg_match('/\A(#{1,2}) (.*)\z/', $line, $match)) {
                $tag = $match[1] === '#' ? 'h1' : 'h2';
                $content = $match[2];
            } elseif (str_starts_with($line, '- ')) {
                $tag = 'ul';
                $content = substr($line, 2);
            } elseif (preg_match('/\A([0-9]+)\. (.*)\z/', $line, $match)) {
                $tag = 'ol';
                $content = $match[2];
                $start = $match[1] === '1' ? '' : ' start="' . $match[1] . '"';
            } else {
                $tag = 'p';
            }

            if ($open !== null && $open !== $tag) {
                $html .= "</$open>\n";
                $open = null;
            }
            if ($tag === null) {
                continue;
            }

            $content = self::inline($content, $links);
            if ($tag === 'h1' || $tag === 'h2') {
                $html .= "<$tag>$content</$tag>\n";
                continue;
            }

            if ($open === null) {
                $html .= "<$tag$start>";
            } elseif ($tag === 'p') {
                $html .= "\n";
            }
            $html .= $tag === 'p' ? $content : "<li>$content</li>";
            $open = $tag;
        }

        return $open === null ? $html : $html . "</$open>\n";
    }

    private static function inline(string $line, array $links): string
    {
        // Consume escaped punctuation before looking for link delimiters.
        $pattern = <<<'REGEX'
        ~ \\. | (!?) \[ ((?: \\. | [^\\\[\]] )*+) \] \( ([^()\s]*) \) ~x
        REGEX;
        preg_match_all($pattern, $line, $matches, PREG_SET_ORDER | PREG_OFFSET_CAPTURE);
        $html = '';
        $offset = 0;
        foreach ($matches as $match) {
            if (!isset($match[3]) || $match[1][0] === '!') {
                continue;
            }
            [$markup, $position] = $match[0];
            $html .= self::text(substr($line, $offset, $position - $offset));
            $label = self::text($match[2][0]);
            $href = $match[3][0];
            $url = preg_match('~\A(?![/#?]|[A-Za-z][A-Za-z0-9+.-]*:)[^\x00-\x20\x7f\\\\]+\z~', $href)
                ? ($links[$href] ?? null)
                : null;
            $html .= self::wikiUrl($url) ? '<a href="' . self::escape($url) . '">' . $label . '</a>' : $label;
            $offset = $position + strlen($markup);
        }
        return $html . self::text(substr($line, $offset));
    }

    private static function wikiUrl(mixed $url): bool
    {
        if (!is_string($url) || !preg_match('~\A/(?:fr|en)/(?:wiki|history)(?=[/?#]|\z)[^\x00-\x20\x7f\\\\]*\z~', $url)) {
            return false;
        }
        $path = preg_split('/[?#]/', $url, 2)[0];
        return preg_match('~\A/(?:fr|en)/(?:wiki(?:/[\p{L}\p{M}\p{N}-]+)*/?|history/[a-z0-9-]+)\z~u', rawurldecode($path)) === 1;
    }

    private static function text(string $text): string
    {
        return self::escape(self::plain($text));
    }

    public static function plain(string $text): string
    {
        return strtr($text, self::TEXT_ESCAPES);
    }

    private static function escape(string $text): string
    {
        return htmlspecialchars($text, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
    }
}

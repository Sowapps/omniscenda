<?php

declare(strict_types=1);

use App\PrivateV1\MarkdownView;

require dirname(__DIR__) . '/src/PrivateV1/MarkdownView.php';

function expectMarkdown(string $name, string $expected, string $actual): void
{
    if ($expected !== $actual) {
        throw new RuntimeException("$name\nExpected:\n$expected\nActual:\n$actual");
    }
}

$french = <<<'MARKDOWN'
# Lune

[Catalogue](../../README.md) · [Terre](../terre/README.md)

La Lune est l’unique satellite naturel de la Terre. 〔1, 2〕

## Fiche technique

- Rayon moyen volumétrique — 1 737,4 km
- [Historique (JSON)](history.json)

## Sources

1. NASA — https://science.nasa.gov/moon/facts/
2. Article de référence

## Versions et données

- [Version 1](revisions/1/README.md)
MARKDOWN;
$links = [
    '../../README.md' => '/fr/wiki/?lang=fr-CA',
    '../terre/README.md' => '/fr/wiki/terre?lang=fr-CA',
    'history.json' => null,
    'revisions/1/README.md' => '/fr/wiki/lune/markdown?lang=fr-CA&revision=1#sources',
];
$expectedFrench = <<<'HTML'
<h1>Lune</h1>
<p><a href="/fr/wiki/?lang=fr-CA">Catalogue</a> · <a href="/fr/wiki/terre?lang=fr-CA">Terre</a></p>
<p>La Lune est l’unique satellite naturel de la Terre. 〔1, 2〕</p>
<h2>Fiche technique</h2>
<ul><li>Rayon moyen volumétrique — 1 737,4 km</li><li>Historique (JSON)</li></ul>
<h2>Sources</h2>
<ol><li>NASA — https://science.nasa.gov/moon/facts/</li><li>Article de référence</li></ol>
<h2>Versions et données</h2>
<ul><li><a href="/fr/wiki/lune/markdown?lang=fr-CA&amp;revision=1#sources">Version 1</a></li></ul>
HTML;
expectMarkdown('French generated article', $expectedFrench . "\n", MarkdownView::render($french, $links, false));

$english = "# Omniscenda\r\n\r\n## The project name\r\n\r\n"
    . "Readers can trace the evidence.\r\nSee the [current version](../../README.en.md).\r\n"
    . "  \r\nAnother paragraph.";
expectMarkdown('English prose and CRLF', "<h1>Omniscenda</h1>\n<h2>The project name</h2>\n"
    . "<p>Readers can trace the evidence.\nSee the "
    . '<a href="/en/wiki/omniscenda?lang=en-GB">current version</a>.</p>' . "\n<p>Another paragraph.</p>\n",
    MarkdownView::render($english, ['../../README.en.md' => '/en/wiki/omniscenda?lang=en-GB'], false));

$literals = <<<'MARKDOWN'
# C \# \* \_ \~ \| \! \` \\

\[Literal\](page.md) · [A \[B\] &amp; &lt;C&gt;](page.md)
\## Section text

<strong>Text</strong> &lt;em&gt; &amp;lt; &#60; " ' **literal**
![Image](page.md)
MARKDOWN;
$expectedLiterals = <<<'HTML'
<h1>C # * _ ~ | ! ` \</h1>
<p>[Literal](page.md) · <a href="/fr/wiki/%C3%A9toile">A [B] &amp; &lt;C&gt;</a>
## Section text</p>
<p>&lt;strong&gt;Text&lt;/strong&gt; &lt;em&gt; &amp;lt; &amp;#60; &quot; &#039; **literal**
![Image](page.md)</p>
HTML;
expectMarkdown('Generated escapes, HTML, and unsupported inline markup', $expectedLiterals . "\n",
    MarkdownView::render($literals, ['page.md' => '/fr/wiki/%C3%A9toile'], false));

$blocked = <<<'MARKDOWN'
[Missing](absent.md) [Null](hidden.md) [Mismatch](../page.md)
[External](https://example.test/) [Network path](//example.test/) [Absolute](/fr/wiki/lune)
[External map](external.md) [Network map](network.md) [Scheme map](scheme.md)
[Other route](route.md) [Traversal](traversal.md) [Encoded traversal](encoded.md)
[Backslash](backslash.md) [Control](control.md) [Wrong type](type.md)
MARKDOWN;
expectMarkdown('Only exact relative keys and internal wiki destinations become links',
    "<p>Missing Null Mismatch\nExternal Network path Absolute\nExternal map Network map Scheme map\n"
    . "Other route Traversal Encoded traversal\nBackslash Control Wrong type</p>\n",
    MarkdownView::render($blocked, [
        'hidden.md' => null,
        'page.md' => '/fr/wiki/lune',
        'https://example.test/' => '/fr/wiki/lune',
        '//example.test/' => '/fr/wiki/lune',
        '/fr/wiki/lune' => '/fr/wiki/lune',
        'external.md' => 'https://example.test/',
        'network.md' => '//example.test/',
        'scheme.md' => 'data:text/plain,example',
        'route.md' => '/fr/wiki-help',
        'traversal.md' => '/fr/wiki/../../reader/',
        'encoded.md' => '/fr/wiki/%2e%2e/reader/',
        'backslash.md' => '/fr/wiki/\reader',
        'control.md' => "/fr/wiki/lune\t",
        'type.md' => ['/fr/wiki/lune'],
    ], false));

expectMarkdown('Mapped query remains in one escaped attribute',
    "<p><a href=\"/en/wiki/moon?q=&quot;résumé&quot;&amp;lang=en-GB\">Moon</a></p>\n",
    MarkdownView::render('[Moon](README.md)', ['README.md' => '/en/wiki/moon?q="résumé"&lang=en-GB'], false));

$raw = "\r\n# Lune\r\n  [Terre](../terre/README.md)\r\n</code><b>É&amp; \" '</b>\n";
expectMarkdown('Raw source preserves whitespace, escapes markup and leaves link syntax intact',
    "<pre><code>\r\n# Lune\r\n  [Terre](../terre/README.md)\r\n"
    . "&lt;/code&gt;&lt;b&gt;É&amp;amp; &quot; &#039;&lt;/b&gt;\n</code></pre>",
    MarkdownView::render($raw, $links, true));

expectMarkdown('Empty formatted source', '', MarkdownView::render("\r\n\t ", [], false));
expectMarkdown('Empty raw source', '<pre><code></code></pre>', MarkdownView::render('', [], true));

echo "8 Markdown view checks passed.\n";

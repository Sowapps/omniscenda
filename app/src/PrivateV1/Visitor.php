<?php

declare(strict_types=1);

namespace App\PrivateV1;

use Symfony\Component\HttpFoundation\{JsonResponse, Request, Response};

final class Visitor
{
    private const ASSETS = [
        '/reader' => 'index.html', '/reader/' => 'index.html', '/reader/index.html' => 'index.html',
        '/reader/entry.js' => 'entry.js', '/reader/article.js' => 'article.js',
        '/reader/find.js' => 'find.js', '/reader/messages.js' => 'messages.js',
        '/reader/visitor.css' => 'visitor.css', '/reader/timeline.js' => 'timeline.js',
        '/reader/discography.js' => 'discography.js',
        '/reader/layers.svg' => 'layers.svg', '/reader/waves.svg' => 'waves.svg',
        '/reader/wiki.js' => 'wiki.js', '/reader/wiki.css' => 'wiki.css',
    ];

    public static function serve(Request $request, string $path, string $home): Response
    {
        $mode = getenv('OS_READER_MODE');
        if ($mode === 'restricted' && $request->cookies->has('os_session')) {
            $identity = Application::call($home, 'O01', '{}', ['session'=>$request->cookies->get('os_session')]);
            $actor = json_decode($identity->getContent(), true, 16, JSON_THROW_ON_ERROR);
            // Legacy pages can compose all visitor views, including history, media and exports.
            $needed = array_keys(array_filter(Application::operations(),
                static fn(array $op, string $id): bool => str_starts_with($id, 'R') && $op['access'] === 'public',
                ARRAY_FILTER_USE_BOTH
            ));
            if (!$identity->isSuccessful() || array_diff($needed, $actor['actions'] ?? [])) {
                return self::denied($path, 'Full reader access required.');
            }
        } elseif ($mode !== false && $mode !== 'public') {
            if ($mode === 'restricted' && preg_match('~^/(fr|en)/wiki(?:/|$)~', $path, $language)) {
                return new Response('', 303, ['Location'=>'/reader/versions?lang='.$language[1]]);
            }
            return self::denied($path, 'Reader unavailable.');
        }
        if (getenv('OS_PAGE_MODE') === 'legacy' && $path === '/api/reader/package'
            && PageHttp::requestsPackage($request)) {
            return new JsonResponse(['error'=>'Composed edition unavailable.'], 406);
        }
        if (PageHttp::handles($request, $path)) {
            return PageHttp::serve($request, $path, $home);
        }
        if ($path === '/reader') {
            $query = $request->getQueryString();
            return new Response('', 308, ['Location'=>'/reader/' . ($query === null ? '' : '?' . $query)]);
        }
        if (isset(self::ASSETS[$path])) {
            $asset = self::ASSETS[$path];
            $type = match (pathinfo($asset, PATHINFO_EXTENSION)) {
                'js'=>'text/javascript', 'css'=>'text/css', 'html'=>'text/html', 'svg'=>'image/svg+xml',
            };
            $bytes = file_get_contents(dirname(__DIR__, 2) . '/public/visitor/' . $asset);
            if ($bytes === false) {
                throw new \RuntimeException('Unavailable asset.');
            }
            return new Response($bytes, 200, ['Content-Type'=>"$type; charset=utf-8"]);
        }

        $single = $path === '/api/reader/export';
        $missing = new JsonResponse(['error'=>'Unavailable.'], 404);
        if (!$single && !in_array($path, ['/api/reader', '/api/reader/package'], true)) {
            return $missing;
        }
        $query = $request->query->all();
        $lang = $query['lang'] ?? 'fr';
        $id = $query['id'] ?? '';
        if (!is_string($lang) || !preg_match('/^(fr|en)(-(?:[a-z]{2}|[0-9]{3}))?$/iD', $lang)
            || $single && (!is_string($id) || !preg_match('/^[a-zA-Z0-9-]{1,64}$/D', $id))
            || array_diff(array_keys($query), $single ? ['id','lang'] : ['lang'])
            || !Http::hasExactQueryNames($request, $query)) {
            return new JsonResponse(['error'=>'Invalid parameters.'], 400);
        }
        // Only explicitly released subjects can cross the private application boundary.
        // Never derive a visitor response from an operator list or an authentication fallback.
        new Service($home);
        $export = $path !== '/api/reader';
        $shelf = PageEdition::shelf($home, strtolower(substr($lang, 0, 2)), $export);
        $state = (new Store($home . '/data'))->transaction(static fn(array $state): array => $state);
        if ($single) {
            $articles = self::project(PageAdmission::catalog(ReadingRecords::around($shelf, $state, $id)), $lang, $export);
            $record = Subject::resolve(Subject::index($articles), $id);
            return $record === null ? $missing : new JsonResponse($record, 200, [
                'Content-Disposition'=>'attachment; filename="article.json"',
            ]);
        }
        return WrittenAnswer::of((static function () use ($shelf, $state, $lang, $export): \Generator {
            $json = static fn(mixed $value): string => json_encode($value, JsonResponse::DEFAULT_ENCODING_OPTIONS | JSON_THROW_ON_ERROR);
            yield '{"lang":' . $json($lang) . ',"articles":[';
            $first = true;
            foreach (ReadingRecords::visible($shelf, $state, $lang, $export) as $article) {
                yield ($first ? '' : ',') . $json($article);
                $first = false;
            }
            yield ']}';
        })(), ['Content-Type'=>'application/json']);
    }

    private static function denied(string $path, string $error): Response
    {
        if (!str_starts_with($path, '/api/') && preg_match(ReadingHttp::ROUTE, $path, $route)
            && $route[1] === 'history') {
            return PageHttp::deniedHistory(substr($path, 1, 2));
        }
        return new JsonResponse(['error'=>$error], 403);
    }

    /** The caller supplies one current state, including current restrictions. */
    public static function project(array $catalog, string $lang, bool $export, bool $sectionAnchors = false): array
    {
        $rows = [];
        foreach ($catalog as $key => $original) {
            if (!is_array($original) || ($original['id'] ?? '') !== (string)$key
                || ($original['published'] ?? false) !== true || ($original['allowed'] ?? false) !== true
                || ($original['kind'] ?? '') !== 'subject') {
                continue;
            }
            if ($sectionAnchors && is_array($original['sections'] ?? null)) {
                foreach ($original['sections'] as $index => $section) {
                    if (is_array($section)) {
                        $original['sections'][$index]['_anchor_row'] = $index;
                    }
                }
            }
            $article = Citations::project($original, $export);
            if ($article === null) {
                continue;
            }
            $rows[] = $article;
        }
        $visible = PublicRead::project($rows, $sectionAnchors);
        $titles = [];
        foreach ($visible as &$article) {
            $id = $article['id'];
            $article['attribution'] = $catalog[$id]['policy']['attribution'];
            $credits = [];
            foreach ($catalog[$id]['sources'] as $source) {
                $credits[$source['id']] = $source['policy']['attribution'];
            }
            foreach ($article['sources'] as &$citation) {
                $citation['attribution'] = $credits[$citation['id']];
            }
            unset($citation);
            $variants = $catalog[$id]['variants'] ?? [];
            $variants = is_array($variants) ? $variants : [];
            $article['languages'] = [];
            foreach (['title','lead'] as $field) {
                $article['languages'][$field] = self::field(
                    $article[$field], $article['lang'], $article['revision'], $variants[$field] ?? null, $lang
                );
            }
            if (isset($variants['type']) && is_string($article['type'] ?? null)) {
                $article['languages']['type'] = self::field(
                    $article['type'], $article['lang'], $article['revision'], $variants['type'], $lang
                );
            }
            foreach ($article['facts'] as &$fact) {
                if (!isset($fact['id'])) {
                    continue;
                }
                foreach (['label','value','reason'] as $name) {
                    $path = $fact['id'] === 'article.granularity' && $name === 'value'
                        ? 'granularity' : 'fact.' . $fact['id'] . '.' . $name;
                    if (isset($variants[$path]) && is_string($fact[$name] ?? null)) {
                        $article['languages'][$path] = self::field(
                            $fact[$name], $article['lang'], $article['revision'], $variants[$path], $lang
                        );
                    }
                }
            }
            unset($fact);
            $sectionRefs = $variants === [] ? [] : self::sectionReferences($catalog[$id]['sections']);
            foreach ($article['sections'] as &$part) {
                // Legacy translations address the original text pair. A duplicate
                // pair or changed evidence cannot identify the reviewed section.
                $sourceKey = self::sectionKey($part);
                $options = ($sectionRefs[$sourceKey] ?? null) === $part['refs'] ? $variants : null;
                if ($sectionAnchors) {
                    $part['_legacy_texts'] = self::legacyTexts($part, $options ?? [], $sourceKey, $article);
                }
                foreach (['heading','text'] as $field) {
                    $language = self::field(
                        $part[$field], $article['lang'], $article['revision'], $options["$sourceKey.$field"] ?? null, $lang
                    );
                    $part[$field . 'Lang'] = $language['lang'];
                }
            }
            unset($part);
            $titles[$id] = $article['title'];
        }
        unset($article);
        $visible = Relations::connect($visible);
        foreach ($visible as &$article) {
            $allowed = array_fill_keys(array_column($article['relations'], 'target'), true);
            $strip = static fn(string $text): string => preg_replace_callback(
                '/\[[^\]\r\n]+\]\(([^)\r\n]+)\)/u',
                static fn(array $m): string => isset($allowed[$m[1]]) ? $m[0] : "\n", $text
            );
            $article['lead'] = $strip($article['lead']);
            foreach ($article['sections'] as &$section) {
                $section['text'] = $strip($section['text']);
                if ($sectionAnchors) {
                    $hashes = [];
                    foreach ($section['_legacy_texts'] as [$heading, $text]) {
                        $hashes[] = self::sectionKey(['heading' => $heading, 'text' => $strip($text)]);
                    }
                    $section['_legacy_hashes'] = array_values(array_unique($hashes));
                    unset($section['_legacy_texts']);
                }
            }
            unset($section);
            foreach ($article['relations'] as &$edge) {
                $edge['label'] = $titles[$edge['target']];
                $edge['type'] = $catalog[$edge['target']]['type'];
            }
            unset($edge);
        }
        unset($article);
        return $visible;
    }

    public static function sectionKey(array $section): string
    {
        return hash('sha256', $section['heading'] . "\0" . $section['text']);
    }

    /** Reserve potential legacy fragments even when a sibling is currently hidden. */
    public static function legacyCandidates(array $row): array
    {
        if (!is_array($row['sections'] ?? null) || !in_array($row['lang'] ?? null, ['fr', 'en'], true)) {
            return [];
        }
        $variants = is_array($row['variants'] ?? null) ? $row['variants'] : [];
        $sectionRefs = $variants === [] ? [] : self::sectionReferences($row['sections']);
        $hashes = [];
        foreach ($row['sections'] as $index => $section) {
            if (!is_string($section['heading'] ?? null) || !is_string($section['text'] ?? null)) {
                continue;
            }
            $key = self::sectionKey($section);
            $hashes[$index][] = $key;
            if (($sectionRefs[$key] ?? null) === ($section['refs'] ?? [])) {
                foreach (self::legacyTexts($section, $variants, $key, $row) as [$heading, $text]) {
                    $hashes[$index][] = self::sectionKey(compact('heading', 'text'));
                }
            }
        }
        return $hashes;
    }

    /** Reproduce the text pairs that the reader could select before stable anchors. */
    private static function legacyTexts(array $section, array $variants, string $key, array $article): array
    {
        $locales = ['fr' => true, 'en' => true];
        foreach (['heading', 'text'] as $field) {
            $options = $variants["$key.$field"] ?? null;
            foreach (is_array($options) ? $options : [] as $option) {
                $tag = $option['lang'] ?? null;
                if (is_string($tag) && preg_match('/\A(?:fr|en)-(?:[a-z]{2}|[0-9]{3})\z/i', $tag)) {
                    $locales[strtolower($tag)] = true;
                }
            }
        }

        $pairs = [];
        foreach ($locales as $locale => $_) {
            $heading = $section['heading'];
            $text = $section['text'];
            self::field($heading, $article['lang'], $article['revision'], $variants["$key.heading"] ?? null, $locale);
            self::field($text, $article['lang'], $article['revision'], $variants["$key.text"] ?? null, $locale);
            $pairs[] = [$heading, $text];
        }
        return $pairs;
    }

    private static function sectionReferences(array $sections): array
    {
        $references = [];
        foreach ($sections as $section) {
            if (!is_string($section['heading'] ?? null) || !is_string($section['text'] ?? null)) {
                continue;
            }
            $key = self::sectionKey($section);
            $references[$key] = array_key_exists($key, $references) ? null : ($section['refs'] ?? null);
        }
        return $references;
    }

    /** @return array{lang: string, fallback: bool} */
    private static function field(string &$value, string $original, int $revision, mixed $variants, string $lang): array
    {
        $options = is_array($variants) && array_is_list($variants) ? $variants : [];
        $options[] = [
            'lang'=>$original, 'text'=>$value, 'reviewed'=>true, 'revision'=>$revision,
        ];
        $chosen = Languages::resolve($options, $lang, $revision);
        $value = $chosen['text'] ?? $value;
        $actual = $chosen['lang'] ?? $original;
        return [
            'lang'=>$actual, 'fallback'=>strcasecmp($actual, $lang) !== 0,
        ];
    }
}

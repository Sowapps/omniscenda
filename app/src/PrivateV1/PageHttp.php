<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DomainException;
use Symfony\Component\HttpFoundation\{JsonResponse, Request, Response};

final class PageHttp
{
    private const MEDIA_TYPE = 'application/vnd.os.pages+json';

    private const PREVIOUS_TYPE = 'application/vnd.uk.pages+json';

    private const UNAVAILABLE = ['fr'=>'Page indisponible.', 'en'=>'Page unavailable.'];

    public static function requestsPackage(Request $request): bool
    {
        $accept = strtolower((string)$request->headers->get('Accept'));
        return str_contains($accept, 'application/vnd.os.') || str_contains($accept, 'application/vnd.uk.');
    }

    public static function handles(Request $request, string $path): bool
    {
        if (getenv('OS_PAGE_MODE') === 'legacy') {
            return false;
        }
        return in_array($path, ['/reader','/reader/','/reader/index.html','/api/reader/search'], true)
            || str_starts_with($path, '/api/reader/pages/')
            || preg_match(ReadingHttp::ROUTE, $path)
            || str_starts_with($path, '/media/')
            || preg_match('~^/(fr|en)/(wiki|help)(/|$)~D', $path)
            || ($path === '/api/reader/package' && self::requestsPackage($request));
    }

    /** A page also needs its neighbours. The catalogue read by OS and by the search interface does not, and stays light. */
    public static function library(string $home, string $lang, bool $export, bool $page = false): array
    {
        return PageEdition::read($home, $lang, $export, static function (
            array $state, string $edition = '', ?array $bundle = null
        ) use ($lang, $export, $page): array {
            $library = PageLibrary::build($state, $lang, $export);
            if (!$export) {
                foreach ($library['pages'] as $id => $built) {
                    if (is_string($built['subject_id'] ?? null)) {
                        $library['pages'][$id]['names'] = $built['names'] = TextLinks::names((string)$id);
                    }
                    $library['pages'][$id]['words'] = PageSearch::words($built, $library['pages']);
                }
                $library['markdown'] = WikiMarkdown::grants($state, $library['pages'], $lang, $bundle);
                $library['domains'] = WikiMarkdown::domains($library['markdown']);
                if ($page) {
                    $library['near'] = self::near($state, $lang);
                }
            }
            return $library;
        }, $page ? 'page' : 'read');
    }

    /**
     * What a page links to outside its own library: its address in the other language and the parts that can be exported.
     * Both come from the state and the rights of the page itself, so they expire and change with it.
     */
    private static function near(array $state, string $lang): array
    {
        $translated = PageLibrary::build($state, str_starts_with($lang, 'fr') ? 'en' : 'fr', false);
        $download = PageLibrary::build($state, $lang, true);
        $near = ['edition'=>$download['edition'], 'translations'=>[], 'exports'=>[]];
        foreach ($translated['urls'] as $id => $url) {
            $near['translations'][$id] = [$url, isset($translated['pages'][$id]['technical'])];
        }
        foreach ($download['pages'] + $download['extracts'] as $id => $_) {
            $selection = $download['extracts'][$id] ?? $download['pages'][$id];
            $nodes = array_filter($selection['body'], static fn(array $node): bool =>
                !empty($node['heading']) && ($node['key'] !== 'sections' || empty($selection['_incompleteSections'])));
            $near['exports'][$id] = ['whole'=>isset($download['pages'][$id]), 'nodes'=>array_column($nodes, 'key')];
        }
        return $near;
    }

    public static function serve(Request $request, string $path, string $home): Response
    {
        $web = !str_starts_with($path, '/api/') && !str_starts_with($path, '/media/');
        $lang = str_starts_with($path, '/en/') ? 'en' : 'fr';
        $retry = null;
        try {
            $params = $request->query->all();
            $detail = preg_match(ReadingHttp::ROUTE, $path, $route);
            $webPage = preg_match('~^/(fr|en)/(wiki|help|history|sources|notices)(/|$)~D', $path) === 1;
            if (isset($params['lang'])) {
                if (!is_string($params['lang']) || !preg_match('/^(fr|en)(-(?:[a-z]{2}|[0-9]{3}))?$/iD', $params['lang'])) {
                    throw new DomainException('Invalid language.', 400);
                }
                $family = strtolower(substr($params['lang'], 0, 2));
                if ($webPage && $family !== $lang) {
                    throw new DomainException('Language must match the route.', 400);
                }
                $lang = $family;
            }
            $markdown = preg_match('~^/(?:fr|en)/wiki/[^/]+/markdown(?:/raw)?$~D', $path) === 1;
            $allowed = match (true) {
                $markdown => ['q','lang','revision'],
                $detail === 1 => ['from','to','lang','edition','revision','node','schema'],
                str_starts_with($path, '/reader') => ['id','slug','lang','q','view'],
                $path === "/$lang/wiki/" && isset($params['domain']) => ['domain','lang'],
                $path === "/$lang/wiki/" && isset($params['status']) => ['status','lang'],
                $webPage => ['q','cursor','lang'],
                $path === '/api/reader/search' => ['lang','q','limit','cursor'],
                str_starts_with($path,'/media/') => [],
                $path === '/api/reader/package' => ['lang','edition','schema'],
                str_ends_with($path,'/export') => ['lang','edition','node','schema'],
                default => ['lang','edition'],
            };
            if (array_diff(array_keys($params), $allowed)
                || !Http::hasExactQueryNames($request, $params)) {
                throw new DomainException('Invalid parameters.', 400);
            }
            foreach ($params as $value) {
                if (!is_string($value) || !preg_match('/\A[^\x00-\x1f\x7f]{0,512}\z/u', $value)) {
                    throw new DomainException('Invalid parameter.', 400);
                }
            }
            if ($markdown && isset($params['revision']) && !preg_match('/^[1-9][0-9]{0,15}$/D', $params['revision'])) {
                throw new DomainException('Invalid revision.', 400);
            }
            if ($path === "/$lang/wiki/") {
                $retry = array_intersect_key($params, ['q'=>true, 'lang'=>true]);
            }
            return $detail ? ReadingHttp::serve($home, $lang, $route, $params)
                : self::resolve($home, $request, $path, $lang, $params);
        } catch (\Throwable $e) {
            $status = $e instanceof DomainException && in_array($e->getCode(), [400,404,406,409], true)
                ? $e->getCode() : 503;
            if ($status === 503) {
                error_log('Page delivery failed in ' . basename($e->getFile()) . ' line ' . $e->getLine() . ' (' . $e::class . ')');
            }
            if ($web && $status === 404) {
                return Http::isWebPath($path) ? self::missingPage($lang)
                    : new JsonResponse(['error'=>'Route unavailable.'], 404);
            }
            $error = (match ($status) {
                400 => ['fr'=>'Paramètres incorrects.', 'en'=>'Invalid parameters.'],
                404 => self::UNAVAILABLE,
                406 => ['fr'=>'Version indisponible.', 'en'=>'Version unavailable.'],
                409 => ['fr'=>'La version a changé.', 'en'=>'Edition changed.'],
                default => ['fr'=>'Service indisponible.', 'en'=>'Service unavailable.'],
            })[$lang];
            $hint = match ($status) {
                400, 409 => $status === 409 || ($retry !== null && isset($params['cursor']))
                    ? ($lang === 'fr' ? 'Relancez la recherche.' : 'Restart your search.')
                    : '',
                503 => $lang === 'fr' ? 'Réessayez dans un instant.' : 'Try again shortly.',
                default => '',
            };
            return $web ? self::errorPage($lang, $status, $error, $hint, $retry)
                : new JsonResponse(['error'=>trim("$error $hint")], $status);
        }
    }

    public static function missingPage(string $lang): Response
    {
        return self::errorPage($lang, 404, self::UNAVAILABLE[$lang]);
    }

    public static function deniedHistory(string $lang): Response
    {
        return self::errorPage($lang, 403, $lang === 'fr' ? 'Accès à l’historique refusé.' : 'History access denied.');
    }

    private static function errorPage(
        string $lang, int $status, string $error, string $hint = '', ?array $retry = null
    ): Response {
        $options = ['error'=>$error, 'hint'=>$hint, 'restart'=>$hint !== '' && in_array($status, [400,409], true),
            'omitReaderAssets'=>$status === 403 || getenv('OS_READER_MODE') === 'restricted'];
        if ($retry !== null) {
            $other = $lang === 'fr' ? 'en' : 'fr';
            $options['contentLanguage'] = $retry['lang'] ?? $lang;
            $options['alternate'] = "/$other/wiki/";
        }
        if (getenv('OS_PAGE_MODE') === 'legacy') {
            $options['homePath'] = "/$lang";
        }
        return new Response(WikiHtml::render(null, [], $lang, $retry['q'] ?? '', [], $options), $status, [
            'Content-Type'=>'text/html; charset=utf-8', 'Content-Language'=>$lang,
        ]);
    }

    private static function resolve(string $home, Request $r, string $path, string $lang, array $params): Response
    {
        if (str_starts_with($path, '/media/')) {
            new Service($home);
            if (preg_match('~\A/media/composition/(fr|en)/[0-9a-f]{64}\z~', $path, $parts) === 1) {
                $library = self::library($home, $parts[1], false);
                return PageMedia::response($library['assets'], $path, $r);
            }
            $assets = (new Store($home . '/data'))->transaction(
                static fn(array $state): array => PageLibrary::assets($state, $lang)
            );
            return PageMedia::response($assets, $path, $r);
        }
        $whole = $path === '/api/reader/package';
        $type = strtolower(trim((string)$r->headers->get('Accept')));
        if ($whole && !in_array($type, [self::MEDIA_TYPE, self::PREVIOUS_TYPE], true)) {
            throw new DomainException('Unsupported package.', 406);
        }
        $api = str_starts_with($path, '/api/');
        $export = $whole || ($api && str_ends_with($path, '/export'));
        $requested = strtolower($params['lang'] ?? $lang);
        $library = self::library($home, $requested, $export, !$api);
        ['pages'=>$pages, 'registry'=>$paths, 'urls'=>$urls, 'edition'=>$edition] = $library;
        if (isset($params['edition']) && !hash_equals($edition, $params['edition'])) {
            throw new DomainException('Edition changed.', 409);
        }
        $query = trim($params['q'] ?? '');
        $searchParams = $query !== '' ? ['q'=>$query] : [];
        $root = "/$lang/wiki/";
        if (str_starts_with($path, '/reader')) {
            $url = $root;
            if (isset($params['id']) || isset($params['slug'])) {
                $id = $params['id'] ?? '';
                $slug = $params['slug'] ?? '';
                $articles = array_column(array_filter($pages, static fn($p) => isset($p['technical'])), 'technical', 'id');
                $resolved = PagePaths::legacy($articles, $id, $slug);
                if ($resolved === null && isset($library['legacy'][$slug])
                    && ($id === '' || $library['legacy'][$slug] === $id)) {
                    $resolved = $library['legacy'][$slug];
                }
                $url = explode('?', $urls[$resolved ?? ''] ?? throw new DomainException('Missing.', 404), 2)[0];
                $url .= match ($params['view'] ?? 'wiki') {
                    'technical'=>'/technical', 'wiki'=>'', default=>throw new DomainException('Invalid view.', 400),
                };
            }
            return new Response('', 302, ['Location'=>PagePaths::withLanguage($url, $requested, $searchParams)]);
        }
        $single = preg_match('~^/api/reader/pages/([^/]+)(/export)?$~D', $path, $pagePath);
        if ($whole || $single) {
            $id = $whole ? null : rawurldecode($pagePath[1]);
            if ($export && $id !== null && isset($params['node'], $library['extracts'][$id])) {
                $pages[$id] = $library['extracts'][$id];
            }
            if ($id !== null && !isset($pages[$id])) {
                throw new DomainException('Missing.', 404);
            }
            if (!$export) {
                return new JsonResponse($pages[$id]);
            }
            $schema = $params['schema'] ?? '2';
            if (!in_array($schema, ['2','3'], true)) {
                throw new DomainException('Invalid schema.', 400);
            }
            $package = PagePackage::make($pages, $library['assets'], $requested, $edition, $id, $params['node'] ?? null, (int)$schema);
            return new JsonResponse($package, 200, [
                'Content-Disposition'=>'attachment; filename="omniscenda.json"',
                'Content-Type'=>$whole ? $type : 'application/json',
                'Vary'=>'Accept',
            ]);
        }
        if ($path === "/$lang/wiki") {
            if (isset($params['cursor'])) {
                $searchParams['cursor'] = $params['cursor'];
            }
            return new Response('', 302, ['Location'=>PagePaths::withLanguage($root, $requested, $searchParams)]);
        }
        $other = $lang === 'fr' ? 'en' : 'fr';
        $options = ['alternate'=>PagePaths::withLanguage("/$other/wiki/", $other, $searchParams),
            'contentLanguage'=>$requested];
        $hits = [];
        $page = null;
        if ($path === $root && (isset($params['domain']) || isset($params['status']))) {
            if (isset($params['status'])) {
                $domain = $params['status'] === KnowledgeStatus::TO_COMPLETE
                    ? ['name'=>'Fiches à compléter', 'ids'=>array_keys(KnowledgeStatus::toComplete($pages))]
                    : throw new DomainException('Missing.', 404);
            } else {
                $domain = $library['domains'][$params['domain']] ?? throw new DomainException('Missing.', 404);
            }
            $options['domain'] = ['slug'=>$params['status'] ?? $params['domain'], 'name'=>$domain['name']];
            $options['alternate'] = PagePaths::withLanguage("/$other/wiki/", $other, array_diff_key($params, ['lang'=>true]));
            foreach ($domain['ids'] as $id) {
                [$context, $contextLang] = PageSearch::introContext($pages[$id]);
                $article = $pages[$id]['technical'];
                $hits[] = ['id'=>$id, 'title'=>$pages[$id]['title'], 'lang'=>$pages[$id]['lang'], 'type'=>$article['type'],
                    'type_lang'=>$article['languages']['type']['lang'] ?? $article['lang'], 'context'=>$context, 'context_lang'=>$contextLang];
            }
            $order = new \Collator($lang);
            usort($hits, static fn(array $a, array $b): int => $order->compare($a['title'], $b['title']) ?: strcmp($a['id'], $b['id']));
        } elseif ($path === $root || $path === '/api/reader/search') {
            if (!$api) {
                $options['examples'] = PageSearch::suggestions($pages, $lang);
            }
            try {
                [$hits, $next, $details] = self::search($pages, $query, $params, $edition, $requested);
                $options += $details;
            } catch (\InvalidArgumentException $error) {
                return $api ? new JsonResponse(['error'=>$error->getMessage()], 400)
                    : new Response(WikiHtml::render(null, [], $lang, $params['q'] ?? '', [], $options + [
                        'error'=>MeasureQuery::explanation($error), 'queryError'=>true,
                        'omitReaderAssets'=>getenv('OS_READER_MODE') === 'restricted',
                    ]), 400);
            }
            foreach ($hits as &$hit) {
                $hit['url'] = $urls[$hit['id']] . (($hit['anchor'] ?? '') === '' ? '' : '#' . rawurlencode($hit['anchor']));
                $entry = $pages[$hit['id']];
                $hit['pageOnly'] = !isset($entry['technical']);
                PageSearch::addMeasureSources($hit, $library, $requested);
                if ($api && isset($hit['measurement'])) {
                    [$hit['paths'], $hit['pathsIncomplete']] = PageSearch::entryPaths($pages, $hit['id']);
                }
                $hit['lang'] = $entry['lang'];
                $hit['type_lang'] = $entry['technical']['languages']['type']['lang']
                    ?? $entry['technical']['lang'] ?? $lang;
            }
            unset($hit);
            if ($api) {
                return new JsonResponse(['lang'=>$lang, 'edition'=>$edition, 'hits'=>$hits, 'next'=>$next] + $details);
            }
            if ($next !== null) {
                $options['next'] = PagePaths::withLanguage($root, $requested, $searchParams + ['cursor'=>$next]);
            }
            foreach ($hits as $hit) {
                $options['searchParents'][$hit['id']] = array_values(array_filter(
                    $pages[$hit['id']]['parents'] ?? [],
                    static fn(array $parent): bool => isset($urls[$parent['id']])));
            }
            foreach ($query === '' ? $library['domains'] ?? [] : [] as $slug => $domain) {
                $options['domains'][] = ['slug'=>$slug, 'name'=>$domain['name'], 'count'=>count($domain['ids']),
                    'url'=>PagePaths::withLanguage($root, $requested, ['domain'=>$slug])];
            }
            // Let the home view choose diverse subjects from the entire authorized edition.
            foreach ($query === '' ? $pages : [] as $key => $entry) {
                if (isset($entry['technical'], $urls[$key])) {
                    $options['home'][] = ['id'=>$key, 'title'=>$entry['title'], 'anchor'=>'',
                        'lang'=>$entry['lang'], 'context_lang'=>$entry['technical']['languages']['type']['lang']
                            ?? $entry['technical']['lang'] ?? $lang,
                        'context'=>$entry['technical']['type'] ?? '', 'reason'=>''];
                }
            }
        } else {
            if ($api || isset($params['cursor'])) {
                throw new DomainException('Missing.', 404);
            }
            $technical = false;
            $mode = null;
            $suffix = '';
            $viewParams = $searchParams + array_intersect_key($params, ['revision'=>true]);
            if ($path === "/$lang/help/reading" && !isset($pages['reading-guide']['technical'])) {
                $id = 'reading-guide';
            } elseif (preg_match('~^/(?:fr|en)/wiki/([^/]+)(/technical|/markdown(?:/raw)?)?$~D', $path, $m)) {
                $slug = rawurldecode($m[1]);
                $suffix = $m[2] ?? '';
                $technical = $suffix === '/technical';
                $mode = match ($suffix) {
                    '/markdown'=>'formatted', '/markdown/raw'=>'raw', default=>null,
                };
                $id = $paths['bySlug'][$slug] ?? $paths['aliases'][$slug] ?? '';
                if (isset($paths['aliases'][$slug], $urls[$id])) {
                    $canonical = explode('?', $urls[$id], 2)[0] . $suffix;
                    return new Response('', 302, ['Location'=>PagePaths::withLanguage($canonical, $requested, $viewParams)]);
                }
            } else {
                throw new DomainException('Missing.', 404);
            }
            $page = $pages[$id] ?? throw new DomainException('Missing.', 404);
            if (str_starts_with((string)$id, 'group-') && ($page['body'][0]['key'] ?? '') === 'meanings') {
                $options['chooser'] = true;
                foreach ($page['body'][0]['items'] as &$choice) {
                    $target = $pages[$choice['target'] ?? ''] ?? null;
                    if ($target) {
                        $choice['type'] = $choice['context'] ?? '';
                        $choice['type_lang'] = $choice['context_lang'] ?? $target['technical']['languages']['type']['lang']
                            ?? $target['technical']['lang'] ?? $lang;
                        [$choice['context'], $choice['context_lang']] = PageSearch::introContext($target);
                    }
                }
                unset($choice);
            }
            if ($technical && !isset($page['technical'])) {
                throw new DomainException('Missing.', 404);
            }
            $markdown = WikiMarkdown::view($library, (string)$id, $requested, $mode, $viewParams);
            if ($mode !== null && $markdown === null) {
                throw new DomainException('Missing.', 404);
            }
            $options['markdown'] = $markdown;
            $view = explode('?', $urls[$id], 2)[0] . ($technical || $mode !== null ? '' : '/technical');
            $options['view'] = PagePaths::withLanguage($view, $requested, $searchParams);
            $options['technical'] = $technical;
            if (isset($page['technical'])) {
                $options['history'] = PagePaths::withLanguage("/$lang/history/" . rawurlencode((string)$id), $requested);
            }
            $sourceRoute = "/$lang/sources/";
            $page['sources'] = self::linkSources($page['sources'], $library['sourceKeys'], $sourceRoute, $requested);
            if ($technical) {
                $options['toComplete'] = KnowledgeStatus::toComplete([$id=>$page])[$id] ?? null;
                $article = $page['technical'];
                // Technical citations have local IDs independent of the composed body.
                $qualifier = rawurlencode($article['id']) . ':' . $article['revision'] . ':';
                $page['technical']['sources'] = self::linkSources(
                    $article['sources'], $library['sourceKeys'], $sourceRoute, $requested, $qualifier
                );
            }
            $options['alternate'] = null;
            if ($id === 'reading-guide') {
                $options['alternate'] = "/$other/help/reading";
            } elseif (!empty($options['chooser'])) {
                $members = $paths['groups'][$id]['members'];
                sort($members, SORT_STRING);
                $translated = self::library($home, $other, false);
                foreach ($translated['registry']['groups'] as $groupId => $group) {
                    $candidates = $group['members'];
                    sort($candidates, SORT_STRING);
                    if ($members === $candidates && isset($translated['urls'][$groupId])) {
                        $options['alternate'] = $translated['urls'][$groupId];
                        break;
                    }
                }
            } else {
                [$address, $described] = $library['near']['translations'][$id] ?? [null, false];
                if ($address !== null && (!$technical || $described)) {
                    $alternate = $address . $suffix;
                    $options['alternate'] = PagePaths::withLanguage($alternate, $other, $viewParams);
                }
            }
            $download = $mode === null && $edition === $library['near']['edition'] ? $library['near']['exports'][$id] ?? null : null;
            if ($download !== null) {
                $endpoint = '/api/reader/pages/' . rawurlencode((string)$id) . "/export?lang=$requested&edition=$edition";
                if ($download['whole']) {
                    $options['export'] = $endpoint;
                }
                foreach ($download['nodes'] as $node) {
                    $options['extracts'][$node] = $endpoint . '&node=' . rawurlencode($node);
                }
            }
        }
        return new Response(WikiHtml::render($page, $urls, $lang, $query, $hits, $options));
    }

    private static function linkSources(array $sources, array $keys, string $route, string $language,
        string $qualifier = ''): array
    {
        foreach ($sources as &$source) {
            $id = $qualifier === '' ? $source['id'] : $qualifier . rawurlencode($source['id']);
            if (isset($keys[$id])) {
                $source['internal'] = PagePaths::withLanguage($route . $keys[$id], $language);
            }
        }
        unset($source);
        return $sources;
    }

    private static function search(array $pages, string $q, array $params, string $edition, string $lang): array
    {
        $limit = $params['limit'] ?? '20';
        if (!preg_match('/^(?:[1-9]|[1-4][0-9]|50)$/D', $limit)) {
            throw new DomainException('Invalid limit.', 400);
        }
        $cursor = $params['cursor'] ?? null;
        $offset = 0;
        $result = PageSearch::lookup($pages, $q, substr($lang, 0, 2));
        $hits = $result['hits'];
        unset($result['hits']);
        $bindingQuery = $q;
        if (isset($result['comparison'])) {
            $filter = $result['comparison'];
            unset($filter['comparable']);
            $bindingQuery = "\0measure\0" . json_encode($filter, JSON_THROW_ON_ERROR);
        }
        $binding = hash('sha256', $bindingQuery . "\0" . $lang . "\0" . $limit);
        if ($cursor !== null) {
            if (!preg_match('/^([a-f0-9]{64})-([a-f0-9]{64})-([1-9][0-9]{0,8})$/D', $cursor, $parts)
                || !hash_equals($parts[2], $binding)) {
                throw new DomainException('Invalid cursor.', 400);
            }
            if ($parts[1] !== $edition) {
                throw new DomainException('Edition changed.', 409);
            }
            $offset = (int)$parts[3];
        }
        $next = $offset + (int)$limit;
        return [array_slice($hits, $offset, (int)$limit), count($hits) > $next ? "$edition-$binding-$next" : null, $result];
    }
}

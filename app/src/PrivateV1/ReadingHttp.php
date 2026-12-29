<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DomainException;
use Symfony\Component\HttpFoundation\{JsonResponse,Response};

/** Reads only. Resolve history under the same lock as the currently visible paths. */
final class ReadingHttp
{
    public const ROUTE = '~^/(?:api/reader|fr|en)/(history|sources|notices)/([a-zA-Z0-9-]{1,128})$~D';

    public static function serve(string $home, string $lang, array $route, array $params): Response
    {
        $api = str_starts_with($route[0], '/api/');
        [, $kind, $id] = $route;
        $keys = match ($kind) {
            'history'=>['from','to'],
            'notices'=>['edition','revision','node','schema'],
            default=>[],
        };
        $keys[] = 'lang';
        if (array_diff(array_keys($params), $keys) || (!$api && $kind === 'notices')) {
            throw new DomainException('Invalid route.', 400);
        }
        foreach (['from','to','revision'] as $name) {
            if (isset($params[$name]) && !preg_match('/^[1-9][0-9]{0,15}$/D', $params[$name])) {
                throw new DomainException('Invalid revision.', 400);
            }
        }
        new Service($home);
        $requested = strtolower($params['lang'] ?? $lang);
        if ($kind === 'notices') {
            if (!preg_match('/^[a-f0-9]{64}$/D', $params['edition'] ?? '')) {
                throw new DomainException('Invalid edition.', 400);
            }
            $schema = $params['schema'] ?? '2';
            if (!in_array($schema, ['2','3'], true)) {
                throw new DomainException('Invalid schema.', 400);
            }
            $lib = PageHttp::library($home, $requested, true);
            if (isset($params['node'], $lib['extracts'][$id])) {
                $lib['pages'][$id] = $lib['extracts'][$id];
            }
            $page = $lib['pages'][$id] ?? null;
            $suffix = '';
            if ($page && isset($params['node'])) {
                try {
                    PagePackage::make($lib['pages'], $lib['assets'], $requested, $lib['edition'], $id, $params['node'], (int)$schema);
                    $suffix = '&node=' . rawurlencode($params['node']);
                } catch (DomainException $error) {
                    if ($error->getCode() !== 404) {
                        throw $error;
                    }
                    $page = null;
                }
            }
            if (!$page) {
                // All unavailable IDs give the same response, including IDs that never existed.
                return new JsonResponse(['status'=>'unavailable','advice'=>'stop-use-and-review']);
            }
            $status = isset($params['revision']) && (int)$params['revision'] !== $page['revision']
                ? 'revision-changed' : ($params['edition'] === $lib['edition'] ? 'current' : 'edition-changed');
            return new JsonResponse(['status'=>$status, 'revision'=>$page['revision'], 'edition'=>$lib['edition'],
                'advice'=>$status === 'current' ? 'verify-local-copy' : 'compare-before-reuse',
                'refresh'=>'/api/reader/pages/' . $id . "/export?lang=$requested&edition=" . $lib['edition'] . $suffix
                    . (isset($params['schema']) ? "&schema=$schema" : '')]);
        }
        try {
            $library = PageHttp::library($home, $requested, false);
            $result = $kind === 'history'
                ? ReadingRecords::history($home, $library, $requested, $id, isset($params['from']) ? (int)$params['from'] : null,
                    isset($params['to']) ? (int)$params['to'] : null,
                    $api ? null : static fn(string $value, array $item): string =>
                        ReadingHtml::factChangeText($value, $item, $lang === 'fr'))
                : ($library->source($id) ?? throw new DomainException('Missing.'));
        } catch (DomainException) {
            throw new DomainException('Unavailable.', 404);
        }
        if ($api) {
            return new JsonResponse($result);
        }
        if ($kind === 'sources') {
            foreach ($result['references'] as &$reference) {
                $key = $reference['id'];
                if (!isset($library['urls'][$key])) {
                    continue;
                }
                $reference['trail'] = SubjectNavigation::row($key)['trails'][$reference['sourceId']] ?? [];
                $reference['passages'] = self::passages($library['pages'][$key]['body'] ?? [], $reference['citationId']);
            }
            unset($reference);
        }
        $alternate = ($lang === 'fr' ? '/en/' : '/fr/') . $kind . '/' . $id;
        unset($params['lang']);
        return new Response(WikiHtml::render(null, $library['urls'], $lang, '', [], [
            'contentLanguage'=>$requested,
            'detail'=>$result, 'kind'=>$kind, 'alternate'=>$alternate . ($params ? '?' . http_build_query($params) : ''),
        ]));
    }

    private static function passages(array $nodes, string $citation, string $section = ''): array
    {
        $found = [];
        foreach ($nodes as $node) {
            $heading = ($node['heading'] ?? '') ?: $section;
            if (in_array($citation, $node['refs'] ?? [], true)) {
                $found[$node['key']] = $heading;
            }
            $found += self::passages($node['children'] ?? [], $citation, $heading);
        }
        return $found;
    }
}

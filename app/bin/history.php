<?php

declare(strict_types=1);

use App\PrivateV1\{PageAdmission, PageHttp, PageLibrary, PagePackage, PageSearch, PublicRead, Citations,
    ReadingHistory, ReadingHttp, ReadingSource, Service, Store};

if (PHP_SAPI !== 'cli') {
    exit(1);
}
umask(0077);
require dirname(__DIR__) . '/vendor/autoload.php';

/** Return only public page data, with root-to-match paths through visible inclusions. */
function searchPages(array $pages, array $input): array
{
    $lang = substr($input['lang'], 0, 2);
    $id = $input['id'] ?? null;
    if ($id === null) {
        $hits = PageSearch::find($pages, $input['q'], $lang);
    } elseif (isset($pages[$id])) {
        $hits = [['id'=>$id, 'title'=>$pages[$id]['title'], 'anchor'=>'', 'context'=>'']];
    } else {
        $hits = [];
    }
    $total = count($hits);
    $hits = array_slice($hits, $input['offset'], $input['limit']);
    foreach ($hits as &$hit) {
        $page = $pages[$hit['id']];
        $hit['url'] = $page['url'] . ($hit['anchor'] === '' ? '' : '#' . rawurlencode($hit['anchor']));
        $hit['pageOnly'] = !isset($page['technical']);
        $hit['revision'] = $page['revision'];
        $hit['lang'] = $page['lang'];
        $hit['parents'] = $page['parents'];
        [$hit['paths'], $hit['pathsIncomplete']] = entryPaths($pages, $hit['id']);
    }
    unset($hit);
    return compact('hits', 'total');
}

function entryPaths(array $pages, string $id): array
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

/** Keep the stored edge direction. The standard technical view already adds inverse edges. */
function graph(array $state, string $lang): array
{
    $view = PageLibrary::build($state, $lang, false);
    $articles = array_values(array_filter(array_column($view['pages'], 'technical')));
    $projected = array_column($articles, null, 'id');
    $visible = array_fill_keys(array_column($articles, 'id'), true);
    $catalog = array_intersect_key(PageAdmission::catalog($state), $visible);
    $candidates = [];
    foreach ($catalog as $row) {
        $candidate = Citations::project($row, false);
        if ($candidate !== null) {
            $candidates[] = $candidate;
        }
    }
    $edges = [];
    foreach (PublicRead::project($candidates) as $article) {
        $rawEdges = [];
        foreach ($catalog[$article['id']]['relations'] as $row) {
            if (is_array($row) && is_string($row['kind'] ?? null) && is_string($row['target'] ?? null)) {
                $rawEdges[$row['kind']][$row['target']][] = $row;
            }
        }
        $sources = array_column($article['sources'], 'id');
        $visibleRelations = [];
        foreach ($projected[$article['id']]['relations'] as $relation) {
            $visibleRelations[$relation['kind']][$relation['target']] = true;
        }
        foreach ($article['relations'] as $edge) {
            $kind = strtolower(str_replace([' ', '-'], '_', trim($edge['kind'])));
            if (!isset($visibleRelations[$kind][$edge['target']])) {
                continue;
            }
            $matches = $rawEdges[$edge['kind']][$edge['target']];
            $refs = (count($matches) === 1) ? ($matches[0]['refs'] ?? []) : [];
            $refs = array_values(array_intersect($refs, $sources));
            $edges[] = ['source'=>$article['id'], 'target'=>$edge['target'], 'kind'=>$kind,
                'label'=>$view['pages'][$edge['target']]['title'], 'revision'=>$article['revision'],
                'refs'=>$refs, 'evidenceCoverage'=>$refs === [] ? 'unavailable' : 'cited'];
        }
    }
    return ['edition'=>$view['edition'], 'articles'=>$articles, 'edges'=>$edges];
}

function timeline(array $state, string $lang): array
{
    $view = PageLibrary::build($state, $lang, false);
    $days = [];
    foreach ($view['pages'] as $id=>$page) {
        if (!isset($page['technical'])) {
            continue;
        }
        try {
            $history = ReadingHistory::read($state, $lang, (string)$id);
        } catch (DomainException) {
            continue;
        }
        foreach ($history['dates'] as $revision=>$at) {
            $day = substr($at, 0, 10);
            if (preg_match('/^\d{4}-\d{2}-\d{2}$/D', $day)) {
                $days[$day][] = ['id'=>(string)$id, 'revision'=>(int)$revision, 'title'=>$page['title']];
            }
        }
    }
    return ['edition'=>$view['edition'], 'days'=>(object)$days];
}

function citationKey(string $id): string
{
    return preg_match('/\A[A-Za-z0-9_.:-]{1,128}\z/', $id) ? $id : 'citation-' . hash('sha256', $id);
}

function sourceRecord(array $state, string $lang, array $input): array
{
    $index = ReadingSource::index($state, $lang);
    if ($input['op'] === 'source') {
        $source = $index[$input['id']] ?? throw new DomainException('Source unavailable.', 404);
        foreach ($source['references'] as &$reference) {
            $reference['readerCitationId'] = citationKey($reference['citationId']);
        }
        unset($reference);
        return $source;
    }
    foreach ($index as $source) {
        foreach ($source['references'] as $ref) {
            if ($ref['citationId'] === $input['id'] || citationKey($ref['citationId']) === $input['id']) {
                return ['id'=>citationKey($ref['citationId']), 'article'=>$ref['id'], 'revision'=>$ref['revision'],
                    'source'=>array_diff_key($source, ['references'=>true]), 'locator'=>$ref['locator'],
                    'attribution'=>$ref['attribution'], 'quotation'=>null,
                    'quotationReason'=>'No quotation in the public citation projection.'];
            }
        }
    }
    throw new DomainException('Citation unavailable.', 404);
}

function exportPackages(array $library, string $lang, array $input): array
{
    $packages = [];
    foreach ($input['targets'] as $id) {
        $pages = $library['pages'];
        if ($id !== null && isset($input['node'], $library['extracts'][$id])) {
            $pages[$id] = $library['extracts'][$id];
        }
        $packages[] = PagePackage::make($pages, $library['assets'], $lang, $library['edition'],
            $id, $input['node'] ?? null, $input['schema']);
    }
    return ['edition'=>$library['edition'], 'packages'=>$packages];
}

function exportNotices(string $home, string $lang, array $input): array
{
    $library = PageHttp::library($home, $lang, true);
    $notices = [];
    foreach ($input['members'] as $member) {
        $id = $member['id'];
        $params = $member['parameters'];
        try {
            $current = exportPackages($library, $lang, [
                'targets'=>[$id], 'schema'=>$input['schema'], 'node'=>$params['node'] ?? null,
            ])['packages'][0];
        } catch (DomainException $error) {
            if ($error->getCode() !== 404) {
                throw $error;
            }
            $notices[] = ['status'=>'unavailable', 'advice'=>'stop-use-and-review'];
            continue;
        }
        $unchanged = $current['manifest']['sha256'] === $member['sha256'];
        if ($id === null) {
            $notices[] = ['status'=>$unchanged ? 'current' : 'edition-changed',
                'advice'=>$unchanged ? 'verify-local-copy' : 'compare-before-reuse', 'edition'=>$library['edition']];
            continue;
        }

        $path = '/api/reader/notices/' . $id;
        $response = ReadingHttp::serve($home, substr($lang, 0, 2), [$path, 'notices', $id], $params + ['lang'=>$lang]);
        $notice = json_decode($response->getContent(), true, 32, JSON_THROW_ON_ERROR);
        if (isset($notice['edition']) && $notice['edition'] !== $library['edition']) {
            throw new DomainException('Edition changed.', 409);
        }
        if ($notice['status'] === 'current' && !$unchanged) {
            $notice['status'] = 'selection-changed';
            $notice['advice'] = 'compare-before-reuse';
        }
        $notices[] = $notice;
    }
    return compact('notices');
}

try {
    $request = json_decode(stream_get_contents(STDIN), true, 32, JSON_THROW_ON_ERROR);
    $home = getenv('OS_PRIVATE_HOME');
    $lang = $request['lang'];
    $operation = $request['op'];
    if (!$home || !preg_match('/\A(?:fr|en)(?:-(?:[a-z]{2}|[0-9]{3}))?\z/', $lang)) {
        throw new DomainException('Invalid reading request.', 400);
    }
    new Service($home);
    $result = match ($operation) {
        'search', 'catalogue' => (static function () use ($home, $lang, $request, $operation): array {
            $view = PageHttp::library($home, $lang, false);
            return ['edition'=>$view['edition']] + ($operation === 'search'
                ? searchPages($view['pages'], $request)
                : ['articles'=>array_values(array_map(
                    static fn(array $page): array => $page['technical'] + ['url'=>$page['url']],
                    array_filter($view['pages'], static fn(array $page): bool => isset($page['technical']))))]);
        })(),
        'export' => exportPackages(PageHttp::library($home, $lang, true), $lang, $request),
        'notices' => exportNotices($home, $lang, $request),
        'history', 'source', 'citation', 'graph', 'timeline' => (new Store($home . '/data'))->transaction(
            static function (array $state) use ($home, $lang, $request, $operation): array {
                $state = App\PrivateV1\Application::merge($state, App\PrivateV1\Application::catalogue($home));
                if ($operation === 'timeline') {
                    return timeline($state, $lang);
                }
                if ($operation === 'graph') {
                    return graph($state, $lang);
                }
                if ($operation !== 'history') {
                    return sourceRecord($state, $lang, $request);
                }
                $id = $request['id'];
                $history = ReadingHistory::read($state, $lang, $id, $request['from'] ?? null, $request['to'] ?? null);
                if (($request['toHead'] ?? false) && $history['to'] !== $history['current']) {
                    $history = ReadingHistory::read($state, $lang, $id, $history['to'], $history['current']);
                }
                return $history;
            }),
        default => throw new DomainException('Invalid reading request.', 400),
    };
    echo json_encode(['result'=>$result], JSON_THROW_ON_ERROR | JSON_PRESERVE_ZERO_FRACTION);
} catch (DomainException $error) {
    $status = in_array($error->getCode(), [400, 404, 409], true) ? $error->getCode() : 404;
    echo json_encode(['status'=>$status], JSON_THROW_ON_ERROR);
} catch (Throwable) {
    echo '{"status":503}';
}

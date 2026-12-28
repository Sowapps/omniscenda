<?php

declare(strict_types=1);

use App\PrivateV1\{PageHttp, PagePackage, PageSearch, PageShelf, ReadingHttp, ReadingRecords, Service};

if (PHP_SAPI !== 'cli') {
    exit(1);
}
umask(0077);
require dirname(__DIR__) . '/vendor/autoload.php';

/** Return only public page data, with root-to-match paths through visible inclusions. */
function searchPages(PageShelf $view, array $input): array
{
    $pages = $view['pages'];
    $lang = substr($input['lang'], 0, 2);
    $id = $input['id'] ?? null;
    if ($id === null) {
        try {
            $result = PageSearch::lookup($pages, $input['q'], $lang);
        } catch (InvalidArgumentException $error) {
            throw new DomainException($error->getMessage(), 400);
        }
        $hits = $result['hits'];
        unset($result['hits']);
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
        PageSearch::addMeasureSources($hit, $view, $input['lang']);
        [$hit['paths'], $hit['pathsIncomplete']] = PageSearch::entryPaths($pages, $hit['id']);
    }
    unset($hit);
    return compact('hits', 'total') + ($result ?? []);
}

/** Keep the stored edge direction. The standard technical view already adds inverse edges. */
function graph(PageShelf $view): array
{
    $articles = array_filter($view['pages']->light(), static fn(array $row): bool => $row['technical']);
    $edges = [];
    foreach ($view->section('edges') as $source => $rows) {
        foreach ($rows as [$target, $kind, $refs]) {
            if (isset($articles[$source], $articles[$target])) {
                $edges[] = ['source'=>(string)$source, 'target'=>$target, 'kind'=>$kind,
                    'label'=>$articles[$target]['title'], 'revision'=>$articles[$source]['revision'],
                    'refs'=>$refs, 'evidenceCoverage'=>$refs === [] ? 'unavailable' : 'cited'];
            }
        }
    }
    $names = array_flip(['id', 'title', 'type', 'revision']);
    return ['edition'=>$view['edition'], 'articles'=>array_values(array_map(static fn(array $row): array => array_intersect_key($row, $names), $articles)), 'edges'=>$edges];
}

function timeline(PageShelf $view): array
{
    $days = [];
    $lights = $view['pages']->light();
    foreach (array_intersect_key($view->section('dates'), $lights) as $id => $dates) {
        foreach ($dates as $revision=>$at) {
            $day = substr($at, 0, 10);
            if (preg_match('/^\d{4}-\d{2}-\d{2}$/D', $day)) {
                $days[$day][] = ['id'=>(string)$id, 'revision'=>(int)$revision, 'title'=>$lights[$id]['title']];
            }
        }
    }
    return ['edition'=>$view['edition'], 'days'=>(object)$days];
}

function citationKey(string $id): string
{
    return preg_match('/\A[A-Za-z0-9_.:-]{1,128}\z/', $id) ? $id : 'citation-' . hash('sha256', $id);
}

function sourceRecord(PageShelf $view, array $input): array
{
    if ($input['op'] === 'source') {
        $source = $view->source($input['id']) ?? throw new DomainException('Source unavailable.', 404);
        foreach ($source['references'] as &$reference) {
            $reference['readerCitationId'] = citationKey($reference['citationId']);
        }
        unset($reference);
        return $source;
    }
    $id = $input['id'];
    $citation = $view->sourceKey($id) !== null ? $id : null;
    if ($citation === null && str_starts_with($id, 'citation-')) {
        // Only a citation too long for an address has such a name. Its subject is looked for.
        foreach ($view->keys('about') as $subject) {
            $citation ??= array_find_key($view->about($subject)['keys'] ?? [], static fn(string $key, int|string $named): bool => citationKey((string)$named) === $id);
        }
    }
    if ($citation !== null) {
        $source = $view->source($view->sourceKey($citation)) ?? throw new DomainException('Citation unavailable.', 404);
        foreach ($source['references'] as $ref) {
            if ($ref['citationId'] === $citation) {
                // The citation ID binds the subject revision. The backlink describes the resolved page.
                $revision = (int) explode(':', $ref['citationId'], 3)[1];
                return ['id'=>citationKey($ref['citationId']), 'article'=>$ref['id'], 'revision'=>$revision,
                    'source'=>array_diff_key($source, ['references'=>true]), 'locator'=>$ref['locator'],
                    'attribution'=>$ref['attribution'], 'quotation'=>null,
                    'quotationReason'=>'No quotation in the public citation projection.'];
            }
        }
    }
    throw new DomainException('Citation unavailable.', 404);
}

function exportPackages(PageShelf $library, string $lang, array $input): array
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

/** The digest of a whole export, made again without holding it. */
function wholeDigest(PageShelf $library, string $lang, int $schema): string
{
    foreach (PagePackage::pieces($library['pages'], $library['assets'], $lang, $library['edition'], $schema, JSON_PRESERVE_ZERO_FRACTION) as $piece) {
        $last = $piece;
    }
    return json_decode('{' . substr($last, strlen('],')), true, 64, JSON_THROW_ON_ERROR)['manifest']['sha256'];
}

function exportNotices(string $home, string $lang, array $input): array
{
    $library = PageHttp::library($home, $lang, true);
    $notices = [];
    foreach ($input['members'] as $member) {
        $id = $member['id'];
        $params = $member['parameters'];
        if ($id === null) {
            $unchanged = wholeDigest($library, $lang, $input['schema']) === $member['sha256'];
            $notices[] = ['status'=>$unchanged ? 'current' : 'edition-changed',
                'advice'=>$unchanged ? 'verify-local-copy' : 'compare-before-reuse', 'edition'=>$library['edition']];
            continue;
        }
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
    $home = App\PrivateV1\StoragePath::instance(getenv('OS_PRIVATE_HOME'));
    $lang = $request['lang'];
    $operation = $request['op'];
    if (!preg_match('/\A(?:fr|en)(?:-(?:[a-z]{2}|[0-9]{3}))?\z/', $lang)) {
        throw new DomainException('Invalid reading request.', 400);
    }
    new Service($home);
    if ($operation === 'export' && $request['targets'] === [null]) {
        // One line for the head, one for each page and one for the rest. The caller holds one at a time.
        $library = PageHttp::library($home, $lang, true);
        foreach (PagePackage::pieces($library['pages'], $library['assets'], $lang, $library['edition'], $request['schema'], JSON_PRESERVE_ZERO_FRACTION) as $piece) {
            echo $piece, "\n";
        }
        exit;
    }
    $result = match ($operation) {
        'edition' => ['edition'=>PageHttp::library($home, $lang, false)['edition']],
        'article' => (static function () use ($home, $lang, $request): array {
            $view = PageHttp::library($home, $lang, false);
            $page = $view['pages'][$request['id']] ?? null;
            return ['edition'=>$view['edition'], 'article'=>isset($page['technical']) ? $page['technical'] + ['url'=>$page['url']] : null];
        })(),
        'search' => (static function () use ($home, $lang, $request): array {
            $view = PageHttp::library($home, $lang, false);
            return ['edition'=>$view['edition']] + searchPages($view, $request);
        })(),
        'export' => exportPackages(PageHttp::library($home, $lang, true), $lang, $request),
        'notices' => exportNotices($home, $lang, $request),
        'timeline' => timeline(PageHttp::library($home, $lang, false)),
        'graph' => graph(PageHttp::library($home, $lang, false)),
        'source', 'citation' => sourceRecord(PageHttp::library($home, $lang, false), $request),
        'history' => ReadingRecords::history($home, PageHttp::library($home, $lang, false), $lang, $request['id'],
            $request['from'] ?? null, $request['to'] ?? null, null, $request['toHead'] ?? false),
        default => throw new DomainException('Invalid reading request.', 400),
    };
    echo json_encode(['result'=>$result], JSON_THROW_ON_ERROR | JSON_PRESERVE_ZERO_FRACTION);
} catch (DomainException $error) {
    $status = in_array($error->getCode(), [400, 404, 409], true) ? $error->getCode() : 404;
    echo json_encode(['status'=>$status], JSON_THROW_ON_ERROR);
} catch (Throwable) {
    echo '{"status":503}';
}

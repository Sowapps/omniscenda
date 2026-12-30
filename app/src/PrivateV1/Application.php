<?php

declare(strict_types=1);

namespace App\PrivateV1;

use Symfony\Component\HttpFoundation\{Cookie, JsonResponse, Request, Response};

final class Application
{
    /** Set by the trusted image builder in each sealed release. */
    private const BUILD_REVISION = null;
    private const COOKIE = 'os_session';
    /** Bytes above which a whole export passes through the disk. */
    private const LARGE = 4 * 1024 * 1024;
    private const INSPECTION_PREFIX = 'inspection-';
    private const INSPECTION_SCREEN = '/office/inspection';
    private const INSPECTION_LOGIN = '/v1/session/inspection';

    /** The current editorial decisions of the instance, as JSON. Empty without an application store. */
    public static function decisions(string $home): string
    {
        $home = StoragePath::instance($home);
        if (!is_file(StoragePath::check($home . '/application.sqlite'))) {
            return '';
        }
        $app = dirname(__DIR__, 2);
        $process = proc_open(['python3','-IB', $app . '/bin/v1_public.py', $home],
            [['file','/dev/null','r'],['pipe','w'],['file','/dev/null','a']], $pipes, $app,
            ['PATH'=>getenv('PATH') ?: '/usr/bin:/bin']);
        if (!is_resource($process)) {
            throw new \RuntimeException('Cannot load editorial decisions.');
        }
        $bytes = stream_get_contents($pipes[1]);
        fclose($pipes[1]);
        if (proc_close($process) !== 0 || $bytes === false || $bytes === '') {
            throw new \RuntimeException('Cannot load editorial decisions.');
        }
        return $bytes;
    }

    public static function merge(array $state, array $applied): array
    {
        $state = BundledKnowledge::includeIn($state, $applied);
        $state = ArticleOverlay::merge($state, $applied);
        foreach ($applied['reservedPaths'] ?? [] as $lang=>$registry) {
            foreach ($registry as $field=>$entries) {
                $state['pageRegistry'][$lang][$field] = ($state['pageRegistry'][$lang][$field] ?? []) + $entries;
            }
        }
        foreach (['catalog','catalogVersions'] as $name) {
            if (array_intersect_key($state[$name] ?? [], $applied[$name] ?? [])) {
                throw new \RuntimeException('Ambiguous article identity.');
            }
            $state[$name] = ($state[$name] ?? []) + ($applied[$name] ?? []);
        }
        $state['history'] = array_merge($state['history'] ?? [], $applied['history'] ?? []);
        return $state;
    }

    public static function screen(string $path): ?Response
    {
        $root = dirname(__DIR__, 2);
        $views = json_decode(file_get_contents("$root/config/views.json"), true, 16, JSON_THROW_ON_ERROR);
        if ($path === '/office/views.json') {
            return new JsonResponse(['views'=>$views, 'operations'=>self::operations(), 'public'=>self::readable()]);
        }
        $asset = $path === self::INSPECTION_SCREEN ? 'index.html' : null;
        if (preg_match('~^/office/(office\.css|office\.js|[a-z]+\.js)$~D', $path, $match)
            && in_array($match[1], array_merge(['office.css','office.js'],
                array_map(fn($v)=>$v['group'].'.js', $views)), true)) {
            $asset = $match[1];
        } else {
            foreach ($views as $view) {
                $pattern = preg_replace('/\{\w+\}/', '[a-zA-Z0-9_.:-]{1,128}', $view['path']);
                if (preg_match("~^$pattern$~D", $path)) {
                    $asset = 'index.html';
                    break;
                }
            }
        }
        if (!$asset || !is_file("$root/public/office/$asset")) {
            return null;
        }
        $type = match (pathinfo($asset, PATHINFO_EXTENSION)) {
            'css'=>'text/css', 'js'=>'text/javascript', 'html'=>'text/html',
        };
        return new Response(file_get_contents("$root/public/office/$asset"), 200, ['Content-Type'=>"$type; charset=utf-8"]);
    }

    public static function describe(array $paths): array
    {
        $json = ['application/json'=>['schema'=>['type'=>'object']]];
        foreach (self::operations() as $id=>$row) {
            if ($id === 'O21' || !$row['route']) {
                continue;
            }
            [$method, $path] = explode(' ', $row['route']);
            $actor = $row['access'] === 'actor';
            $protected = $actor || !self::readable();
            $action = ['operationId'=>$row['command'], 'summary'=>$row['input'], 'x-operation'=>$id,
                'security'=>$protected ? [['bearer'=>[]],['personalSession'=>[]]] : [],
                'responses'=>['200'=>['description'=>$row['output'], 'content'=>$json],
                    '400'=>['description'=>'Invalid input'], '401'=>['description'=>'Sign in required'],
                    '403'=>['description'=>'Operation outside grant'], '404'=>['description'=>'Unavailable'],
                    '409'=>['description'=>'Conflicting request or revision'], '503'=>['description'=>'Unavailable service']]];
            preg_match_all('/\{(\w+)\}/', $path, $matches);
            foreach ($matches[1] as $name) {
                $action['parameters'][] = ['name'=>$name,'in'=>'path','required'=>true,'schema'=>['type'=>'string']];
            }
            if ($method === 'POST') {
                $action['requestBody'] = ['required'=>true,'content'=>$json,'description'=>$row['input']];
                if ($actor) {
                    $action['parameters'][] = ['name'=>'Idempotency-Key','in'=>'header','required'=>true,
                        'schema'=>['type'=>'string','pattern'=>'^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,127}$']];
                }
            } else {
                $action['parameters'][] = ['name'=>'filters','in'=>'query','style'=>'form','explode'=>true,
                    'description'=>$row['input'],'schema'=>['type'=>'object','additionalProperties'=>['type'=>'string']]];
            }
            $paths[$path][strtolower($method)] = $action;
        }
        $sessionError = ['application/json'=>['schema'=>[
            'type'=>'object', 'properties'=>['error'=>['type'=>'string']], 'required'=>['error'],
        ]]];
        foreach (['/v1/session', self::INSPECTION_LOGIN, '/v1/session/logout'] as $url) {
            $inspection = $url === self::INSPECTION_LOGIN;
            $login = $url !== '/v1/session/logout';
            $origin = 'Must match the configured HTTPS or loopback origin.';
            if (!$login) {
                $origin .= ' Required when a session cookie is sent. Optional for bearer authentication without a session cookie.';
            }
            $errors = [
                400=>'Invalid JSON object, content type or query parameters.',
                401=>'Missing, invalid or expired authentication.',
                403=>match (true) {
                    $inspection => 'Transport or origin check failed, a session cookie is present, or supervisor authority is missing.',
                    $login => 'Transport or origin check failed, or a personal bearer credential is required.',
                    default => 'Transport or origin check failed, or an inspection cookie and a bearer credential were combined.',
                },
                413=>'Request body exceeds 256 KiB.',
                503=>'Local installation or service unavailable.',
            ];
            $paths[$url]['post'] = [
                'summary'=>match (true) {
                    $inspection => 'Start read-only supervisor inspection session',
                    $login => 'Start personal session',
                    default => 'End browser session',
                },
                'security'=>$login ? [['bearer'=>[]]] : [['personalSession'=>[]],['bearer'=>[]]],
                'parameters'=>[[
                    'name'=>'Origin', 'in'=>'header', 'required'=>$login,
                    'description'=>$origin, 'schema'=>['type'=>'string'],
                ]],
                'requestBody'=>[
                    'required'=>false, 'content'=>$json,
                    'description'=>'Send Content-Type: application/json or another JSON media type recognized by the framework. '
                        . 'Omit query parameters. An empty body is treated as {}. Use {} or one JSON object with unique member names. '
                        . 'The optional domain field must be an identifier and defaults to general. Other fields are ignored.',
                ],
                'responses'=>['200'=>['description'=>'Actor ID and HttpOnly cookie change','content'=>$json]]
                    + array_map(static fn(string $description): array => [
                        'description'=>$description, 'content'=>$sessionError,
                    ], $errors),
            ];
            if ($inspection) {
                $paths[$url]['post']['description'] = 'Requires an authorized supervisor agent and no session cookie. '
                    . 'The cookie lasts at most 15 minutes. It permits only approved inspection operations within live grants. '
                    . 'Use the cookie without a bearer credential. GET /v1/me returns the effective inspection profile.';
            }
        }
        return OperationSchema::enrich($paths, self::operations());
    }

    public static function operations(): array
    {
        $file = dirname(__DIR__, 2) . '/config/operations.json';
        return json_decode(file_get_contents($file), true, 16, JSON_THROW_ON_ERROR)
            + json_decode(file_get_contents(dirname($file) . '/extensions.json'), true, 16, JSON_THROW_ON_ERROR);
    }

    private static function readable(): bool
    {
        return in_array(getenv('OS_READER_MODE'), [false, 'public'], true);
    }

    public static function submissionsOpen(): bool
    {
        return in_array(getenv('OS_SUBMISSIONS', true), [false, 'open'], true);
    }

    /** Credentials and the exact JSON request travel only on the private input pipe. */
    public static function call(string $home, string $op, string $body, array $metadata, bool $secure = false): Response
    {
        if (strlen($body) > self::bodyLimit($op)) {
            return new JsonResponse(['error'=>'Request too large.'], 413);
        }
        $app = dirname(__DIR__, 2);
        $input = json_encode(compact('home','op','body') + ['public'=>self::readable()] + $metadata,
            JSON_THROW_ON_ERROR);
        $env = ['PATH'=>getenv('PATH') ?: '/usr/bin:/bin', 'OS_PRIVATE_HOME'=>$home,
                'OS_READER_MODE'=>getenv('OS_READER_MODE') ?: 'public',
                'OS_SUBMISSIONS'=>self::submissionsOpen() ? 'open' : 'closed'];
        foreach (['OS_KNOWLEDGE_HOME', 'OS_KNOWLEDGE_ORIGIN', 'OS_PAGE_CACHE'] as $name) {
            $value = getenv($name, true) ?: getenv($name);
            if ($value !== false) {
                $env[$name] = $value;
            }
        }
        $process = proc_open(['python3', '-IB', "$app/bin/v1_api.py"],
            [['pipe','r'], ['pipe','w'], ['file','/dev/null','a']], $pipes, $app, $env);
        if (!is_resource($process)) {
            throw new \RuntimeException('Application unavailable.');
        }
        try {
            $offset = 0;
            while ($offset < strlen($input)) {
                $written = fwrite($pipes[0], substr($input, $offset));
                if (!$written) {
                    break;
                }
                $offset += $written;
            }
            fclose($pipes[0]);
            $status = (int)fgets($pipes[1], 6);
            $file = fopen('php://temp/maxmemory:' . self::LARGE, 'w+b');
            $size = (int)stream_copy_to_stream($pipes[1], $file);
            fclose($pipes[1]);
        } finally {
            $exit = proc_close($process);
        }
        if (!$exit && $status === 200 && $op === 'R05' && $size > self::LARGE) {
            // A whole edition. The program ended well after its last byte, and its answer never enters the memory.
            return WrittenAnswer::from($file, ['Content-Type'=>'application/json']);
        }
        $result = stream_get_contents($file, offset: 0);
        fclose($file);
        if ($exit || !$result || !json_validate($result) || $status < 200 || $status > 599) {
            throw new \RuntimeException('Application unavailable.');
        }
        $response = JsonResponse::fromJsonString($result, $status);
        if ($status === 200 && in_array($op, ['login','inspection-login','logout'], true)) {
            $value = json_decode($result, true, 16, JSON_THROW_ON_ERROR);
            $response->headers->setCookie(Cookie::create(self::COOKIE, $value['session'] ?? null,
                $value['sessionExpires'] ?? 1, '/', null, $secure, true, false, Cookie::SAMESITE_STRICT));
            unset($value['session'], $value['sessionExpires']);
            $response->setData($value);
        } elseif ($status === 401 && str_starts_with($metadata['session'] ?? '', self::INSPECTION_PREFIX)) {
            $response->headers->setCookie(Cookie::create(self::COOKIE, null, 1, '/', null, $secure,
                true, false, Cookie::SAMESITE_STRICT));
        }
        return $response;
    }

    public static function bodyLimit(string $op): int
    {
        return $op === 'R12' ? 64 * 1024 * 1024 : Service::MAX_BYTES;
    }

    public static function route(Request $r, string $path, string $home): Response
    {
        $method = $r->getRealMethod();
        $routes = self::operations() + [
            'login'=>['route'=>'POST /v1/session'], 'inspection-login'=>['route'=>'POST ' . self::INSPECTION_LOGIN],
            'logout'=>['route'=>'POST /v1/session/logout'],
        ];
        foreach ($routes as $op=>$entry) {
            if (!$entry['route']) {
                continue;
            }
            [$verb,$template] = explode(' ', $entry['route']);
            if ($verb !== ($method === 'HEAD' ? 'GET' : $method)) {
                continue;
            }
            $pattern = preg_replace('/\{(\w+)\}/', '(?<$1>[a-zA-Z0-9_.:-]{1,128})', $template);
            if (!preg_match("~^$pattern$~D", $path, $matches)) {
                continue;
            }
            $key = null;
            if ($r->headers->has('authorization')) {
                if (!preg_match('/^Bearer ([!-~]{1,256})$/D', $r->headers->get('authorization'), $auth)) {
                    return new JsonResponse(['error'=>'Invalid credential.'], 401);
                }
                $key = $auth[1];
            }
            $session = $r->cookies->get(self::COOKIE);
            $inspection = str_starts_with($session ?? '', self::INSPECTION_PREFIX) || $op === 'inspection-login';
            $origin = $r->headers->get('origin');
            if ($inspection && $origin !== null && $origin !== $r->getSchemeAndHttpHost()) {
                return new JsonResponse(['error'=>'Invalid request origin.'], 403);
            }
            $token = $r->headers->get('idempotency-key');
            if ($verb === 'POST') {
                if ($r->getContentTypeFormat() !== 'json' || $r->query->count()) {
                    return new JsonResponse(['error'=>'Send a JSON body only.'], 400);
                }
                if (($session || in_array($op, ['login','inspection-login'], true)) && $origin === null) {
                    return new JsonResponse(['error'=>'Origin required.'], 403);
                }
                $body = $r->getContent();
            } else {
                $params = $r->query->all();
                if (array_filter($params, 'is_array') || count($params) !== count(array_filter(
                    explode('&', (string)$r->server->get('QUERY_STRING')), 'strlen'))) {
                    return new JsonResponse(['error'=>'Invalid parameters.'], 400);
                }
                $body = json_encode((object)$params, JSON_THROW_ON_ERROR);
            }
            $bindings = array_filter($matches, 'is_string', ARRAY_FILTER_USE_KEY);
            $expectedInstance = $r->headers->get('x-os-instance');
            $response = self::call($home, $op, $body, compact('key','session','token','expectedInstance') + ['path'=>(object)$bindings],
                $r->isSecure());
            if ($op === 'H08' && $response->getStatusCode() === 200 && self::BUILD_REVISION !== null
                && preg_match('/\A[0-9a-f]{32}\z/', $nonce = (string)$r->headers->get('X-OS-Probe'))) {
                $data = json_decode($response->getContent(), true, 32, JSON_THROW_ON_ERROR);
                $data['runtime'] = ['instance'=>$data['instance'], 'nonce'=>$nonce,
                    'code'=>self::BUILD_REVISION, 'edition'=>basename(InstalledCatalogue::path())];
                $response->setData($data);
                $response->headers->set('Cache-Control', 'private, no-store');
            }
            return $response->prepare($r);
        }
        return new JsonResponse(['error'=>'Unknown operation.'], 404);
    }
}

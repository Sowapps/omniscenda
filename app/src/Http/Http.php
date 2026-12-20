<?php
declare(strict_types=1);

namespace Omniscenda\Service;

use Omniscenda\Knowledge\{Failure, ReadRequest};

final readonly class Http
{
    private const PREFIXES = [
        'knowledge' => 'get_knowledge', 'citations' => 'get_citation', 'proposals' => 'get_proposal_status',
    ];
    private const POSTS = [
        'search' => 'search', 'traverse' => 'traverse', 'proposals' => 'submit_proposal', 'exports' => 'export_package',
    ];
    private const IDENTIFIER = '/\A[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\z/';
    private const URI_BYTES = '/[^\x21-\x7e]|%(?![0-9a-fA-F]{2})/';
    private const JSON = '/\A[ \t]*application\/json[ \t]*(?:;[ \t]*charset[ \t]*=[ \t]*(?:utf-8|"utf-8")[ \t]*)?\z/i';

    public function __construct(private Application $app) {}

    /** The SAPI has already framed the body. Framing values come from the server. */
    public function dispatch(string $method, string $uri, string $body = '', array $framing = []): array
    {
        return $this->respond($method, $this->route($method, $uri, $body, $framing));
    }

    /**
     * The host router supplies the matched operation or null for a routing failure.
     * Retain the HTTP service validation and error precedence before entering the service.
     */
    public function dispatchRouted(?string $operation, string $method, string $uri, string $body, array $framing): array
    {
        return $this->respond($method, $this->route($method, $uri, $body, $framing, true, $operation));
    }

    private function respond(string $method, array $routed): array
    {
        [$result, $override, $allow] = $routed;
        $status = $override ?? match ($result['error']['code'] ?? null) {
            null => 200,
            'invalid_request' => 400,
            'access_denied' => 403,
            'unknown_target' => 404,
            'proposal_conflict' => 409,
            'policy_unknown' => 503,
            default => 500,
        };
        $bytes = $method === 'HEAD' ? '' : $this->app->json->encode($result);
        return ['status' => $status, 'headers' => [
            'Content-Type' => 'application/json', 'Cache-Control' => 'no-store',
            ...($method !== 'HEAD' ? ['Content-Length' => (string) strlen($bytes)] : []),
            ...($allow !== null ? ['Allow' => $allow] : []),
        ], 'body' => $bytes];
    }

    private function route(
        string $method,
        string $uri,
        string $body,
        array $framing,
        bool $requireRoute = false,
        ?string $routedOperation = null,
    ): array {
        $invalid = [Failure::Invalid->response(), null, null];
        $missing = [Failure::Unknown->response(), null, null];
        if (strlen($uri) > 993 || preg_match(self::URI_BYTES, $uri) || str_contains($uri, '#')) {
            return $invalid;
        }
        [$path, $query] = array_pad(explode('?', $uri, 2), 2, null);
        if (strlen(rawurldecode($path)) > 160 || strlen($query ?? '') > 512) {
            return $invalid;
        }
        if (!preg_match('~\A/v1/([^/]+)(?:/([^/]*))?\z~', $path, $match)) {
            return $missing;
        }
        $resource = rawurldecode($match[1]);
        $target = isset($match[2]) ? rawurldecode($match[2]) : null;
        $operation = $target !== null ? (self::PREFIXES[$resource] ?? null) : (self::POSTS[$resource] ?? null);
        $read = in_array($operation, ['get_knowledge', 'get_citation'], true);
        if ($operation === null || (!$read && !$this->app->host->extensions)) {
            return $missing;
        }
        $requiredMethod = $target === null ? 'POST' : 'GET';
        if ($target !== null && preg_match(self::IDENTIFIER, $target) !== 1) {
            return $invalid;
        }
        if ($method !== $requiredMethod) {
            return [Failure::Invalid->response(), 405, $requiredMethod];
        }
        if ($requireRoute && $routedOperation !== $operation) {
            return $missing;
        }
        $type = $framing['content_type'] ?? '';
        $declared = $framing['content_length'] ?? '';
        if (($framing['transfer_encoding'] ?? '') !== '' || strlen($body) > ReadRequest::MAX_BYTES) {
            return $invalid;
        }
        if ($requiredMethod === 'POST') {
            if ($query !== null || !ctype_digit($declared) || (int) $declared !== strlen($body)) {
                return $invalid;
            }
            if (!preg_match(self::JSON, $type)) {
                return [Failure::Invalid->response(), 415, null];
            }
            return [$this->app->request($body, $operation), null, null];
        }
        if ($body !== '' || !in_array($declared, ['', '0'], true)) {
            return $invalid;
        }
        if ($type !== '' && !preg_match(self::JSON, $type)) {
            return [Failure::Invalid->response(), 415, null];
        }
        $request = ['contract' => ReadRequest::CONTRACT, 'operation' => $operation];
        if ($read) {
            $parameters = self::readQuery($query ?? '', $operation === 'get_knowledge');
            if ($parameters === null) {
                return $invalid;
            }
            $request += ['target' => $target] + $parameters;
        } elseif ($query === null) {
            $request['proposal_id'] = $target;
        } else {
            return $invalid;
        }
        return [$this->app->request($this->app->json->encode($request)), null, null];
    }

    private static function readQuery(string $query, bool $knowledge): ?array
    {
        $allowed = $knowledge ? ['snapshot', 'max_depth'] : ['snapshot'];
        if (substr_count($query, '&') >= count($allowed)) {
            return null;
        }
        $fields = [];
        foreach (explode('&', $query) as $item) {
            [$key, $value] = array_pad(explode('=', $item, 2), 2, null);
            $key = urldecode($key);
            if ($value === null || !in_array($key, $allowed, true) || isset($fields[$key])) {
                return null;
            }
            $fields[$key] = urldecode($value);
        }
        if (!preg_match(self::IDENTIFIER, $fields['snapshot'] ?? '') ||
            (isset($fields['max_depth']) && !preg_match('/\A[0-5]\z/', $fields['max_depth']))) {
            return null;
        }
        if (isset($fields['max_depth'])) {
            $fields['max_depth'] = (int) $fields['max_depth'];
        }
        return $fields;
    }
}

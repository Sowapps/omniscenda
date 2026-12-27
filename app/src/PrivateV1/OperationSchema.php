<?php

declare(strict_types=1);

namespace App\PrivateV1;

use LogicException;

final class OperationSchema
{
    private const PATH_PATTERN = '^[a-zA-Z0-9_.:-]{1,128}$';
    private const SENSITIVE = [
        'authorization', 'apikey', 'accesskey', 'authkey', 'authsecret', 'authtoken', 'bearer', 'bearertoken', 'cookie', 'setcookie', 'session',
        'ossession', 'sessionid', 'sessiontoken', 'token', 'accesstoken', 'refreshtoken',
        'password', 'passphrase', 'secret', 'clientsecret', 'clientcredential', 'credential', 'credentials',
        'key', 'keyfile', 'founderkey', 'privatekey', 'fingerprint',
    ];

    /** Enrich the paths already assembled by Application::describe(). */
    public static function enrich(array $paths, array $registry, ?string $file = null): array
    {
        $manifest = json_decode(
            file_get_contents($file ?? dirname(__DIR__, 2) . '/config/parameters.json'),
            true,
            64,
            JSON_THROW_ON_ERROR,
        );
        self::validateCatalogue($manifest, $registry);
        foreach ($manifest['operations'] as $id => $operation) {
            if ($operation['route'] === null) {
                continue;
            }
            [$method, $path] = explode(' ', $operation['route'], 2);
            $verb = strtolower($method);
            if ($id === 'O21') {
                $paths[$path][$verb] = ($paths[$path][$verb] ?? []) + [
                    'operationId' => $operation['command'], 'summary' => 'Describe the local API',
                    'x-operation' => $id, 'security' => [],
                    'responses' => ['200' => ['description' => 'OpenAPI document']],
                ];
            }
            $action = $paths[$path][$verb] ?? [];
            if (($action['x-operation'] ?? null) !== $id || ($action['operationId'] ?? null) !== $operation['command']
                || !array_key_exists('security', $action)) {
                throw new LogicException("Description differs from catalogue for $id.");
            }

            $action['x-contract-version'] = $manifest['version'];
            $parameters = self::parameters($operation);
            if ($method === 'POST') {
                $body = $operation['input'];
                foreach ($operation['path'] ?? [] as $name) {
                    $name = $operation['pathBindings'][$name] ?? $name;
                    unset($body['properties'][$name]);
                    $body['required'] = array_values(array_diff($body['required'], [$name]));
                }
                $action['requestBody'] = [
                    'required' => $body['required'] !== [],
                    'content' => self::content($body),
                ];
                if (isset($operation['example'])) {
                    $action['requestBody']['content']['application/json']['example'] = $operation['example'];
                }
                if ($operation['access'] === 'actor') {
                    $parameters[] = [
                        'name' => 'Idempotency-Key', 'in' => 'header', 'required' => false,
                        'description' => 'Supply this header or the requestId body field. Prefer the header.',
                        'schema' => ['type' => 'string', 'pattern' => '^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,127}$'],
                    ];
                }
            } elseif (isset($operation['input']['description'])) {
                $action['description'] = $operation['input']['description'];
            }
            unset($action['parameters']);
            if ($parameters !== []) {
                $action['parameters'] = $parameters;
            }
            $action['responses']['200']['content'] = self::content($operation['response']);
            $action['responses'] += [
                '400' => ['description' => 'Invalid request'],
                '403' => ['description' => 'Local origin or operation authorization refused'],
                '503' => ['description' => 'Service unavailable'],
            ];
            if ($id !== 'O21') {
                $action['responses']['413'] = ['description' => 'Request exceeds the adapter size limit'];
            }
            foreach ($action['responses'] as $status => &$response) {
                if ((int) $status >= 400) {
                    $response['content'] = self::content([
                        'type' => 'object', 'properties' => ['error' => ['type' => 'string']],
                        'required' => ['error'],
                    ]);
                }
            }
            unset($response);
            $paths[$path][$verb] = $action;
        }
        foreach (['/v1/session', '/v1/session/inspection', '/v1/session/logout'] as $path) {
            if (isset($paths[$path]['post'])) {
                $action = &$paths[$path]['post'];
                $action['x-contract-version'] = $manifest['version'];
                $action['requestBody']['content'] = self::content(['type' => 'object']);
                $action['responses']['200']['content'] = self::content([
                    'type' => 'object', 'properties' => ['id' => ['type' => 'string']], 'required' => ['id'],
                ]);
                $action['responses']['200']['headers']['Set-Cookie'] = [
                    'description' => 'Sets or clears the HttpOnly browser session cookie.',
                    'schema' => ['type' => 'string'],
                ];
                unset($action);
            }
        }
        return $paths;
    }

    /** Compare registrations, bindings and supported top-level fields before advertising schemas. */
    public static function validateCatalogue(array $manifest, array $registry): void
    {
        $operations = $manifest['operations'] ?? null;
        if (($manifest['version'] ?? null) !== '1.0' || !is_array($operations)
            || array_diff_key($operations, $registry) || array_diff_key($registry, $operations)) {
            throw new LogicException('Contract version or operation catalogue differs.');
        }
        $routes = [];
        $commands = [];
        foreach ($operations as $id => $operation) {
            $entry = $registry[$id];
            foreach (['command', 'route', 'access'] as $key) {
                if (!array_key_exists($key, $operation) || !array_key_exists($key, $entry)
                    || $operation[$key] !== $entry[$key]) {
                    throw new LogicException("Registration differs for $id ($key).");
                }
            }
            $route = $operation['route'];
            $routeShape = preg_replace('/\{\w+\}/', '{}', $route ?? '');
            $command = $operation['command'];
            if (isset($commands[$command]) || ($route !== null && isset($routes[$routeShape]))
                || !in_array($operation['access'], ['actor', 'public', 'local'], true)
                || ($route !== null && $operation['access'] === 'local')
                || ($route === null && $operation['access'] === 'public')
                || ($route !== null && !preg_match('~^(GET|POST) /\S+$~D', $route))) {
                throw new LogicException("Invalid or duplicate registration for $id.");
            }
            $commands[$command] = true;
            if ($route !== null) {
                $routes[$routeShape] = true;
            }
            preg_match_all('/\{(\w+)\}/', $route ?? '', $matches);
            $path = $operation['path'] ?? [];
            if ($path !== $matches[1] || count($path) !== count(array_unique($path))) {
                throw new LogicException("Path bindings differ for $id.");
            }
            self::checkObject($id, $operation['input'] ?? [], true);
            self::checkObject($id, $operation['response'] ?? [], false);
            $input = $operation['input'];
            $bindings = $operation['pathBindings'] ?? [];
            if (array_diff_key($bindings, array_flip($path))) {
                throw new LogicException("Unexpected path alias for $id.");
            }
            $bound = array_map(static fn(string $name): string => $bindings[$name] ?? $name, $path);
            if (count($bound) !== count(array_unique($bound)) || array_diff($bound, array_keys($input['properties']))) {
                throw new LogicException("Path field missing for $id.");
            }
            foreach ($bound as $name) {
                $rule = $input['properties'][$name];
                $types = (array) ($rule['type'] ?? []);
                foreach ($rule['anyOf'] ?? [] as $option) {
                    $types = array_merge($types, (array) ($option['type'] ?? []));
                }
                if (!in_array('string', $types, true)) {
                    throw new LogicException("Path field has no string form for $id.");
                }
            }
            if (str_starts_with($route ?? '', 'GET ')) {
                $query = $operation['query'] ?? [];
                self::checkObject($id, $query, true);
                if (array_diff_key($query['properties'], $input['properties'])
                    || array_intersect([...$path, ...$bound], array_keys($query['properties']))
                    || array_diff($input['required'], [...$bound, ...$query['required']])) {
                    throw new LogicException("Query fields differ for $id.");
                }
                foreach ($query['properties'] as $field) {
                    if (!in_array($field['type'] ?? null, ['string', 'integer', 'boolean'], true)) {
                        throw new LogicException("Invalid query type for $id.");
                    }
                }
            } elseif (array_key_exists('query', $operation)) {
                throw new LogicException("Query fields require GET for $id.");
            }
        }
    }

    private static function checkObject(string $id, array $schema, bool $closed): void
    {
        $properties = $schema['properties'] ?? null;
        $required = $schema['required'] ?? null;
        if (($schema['type'] ?? null) !== 'object' || !is_array($properties) || !is_array($required)
            || !array_is_list($required) || array_diff($required, array_keys($properties))
            || count($required) !== count(array_unique($required))
            || ($schema['additionalProperties'] ?? null) !== !$closed) {
            throw new LogicException("Invalid object schema for $id.");
        }
        foreach ($properties as $name => $rule) {
            if (!is_string($name) || !preg_match('/^[a-zA-Z][a-zA-Z0-9_]*$/D', $name) || !is_array($rule)) {
                throw new LogicException("Invalid field declaration for $id.");
            }
            self::checkType($id, $rule);
            $normalized = strtolower(str_replace('_', '', $name));
            if (in_array($normalized, self::SENSITIVE, true)
                // The digest of a key, never the key: a new account, then a person who renews their own.
                && !(in_array($id, ['O03', 'O27'], true) && $closed && $name === 'fingerprint')) {
                throw new LogicException("Sensitive field declaration for $id.");
            }
        }
    }

    private static function checkType(string $id, array $rule): void
    {
        if (isset($rule['type'])) {
            $types = (array) $rule['type'];
            if ($types === [] || array_diff($types, ['string', 'integer', 'number', 'null', 'object', 'array', 'boolean'])) {
                throw new LogicException("Invalid field type for $id.");
            }
        }
        if (isset($rule['anyOf'])) {
            if (!is_array($rule['anyOf']) || !array_is_list($rule['anyOf']) || $rule['anyOf'] === []) {
                throw new LogicException("Invalid field alternatives for $id.");
            }
            foreach ($rule['anyOf'] as $alternative) {
                self::checkType($id, $alternative);
            }
        }
    }

    private static function parameters(array $operation): array
    {
        $parameters = [];
        foreach ($operation['path'] ?? [] as $name) {
            $target = $operation['pathBindings'][$name] ?? $name;
            $input = $operation['input']['properties'][$target];
            $schema = ['type' => 'string', 'pattern' => $input['pattern'] ?? self::PATH_PATTERN];
            foreach ($input['anyOf'] ?? [] as $option) {
                if (($option['type'] ?? null) === 'string') {
                    $schema = $option + $schema;
                    break;
                }
            }
            $parameters[] = ['name' => $name, 'in' => 'path', 'required' => true, 'schema' => $schema];
        }
        foreach ($operation['query']['properties'] ?? [] as $name => $schema) {
            $parameters[] = [
                'name' => $name, 'in' => 'query',
                'required' => in_array($name, $operation['query']['required'], true), 'schema' => $schema,
            ] + (isset($operation['example'][$name]) ? ['example' => $operation['example'][$name]] : []);
        }
        return $parameters;
    }

    private static function content(array $schema): array
    {
        if (array_key_exists('properties', $schema)) {
            $schema['properties'] = (object) array_map(static fn(array $rule): object => (object) $rule,
                $schema['properties']);
        }
        return ['application/json' => ['schema' => $schema]];
    }
}

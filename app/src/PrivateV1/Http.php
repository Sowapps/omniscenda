<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DomainException;
use JsonException;
use Symfony\Component\HttpFoundation\{JsonResponse, Request, Response};
use Throwable;

final class Http
{
    private static function loopback(): string
    {
        return match (getenv('OS_PRIVATE_LOOPBACK')) {
            false, '', '127.0.0.1' => '127.0.0.1',
            '::1' => '::1',
            default => throw new DomainException('Invalid loopback address.'),
        };
    }

    public static function address(): string
    {
        if (!in_array(getenv('OS_PAGE_MODE'), [false, '', 'pages', 'legacy'], true)) {
            throw new DomainException('Invalid page mode. Choose pages or legacy.');
        }
        $port = getenv('OS_PRIVATE_PORT');
        if ($port === false || $port === '') {
            $port = '18090';
        }
        if (!preg_match('/^[1-9][0-9]{3,4}$/D', $port) || (int)$port < 1024 || (int)$port > 65535) {
            throw new DomainException('Invalid local port.');
        }
        return (self::loopback() === '::1' ? '[::1]:' : '127.0.0.1:') . $port;
    }

    private const FILES = [
        '/' => 'index.html',
        '/workspace.js' => 'workspace.js', '/workspace.css' => 'workspace.css',
        '/reader.js' => 'reader.js', '/reader.css' => 'reader.css',
        '/admin.js' => 'admin.js', '/admin.css' => 'admin.css',
        '/admission.js' => 'admission.js',
        '/research.js' => 'research.js', '/research.css' => 'research.css',
    ];

    public static function serve(Request $request, string $home, bool $hosted = false): void
    {
        try {
            $result = self::route($request, StoragePath::instance($home), $hosted);
        } catch (JsonException) {
            $result = new JsonResponse(['error'=>'Invalid JSON request.'], 400);
        } catch (DomainException $error) {
            $result = new JsonResponse(['error'=>$error->getMessage()],
                in_array($error->getCode(), [401,403], true) ? $error->getCode() : 409);
        } catch (Throwable) {
            $result = new JsonResponse(['error'=>'Service unavailable. Check the local installation.'], 503);
        }
        $pageError = $result->getStatusCode() === 404 && $result->headers->has('Content-Language');
        $forms = $pageError || preg_match('~^/(fr|en)/(wiki|help|history|sources)/~', $request->getPathInfo())
            ? "'self'" : "'none'";
        $result->headers->add([
            'Cache-Control'=>'no-store', 'X-Content-Type-Options'=>'nosniff', 'Referrer-Policy'=>'no-referrer',
            'Content-Security-Policy'=>"default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action $forms; object-src 'none'",
        ]);
        $result->send();
    }

    private static function route(Request $r, string $home, bool $hosted): Response
    {
        if ($hosted) {
            if ($response = Hosted::check($r, $home)) {
                return $response->prepare($r);
            }
        } else {
            $origin = 'http://' . self::address();
            if ($r->getClientIp() !== self::loopback() || 'http://' . $r->headers->get('host') !== $origin
                || $r->headers->get('origin', $origin) !== $origin) {
                return new JsonResponse(['error'=>'Local requests only.'], 403);
            }
        }
        $path = $r->getRequestUri();
        if (!$hosted && !Application::submissionsOpen() && $r->getRealMethod() === 'POST'
            && $path === '/api/submit' && ($response = Hosted::legacySubmission($r, $home))) {
            return $response;
        }
        $read = in_array($r->getRealMethod(), ['GET','HEAD'], true);
        if ($path === '/openapi.json' && $read) {
            return (new JsonResponse(self::description($hosted)))->prepare($r);
        }
        $route = explode('?', $path, 2)[0];
        if ($read && preg_match('~\A/(fr|en)/?\z~', $route, $language)) {
            return self::languageEntry($r, $language[1]);
        }
        if ($route === '/omniscenda.svg' && $read) {
            $icon = file_get_contents(dirname(__DIR__, 2) . '/public/omniscenda.svg');
            if ($icon === false) {
                throw new \RuntimeException('Missing application icon.');
            }
            return (new Response($icon, 200, ['Content-Type'=>'image/svg+xml']))->prepare($r);
        }
        if (str_starts_with($route, '/v1/') || str_starts_with($route, '/v2/')) {
            return Application::route($r, $route, $home);
        }
        if ($read && ($screen = Application::screen($route))) {
            return $screen->prepare($r);
        }
        if ($read
            && ($route === '/reader' || str_starts_with($route, '/reader/') || str_starts_with($route, '/api/reader')
                || PageHttp::handles($r, $route))) {
            $response = Visitor::serve($r, $route, $home);
            if ($response instanceof JsonResponse && $response->getStatusCode() === 404 && self::isWebPath($route)) {
                return self::missingPage($r, $route);
            }
            return $response->prepare($r);
        }
        if ($hosted && $route === '/workspace/') {
            $path = '/';
        }
        if (isset(self::FILES[$path]) && $read) {
            $file = self::FILES[$path];
            $type = match (pathinfo($file, PATHINFO_EXTENSION)) {
                'js'=>'text/javascript', 'css'=>'text/css', 'html'=>'text/html',
            };
            $bytes = file_get_contents(dirname(__DIR__, 2) . '/public/workspace/' . $file);
            if ($bytes === false) {
                throw new \RuntimeException('Missing asset.');
            }
            return new Response($bytes, 200, ['Content-Type'=>"$type; charset=utf-8"]);
        }
        if ($read && self::isWebPath($route)) {
            return self::missingPage($r, $route);
        }
        if ($r->getRealMethod() !== 'POST' || !preg_match('~^/api/([a-z]+)$~D', $path, $match)) {
            return new JsonResponse(['error'=>'Route unavailable.'], 404);
        }
        if ($r->getContentTypeFormat() !== 'json' || (int)$r->headers->get('content-length') > Service::MAX_BYTES) {
            return new JsonResponse(['error'=>'Send a JSON object up to 256 KiB.'], 400);
        }
        if (!preg_match('/^Bearer ([!-~]{1,256})$/D', (string)$r->headers->get('authorization'), $auth)) {
            Service::recordDenial($home, $match[1], 401);
            return new JsonResponse(['error'=>'Access denied.'], 401);
        }
        return new JsonResponse((new Service($home))->call($auth[1], $match[1], $r->getContent()));
    }

    public static function hasExactQueryNames(Request $request, array $params): bool
    {
        $segments = array_filter(explode('&', (string)$request->server->get('QUERY_STRING')), 'strlen');
        $names = array_map(static fn(string $part): string => urldecode(explode('=', $part, 2)[0]), $segments);
        return array_keys($params) === array_values($names);
    }

    private static function languageEntry(Request $request, string $language): Response
    {
        // Only forward an unambiguous search term and a locale compatible with the path.
        $params = $request->query->all();
        $query = [];
        $locale = $language;
        if (self::hasExactQueryNames($request, $params)) {
            $term = $params['q'] ?? null;
            if (is_string($term) && preg_match('/\A[^\x00-\x1f\x7f]{1,512}\z/u', $term)) {
                $query['q'] = $term;
            }
            $requested = $params['lang'] ?? null;
            if (is_string($requested) && preg_match('/\A' . $language . '-(?:[a-z]{2}|[0-9]{3})\z/i', $requested)) {
                $locale = strtolower($requested);
            }
        }
        $location = getenv('OS_PAGE_MODE') === 'legacy'
            ? '/reader/?' . http_build_query(['lang'=>$locale] + $query, '', '&', PHP_QUERY_RFC3986)
            : PagePaths::withLanguage("/$language/wiki/", $locale, $query);
        return (new Response('', 302, ['Location'=>$location]))->prepare($request);
    }

    public static function isWebPath(string $path): bool
    {
        // Keep API namespaces, probes and file requests on their existing response paths.
        return $path !== '/' && !preg_match('~\A/(?:api|v1|v2|media|readyz)(?:/|\z)~', $path)
            && !str_contains(rawurldecode(basename(rtrim($path, '/'))), '.');
    }

    private static function missingPage(Request $request, string $path): Response
    {
        if (preg_match('~\A/(fr|en)(?:/|\z)~', $path, $language)) {
            return PageHttp::missingPage($language[1])->prepare($request);
        }
        $response = PageHttp::missingPage($request->getPreferredLanguage(['en','fr']) ?? 'en');
        $response->setVary('Accept-Language');
        return $response->prepare($request);
    }

    /** Discover the local JSON surface without probing protected records or disclosing grants. */
    public static function description(bool $hosted = false): array
    {
        $object = ['type'=>'object'];
        $string = ['type'=>'string'];
        $boolean = ['type'=>'boolean'];
        $integer = ['type'=>'integer','minimum'=>0];
        $revision = ['type'=>'integer','minimum'=>1];
        $digest = ['type'=>'string','pattern'=>'^[a-f0-9]{64}$'];
        $nullableObject = ['type'=>['object','null']];
        $rows = ['type'=>'array','items'=>$object];
        $strings = ['type'=>'array','items'=>$string];
        $fields = static fn(array $properties, array $optional = []): array => [
            'type'=>'object', 'properties'=>$properties,
            'required'=>array_values(array_diff(array_keys($properties), $optional)),
        ];
        $content = static fn(array $schema): array => ['application/json'=>['schema'=>$schema]];
        $error = $content($fields(['error'=>$string]));
        $forbidden = ['description'=>'Transport, Host or Origin check failed.','content'=>$error];
        $unavailable = ['description'=>'Local installation or service unavailable.','content'=>$error];
        $addRead = static function (
            string $summary, array $response, array $parameters, array $errors, string $description = '',
            array $security = [],
        ) use ($forbidden, $unavailable, $error): array {
            $get = [
                'summary'=>$summary, 'security'=>$security, 'responses'=>[
                    '200'=>['description'=>'Current authorized projection','content'=>$response],
                    '403'=>$forbidden, '503'=>$unavailable,
                ],
            ];
            if ($description !== '') {
                $get['description'] = $description;
            }
            if ($parameters !== []) {
                $get['parameters'] = $parameters;
            }
            foreach ($errors as $status=>$message) {
                $get['responses'][$status] = ['description'=>$message,'content'=>$error];
            }
            $head = $get;
            foreach ($head['responses'] as &$status) {
                unset($status['content']);
            }
            unset($status);
            return ['get'=>$get,'head'=>$head];
        };
        $paths = [
            '/openapi.json'=>$addRead(
                'Describe the enabled JSON API',
                $content(['type'=>'object','required'=>['openapi','info','paths','components']]),
                [],
                [],
                'Use the exact request target without a query string.',
            ),
        ];

        $reader = getenv('OS_READER_MODE');
        $restricted = $reader === 'restricted';
        $pages = getenv('OS_PAGE_MODE') !== 'legacy';
        $mediaType = 'application/vnd.os.pages+json';
        $article = $fields(array_fill_keys(['id','slug','title','type','lang','lead','attribution'], $string) + [
            'revision'=>$revision, 'sections'=>$rows, 'facts'=>$rows, 'sources'=>$rows, 'relations'=>$rows,
            'languages'=>$object,
        ]);
        $catalogue = $fields(['lang'=>$string,'articles'=>['type'=>'array','items'=>$article]]);
        $reads = [
            ''=>['List visible articles','lang',$catalogue],
            '/export'=>['Download one article','lang id!',$article],
            '/package'=>['Download the exportable catalogue','lang',$catalogue],
        ];
        $package = $fields([
            'schema_version'=>['type'=>'integer','enum'=>[2,3]], 'lang'=>$string, 'edition'=>$digest,
            'selection'=>$fields([
                'scope'=>['type'=>'string','enum'=>['edition','page','node']],
                'page_id'=>['type'=>['string','null']], 'node_path'=>$strings,
            ]),
            'pages'=>$rows, 'media'=>$rows, 'omissions'=>$rows,
            'manifest'=>$fields(['pages'=>$rows,'media'=>$rows,'sha256'=>$digest]),
        ]);
        if ($pages) {
            $hit = $fields([
                'id'=>$string, 'url'=>$string, 'anchor'=>$string,
                'title'=>$string, 'lang'=>$string + ['description'=>'Language of the result title.'],
                'type'=>$string, 'type_lang'=>$string, 'context'=>$string,
                'context_lang'=>$string + ['minLength'=>1, 'description'=>'Language of the displayed excerpt. '
                    . 'Mixed, undetermined and nonlinguistic excerpts use mul, und and zxx respectively.'],
                'reason'=>$string,
            ], ['context_lang']) + [
                'if'=>['properties'=>['context'=>['type'=>'string','minLength'=>1]]],
                'then'=>['required'=>['context_lang']],
                'else'=>['not'=>['required'=>['context_lang']]],
            ];
            $reads += [
                '/search'=>['Search pages and included passages','lang q limit cursor',$fields([
                    'lang'=>$string, 'edition'=>$digest, 'hits'=>['type'=>'array','items'=>$hit],
                    'next'=>['type'=>['string','null']],
                ])],
                '/pages/{id}'=>['Read a resolved document','lang edition',$fields([
                    'id'=>$string, 'title'=>$string, 'lang'=>$string, 'edition'=>$digest, 'revision'=>$revision,
                    'subject_id'=>['type'=>['string','null']], 'body'=>$rows, 'sources'=>$rows, 'credits'=>$strings,
                    'parents'=>$rows, 'technical'=>['oneOf'=>[$article,['type'=>'null']]],
                    'url'=>$string, 'slug'=>$string,
                ], ['slug'])],
                '/pages/{id}/export'=>['Download a document or selected node','lang edition node schema',$package],
                '/history/{id}'=>['Compare visible revisions','lang from to',$fields([
                    'id'=>$string, 'title'=>$string, 'current'=>$revision,
                    'revisions'=>['type'=>'array','items'=>$revision], 'article'=>$article,
                    'from'=>['type'=>['integer','null'],'minimum'=>1], 'to'=>$revision, 'changes'=>$rows, 'impact'=>$rows,
                    'comparisonOmitted'=>$boolean, 'impactIncomplete'=>$boolean, 'related'=>$rows,
                ])],
                '/sources/{key}'=>['Read attribution and public claims','lang',$fields([
                    'id'=>$digest, 'title'=>$string, 'url'=>$string,
                    'edition'=>['type'=>['string','null']], 'attribution'=>$string, 'uses'=>$strings, 'references'=>$rows,
                ])],
                '/notices/{id}'=>['Check a downloaded selection for changes','lang edition! revision node schema',['oneOf'=>[
                    $fields(['status'=>['const'=>'unavailable'],'advice'=>['const'=>'stop-use-and-review']]),
                    $fields([
                        'status'=>['type'=>'string','enum'=>['current','edition-changed','revision-changed']],
                        'advice'=>$string, 'revision'=>$revision, 'edition'=>$digest, 'refresh'=>$string,
                    ]),
                ]]],
            ];
        }
        foreach (($reader === false || $reader === 'public' || $restricted) ? $reads : [] as $suffix=>[$title,$query,$output]) {
            $params = [];
            if (preg_match('/\{(id|key)\}/', $suffix, $pathParameter)) {
                $params[] = ['name'=>$pathParameter[1],'in'=>'path','required'=>true,
                    'schema'=>str_starts_with($suffix, '/pages/') ? $string
                        : ['type'=>'string','pattern'=>'^[a-zA-Z0-9-]{1,128}$']];
            }
            $description = '';
            $errors = ['400'=>'Invalid parameters.'];
            $response = $content($output);
            if ($suffix === '/package') {
                $errors['406'] = 'Requested OS package media type is unavailable.';
                $description = $pages
                    ? 'Send exactly `Accept: application/vnd.os.pages+json` for a composed edition, or use the previous application/vnd.uk.pages+json type. '
                        . 'The media type is case insensitive. Other Accept values containing application/vnd.os. or application/vnd.uk. '
                        . 'return 406. The legacy JSON projection accepts only lang.'
                    : 'Returns the legacy JSON projection. Accept values containing application/vnd.os. or application/vnd.uk. return 406.';
                if ($pages) {
                    $response[$mediaType] = $response['application/vnd.uk.pages+json'] = ['schema'=>$package];
                    $query .= ' edition schema';
                }
            }
            if (in_array($suffix, ['/export','/pages/{id}','/pages/{id}/export','/history/{id}','/sources/{key}'], true)
                || ($suffix === '/package' && $pages)) {
                $errors['404'] = 'Article, revision or selection unavailable.';
            }
            if (in_array($suffix, ['/search','/pages/{id}','/pages/{id}/export'], true)
                || ($suffix === '/package' && $pages)) {
                $errors['409'] = 'Edition changed.';
            }
            $parameterNotes = [
                'edition'=>$suffix === '/package' ? 'Composed edition only.' : 'Edition identifier.',
                'schema'=>($suffix === '/package' ? 'Composed edition only. ' : '')
                    . 'Version 3 preserves the language of item reasons when supplied.',
                'node'=>'Node key or slash-separated node path.',
                'cursor'=>'Cursor returned by search for the same query, language, limit and edition.',
            ];
            foreach (explode(' ', $query) as $field) {
                $name = rtrim($field, '!');
                $schema = match ($name) {
                    'lang'=>['type'=>'string','pattern'=>'^(?:[Ff][Rr]|[Ee][Nn])(?:-(?:[A-Za-z]{2}|[0-9]{3}))?$',
                        'default'=>'fr'],
                    'id'=>['type'=>'string','pattern'=>'^[a-zA-Z0-9-]{1,64}$'],
                    'limit'=>['type'=>'integer','minimum'=>1,'maximum'=>50,'default'=>20],
                    'revision','from','to'=>$revision + ['maximum'=>9999999999999999],
                    'edition'=>$digest,
                    'schema'=>['type'=>'integer','enum'=>[2,3],'default'=>2],
                    'cursor'=>['type'=>'string','pattern'=>'^[a-f0-9]{64}-[a-f0-9]{64}-[1-9][0-9]{0,8}$'],
                    default=>['type'=>'string','maxLength'=>512],
                };
                $parameter = ['name'=>$name,'in'=>'query','required'=>$field !== $name,'schema'=>$schema];
                if (isset($parameterNotes[$name])) {
                    $parameter['description'] = $parameterNotes[$name];
                }
                $params[] = $parameter;
            }
            if ($restricted) {
                $errors[403] = 'Missing or insufficient personal session for full reader access, '
                    . 'or a failed transport, Host or Origin check.';
            }
            $paths['/api/reader' . $suffix] = $addRead(
                $title, $response, $params, $errors, $description, $restricted ? [['personalSession'=>[]]] : [],
            );
        }

        $record = array_fill_keys(explode(' ', 'id title description claim date source edition locator quote relation'), $string);
        $record['date']['format'] = 'date';
        $record['id']['description'] = 'Use an empty string for a new record.';
        $record['relation']['description'] = 'Use an empty string when there is no related record.';
        $rights = array_fill_keys(['articleAttribution','sourceAttribution','evidence'], $string) + [
            'read'=>['type'=>'boolean','const'=>true], 'reference'=>['type'=>'boolean','const'=>true],
            'quote'=>$boolean, 'export'=>$boolean,
            'original'=>$fields(array_fill_keys(['title','url','locator'], $string)) + ['additionalProperties'=>false],
        ];
        $auditIdentifier = ['oneOf'=>[$integer,['type'=>'string','maxLength'=>128,
            'pattern'=>'^[A-Za-z0-9][A-Za-z0-9_.+\\-]*(?:[:/][A-Za-z0-9][A-Za-z0-9_.+\\-]*)*$'],['type'=>'null']]];
        $receipt = $fields(['id'=>$string,'version'=>$integer,'status'=>$string]);
        $planId = ['type'=>'string','pattern'=>'^[a-z][a-z0-9-]{0,47}$'];
        $instant = $integer + ['maximum'=>253402300799,'description'=>'Unix seconds in UTC'];
        $maybeInstant = ['type'=>['integer','null']] + $instant;
        $planFields = [
            'id'=>$planId, 'revision'=>$integer, 'configRevision'=>$digest,
            'domain'=>['type'=>'string','enum'=>['tower','music']],
            'topic'=>$string + ['minLength'=>1,'maxLength'=>256],
            'start'=>$instant, 'expires'=>$instant,
            'interval'=>['oneOf'=>[['const'=>0],['type'=>'integer','minimum'=>60,'maximum'=>31536000]]],
            'priority'=>['type'=>'integer','minimum'=>-100,'maximum'=>100],
            'limit'=>$revision + ['maximum'=>100], 'timezone'=>$string + ['description'=>'IANA zone'],
            'skip'=>['type'=>'array','items'=>$instant],
            'status'=>['type'=>'string','enum'=>['active','paused','stopped']],
        ];
        $plan = $fields($planFields + [
            'used'=>$integer, 'last'=>$maybeInstant, 'mode'=>['type'=>'string','enum'=>['fixture','live']],
        ]);
        $schedule = $fields($plan['properties'] + [
            'due'=>$maybeInstant, 'next'=>$maybeInstant, 'blocked'=>['type'=>['string','null']],
        ]);
        $research = $fields([
            'config'=>$nullableObject, 'runs'=>$rows, 'events'=>$rows,
            'worker'=>['type'=>'string','enum'=>['starting','active','draining','stalled','stopped','unknown']],
            'grantAvailable'=>$boolean,
            'plans'=>['type'=>'array','items'=>$schedule],
            'planHistory'=>['type'=>'array','items'=>$fields([
                'at'=>$instant,'actor'=>$string,'reason'=>$string,'plan'=>$plan,
            ])],
        ], ['worker','grantAvailable']);
        $auditDate = ['type'=>['string','null'],'description'=>'Inclusive ISO date or timestamp with timezone. Dates use UTC.'];
        $ops = [
            'list'=>['author reviewer validator founder','','','Private workspace by role',$fields([
                'actor'=>$object, 'version'=>$integer, 'missions'=>$rows, 'queue'=>$rows, 'history'=>$rows,
                'records'=>$rows, 'readiness'=>$object, 'dispatch'=>$object,
                'research'=>$research, 'catalog'=>$rows, 'media'=>$rows,
            ], ['readiness','dispatch','research','catalog','media'])],
            'export'=>['author reviewer validator founder','id','','Applied record',
                $fields(array_fill_keys(array_keys($record), $string) + ['revision'=>$revision])],
            'preview'=>['author reviewer validator founder','id version lang rights','','Publication preview',$fields([
                'id'=>$string, 'version'=>$integer, 'article'=>$object, 'document'=>$object, 'decisions'=>$object,
                'previewToken'=>$digest,
            ], ['previewToken'])],
            'researchpreview'=>['founder','','url','Pending count and source impact',$fields([
                'version'=>$integer, 'config'=>$nullableObject, 'pending'=>$integer, 'impact'=>['oneOf'=>[
                    $fields(['affected'=>$strings,'hidden'=>$strings,'removedFacts'=>$integer,'retainedFacts'=>$integer]),
                    ['type'=>'null'],
                ]],
            ])],
            'researchhistory'=>['founder','','run subject role model revision source from to outcome limit','Audit events',
                $fields(['version'=>$integer,'events'=>$rows])],
        ];
        $write = 'version requestId ';
        $ops['researchplan'] = ['founder',$write . implode(' ', array_keys($planFields)) . ' reason','confirmedUsed',
            'Save at the expected revision, zero for creation. Supply confirmedUsed only when activating a plan blocked for reconciliation.'];
        $ops['researchdispatch'] = ['founder',$write . 'id revision slot configRevision','',
            'Queue the first eligible occurrence and return its research receipt.'];
        foreach ([
            'project'=>['founder','topic','privateEvidence'],
            'submit'=>['author','mission record','parent'],
            'assess'=>['reviewer founder','id reason verdict'],
            'publish'=>['validator founder','id reason previewToken','rightsReviewed'],
            'reconsider'=>['founder','id reason published','sourceId assetRevision'],
            'researchstart'=>['founder','domain topic configRevision'],
            'reassess'=>['founder','id reason configRevision'],
        ] as $op=>$spec) {
            $ops[$op] = [$spec[0], $write . $spec[1], $spec[2] ?? '', 'Versioned receipt'];
        }
        foreach (['protect','pause','resume','finish','researchstop','researchretry','researchhold',
            'researchrelease','researchpause','researchresume','researchrevise'] as $op) {
            $ops[$op] = ['founder',$write . 'id reason','','Versioned receipt'];
        }
        foreach (['allow','exclude','approve','changes','reject','withdraw'] as $op) {
            $ops[$op] = ['validator founder',$write . 'id reason','','Decision receipt'];
        }
        foreach ($ops as $op=>$operation) {
            [$roles,$required,$optional,$output,$outputSchema] = $operation + [4=>$receipt];
            $schema = $object + ['additionalProperties'=>$op === 'researchpreview'];
            if ($required !== '') {
                $schema['required'] = explode(' ', $required);
            }
            foreach (array_filter(explode(' ', $required . ' ' . $optional)) as $name) {
                $schema['properties'][$name] = match ($name) {
                    'version'=>$integer,
                    'assetRevision'=>['type'=>'integer','minimum'=>1],
                    'limit'=>['oneOf'=>[$integer,['type'=>'string','pattern'=>'^(?:0|[1-9][0-9]*)$'],['type'=>'null']]],
                    'privateEvidence','published'=>$boolean,
                    'rightsReviewed'=>['type'=>'boolean','const'=>true],
                    'record'=>$fields($record) + ['additionalProperties'=>false],
                    'rights'=>$fields($rights, ['original']) + ['additionalProperties'=>false],
                    'requestId'=>['type'=>'string','format'=>'uuid'],
                    'configRevision','previewToken'=>$digest,
                    'lang'=>['type'=>'string','enum'=>['fr','en']],
                    'verdict'=>['type'=>'string','enum'=>['supported','contradicted','ambiguous','insufficient']],
                    'domain'=>['type'=>'string','enum'=>['tower','music']],
                    'run','subject','role','model','revision','outcome'=>$auditIdentifier,
                    'source'=>['oneOf'=>[$integer,$string,['type'=>'null']],
                        'description'=>'Source identifier or HTTP(S) URL.'],
                    'from','to'=>$auditDate,
                    'url'=>['type'=>['string','null'],'maxLength'=>2048],
                    default=>$string,
                };
            }
            if ($op === 'researchplan') {
                $schema['properties'] = $planFields + $schema['properties'];
                $schema['properties']['confirmedUsed'] = $integer + ['maximum'=>100,
                    'description'=>'Reconciled lifetime submissions including those after the backup, between used and limit.'];
            } elseif ($op === 'researchdispatch') {
                $schema['properties'] = ['id'=>$planId,'revision'=>$revision,'slot'=>$instant] + $schema['properties'];
            } elseif ($op === 'publish') {
                $schema['description'] = 'Validator requires rightsReviewed=true. Founder must omit rightsReviewed.';
                $schema['x-required-by-role'] = ['validator'=>['rightsReviewed']];
                $schema['x-forbidden-by-role'] = ['founder'=>['rightsReviewed']];
                $outputSchema = $fields($receipt['properties'] + ['proposal'=>$string,'mission'=>$string,'revision'=>$revision]);
            } elseif ($op === 'reconsider') {
                $schema['not'] = ['required'=>['sourceId','assetRevision']];
                $outputSchema = $fields($receipt['properties'] + ['assetRevision'=>$revision], ['assetRevision']);
            } elseif ($op === 'researchpreview') {
                $schema['description'] = 'Additional fields are ignored.';
            }
            $requestContent = $content($schema);
            $requestContent['application/x-json'] = ['schema'=>$schema];
            $paths['/api/' . $op]['post'] = [
                'operationId'=>$op, 'security'=>[['bearer'=>[]]], 'x-roles'=>explode(' ', $roles),
                'requestBody'=>['required'=>true,'content'=>$requestContent],
                'responses'=>['200'=>['description'=>$output, 'content'=>$content($outputSchema)],
                    '400'=>['description'=>'Invalid JSON or request framing.','content'=>$error],
                    '401'=>['description'=>'Missing or invalid bearer credential.','content'=>$error],
                    '403'=>['description'=>'Local request, delegation scope or controller check failed.','content'=>$error],
                    '409'=>['description'=>'Invalid fields, role refusal or state conflict.','content'=>$error],
                    '503'=>$unavailable],
            ];
        }
        return ['openapi'=>'3.1.0','info'=>['title'=>$hosted ? 'Omniscenda API' : 'Omniscenda local API','version'=>'1.0',
            'description'=>($hosted ? 'HTTPS only' : 'Loopback only') . ', with matching Host and, when sent, matching Origin. POST bodies are JSON '
                . 'objects up to 256 KiB with unique member names. Content types must resolve to the JSON format. '
                . 'An application subtype ending in +json also works when the framework maps it to JSON. '
                . 'The advertised roles require a valid bearer grant. '
                . 'Delegated grants are further limited by operation, mission, expiry and controller checks.'],
            'paths'=>Application::describe($paths),'components'=>['securitySchemes'=>[
                'bearer'=>['type'=>'http','scheme'=>'bearer'],
                'personalSession'=>['type'=>'apiKey','name'=>'os_session','in'=>'cookie']]]];
    }
}

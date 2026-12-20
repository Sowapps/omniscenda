<?php

declare(strict_types=1);

use Omniscenda\Service\Application;

require $argv[1] ?? dirname(__DIR__) . '/vendor/autoload.php';

// Reads use the bundled optics fixture. The state path is unused by these operations.
$service = new Application(dirname(__DIR__) . '/state');
$request = [
    'contract' => 'uk-service/1',
    'operation' => 'get_knowledge',
    'snapshot' => 'optics-2035',
    'target' => 'BLUE-CLAIM',
];

$success = $service->request($service->json->encode($request), 'get_knowledge');
$successBytes = $service->json->encode($success);
if ($success['status'] !== 'ok' || $success['result']['revision'] !== 'blue-claim-r1'
    || !str_contains($successBytes, '"reading":0.123456789012345678901234567890123456789')
    || !str_contains($successBytes, '"serial":9007199254740993')
    || !str_contains($successBytes, '"uncertainty":1.2500e-10000')) {
    throw new RuntimeException('Unexpected fixture response or numeric encoding.');
}

$request['target'] = 'HELD-CLAIM';
$refusal = $service->request($service->json->encode($request), 'get_knowledge');
if ($refusal['status'] !== 'error' || $refusal['error']['code'] !== 'access_denied'
    || $refusal['result'] !== null) {
    throw new RuntimeException('Expected an access refusal with no result.');
}

echo $successBytes, PHP_EOL, $service->json->encode($refusal), PHP_EOL;

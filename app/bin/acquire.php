<?php

declare(strict_types=1);

/**
 * Private V1 acquisition client. Run with PHP 8.4 CLI and ext-curl.
 *
 * Discovery: php bin/acquire.php <key-file>
 * Submission: php bin/acquire.php <key-file> <mission-id> <requestId> [parent] < record.json
 *
 * Minimal author prompt (the caller supplies an author key path and an authorized original source):
 * 1. Run discovery. Choose an open mission whose topic matches the supplied source. If none
 *    matches, stop. Read the source as evidence and use only its attributable material.
 * 2. Draft one JSON object with string fields id (empty for a new record), title, description,
 *    claim, date (YYYY-MM-DD), source, edition, locator, quote (permitted excerpt), and relation
 *    (an existing record ID or empty). Stop if required evidence is missing. Pipe the object to
 *    the submission command with the mission ID and a new UUID. Capture the proposal receipt.
 * 3. Use discovery to read your queue and its reasons. For a requested correction, revise
 *    against the same source, keep the parent record's id, and submit with the parent proposal
 *    ID in the same open mission and a fresh UUID. For a retry of the same submission, retain
 *    its UUID, parent and draft. Leave assessment and approval to independent roles. Prepare the
 *    draft and correction yourself from the supplied source and feedback.
 *
 * Stdout is one JSON object. Exit codes: 0 success, 2 invalid input or key,
 * 3 transport or protocol failure, 4 HTTP refusal, 5 author role required.
 */

const RECORD_FIELDS = ['id', 'title', 'description', 'claim', 'date', 'source', 'edition', 'locator', 'quote', 'relation'];

function finish(array|stdClass $body, int $code = 0): never
{
    echo json_encode($body, JSON_THROW_ON_ERROR | JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE), PHP_EOL;
    exit($code);
}

function fail(string $message, int $code): never
{
    finish(['error' => $message], $code);
}

function request(string $operation, object|array $fields, string $key): stdClass
{
    $port = getenv('OS_PRIVATE_PORT');
    if ($port === false || $port === '') {
        $port = '18090';
    }
    if (!preg_match('/^[1-9][0-9]{3,4}$/D', $port) || (int)$port < 1024 || (int)$port > 65535) {
        fail('Invalid local port.', 2);
    }
    $host = getenv('OS_PRIVATE_LOOPBACK') ?: '127.0.0.1';
    if (!in_array($host, ['127.0.0.1','::1'], true)) {
        fail('Invalid loopback address.', 2);
    }
    $host = $host === '::1' ? '[::1]' : $host;
    $connection = curl_init("http://$host:$port/api/" . $operation);
    curl_setopt_array($connection, [
        CURLOPT_POST => true,
        CURLOPT_POSTFIELDS => json_encode($fields, JSON_THROW_ON_ERROR),
        CURLOPT_HTTPHEADER => [
            'Authorization: Bearer ' . $key,
            'Content-Type: application/json',
            'Accept: application/json',
        ],
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_FOLLOWLOCATION => false,
        CURLOPT_PROXY => '',
        CURLOPT_CONNECTTIMEOUT_MS => 750,
        CURLOPT_TIMEOUT_MS => 2500,
    ]);
    $response = curl_exec($connection);
    $status = curl_getinfo($connection, CURLINFO_RESPONSE_CODE);
    if ($response === false) {
        fail("$operation: HTTP request failed (cURL " . curl_errno($connection) . ').', 3);
    }

    $body = json_decode($response);
    if ($status !== 200) {
        $error = $body instanceof stdClass && is_string($body->error ?? null)
            ? $body->error
            : "$operation: unexpected HTTP status $status.";
        finish(['error' => $error, 'httpStatus' => $status], 4);
    }
    if (!$body instanceof stdClass) {
        fail("$operation: expected a JSON object in the response.", 3);
    }
    return $body;
}

function readRecord(): stdClass
{
    $input = stream_get_contents(STDIN);
    $record = $input === false ? null : json_decode($input);
    if (!$record instanceof stdClass || count(get_object_vars($record)) !== count(RECORD_FIELDS)) {
        fail('Expected one JSON Record object without revision on stdin.', 2);
    }
    foreach (RECORD_FIELDS as $field) {
        if (!is_string($record->$field ?? null)) {
            fail("Record.$field must be a string.", 2);
        }
    }
    return $record;
}

if (!in_array($argc, [2, 4, 5], true)) {
    fail('Usage: php bin/acquire.php <key-file> [<mission-id> <requestId> [parent]]', 2);
}
if (!extension_loaded('curl')) {
    fail('The PHP cURL extension is required.', 3);
}

require_once dirname(__DIR__) . '/src/PrivateV1/StoragePath.php';
try {
    $keyFile = App\PrivateV1\StoragePath::check($argv[1], relative: true);
} catch (InvalidArgumentException $error) {
    fail($error->getMessage(), 2);
}
$keyContents = is_file($keyFile) ? @file_get_contents($keyFile) : false;
$key = $keyContents === false ? '' : rtrim($keyContents, "\r\n");
if (preg_match('#\A[A-Za-z0-9._~+/-]+=*\z#', $key) !== 1) {
    fail('Expected a readable key file with one bearer token.', 2);
}

$submitting = $argc >= 4;
if ($submitting) {
    [$mission, $requestId] = [$argv[2], $argv[3]];
    $parent = $argv[4] ?? null;
    if (trim($mission) === '' || ($parent !== null && trim($parent) === '')) {
        fail('Mission and parent IDs must be non-empty when supplied.', 2);
    }
    if (preg_match('/\A[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\z/i', $requestId) !== 1) {
        fail('requestId must be a UUID.', 2);
    }
    $record = readRecord();
}

$state = request('list', new stdClass(), $key);
if (!($state->actor ?? null) instanceof stdClass
    || !is_string($state->actor->id ?? null)
    || !in_array($state->actor->role ?? null, ['founder', 'author', 'reviewer', 'validator'], true)
    || !is_int($state->version ?? null)
    || !is_array($state->missions ?? null)
    || !is_array($state->queue ?? null)) {
    fail('list: invalid actor, version, missions or queue.', 3);
}

if (!$submitting) {
    $openMissions = array_filter($state->missions, static function (mixed $mission): bool {
        if (!$mission instanceof stdClass || !is_string($mission->id ?? null)
            || !is_string($mission->topic ?? null)
            || !in_array($mission->status ?? null, ['open', 'paused', 'done'], true)) {
            fail('list: invalid mission entry.', 3);
        }
        return $mission->status === 'open';
    });
    $ownProposals = array_filter(
        $state->queue,
        static fn (mixed $proposal): bool => $proposal instanceof stdClass && ($proposal->author ?? null) === $state->actor->id,
    );
    finish([
        'actor' => $state->actor,
        'version' => $state->version,
        'missions' => array_values($openMissions),
        'queue' => array_values($ownProposals),
    ]);
}

if ($state->actor->role !== 'author') {
    fail('Only an author can submit a proposal.', 5);
}

$submission = ['mission' => $mission, 'version' => $state->version, 'requestId' => $requestId, 'record' => $record];
if ($parent !== null) {
    $submission['parent'] = $parent;
}
$receipt = request('submit', $submission, $key);
if (!is_string($receipt->id ?? null) || !is_int($receipt->version ?? null) || !is_string($receipt->status ?? null)) {
    fail('submit: invalid proposal receipt.', 3);
}
finish($receipt);

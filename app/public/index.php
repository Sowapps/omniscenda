<?php

declare(strict_types=1);

use Symfony\Component\HttpFoundation\Request;

$path = explode('?', $_SERVER['REQUEST_URI'] ?? '', 2)[0];
if (PHP_SAPI === 'cli-server'
    && in_array($_SERVER['REQUEST_METHOD'] ?? '', ['GET', 'HEAD'], true)
    && in_array($path, ['/reader', '/reader/', '/reader/index.html', '/reader/reader.css', '/reader/reader.js', '/omniscenda.svg'], true)
) {
    return false;
}

$kernel = require dirname(__DIR__) . '/bootstrap.php';
$request = new Request(server: $_SERVER);
$response = $kernel->handle($request);
$response->send();
$kernel->terminate($request, $response);

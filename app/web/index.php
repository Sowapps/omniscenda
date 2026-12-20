<?php

declare(strict_types=1);

use App\PrivateV1\Http;
use Symfony\Component\HttpFoundation\Request;

ini_set('display_errors', '0');
umask(0077);
require dirname(__DIR__) . '/vendor/autoload.php';

Http::serve(Request::createFromGlobals(), (string)getenv('OS_PRIVATE_HOME'), true);

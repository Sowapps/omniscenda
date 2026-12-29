<?php

declare(strict_types=1);

use App\PrivateV1\{Http, StoragePath};
use Symfony\Component\HttpFoundation\Request;

ini_set('display_errors', '0');
umask(0077);
require dirname(__DIR__) . '/vendor/autoload.php';

$home = StoragePath::working();
if ($home !== null) {
    // The site of a working copy reads the instance and the knowledges that the programs of this copy use.
    putenv("OS_PRIVATE_HOME=$home");
    putenv('OS_KNOWLEDGE_HOME=' . dirname(__DIR__) . '/var/knowledge');
    putenv('OS_KNOWLEDGE_ORIGIN=forge');
}
Http::serve(Request::createFromGlobals(), $home ?? (string)getenv('OS_PRIVATE_HOME'), true);

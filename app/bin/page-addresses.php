<?php

declare(strict_types=1);

use App\PrivateV1\AddressChange;

if (PHP_SAPI !== 'cli') {
    exit(1);
}
umask(0077);
require dirname(__DIR__) . '/vendor/autoload.php';
try {
    $action = $argv[1] ?? '';
    if (!in_array($action, ['preview','reverse','apply','rollback'], true)
        || $argc !== (in_array($action, ['apply','rollback'], true) ? 3 : 2)) {
        throw new InvalidArgumentException('Use preview, apply RECEIPT, reverse or rollback RECEIPT');
    }
    $result = AddressChange::run((string)getenv('OS_PRIVATE_HOME'), in_array($action, ['reverse','rollback'], true), $argv[2] ?? null);
    echo json_encode(['action'=>$action] + $result, JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR), "\n";
} catch (Throwable $error) {
    fwrite(STDERR, $error->getMessage() . "\n");
    exit(1);
}

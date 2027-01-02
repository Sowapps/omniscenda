<?php

declare(strict_types=1);

use App\PrivateV1\AddressChange;
use App\PrivateV1\RedirectInventory;
use App\PrivateV1\SlugCatalog;

if (PHP_SAPI !== 'cli') {
    exit(1);
}
umask(0077);
if (!class_exists(AddressChange::class)) {
    require dirname(__DIR__) . '/vendor/autoload.php';
}
try {
    $action = $argv[1] ?? '';
    if ($action === 'inventory' && $argc === 2) {
        $result = RedirectInventory::read((string)getenv('OS_PRIVATE_HOME'));
        echo json_encode($result, JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR), "\n";
        exit(0);
    }
    if ($action === 'types') {
        $result = SlugCatalog::run((string)getenv('OS_PRIVATE_HOME'), array_slice($argv, 2));
        echo json_encode($result, JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR), "\n";
        exit(0);
    }
    if ($action === 'log' && $argc === 2) {
        $home = SlugCatalog::home((string)getenv('OS_PRIVATE_HOME'));
        $result = (new App\PrivateV1\Store($home . '/data'))->transaction(static fn(array $state): array =>
            ['operations'=>$state['slugLog'] ?? [], 'undo'=>$state['slugUndo'] ?? []]);
        echo json_encode($result, JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR), "\n";
        exit(0);
    }
    if (($action === 'plan' && $argc === 2) || ($action === 'commit' && $argc === 3)) {
        $result = AddressChange::run((string)getenv('OS_PRIVATE_HOME'), false, $argv[2] ?? null, SlugCatalog::input());
        echo json_encode(['action'=>$action] + $result, JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR), "\n";
        exit(0);
    }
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

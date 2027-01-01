<?php

declare(strict_types=1);

use App\PrivateV1\{SlugCatalog, StoragePath, Store};

if (PHP_SAPI !== 'cli') {
    exit(1);
}
umask(0077);
require __DIR__.'/slug-fixture.php';

// Use a new directory exclusively for the demonstration. Never adopt an existing installation.
$base = StoragePath::check((string)getenv('OS_SLUG_LAB'));
if (dirname($base) !== '/tmp' || !str_starts_with(basename($base), 'os-slug-')) {
    throw new InvalidArgumentException('Use /tmp/os-slug-NAME for the lab.');
}
$home = $base . '/instance';
putenv("OS_PRIVATE_HOME=$home");
putenv("OS_KNOWLEDGE_HOME=$base/knowledge");
putenv('OS_PAGE_CACHE=/dev/null');
if (($argv[1] ?? null) === 'init') {
    if (!mkdir($base, 0700) || !mkdir($home, 0700) || !mkdir($home.'/data', 0700)) {
        throw new RuntimeException('Use a new demonstration directory.');
    }
    (new Store($home.'/data'))->transaction(static function (array &$state): array {
        $state = slugExample();
        unset($state['slugRules']);
        return [];
    });
    file_put_contents($base.'/demo', 'synthetic');
    echo "Subject one, Athéna, type Déesse. Documented fact identity.tradition = Hellas.\n";
    exit;
}
if (!is_file(StoragePath::check($base.'/demo')) || fileowner($base) !== posix_geteuid()
    || file_get_contents($base.'/demo') !== 'synthetic') {
    throw new RuntimeException('Create a demonstration first.');
}
if ($argc === 2 && $argv[1] === 'paths') {
    $store = new Store(SlugCatalog::home($home).'/data');
    $paths = $store->transaction(static function (array $state): array {
        $result = [];
        foreach (['fr', 'en'] as $lang) {
            $registry = $state['pageRegistry'][$lang] ?? [];
            $result[$lang] = [
                'primary' => (object) ($registry['bySlug'] ?? []),
                'aliases' => (object) ($registry['aliases'] ?? []),
            ];
        }
        return $result;
    });
    echo json_encode($paths, JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR), "\n";
    exit;
}
require dirname(__DIR__).'/bin/page-addresses.php';

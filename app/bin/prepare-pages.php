<?php

declare(strict_types=1);

/** Prepare the pages of the present edition before anyone opens them. Usage: OS_PRIVATE_HOME=DIRECTORY php bin/prepare-pages.php LANGUAGE... */

use App\PrivateV1\PageEdition;

if (PHP_SAPI !== 'cli') {
    exit(1);
}
umask(0077);
set_time_limit(0);
require dirname(__DIR__) . '/vendor/autoload.php';
try {
    foreach (array_slice($argv, 1) ?: ['fr', 'en'] as $lang) {
        $began = microtime(true);
        $pages = PageEdition::prepare((string)getenv('OS_PRIVATE_HOME'), $lang);
        printf("%s: %d pages, %.1f s, %d MiB\n", $lang, count($pages['pages']), microtime(true) - $began, memory_get_peak_usage(true) >> 20);
    }
} catch (Throwable $error) {
    fwrite(STDERR, $error::class . ': ' . $error->getMessage() . "\n");
    exit(1);
}

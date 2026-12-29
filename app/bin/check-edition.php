<?php

declare(strict_types=1);

/**
 * Read an edition with the code of the reader before anyone sees it. Usage: php bin/check-edition.php DIRECTORY [SUBJECT...]
 * With subjects, only these texts are read: the same code read the others before. The inventory is always proved whole.
 */

use App\PrivateV1\{BundledKnowledge, InstalledCatalogue, WikiMarkdown};

$app = dirname(__DIR__);
if (is_file("$app/vendor/autoload.php")) {
    require "$app/vendor/autoload.php";
} else {
    foreach (['Knowledge/LosslessJsonCodec.php', 'Knowledge/JsonCodec.php', 'ExactJson.php'] as $file) {
        require_once "$app/packages/php-service/src/$file";
    }
    spl_autoload_register(static function (string $class) use ($app): void {
        $path = "$app/src/" . str_replace('\\', '/', substr($class, 4)) . '.php';
        if (str_starts_with($class, 'App\\') && is_file($path)) {
            require $path;
        }
    });
}
try {
    InstalledCatalogue::check($argv[1] ?? '');
    BundledKnowledge::verified(false);
    $only = array_flip(array_slice($argv, 2));
    if ($only === []) {
        WikiMarkdown::checkInstallation();
        $count = iterator_count(BundledKnowledge::each());
    } else {
        $count = WikiMarkdown::checkCopies(BundledKnowledge::some($only));
        if ($count !== count($only)) {
            throw new RuntimeException('A subject to read is missing.');
        }
    }
    echo $count, "\n";
} catch (Throwable $error) {
    fwrite(STDERR, $error::class . ': ' . $error->getMessage() . "\n");
    exit(1);
}

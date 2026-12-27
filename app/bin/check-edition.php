<?php

declare(strict_types=1);

/** Read a whole edition with the code of the reader before anyone sees it. Usage: php bin/check-edition.php DIRECTORY */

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
    $count = count(BundledKnowledge::read());
    BundledKnowledge::verified();
    WikiMarkdown::checkInstallation();
    echo $count, "\n";
} catch (Throwable $error) {
    fwrite(STDERR, $error::class . ': ' . $error->getMessage() . "\n");
    exit(1);
}

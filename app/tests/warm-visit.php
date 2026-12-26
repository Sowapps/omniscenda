<?php

declare(strict_types=1);

// On the published catalogue, a warm visit knows exactly what a complete reading would give it.
require dirname(__DIR__) . '/vendor/autoload.php';

use App\PrivateV1\{BundledKnowledge, PageComposition};

$bundle = BundledKnowledge::read();
[$seal, $illustrated] = BundledKnowledge::verified();
$expected = array_filter($bundle, static fn(array $entry): bool => isset($entry['illustration']));
ksort($expected);
ksort($illustrated);
if ($illustrated !== $expected || $expected === [] || preg_match('/\\A[0-9a-f]{64}\\z/', $seal) !== 1 || $seal !== BundledKnowledge::verified()[0]) {
    throw new RuntimeException('A warm visit reads other illustrations than a complete reading.');
}
foreach (['fr', 'en'] as $lang) {
    if (PageComposition::issuedFiles($illustrated, $lang) !== PageComposition::issuedFiles($expected, $lang)) {
        throw new RuntimeException('A warm visit issues other files.');
    }
}
echo count($bundle), ' subjects proved, ', count($expected), " with an illustration.\n";

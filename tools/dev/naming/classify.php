<?php
declare(strict_types=1);

use App\PrivateV1\ReviewedNames;

require dirname(__DIR__,3).'/app/src/PrivateV1/ReviewedNames.php';

if ($argc !== 3 || PHP_SAPI !== 'cli') {
    exit(2);
}
$subjects = json_decode(file_get_contents($argv[1]), true, 64, JSON_THROW_ON_ERROR);
$types = $bindings = [];
foreach (file($argv[2], FILE_IGNORE_NEW_LINES) as $line) {
    $fields = explode("\t", $line);
    if (count($fields) !== 3) {
        throw new RuntimeException('Expected ID, French class and English class.');
    }
    [$id, $fr, $en] = $fields;
    $row = $subjects[$id] ?? throw new RuntimeException('Unknown or repeated subject.');
    unset($subjects[$id]);
    foreach ([$fr, $en] as $label) {
        if (!preg_match('/\A[\p{L}][\p{L}\p{M} ’\x27-]{0,62}\z/u', $label) || $label !== mb_strtolower(trim($label))) {
            throw new RuntimeException("Invalid label: $label");
        }
    }
    if (($types[$fr] ?? $en) !== $en) {
        throw new RuntimeException("Conflicting translation: $fr");
    }
    $types[$fr] = $en;
    if (mb_strtolower($row['type']) === $fr) {
        continue;
    }
    if (ReviewedNames::broad($row['type']) && empty($row['_publicGroup'])) {
        throw new RuntimeException("Public group required for ".$row['title']);
    }
    $key = ReviewedNames::key($row);
    if (!$key || isset($bindings[$key])) {
        throw new RuntimeException("Missing or repeated proof: ".$row['title']);
    }
    $bindings[$key] = $fr;
}
if ($subjects) {
    throw new RuntimeException('Missing decisions.');
}
ksort($types);
ksort($bindings);
echo json_encode(compact('types','bindings'), JSON_THROW_ON_ERROR | JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT), "\n";

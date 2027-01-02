<?php
declare(strict_types=1);

use App\PrivateV1\ReviewedNames;

require dirname(__DIR__,3).'/app/src/PrivateV1/ReviewedNames.php';

if (!in_array($argc,[3,4],true) || PHP_SAPI !== 'cli') {
    exit(2);
}
$subjects = json_decode(file_get_contents($argv[1]), true, 64, JSON_THROW_ON_ERROR);
$previous = json_decode(file_get_contents($argv[3] ?? dirname(__DIR__,3).'/app/src/PrivateV1/reviewed-names.json'),
    true, 12, JSON_THROW_ON_ERROR);
$types = $bindings = $titles = [];
$seen = [];
foreach (file($argv[2], FILE_IGNORE_NEW_LINES) as $line) {
    $fields = explode("\t", $line);
    if (!in_array(count($fields), [3,4], true)) {
        throw new RuntimeException('Expected ID, French class, English class and optional English navigation name.');
    }
    [$id, $fr, $en] = $fields;
    $row = $subjects[$id] ?? throw new RuntimeException('Unknown or repeated subject.');
    unset($subjects[$id]);
    foreach ([$fr, $en] as $label) {
        if (!preg_match('/\A[\p{L}][\p{L}\p{M} ’\x27-]{0,62}\z/u', $label) || $label !== mb_strtolower(trim($label))) {
            throw new RuntimeException("Invalid label: $label");
        }
    }
    if (($types[$fr] ?? $previous['types'][$fr] ?? $en) !== $en) {
        throw new RuntimeException("Conflicting translation: $fr");
    }
    $types[$fr] = $en;
    if (isset($fields[3])) {
        $key = ReviewedNames::titleKey($row);
        if (!$key || isset($seen[$key])) {
            throw new RuntimeException('Missing or repeated navigation identity for '.$row['title']);
        }
        $seen[$key] = true;
        if ($fields[3] === $row['title']) {
            unset($previous['titles'][$key]);
        } elseif (!ReviewedNames::validTitle($fields[3])) {
            throw new RuntimeException('Invalid navigation name for '.$row['title']);
        } else {
            $titles[$key] = $fields[3];
        }
    }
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
// Unrelated evidence keys in a partial review keep their previous decision.
$types += $previous['types'];
$bindings += $previous['bindings'];
$titles += $previous['titles'] ?? [];
ksort($types);
ksort($bindings);
ksort($titles);
$result = compact('types','bindings');
if ($titles) {
    $result['titles'] = $titles;
}
echo json_encode($result, JSON_THROW_ON_ERROR | JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT), "\n";

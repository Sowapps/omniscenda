<?php
declare(strict_types=1);

use App\PrivateV1\{AddressChange, Application, InstalledCatalogue, PagePreparation, SlugCatalog, Store};

if (PHP_SAPI !== 'cli' || $argc > 2 || ($argc === 2 && $argv[1] !== '--evidence')) {
    exit(2);
}
require dirname(__DIR__, 3).'/app/vendor/autoload.php';
$home = SlugCatalog::home((string) getenv('OS_PRIVATE_HOME'));
$state = (new Store($home.'/data'))->transaction(static fn(array $state): array => [$state])[0];
$decisions = Application::decisions($home);
$applied = $decisions === '' ? [] : json_decode($decisions, true, 64, JSON_THROW_ON_ERROR);
[, $names, $eligible] = PagePreparation::inventory($state, $applied);
if ($argc === 2) {
    // Private input for offline qualification. Only subjects eligible in both projections.
    echo json_encode(array_intersect_key($names['fr'], $eligible['fr'], $eligible['en']), JSON_THROW_ON_ERROR | JSON_UNESCAPED_UNICODE);
    exit;
}
$proposal = AddressChange::propose($state, $applied, false);
foreach (['fr','en'] as $lang) {
    $plans[$lang] = array_column($proposal['report'][$lang], null, 'id');
}
$rows = [];
foreach (array_intersect_key($names['fr'], $eligible['fr'], $eligible['en']) as $key => $record) {
    $reasons = [];
    $paths = [];
    $evidence = [];
    foreach (['fr','en'] as $lang) {
        $entry = $plans[$lang][$key] ?? [];
        $paths[$lang] = $entry['from'] ?? '';
        $detail = $entry['detail'] ?? '';
        $reason = $entry['reason'] ?? 'missing';
        $reasons[] = match (true) {
            str_contains($detail, 'length') => 'length',
            $reason === 'unchanged' => $detail ?: 'clear',
            $reason === 'insufficient' => $detail ?: 'missing',
            default => $reason,
        };
        $evidence[$lang] = $names[$lang][$key] ?? null;
    }
    $reason = 'clear';
    foreach ($reasons as $value) {
        if ($value !== 'clear' && ($reason === 'clear' || $reason === 'unregistered-type')) {
            $reason = $value;
        }
    }
    $rows[] = ['id'=>(string)$key,'title'=>$record['title'],'reason'=>$reason,'languages'=>$reasons,'verified'=>false,
        'seal'=>hash('sha256', serialize([$paths,$evidence,$reasons]))] + $paths;
}
echo json_encode(['edition'=>basename(InstalledCatalogue::path()),'observed'=>time(),'rows'=>$rows],
    JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR);

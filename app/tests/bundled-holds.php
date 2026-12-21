<?php

declare(strict_types=1);

use App\PrivateV1\{Application, ArticleOverlay, BundledKnowledge, PageAdmission, ProjectArticle, Reconsider};

require dirname(__DIR__) . '/vendor/autoload.php';

$state = [];
ProjectArticle::install($state, 'test');
$bundle = BundledKnowledge::read();
$record = array_values(array_filter($bundle,
    static fn(array $item) => str_starts_with($item['article']['title'], 'Denali')))[0]['article'];
$id = $record['id'];
$source = $record['sources'][0];
assert(str_starts_with($source['url'], 'https://'));
$apply = static function (bool $publish, bool $reference = false) use (&$state, $id, $source): void {
    $actor = ['id'=>'test','role'=>'founder'];
    $input = ['id'=>$id, 'published'=>$publish, 'version'=>$state['version'], 'reason'=>'Check recovery',
        'requestId'=>sprintf('00000000-0000-0000-0000-%012d', $state['version'])];
    if ($reference) {
        $input['sourceId'] = $source['id'];
    }
    $result = Reconsider::apply($state, $input, $actor);
    assert(Reconsider::apply($state, $input, $actor) === $result);
    assert(!isset($state['catalog'][$id]));
};
$visible = static function () use (&$state, $id): bool {
    $view = Application::merge($state, []);
    return isset(PageAdmission::catalog($view)[$id]) && ArticleOverlay::origin($view, $id) !== null;
};
assert($visible());
$apply(false, true);
assert(PageAdmission::heldUrl($state, $source['url']));
assert(!$visible());
$apply(true, true);
assert($visible());
$apply(false);
assert(!$visible());
$apply(true);
assert($visible());
$state = Reconsider::onRestore($state);
assert(!array_intersect_key(Application::merge($state, [])['catalog'], $bundle));
assert(!$visible());
$apply(true);
assert($visible());
assert(count(array_intersect_key(Application::merge($state, [])['catalog'], $bundle)) === 1);

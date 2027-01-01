<?php

declare(strict_types=1);

spl_autoload_register(static function (string $class): void {
    if (str_starts_with($class, 'App\\PrivateV1\\')) {
        require dirname(__DIR__) . '/src/' . str_replace('\\', '/', substr($class, 4)) . '.php';
    }
});

function slugExpect(bool $ok, string $test): void
{
    if (!$ok) {
        throw new RuntimeException($test);
    }
}

function slugExample(): array
{
    $policy = ['read'=>true, 'reference'=>true, 'quote'=>false, 'export'=>true, 'revoked'=>false, 'attribution'=>'Synthetic'];
    $definition = json_decode(file_get_contents(dirname(__DIR__).'/manual/slug-types.json'), true, 32, JSON_THROW_ON_ERROR);
    $source = ['title'=>'Synthetic reference', 'locator'=>'Entry 1', 'url'=>'https://example.invalid/test',
        'edition'=>str_repeat('1', 64), 'policy'=>$policy];
    $subject = [
        'id'=>'one', 'title'=>'Athéna', 'type'=>'Déesse', 'kind'=>'subject', 'slug'=>'old-one',
        'published'=>true, 'allowed'=>true, 'lang'=>'fr', 'revision'=>1, 'policy'=>$policy,
        'lead'=>'Notice de test.', 'leadRefs'=>['main'], 'sections'=>[], 'relations'=>[],
        'sources'=>[['id'=>'main']+$source, ['id'=>'addition','researchCase'=>'addition']+$source],
        'facts'=>[['id'=>'identity.tradition', 'label'=>'Tradition', 'status'=>'documented',
            'value'=>'Hellas', 'reason'=>'', 'refs'=>['addition']]],
    ];
    return ['catalog'=>['one'=>$subject], 'legacyPaths'=>['old-one'=>'one'],
        'slugRules'=>[['revision'=>1, 'reason'=>$definition['reason'], 'types'=>$definition['types']]]];
}

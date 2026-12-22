<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DomainException;

/** One edition of the project article, delivered with the software. */
final class ProjectArticle
{
    private const SOURCE = 'https://github.com/Sowapps/omniscenda/blob/5258e3dffa0a0bd0eee7ba2b35eebb20ee792167/';

    public static function record(): array
    {
        $bytes = file_get_contents(dirname(__DIR__, 2) . '/catalogue/omniscenda.json');
        if ($bytes === false) {
            throw new DomainException('Missing project article.');
        }
        $data = json_decode($bytes, true, 16, JSON_THROW_ON_ERROR);
        $id = $data['id'];
        $digest = hash('sha256', $bytes);
        $policy = ['read'=>true, 'reference'=>true, 'quote'=>false, 'export'=>false,
            'attribution'=>'Omniscenda', 'revoked'=>false];
        $variants = [];
        $localized = static function (string $key, array $pair) use (&$variants): string {
            $variants[$key] = [['lang'=>'en', 'revision'=>1, 'text'=>$pair[1], 'reviewed'=>true]];
            return $pair[0];
        };
        $sources = $sections = $facts = [];
        foreach ($data['sources'] as $key => $path) {
            $sources[] = ['id'=>$key, 'title'=>'Omniscenda · ' . $path, 'url'=>self::SOURCE . $path,
                'locator'=>$path, 'policy'=>$policy];
        }
        foreach ($data['sections'] as $section) {
            $key = Visitor::sectionKey(['heading'=>$section['heading'][0], 'text'=>$section['text'][0]]);
            $sections[] = ['heading'=>$localized("$key.heading", $section['heading']),
                'text'=>$localized("$key.text", $section['text']), 'refs'=>$section['refs']];
        }
        foreach ($data['facts'] as $fact) {
            $fact['label'] = $localized('fact.' . $fact['id'] . '.label', $fact['label']);
            $facts[] = $fact + ['status'=>'documented', 'reason'=>''];
        }
        return [
            'id'=>$id, 'slug'=>Subject::slug($data['title'], $id),
            'title'=>$localized('title', [$data['title'], $data['title']]),
            'kind'=>'subject', 'type'=>$localized('type', $data['type']), 'lang'=>'fr',
            'lead'=>$localized('lead', $data['lead']), 'leadRefs'=>['project','reader'],
            'revision'=>1, 'published'=>true, 'allowed'=>true, 'policy'=>$policy,
            'sections'=>$sections, 'facts'=>$facts, 'relations'=>[], 'sources'=>$sources,
            'variants'=>$variants, 'evidenceDigest'=>$digest,
        ];
    }

    public static function install(array &$state, string $actor): array
    {
        $record = self::record();
        $id = $record['id'];
        $digest = $record['evidenceDigest'];
        if (array_key_exists($id, $state['catalog'] ?? [])) {
            return ['id'=>$id, 'status'=>'preserved'];
        }
        $state['catalog'][$id] = $record;
        $state['catalogVersion'] ??= 1;
        // Adding a bundled article must not recompute paths for unrelated records.
        $addition = [
            'catalog'=>[$id=>$state['catalog'][$id]],
            'pageRegistry'=>$state['pageRegistry'] ?? [],
            'legacyPaths'=>$state['legacyPaths'] ?? [],
        ];
        PageLibrary::reserve($addition);
        $state['pageRegistry'] = $addition['pageRegistry'];
        $state['legacyPaths'] = $addition['legacyPaths'];
        foreach (['fr','en'] as $lang) {
            $article = PageLibrary::build($state, $lang, false)['pages'][$id]['technical'] ?? [];
            if (count($article['sections'] ?? []) !== count($record['sections'])
                || count($article['facts'] ?? []) !== count($record['facts'])
                || count($article['sources'] ?? []) !== count($record['sources'])) {
                throw new DomainException('Incomplete project article or unavailable sources.');
            }
        }
        $state['version'] = ($state['version'] ?? 0) + 1;
        $state['history'][] = ['version'=>$state['version'], 'actor'=>$actor, 'role'=>'founder',
            'op'=>'import', 'id'=>$id, 'revision'=>1, 'status'=>'imported', 'at'=>gmdate(DATE_ATOM),
            'reason'=>'Bundled project article', 'digest'=>$digest];
        return ['id'=>$id, 'status'=>'installed'];
    }
}

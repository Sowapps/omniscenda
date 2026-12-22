<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DomainException;
use JsonException;

/** Markdown is a reading view of an exact installed revision. Never serve a repository path. */
final class WikiMarkdown
{
    private const ROOT = __DIR__ . '/../../catalogue/markdown';

    /** Run under the edition lock and the same rights window as the normal page builder. */
    public static function grants(array $state, array $pages, string $locale, ?array $bundle = null): array
    {
        if (!isset($state['catalog']['omniscenda']) || !is_dir(self::ROOT)) {
            return [];
        }
        $bundle ??= BundledKnowledge::read();
        $project = ProjectArticle::record();
        $bundle['omniscenda'] = ['article'=>$project, 'versions'=>[], 'digest'=>$project['evidenceDigest']];
        $allowed = [];
        foreach ($bundle as $id=>$item) {
            $head = $item['article'];
            $visible = $pages[$id]['technical'] ?? null;
            if (!$visible || ($state['catalog'][$id] ?? null) !== $head
                || ($state['catalogVersions'][$id] ?? []) !== $item['versions']
                || !self::complete($head, $visible)) {
                continue;
            }
            $versions = [$head['revision']=>true];
            foreach ($item['versions'] as $old) {
                $number = $old['revision'];
                try {
                    $history = ReadingHistory::read($state, $locale, $id, $number, $number);
                    if (self::complete($old, $history['article'])) {
                        $versions[$number] = true;
                    }
                } catch (DomainException) {
                    // A historical record can remain in the archive after reader access ends.
                }
            }
            $allowed[$id] = ['digest'=>$item['digest'], 'revisions'=>$versions];
        }
        return $allowed;
    }

    private static function complete(array $source, array $visible): bool
    {
        if ($source['revision'] !== $visible['revision'] || $visible['lead'] === '') {
            return false;
        }
        foreach (['facts', 'sections', 'sources'] as $key) {
            if (count($visible[$key]) !== count($source[$key])) {
                return false;
            }
        }
        // Readers also see incoming links. Check the original outgoing set independently.
        foreach ($source['relations'] as $edge) {
            foreach ($visible['relations'] as $link) {
                if ($edge['target'] === $link['target'] && $edge['kind'] === $link['kind']) {
                    continue 2;
                }
            }
            return false;
        }
        return true;
    }

    private static function bytes(string $name): ?string
    {
        $path = self::ROOT . '/' . $name;
        if (is_link(self::ROOT) || is_link($path) || !is_file($path)) {
            return null;
        }
        $data = @file_get_contents($path);
        return is_string($data) ? $data : null;
    }

    /** The caller resolves the supplied ID through the authorized page registry first. */
    public static function view(array $library, string $id, string $locale, ?string $mode, array $query): ?array
    {
        $grant = $library['markdown'][$id] ?? null;
        $head = $library['pages'][$id]['technical']['revision'] ?? null;
        $number = (int)($query['revision'] ?? $head);
        if (!isset($grant['revisions'][$number]) || !preg_match('/\A[a-z0-9-]+\z/D', $id)) {
            return null;
        }
        try {
            $index = json_decode(self::bytes('index.json') ?? '', true, 16, JSON_THROW_ON_ERROR);
        } catch (JsonException) {
            return null;
        }
        $item = $index[$id] ?? null;
        if (($item['digest'] ?? null) !== $grant['digest']) {
            return null;
        }
        $family = substr($locale, 0, 2);
        $documents = $item['documents'][$number] ?? [];
        $lang = isset($documents[$family]) ? $family : ($family === 'fr' ? 'en' : 'fr');
        $doc = $documents[$lang] ?? null;
        if (!is_array($doc) || !is_array($doc['links'] ?? null)) {
            return null;
        }
        $source = self::bytes("$id.$number.$lang.md");
        if ($source === null || hash('sha256', $source) !== ($doc['sha256'] ?? null)) {
            return null;
        }
        $base = explode('?', $library['urls'][$id], 2)[0];
        $links = [];
        foreach ($doc['links'] as $relative=>$target) {
            if (!is_array($target) || !is_string($target[0] ?? null)) {
                return null;
            }
            $type = $target[0];
            $other = $target[1] ?? $id;
            if (!is_string($other) || !isset($library['urls'][$other], $library['markdown'][$other])) {
                return null;
            }
            $url = explode('?', $library['urls'][$other], 2)[0];
            $links[$relative] = match ($type) {
                'catalogue' => PagePaths::withLanguage("/$family/wiki/", $locale),
                'article' => PagePaths::withLanguage($url, $locale),
                'history' => PagePaths::withLanguage("/$family/history/" . rawurlencode($other), $locale),
                'technical' => PagePaths::withLanguage($url . '/technical', $locale),
                'revision' => isset($grant['revisions'][$target[2] ?? 0])
                    ? PagePaths::withLanguage($url . '/markdown', $locale, ['revision'=>$target[2]]) : null,
                default => null,
            };
        }
        return [
            'mode'=>$mode, 'source'=>$source, 'lang'=>$lang, 'revision'=>$number, 'links'=>$links,
            'formatted'=>PagePaths::withLanguage($base . '/markdown', $locale, $query),
            'raw'=>PagePaths::withLanguage($base . '/markdown/raw', $locale, $query),
        ];
    }
}

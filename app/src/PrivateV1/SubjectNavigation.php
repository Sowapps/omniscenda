<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DomainException;
use Symfony\Component\HttpFoundation\Response;

/** A public subject has one permanent address. The edition alone determines what is readable. */
final class SubjectNavigation
{
    public static function row(string $id): array
    {
        if (!preg_match('/\A(?:article|subject)-[0-9a-f]{24}\z/', $id)) {
            return [];
        }
        $file = InstalledCatalogue::path() . '/navigation/' . substr($id, -2) . '.json';
        if (!is_file($file)) {
            return [];
        }
        $row = json_decode((string)file_get_contents($file), true, 16)[$id] ?? null;
        return is_array($row) ? $row : [];
    }

    private static function escape(string $str): string
    {
        return htmlspecialchars($str, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
    }

    private static function link(string $url, string $title): string
    {
        return '<a href="' . self::escape($url) . '">' . self::escape($title) . '</a>';
    }

    private static function visible(array $item, array $urls): bool
    {
        if (isset($item['target'])) {
            return isset($urls[$item['target']]);
        }
        return !empty($item['incoming']) && array_intersect_key($urls, array_flip($item['incoming']));
    }

    public static function serve(string $id, array $urls, string $lang, string $requested): Response
    {
        $item = self::row($id);
        if (!self::visible($item, $urls)) {
            throw new DomainException('Missing.', 404);
        }
        if (isset($item['target'])) {
            return new Response('', 302, ['Location'=>$urls[$item['target']], 'Cache-Control'=>'private, no-store']);
        }
        $other = $lang === 'fr' ? 'en' : 'fr';
        return new Response(WikiHtml::render(null, $urls, $lang, '', [], [
            'contentLanguage'=>$requested, 'kind'=>'subject', 'detail'=>$item,
            'alternate'=>"/$other/sujet/$id",
        ]), 200, ['X-Robots-Tag'=>'noindex', 'Cache-Control'=>'private, no-store']);
    }

    public static function pending(array $item, array $urls, bool $fr): string
    {
        $html = '<article><header class="article-header"><h1>' . self::escape($item['title']) . '</h1>'
            . '<p class="identity-type">' . ($fr ? 'Fiche à venir' : 'Not yet published') . '</p></header>'
            . '<p>' . ($fr ? 'Cette fiche n’est pas encore rédigée.' : 'This knowledge has not been written yet.')
            . '</p><h2>' . ($fr ? 'Fiches qui en parlent' : 'Mentioned by') . '</h2><ul>';
        foreach ($item['incoming'] as $key) {
            if (isset($urls[$key]) && ($source = self::row($key))) {
                $html .= '<li>' . self::link($urls[$key], $source['title']) . '</li>';
            }
        }
        return $html . '</ul></article>';
    }

    public static function urls(array $row, array $urls, string $lang): array
    {
        foreach ($row['related'] ?? [] as $ref) {
            $id = $ref['id'];
            $item = self::row($id);
            if (self::visible($item, $urls)) {
                $urls[$id] = "/$lang/sujet/$id";
            }
        }
        return $urls;
    }

    public static function location(array $row, string $lang): string
    {
        if (!$row) {
            return '';
        }
        $html = '<nav class="page-location" aria-label="Catalogue"><ol><li>'
            . self::link("/$lang/wiki/", $lang === 'fr' ? 'Catalogue' : 'Catalog') . '</li>';
        foreach ($row['path'] as $label) {
            $html .= '<li lang="fr">' . self::escape($label) . '</li>';
        }
        return $html . '</ol></nav>';
    }

    public static function ancestry(array $row, array $urls, string $lang): string
    {
        if (!$row) {
            return '';
        }
        $fr = $lang === 'fr';
        $unknown = $fr ? 'Ascendance inconnue' : 'Earlier ancestry unknown';
        $root = $fr ? 'Racine' : 'Root';
        $paths = [];
        $queue = [];
        foreach ($row['parents'] as $parent) {
            $queue[] = [$parent, [], []];
        }
        while ($queue) {
            [$id, $path, $seen] = array_pop($queue);
            $item = self::row($id);
            if (self::visible($item, $urls)) {
                $urls[$id] = "/$lang/sujet/$id";
            }
            if (!$item || !isset($urls[$id])) {
                if ($path) {
                    array_unshift($path, $unknown);
                    $paths[] = $path;
                }
                continue;
            }
            $link = self::link($urls[$id], $item['title']);
            if (isset($item['incoming']) && !isset($item['target'])) {
                $link .= $fr ? ' (fiche à venir)' : ' (not yet published)';
            }
            array_unshift($path, $link);
            if (empty($item['parents']) || isset($seen[$id])) {
                array_unshift($path, !empty($item['root']) ? $root : $unknown);
                $paths[] = $path;
                continue;
            }
            $seen[$id] = true;
            foreach ($item['parents'] as $parent) {
                $queue[] = [$parent, $path, $seen];
            }
        }
        $html = '<div class="subject-parents">';
        if (!$paths) {
            $html .= $row['root'] ? ($fr ? 'Sujet sans parent.' : 'Top-level subject.')
                : ($fr ? 'Aucun parent établi.' : 'No parent established.');
        } else {
            $html .= ($fr ? (count($paths) === 1 ? 'Sujet parent' : 'Sujets parents') : 'Broader subjects') . ' · <ul>';
            foreach ($paths as $path) {
                $html .= '<li>' . implode(' › ', $path) . '</li>';
            }
            $html .= '</ul>';
        }
        return $html . '</div>';
    }

    public static function related(array $row, array $urls, string $lang): string
    {
        $items = '';
        foreach ($row['related'] ?? [] as $ref) {
            $id = $ref['id'];
            if (isset($urls[$id]) && ($subject = self::row($id))) {
                $name = $ref['name'] ?: $subject['title'];
                $items .= '<li>' . self::link($urls[$id], $name)
                    . (isset($subject['target']) ? '' : ($lang === 'fr' ? ' (fiche à venir)' : ' (not yet published)')) . '</li>';
            }
        }
        return $items;
    }
}

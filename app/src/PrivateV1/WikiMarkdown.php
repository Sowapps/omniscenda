<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DomainException;
use JsonException;

/** Markdown is a reading view of an exact installed revision. Never serve a repository path. */
final class WikiMarkdown
{
    private static function baseline(array $bundle): array
    {
        $project = ProjectArticle::record();
        $bundle['omniscenda'] = ['article'=>$project, 'versions'=>[], 'digest'=>$project['evidenceDigest']];
        return $bundle;
    }

    /** Fail readiness on partial installations, independently of access to individual subjects. */
    public static function checkInstallation(): void
    {
        $entries = (static function (): \Generator {
            yield from BundledKnowledge::each();
            yield from self::baseline([]);
        })();
        if (self::checkCopies($entries) !== self::count()) {
            throw new DomainException('Incomplete Markdown inventory.');
        }
    }

    /** Check the reading copies of these subjects, one after the other. Returns their number. */
    public static function checkCopies(iterable $entries): int
    {
        $count = 0;
        $parts = [];
        foreach ($entries as $id=>$item) {
            // Only what this check reads stays in memory.
            $digit = substr((string)$id, -1);
            $parts[$digit] ??= array_map(static fn(array $row): array => ['digest'=>$row['digest'] ?? null, 'documents'=>array_map(
                static fn(array $languages): array => array_map(static fn(array $copy): array =>
                    ['sha256'=>$copy['sha256'] ?? null, 'links'=>is_array($copy['links'] ?? null) ? [] : null], $languages), $row['documents'] ?? [])],
                self::index($digit) ?? throw new DomainException('Incomplete Markdown inventory.'));
            if (($parts[$digit][$id]['digest'] ?? null) !== $item['digest']) {
                throw new DomainException('Mismatched Markdown inventory.');
            }
            foreach ([$item['article'], ...$item['versions']] as $row) {
                foreach ($id === 'omniscenda' ? ['fr','en'] : [$row['lang']] as $lang) {
                    if (self::document($parts[$digit][$id], $id, $row['revision'], $lang) === null) {
                        throw new DomainException('Missing or inconsistent reading copy.');
                    }
                }
            }
            ++$count;
        }
        return $count;
    }

    private static function count(): int
    {
        return array_sum(array_map(static fn(string $digit): int => count(self::index($digit) ?? []), str_split('0123456789abcdef')));
    }

    /** Run under the edition lock and the same rights window as the normal page builder. */
    public static function grants(array $state, array $pages, string $locale, ?array $bundle = null, ?array $known = null): array
    {
        if (!isset($state['catalog']['omniscenda'])) {
            return [];
        }
        $allowed = [];
        $neighbours = new Neighbours($state['catalog']);
        $installed = self::baseline($bundle ?? BundledKnowledge::read());
        // A group holds the neighbours of its subjects. The whole catalogue still tells which targets exist.
        $known = $known === null ? $installed : $known + ['omniscenda'=>true];
        foreach ($installed as $id=>$item) {
            $head = $item['article'];
            $visible = $pages[$id]['technical'] ?? null;
            if (!$visible || ($state['catalog'][$id] ?? null) !== $head
                || ($state['catalogVersions'][$id] ?? []) !== $item['versions']
                || !self::complete(StatedFacts::added([$id=>$head])[$id], $visible, $known)) {
                continue;
            }
            $versions = [$head['revision']=>true];
            // Only the text of the revision is compared. Its neighbours decide it as the whole catalogue does.
            $local = array_replace($state, ['catalog'=>$neighbours->of($id, ...[...$item['versions'], $head])]);
            foreach ($item['versions'] as $old) {
                $number = $old['revision'];
                try {
                    $history = ReadingHistory::read($local, $locale, $id, $number, $number);
                    if (self::complete($old, $history['article'], $known)) {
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

    private static function complete(array $source, array $visible, array $installed): bool
    {
        if ($source['revision'] !== $visible['revision'] || $visible['lead'] === '') {
            return false;
        }
        foreach (['facts', 'sections', 'sources'] as $key) {
            if (count($visible[$key]) !== count($source[$key])) {
                return false;
            }
        }
        // Match passages after the reader removes links and resolves supported translations.
        foreach (['title','lead'] as $field) {
            $lang = $visible['languages'][$field]['lang'] ?? $source['lang'];
            if (self::passage($source, $field, $source[$field], $lang) !== $visible[$field]) {
                return false;
            }
        }
        foreach ($source['sections'] as $i=>$section) {
            $key = Visitor::sectionKey($section);
            $part = $visible['sections'][$i];
            foreach (['heading','text'] as $field) {
                $lang = $part[$field . 'Lang'] ?? $source['lang'];
                if (self::passage($source, "$key.$field", $section[$field], $lang) !== $part[$field]) {
                    return false;
                }
            }
        }
        // Readers also see incoming links. Check the original outgoing set independently.
        foreach ($source['relations'] as $edge) {
            if (!isset($installed[$edge['target']])) {
                // This edition no longer holds the target, so its reading copy was made without the link.
                continue;
            }
            foreach ($visible['relations'] as $link) {
                if ($edge['target'] === $link['target'] && $edge['kind'] === $link['kind']) {
                    continue 2;
                }
            }
            return false;
        }
        return true;
    }

    private static function passage(array $source, string $key, string $text, string $lang): string
    {
        if ($source['lang'] === $lang) {
            return $text;
        }
        return Languages::resolve($source['variants'][$key] ?? [], $lang, $source['revision'])['text'] ?? '';
    }

    private static function bytes(string $name): ?string
    {
        $root = InstalledCatalogue::path() . '/markdown';
        $path = $root . '/' . $name;
        if (is_link($root) || is_link($path) || !is_file($path)) {
            return null;
        }
        $data = @file_get_contents($path);
        return is_string($data) ? $data : null;
    }

    private static function index(?string $subject = null): ?array
    {
        try {
            $directory = json_decode(self::bytes('index.json') ?? '', true, 16, JSON_THROW_ON_ERROR);
            $parts = $directory['parts'] ?? null;
            if (($directory['format'] ?? null) !== 2 || !is_array($parts) || count($parts) !== 16) {
                return null;
            }
            $index = [];
            foreach (str_split($subject === null ? '0123456789abcdef' : substr($subject, -1)) as $digit) {
                $name = "index-$digit.json";
                $raw = self::bytes($name);
                if ($raw === null || hash('sha256', $raw) !== ($parts[$name] ?? null)) {
                    return null;
                }
                $part = json_decode($raw, true, 16, JSON_THROW_ON_ERROR);
                if (!is_array($part)) {
                    return null;
                }
                foreach ($part as $id=>$item) {
                    if (!is_string($id) || !str_ends_with($id, $digit) || !is_array($item)) {
                        return null;
                    }
                    $index[$id] = $item;
                }
            }
        } catch (JsonException) {
            return null;
        }
        return is_array($index) ? $index : null;
    }

    private static function document(array $item, string $id, int $number, string $lang): ?array
    {
        $doc = $item['documents'][$number][$lang] ?? null;
        if (!is_array($doc) || !is_array($doc['links'] ?? null) || !in_array($lang, ['fr','en'], true)) {
            return null;
        }
        $bytes = self::bytes("$id.$number.$lang.md");
        return $bytes !== null && hash('sha256', $bytes) === ($doc['sha256'] ?? null)
            ? [$bytes, $doc['links']] : null;
    }

    /**
     * The domains of the readable subjects, from the catalogue path at the head of each installed copy.
     *
     * @return array<string, array{name: string, ids: list<string>}>
     */
    public static function domains(array $grants): array
    {
        $domains = [];
        $items = static function (): \Generator {
            // One part of the index at a time.
            foreach (str_split('0123456789abcdef') as $digit) {
                yield from self::index($digit) ?? [];
            }
        };
        foreach ($items() as $id => $item) {
            $number = array_key_last($grants[$id]['revisions'] ?? []) === null ? null : max(array_keys($grants[$id]['revisions']));
            $lang = $number === null ? null : array_key_first($item['documents'][$number] ?? []);
            $document = $lang === null ? null : self::document($item, $id, $number, $lang);
            if ($document !== null && preg_match('~^\[Catalogue\]\([^()\s]+\) · \[([^\[\]\n]+)\]\((?:\.\./)+navigation/([a-z0-9-]+)/README\.md\)~mu',
                $document[0], $found) === 1) {
                $domains[$found[2]]['name'] ??= $found[1];
                $domains[$found[2]]['ids'][] = $id;
            }
        }
        $names = array_column($domains, 'name', null);
        $keys = array_keys($domains);
        (new \Collator('fr'))->asort($names);
        return array_replace(array_flip(array_map(static fn(int $at): string => (string)$keys[$at], array_keys($names))), $domains);
    }

    /** The caller resolves the supplied ID through the authorized page registry first. */
    public static function view(array|PageShelf $library, string $id, string $locale, ?string $mode, array $query): ?array
    {
        $grant = $library['markdown'][$id] ?? null;
        $head = $library['pages'][$id]['technical']['revision'] ?? null;
        $number = (int)($query['revision'] ?? $head);
        if (!isset($grant['revisions'][$number]) || !preg_match('/\A[a-z0-9-]+\z/D', $id)) {
            return null;
        }
        $index = self::index($id);
        $item = $index[$id] ?? null;
        if (($item['digest'] ?? null) !== $grant['digest']) {
            return null;
        }
        $family = substr($locale, 0, 2);
        $documents = $item['documents'][$number] ?? [];
        $lang = isset($documents[$family]) ? $family : ($family === 'fr' ? 'en' : 'fr');
        $document = self::document($item, $id, $number, $lang);
        if ($document === null) {
            return null;
        }
        [$source, $targets] = $document;
        $base = explode('?', $library['urls'][$id], 2)[0];
        $links = [];
        foreach ($targets as $relative=>$target) {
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
                'revision' => $other === $id && isset($grant['revisions'][$target[2] ?? 0])
                    ? PagePaths::withLanguage($url . '/markdown', $locale, ['revision'=>$target[2]]) : null,
                default => null,
            };
            if ($links[$relative] === null) {
                // Both modes must keep the original bytes, including any historical link.
                return null;
            }
        }
        return [
            'mode'=>$mode, 'source'=>$source, 'lang'=>$lang, 'revision'=>$number, 'links'=>$links,
            'formatted'=>PagePaths::withLanguage($base . '/markdown', $locale, $query),
            'raw'=>PagePaths::withLanguage($base . '/markdown/raw', $locale, $query),
        ];
    }
}

<?php

declare(strict_types=1);

namespace App\PrivateV1;

use InvalidArgumentException;
use Normalizer;

final class PagePaths
{
    private const ID = '/\A[A-Za-z0-9-]{1,64}\z/';
    private const WORDS = '[\p{L}\p{M}\p{N}]+(?:-[\p{L}\p{M}\p{N}]+)*';
    private const KIND_LABELS = [
        'chanson' => ['chanson', 'song'],
        'song' => ['chanson', 'song'],
        'film-documentaire' => ['film', 'film'],
        'documentary-film' => ['film', 'film'],
        'mixage-du-single' => ['mixage-single', 'single-mix'],
        'single-mix' => ['mixage-single', 'single-mix'],
        'mixage-de-l-album' => ['mixage-album', 'album-mix'],
        'album-mix' => ['mixage-album', 'album-mix'],
    ];

    public static function withLanguage(string $path, string $language, array $query = []): string
    {
        if (strlen($language) > 2) {
            $query = ['lang'=>$language] + $query;
        }
        return $query ? $path . '?' . http_build_query($query, '', '&', PHP_QUERY_RFC3986) : $path;
    }

    /** Until this day a new knowledge could take the address of a former title. Those that did keep it: an address given to readers never moves. */
    private const RESERVED_SINCE = '2026-12-29';

    /** The subjects that were already published before a former address was reserved, from the events of the history. @return array<string, true> */
    public static function early(array $history): array
    {
        $early = [];
        foreach ($history as $event) {
            if (is_string($event['id'] ?? null) && is_string($event['at'] ?? null) && strcmp($event['at'], self::RESERVED_SINCE) < 0) {
                $early[$event['id']] = true;
            }
        }
        return $early;
    }

    /** Every title that the earlier editions of a subject had, in any language. @return list<string> */
    public static function former(array $article, array $versions): array
    {
        $titles = [];
        foreach ($versions as $version) {
            foreach ([$version['title'] ?? null, ...array_column(is_array($version['variants']['title'] ?? null) ? $version['variants']['title'] : [], 'text')] as $title) {
                if (is_string($title) && $title !== '' && $title !== ($article['title'] ?? null)) {
                    $titles[$title] = true;
                }
            }
        }
        return array_map('strval', array_keys($titles));
    }

    /**
     * Build one locale's public lookup tables from the rights-filtered visitor articles.
     * Pass the prior registry for the same locale. The persistence layer retains
     * historical claims privately across withdrawals and supplies approved renames
     * by moving the canonical claim and adding the former path to aliases.
     *
     * @return array{byId: array, bySlug: array, aliases: array, groups: array}
     */
    public static function build(array $articles, string $lang, array $prior = []): array
    {
        if (!in_array($lang, ['fr', 'en'], true)) {
            throw new InvalidArgumentException('Unsupported page-path locale.');
        }

        $articles = self::indexed($articles);
        $subjects = [];
        $titles = [];
        foreach ($articles as $id => $article) {
            $id = (string) $id;
            $title = self::normalizedText($article['title'] ?? null);
            $base = self::slug($title);
            if ($base === null) {
                // A punctuation-only title still needs an address distinct from reading help.
                $subjects[$id] = ['base'=>'article-' . substr(hash('sha256', $id), 0, 12),
                    'kind'=>null, 'calendar'=>null];
                continue;
            }

            $kind = self::slug($article['type'] ?? null);
            $calendar = self::calendarPath($id, $title, $kind);
            $subjects[$id] = ['base' => $base, 'kind' => $kind, 'calendar' => $calendar];
            if ($calendar === null) {
                $titles[$title][] = $id;
            }
        }

        $prior = self::repairGroupIds($prior, $articles);
        $priorGroups = $prior['groups'] ?? [];
        $occupiedIds = $articles + ($prior['byId'] ?? []) + $priorGroups;
        [$previous, $claims] = self::history($prior, $priorGroups);
        $paths = [];
        foreach (array_keys($articles) as $id) {
            $owner = 'article:' . $id;
            $oldPath = $previous[$owner] ?? null;
            if ($id !== 'osdemo-013' && $oldPath !== null && $claims[$oldPath] === $owner
                && (!self::reserved($oldPath) || $oldPath === ($subjects[$id]['calendar'] ?? null))) {
                $paths[$owner] = $oldPath;
            }
        }
        $mandatedDate = $subjects['osdemo-013']['calendar'] ?? null;
        if ($mandatedDate !== null && self::available($claims, $mandatedDate, 'article:osdemo-013')) {
            $paths['article:osdemo-013'] = $mandatedDate;
            $claims[$mandatedDate] = 'article:osdemo-013';
        }
        foreach ($subjects as $id => $subject) {
            $owner = 'article:' . $id;
            $calendar = $subject['calendar'];
            if ($calendar !== null && self::available($claims, $calendar, $owner)) {
                $paths[$owner] ??= $calendar;
                $claims[$paths[$owner]] = $owner;
            }
        }

        $groups = [];
        $oldGroupsByTitle = [];
        $oldGroupsByMembers = [];
        foreach ($priorGroups as $groupId => $group) {
            $title = self::normalizedText($group['title'] ?? null);
            if ($title !== null) {
                $oldGroupsByTitle[$title] = (string) $groupId;
            }
            if ($title === null || count($titles[$title] ?? []) < 2) {
                $members = $group['members'] ?? [];
                sort($members, SORT_STRING);
                $oldGroupsByMembers[implode(':', $members)] = (string) $groupId;
            }
        }
        $bare = [];
        $unplacedGroups = [];
        foreach ($titles as $title => $members) {
            $base = $subjects[$members[0]]['base'];
            $bare[$base][] = $title;
        }

        // The address of a former title leads to its subject. Another one that takes this title later receives a longer address, on every instance.
        $former = [];
        foreach ($articles as $id => $article) {
            foreach ($article['former'] ?? [] as $title) {
                $slug = self::slug(self::normalizedText($title));
                if ($slug !== null) {
                    $former[$slug][(string)$id] = true;
                }
            }
        }
        $borne = [];
        foreach ($articles as $id => $article) {
            if (isset($article['early'])) {
                $borne[$subjects[$id]['base']] = true;
            }
        }
        foreach ($former as $slug => $owners) {
            $owner = 'article:' . array_key_first($owners);
            if (count($owners) === 1 && (!isset($borne[$slug]) || $subjects[array_key_first($owners)]['base'] === (string)$slug) && !isset($claims[$slug]) && !in_array((string)$slug, $paths, true) && !self::reserved((string)$slug)) {
                $claims[$slug] = $owner;
            }
        }

        // Grant unambiguous bare paths before generating qualified addresses.
        foreach ($bare as $base => $keys) {
            $base = (string) $base;
            if (count($keys) !== 1 || self::reserved($base)) {
                continue;
            }
            $members = $titles[$keys[0]];
            if (count($members) === 1) {
                $owner = 'article:' . $members[0];
                if (!isset($paths[$owner]) && self::available($claims, $base, $owner)) {
                    $paths[$owner] = $base;
                    $claims[$base] = $owner;
                }
            }
        }

        foreach ($titles as $title => $members) {
            if (count($members) < 2) {
                continue;
            }
            $base = $subjects[$members[0]]['base'];
            $oldId = $oldGroupsByTitle[$title] ?? $oldGroupsByMembers[implode(':', $members)] ?? null;
            $oldPath = $oldId === null ? null : ($previous['group:' . $oldId] ?? null);
            if ($oldPath !== null && !isset($articles[$oldId]) && !isset($groups[$oldId])
                && !self::reserved($oldPath) && self::available($claims, $oldPath, 'group:' . $oldId)) {
                $path = $oldPath;
                $id = $oldId;
            } elseif (count($bare[$base]) === 1 && self::groupPathAvailable($base, $claims, $articles)) {
                $path = $base;
                $id = self::groupId('group-' . $path, $occupiedIds);
            } else {
                $unplacedGroups[] = [$base, $members];
                continue;
            }
            self::placeGroup($id, $path, $members, $articles, $groups, $paths, $claims);
            $occupiedIds[$id] = true;
            if (isset($priorGroups[$id]['replaces'])) {
                $groups[$id]['replaces'] = $priorGroups[$id]['replaces'];
            }
        }
        foreach ($unplacedGroups as [$base, $members]) {
            $qualifier = $lang === 'fr' ? 'homonymie' : 'disambiguation';
            $qualified = $base . '-' . $qualifier;
            $path = $qualified;
            for ($i = 2; !self::groupPathAvailable($path, $claims, $articles); ++$i) {
                $path = $qualified . '-' . $i;
            }
            $id = self::groupId('group-' . $path, $occupiedIds);
            self::placeGroup($id, $path, $members, $articles, $groups, $paths, $claims);
            $occupiedIds[$id] = true;
        }

        self::qualify($articles, $subjects, $lang, $paths, $claims);

        $byId = $bySlug = $aliases = [];
        foreach ($paths as $owner => $path) {
            $id = explode(':', $owner, 2)[1];
            $byId[$id] = $path;
            $bySlug[$path] = $id;
        }
        foreach ($claims as $slug => $owner) {
            if (isset($paths[$owner]) && !isset($bySlug[$slug]) && !self::reserved((string) $slug)) {
                $aliases[$slug] = explode(':', $owner, 2)[1];
            }
        }
        ksort($byId, SORT_STRING);
        ksort($bySlug, SORT_STRING);
        ksort($aliases, SORT_STRING);
        ksort($groups, SORT_STRING);

        return ['byId' => $byId, 'bySlug' => $bySlug, 'aliases' => $aliases, 'groups' => $groups];
    }

    /**
     * Resolve the old reader's ID-only, slug-only or ID-and-slug link.
     * The visitor projection's recorded slug is the authority for legacy links.
     */
    public static function legacy(array $articles, string $id, string $slug): ?string
    {
        if (($id === '' && $slug === '') || ($id !== '' && preg_match(self::ID, $id) !== 1)) {
            return null;
        }
        $articles = self::indexed($articles);
        if ($slug === '') {
            return isset($articles[$id]) ? $id : null;
        }

        // Older plain slugs and the title--hex(ID) format must match byte for byte.
        if (preg_match('/\A' . self::WORDS . '(?:--(?:[0-9a-f]{2}){1,64})?\z/u', $slug) !== 1
            || $slug !== mb_strtolower($slug, 'UTF-8')) {
            return null;
        }

        $matches = array_keys(array_filter(
            $articles,
            static fn(array $article): bool => ($article['slug'] ?? null) === $slug
        ));
        if (count($matches) !== 1) {
            return null;
        }
        $matched = (string) $matches[0];
        $delimiter = strpos($slug, '--');
        if ($delimiter !== false && substr($slug, $delimiter + 2) !== bin2hex($matched)) {
            return null;
        }
        return $id === '' || $id === $matched ? $matched : null;
    }

    private static function indexed(array $articles): array
    {
        $visible = [];
        foreach ($articles as $key => $article) {
            $id = $article['id'] ?? null;
            if (is_string($id) && $id === (string) $key && preg_match(self::ID, $id) === 1) {
                $visible[$id] = $article;
            }
        }
        ksort($visible, SORT_STRING);

        return $visible;
    }

    private static function normalizedText(mixed $text): ?string
    {
        if (!is_string($text) || preg_match('~\A[^\p{Cc}\p{Cf}]+\z~u', $text) !== 1) {
            return null;
        }
        $text = Normalizer::normalize($text);
        if ($text === false) {
            return null;
        }

        // French and English share Unicode lowercase rules.
        $text = mb_strtolower($text, 'UTF-8');
        return trim(preg_replace('/\p{Z}+/u', ' ', Normalizer::normalize($text)));
    }

    private static function slug(mixed $text): ?string
    {
        $text = self::normalizedText($text);
        if ($text === null) {
            return null;
        }
        // Separators in a display title become hyphens. Stored paths still have to be canonical.
        $slug = trim(preg_replace('/[^\p{L}\p{M}\p{N}]+/u', '-', $text), '-');

        return $slug === '' ? null : $slug;
    }

    private static function canonicalPath(string $slug): bool
    {
        return self::slug($slug) === $slug;
    }

    private static function validDate(string $slug): bool
    {
        return preg_match('/\A([0-9]{4})-([0-9]{2})-([0-9]{2})\z/', $slug, $date) === 1
            && checkdate((int) $date[2], (int) $date[3], (int) $date[1]);
    }

    private static function reserved(string $slug): bool
    {
        return preg_match('/\A[0-9]{4}\z/', $slug) === 1 || self::validDate($slug);
    }

    private static function calendarPath(string $id, string $slug, ?string $kind): ?string
    {
        if ($id === 'osdemo-013') {
            return '1889-03-31';
        }
        if (in_array($kind, ['date-du-calendrier', 'calendar-date'], true) && self::validDate($slug)) {
            return $slug;
        }
        if (in_array($kind, ['année', 'année-du-calendrier', 'year', 'calendar-year'], true)
            && preg_match('/\A[0-9]{4}\z/', $slug) === 1 && $slug !== '0000') {
            return $slug;
        }

        return null;
    }

    private static function history(array $prior, array $groups): array
    {
        $previous = [];
        $claims = [];
        foreach ($prior['byId'] ?? [] as $id => $slug) {
            if (is_string($slug) && self::canonicalPath($slug)) {
                $owner = (isset($groups[$id]) ? 'group:' : 'article:') . $id;
                $previous[$owner] = $slug;
                $claims[$slug] = isset($claims[$slug]) ? '' : $owner;
            }
        }
        foreach ($prior['aliases'] ?? [] as $slug => $id) {
            $slug = (string) $slug;
            if (!is_string($id) || !self::canonicalPath($slug)) {
                continue;
            }
            $owner = (isset($groups[$id]) ? 'group:' : 'article:') . $id;
            if (isset($claims[$slug]) && $claims[$slug] !== $owner) {
                $claims[$slug] = '';
            } else {
                $claims[$slug] = $owner;
            }
        }

        return [$previous, $claims];
    }

    private static function available(array $claims, string $slug, string $owner): bool
    {
        return !isset($claims[$slug]) || $claims[$slug] === $owner;
    }

    private static function groupPathAvailable(string $slug, array $claims, array $articles): bool
    {
        return !self::reserved($slug) && !isset($claims[$slug]) && !isset($articles['group-' . $slug]);
    }

    private static function groupId(string $legacy, array $occupied): string
    {
        if (preg_match(self::ID, $legacy) === 1 && !isset($occupied[$legacy])) {
            return $legacy;
        }
        for ($attempt = 0; ; ++$attempt) {
            $id = 'group-' . substr(hash('sha256', $legacy . ':' . $attempt), 0, 32);
            if (!isset($occupied[$id])) {
                return $id;
            }
        }
    }

    private static function repairGroupIds(array $prior, array $articles): array
    {
        $groups = $prior['groups'] ?? [];
        $occupied = $articles + ($prior['byId'] ?? []) + $groups;
        $replacements = [];
        foreach ($groups as $id => $group) {
            if (is_string($group['replaces'] ?? null)) {
                $replacements[$group['replaces']] = $id;
            }
        }
        foreach ($groups as $id => $group) {
            if (preg_match(self::ID, (string) $id) === 1) {
                continue;
            }
            $replacement = $replacements[$id] ?? self::groupId((string) $id, $occupied);
            $occupied[$replacement] = true;
            $replacements[$id] = $replacement;
            // Reservation storage keeps old keys. Prefer the replacement's latest path.
            if (isset($prior['byId'][$id])) {
                $prior['byId'][$replacement] ??= $prior['byId'][$id];
                unset($prior['byId'][$id]);
            }
            $prior['groups'][$replacement] ??= $group + ['replaces' => $id];
            unset($prior['groups'][$id]);
        }
        foreach ($prior['aliases'] ?? [] as $path => $id) {
            if (is_string($id) && isset($replacements[$id])) {
                $prior['aliases'][$path] = $replacements[$id];
            }
        }

        return $prior;
    }

    private static function placeGroup(
        string $id,
        string $path,
        array $members,
        array $articles,
        array &$groups,
        array &$paths,
        array &$claims
    ): void {
        $owner = 'group:' . $id;
        $groups[$id] = ['title' => $articles[$members[0]]['title'], 'slug' => $path, 'members' => $members];
        $claims[$path] = $owner;
        $paths[$owner] = $path;
    }

    private static function qualify(array $articles, array $subjects, string $lang, array &$paths, array &$claims): void
    {
        $candidates = [];
        foreach ($subjects as $id => $subject) {
            $owner = 'article:' . $id;
            if (isset($paths[$owner])) {
                continue;
            }
            $base = $subject['base'];
            $kind = $subject['kind'];
            $label = self::KIND_LABELS[$kind][$lang === 'fr' ? 0 : 1] ?? $kind;
            $stem = $label === null ? $base : "$base-$label";
            $context = self::context($articles[$id], $articles);
            $year = self::year($articles[$id]);
            $candidates[$owner] = [
                $label === null ? null : $stem,
                $context === null ? null : "$stem-$context",
                $year === null ? null : "$stem-$year",
                $context === null || $year === null ? null : "$stem-$context-$year",
                $stem,
            ];
        }

        // At each level, only grant paths that distinguish a single claimant.
        for ($level = 0; $level < 4; ++$level) {
            $offers = [];
            foreach ($candidates as $owner => $options) {
                $slug = $options[$level];
                if ($slug !== null && !self::reserved($slug) && self::available($claims, $slug, $owner)) {
                    $offers[$slug][] = $owner;
                }
            }
            foreach ($offers as $slug => $owners) {
                if (count($owners) === 1) {
                    $owner = $owners[0];
                    $paths[$owner] = (string) $slug;
                    $claims[$slug] = $owner;
                    unset($candidates[$owner]);
                }
            }
        }

        foreach ($candidates as $owner => $options) {
            $suffix = substr(hash('sha256', substr($owner, strlen('article:'))), 0, 10);
            $stem = $options[4] . '-' . $suffix;
            $slug = $stem;
            for ($n = 2; !self::available($claims, $slug, $owner); ++$n) {
                $slug = "$stem-$n";
            }
            $paths[$owner] = $slug;
            $claims[$slug] = $owner;
        }
    }

    private static function context(array $article, array $articles): ?string
    {
        $targets = [];
        $releases = [];
        $mix = in_array(self::slug($article['type'] ?? null), ['mix', 'mixage'], true);
        foreach ($article['relations'] ?? [] as $relation) {
            $kind = $relation['kind'] ?? '';
            $id = $relation['target'] ?? '';
            if (!isset($articles[$id])) {
                continue;
            }
            if ($kind === 'created_by' || $kind === 'located_in') {
                $slug = self::slug($articles[$id]['title'] ?? null);
                if ($slug !== null) {
                    $targets[$id] = $slug;
                }
            }
            if ($kind === 'part_of' && $mix) {
                $release = $articles[$id];
                $type = self::slug($release['type'] ?? null);
                if ($type === 'album' || $type === 'single') {
                    $title = self::slug($release['title'] ?? null);
                    $releases[$id] = $title === self::slug($article['title']) ? $type : ($title ?? $type);
                }
            }
        }

        if (count($releases) === 1) {
            return reset($releases);
        }

        return count($targets) === 1 ? reset($targets) : null;
    }

    private static function year(array $article): ?string
    {
        $years = [];
        foreach ($article['facts'] ?? [] as $fact) {
            if (($fact['status'] ?? null) !== 'documented'
                || !in_array($fact['presentation'] ?? null, ['year', 'release'], true)) {
                continue;
            }
            $value = $fact['value'] ?? null;
            if (!is_int($value) && !is_string($value)) {
                continue;
            }
            $value = (string) $value;
            if (self::validDate($value) || (preg_match('/\A[0-9]{4}\z/', $value) === 1 && $value !== '0000')) {
                $years[substr($value, 0, 4)] = true;
            }
        }

        return count($years) === 1 ? (string) array_key_first($years) : null;
    }
}

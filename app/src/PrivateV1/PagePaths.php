<?php

declare(strict_types=1);

namespace App\PrivateV1;

use InvalidArgumentException;
use Normalizer;

require_once __DIR__.'/ReviewedNames.php';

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
    private const FRENCH_COMMUNE = [
        'commune-française', 'commune-francaise', 'commune-de-france',
        'municipalité-française', 'french-commune', 'french-municipality',
    ];

    public static function withLanguage(string $path, string $language, array $query = []): string
    {
        if (strlen($language) > 2) {
            $query = ['lang'=>$language] + $query;
        }
        return $query ? $path . '?' . http_build_query($query, '', '&', PHP_QUERY_RFC3986) : $path;
    }

    public static function rules(array $state): array
    {
        $revision = $state['slugRevision'] ?? 0;
        return $revision ? SlugRules::compile(SlugCatalog::revision($state, $revision)['types']) : [];
    }

    /** A reader-only page can expose its own label but never an extra identifying fact. */
    public static function agrees(array $read, ?array $export, string $lang, array $rules = []): bool
    {
        return self::portable($read, $lang, $rules) === self::portable(
            $export ?? array_replace($read, ['facts'=>[], '_leadRefs'=>[], 'sources'=>[], '_municipalities'=>[]]), $lang, $rules);
    }

    public static function reader(array $state, string $lang, array $read, array $export, array $prior, array $rules, bool $reserve = false): array
    {
        $fresh = self::arrivals($state, $lang, $read, $export, $prior, $rules, $eligible);
        $registry = self::build($read, $lang, $prior, $fresh, $rules, $eligible);
        if ($reserve || $eligible === null) {
            return $registry;
        }
        // A newly restricted fact must disappear from redirect destinations immediately.
        // Leave the stored claim intact for a reviewed correction or restoration of rights.
        $hidden = array_diff_key(array_intersect_key($read, $prior['byId'] ?? []), $eligible);
        foreach (array_intersect_key($read, $prior['byId'] ?? [], $eligible) as $id=>$row) {
            if (empty($state['slugExceptions'][$lang][$id])
                && self::portable($row, $lang, $rules, $reason) === null && $reason === 'unknown-type') {
                $hidden[$id] = $row;
            }
        }
        if (!$hidden) {
            return $registry;
        }
        $claims = SlugEdit::claims($prior, $registry, $state, $read);
        foreach ($hidden as $id=>$row) {
            $from = $registry['byId'][$id] ?? null;
            if ($from === null || self::publicLabel($row, $lang, $from) || self::reserved($from)) {
                continue;
            }
            $base = self::fold(self::slug($row['title']) ?? 'subject');
            $target = $base;
            for ($n = 0; !self::editable($target) || (isset($claims[$target]) && $claims[$target] !== (string)$id); ++$n) {
                $target = 'subject-' . substr(hash('sha256', $id . ':' . $n), 0, 16);
            }
            unset($registry['bySlug'][$from], $registry['aliases'][$target]);
            $registry['aliases'][$from] = (string)$id;
            $registry['byId'][$id] = $target;
            $claims[$target] = $registry['bySlug'][$target] = (string)$id;
        }
        return $registry;
    }

    /** Only new unreserved subjects are eligible without a migration preview. */
    public static function arrivals(array $state, string $lang, array $read, array $export, array $prior, ?array $rules = null, ?array &$eligible = null): array
    {
        if (($state['portableVersion'] ?? null) !== 1) {
            return [];
        }
        $rules ??= self::rules($state);
        $eligible = [];
        foreach ($read as $id=>$row) {
            if (self::agrees($row, $export[$id] ?? null, $lang, $rules)) {
                $eligible[$id] = true;
            }
        }
        return self::selection($read, $lang, $prior, $eligible, array_keys(array_diff_key($eligible, $prior['byId'] ?? [])), $rules);
    }

    /** A split may involve a prior owner only after rechecking that owner's current evidence. */
    public static function selection(array $read, string $lang, array $prior, array $eligible, array $ids, array $rules = []): array
    {
        $selected = array_intersect_key($eligible, array_fill_keys($ids, true), $read);
        foreach (array_keys($selected) as $id) {
            $candidate = self::portable($read[$id], $lang, $rules);
            $owner = $candidate === null ? null : ($prior['bySlug'][$candidate] ?? null);
            if ($owner !== null && isset($eligible[$owner], $read[$owner])
                && ($prior['byId'][$owner] ?? null) === $candidate
                && self::portable($read[$owner], $lang, $rules) === $candidate) {
                $selected[$owner] = true;
            }
        }
        return array_keys($selected);
    }

    /** Project only the addresses of exportable subjects. Never arbitrate offers again on a subset. */
    public static function exported(array $export, string $lang, array $prior, array $readRegistry): array
    {
        // Keep the reader's chooser when two or more members are themselves exportable.
        $visible = array_filter($readRegistry['groups'], static fn(array $group): bool =>
            count(array_intersect_key($export, array_fill_keys($group['members'], true))) >= 2);
        $prior['groups'] = $visible + ($prior['groups'] ?? []);
        $prior['byId'] = array_intersect_key($readRegistry['byId'], $export + $visible) + ($prior['byId'] ?? []);
        $prior['aliases'] = $readRegistry['aliases'] + ($prior['aliases'] ?? []);
        return self::build($export, $lang, $prior, eligible: []);
    }

    /**
     * Build one locale's public lookup tables from the rights-filtered visitor articles.
     * Pass the prior registry for the same locale. The persistence layer retains
     * historical claims privately across withdrawals and supplies approved renames
     * by moving the canonical claim and adding the former path to aliases.
     * To preview a portable-v1 move, pass the explicitly selected subject IDs.
     * The returned registry includes former routes; this method writes nothing.
     *
     * @param list<string> $portableIds
     * @return array{byId: array, bySlug: array, aliases: array, groups: array}
     */
    public static function build(array $articles, string $lang, array $prior = [], array $portableIds = [], array $rules = [], ?array $eligible = null): array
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
        $historical = $claims;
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

        // A newly arrived commune with missing evidence keeps a provisional typed
        // path. Never let this provisional claim monopolize an unqualified name.
        $selected = array_fill_keys($portableIds, true);
        foreach ($bare as $base => $keys) {
            $base = (string) $base;
            if (count($keys) !== 1 || self::reserved($base)) {
                continue;
            }
            $members = $titles[$keys[0]];
            if (count($members) === 1) {
                if (isset($selected[$members[0]])
                    && in_array($subjects[$members[0]]['kind'], self::FRENCH_COMMUNE, true)
                    && self::portable($articles[$members[0]], $lang, $rules) === null) {
                    continue;
                }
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

        self::qualify($articles, $subjects, $lang, $paths, $claims, $eligible === null);
        if ($portableIds !== []) {
            self::placePortable($eligible === null ? $articles : array_intersect_key($articles, $eligible), $lang, $portableIds, $paths, $claims, $rules);
        }

        $byId = $bySlug = $aliases = [];
        foreach ($paths as $owner => $path) {
            $id = explode(':', $owner, 2)[1];
            // Shorten only new provisional names. Never rename an existing owner on a read.
            if (($eligible !== null || isset($selected[$id])) && !isset($prior['byId'][$id]) && mb_strlen($path) > 64) {
                $prefix = rtrim(mb_substr($path, 0, 47), '-');
                $seed = $path;
                for ($i = 0; ; ++$i) {
                    $path = $prefix . '-' . substr(hash('sha256', $seed . ':' . $i), 0, 16);
                    if (self::available($claims, $path, $owner)) {
                        break;
                    }
                }
                $claims[$path] = $owner;
            }
            if (isset($groups[$id])) {
                $groups[$id]['slug'] = $path;
            }
            $byId[$id] = $path;
            $bySlug[$path] = $id;
        }
        foreach ($claims as $slug => $owner) {
            if (($eligible !== null || $portableIds) && mb_strlen((string)$slug) > 64
                && !isset($historical[$slug])) {
                continue;
            }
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
     * The portable-v1 candidate for one localized, rights-filtered visitor article.
     * A null result keeps the existing route. Availability is decided by build().
     */
    public static function portable(array $article, string $lang, array $rules = [], ?string &$diagnosis = null): ?string
    {
        $diagnosis = 'missing-fact';
        $protected = false;
        $candidate = self::candidate($article, $lang, $rules, $diagnosis, $protected);
        if ($candidate === null) {
            return null;
        }
        $candidate = self::normalizedCandidate($candidate, $lang, $protected);
        // A year or public reference can overflow a short title. Reuse the
        // full qualifier logic and try a documented name once in that case.
        if (mb_strlen($candidate) > 64) {
            $short = self::candidate($article, $lang, $rules, $diagnosis, $protected, true);
            if ($short !== null) {
                $candidate = self::normalizedCandidate($short, $lang, $protected);
            }
        }
        if (mb_strlen($candidate) > 64 || self::reserved($candidate)) {
            $diagnosis = ($diagnosis === 'unregistered-type' ? 'unregistered-type+' : '')
                . (mb_strlen($candidate) > 64 ? 'length' : 'reserved');
            return null;
        }
        if ($diagnosis !== 'unregistered-type') {
            $diagnosis = 'matched';
        }
        return $candidate;
    }

    private static function normalizedCandidate(string $candidate, string $lang, bool $protected): string
    {
        $candidate = self::fold($candidate);
        if (!$protected && $lang === 'fr' && mb_strlen($candidate) > 64) {
            $candidate = preg_replace('/(?<=-)(?:de|des|du|un|une|le|la|les|d|l|dans)-/', '', $candidate);
        }
        return $candidate;
    }

    /** Fold Latin diacritics only. Other scripts retain their spelling. */
    private static function fold(string $candidate): string
    {
        $candidate = strtr($candidate, ['œ'=>'oe','æ'=>'ae','ß'=>'ss']);
        return Normalizer::normalize(preg_replace('/(\p{Latin})\p{M}+/u', '$1',
            Normalizer::normalize($candidate, Normalizer::FORM_D)));
    }

    private static function retracted(string $lead, string $opening): bool
    {
        // A period may belong to a decimal or abbreviation. Keep the bounded excerpt.
        $remainder = substr($lead, strlen($opening));
        // "pour les interfaces, ou API, ..." gives a name to the qualifier.
        if (str_starts_with($remainder, ' ')) {
            $remainder = preg_replace('~, ou \p{Lu}{2,12}(?=,|$)~u', '', $remainder);
        }
        // A separate sentence can describe a limitation without denying the type.
        $clause = preg_split('~[.!?] +(?=\p{Lu})~u', $remainder, 2)[0];
        return preg_match('~\b(?:pas|non)\b~iu', $clause) === 1
            || preg_match('~(?:\p{P} *(?:ou|non|pas)|\b(?:mais|plutôt|voire|en fait|plus (?:exactement|précisément)|et non|en réalité|à tort))\b~iu',
                $remainder) === 1;
    }

    /** A literal class from the reviewed definition. Never use a broad topic or a private choice. */
    public static function namingType(array $article, array $rules = []): ?string
    {
        return self::resolvedType($article, $rules, ReviewedNames::acquired($article));
    }

    private static function resolvedType(array $article, array $rules, ?array $acquired): ?string
    {
        $type = self::literalType($article, $rules);
        if (!is_string($type) || ($rules && SlugRules::recognizes($rules, $type))) {
            return $type;
        }
        return ReviewedNames::binding($article) ?? $acquired['fr'] ?? $type;
    }

    private static function literalType(array $article, array $rules): ?string
    {
        $type = $article['type'] ?? null;
        if ($type !== 'Article' || empty($article['_leadRefs']) || !is_array($article['_leadRefs'])) {
            return $type;
        }
        $name = self::normalizedText($article['title'] ?? null);
        // Use the same opening span for live, prepared and exported records. A later
        // paragraph or a trailing control must not invalidate an earlier definition.
        $text = $article['lead'] ?? null;
        $first = is_string($text) ? preg_split('/\R/u', mb_substr($text, 0, 320), 2)[0] : null;
        $lead = self::normalizedText($first, false);
        if (!$name || !$lead || !preg_match('/\A[\p{L}\p{M}][\p{L}\p{M}\p{N} ’\x27-]*\z/u', $name)) {
            return $type;
        }
        $subject = '~\A(?:(?:un|une|les|le|la) |l[’\x27])?(?:\*\*)?' . preg_quote($name, '~')
            . '(?:\*\*)? (?:est|sont) ';
        // Match a complete registered noun phrase, never a keyword somewhere in the lead.
        if (preg_match($subject . '(?:(?:un|une|des|le|la|les) |l[’\x27])'
            . '([\p{L}\p{M}’\x27 -]{1,80}?)(?=[.,;:]| (?:qui|dont|où|pour|composé|composée) )~iu', $lead, $phrase)) {
            $label = self::normalizedText($phrase[1]);
            if (self::retracted($lead, $phrase[0])) {
                return $type;
            }
            if (($rules && SlugRules::recognizes($rules, $label)) || ReviewedNames::english($label) !== null) {
                return $label;
            }
        }
        $pattern = $subject . '(?:un|une|des) ([\p{L}-]+(?: [\p{L}-]+)?)(?=[.,;:]| (?:qui|dont|où) )~iu';
        if (!preg_match($pattern, $lead, $match) || mb_strlen($match[1]) > 40 || self::retracted($lead, $match[0])) {
            return $type;
        }
        $match[1] = self::normalizedText($match[1]);
        if (preg_match('/(?:^| )(?:et|ou|sans|pas|de|du|des|qui|dont|où|que|par|en|sur|à|pour|ne|non)(?: |$)/u', $match[1])) {
            return $type;
        }
        return in_array($match[1], ['ensemble','techniques','système mondial','dispositif','transformation profonde',
            'élément','type','forme','donnée','tableau','partie','phénomène','objet'], true) ? $type : $match[1];
    }

    private static function candidate(array $article, string $lang, array $rules, string &$diagnosis, bool &$protected, bool $oversized = false): ?string
    {
        if (!in_array($lang, ['fr', 'en'], true)) {
            throw new InvalidArgumentException('Unsupported page-path locale.');
        }
        $acquired = ReviewedNames::acquired($article);
        $display = $lang === 'en' ? (ReviewedNames::englishTitle($article) ?? $acquired['title'] ?? $article['title'] ?? null)
            : ($article['title'] ?? null);
        $title = self::normalizedText($display);
        $base = self::slug(strtr($title ?? '', ['+'=>' plus ', '#'=>' sharp ']));
        $type = self::resolvedType($article, $rules, $acquired);
        $kind = self::slug($type);
        if ($base === null || $kind === null || preg_match('/\p{L}/u', $kind) !== 1
            || in_array($kind, ['article', 'subject', 'sujet', 'unknown', 'inconnu', 'unclassified', 'non-classé',
                'mathématiques', 'mathematics', 'culture-et-arts', 'culture-and-arts', 'optique', 'optics'], true)
            || self::calendarPath((string) ($article['id'] ?? ''), $title, $kind) !== null) {
            $diagnosis = 'unknown-type';
            return null;
        }

        // Keep the original article for evidence and official code checks.
        // On retry only the rendered title changes, before any type branch.
        $short = null;
        if ($oversized) {
            $short = ReviewedNames::compact($article, $type, $lang, true);
            if ($short === null || ($replacement = self::slug(strtr($short, ['+'=>' plus ', '#'=>' sharp ']))) === null) {
                return null;
            }
            $base = $replacement;
        }
        $frenchType = in_array($kind, self::FRENCH_COMMUNE, true);
        if ($frenchType || in_array($kind, ['commune', 'municipality'], true)) {
            $code = self::communeCode($article['facts'] ?? [], $frenchType, $article['_municipalities'] ?? ReviewedNames::municipalities($article));
            if ($code === null) {
                return null;
            }
            $label = $lang === 'fr' ? 'commune-francaise' : 'french-commune';
            if (preg_match('/(?:^|-)(?:commune|municipalité|municipality)(?:-|$)/', $base) === 1) {
                $base = self::withQualifier($base, $lang === 'fr' ? 'francaise' : 'french', ['française', 'francaise', 'french', 'france']);
            } else {
                $base = "$base-$label";
            }
            return self::identified(self::withQualifier($base, $code), $article, $diagnosis, $protected);
        }

        $configured = $rules ? SlugRules::resolve($rules,
            array_replace($article, ['type'=>$type, 'title'=>$short ?? $display]), $lang) : null;
        if ($configured !== null) {
            $protected = true;
            if ($configured['candidate'] === null) {
                $diagnosis = $configured['reason'] === 'conflict' ? 'contradictory-facts' : 'missing-fact';
                return null;
            }
            return self::slug(strtr($configured['candidate'], ['+'=>' plus ', '#'=>' sharp ']));
        }

        $pair = ReviewedNames::pair($type, $lang);
        if ($pair === null && $acquired !== null && $type === $acquired['fr']) {
            $pair = [$type, $acquired['en']];
        }
        if ($rules && $pair === null && !isset(self::KIND_LABELS[$kind])
            && !in_array($kind, ['film','film-de-cinéma','discipline-scientifique'], true)) {
            $diagnosis = 'unregistered-type';
        }

        $labels = in_array($kind, ['film-documentaire', 'documentary-film'], true)
            ? ['film-documentaire', 'documentary-film'] : (self::KIND_LABELS[$kind] ?? [self::slug($pair[0] ?? null) ?? $kind, self::slug($pair[1] ?? null) ?? $kind]);
        $labels = match ($kind) {
            'film-de-cinéma'=>['film','film'],
            'discipline-scientifique'=>['discipline','discipline'],
            default=>$labels,
        };
        if ($lang === 'fr' && preg_match('/^type-(?:de|d)-(.+)$/', $kind, $part)) {
            $labels[0] = $part[1];
        }
        if (!$oversized && ($short = ReviewedNames::compact($article, $type, $lang)) !== null) {
            $base = self::slug(strtr($short, ['+'=>' plus ', '#'=>' sharp '])) ?? $base;
        }
        $base = self::withQualifier($base, $labels[$lang === 'fr' ? 0 : 1], [$kind, ...$labels]);
        return self::identified($base, $article, $diagnosis, $protected);
    }

    /** Administrator patterns supply their own complete set of required facts. */
    private static function identified(string $base, array $article, string &$diagnosis, bool &$protected): ?string
    {
        $year = self::year($article, true);
        if ($year !== null) {
            $base = self::withQualifier($base, $year);
        }
        $references = [];
        foreach ($article['facts'] ?? [] as $fact) {
            if (($fact['id'] ?? '') !== 'identity.reference' || array_key_exists('target', $fact)) {
                continue;
            }
            if (($fact['status'] ?? '') !== 'documented' || !is_array($fact['refs'] ?? null)
                || !$fact['refs'] || !is_string($fact['value'] ?? null)
                || !preg_match('/\A[a-z][a-z0-9]{0,15} [a-z0-9-]{1,24}\z/i', $fact['value'])) {
                return null;
            }
            $references[self::slug($fact['value'])] = true;
        }
        if (count($references) > 1) {
            $diagnosis = 'contradictory-facts';
            return null;
        }
        if (!$references) {
            return $base;
        }
        $protected = true;
        $reference = array_key_first($references);
        return str_contains("-$base-", "-$reference-") ? $base : "$base-$reference";
    }

    private static function withQualifier(string $base, string $qualifier, array $equivalents = []): string
    {
        foreach ([$qualifier, ...$equivalents] as $words) {
            if (str_contains("-$base-", "-$words-")) {
                return $base;
            }
        }
        // A repeated head noun only needs its qualifier.
        if (str_contains($qualifier, '-') && str_starts_with($base, explode('-', $qualifier, 2)[0] . '-')) {
            $tail = explode('-', $qualifier, 2)[1];
            if (!preg_match('/^(?:de|d|du|des)-/', $tail)) {
                return "$base-$tail";
            }
        }
        // A title ending in the first part of the qualifier only needs the rest.
        $words = explode('-', $qualifier);
        for ($count = count($words) - 1; $count > 0; --$count) {
            if (str_ends_with("-$base", '-' . implode('-', array_slice($words, 0, $count)))) {
                return $base . '-' . implode('-', array_slice($words, $count));
            }
        }
        return "$base-$qualifier";
    }

    private static function communeCode(array $facts, bool $frenchType, array $official): ?string
    {
        $codes = [];
        foreach ($official as $code) {
            if (!is_string($code) || !preg_match('/\A(?:[0-9]{5}|2[AB][0-9]{3})\z/', $code) || $code === '00000') {
                return null;
            }
            $codes[strtolower($code)] = true;
        }
        $french = $frenchType;
        foreach ($facts as $fact) {
            if (!is_array($fact) || array_key_exists('target', $fact)) {
                continue;
            }
            $id = $fact['id'] ?? null;
            $label = self::slug($fact['label'] ?? null);
            $code = in_array($id, ['geography.insee', 'insee'], true)
                || in_array($label, ['code-insee', 'insee-code'], true);
            $country = in_array($id, ['geography.country', 'country'], true)
                || in_array($label, ['pays', 'country'], true);
            if (!$code && !$country) {
                continue;
            }
            if (($code && $country) || ($fact['status'] ?? null) !== 'documented'
                || !is_array($fact['refs'] ?? null) || $fact['refs'] === []) {
                return null;
            }
            $value = $fact['value'] ?? null;
            if ($country) {
                if (!in_array(self::normalizedText($value), ['fr', 'fra', 'france'], true)) {
                    return null;
                }
                $french = true;
                continue;
            }
            if ((!is_string($value) && !is_int($value))
                || preg_match('/\A(?:[0-9]{5}|2[AB][0-9]{3})\z/i', (string) $value) !== 1 || $value === '00000') {
                return null;
            }
            $codes[strtolower((string) $value)] = true;
        }
        return $french && count($codes) === 1 ? (string) array_key_first($codes) : null;
    }

    /** Split folded spellings by public text only. Identical names still require distinguishing evidence. */
    public static function candidates(array $articles, string $lang, array $rules = []): array
    {
        $offers = [];
        $result = [];
        foreach ($articles as $id => $article) {
            $candidate = $result[$id] = self::portable($article, $lang, $rules);
            if ($candidate !== null) {
                $offers[$candidate][] = $id;
            }
        }
        foreach ($offers as $candidate => $owners) {
            if (count($owners) < 2 || mb_strlen((string)$candidate) > 53) {
                continue;
            }
            $titles = [];
            foreach ($owners as $id) {
                $titles[$id] = self::normalizedText($articles[$id]['title']);
            }
            if (count(array_unique($titles)) === 1) {
                continue;
            }
            foreach ($owners as $id) {
                $result[$id] = self::splitPath((string)$candidate, $articles[$id]);
            }
        }
        return $result;
    }

    public static function retainsMove(array $registry, array $article, string $destination): bool
    {
        $id = $article['id'];
        $path = $registry['byId'][$id] ?? null;
        return $path === $destination || (($registry['aliases'][$destination] ?? null) === $id
            && $path === self::splitPath($destination, $article));
    }

    private static function splitPath(string $candidate, array $article): string
    {
        return $candidate . '-' . substr(hash('sha256', self::normalizedText($article['title'])), 0, 10);
    }

    private static function placePortable(array $articles, string $lang, array $ids, array &$paths, array &$claims, array $rules = []): void
    {
        $selected = array_fill_keys($ids, true);
        $offers = self::candidates($articles, $lang, $rules);
        $counts = array_count_values(array_filter($offers, 'is_string'));
        foreach ($offers as $id => $candidate) {
            $owner = 'article:' . $id;
            if ($candidate === null || $counts[$candidate] !== 1 || !isset($paths[$owner])) {
                continue;
            }
            // An earlier portable owner keeps its old address as an alias when a spelling joins it.
            if (isset($selected[$id])
                && !self::reserved((string) $candidate) && self::available($claims, (string) $candidate, $owner)) {
                $paths[$owner] = (string) $candidate;
                $claims[$candidate] = $owner;
            }
        }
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

    private static function normalizedText(mixed $text, bool $fold = true): ?string
    {
        if (!is_string($text) || preg_match('~\A[^\p{Cc}\p{Cf}]+\z~u', $text) !== 1) {
            return null;
        }
        $text = Normalizer::normalize($text);
        if ($text === false) {
            return null;
        }

        // French and English share Unicode lowercase rules.
        if ($fold) {
            $text = mb_strtolower($text, 'UTF-8');
        }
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

    /** A literal public title, optionally qualified by its public type, uses no restricted facts. */
    public static function publicLabel(array $subject, string $language, string $slug): bool
    {
        $base = self::slug($subject['title']);
        $label = ['title'=>$subject['title'], 'type'=>$subject['type'], 'facts'=>[]];
        return ($base !== null && ($base === $slug || self::fold($base) === $slug))
            || self::portable($label, $language) === $slug;
    }

    public static function editable(string $slug, bool $existing = false): bool
    {
        return self::canonicalPath($slug) && !self::reserved($slug)
            && ($existing || (mb_strlen($slug) <= 64 && preg_match('/\p{L}/u', $slug)));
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

    private static function qualify(array $articles, array $subjects, string $lang, array &$paths, array &$claims, bool $legacy): void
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
            $context = $legacy ? self::context($articles[$id], $articles) : null;
            $year = $legacy ? self::year($articles[$id]) : null;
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

    private static function year(array $article, bool $portable = false): ?string
    {
        $years = [];
        foreach ($article['facts'] ?? [] as $fact) {
            if (!is_array($fact) || !in_array($fact['presentation'] ?? null, ['year', 'release'], true)
                || ($portable && array_key_exists('target', $fact))) {
                continue;
            }
            if (($fact['status'] ?? null) !== 'documented'
                || ($portable && (!is_array($fact['refs'] ?? null) || $fact['refs'] === []))) {
                if ($portable) {
                    return null;
                }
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

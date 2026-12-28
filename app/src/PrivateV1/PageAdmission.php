<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DomainException;
use Normalizer;

final class PageAdmission
{
    /** Call inside the same Store transaction as the private workflow. */
    public static function run(array &$state, string $op, array $input, array $actor): array
    {
        $who = self::field($actor, 'id', 128);
        $role = $actor['role'] ?? null;
        $publisher = in_array($role, ['founder', 'validator'], true);
        $version = $state['version'] ?? 0;
        self::check(is_int($input['version'] ?? null) && $input['version'] >= 0, 'Invalid version.');
        $pid = self::field($input, 'id', 64);
        self::check(preg_match('/\AP[1-9][0-9]*\z/', $pid) === 1, 'Invalid proposal identifier.');

        if ($op === 'preview') {
            self::check(in_array($role, ['author', 'reviewer', 'validator', 'founder'], true),
                'Action outside grant.');
            self::check(!array_diff(array_keys($input), ['id', 'version', 'lang', 'rights']), 'Unexpected field.');
            self::check($input['version'] === $version, 'Stale version. Reload and review the current state.');
            self::check($role !== 'author' || ($state['queue'][$pid]['author'] ?? null) === $who,
                'Proposal unavailable.');

            $lang = $input['lang'] ?? null;
            self::check(in_array($lang, ['fr', 'en'], true), 'Invalid language.');
            $rights = self::rights($input['rights'] ?? null);
            [$row, $article, $decisions] = self::candidate($state, $pid, $lang, $rights);
            $result = [
                'id' => $pid,
                'version' => $version,
                'article' => $article,
                'document' => $row['admission']['document'],
                'decisions' => $decisions,
            ];
            if ($role === 'founder' || ($role === 'validator' && self::delegatedReleaseAllowed($state, $pid))) {
                $token = bin2hex(random_bytes(32));
                $state['admissionPreviews'][$who] = [
                    'token' => $token, 'id' => $pid, 'version' => $version, 'role' => $role,
                    'lang' => $lang, 'rights' => $rights, 'digest' => self::digest([$row, $article]),
                ];
                $result['previewToken'] = $token;
            }
            return $result;
        }

        self::check($op === 'publish' && $publisher, 'Action outside grant.');
        $fields = ['id', 'version', 'requestId', 'previewToken', 'reason'];
        if ($role === 'validator') {
            $fields[] = 'rightsReviewed';
            self::check(($input['rightsReviewed'] ?? null) === true, 'Explicit rights review is required.');
        }
        self::check(!array_diff(array_keys($input), $fields),
            'Unexpected field.');
        $request = strtolower(self::field($input, 'requestId', 36));
        self::check(preg_match('/\A[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\z/', $request) === 1,
            'Invalid request identifier.');
        $token = self::field($input, 'previewToken', 64);
        $reason = self::field($input, 'reason');
        $receipt = "$who/$request";
        $intentFields = [$op, $pid, $input['version'], $token, $reason];
        if ($role === 'validator') {
            $intentFields[] = $role;
        }
        $intent = self::digest($intentFields);
        if (isset($state['receipts'][$receipt])) {
            [$original, $response] = $state['receipts'][$receipt];
            self::check(hash_equals($original, $intent), 'Request identifier already used.');
            return $response;
        }

        self::check($input['version'] === $version, 'Stale version. Reload and review the current state.');
        self::check($version < PHP_INT_MAX, 'Version limit reached.');
        $preview = $state['admissionPreviews'][$who] ?? [];
        self::check(($preview['id'] ?? null) === $pid && ($preview['version'] ?? null) === $version
            && ($preview['role'] ?? 'founder') === $role
            && hash_equals($preview['token'], $token), 'A current preview from your own account is required.');
        [$row, $article] = self::candidate($state, $pid, $preview['lang'], $preview['rights']);
        self::check($role === 'founder' || self::delegatedReleaseAllowed($state, $pid),
            'Existing subject or human decision requires founder review.');
        self::check(hash_equals($preview['digest'], self::digest([$row, $article])),
            'The preview changed. Reload and review again.');

        $id = $row['id'];
        $response = [
            'id' => $id, 'proposal' => $pid, 'mission' => $row['admission']['mission'],
            'revision' => $row['revision'], 'version' => $version + 1, 'status' => 'published',
        ];
        if (isset($state['catalog'][$id])) {
            $state['catalogVersions'][$id][] = $state['catalog'][$id];
        }
        $state['catalog'][$id] = $row;
        $state['version'] = $response['version'];
        $state['history'][] = $response + [
            'op' => 'publish', 'actor' => $who, 'role' => $role, 'reason' => $reason, 'at' => gmdate(DATE_ATOM),
            'decisions' => $row['admission']['decisions'], 'previewDigest' => $preview['digest'], 'rightsReviewed' => true,
        ];
        $state['receipts'][$receipt] = [$intent, $response];
        unset($state['admissionPreviews'][$who]);
        return $response;
    }

    /** Supply this current-catalogue view to Visitor and dependent surfaces. */
    public static function catalog(array $state): array
    {
        $catalog = $state['catalog'] ?? [];
        $holds = self::onlineSourceHolds($state);
        foreach ($catalog as $id => $row) {
            if (!is_array($row)) {
                continue;
            }
            if (isset($row['admission']['research'])
                && ($state['researchRuns'][$row['admission']['research']]['held'] ?? true)) {
                unset($catalog[$id]);
                continue;
            }
            foreach ($row['sources'] ?? [] as $index => $source) {
                if (!isset($holds[self::urlKey($source['url'] ?? '')])) {
                    continue;
                }
                // Only separately cited additions can be pruned without removing the lead.
                if (empty($source['researchCase'])) {
                    unset($catalog[$id]);
                    continue 2;
                }
                $catalog[$id]['sources'][$index]['held'] = true;
            }
            if (!array_key_exists('admission', $row)) {
                continue;
            }

            // Workflow removes a head on withdrawal or source exclusion and changes it on supersession.
            $binding = $row['admission'];
            $pid = $binding['proposal'] ?? null;
            if (!is_string($pid) || !isset($binding['mission'], $binding['recordDigest'], $row['revision'])) {
                unset($catalog[$id]);
                continue;
            }
            $proposal = $state['queue'][$pid] ?? [];
            $record = $proposal['record'] ?? [];
            $base = $binding['recordRevision'] ?? $row['revision'];
            $published = $binding['publishedRevision'] ?? $row['revision'];
            $head = $state['heads'][$id] ?? null;
            $replacement = $state['queue'][$head] ?? [];
            $awaitingRelease = $head !== $pid && ($replacement['priorPublic'] ?? null) === $pid
                && ($replacement['status'] ?? '') === 'approved' && ($proposal['status'] ?? '') === 'superseded'
                && ($replacement['record']['id'] ?? '') === (string)$id
                && ($replacement['mission'] ?? '') === $binding['mission']
                && ($replacement['record']['revision'] ?? -1) === ($state['generation'][$id] ?? null)
                && ($state['generation'][$id] ?? 0) > $base;
            if ((!$awaitingRelease && ($head !== $pid || ($state['generation'][$id] ?? null) !== $base
                    || ($proposal['status'] ?? null) !== 'approved'))
                || !is_int($base) || !is_int($published) || $base < 1 || $base > $published || $published > $row['revision']
                || ($proposal['sourceStatus'] ?? null) !== 'allowed'
                || ($proposal['mission'] ?? null) !== $binding['mission']
                || ($record['id'] ?? null) !== (string) $id
                || ($record['revision'] ?? null) !== $base
                || self::digest($record) !== $binding['recordDigest']
                || self::sourceRestricted($state, $record)) {
                unset($catalog[$id]);
            }
        }
        foreach ($catalog as $id => $row) {
            $required = $row['admission']['requires'] ?? null;
            if ($required !== null && (!isset($catalog[$required]) || !$catalog[$required]['allowed']
                || !$catalog[$required]['published'] || Citations::project($catalog[$required], false) === null)) {
                unset($catalog[$id]);
            }
        }
        return $catalog;
    }

    private static function candidate(array $state, string $pid, string $lang, array $rights): array
    {
        $proposal = $state['queue'][$pid] ?? [];
        $record = $proposal['record'] ?? [];
        $id = $record['id'] ?? '';
        $revision = $record['revision'] ?? null;
        $mission = $proposal['mission'] ?? '';
        self::check(($proposal['id'] ?? null) === $pid && ($proposal['status'] ?? null) === 'approved'
            && ($proposal['sourceStatus'] ?? null) === 'allowed'
            && ($state['heads'][$id] ?? null) === $pid && is_int($revision) && $revision > 0
            && ($state['generation'][$id] ?? null) === $revision, 'A current approved proposal is required.');
        self::check(($state['missions'][$mission]['status'] ?? null) === 'open', 'Mission is not open.');
        $decisions = self::decisions($state['history'], $proposal);

        $old = $state['catalog'][$id] ?? null;
        $source = $record['source'];
        $url = preg_match('/\A(?:https?:|[a-z][a-z0-9+.-]*:\/\/|\/\/)/i', $source) ? $source : '';
        $collected = preg_match('/^sha256:[a-f0-9]{64}$/D', $record['edition']) === 1;
        $title = $url === '' ? "$source · {$record['edition']}" : $record['edition'];
        $locator = $record['locator'];
        if (isset($rights['original'])) {
            self::check($collected && $url === '', 'Only a local collection can supply an original citation.');
            ['title'=>$title, 'url'=>$url, 'locator'=>$locator] = $rights['original'];
            self::check(self::urlKey($url) !== '' && !isset(parse_url($url)['user'])
                && !isset(parse_url($url)['pass']) && filter_var($url, FILTER_VALIDATE_URL),
                'Expected a public HTTP(S) citation without credentials.');
        }
        self::check(!$collected || $url !== '' || empty($state['missions'][$mission]['privateEvidence']),
            'Protected collections require a reviewed original citation.');
        self::check(!self::sourceRestricted($state, $record) && !isset(self::onlineSourceHolds($state)[self::urlKey($url)]),
            'Source is held in the workflow or catalogue.');
        self::check($old === null || (isset($old['admission']) && $old['admission']['proposal'] !== $pid
            && $old['admission']['mission'] === $mission && ($old['admission']['recordRevision'] ?? $old['revision']) < $revision
            && $old['revision'] < PHP_INT_MAX
            && $old['published'] === true && $old['allowed'] === true
            && Citations::project($old, false) !== null), 'Existing release or hold requires separate review.');

        // A reviewed supplement advances only the reader revision. A replacement
        // still needs a newer workflow record and a fresh publication preview.
        $recordRevision = $revision;
        if ($old !== null) {
            $revision = max($revision, $old['revision'] + 1);
        }
        if (!$rights['quote']) {
            foreach (['title', 'description', 'claim'] as $field) {
                self::check(!str_contains($record[$field], $record['quote']),
                    'Proposed public text contains the private quotation without permission.');
            }
        }
        $catalog = self::catalog($state);

        $relation = $record['relation'];
        $relations = $relation === '' ? [] : [['kind' => 'related_to', 'target' => $relation, 'label' => $relation]];
        $policy = [
            'revoked' => false, 'read' => $rights['read'], 'reference' => $rights['reference'],
            'quote' => $rights['quote'], 'export' => $rights['export'],
        ];
        $row = [
            'id' => $id, 'slug' => $old['slug'] ?? Subject::slug($record['title'], $id),
            'title' => $record['title'], 'type' => $lang === 'fr' ? 'Sujet' : 'Subject',
            'lang' => $lang, 'revision' => $revision, 'lead' => $record['description'],
            'kind' => 'subject', 'published' => true, 'allowed' => true,
            'policy' => $policy + ['attribution' => $rights['articleAttribution']],
            'sources' => [[
                'id' => 'source-1', 'title' => $title,
                'url' => $url, 'locator' => $locator,
                'policy' => $policy + ['attribution' => $rights['sourceAttribution']],
            ]],
            'facts' => [
                ['label' => $lang === 'fr' ? 'Information documentée' : 'Documented claim',
                    'value' => $record['claim'], 'status' => 'documented', 'reason' => '', 'refs' => ['source-1']],
            ],
            'sections' => [], 'relations' => $relations,
        ];
        $document = [
            'schema_version' => 1, 'page_id' => 'page-' . $id, 'revision' => $revision, 'purpose' => 'article',
            'subject' => ['provider' => 'knowledge.record', 'id' => $id],
            'title' => ['provider' => 'knowledge.field', 'field' => 'title'],
            'body' => [[
                'key' => 'introduction', 'kind' => 'paragraph',
                'source' => ['provider' => 'knowledge.field', 'field' => 'lead'],
            ]],
        ];
        $row['admission'] = [
            'recordRevision'=>$recordRevision, 'publishedRevision'=>$revision,
            'proposal' => $pid, 'mission' => $mission, 'recordDigest' => self::digest($record),
            'decisions' => $decisions, 'rightsEvidence' => $rights['evidence'], 'document' => $document,
            'captureDate' => $record['date'],
        ];
        if (isset($proposal['research'])) {
            $case = $state['researchRuns'][$proposal['research']] ?? [];
            $ref = $case['reference'] ?? [];
            $item = $case;
            foreach ($case['dependencies'] ?? [] as $child) {
                if ($child['proposal'] === $pid) {
                    $item = $child;
                }
            }
            $draft = $item['draft'] ?? [];
            self::check(($item['proposal'] ?? '') === $pid && ($draft['subject'] ?? '') === $id
                && ($case['status'] ?? '') === 'deferred' && $case['step'] === 'content_decision'
                && ResearchEvidence::allows($ref, 'read') && ResearchEvidence::allows($ref, 'reference')
                && $url === $ref['url'] && $locator === $draft['locator']
                && (!$rights['export'] || ResearchEvidence::allows($ref, 'export')),
                'Research publication requires its current validated edition.');
            $row['type'] = $draft['subject_type'];
            $row['admission']['research'] = $case['id'];
            $row['facts'][0]['label'] = $draft['predicate'];
            $row['facts'][0]['value'] = $draft['claim'];
            if ($relation !== '') {
                $row['relations'][0]['label'] = $case['submitted']['relatedTitle'];
                $row['relations'][0]['kind'] = match ($case['submitted']['role'] ?? '') {
                    'instance_of'=>'instance_of',
                    'written_by','composed_by'=>'created_by',
                    default=>'related_to',
                };
                $row['admission']['requires'] = $relation;
            } elseif (isset($proposal['authority'])) {
                $row['authority'] = $proposal['authority'];
            }
            $row['policy']['expires_at'] = $ref['expires'];
            $row['sources'][0]['title'] = $ref['title'];
            $row['sources'][0]['policy']['expires_at'] = $ref['expires'];
            $row['sources'][0]['publicationCase'] = $case['id'];
            $row['sources'][0]['edition'] = $ref['edition'];
            $row['sources'][0]['retrieved'] = $ref['retrieved'];
            $row['sources'][0]['upstream'] = $ref['upstream'];
        }
        $row['sources'][0]['title'] .= ($lang === 'fr' ? ' · Date du relevé ' : ' · Source capture date ') . $record['date'];
        $row['evidenceDigest'] = self::digest($row);

        $catalog[$id] = $row;
        $article = Subject::resolve(Subject::index(Visitor::project($catalog, $lang, false)), $id);
        self::check($article !== null && count($article['sources']) === 1 && count($article['facts']) === 1
            && $article['lead'] === $row['lead']
            && ($relation === '' || in_array($relation, array_column($article['relations'], 'target'), true)),
            'The release cannot be projected completely. Check citation, text and relation.');
        return [$row, $article, $decisions];
    }

    /** Called only after candidate() has checked the current workflow and source rights. */
    private static function delegatedReleaseAllowed(array $state, string $pid): bool
    {
        $proposal = $state['queue'][$pid];
        $record = $proposal['record'];
        $id = $record['id'];
        if (!Workflow::supported($proposal) || $record['revision'] !== 1 || ($proposal['base'] ?? null) !== 0
            || ($proposal['decidedBy'] ?? null) !== 'validator' || isset($state['protected'][$id])
            || isset($state['catalog'][$id]) || isset($state['catalogVersions'][$id])) {
            return false;
        }
        $identity = ResearchWork::bnfAdmissionIdentity($state, $proposal);
        if (isset($identity['reason'])) {
            return false;
        }
        $title = self::fold($record['title']);
        $source = self::urlKey($record['source']);
        $edition = self::sourceKey($record);
        foreach ($state['catalog'] ?? [] as $row) {
            if (self::fold($row['title'] ?? '') === $title && !ResearchWork::distinctBnfTitle($state, $identity, $row)) {
                return false;
            }
            if (($row['published'] ?? false) !== true || ($row['allowed'] ?? false) !== true) {
                $original = $state['queue'][$row['admission']['proposal'] ?? '']['record'] ?? null;
                if (($original !== null && self::sourceKey($original) === $edition)
                    || ($source !== '' && self::hasHeldReference($row, [$source => true]))) {
                    return false;
                }
            }
        }
        foreach ($state['queue'] as $proposal) {
            $other = $proposal['record'];
            if ($other['id'] !== $id && isset($state['protected'][$other['id']])
                && (self::fold($other['title']) === $title
                    || self::sameEvidenceLocation($record, $other, $source, $edition))) {
                return false;
            }
        }
        foreach ($state['history'] as $event) {
            if (($event['role'] ?? '') !== 'founder') {
                continue;
            }
            if (($event['op'] ?? '') === 'publish') {
                $other = $state['queue'][$event['proposal'] ?? '']['record'] ?? null;
                if ($other !== null && self::sameEvidenceLocation($record, $other, $source, $edition)) {
                    return false;
                }
                continue;
            }
            if (!in_array($event['op'] ?? '', ['changes', 'reject', 'withdraw'], true)) {
                continue;
            }
            $other = $state['queue'][$event['id']]['record'] ?? null;
            if ($other !== null && (self::fold($other['title']) === $title
                || ($source !== '' && self::urlKey($other['source']) === $source)
                || self::sourceKey($other) === $edition)) {
                return false;
            }
        }
        return true;
    }

    private static function sameEvidenceLocation(array $record, array $other, string $url, string $edition): bool
    {
        return self::fold($record['locator']) === self::fold($other['locator'])
            && (($url !== '' && self::urlKey($other['source']) === $url) || self::sourceKey($other) === $edition);
    }

    /** A validator's edition decision must not silently suspend other catalogue entries. */
    public static function checkDelegatedExclusion(array $state, string $edition): void
    {
        $urls = [];
        foreach ($state['queue'] as $proposal) {
            $record = $proposal['record'];
            if (self::sourceKey($record) === $edition) {
                $url = self::urlKey($record['source']);
                if ($url !== '') {
                    $urls[$url] = true;
                }
            }
        }
        foreach ($state['catalog'] ?? [] as $row) {
            if (!self::hasHeldReference($row, $urls)) {
                continue;
            }
            $bound = $state['queue'][$row['admission']['proposal'] ?? '']['record'] ?? null;
            self::check($bound !== null && self::sourceKey($bound) === $edition,
                'Cross-edition exclusion requires founder review.');
        }
    }

    /** A source hold must cover every matching URL, including releases from another edition. */
    private static function onlineSourceHolds(array $state): array
    {
        $holds = [];
        $decisions = [];
        foreach ($state['history'] ?? [] as $event) {
            if (($event['op'] ?? null) === 'reconsider' && isset($event['url'], $event['published'])) {
                $decisions[self::urlKey($event['url'])] = $event['published'] === false;
            }
            if (($event['op'] ?? null) !== 'correct' || !isset($event['sourceReplacement'])) {
                continue;
            }
            $replacement = $state['sourceReplacements'][$event['version']] ?? [];
            if (!isset($replacement['from']['url'])) {
                continue;
            }
            $url = self::urlKey($replacement['from']['url']);
            if (($replacement['retiredHeld'] ?? false) === true) {
                $decisions[$url] = true;
            }
            if (($replacement['retiredRevoked'] ?? false) === true) {
                $holds[$url] = true;
            }
        }
        $holds += array_filter($decisions);
        unset($holds['']);
        foreach ($state['catalog'] ?? [] as $row) {
            foreach ($row['sources'] ?? [] as $reference) {
                if (($reference['held'] ?? false) === true || ($reference['policy']['revoked'] ?? false) === true) {
                    $url = self::urlKey($reference['url'] ?? '');
                    if ($url !== '') {
                        $holds[$url] = true;
                    }
                }
            }
        }
        if (!empty($state['restricted'])) {
            foreach ($state['queue'] ?? [] as $proposal) {
                $record = $proposal['record'];
                if (self::sourceRestricted($state, $record)) {
                    $url = self::urlKey($record['source']);
                    if ($url !== '') {
                        $holds[$url] = true;
                    }
                }
            }
        }
        return $holds;
    }

    /** The addresses of the sources held here. */
    public static function restrictions(array $state): array
    {
        return self::onlineSourceHolds($state);
    }

    public static function heldUrl(array $state, string $url): bool
    {
        return isset(self::onlineSourceHolds($state)[self::urlKey($url)]);
    }

    private static function hasHeldReference(array $row, array $holds): bool
    {
        if ($holds === []) {
            return false;
        }
        foreach ($row['sources'] ?? [] as $reference) {
            if (isset($holds[self::urlKey($reference['url'] ?? '')])) {
                return true;
            }
        }
        return false;
    }

    private static function sourceRestricted(array $state, array $record): bool
    {
        return !empty($state['restricted']) && isset($state['restricted'][self::sourceKey($record)]);
    }

    private static function sourceKey(array $record): string
    {
        // Workflow::source uses this identity for private edition holds.
        return self::digest([self::fold($record['source']), self::fold($record['edition'])]);
    }

    private static function fold(string $value): string
    {
        $normalized = Normalizer::normalize($value, Normalizer::FORM_KC);
        return mb_convert_case(trim(preg_replace('/[\p{Z}\s]+/u', ' ', $normalized)), MB_CASE_FOLD, 'UTF-8');
    }

    public static function urlKey(mixed $url): string
    {
        if (!is_string($url) || $url === '') {
            return '';
        }
        $parts = parse_url($url);
        $scheme = strtolower($parts['scheme'] ?? '');
        if (!in_array($scheme, ['http', 'https'], true) || !isset($parts['host'])) {
            return '';
        }
        $port = $parts['port'] ?? ($scheme === 'https' ? 443 : 80);
        $nonDefaultPort = $port !== ($scheme === 'https' ? 443 : 80) ? ":$port" : '';
        $normalizeEncoding = static fn(string $value): string => preg_replace_callback(
            '/%[0-9a-f]{2}/i',
            static function (array $match): string {
                $decoded = rawurldecode($match[0]);
                return preg_match('/\A[a-z0-9._~-]\z/i', $decoded) ? $decoded : strtoupper($match[0]);
            },
            $value
        );
        $path = $normalizeEncoding($parts['path'] ?? '/');
        $segments = [];
        // A terminal dot segment resolves to a directory with a trailing slash.
        if (str_ends_with($path, '/.') || str_ends_with($path, '/..')) {
            $path .= '/';
        }
        foreach (explode('/', substr($path, 1)) as $segment) {
            if ($segment === '..') {
                array_pop($segments);
            } elseif ($segment !== '.') {
                $segments[] = $segment;
            }
        }
        $path = '/' . implode('/', $segments);
        $query = isset($parts['query']) ? '?' . $normalizeEncoding($parts['query']) : '';
        return strtolower(rtrim($parts['host'], '.')) . $nonDefaultPort . $path . $query;
    }

    private static function decisions(array $history, array $proposal): array
    {
        $evidence = $proposal['evidenceHash'] ?? null;
        $decisions = [];
        foreach ($history as $event) {
            if ($evidence !== null && ($event['id'] ?? null) === $proposal['id']
                && ($event['evidenceHash'] ?? null) === $evidence
                && in_array($event['op'], ['allow', 'assess', 'approve'], true)) {
                $decisions[$event['op']] = array_intersect_key($event, array_flip(['version', 'actor', 'role', 'at']));
            }
        }
        self::check(isset($decisions['allow'], $decisions['assess'], $decisions['approve'])
            && $decisions['allow']['version'] < $decisions['assess']['version']
            && $decisions['assess']['version'] < $decisions['approve']['version'],
            'Separate acquisition, assessment and content decisions are required.');
        return $decisions;
    }

    private static function rights(mixed $raw): array
    {
        $keys = ['articleAttribution', 'sourceAttribution', 'evidence', 'read', 'reference', 'quote', 'export'];
        self::check(is_array($raw) && !array_diff(array_keys($raw), [...$keys,'original']), 'Unexpected rights field.');
        $rights = [];
        if (array_key_exists('original', $raw)) {
            $fields = ['title', 'url', 'locator'];
            self::check(is_array($raw['original']) && !array_diff(array_keys($raw['original']), $fields),
                'Invalid original citation.');
            foreach ($fields as $key) {
                $rights['original'][$key] = self::field($raw['original'], $key, 1024);
            }
        }
        foreach (array_slice($keys, 0, 3) as $key) {
            $rights[$key] = self::field($raw, $key);
        }
        foreach (array_slice($keys, 3) as $key) {
            self::check(is_bool($raw[$key] ?? null), "Explicit permission required for $key.");
            $rights[$key] = $raw[$key];
        }
        self::check($rights['read'] && $rights['reference']
            && ReusePolicy::credited(['attribution' => $rights['articleAttribution']])
            && ReusePolicy::credited(['attribution' => $rights['sourceAttribution']]),
            'Readable citation rights and both attributions are required.');
        return $rights;
    }

    private static function field(array $input, string $key, int $max = 5000): string
    {
        $value = $input[$key] ?? null;
        self::check(is_string($value) && strlen($value) <= $max && preg_match('//u', $value) === 1
            && !preg_match('/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/', $value) && preg_match('/\S/u', $value) === 1,
            "Invalid field $key.");
        return trim($value);
    }

    private static function digest(array $value): string
    {
        return hash('sha256', serialize($value));
    }

    private static function check(bool $ok, string $message): void
    {
        if (!$ok) {
            throw new DomainException($message);
        }
    }
}

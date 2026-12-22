<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DomainException;

final class PageResolver
{
    private const MAX_DEPTH = 24;
    private const MAX_NODES = 4096;
    private const MAX_BYTES = 4 * 1024 * 1024;
    private const MAX_NANOSECONDS = 2_000_000_000;

    /**
     * Resolve one edition. Articles must be indexed by ID and projected by
     * Visitor::project for this locale and use. Documents and groups must
     * already be selected for the same edition. The result's lang belongs to
     * its title. The caller retains the interface locale. PageMedia checks asset use.
     */
    public static function resolve(
        string $id,
        array $documents,
        array $articles,
        array $groups,
        array $assets,
        string $lang,
        bool $export = false,
        array $compositions = [],
        ?array &$inclusions = null,
        array $bundledFigures = [],
    ): array {
        if (!in_array($lang, ['fr', 'en'], true)) {
            throw new DomainException('Invalid page language.');
        }
        $state = [
            'documents' => $documents, 'articles' => $articles, 'groups' => $groups,
            'assets' => $assets, 'lang' => $lang, 'export' => $export, 'compositions' => $compositions,
            'bundledFigures' => $bundledFigures,
            'index' => [], 'inclusions' => [], 'active' => [], 'sourceIndex' => [], 'sources' => [], 'credits' => [],
            'authors' => [], 'work' => 0, 'bytes' => 0, 'started' => hrtime(true),
        ];

        $entry = self::page($id, $state);
        $title = self::title($entry, $state);
        if ($entry === null || $title === null) {
            throw new DomainException('Page unavailable.');
        }
        if ($entry['document']['title']['provider'] === 'knowledge.field' || isset($compositions[$id])) {
            self::credit($entry['article']['attribution'] ?? null, $state);
        }

        $body = self::expand($entry, null, '', 0, $state);
        $page = [
            'id' => $id,
            'title' => $title['text'],
            'lang' => $title['lang'],
            'subject_id' => $entry['article']['id'] ?? null,
            'revision' => $entry['document']['revision'],
            'body' => $body,
            'sources' => array_values($state['sources']),
            'credits' => array_values($state['credits']),
            'edition' => null,
            'parents' => [],
            'technical' => self::technical($entry['article'], $state),
        ];
        self::budget($state);
        $json = json_encode($page);
        if ($json === false || strlen($json) > self::MAX_BYTES) {
            throw new DomainException('Page exceeds resolution limits.');
        }

        $inclusions = $state['inclusions'];
        return $page;
    }

    private static function page(string $id, array &$state): ?array
    {
        if (array_key_exists($id, $state['index'])) {
            return $state['index'][$id];
        }
        $document = $state['documents'][$id] ?? null;
        if ($document === [] && isset($state['compositions'][$id])) {
            throw new DomainException('Reviewed page unavailable.', 404);
        }
        if ($document === null && class_exists(ArticlePages::class)
            && ($article = self::article($id, $state)) !== null) {
            $document = ArticlePages::document($article, $state['articles'], $state['lang']);
            // A generated default uses the public subject ID unless the caller
            // supplied a document with its own published page ID.
            $document['page_id'] = $id;
        }
        if ($document === null) {
            return $state['index'][$id] = null;
        }
        if (!is_array($document) || ($document['page_id'] ?? null) !== $id
            || ($document['schema_version'] ?? null) !== 1
            || !is_int($document['revision'] ?? null) || $document['revision'] < 1
            || !in_array($document['purpose'] ?? null, ['article', 'guide', 'disambiguation', 'date', 'year'], true)
            || !is_array($document['title'] ?? null) || !is_array($document['body'] ?? null)
            || ($document['required_features'] ?? []) !== []) {
            throw new DomainException('Invalid page document.');
        }

        $article = null;
        if (array_key_exists('subject', $document) && $document['subject'] !== null) {
            $subject = $document['subject'];
            if (in_array($document['purpose'], ['guide', 'disambiguation'], true) || !is_array($subject)
                || ($subject['provider'] ?? null) !== 'knowledge.record'
                || !is_string($subject['id'] ?? null)) {
                throw new DomainException('Invalid page subject.');
            }
            $article = self::article($subject['id'], $state);
            if ($article === null) {
                return $state['index'][$id] = null;
            }
        } elseif ($document['purpose'] === 'article') {
            throw new DomainException('Article page requires a subject.');
        }
        if (class_exists(PageSchema::class)) {
            PageSchema::validate($document, reviewedMedia: isset($state['compositions'][$id]));
        }

        $nodes = [];
        self::indexNodes($document['body'], $nodes, 0, $state);
        return $state['index'][$id] = ['document' => $document, 'article' => $article, 'nodes' => $nodes];
    }

    private static function indexNodes(array $nodes, array &$index, int $depth, array &$state): void
    {
        if (!array_is_list($nodes) || $depth >= self::MAX_DEPTH) {
            throw new DomainException('Invalid page node list or excessive depth.');
        }
        foreach ($nodes as $node) {
            self::budget($state);
            $key = $node['key'] ?? null;
            if (!self::validId($key) || isset($index[$key])) {
                throw new DomainException('Invalid or duplicate page node key.');
            }
            if (($node['required_features'] ?? []) !== []) {
                throw new DomainException('Unsupported required page feature.');
            }
            $kind = $node['kind'] ?? null;
            $providers = match ($kind) {
                'section', 'layout', 'separator' => null,
                'paragraph' => ['text.localized', 'knowledge.field', 'knowledge.passage', 'pages.fragment'],
                'include_page' => ['pages.by_id', 'pages.fragment', 'knowledge.related_page'],
                'list' => ['pages.title_group', 'knowledge.related_collection'],
                'figure' => ['media.asset', 'knowledge.related_media'],
                'sections' => ['knowledge.sections'],
                'facts' => ['knowledge.facts'],
                'timeline' => ['knowledge.timeline'],
                default => throw new DomainException('Unsupported page node kind.'),
            };
            $index[$key] = $node;
            if ($kind === 'separator') {
                if (isset($node['source']) || isset($node['children'])) {
                    throw new DomainException('Unexpected separator content.');
                }
            } elseif ($providers === null) {
                if (isset($node['source']) || !is_array($node['children'] ?? null)) {
                    throw new DomainException('Invalid page container.');
                }
                self::indexNodes($node['children'], $index, $depth + 1, $state);
            } elseif (!in_array($node['source']['provider'] ?? null, $providers, true) || isset($node['children'])) {
                throw new DomainException('Invalid provider for page node.');
            }
            if (isset($node['required']) && !is_bool($node['required'])) {
                throw new DomainException('Invalid required node flag.');
            }
        }
    }

    private static function title(?array $entry, array $state): ?array
    {
        if ($entry === null) {
            return null;
        }
        $title = $entry['document']['title'];
        return match ($title['provider'] ?? null) {
            'text.localized' => self::localized($title['values'] ?? null, $state['lang'],
                isset($state['compositions'][$entry['document']['page_id']])),
            'knowledge.field' => ($title['field'] ?? null) === 'title'
                ? self::field($entry['article'], 'title', $state['lang']) : null,
            default => throw new DomainException('Unsupported page title provider.'),
        };
    }

    private static function expand(array $entry, ?string $fragment, string $prefix, int $depth, array &$state): array
    {
        $path = $entry['document']['page_id'] . "\0" . ($fragment ?? '');
        if (isset($state['active'][$path])) {
            throw new DomainException('Cyclic page inclusion.');
        }
        $state['active'][$path] = true;
        try {
            $nodes = $fragment === null ? $entry['document']['body'] : [$entry['nodes'][$fragment]];
            return self::renderNodes($nodes, $entry['article'], $entry['document']['page_id'], $prefix, $depth, $state);
        } finally {
            unset($state['active'][$path]);
        }
    }

    private static function renderNodes(
        array $nodes,
        ?array $article,
        string $pageId,
        string $prefix,
        int $depth,
        array &$state
    ): array {
        if ($depth >= self::MAX_DEPTH) {
            throw new DomainException('Page exceeds resolution depth.');
        }
        $outerAuthors = $state['authors'];
        $body = [];
        foreach ($nodes as $node) {
            $state['authors'] = [];
            self::budget($state);
            $key = $prefix . $node['key'];
            $kind = $node['kind'];
            $reviewed = isset($state['compositions'][$pageId]);
            $resolved = match ($kind) {
                'separator' => [],
                'section', 'layout' => self::container($node, $article, $pageId, $prefix, $depth, $state),
                'include_page' => self::includePage($node, $article, $key, $depth, $state),
                'paragraph' => self::paragraph($node, $article, $key, $depth, $state, $reviewed),
                'list' => self::listing($node, $article, $pageId, $state),
                'figure' => self::figure($node, $article, $pageId, $state),
                'sections' => self::sections($article, $key, $state),
                'facts', 'timeline' => self::statements($kind, $article, $state),
            };
            if ($resolved === null) {
                if (($node['required'] ?? ($kind === 'figure' && $reviewed)) === true) {
                    throw new RequiredPageContentUnavailable('Required page content unavailable.', $reviewed ? 404 : 0);
                }
                continue;
            }

            $heading = self::localized($node['heading'] ?? $node['display']['heading'] ?? null, $state['lang'], $reviewed);
            if ($heading !== null) {
                $resolved['heading'] = $heading['text'];
                $resolved['lang'] = $heading['lang'];
            }
            if ($kind === 'list' && ($node['display']['scope_note'] ?? false) === true) {
                // This node has one language for both the heading and scope note.
                $resolved['lang'] ??= $state['lang'];
                $resolved['text'] = strcasecmp($resolved['lang'], 'fr') === 0
                    ? 'Sélection de parutions' : 'Selected releases';
            }
            $resolved = ['key' => $key, 'kind' => $resolved['kind'] ?? $kind] + $resolved;
            if ($state['authors']) {
                $resolved['author_credits'] = array_values($state['authors']);
            }
            self::accountBytes(array_diff_key($resolved, ['children' => true]), $state);
            $body[] = $resolved;
        }

        $state['authors'] = $outerAuthors;
        return $body;
    }

    private static function container(
        array $node,
        ?array $article,
        string $pageId,
        string $prefix,
        int $depth,
        array &$state
    ): ?array {
        $children = self::renderNodes($node['children'], $article, $pageId, $prefix, $depth + 1, $state);
        if ($children === []) {
            return null;
        }
        $result = ['children' => $children];
        if ($node['kind'] === 'layout') {
            $result['layout'] = array_intersect_key($node['display'] ?? [],
                array_flip(['flow', 'count', 'min_width_em', 'gap']));
        }
        return $result;
    }

    private static function paragraph(
        array $node, ?array $article, string $key, int $depth, array &$state, bool $reviewed,
    ): ?array {
        $source = $node['source'];
        if ($source['provider'] === 'pages.fragment') {
            $result = self::includePage($node, $article, $key, $depth, $state);
            $children = $result['children'] ?? [];
            if ($children === []) {
                return null;
            }
            if (count($children) !== 1 || $children[0]['kind'] !== 'paragraph') {
                throw new DomainException('Paragraph fragment must resolve to one paragraph.');
            }
            return array_intersect_key($children[0], array_flip(['text', 'lang', 'refs', 'author_credits']));
        }
        if ($source['provider'] === 'text.localized') {
            return self::localized($source['values'] ?? null, $state['lang'], $reviewed);
        }
        if ($article === null) {
            return null;
        }
        if ($source['provider'] === 'knowledge.passage') {
            return self::passage($article, $source, $state);
        }

        $field = $source['field'] ?? null;
        if (!in_array($field, ['lead', 'title'], true)) {
            throw new DomainException('Unsupported knowledge text field.');
        }
        $result = self::field($article, $field, $state['lang']);
        if ($result === null) {
            return null;
        }
        if ($field === 'lead') {
            // Legacy articles may only have an article-wide bibliography.
            $result['text'] = self::visibleLinks($result['text'], $article, $state);
            $ids = $article['_leadRefs'] ?? array_column($article['sources'] ?? [], 'id');
            $result['refs'] = self::references($article, $ids, $state);
        }
        self::author($article['attribution'] ?? null, $state);
        return $result;
    }

    private static function passage(array $article, array $source, array &$state): ?array
    {
        $textId = self::selectorId($source['text_id'] ?? null);
        $passages = $article['passages'] ?? [];
        $passage = null;
        foreach ([$passages, $article['sections'] ?? []] as $records) {
            $indexed = !array_is_list($records);
            foreach ($records as $id => $candidate) {
                self::budget($state);
                if (!is_array($candidate) || ($candidate['id'] ?? ($indexed ? (string) $id : null)) !== $textId) {
                    continue;
                }
                if ($passage !== null) {
                    throw new DomainException('Ambiguous knowledge passage.');
                }
                $passage = $candidate;
            }
        }
        if (!is_array($passage) || !self::hasText($passage['text'] ?? null)
            || ($passage['reviewed'] ?? true) !== true
            || ($passage['revision'] ?? $article['revision']) !== $article['revision']) {
            return null;
        }

        $refs = self::references($article, $passage['refs'] ?? null, $state);
        if ($refs === null || $refs === []) {
            return null;
        }
        self::author($article['attribution'] ?? null, $state);
        return [
            'text' => self::visibleLinks($passage['text'], $article, $state),
            'lang' => $passage['textLang'] ?? $passage['lang'] ?? $article['lang'],
            'refs' => $refs,
        ];
    }

    private static function includePage(array $node, ?array $article, string $key, int $depth, array &$state): ?array
    {
        $source = $node['source'];
        $fragment = null;
        if ($source['provider'] === 'knowledge.related_page') {
            if (($source['page_role'] ?? 'article') !== 'article') {
                throw new DomainException('Unsupported related page role.');
            }
            $target = self::related($article, $source, $state);
            $entry = $target === null ? null : self::articlePage($target['id'], $state);
        } else {
            $entry = self::page(self::selectorId($source['page_id'] ?? null), $state);
            if ($source['provider'] === 'pages.fragment') {
                $fragment = self::selectorId($source['node_key'] ?? null);
            }
        }
        if ($entry === null || ($fragment !== null && !isset($entry['nodes'][$fragment]))) {
            return null;
        }

        $parts = $node['select']['parts'] ?? ($fragment === null ? ['title', 'body'] : ['body']);
        if (!is_array($parts) || !array_is_list($parts) || $parts === []
            || array_filter($parts, static fn(mixed $part): bool => !in_array($part, ['title', 'body'], true)) !== []) {
            throw new DomainException('Invalid page inclusion selection.');
        }

        $showTitle = in_array('title', $parts, true) || ($node['display']['heading'] ?? null) === 'source_title';
        $title = $showTitle ? self::title($entry, $state) : null;
        if ($showTitle && $title === null && ($node['required'] ?? false) === true) {
            return null;
        }

        $result = [];
        if (in_array('body', $parts, true)) {
            $output = [$state['sources'], $state['credits'], $state['authors']];
            try {
                $children = self::expand($entry, $fragment, $key . '~', $depth + 1, $state);
            } catch (RequiredPageContentUnavailable $error) {
                if (($node['required'] ?? false) === true) {
                    throw $error;
                }
                // Discard the child's output metadata while retaining cumulative resolution costs.
                [$state['sources'], $state['credits'], $state['authors']] = $output;
                return null;
            }
            if ($children !== []) {
                $result['children'] = $children;
            } elseif (($node['required'] ?? false) === true) {
                return null;
            }
        }
        if ($title !== null) {
            $result['heading'] = $title['text'];
            $result['lang'] = $title['lang'];
            if ($entry['document']['title']['provider'] === 'knowledge.field'
                || isset($state['compositions'][$entry['document']['page_id']])) {
                self::author($entry['article']['attribution'] ?? null, $state);
            }
        }
        // Keep direct ancestry separate from the optional link in the page body.
        if ($result !== [] && count($state['active']) === 1) {
            $state['inclusions'][$key] = $entry['document']['page_id'];
        }
        if ($result !== [] && ($node['display']['original_link'] ?? true) === true) {
            $result['target'] = $entry['document']['page_id'];
        }

        return $result === [] ? null : $result;
    }

    private static function articlePage(string $subjectId, array &$state): ?array
    {
        // The mission's normal index binds articles directly to their subject ID.
        if (isset($state['documents'][$subjectId])) {
            $entry = self::page($subjectId, $state);
            return ($entry['article']['id'] ?? null) === $subjectId ? $entry : null;
        }

        // The specification also illustrates distinct page and subject IDs.
        $pageId = null;
        foreach ($state['documents'] as $candidateId => $candidate) {
            if (($candidate['purpose'] ?? null) !== 'article' || ($candidate['subject']['id'] ?? null) !== $subjectId) {
                continue;
            }
            if ($pageId !== null) {
                throw new DomainException('Ambiguous related article page.');
            }
            $pageId = (string) $candidateId;
        }
        return self::page($pageId ?? $subjectId, $state);
    }

    private static function related(?array $article, array $source, array $state): ?array
    {
        $id = self::selectorId($source['target_id'] ?? null);
        $kind = self::selectorId($source['relation'] ?? null);
        $target = self::article($id, $state);
        if ($article === null || $target === null) {
            return null;
        }

        $matches = 0;
        foreach ($article['relations'] ?? [] as $edge) {
            if (($edge['kind'] ?? null) === $kind && ($edge['target'] ?? null) === $id) {
                ++$matches;
            }
        }
        if ($matches > 1) {
            throw new DomainException('Ambiguous page relationship.');
        }
        return $matches === 1 ? $target : null;
    }

    private static function listing(array $node, ?array $article, string $pageId, array &$state): ?array
    {
        $source = $node['source'];
        if ($source['provider'] === 'pages.title_group') {
            return self::group($node, $pageId, $state);
        }
        if (($source['collection'] ?? null) !== 'releases') {
            throw new DomainException('Unsupported knowledge collection.');
        }
        $discography = self::related($article, $source, $state);
        if ($discography === null || !class_exists(ArticlePages::class)) {
            return null;
        }

        $items = [];
        foreach (ArticlePages::releases($discography, $state['articles']) as $row) {
            self::budget($state);
            $target = $row['target'] ?? null;
            $album = is_string($target) ? self::article($target, $state) : null;
            if (!self::hasText($row['title'] ?? null) || ($target !== null && $album === null)) {
                continue;
            }
            $date = $row['release_date'] ?? null;
            if ($date !== null && $date !== '' && !self::date($date)) {
                continue;
            }
            $refs = self::references($discography, $row['refs'] ?? null, $state);
            if ($refs === null || $refs === []) {
                continue;
            }
            $item = [
                'title' => $row['title'], 'refs' => $refs,
                'lang' => $album['languages']['title']['lang'] ?? $album['lang'] ?? $discography['lang'],
            ];
            if (self::date($date)) {
                $item['date'] = (string) $date;
            }
            if (self::hasText($row['record_type'] ?? null)) {
                $item['context'] = $row['record_type'];
                $item['context_lang'] = $album['languages']['type']['lang'] ?? $album['lang'] ?? $discography['lang'];
            }
            if ($target !== null) {
                $item['target'] = $target;
                self::author($album['attribution'] ?? null, $state);
            }
            $items[] = $item;
        }
        if ($items === []) {
            return null;
        }

        self::author($discography['attribution'] ?? null, $state);
        $result = ['items' => self::selectItems($items, $node, [
            'title' => 'title', 'record_type' => 'context', 'release_date' => 'date',
        ])];
        if (($node['display']['heading'] ?? null) === 'source_title') {
            $result['heading'] = $discography['title'];
            $result['lang'] = $discography['languages']['title']['lang'] ?? $discography['lang'];
        }
        if (($node['display']['original_link'] ?? false) === true) {
            $result['target'] = $discography['id'];
        }
        return $result;
    }

    private static function group(array $node, string $pageId, array &$state): ?array
    {
        $groupId = self::selectorId($node['source']['group_id'] ?? null);
        $group = $state['groups'][$groupId] ?? [];
        $items = [];
        foreach ($group['members'] ?? [] as $id) {
            self::budget($state);
            if (!is_string($id) || $id === $pageId || $id === $groupId || isset($items[$id])) {
                continue;
            }
            $article = self::article($id, $state);
            // An explicit document (including its bound subject) governs that page ID.
            $entry = isset($state['documents'][$id]) ? self::page($id, $state) : null;
            $title = isset($state['documents'][$id])
                ? self::title($entry, $state) : self::field($article, 'title', $state['lang']);
            if ($title === null) {
                continue;
            }
            $item = ['title' => $title['text'], 'lang' => $title['lang']];
            if (($node['display']['link_each'] ?? true) === true) {
                $item['target'] = $id;
            }
            $context = $article['type'] ?? $entry['article']['type'] ?? null;
            if (self::hasText($context)) {
                $item['context'] = $context;
                $item['context_lang'] = $article['languages']['type']['lang'] ?? $article['lang'] ?? $title['lang'];
            }
            self::author($article['attribution'] ?? $entry['article']['attribution'] ?? null, $state);
            $items[$id] = $item;
        }
        if ($items === []) {
            return null;
        }
        $result = ['items' => self::selectItems(array_values($items), $node, [
            'title' => 'title', 'context' => 'context', 'lang' => 'lang',
        ])];
        if (($node['display']['heading'] ?? null) === 'source_title' && self::hasText($group['title'] ?? null)) {
            $result['heading'] = $group['title'];
        }
        return $result;
    }

    private static function selectItems(array $items, array $node, array $fields): array
    {
        $order = $node['select']['order'] ?? [];
        if ($order !== []) {
            usort($items, static function (array $a, array $b) use ($order, $fields): int {
                foreach ($order as $sort) {
                    $field = $fields[$sort['field']] ?? null;
                    if ($field === null) {
                        continue;
                    }
                    $left = $a[$field] ?? null;
                    $right = $b[$field] ?? null;
                    if ($left === null || $right === null) {
                        $comparison = (int) ($left === null) <=> (int) ($right === null);
                    } else {
                        $comparison = strcmp($left, $right) * ($sort['direction'] === 'descending' ? -1 : 1);
                    }
                    if ($comparison !== 0) {
                        return $comparison;
                    }
                }
                return 0;
            });
        }

        $selection = $node['select']['fields'] ?? array_keys($fields);
        $selected = array_intersect_key($fields, array_fill_keys($selection, true));
        $kept = array_fill_keys(array_values($selected), true) + ['refs' => true, 'lang' => true];
        if (isset($kept['context'])) {
            $kept['context_lang'] = true;
        }
        if (isset($selected['title']) && ($node['display']['link_each'] ?? true) === true) {
            $kept['target'] = true;
        }
        return array_map(static fn(array $item): array => array_intersect_key($item, $kept) + ['title' => ''], $items);
    }

    private static function figure(array $node, ?array $article, string $pageId, array &$state): ?array
    {
        if (!class_exists(PageMedia::class)) {
            return null;
        }
        $composition = $state['compositions'][$pageId] ?? null;
        $bundled = $state['bundledFigures'][$pageId] ?? null;
        $bundledPlacement = $bundled !== null && $bundled['node'] === $node;
        if ($composition !== null || $bundledPlacement) {
            $file = $bundledPlacement ? $bundled['file'] : ($composition['figures'][$node['key']] ?? null);
            $media = $file === null ? null : PageMedia::reviewedPlacement($file, $node['display'], $state['lang']);
            if ($media === null) {
                return null;
            }
            if ($state['export']) {
                if (!$file['export']) {
                    return ($node['required'] ?? true) ? null : ['omitted' => true];
                }
                // The portable schemas carry attribution in their existing credit field.
                $media['credit'] .= ' (' . $media['license'] . ')';
            }
            self::credit($media['credit'], $state);
            return ['media' => $media];
        }
        if ($node['source']['provider'] === 'knowledge.related_media') {
            if ($article === null || !in_array($node['source']['direction'] ?? null, ['incoming','outgoing'], true)) {
                return null;
            }
            // The caller's filtered article binds the edge to its owner.
            $node['_media_subject_id'] = $article['id'];
        }

        // The media provider owns typed media edges and placement and use rights.
        $media = PageMedia::resolve($state['assets'], $node, $state['lang'], $state['export']);
        if ($media === null) {
            // Only disclose an omission for a placement already visible to this reader.
            if ($state['export'] && empty($node['required'])
                && PageMedia::resolve($state['assets'], $node, $state['lang'], false) !== null) {
                return ['omitted' => true];
            }
            return null;
        }
        self::credit($media['credit'] ?? null, $state);
        return ['media' => array_intersect_key($media, array_flip([
            'asset_id', 'revision', 'url', 'mime', 'alt', 'caption', 'credit', 'transcript', 'languages',
        ]))];
    }

    private static function sections(?array $article, string $key, array &$state): ?array
    {
        $children = [];
        $seen = [];
        foreach ($article['sections'] ?? [] as $section) {
            self::budget($state);
            $refs = self::references($article, $section['refs'] ?? null, $state);
            if ($refs === null || $refs === []) {
                continue;
            }
            $sectionId = $section['id'] ?? null;
            $identity = self::validId($sectionId)
                ? 'id-' . $sectionId
                : 'text-' . hash('sha256', $section['heading'] . "\0" . $section['text']);
            $occurrence = ($seen[$identity] ?? 0) + 1;
            $seen[$identity] = $occurrence;
            $prefix = $key . '~section-';
            $sectionKey = $prefix . ($section['_anchor'] ?? $identity . '~' . $occurrence);
            $child = [
                'key' => $sectionKey,
                'kind' => 'section',
                'heading' => $section['heading'],
                'lang' => $section['headingLang'] ?? $article['lang'],
                'children' => [[
                    'key' => $sectionKey . '~text',
                    'kind' => 'paragraph',
                    'text' => self::visibleLinks($section['text'], $article, $state),
                    'lang' => $section['textLang'] ?? $article['lang'],
                    'refs' => $refs,
                ]],
            ];
            if (!empty($section['_aliases'])) {
                foreach ($section['_aliases'] as $alias) {
                    $child['aliases'][] = $prefix . $alias;
                    $child['children'][0]['aliases'][] = $prefix . $alias . '~text';
                }
            }
            if (self::hasText($article['attribution'] ?? null)) {
                $child['author_credits'] = $child['children'][0]['author_credits'] = [$article['attribution']];
            }
            self::accountBytes($child, $state);
            $children[] = $child;
        }
        if ($children === []) {
            return null;
        }
        self::credit($article['attribution'] ?? null, $state);
        return ['kind' => 'section', 'children' => $children];
    }

    private static function statements(string $kind, ?array $article, array &$state): ?array
    {
        $timeline = $kind === 'timeline';
        $explicit = $timeline && isset($article['timeline']);
        $rows = $explicit ? $article['timeline'] : ($article['facts'] ?? []);
        $items = [];
        foreach ($rows as $row) {
            self::budget($state);
            $status = $row['status'] ?? ($explicit ? 'documented' : null);
            $title = $explicit ? ($row['text'] ?? null) : ($row['label'] ?? null);
            if (!self::hasText($title) || !in_array($status, ['documented', 'estimated', 'disputed', 'unknown'], true)) {
                continue;
            }
            $target = $row['target'] ?? null;
            if ($target !== null && (!is_string($target) || self::article($target, $state) === null)) {
                continue;
            }

            $date = $explicit ? ($row['date'] ?? null) : ($row['value'] ?? null);
            $presentation = $row['presentation'] ?? null;
            if ($timeline && (!self::date($date) || $status === 'unknown'
                || (!$explicit && ($presentation === 'release'
                    || (strlen((string) $date) === 4 && $presentation !== 'year'))))) {
                continue;
            }
            $refs = self::references($article, $row['refs'] ?? null, $state);
            if ($refs === null || ($refs === [] && $status !== 'unknown')) {
                continue;
            }

            $language = $article['lang'];
            if (!$timeline && isset($row['id'])) {
                $language = $article['languages']['fact.' . $row['id'] . '.label']['lang'] ?? $language;
            }
            $item = ['title' => $title, 'status' => $status, 'refs' => $refs, 'lang' => $language];
            if ($target !== null) {
                $item['target'] = $target;
            }
            if (self::hasText($row['reason'] ?? null)) {
                $item['reason'] = $row['reason'];
            }
            if (!$timeline && array_key_exists('value', $row)) {
                $item['value'] = $row['value'];
            }
            if ($timeline) {
                $item['date'] = (string) $date;
            }
            $items[] = $item;
        }
        if ($items === []) {
            return null;
        }
        if ($timeline) {
            usort($items, static fn(array $a, array $b): int => strcmp($a['date'], $b['date']));
        }

        self::author($article['attribution'] ?? null, $state);
        return ['items' => $items, 'lang' => $article['lang']];
    }

    private static function article(string $id, array $state): ?array
    {
        $article = $state['articles'][$id] ?? null;
        return is_array($article) && ($article['id'] ?? null) === $id ? $article : null;
    }

    private static function technical(?array $article, array $state): ?array
    {
        if ($article === null) {
            return null;
        }
        $article['lead'] = self::visibleLinks($article['lead'], $article, $state);
        foreach ($article['sections'] as &$section) {
            $section['text'] = self::visibleLinks($section['text'], $article, $state);
            unset($section['_anchor'], $section['_aliases']);
        }
        unset($section);
        $article['relations'] = array_values(array_filter(
            $article['relations'],
            static fn(array $edge): bool => self::article($edge['target'], $state) !== null
        ));
        // Extensions used by a provider carry their own selection and evidence
        // rules. The technical view keeps the public Visitor projection shape.
        return array_intersect_key($article, array_flip([
            'id', 'slug', 'title', 'type', 'lang', 'revision', 'lead', 'sections',
            'facts', 'sources', 'relations', 'attribution', 'languages',
        ]));
    }

    private static function field(?array $article, string $field, string $lang): ?array
    {
        if (!self::hasText($article[$field] ?? null)) {
            return null;
        }
        return [
            'text' => $article[$field],
            'lang' => $article['languages'][$field]['lang'] ?? $article['lang'] ?? $lang,
        ];
    }

    private static function localized(mixed $values, string $lang, bool $reviewed): ?array
    {
        if (!is_array($values)) {
            return null;
        }
        foreach (array_unique($reviewed ? [$lang, 'en', 'fr'] : [$lang, 'en']) as $actual) {
            if (self::hasText($values[$actual] ?? null)) {
                return ['text' => $values[$actual], 'lang' => $actual];
            }
        }
        return null;
    }

    private static function references(array $article, mixed $ids, array &$state): ?array
    {
        if (!is_array($ids) || !array_is_list($ids)) {
            return null;
        }
        if ($ids === []) {
            return [];
        }
        $sources = $state['sourceIndex'][$article['id']] ??= array_column($article['sources'] ?? [], null, 'id');
        $matched = [];
        foreach ($ids as $id) {
            self::budget($state);
            if (!is_string($id) || !isset($sources[$id])) {
                return null;
            }
            $qualified = rawurlencode($article['id']) . ':' . $article['revision'] . ':' . rawurlencode($id);
            $matched[$qualified] = ['id' => $qualified] + array_intersect_key($sources[$id], array_flip([
                'title', 'url', 'locator', 'attribution',
            ]));
        }
        foreach ($matched as $id => $citation) {
            $state['sources'][$id] = $citation;
            self::credit($citation['attribution'] ?? null, $state);
        }
        return array_keys($matched);
    }

    /** Retain the origin of this node even if an earlier sibling already credited the author. */
    private static function author(mixed $credit, array &$state): void
    {
        if (self::hasText($credit)) {
            $state['authors'][':' . $credit] = $credit;
            self::credit($credit, $state);
        }
    }

    private static function credit(mixed $credit, array &$state): void
    {
        if (self::hasText($credit)) {
            // Use a nonnumeric key to preserve string credits such as "123".
            $state['credits'][':' . $credit] = $credit;
        }
    }

    private static function visibleLinks(string $text, array $article, array $state): string
    {
        $targets = array_fill_keys(array_column($article['relations'] ?? [], 'target'), true);
        return preg_replace_callback(
            '/\[[^\]\r\n]+\]\(([^)\r\n]+)\)/u',
            static fn(array $link): string => isset($targets[$link[1]]) && self::article($link[1], $state) !== null
                ? $link[0] : "\n",
            $text
        ) ?? throw new DomainException('Invalid knowledge text.');
    }

    private static function hasText(mixed $value): bool
    {
        return is_string($value) && preg_match('/\S/u', $value) === 1;
    }

    private static function selectorId(mixed $value): string
    {
        if (!self::validId($value)) {
            throw new DomainException('Invalid page source selector.');
        }
        return $value;
    }

    private static function validId(mixed $value): bool
    {
        return is_string($value) && preg_match('/\A[A-Za-z0-9][A-Za-z0-9_-]{0,63}\z/', $value) === 1;
    }

    private static function date(mixed $value): bool
    {
        return (is_string($value) || is_int($value))
            && preg_match('/\A([0-9]{4})(?:-(0[1-9]|1[0-2])(?:-([0-9]{2}))?)?\z/', (string) $value, $parts) === 1
            && checkdate((int) ($parts[2] ?? 1), (int) ($parts[3] ?? 1), (int) $parts[1]);
    }

    private static function budget(array &$state): void
    {
        if (++$state['work'] > self::MAX_NODES || hrtime(true) - $state['started'] > self::MAX_NANOSECONDS) {
            throw new DomainException('Page exceeds resolution limits.');
        }
    }

    private static function accountBytes(array $value, array &$state): void
    {
        $json = json_encode($value);
        if ($json === false || ($state['bytes'] += strlen($json)) > self::MAX_BYTES) {
            throw new DomainException('Page exceeds resolution limits.');
        }
    }
}

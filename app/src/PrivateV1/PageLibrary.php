<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DomainException;

/** Compose only the data cleared for this use. Private drafts never enter the dependency graph. */
final class PageLibrary
{
    /** Reserve paths atomically with publication. A withdrawn title cannot be reassigned. */
    public static function reserve(array &$state): void
    {
        $rules = PagePaths::rules($state);
        foreach (['fr','en'] as $lang) {
            $catalog = PageAdmission::catalog($state);
            $articles = Subject::index(Visitor::project($catalog, $lang, false, true));
            $prior = $state['pageRegistry'][$lang] ?? [];
            $export = isset($state['portableVersion']) ? Subject::index(Visitor::project($catalog, $lang, true, true)) : [];
            $paths = PagePaths::build($articles, $lang, $prior, PagePaths::arrivals($state, $lang, $articles, $export, $prior, $rules), $rules);
            foreach ($paths as $field => $entries) {
                $state['pageRegistry'][$lang][$field] = $entries + ($prior[$field] ?? []);
            }
            foreach ($articles as $id => $article) {
                $state['legacyPaths'][$article['slug']] = $article['id'];
            }
        }
    }

    private static function figure(string $key, string $asset, string $rendition, string $fr, string $en): array
    {
        return [
            'kind'=>'figure', 'key'=>$key, 'source'=>['provider'=>'media.asset', 'asset_id'=>$asset],
            'select'=>['rendition'=>$rendition], 'display'=>['alt'=>['fr'=>$fr, 'en'=>$en]],
        ];
    }

    private static function guide(): array
    {
        return [
            'schema_version'=>1, 'page_id'=>'reading-guide', 'revision'=>1, 'purpose'=>'guide',
            'title'=>['provider'=>'text.localized','values'=>['fr'=>'Lire une fiche', 'en'=>'Reading an article']],
            'body'=>[
                ['kind'=>'paragraph','key'=>'reading','source'=>['provider'=>'text.localized','values'=>[
                    'fr'=>'Le sommaire conduit aux passages de la fiche. Un titre lié ouvre un article détaillé. La vue technique permet de vérifier les faits et leur degré de certitude.',
                    'en'=>'Use the contents to jump to a passage. Linked headings open detailed articles. The technical view shows the underlying facts and their uncertainty.',
                ]]],
                ['kind'=>'section', 'key'=>'references', 'heading'=>['fr'=>'Vérifier une source','en'=>'Check a source'],
                    'children'=>[['kind'=>'layout','key'=>'columns','display'=>[
                        'flow'=>'columns','count'=>'auto','min_width_em'=>20,'gap'=>'normal',
                    ],'children'=>[
                        ['kind'=>'paragraph','key'=>'citation','source'=>['provider'=>'text.localized','values'=>[
                            'fr'=>'Un renvoi numéroté conduit au document cité et au passage utilisé. Pour retrouver le contexte, ouvrez la source puis suivez le repère indiqué.',
                            'en'=>'A numbered reference leads to the cited document and passage. Open the source and follow its locator for context.',
                        ]]],
                        self::diagram(),
                    ]]]],
                ['kind'=>'section','key'=>'audio','heading'=>['fr'=>'Écouter et lire la transcription','en'=>'Listen and read the transcript'],
                    'children'=>[self::figure('tones','guide-tones','audio','Deux notes de hauteur différente','Two tones of different pitches')]],
            ],
        ];
    }

    private static function diagram(): array
    {
        return self::figure('reference-example','guide-citation','responsive_image',
            'Le renvoi 1 indique la première source.', 'Reference 1 points to the first source.');
    }

    public static function assets(array $state, string $lang): array
    {
        return array_diff_key(PageMedia::assets($lang), array_filter($state['mediaHolds'] ?? []));
    }

    public static function documents(
        array $state, array $articles, array $groups, string $lang, array $compositions = [],
    ): array {
        $documents = [];
        foreach ($articles as $id => $article) {
            if (isset($compositions[$id])) {
                $documents[$id] = $compositions[$id]['document'];
                continue;
            }
            $document = ArticlePages::document($article, $articles, $lang);
            // Reuse a diagram only as reading help, never as evidence about the subject.
            if ($id === 'osdemo-006') {
                $document['body'][] = ['kind'=>'section','key'=>'reading-help',
                    'heading'=>['fr'=>'Comment lire les références','en'=>'How to read references'],
                    'children'=>[self::diagram()]];
            }
            array_push($document['body'], ...($state['pageBodies'][$id] ?? []));
            $documents[$id] = $document;
        }
        foreach ($groups as $id => $group) {
            $documents[$id] = [
                'schema_version'=>1,'page_id'=>$id,'revision'=>1,'purpose'=>'disambiguation',
                'title'=>['provider'=>'text.localized','values'=>[$lang=>$group['title']]],
                'body'=>[['kind'=>'list','key'=>'meanings','source'=>['provider'=>'pages.title_group','group_id'=>$id],
                    'select'=>['fields'=>['title','qualifier','context']], 'display'=>['link_each'=>true]]],
            ];
        }
        $documents['reading-guide'] ??= self::guide();
        return $documents;
    }

    /**
     * What reading and export of one language share: the subjects that can be seen, those that can be taken away and the extracts.
     *
     * @return array{array, array, array, array} The catalogue under the present rights, then these three.
     */
    public static function frame(array $state, string $lang): array
    {
        $catalog = PageAdmission::catalog($state);
        $readable = Visitor::project($catalog, $lang, false, true);
        $reusable = Visitor::project($catalog, $lang, true, true);
        $versions = $state['catalogVersions'] ?? [];
        SectionAnchors::apply($readable, $catalog, $versions, $lang, false);
        SectionAnchors::apply($reusable, $catalog, $versions, $lang, true);
        $partial = [];
        foreach (array_diff_key(Subject::index($readable), Subject::index($reusable)) as $id => $visible) {
            $selection = Citations::forExtract($visible, $catalog[$id]);
            if ($selection !== null) {
                $selection['_incompleteSections'] = count($selection['sections']) !== count($visible['sections']);
                $partial[$id] = $selection;
            }
        }
        return [$catalog, $readable, $reusable, $partial];
    }

    /**
     * The pages of one language. A preparation asks for one group of subjects at a time: `$only` holds their identifiers and
     * whether the pages without a subject belong to this group. The state then holds these subjects and their neighbours only: the addresses
     * of the whole catalogue and its dated facts are given.
     *
     * @param array{ids: array<string, true>, rest: bool, frame?: array, sources?: array, registry?: array, calendar?: ?array}|null $only
     */
    public static function build(array $state, string $lang, bool $export, ?array &$readingSources = null, ?array $only = null): array
    {
        [$catalog, $readable, $reusable, $partial] = $only['frame'] ?? self::frame($state, $lang);
        $wanted = static fn(int|string $id, bool $subject): bool => $only === null || ($subject ? isset($only['ids'][$id]) : $only['rest']);
        $requested = $lang;
        $lang = substr($lang, 0, 2);
        $articles = Subject::index($export ? $reusable : $readable);
        if (isset($only['registry'])) {
            $registry = $only['registry'];
        } else {
            $prior = $state['pageRegistry'][$lang] ?? [];
            $read = Subject::index($requested === $lang ? $readable : Visitor::project($catalog, $lang, false, true));
            $copy = Subject::index($requested === $lang ? $reusable : Visitor::project($catalog, $lang, true, true));
            if ($export && ($state['portableVersion'] ?? null) !== 1) {
                $registry = PagePaths::build($copy, $lang, $prior);
            } else {
                $rules = PagePaths::rules($state);
                $registry = PagePaths::build($read, $lang, $prior, PagePaths::arrivals($state, $lang, $read, $copy, $prior, $rules), $rules);
                if ($export) {
                    $registry = PagePaths::exported($copy, $lang, $prior, $registry);
                }
            }
        }
        $assets = self::assets($state, $lang);
        $readArticles = $export ? Subject::index($readable) : $articles;
        $holds = $state['mediaHolds'] ?? [];
        $compositions = PageComposition::prepare($catalog, $readArticles, $holds, $lang);
        $bundledFigures = PageComposition::bundled(
            array_diff_key($state['_bundledIllustrations'] ?? [], $compositions), $readArticles, $holds, $lang,
        );
        $compositionIdentity = [];
        $compositionMedia = [];
        foreach ($compositions as $id => $composition) {
            $compositionIdentity[$id] = [$composition['document'], []];
            foreach ($composition['figures'] as $figure) {
                $compositionIdentity[$id][1][$figure['url']] = $figure['export'];
                $compositionMedia[$figure['url']] = $figure;
            }
        }
        // Only the private operator's reviewed records can feed the calendar.
        $reviews = $state['calendarReviews'] ?? [];
        $reviews = is_array($reviews) ? $reviews : [];
        $given = $only !== null && array_key_exists('calendar', $only);
        [$dated, $otherDated] = $given ? $only['calendar'] ?? [[], []] : [$articles, null];
        $calendar = PageCalendar::views($dated, $lang, $reviews, $export);
        $importance = [];
        if ($reviews !== []) {
            $otherArticles = $otherDated ?? Subject::index($export ? $readable : $reusable);
            $other = PageCalendar::views($otherArticles, $lang, $reviews, !$export);
            $importance = $export
                ? [self::calendarImportance($other), self::calendarImportance($calendar)]
                : [self::calendarImportance($calendar), self::calendarImportance($other)];
        }
        // A private job or operator note must not invalidate a visitor's search or download.
        // The private cache fingerprint still covers all state and implementation files.
        $visiblePaths = array_intersect_key($state['pageRegistry'][$lang]['byId'] ?? [], array_column($readable, null, 'id'));
        $identity = ['language'=>[$requested], 'assets'=>$assets, 'importance'=>$importance === [[], []] ? [] : $importance, 'paths'=>$visiblePaths,
            'compositions'=>$compositionIdentity, 'illustrations'=>[], 'inherited'=>[]];
        if ($bundledFigures !== []) {
            foreach ($bundledFigures as $figure) {
                $file = $figure['file'];
                $identity['illustrations'][$file['url']] = $file['export'];
                $compositionMedia[$file['url']] = $file;
            }
        }
        // Inherited bodies contribute only on visible articles without a replacement document.
        // Reading and export must compute the same edition for the paired projections.
        $identity['inherited'] = array_diff_key(array_intersect_key($state['pageBodies'] ?? [],
            array_column($readable, null, 'id')), $compositions);
        $documents = self::documents($state, $articles, $registry['groups'], $lang, $compositions);
        foreach (array_intersect_key($bundledFigures, $documents) as $id => $figure) {
            $documents[$id]['body'][] = $figure['node'];
        }
        $pages = [];
        $inclusions = [];
        foreach ($documents as $id => $doc) {
            if (!$wanted($id, isset($articles[$id]))) {
                continue;
            }
            try {
                $pages[$id] = PageResolver::resolve(
                    (string)$id, $documents, $articles, $registry['groups'], $assets, $lang, $export, $compositions,
                    $inclusions[$id], $bundledFigures,
                );
            } catch (DomainException $error) {
                if (!isset($compositions[$id]) && $error->getCode() !== 404) {
                    throw $error;
                }
            }
        }
        // A public source edition can change without altering the article's citation text.
        // Include the same public citation bindings in the paired read and export identities.
        $sourceKeys = [];
        $sourceEditions = [];
        // A paired export uses the reading edition's bindings. Read builds reuse their resolved pages.
        $readingSources = $export ? $only['sources'] ?? ReadingSource::index($state, $requested)
            : ReadingSource::fromPages($catalog, $pages, $requested);
        foreach ($readingSources as $key => $record) {
            foreach ($record['references'] as $ref) {
                $sourceKeys[$ref['citationId']] = $key;
            }
            if (!$export) {
                $sourceEditions[$key] = array_intersect_key($record, ['edition'=>true, 'editionLabel'=>true]);
            }
        }
        ksort($sourceKeys, SORT_STRING);
        // Each subject has its own digest, so that no copy of the whole catalogue is made and a group can be computed alone.
        $citations = [];
        foreach ($sourceKeys as $citation => $key) {
            $citations[rawurldecode(explode(':', $citation, 2)[0])][$citation] = $key;
        }
        $visible = [array_column($readable, null, 'id'), array_column($reusable, null, 'id'), $partial];
        $digests = [];
        foreach (array_keys($visible[0] + $visible[1] + $visible[2] + $citations) as $id) {
            if ($wanted($id, isset($articles[$id]))) {
                $digests[$id] = hash('sha256', serialize([$visible[0][$id] ?? null, $visible[1][$id] ?? null, $visible[2][$id] ?? null, $citations[$id] ?? []]));
            }
        }
        unset($visible, $citations);
        $edition = self::edition($identity, $digests);
        if ($export) {
            $sourceKeys = [];
        }
        foreach ($calendar as $id => $view) {
            if (!$wanted($id, isset($articles[$id]))) {
                continue;
            }
            if (isset($pages[$id])) {
                foreach (['body','sources','credits'] as $field) {
                    array_push($pages[$id][$field], ...$view[$field]);
                }
            } elseif (!isset($registry['bySlug'][$view['slug']])) {
                $registry['byId'][$id] = $view['slug'];
                $registry['bySlug'][$view['slug']] = $id;
                $pages[$id] = $view + ['id'=>$id,'revision'=>1,'lang'=>$lang,'subject_id'=>null,'parents'=>[],'technical'=>null];
            }
        }
        $urls = [];
        $reviewedMedia = [];
        foreach ($pages as $id => &$page) {
            if ($compositionMedia !== []) {
                $reviewedMedia += self::mediaUrls($page['body']);
            }
            $slug = $registry['byId'][$id] ?? null;
            $page['url'] = $urls[$id] = self::url($slug, $lang, $requested);
            $page['edition'] = $edition;
        }
        unset($page);
        $assets += array_intersect_key($compositionMedia, $reviewedMedia);
        $parents = [];
        foreach (array_intersect_key($pages, $documents) as $id => $parent) {
            foreach ($inclusions[$id] ?? [] as $anchor => $target) {
                $parents[$target][] = ['id'=>(string)$id,'title'=>$parent['title'], 'lang'=>$parent['lang'],'anchor'=>(string)$anchor];
                if (isset($pages[$target])) {
                    $pages[$target]['parents'][] = end($parents[$target]);
                }
            }
        }
        $legacy = array_intersect($state['legacyPaths'] ?? [], array_keys($articles));
        // Keep extract-only records out of navigation, inclusions and whole downloads.
        $extracts = [];
        if ($export) {
            // A reviewed composition cannot fall back to a generated extract.
            foreach (array_diff_key($partial, $pages, $compositions) as $id => $article) {
                if (!$wanted($id, true)) {
                    continue;
                }
                $single = [$id=>$article];
                $doc = ArticlePages::document($article, $single, $lang);
                $page = PageResolver::resolve((string)$id, [$id=>$doc], $single, [], [], $lang, true);
                $page['edition'] = $edition;
                $page['technical'] = null;
                $page['_incompleteSections'] = $article['_incompleteSections'];
                $extracts[$id] = $page;
            }
        }
        $library = compact('pages','urls','registry','assets','legacy','edition','sourceKeys','sourceEditions','extracts');
        return $only === null ? $library : $library + compact('parents', 'digests', 'identity');
    }

    /** What two groups know of the whole edition. */
    public static function together(array $one, array $other): array
    {
        foreach ($other as $name => $rows) {
            $one[$name] = ($one[$name] ?? []) + $rows;
        }
        return $one;
    }

    /** The name of an edition: what all its pages share, then every subject. The order in which they were computed does not matter. */
    public static function edition(array $identity, array $digests): string
    {
        ksort($digests, SORT_STRING);
        foreach ($identity as &$rows) {
            ksort($rows, SORT_STRING);
        }
        unset($rows);
        $name = hash_init('sha256');
        hash_update($name, serialize([8, $identity]));
        foreach ($digests as $id => $digest) {
            hash_update($name, "\n$id $digest");
        }
        return hash_final($name);
    }

    public static function url(int|string|null $slug, string $lang, string $requested): string
    {
        return PagePaths::withLanguage($slug !== null ? "/$lang/wiki/" . rawurlencode((string)$slug) : "/$lang/help/reading", $requested);
    }

    private static function mediaUrls(array $nodes): array
    {
        $urls = [];
        foreach ($nodes as $node) {
            if (isset($node['media']['url'])) {
                $urls[$node['media']['url']] = true;
            }
            $urls += self::mediaUrls($node['children'] ?? []);
        }
        return $urls;
    }

    private static function calendarImportance(array $calendar): array
    {
        $sections = [];
        foreach ($calendar as $id => $view) {
            foreach ($view['body'] as $node) {
                if ($node['key'] === 'calendar-importance') {
                    $sections[$id] = $node;
                }
            }
        }
        return $sections;
    }
}

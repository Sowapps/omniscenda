<?php

declare(strict_types=1);

namespace App\PrivateV1;

final class WikiHtml
{
    private const LABELS = [
        'en' => [
            'chooser'=>'Several subjects share this title. Choose the one you want to read about.',
            'group'=>'Disambiguation', 'exact'=>'Exact title',
            'skip' => 'Skip to content', 'search' => 'Search', 'query' => 'Search knowledge', 'hint' => 'Subject or keyword',
            'member' => 'Member area', 'interfaceLanguage' => 'Interface language',
            'light' => 'Light theme', 'languageUnavailable' => 'No equivalent page is available.',
            'themeUnsaved' => 'The theme could only be applied to this page.',
            'invalidSearch' => 'Invalid search', 'results' => 'Search results', 'resultsFor' => 'Results for “%s”',
            'searchQuery' => 'Query “%s”', 'oneResult' => '1 result on this page', 'resultCount' => '%d results on this page',
            'empty' => 'No results on this page.', 'requests' => 'Knowledge requests',
            'clarifyMeasurement' => 'Which bridge measurement do you mean?',
            'contributions'=>'Contributions', 'notifications'=>'Notifications',
            'discover'=>'Explore the project', 'project'=>'How does Omniscenda work?',
            'overview'=>'The same information can appear in an article and a technical record. See where it comes from and how it changes over time.',
            'read'=>'Read the article', 'need'=>'Ask your question', 'ask'=>'Ask',
            'next' => 'Next results', 'home' => 'Explore the catalogue', 'back' => 'Back to search',
            'intro' => 'Explore articles and trace the facts back to their sources.',
            'location' => 'Page location', 'subarticle' => 'Subarticle', 'articlePath' => 'Article path',
            'parentReturn' => 'Back to the parent article',
            'contents' => 'Contents', 'views' => 'Article views', 'wiki' => 'Wiki',
            'formatted' => 'Formatted', 'raw' => 'Raw',
            'languageNames' => ['en'=>'English', 'fr'=>'French'],
            'technical' => 'Technical record', 'export' => 'Export', 'parents' => 'Included in',
            'history' => 'History', 'extract' => 'Export a section', 'sourceDetails' => 'Edition and citations',
            'externalSource' => 'Open the source (external site)',
            'textLanguage' => 'Text language',
            'original' => 'Read the standalone page', 'subarticleLink' => 'Open the full subarticle',
            'transcript' => 'Transcript',
            'sources' => 'Sources', 'reference' => 'Reference', 'credits' => 'Credits',
            'evidence' => 'Technical sources', 'facts' => 'Facts', 'relations' => 'Relations',
            'keyFacts' => 'Key facts', 'reportError' => 'Report an error', 'relatedSubjects' => 'Related subjects', 'relatedTo' => 'Related subject',
            'id' => 'Identifier', 'slug' => 'URL identifier', 'type' => 'Type',
            'lang' => 'Language', 'revision' => 'Revision', 'edition' => 'Edition',
            'documented' => 'Documented', 'estimated' => 'Estimated', 'disputed' => 'Disputed',
            'unknown' => 'Unknown', 'missingValue' => 'No value recorded',
            'identifiers' => 'Technical identifiers', 'consulted' => 'Read on',
            'status' => 'Status', 'toComplete' => 'To complete', 'toCompleteReasons' => ['short'=>'the text is still short'],
        ],
        'fr' => [
            'chooser'=>'Plusieurs sujets portent ce titre. Choisissez celui que vous voulez lire.',
            'group'=>'Homonymie', 'exact'=>'Titre exact',
            'skip' => 'Aller au contenu', 'search' => 'Rechercher', 'query' => 'Rechercher dans les connaissances',
            'hint' => 'Sujet ou mot-clé',
            'member' => 'Espace membre', 'interfaceLanguage' => 'Langue de l’interface',
            'light' => 'Thème clair', 'languageUnavailable' => 'Aucune page équivalente disponible.',
            'themeUnsaved' => 'Le thème s’applique uniquement à cette page.',
            'invalidSearch' => 'Recherche invalide', 'results' => 'Résultats de recherche', 'resultsFor' => 'Résultats pour « %s »',
            'searchQuery' => 'Recherche « %s »', 'oneResult' => '1 résultat sur cette page', 'resultCount' => '%d résultats sur cette page',
            'empty' => 'Aucun résultat sur cette page.', 'requests' => 'Demandes de connaissances',
            'clarifyMeasurement' => 'Quelle mesure du pont comparer ?',
            'contributions'=>'Contributions', 'notifications'=>'Notifications',
            'discover'=>'Découvrir le projet', 'project'=>'Comment fonctionne Omniscenda ?',
            'overview'=>'Une même information peut apparaître dans une fiche wiki et dans une fiche technique. Retrouvez son origine et suivez son évolution au fil des versions.',
            'read'=>'Lire la fiche', 'need'=>'Posez votre question', 'ask'=>'Demander',
            'next' => 'Résultats suivants', 'home' => 'Explorer le catalogue', 'back' => 'Retour aux résultats',
            'intro' => 'Explorez les connaissances et remontez aux sources.',
            'location' => 'Emplacement de la page', 'subarticle' => 'Fiche incluse', 'articlePath' => 'Chemin de la fiche',
            'parentReturn' => 'Retour à la fiche parente',
            'contents' => 'Sommaire', 'views' => 'Vues de la fiche', 'wiki' => 'Wiki',
            'formatted' => 'Formaté', 'raw' => 'Brut',
            'languageNames' => ['en'=>'anglais', 'fr'=>'français'],
            'technical' => 'Fiche technique', 'export' => 'Exporter', 'parents' => 'Dans',
            'history' => 'Historique', 'extract' => 'Exporter une section', 'sourceDetails' => 'Édition et citations',
            'externalSource' => 'Consulter la source (site externe)',
            'textLanguage' => 'Langue du texte',
            'original' => 'Lire la page autonome', 'subarticleLink' => 'Ouvrir la fiche complète',
            'transcript' => 'Transcription',
            'sources' => 'Sources', 'reference' => 'Référence', 'credits' => 'Crédits',
            'evidence' => 'Sources de la fiche technique', 'facts' => 'Faits', 'relations' => 'Relations',
            'keyFacts' => 'Repères', 'reportError' => 'Signaler une erreur', 'relatedSubjects' => 'Sujets liés', 'relatedTo' => 'Sujet lié',
            'id' => 'Identifiant', 'slug' => 'Identifiant d’URL', 'type' => 'Type',
            'lang' => 'Langue', 'revision' => 'Révision', 'edition' => 'Édition',
            'documented' => 'Documenté', 'estimated' => 'Estimé', 'disputed' => 'Contesté',
            'unknown' => 'Inconnu', 'missingValue' => 'Information non établie',
            'identifiers' => 'Identifiants techniques', 'consulted' => 'Consultée le',
            'status' => 'État', 'toComplete' => 'À compléter', 'toCompleteReasons' => ['short'=>'le texte est encore court'],
        ],
    ];

    /** The catalogue names its domains in French. The list of subjects to complete is shown like a domain. */
    private const DOMAINS = [
        'architecture'=>'Architecture', 'arts'=>'Arts', 'astronomie'=>'Astronomy', 'geographie'=>'Geography', 'histoire'=>'History',
        'informatique'=>'Computing', 'mathematiques'=>'Mathematics', 'medecine'=>'Medicine', 'philosophie'=>'Philosophy',
        'physique'=>'Physics', 'techniques'=>'Engineering', 'eau'=>'Water', 'alimentation'=>'Food', 'climat'=>'Climate',
        'biologie'=>'Biology', 'bio-informatique'=>'Bioinformatics', 'societe'=>'Society', 'personnalites'=>'People', 'langues'=>'Languages',
        'sources-et-preuves'=>'Sources and evidence', 'web'=>'Web', 'intelligence-artificielle'=>'Artificial intelligence',
        'gestion-des-connaissances'=>'Knowledge management', KnowledgeStatus::TO_COMPLETE=>'Articles to complete',
    ];

    /** Where the texts of the page being rendered are cut. */
    private static array $layouts = [];
    private static array $links = [];

    /** Render a resolved, rights-filtered projection without fetching visitor data. */
    public static function render(
        ?array $page,
        array $urls,
        string $lang,
        string $query,
        array $hits,
        array $options = [],
    ): string {
        $lang = $lang === 'fr' ? 'fr' : 'en';
        $t = self::LABELS[$lang];
        $wikiHome = $options['homePath'] ?? "/$lang/wiki/";
        $requested = $options['contentLanguage'] ?? $lang;
        $searchUrl = PagePaths::withLanguage($wikiHome, $requested, ['q'=>$query]);
        $hasQuery = trim($query) !== '';
        if ($hasQuery) {
            foreach ($urls as &$url) {
                if (($readerPath = self::path($url)) !== null) {
                    $url = self::withQuery($readerPath, $query);
                }
            }
            unset($url);
            if (($view = self::path($options['view'] ?? null)) !== null) {
                $options['view'] = self::withQuery($view, $query);
            }
        }
        $error = $options['error'] ?? '';
        $examples = $options['examples'] ?? [];
        $domain = $page === null && !$hasQuery && $error === '' ? ($options['domain'] ?? null) : null;
        $isHome = $page === null && !$hasQuery && $error === '' && !isset($options['detail']) && $domain === null;
        $isSearch = $page === null && $hasQuery && !isset($options['detail']);
        $term = $isSearch ? self::escape($query) : '';
        $querySummary = $isSearch ? '<p class="search-summary">'
            . sprintf($t['searchQuery'], '<bdi>' . $term . '</bdi>') . '</p>' : '';
        $brand = 'Omniscenda';
        $queryError = $error !== '' && ($options['queryError'] ?? false);
        $errorTitle = $queryError ? $t['invalidSearch'] : $error;
        $title = $error !== '' ? $errorTitle : ($page['title'] ?? ($hasQuery ? $t['results'] : $brand));
        if ($options['chooser'] ?? false) {
            $title .= ' — ' . $t['group'];
        }
        $prefix = self::idPrefix($page['body'] ?? []);
        $title = $domain === null ? $title : self::domainName($domain, $lang);
        $title = $options['detail']['title'] ?? $title;
        if (isset($options['detail']) && $options['kind'] !== 'history') {
            $title = SourceName::split($title, $options['detail']['url'] ?? '')['name'];
        }
        $mainId = $prefix . 'content';
        $alternate = self::path($options['alternate'] ?? null);
        if ($page !== null && $alternate !== null && preg_match('~^/(?:fr|en)/wiki/?(?:\?|$)~', $alternate)) {
            $alternate = null;
        }
        $html = '<!doctype html><html lang="' . $lang . '"><head><meta charset="utf-8">'
            . '<meta name="viewport" content="width=device-width, initial-scale=1">'
            . '<title>' . self::escape($title . ($title === $brand ? '' : ' · ' . $brand)) . '</title>'
            . '<link rel="icon" type="image/svg+xml" href="/omniscenda.svg">'
            . (($options['omitReaderAssets'] ?? false) ? '' : '<link rel="stylesheet" href="/reader/wiki.css">'
                . '<script defer src="/reader/wiki.js"></script>')
            . '</head><body>'
            . '<a class="skip" href="#' . $mainId . '">' . $t['skip'] . '</a>'
            . '<header class="masthead"><div class="masthead-inner">'
            . '<a class="brand" href="' . self::escape(PagePaths::withLanguage($wikiHome, $requested)) . '">'
            . '<img class="mark" src="/omniscenda.svg" alt="" width="34" height="34">'
            . '<span>OmniScenda</span></a>';
        $search = self::searchForm($wikiHome, $query, $t, $requested, $queryError);
        $html .= ($isHome ? '' : $search) . '<div class="masthead-actions">'
            . self::memberMenu($lang, $t)
            . self::preferences($lang, $query, $t, $alternate)
            . '</div></div>'
            . '<span class="theme-note" role="status" data-wiki-theme-status="'
            . self::escape($t['themeUnsaved']) . '"></span>'
            . '</header><main id="' . $mainId . '" tabindex="-1" class="frame'
            . ($isHome ? ' atlas' : ($isSearch || $domain !== null ? ' search-page' : '')) . '">';

        if ($error !== '') {
            $html .= '<h1>' . self::escape($errorTitle) . '</h1>';
            if ($queryError) {
                $html .= '<p id="query-error">' . self::escape($error) . '</p>';
            } elseif (($options['hint'] ?? '') !== '') {
                $hint = self::escape($options['hint']);
                $html .= ($options['restart'] ?? false)
                    ? '<p><a href="' . self::escape($wikiHome) . '">' . $hint . '</a></p>'
                    : '<p>' . $hint . '</p>';
            }
            $html .= $querySummary;
            if ($queryError) {
                $html .= self::examples($examples, $wikiHome, $lang, $requested, true);
            }
        } elseif (isset($options['detail'])) {
            $html .= ReadingHtml::render($options['kind'], $options['detail'], $urls, $requested);
        } elseif ($page !== null) {
            $html .= self::page($page, $urls, $t, $lang, $prefix, $hasQuery ? $searchUrl : null, $options);
        } elseif ($domain !== null) {
            [$results, $shown] = self::destinations($hits, $urls, $t, [], $lang);
            $html .= '<nav class="page-location" aria-label="' . $t['location'] . '"><ol><li>'
                . self::link($t['wiki'], PagePaths::withLanguage($wikiHome, $requested)) . '</li><li aria-current="page">' . $t['home'] . '</li></ol></nav>'
                . '<h1' . self::domainLanguage($domain, $lang) . '>' . self::escape($title) . '</h1><p class="search-summary">' . self::subjects($shown, $lang) . '</p>' . $results;
        } elseif ($hasQuery) {
            $exact = 0;
            foreach ($hits as &$hit) {
                if (($hit['reason'] ?? '') === $t['exact']) {
                    ++$exact;
                    $hit['reason'] = '';
                }
            }
            unset($hit);
            [$results, $shown] = self::destinations($hits, $urls, $t, $options['searchParents'] ?? [], $lang, $query);
            $filter = $options['comparison'] ?? null;
            $choices = $options['choices'] ?? [];
            if ($choices !== []) {
                $html .= '<h1>' . $t['clarifyMeasurement'] . '</h1>' . $querySummary;
                $html .= self::clarify($choices, $wikiHome, $lang, $requested);
            } else {
                $summary = match ($shown) {
                    0 => $t['empty'],
                    1 => $t['oneResult'],
                    default => sprintf($t['resultCount'], $shown),
                };
                $html .= '<h1 aria-describedby="search-summary">'
                    . sprintf($t['resultsFor'], '<bdi class="search-term">' . $term . '</bdi>')
                    . '</h1><p id="search-summary" class="search-summary">' . $summary . '</p>';
                if ($filter !== null) {
                    $html .= '<p class="context">' . self::escape(MeasureGuide::description($filter, $lang)) . '</p>';
                }
            }
            if ($exact > 1) {
                $html .= '<p class="context">' . $t['chooser'] . '</p>';
            }
            if ($results !== '') {
                $html .= $results;
            } elseif ($filter !== null && $choices === []) {
                $html .= self::emptyComparison($filter, $lang);
            } elseif (($options['stated']['near'] ?? []) !== []) {
                $html .= self::nearFacts($options['stated']['near'], $lang);
            }
            if (($next = self::path($options['next'] ?? null)) !== null) {
                $html .= '<p class="search-next">' . self::link($t['next'], $next, ' rel="next"') . '</p>';
            }
            $html .= ReadingHtml::comparisonExplanations($options['comparisonExplanations'] ?? ['items'=>[]], $lang);
            $html .= self::examples($examples, $wikiHome, $lang, $requested);
        } else {
            $html .= '<div class="atlas-search"><h1>OmniScenda</h1>'
                . '<p>' . $t['intro'] . '</p>' . $search . self::examples($examples, $wikiHome, $lang, $requested) . '</div>'
                . self::home($options['home'] ?? [], $urls, $lang, $requested, $t, $options['domains'] ?? []);
        }

        return $html . '</main></body></html>';
    }

    private static function examples(array $groups, string $home, string $lang, string $requested, bool $retry = false): string
    {
        if ($groups === []) {
            return '';
        }
        $fr = $lang === 'fr';
        $label = $retry ? ($fr ? 'Exemples avec résultats' : 'Examples with results')
            : ($fr ? 'Exemples de recherche' : 'Search examples');
        $html = '<details class="query-guide"' . ($retry ? ' open' : '') . '><summary>' . $label
            . '</summary><div class="query-list"><p>' . ($fr
                ? 'Essayez un exemple, puis ajustez la valeur dans la barre de recherche. Un nombre ou une date convient à tous les sujets : « altitude > 500 m », « découverte avant 1900 », « travaux entre 1960 et 1970 ».'
                : 'Try an example, then edit the value in the search bar. A number or a date suits every subject: “elevation > 500 m”, “discovery before 1900”, “works between 1960 and 1970”.')
            . '</p>';
        $open = ' open';
        foreach ($groups as $group => $queries) {
            $html .= '<details name="example-topic"' . $open . '><summary>' . self::escape($group) . '</summary><ul>';
            $open = '';
            foreach ($queries as $q) {
                $html .= '<li>' . self::link($q, PagePaths::withLanguage($home, $requested, ['q'=>$q])) . '</li>';
            }
            $html .= '</ul></details>';
        }
        return $html . '</div></details>';
    }

    private static function clarify(array $choices, string $home, string $lang, string $requested): string
    {
        $fr = $lang === 'fr';
        $html = '<ul class="query-choices">';
        foreach ($choices as $choice) {
            $q = $choice['query'];
            $label = $choice['property'] === 'length'
                ? ($fr ? 'Longueur du pont' : 'Bridge length')
                : ($fr ? 'Hauteur du pont' : 'Bridge height');
            $html .= '<li>' . self::link($label, PagePaths::withLanguage($home, $requested, ['q'=>$q])) . '</li>';
        }
        return $html . '</ul>';
    }

    /** Why nothing answers: the values that bear these words and do not prove the condition. */
    private static function nearFacts(array $rows, string $lang): string
    {
        $fr = $lang === 'fr';
        $html = '<p>' . ($fr ? 'Des fiches parlent de ces mots, mais aucune valeur ne répond à la condition. Vérifiez le nombre et son unité.'
            : 'Knowledges have these words, but no value proves the condition. Check the number and its unit.') . '</p><ul class="context">';
        foreach ($rows as [$title, $label, $value]) {
            $html .= '<li>' . self::escape($title) . ' · ' . self::escape($label) . ' <strong>' . self::escape($value) . '</strong></li>';
        }
        return $html . '</ul>';
    }

    private static function emptyComparison(array $filter, string $lang): string
    {
        $fr = $lang === 'fr';
        if ($filter['comparable']) {
            return '<p>' . ($fr
                ? 'Essayez une autre valeur.'
                : 'Try a different value.') . '</p>';
        }
        return '<p>' . ($fr
            ? 'Cette édition ne contient aucune mesure comparable pour cette recherche.'
            : 'This edition has no comparable measurements for this search.') . '</p><p class="context">' . ($fr
            ? 'Seules les mesures sourcées et non contestées sont retenues.'
            : 'Only sourced, undisputed measurements qualify.') . '</p>';
    }

    private static function searchForm(string $wikiHome, string $query, array $t, string $requested, bool $queryError): string
    {
        return '<form class="search" role="search" method="get" action="' . $wikiHome . '">'
            . (strlen($requested) > 2 ? '<input type="hidden" name="lang" value="' . self::escape($requested) . '">' : '')
            . self::icon('search') . '<input type="search" name="q" maxlength="512" aria-label="' . self::escape($t['query'])
            . '" placeholder="' . $t['hint'] . '" value="' . self::escape($query) . '"'
            . ($queryError ? ' aria-invalid="true" aria-describedby="query-error"' : '') . '>'
            . '<button type="submit"><span>' . $t['search'] . '</span>' . self::icon('search') . '</button></form>';
    }

    private static function preferences(string $lang, string $query, array $t, ?string $alternate): string
    {
        $names = ['en' => 'English', 'fr' => 'Français'];
        $other = $lang === 'fr' ? 'en' : 'fr';
        $html = '<details class="preferences" name="wiki-menu" data-wiki-preferences>'
            . '<summary aria-label="' . $t['interfaceLanguage'] . ' · ' . $names[$lang] . '">'
            . self::icon('globe') . strtoupper($lang) . self::icon('down')
            . '</summary><div class="preferences-panel"><div class="preference-group"><p>' . $t['interfaceLanguage']
            . '</p><div class="preference-options"><span aria-current="true"' . self::language($lang) . '>'
            . $names[$lang] . '</span>';
        if ($alternate !== null) {
            $html .= self::link($names[$other], trim($query) === '' ? $alternate : self::withQuery($alternate, $query),
                self::language($other) . ' hreflang="' . $other . '" data-wiki-alternate');
        }
        $html .= '</div>';
        if ($alternate === null) {
            $html .= '<p class="preference-note">' . $t['languageUnavailable'] . '</p>';
        }
        return $html . '</div></div></details>'
            . '<label class="theme-switch" title="' . $t['light'] . '">'
            . '<input type="checkbox" role="switch" aria-label="' . $t['light'] . '" data-wiki-theme>'
            . self::icon('sun') . self::icon('moon') . '</label>';
    }

    private static function memberMenu(string $lang, array $t): string
    {
        $suffix = '/?lang=' . $lang;
        $html = '<details class="member" name="wiki-menu"><summary title="' . $t['member']
            . '" aria-label="' . $t['member'] . '">' . self::icon('person') . '</summary>'
            . '<div class="preferences-panel"><strong>' . $t['member'] . '</strong>';
        foreach ([
            ['/requests', 'requests', 'clipboard'],
            ['/contribute', 'contributions', 'pencil'],
            ['/inbox', 'notifications', 'bell'],
        ] as [$path, $label, $icon]) {
            $html .= '<a href="' . self::escape($path . $suffix) . '">' . self::icon($icon)
                . '<span>' . self::escape($t[$label]) . '</span></a>';
        }
        return $html . '</div></details>';
    }

    private static function icon(string $name): string
    {
        $path = match ($name) {
            'person' => 'M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21a8 7 0 0 1 16 0',
            'clipboard' => 'M9 4H5v18h14V4h-4M9 2h6v4H9zM8 11h8m-8 5h8',
            'pencil' => 'm14 5 5 5M3 21l5-1 13-13a2 2 0 0 0 0-3l-1-1a2 2 0 0 0-3 0L4 16z',
            'bell' => 'M18 8a6 6 0 0 0-12 0c0 6-3 7-3 9h18c0-2-3-3-3-9m-8 12a2 2 0 0 0 4 0',
            'globe' => 'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M2 12h20M12 2C6 7 6 17 12 22C18 17 18 7 12 2',
            'down' => 'M6 9l6 6 6-6',
            'sun' => 'M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 1v2m0 18v2M1 12h2m18 0h2M4 4l1.5 1.5m13 13L20 20M4 20l1.5-1.5m13-13L20 4',
            'moon' => 'M21 13A9 9 0 0 1 11 3a9 9 0 1 0 10 10Z',
            'search' => 'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0M16 16l5 5',
            'arrow' => 'M3 12h17m-6-6 6 6-6 6',
            'book' => 'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14',
            'data' => 'M3 4h18v16H3zM3 10h18M3 15h18M10 10v10',
            'clock' => 'M3 6v5h5M3 11a9 9 0 1 1 2.5 7M12 7v5l3 2',
        };
        return '<svg class="icon icon-' . $name . '" aria-hidden="true" viewBox="0 0 24 24" width="20" height="20">'
            . '<path d="' . $path . '"/></svg>';
    }

    private static function domainName(array $domain, string $lang): string
    {
        return $lang === 'fr' ? $domain['name'] : (self::DOMAINS[$domain['slug']] ?? $domain['name']);
    }

    private static function domainLanguage(array $domain, string $lang): string
    {
        return $lang === 'fr' || isset(self::DOMAINS[$domain['slug']]) ? '' : self::language('fr');
    }

    private static function subjects(int $count, string $lang): string
    {
        return $count . ($lang === 'fr' ? ($count === 1 ? ' fiche' : ' fiches') : ($count === 1 ? ' article' : ' articles'));
    }

    private static function home(array $rows, array $urls, string $lang, string $requested, array $t, array $domains = []): string
    {
        $examples = self::homeExamples($rows, $urls, $lang, $requested);
        $hasProject = isset($examples['omniscenda']);
        unset($examples['omniscenda']);
        [$highlights] = self::destinations(array_values($examples), $urls, $t, [], $lang);
        if ($domains !== []) {
            // Every domain, with its number of subjects, says more than a few examples.
            $highlights = '<ul class="domains">' . implode('', array_map(static fn(array $domain): string =>
                '<li><a href="' . self::escape($domain['url']) . '"><strong' . self::domainLanguage($domain, $lang) . '>' . self::escape(self::domainName($domain, $lang))
                . '</strong><span>' . self::subjects($domain['count'], $lang) . '</span></a></li>', $domains)) . '</ul>';
        }
        // Right under the search, so that a reader who found nothing asks without looking for the way.
        $html = !Application::submissionsOpen() ? '' : '<div class="request-prompt"><label><strong>' . $t['need'] . '</strong>'
            . '<input type="text" maxlength="4000" autocomplete="off" data-question></label>'
            . '<a href="/requests/?lang=' . $lang . '">' . $t['ask'] . self::icon('arrow') . '</a></div>';
        if ($highlights !== '') {
            $html .= '<section class="atlas-examples" aria-labelledby="atlas-explore"><h2 id="atlas-explore">'
                . $t['home'] . '</h2>' . $highlights . '</section>';
        }

        if ($hasProject) {
            // Derive the links from the canonical, readable project page in this edition.
            $article = $urls['omniscenda'];
            $technical = PagePaths::withLanguage(explode('?', $article, 2)[0] . '/technical', $requested);
            $history = PagePaths::withLanguage("/$lang/history/omniscenda", $requested);
            $html .= '<section class="project" aria-labelledby="atlas-project">'
                . '<img src="/reader/layers.svg" alt="" width="330" height="210">'
                . '<div><strong>' . $t['discover'] . '</strong><h2 id="atlas-project">' . $t['project'] . '</h2>'
                . '<p>' . $t['overview'] . '</p><div class="project-links">';
            foreach ([[$article, 'book', 'read'], [$technical, 'data', 'technical'], [$history, 'clock', 'history']] as [$url, $icon, $label]) {
                $html .= '<a href="' . self::escape($url) . '">' . self::icon($icon) . $t[$label] . '</a>';
            }
            $html .= '</div></div></section>';
        }
        return $html;
    }

    private static function homeExamples(array $rows, array $urls, string $lang, string $requested): array
    {
        $candidates = [];
        $fields = array_flip(['id', 'title', 'lang', 'context', 'context_lang']);
        foreach ($rows as $item) {
            $id = (string) ($item['id'] ?? '');
            $path = self::path($urls[$id] ?? null);
            $slugPath = explode('?', $path ?? '', 2)[0];
            if ($id === '' || str_starts_with($id, 'group-') || str_starts_with($id, 'osdemo-')
                || trim($item['title'] ?? '') === ''
                || !self::isArticlePath($slugPath, $lang)
                || $path !== PagePaths::withLanguage($slugPath, $requested)) {
                continue;
            }
            $candidates[$id] ??= array_intersect_key($item, $fields);
        }

        // Keep the project slot and order other candidates independently of title or input order.
        $project = array_intersect_key($candidates, ['omniscenda'=>true]);
        unset($candidates['omniscenda']);
        uksort($candidates, static fn($a, $b): int => (crc32((string)$a) <=> crc32((string)$b))
            ?: strcmp((string)$a, (string)$b));

        $types = [];
        $diverse = [];
        $seenPaths = $project === [] ? [] : [$urls['omniscenda']=>true];
        foreach ($candidates as $id => $item) {
            $path = $urls[$id];
            if (isset($seenPaths[$path])) {
                unset($candidates[$id]);
                continue;
            }
            $seenPaths[$path] = true;
            $type = mb_strtolower(trim($item['context'] ?? ''), 'UTF-8');
            if ($type !== '' && !isset($types[$type])) {
                $types[$type] = true;
                $diverse[$id] = $item;
            }
        }
        return array_slice($project + $diverse + $candidates, 0, 3, true);
    }

    private static function page(
        array $page,
        array $urls,
        array $t,
        string $lang,
        string $prefix,
        ?string $searchUrl,
        array $options,
    ): string {
        $article = $page['technical'] ?? null;
        $technical = ($options['technical'] ?? false) === true && $article !== null;
        $chooser = $options['chooser'] ?? false;
        $markdown = $chooser ? [] : ($options['markdown'] ?? []);
        $markdownMode = $markdown['mode'] ?? null;
        $formatted = self::path($markdown['formatted'] ?? null);
        $parents = self::parentLinks($page['parents'], $urls);
        $view = self::path($options['view'] ?? null);
        // A composed document may supply a title distinct from its subject's title.
        $titleLang = ($article['title'] ?? null) === $page['title']
            ? ($article['languages']['title']['lang'] ?? $article['lang'])
            : $page['lang'];
        $html = '<article><header class="article-header">';
        if ($searchUrl !== null) {
            $html .= '<p class="back">' . self::link($t['back'], $searchUrl) . '</p>';
        }
        $location = match (true) {
            $technical => $t['technical'],
            $chooser => $t['group'],
            $parents !== '' => $t['subarticle'],
            default => '',
        };
        if ($location !== '') {
            $html .= '<nav class="page-location" aria-label="' . $t['location'] . '"><ol><li>'
                . self::link($t['wiki'], PagePaths::withLanguage("/$lang/wiki/", $options['contentLanguage'] ?? $lang))
                . '</li>';
            if ($technical && $view !== null) {
                $html .= '<li>' . self::link($page['title'], $view, self::language($titleLang)) . '</li>';
            }
            $html .= '<li aria-current="page">' . $location . '</li></ol></nav>';
        }
        if ($markdownMode === null) {
            $html .= '<h1><span' . self::language($titleLang) . '>' . self::escape($page['title']) . '</span>'
                . ($chooser ? ' <span class="chooser-heading-note">— ' . $t['group'] . '</span>' : '') . '</h1>';
            $html .= self::languageNote($titleLang, $lang, $t);
            if (!empty($article['type'])) {
                $html .= '<p class="identity-type"' . self::language($article['languages']['type']['lang'] ?? $article['lang'])
                    . '>' . self::escape(self::typeName($article['type'], $lang)) . '</p>';
            }
        }
        if ($parents !== '') {
            $html .= '<nav class="parents" aria-label="' . $t['parentReturn'] . '"><span>' . $t['parentReturn']
                . '</span><ul>' . $parents . '</ul></nav>';
        }
        $controls = '';
        if ($markdownMode !== null) {
            $technicalView = $view !== null && str_ends_with(explode('?', $view, 2)[0], '/technical');
            $wiki = ($technicalView ? null : $view) ?? self::path($urls[$page['id'] ?? $article['id'] ?? ''] ?? null);
            if ($wiki !== null) {
                $controls .= self::link($t['wiki'], $wiki);
            }
            if ($technicalView) {
                $controls .= self::link($t['technical'], $view);
            }
            foreach (['formatted'=>$formatted, 'raw'=>self::path($markdown['raw'] ?? null)] as $mode => $url) {
                if ($mode === $markdownMode) {
                    $controls .= '<span class="selected" aria-current="page">' . $t[$mode] . '</span>';
                } elseif ($url !== null) {
                    $controls .= self::link($t[$mode], $url);
                }
            }
        } elseif ($article !== null) {
            $current = $technical ? 'technical' : 'wiki';
            $other = $technical ? 'wiki' : 'technical';
            $selected = '<span class="selected" aria-current="page">' . $t[$current] . '</span>';
            $switch = $view === null ? '' : self::link($t[$other], $view);
            $controls = $technical ? $switch . $selected : $selected . $switch;
        }
        if ($markdownMode === null && $formatted !== null) {
            $controls .= self::link('Markdown', $formatted);
        }
        if (($history = self::path($options['history'] ?? null)) !== null) {
            $controls .= self::link($t['history'], $history);
        }
        if ($article !== null && !$chooser) {
            $query = '?id=' . rawurlencode($article['id']) . '&lang=' . ($options['contentLanguage'] ?? $lang);
            $controls .= self::link($lang === 'fr' ? 'Explorer les liens' : 'Explore links', '/explore/' . $query);
            if ($markdownMode === null && (isset($options['export']) || !empty($options['extracts']))) {
                $controls .= self::link($lang === 'fr' ? 'Réutiliser' : 'Reuse', '/exports/' . $query);
            }
        }
        $export = self::path($options['export'] ?? null);
        if ($markdownMode === null && $export !== null && !$chooser) {
            $controls .= self::link($t['export'], $export, ' class="export"');
        }
        if ($controls !== '') {
            $html .= '<nav class="views" aria-label="' . self::escape($t['views']) . '">' . $controls . '</nav>';
        }

        $html .= '</header>';
        if ($markdownMode !== null) {
            $sourceLang = $markdown['lang'];
            $raw = $markdownMode === 'raw';
            $source = $markdown['source'];
            if (!$raw && $article !== null && $article['revision'] === $markdown['revision']) {
                $source = TextLayout::markdown($source, [$article['lead'], ...array_column($article['sections'], 'text')],
                    TextLayout::read([$article['id']]));
            }
            return $html . '<p class="markdown-meta">Markdown · ' . $t['revision'] . ' ' . $markdown['revision']
                . ' · ' . $t['languageNames'][$sourceLang] . '</p>'
                . '<div class="markdown-view"' . self::language($sourceLang)
                . ' data-markdown-mode="' . ($raw ? 'raw' : 'formatted') . '">'
                . ($raw ? '<h1' . self::language($titleLang) . '>' . self::escape($page['title']) . '</h1>' : '')
                . MarkdownView::render($source, $markdown['links'], $raw) . '</div></article>';
        }

        // A few values at the end of a text need a name, for the eye and for the contents.
        $body = array_map(static fn(array $node): array => $node['kind'] === 'facts' && ($node['heading'] ?? '') === '' && count($node['items'] ?? []) > 2
            ? ['heading'=>$t['keyFacts'], 'lang'=>$lang] + $node : $node, $page['body']);
        $sources = self::sources($page['sources'], $t['sources'], $prefix . 'sources', $t);
        $related = self::relatedItems($article['relations'] ?? [], $urls, $t, $lang, $technical);
        $relatedId = $prefix . 'related';
        $outline = self::outline($body);
        if ($technical) {
            $technicalSources = $article['sources'] === [] ? '' : '<ul><li>'
                . self::link($t['evidence'], '#' . $prefix . 'technical-sources') . '</li></ul>';
            $outline = '<li>' . self::link($t['technical'], '#' . $prefix . 'technical')
                . $technicalSources . '</li>' . $outline;
        }
        if (!$technical && $related !== '') {
            $outline .= '<li>' . self::link($t['relatedSubjects'], '#' . $relatedId) . '</li>';
        }
        if ($sources['html'] !== '') {
            $outline .= '<li>' . self::link($t['sources'], '#' . $prefix . 'sources') . '</li>';
        }

        $html .= '<div class="article-layout">';
        if ($outline !== '' && !$chooser) {
            $html .= '<aside class="outline"><details open><summary>' . $t['contents'] . '</summary>'
                . '<nav aria-label="' . $t['contents'] . '" data-wiki-outline><ul>' . $outline . '</ul></nav></details></aside>';
        }
        $html .= '<div class="reading">';
        if ($chooser) {
            $html .= '<p class="prose chooser-introduction">' . $t['chooser'] . '</p>';
        }
        if ($technical) {
            $reason = $t['toCompleteReasons'][$options['toComplete'] ?? ''] ?? null;
            $status = $reason === null ? '' : '<div><dt>' . $t['status'] . '</dt><dd>' . self::link($t['toComplete'],
                PagePaths::withLanguage("/$lang/wiki/", $options['contentLanguage'] ?? $lang, ['status'=>KnowledgeStatus::TO_COMPLETE])) . ($lang === 'fr' ? "\u{00A0}: " : ': ') . $reason . '</dd></div>';
            $html .= self::technical($article, $page, $urls, $t, $prefix, $related, $lang, $status);
        }
        self::$layouts = TextLayout::read([$article['id'] ?? null, ...self::included($body)]);
        self::$links = TextLinks::read([$article['id'] ?? null, ...self::included($body)]);
        self::$anchors = [];
        $html .= self::nodes($body, $urls, $sources['refs'], $t, $lang, 2, chooser: $chooser);
        self::$layouts = [];
        if (!$technical && $related !== '') {
            $html .= '<section class="endmatter"><h2 id="' . $relatedId . '" tabindex="-1">'
                . $t['relatedSubjects'] . '</h2><ul class="related">' . $related . '</ul></section>';
        }
        $html .= $sources['html'];
        if (!empty($options['extracts'])) {
            $sections = '';
            foreach ($body as $node) {
                $extract = self::path($options['extracts'][$node['key']] ?? null);
                if ($extract !== null && !empty($node['heading'])) {
                    $sections .= '<li>' . self::link($node['heading'], $extract,
                        self::language($node['lang'] ?? null)) . '</li>';
                }
            }
            if ($sections !== '') {
                $html .= '<details class="extract"><summary>' . $t['extract']
                    . '</summary><ul>' . $sections . '</ul></details>';
            }
        }

        if ($page['credits'] !== []) {
            $html .= '<section class="endmatter"><h2>' . $t['credits'] . '</h2><ul>';
            foreach ($page['credits'] as $credit) {
                $html .= '<li>' . self::escape($credit) . '</li>';
            }
            $html .= '</ul></section>';
        }
        if ($article !== null && !$chooser && !($options['omitReaderAssets'] ?? false) && ($article['lang'] ?? '') === 'fr' && preg_match('/\Aarticle-[0-9a-f]{24}\z/', (string)($article['id'] ?? '')) === 1) {
            $html .= '<p class="report">' . self::link($t['reportError'], "/admin/knowledges/{$article['id']}?lang=$lang", ' rel="nofollow"') . '</p>';
        }
        if ($chooser && $export !== null) {
            $html .= '<p class="chooser-export">' . self::link($t['export'], $export) . '</p>';
        }
        return $html . '</div></div></article>';
    }

    /** The facts already written on this page. One place bears each name. */
    private static array $anchors = [];

    /** The subjects whose text is shown inside this page. */
    private static function included(array $nodes): array
    {
        $ids = [];
        foreach ($nodes as $node) {
            if ($node['kind'] === 'include_page' && isset($node['target'])) {
                $ids[] = $node['target'];
            }
            array_push($ids, ...self::included($node['children'] ?? []));
        }
        return $ids;
    }

    private static function outline(array $nodes): string
    {
        $html = '';
        foreach ($nodes as $node) {
            $children = self::outline($node['children'] ?? []);
            $heading = $node['heading'] ?? '';
            if ($heading === '') {
                $html .= $children;
                continue;
            }
            $html .= '<li>' . self::link($heading, '#' . rawurlencode($node['key']), self::language($node['lang'] ?? null))
                . ($children === '' ? '' : '<ul>' . $children . '</ul>') . '</li>';
        }
        return $html;
    }

    private static function nodes(array $nodes, array $urls, array $refs, array $t, string $locale, int $depth,
        ?string $announced = null, bool $chooser = false): string
    {
        $html = '';
        foreach ($nodes as $node) {
            $kind = $node['kind'];
            $heading = $node['heading'] ?? '';
            $actual = $node['lang'] ?? null;
            $lang = self::language($actual);
            $anchor = ' id="' . self::escape($node['key']) . '" tabindex="-1"';
            $citations = self::citations($node['refs'] ?? [], $refs, $t, $locale);
            $headingHtml = $heading === '' ? '' : self::heading($heading, $depth, $anchor . $lang);
            $element = match ($kind) {
                'section', 'include_page' => $heading === '' ? 'div' : 'section',
                default => 'div',
            };
            $html .= '<' . $element . ($heading === '' ? $anchor : '') . ' class="node node-'
                . self::escape($kind) . '">';
            foreach ($node['aliases'] ?? [] as $alias) {
                $html .= '<span id="' . self::escape($alias) . '" tabindex="-1"></span>';
            }
            $html .= $headingHtml;

            $text = $node['text'] ?? '';
            if ($kind === 'timeline' && isset($node['calendar_method'])) {
                $html .= '<p class="calendar-method"' . $lang . '>' . self::escape($node['calendar_method']) . '</p>';
            }
            $hasText = $heading !== '' || $text !== '';
            $children = self::nodes($node['children'] ?? [], $urls, $refs, $t, $locale,
                $depth + (int)($heading !== ''), $hasText ? $actual : $announced);
            $original = in_array($kind, ['include_page', 'list'], true)
                ? self::path($urls[$node['target'] ?? ''] ?? null) : null;
            if ($hasText && $actual !== $announced) {
                $html .= self::languageNote($actual, $locale, $t);
            }
            if ($text !== '') {
                // A collection's scope note is in the interface language.
                $html .= self::prose($text, $kind === 'list' ? '' : $lang, $urls, $citations);
                $citations = '';
            }
            if ($original !== null) {
                $description = $heading === '' ? '' : ' aria-describedby="' . self::escape($node['key']) . '"';
                $label = $kind === 'include_page' ? $t['subarticleLink'] : $t['original'];
                $html .= '<p class="original">' . self::link($label, $original, $description) . '</p>';
            }

            $html .= match ($kind) {
                'layout' => self::layout($node['layout'] ?? [], $children),
                'separator' => '<hr>',
                'figure' => self::figure($node['media'] ?? [], $lang, $t),
                'list', 'facts', 'timeline' => self::items($node['items'] ?? [], $kind, $actual, $urls, $refs, $t,
                    $chooser && $node['key'] === 'meanings', true),
                default => '',
            };
            if ($kind !== 'layout') {
                $html .= $children;
            }
            $html .= $citations . '</' . $element . '>';
        }
        return $html;
    }

    private static function layout(array $options, string $children): string
    {
        $flow = $options['flow'] ?? 'stack';
        $count = $flow === 'stack' ? 1 : ($options['count'] ?? 'auto');
        $width = $options['min_width_em'] ?? ($flow === 'gallery' ? 12 : 20);
        return '<div class="columns" data-gap="' . self::escape($options['gap'] ?? 'normal')
            . '" data-width="' . max(8, min(80, (float)$width)) . '" data-count="'
            . max(1, min(12, $count === 'auto' ? 12 : (int)$count)) . '">' . $children . '</div>';
    }

    private static function heading(string $text, int $depth, string $attributes): string
    {
        if ($depth <= 6) {
            return '<h' . $depth . $attributes . '>' . self::escape($text) . '</h' . $depth . '>';
        }
        return '<div class="deep-heading" role="heading" aria-level="' . $depth . '"' . $attributes
            . '>' . self::escape($text) . '</div>';
    }

    private static function prose(string $text, string $lang, array $urls, string $citations = ''): string
    {
        $blocks = TextLayout::blocks($text, self::$layouts, self::$links);
        $html = '';
        foreach ($blocks as $index => [$kind, $pieces]) {
            $pieces = array_map(static fn (string $piece): string => self::inline($kind === 'ul' ? TextLayout::item($piece) : $piece, $urls), $pieces);
            if ($index === array_key_last($blocks)) {
                $pieces[array_key_last($pieces)] .= $citations;
            }
            $html .= $kind === 'ul'
                ? '<ul class="prose"' . $lang . '><li>' . implode('</li><li>', $pieces) . '</li></ul>'
                : '<p class="prose"' . $lang . '>' . $pieces[0] . '</p>';
        }
        return $html;
    }

    private static function inline(string $text, array $urls): string
    {
        $parts = preg_split('/\[([^\[\]\r\n]+)\]\(([^()\s]+)\)/u', $text, -1, PREG_SPLIT_DELIM_CAPTURE);
        $rendered = '';
        foreach (array_chunk($parts ?: [$text], 3) as $part) {
            $rendered .= self::escape(TextLayout::together($part[0]));
            if (isset($part[2])) {
                $url = self::path($urls[$part[2]] ?? null);
                $rendered .= $url === null ? self::escape($part[1]) : self::link($part[1], $url);
            }
        }
        return $rendered;
    }

    private static function figure(array $media, string $lang, array $t): string
    {
        $url = self::path($media['url'] ?? null);
        $mime = $media['mime'] ?? '';
        $alt = $media['alt'] ?? '';
        $caption = $media['caption'] ?? '';
        $credit = $media['credit'] ?? '';
        $license = $media['license'] ?? '';
        $transcript = $media['transcript'] ?? '';
        $languages = $media['languages'] ?? [];
        $accessibleName = $alt !== '' ? $alt : $caption;
        $nameLang = self::language($languages[$alt !== '' ? 'alt' : 'caption'] ?? null) ?: $lang;
        $markup = '';
        if ($url !== null && str_starts_with($mime, 'image/')) {
            $markup = '<img src="' . self::escape($url) . '" alt="' . self::escape($alt) . '"'
                . (self::language($languages['alt'] ?? null) ?: $lang) . '>';
        } elseif ($url !== null && (str_starts_with($mime, 'audio/') || str_starts_with($mime, 'video/'))) {
            $tag = str_starts_with($mime, 'audio/') ? 'audio' : 'video';
            $markup = '<' . $tag . ' controls preload="none"' . $nameLang
                . ($accessibleName === '' ? '' : ' aria-label="' . self::escape($accessibleName) . '"')
                . '><source src="' . self::escape($url) . '" type="' . self::escape($mime) . '"></' . $tag . '>';
        }
        if ($url !== null && $mime === 'application/pdf') {
            $markup = self::link($accessibleName, $url, $nameLang) . ' (PDF)';
        }
        if ($markup === '' && $caption === '' && $credit === '' && $transcript === '') {
            return '';
        }
        if ($transcript !== '') {
            $markup .= '<details class="transcript"><summary>' . $t['transcript'] . '</summary>'
                . '<p class="prose"' . (self::language($languages['transcript'] ?? null) ?: $lang)
                . '>' . self::escape($transcript) . '</p></details>';
        }
        if ($caption !== '' || $credit !== '') {
            $credit .= $license === '' ? '' : ' (' . $license . ')';
            $markup .= '<figcaption' . (self::language($languages['caption'] ?? null) ?: $lang) . '>'
                . self::escape($caption) . ($credit === '' ? '' : '<small'
                    . self::language($languages['credit'] ?? null) . '>' . self::escape($credit) . '</small>')
                . '</figcaption>';
        }
        return '<figure>' . $markup . '</figure>';
    }

    private static function parentLinks(array $parents, array $urls): string
    {
        $html = '';
        foreach ($parents as $parent) {
            $url = self::path($urls[$parent['id']] ?? null);
            if ($url !== null) {
                $html .= '<li>' . self::link($parent['title'], self::withAnchor($url, $parent['anchor']),
                    self::language($parent['lang'] ?? null)) . '</li>';
            }
        }
        return $html;
    }

    /** @return array{string, int} The list markup and the number of linked destinations. */
    private static function destinations(array $rows, array $urls, array $t, array $parentsById = [], string $lang = 'en', string $query = ''): array
    {
        $html = '';
        $titles = [];
        foreach ($rows as $item) {
            if (self::path($urls[$item['id']] ?? null) !== null) {
                $title = mb_strtolower(trim($item['title']));
                $titles[$title] = ($titles[$title] ?? 0) + 1;
            }
        }
        foreach ($rows as $item) {
            $url = self::path($urls[$item['id']] ?? null);
            if ($url === null) {
                continue;
            }
            $showPath = $titles[mb_strtolower(trim($item['title']))] > 1;
            $html .= '<li>' . self::destination(['type'=>self::typeName($item['type'] ?? '', $lang)] + $item,
                self::withAnchor($url, $item['anchor'] ?? ''), $item['lang'] ?? null, $showPath ? $t['articlePath'] : '');
            if (isset($item['measurement'])) {
                $html .= self::measurement($item['measurement'], $lang, $url);
            } elseif (isset($item['stated'])) {
                $html .= self::stated($item, $lang, $url);
            } else {
                foreach (['context', 'reason'] as $field) {
                    if (($item[$field] ?? '') !== '' && !($field === 'reason' && PageSearch::obvious($item[$field]))) {
                        $html .= '<p class="' . $field . '"' . self::language($item[$field . '_lang'] ?? null)
                            . '>' . ($field === 'context' ? ($query === '' ? self::escape(self::typeName($item[$field], $lang)) : self::marked($item[$field], $query)) : self::escape($item[$field])) . '</p>';
                    }
                }
            }
            $parents = self::parentLinks($parentsById[$item['id']] ?? [], $urls);
            if ($parents !== '') {
                $html .= '<div class="parents"><span>' . $t['parents'] . '</span><ul>' . $parents . '</ul></div>';
            }
            $html .= '</li>';
        }
        return [$html === '' ? '' : '<ul class="destinations">' . $html . '</ul>', array_sum($titles)];
    }

    /** The general type of a record, in the words agreed for the reader. Other types keep their own name. */
    private static function typeName(string $type, string $lang): string
    {
        return $lang === 'fr' && $type === 'Article' ? 'Connaissance' : $type;
    }

    private static function marked(string $text, string $query): string
    {
        $html = '';
        foreach (PageSearch::marked($text, $query) as [$piece, $found]) {
            $html .= $found ? '<mark>' . self::escape($piece) . '</mark>' : self::escape($piece);
        }
        return $html;
    }

    /** The facts that prove an answer, each with the sentence that states it and a way to both. */
    private static function stated(array $hit, string $lang, string $url): string
    {
        $fr = $lang === 'fr';
        $html = '';
        foreach ($hit['stated'] as $fact) {
            $language = self::language($fact['language']);
            $html .= '<p class="measure">' . self::link($fact['label'], self::withAnchor($url, $fact['anchor']), $language) . ' <strong' . $language . '>' . self::escape($fact['value']) . '</strong></p>';
            if ($fact['sentence'] !== '') {
                $html .= '<p class="context"' . $language . '>' . self::escape($fact['sentence'])
                    . ($fact['passage'] === '' ? '' : ' ' . self::link($fr ? 'Lire le passage' : 'Read the passage', self::withAnchor($url, $fact['passage']), ' lang="' . $lang . '"')) . '</p>';
            }
        }
        return $html . ($hit['more'] < 1 ? '' : '<p class="context">' . self::link($fr ? "Voir ses $hit[more] autres valeurs" : "See its $hit[more] other values", self::withAnchor($url, 'facts')) . '</p>');
    }

    private static function measurement(array $measure, string $lang, string $articleUrl): string
    {
        $fr = $lang === 'fr';
        $original = MeasureFacts::valueText($measure['originalValue']);
        $normalized = MeasureGuide::distance($measure['metres'], $fr);
        $html = '<p class="measure"><span' . self::language($measure['language']) . '>'
            . self::escape($measure['originalLabel']) . ' · <strong>' . self::escape($original) . '</strong></span>';
        if (preg_replace('/\s+/u', '', $normalized) !== preg_replace('/\s+/u', '', $original)) {
            $html .= ' <span class="context">(' . self::escape($normalized) . ')</span>';
        }
        $links = [];
        foreach ($measure['sources'] as $source) {
            $url = self::path($source['url'] ?? null);
            $name = SourceName::split($source['title'], $source['url'] ?? '');
            $label = $name['name'];
            $edition = $source['editionLabel'] ?? '';
            if ($edition !== '' && $name['key'] === '' && !str_ends_with($label, ' · ' . $edition)) {
                $label .= ' · ' . $edition;
            }
            $links[] = $url === null ? self::escape($label) : self::link($label, $url, ' lang="und"');
        }
        return $html . '</p>' . ReadingHtml::measurementConditions($measure['conditions'] ?? [], $lang)
            . '<p class="context">Source'
            . (count($links) === 1 ? '' : 's') . ' · ' . implode(' · ', $links) . '</p>';
    }

    private static function destination(array $item, string $target, ?string $lang, string $pathLabel = ''): string
    {
        $type = $item['type'] ?? '';
        if ($type === '' && $pathLabel === '') {
            return self::link($item['title'], $target, self::language($lang));
        }
        $html = '<a href="' . self::escape($target) . '"><span' . self::language($lang) . '>'
            . self::escape($item['title']) . '</span>';
        if ($type !== '') {
            $html .= '<span class="destination-type"' . self::language($item['type_lang'] ?? null) . '> · '
                . self::escape($type) . '</span>';
        }
        if ($pathLabel !== '' && preg_match('~^/(?:fr|en)/wiki/([^/?#]+)~', $target, $path)) {
            $html .= '<span class="destination-path">' . $pathLabel . ' · <code>'
                . self::escape(rawurldecode($path[1])) . '</code></span>';
        }
        return $html . '</a>';
    }

    private static function items(array $rows, string $kind, ?string $lang, array $urls, array $refs, array $t,
        bool $showPath = false, bool $anchored = false): string
    {
        if ($rows === []) {
            return '';
        }
        $list = $kind === 'timeline' ? 'ol' : 'ul';
        $html = '<' . $list . ' class="items">';
        foreach ($rows as $item) {
            $target = self::path($urls[$item['target'] ?? ''] ?? null);
            $itemLang = $item['lang'] ?? $lang;
            $date = $item['date'] ?? '';
            $anchor = $anchored && $kind === 'facts' ? FactSearch::anchor($item) : '';
            $html .= $anchor === '' || isset(self::$anchors[$anchor]) ? '<li>' : '<li id="' . $anchor . '" tabindex="-1">';
            self::$anchors[$anchor] = true;
            if ($date !== '') {
                $html .= '<span class="date">' . self::date($date) . '</span> ';
            }
            $html .= $target === null
                ? '<span' . self::language($itemLang) . '>' . self::escape($item['title']) . '</span>'
                : self::destination($item, $target, $itemLang, $showPath ? $t['articlePath'] : '');
            if (array_key_exists('value', $item)) {
                $html .= ' <span class="value">' . self::escape(self::value($item['value'], $t)) . '</span>';
            }
            // A documented value is the ordinary case. Only another state needs a word.
            if (!in_array($status = $item['status'] ?? '', ['', 'documented'], true)) {
                $html .= ' <span class="status">' . self::escape($t[$status] ?? $status) . '</span>';
            }
            $html .= self::citations($item['refs'] ?? [], $refs, $t);
            foreach (['context', 'reason'] as $field) {
                if (($item[$field] ?? '') !== '') {
                    $actual = $item[$field . '_lang'] ?? $itemLang;
                    $html .= '<p class="' . $field . '"' . self::language($actual) . '>' . self::escape($item[$field]) . '</p>';
                }
            }
            $html .= '</li>';
        }
        return $html . '</' . $list . '>';
    }

    /** What the other subject is for this one, in French and in English. */
    private const RELATIONS = [
        'is_a'=>['Catégorie plus large', 'Broader category'], 'has_subtype'=>['Sorte particulière', 'Particular kind'], 'instance_of'=>['Catégorie', 'Category'],
        'has_instance'=>['Exemple', 'Example'], 'part_of'=>['L’ensemble dont il fait partie', 'The whole it is part of'], 'has_part'=>['L’une de ses parties', 'One of its parts'],
        'uses'=>['Ce qu’il utilise', 'What it uses'], 'used_by'=>['Ce qui l’utilise', 'What uses it'], 'located_in'=>['Lieu où il se trouve', 'Where it stands'],
        'location_of'=>['Se trouve dans ce lieu', 'Stands in this place'], 'took_part_in'=>['Événement auquel il a participé', 'Event it took part in'],
        'had_participant'=>['Participant', 'Participant'], 'created_by'=>['Son auteur', 'Its author'], 'created'=>['L’une de ses créations', 'One of its creations'],
        'includes'=>['Comprend', 'Includes'], 'included_in'=>['Figure dans', 'Included in'], 'about'=>['Son sujet', 'Its subject'], 'subject_of'=>['Pour approfondir', 'To go further'],
        'member_of'=>['Groupe dont il est membre', 'Group it belongs to'], 'has_member'=>['Membre', 'Member'],
    ];

    private static function relatedItems(array $edges, array $urls, array $t, string $lang, bool $technical): string
    {
        $html = '';
        foreach ($edges as $edge) {
            // Only the URL map of this resolved edition can supply a destination.
            $url = self::path($urls[$edge['target']] ?? null);
            if ($url === null || !self::isArticlePath(explode('?', $url, 2)[0], $lang)
                || trim($edge['label']) === '') {
                continue;
            }
            $kind = $edge['kind'] ?? '';
            $description = $kind === 'related_to' ? ($technical ? $t['relatedTo'] : '')
                : self::RELATIONS[$kind][$lang === 'fr' ? 0 : 1] ?? ($technical ? str_replace('_', ' ', $kind) : '');
            $html .= '<li>' . self::link($edge['label'], $url)
                . ($description === '' ? '' : '<small class="context">' . self::escape($description) . '</small>')
                . '</li>';
        }
        return $html;
    }

    private static function technical(array $article, array $page, array $urls, array $t, string $prefix,
        string $related, string $locale, string $status = ''): string
    {
        $sources = self::sources($article['sources'], $t['evidence'], $prefix . 'technical-sources', $t, 3);
        $html = '<section class="technical">' . self::heading($t['technical'], 2, ' id="' . $prefix
            . 'technical" tabindex="-1"') . '<dl class="metadata">';
        $row = static fn(string $key, mixed $value, string $lang = ''): string => !is_scalar($value) || $value === '' ? ''
            : '<div><dt>' . $t[$key] . '</dt><dd' . $lang . '>' . self::escape((string)$value) . '</dd></div>';
        $html .= $row('type', self::typeName((string)($article['type'] ?? ''), $locale), self::language($article['languages']['type']['lang'] ?? $article['lang']))
            . $row('lang', $t['languageNames'][$article['lang']] ?? $article['lang']) . $row('revision', $article['revision'] ?? null) . $status
            . '</dl><details class="identifiers"><summary>' . $t['identifiers'] . '</summary><dl class="metadata">'
            . $row('id', $article['id'] ?? null) . $row('slug', $article['slug'] ?? null) . $row('edition', $page['edition'] ?? null)
            . '</dl></details>';
        if ($article['facts'] !== []) {
            $html .= '<h3>' . $t['facts'] . '</h3>' . self::items(
                array_map(static fn(array $fact): array => ['title' => $fact['label']] + $fact, $article['facts']),
                'facts',
                $article['lang'],
                $urls,
                $sources['refs'],
                $t,
            );
        }
        if ($related !== '') {
            $html .= '<h3>' . $t['relations'] . '</h3><ul class="items">' . $related . '</ul>';
        }
        if (($article['attribution'] ?? '') !== '') {
            $html .= '<p class="context">' . self::escape($article['attribution']) . '</p>';
        }
        return $html . $sources['html'] . '</section>';
    }

    private static function sources(array $rows, string $heading, string $id, array $t, int $depth = 2): array
    {
        $refs = [];
        $html = '';
        foreach ($rows as $source) {
            if (isset($refs[$source['id']])) {
                continue;
            }
            $number = count($refs) + 1;
            $target = $id . '-' . $number;
            $refs[$source['id']] = ['number' => $number, 'target' => $target];
            $locator = $source['locator'];
            $known = SourceName::split($source['title'], $source['url'] ?: $locator);
            $title = $known['name'];
            $html .= '<li id="' . $target . '" tabindex="-1"><span class="source-name">' . self::escape($title) . '</span>';
            // A programme citation can store a URL followed by a precise locator in one field.
            preg_match('~\A(https?://\S+)\h+—\h+(?=\S)~iu', $locator, $match);
            $locatorUrl = $match[1] ?? '';
            $candidate = $source['url'];
            if ($candidate === '' && strncasecmp($locatorUrl, 'https://', 8) === 0) {
                $candidate = $locatorUrl;
            }
            $url = self::externalSourceUrl($candidate);
            if ($locator !== '') {
                if ($url !== null && $url === $locatorUrl) {
                    $locator = parse_url($url, PHP_URL_HOST) . substr($locator, strlen($url));
                }
                $html .= '<span class="context">' . self::escape($locator) . '</span>';
            }
            if ($known['date'] !== '') {
                $html .= '<span class="context">' . $t['consulted'] . ' ' . self::date($known['date']) . '</span>';
            }
            if (($source['attribution'] ?? '') !== '' && !in_array($source['attribution'], [$title, $source['title']], true)) {
                $html .= '<small class="context">' . self::escape($source['attribution']) . '</small>';
            }
            $actions = [];
            if (($internal = self::path($source['internal'] ?? null)) !== null) {
                $actions[] = self::link($t['sourceDetails'], $internal,
                    ' aria-label="' . self::escape($t['sourceDetails'] . ' — ' . $title) . '"');
            }
            if ($url !== null) {
                $actions[] = self::link($t['externalSource'], $url,
                    ' rel="noreferrer" aria-label="' . self::escape($t['externalSource'] . ' — ' . $title) . '"');
            }
            if ($actions !== []) {
                $html .= '<div class="source-actions">' . implode('', $actions) . '</div>';
            }
            if ($depth > 2 && $known['digest'] !== '') {
                $html .= '<details class="identifiers"><summary>' . $t['identifiers'] . '</summary><code>' . self::escape($known['key'])
                    . '</code> <code>' . self::escape($known['digest']) . '</code></details>';
            }
            $html .= '</li>';
        }
        return [
            'refs' => $refs,
            'html' => $html === '' ? '' : '<section class="endmatter">'
                . self::heading($heading, $depth, ' id="' . $id . '" tabindex="-1"') . '<ol>' . $html . '</ol></section>',
        ];
    }

    private static function externalSourceUrl(string $url): ?string
    {
        if (str_contains($url, '\\') || filter_var($url, FILTER_VALIDATE_URL) === false) {
            return null;
        }
        $parts = parse_url($url);
        return in_array(strtolower($parts['scheme'] ?? ''), ['http', 'https'], true)
            && isset($parts['host']) && !isset($parts['user']) && !isset($parts['pass']) ? $url : null;
    }

    private static function citations(array $ids, array $refs, array $t, ?string $locale = null): string
    {
        $html = [];
        foreach (array_unique($ids) as $id) {
            if (isset($refs[$id])) {
                ['number' => $number, 'target' => $target] = $refs[$id];
                $html[] = self::link("[$number]", '#' . $target, ' aria-label="' . $t['reference'] . ' ' . $number . '"');
            }
        }
        return $html === [] ? '' : ' <sup class="citations"' . self::language($locale) . '>'
            . implode(' ', $html) . '</sup>';
    }

    private static function idPrefix(array $nodes, string $prefix = 'os-'): string
    {
        // Keep published fragment keys verbatim and move generated IDs out of their way.
        foreach ($nodes as $node) {
            while (str_starts_with($node['key'], $prefix)) {
                $prefix .= '-';
            }
            $prefix = self::idPrefix($node['children'] ?? [], $prefix);
        }
        return $prefix;
    }

    private static function date(string $date): string
    {
        $text = self::escape($date);
        if (preg_match('/\A([0-9]{4})(?:-(0[1-9]|1[0-2])(?:-([0-9]{2}))?)?\z/', $date, $parts)
            && (int)$parts[1] > 0 && (!isset($parts[3]) || checkdate((int)$parts[2], (int)$parts[3], (int)$parts[1]))) {
            return '<time datetime="' . $text . '">' . $text . '</time>';
        }
        return $text;
    }

    private static function value(mixed $value, array $t): string
    {
        return match (true) {
            $value === null => $t['missingValue'],
            is_string($value) => $value,
            default => json_encode($value, JSON_UNESCAPED_UNICODE | JSON_PRESERVE_ZERO_FRACTION | JSON_THROW_ON_ERROR),
        };
    }

    private static function path(mixed $value): ?string
    {
        return is_string($value) && str_starts_with($value, '/') && !str_starts_with($value, '//')
            && strpbrk($value, "\\") === false && !preg_match('/[\x00-\x20\x7f]/', $value) ? $value : null;
    }

    private static function isArticlePath(string $path, string $lang): bool
    {
        return preg_match("~\\A/$lang/wiki/[\\p{L}\\p{M}\\p{N}]+(?:-[\\p{L}\\p{M}\\p{N}]+)*\\z~u", rawurldecode($path)) === 1;
    }

    private static function withAnchor(string $url, string $anchor): string
    {
        return $anchor === '' ? $url : explode('#', $url, 2)[0] . '#' . rawurlencode($anchor);
    }

    private static function withQuery(string $url, string $query): string
    {
        [$address, $fragment] = array_pad(explode('#', $url, 2), 2, null);
        [$path, $parameters] = array_pad(explode('?', $address, 2), 2, null);
        if (!preg_match('~\A/(?:reader/?|(?:fr|en)/(?:wiki/?|wiki/[^/]+(?:/technical)?|help/reading))\z~D', $path)
            || preg_match('/(?:^|&)q(?:=|&|$)/', $parameters ?? '')) {
            return $url;
        }
        return $address . ($parameters === null ? '?' : '&') . 'q=' . rawurlencode($query)
            . ($fragment === null ? '' : '#' . $fragment);
    }

    private static function link(string $label, string $url, string $attributes = ''): string
    {
        return '<a href="' . self::escape($url) . '"' . $attributes . '>' . self::escape($label) . '</a>';
    }

    private static function language(?string $lang): string
    {
        return $lang === null || $lang === '' ? '' : ' lang="' . self::escape($lang) . '"';
    }

    private static function languageNote(?string $lang, string $locale, array $t): string
    {
        if ($lang === null || $lang === '' || strcasecmp($lang, $locale) === 0) {
            return '';
        }
        return '<p class="language-note">' . $t['textLanguage'] . ' · ' . self::escape($t['languageNames'][$lang] ?? $lang) . '</p>';
    }

    private static function escape(string $text): string
    {
        return htmlspecialchars($text, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
    }
}

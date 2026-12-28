<?php

declare(strict_types=1);

namespace App\PrivateV1;

final class PageCalendar
{
    private const FR_MONTHS = [
        'janvier', 'fevrier', 'mars', 'avril', 'mai', 'juin',
        'juillet', 'aout', 'septembre', 'octobre', 'novembre', 'decembre',
    ];

    private const HEADINGS = [
        'fr' => [
            'day' => 'Faits datés', 'month' => 'Mois connus', 'year' => 'Année seule',
            'uncertain' => 'Dates estimées ou contestées', 'browse' => 'Voir aussi',
            'occurrence' => 'Événement', 'release' => 'Parution',
            'conflict' => 'Plusieurs dates sont associées au même rôle.',
            'method' => 'La chronologie reprend les dates et années citées à leur précision d’origine. '
                . 'Les dates de parution ont leur propre libellé et les dates incertaines figurent à part. '
                . 'Les dates de relevé, valeurs inconnues et liens sans date citée restent hors de cette sélection.',
            'fallback' => 'Une mise en avant demanderait une comparaison validée avec un événement de référence.',
            'importance' => 'Importance historique dans ce périmètre',
            'criteria' => 'La revue compare l’étendue des effets, leur durée, l’ampleur du changement et sa reconnaissance rétrospective. La certitude de la date est évaluée séparément.',
            'unassessed_one' => 'Une entrée sans évaluation utilisable reste dans la chronologie.',
            'unassessed_many' => '%d entrées sans évaluation utilisable restent dans la chronologie.',
            'benchmark' => 'Événement de référence',
            'highlight' => 'Atteint le niveau de la référence',
            'assessed' => 'Événement évalué',
            'assessment_uncertainty' => 'Incertitude de l’évaluation',
        ],
        'en' => [
            'day' => 'Dated facts', 'month' => 'Known months', 'year' => 'Year only',
            'uncertain' => 'Estimated or disputed dates', 'browse' => 'See also',
            'occurrence' => 'Occurrence', 'release' => 'Release',
            'conflict' => 'Multiple dates are associated with the same role.',
            'method' => 'The timeline uses cited dates and years at their recorded precision. '
                . 'Publication dates are labelled separately and uncertain dates appear in their own section. '
                . 'Source capture dates, unknown values and links without a cited date are excluded.',
            'fallback' => 'A highlight would require a reviewed comparison against a benchmark event.',
            'importance' => 'Historical importance in this scope',
            'criteria' => 'The review compares the breadth and persistence of effects, the significance of the change and its retrospective recognition. Date certainty is assessed separately.',
            'unassessed_one' => 'One entry without a usable assessment remains in the timeline.',
            'unassessed_many' => '%d entries without a usable assessment remain in the timeline.',
            'benchmark' => 'Benchmark event',
            'highlight' => 'Meets the benchmark',
            'assessed' => 'Assessed event',
            'assessment_uncertainty' => 'Assessment uncertainty',
        ],
    ];

    private const AXES = ['breadth', 'persistence', 'significance', 'recognition'];

    /**
     * Read one current Visitor::project result indexed by subject ID.
     * Each returned entry augments an existing calendar subject or supplies a generated year.
     */
    public static function views(array $articles, string $lang, array $reviews = [], bool $export = false): array
    {
        $labels = self::HEADINGS[$lang];
        $daySubjects = $yearSubjects = $datesById = [];
        foreach ($articles as $id => $article) {
            $date = self::calendarSubject($article);
            if ($date === null) {
                continue;
            }

            $datesById[$id] = $date;
            if (strlen($date) === 4) {
                $yearSubjects[$date][] = $id;
            } else {
                $daySubjects[$date][] = $id;
            }
        }

        $bySubject = $projectedSources = [];
        foreach ($articles as $id => $article) {
            $sources = self::articleSources($article);
            $bySubject[$id] = self::entries($article, $datesById, $sources);
            if ($reviews !== []) {
                $projectedSources += array_column($sources, null, 'id');
            }
        }
        self::mergeReviewedReleases($bySubject, $articles);

        $years = $days = [];
        foreach ($bySubject as $entries) {
            foreach ($entries as $entry) {
                $date = $entry['item']['date'];
                $years[substr($date, 0, 4)][] = $entry;
                if (isset($daySubjects[$date])) {
                    $days[$date][] = $entry;
                }
            }
        }
        ksort($years, SORT_STRING);
        ksort($days, SORT_STRING);

        $views = $yearIds = [];
        foreach ($years as $year => $entries) {
            $subjects = $yearSubjects[$year] ?? [];
            $id = $subjects[0] ?? 'year-' . $year;
            if (count($subjects) > 1 || ($subjects === [] && isset($articles[$id]))) {
                continue;
            }
            $views[$id] = self::view($articles[$id]['title'] ?? (string)$year, (string)$year, $entries, $lang, $id);
            self::addImportance($views[$id], $entries, $reviews[$year] ?? null, $projectedSources, $lang, $export, $id);
            $yearIds[$year] = $id;
        }

        foreach ($days as $date => $entries) {
            $subjects = $daySubjects[$date];
            if (count($subjects) !== 1) {
                continue;
            }
            $id = $subjects[0];
            $view = self::view($articles[$id]['title'], $date, $entries, $lang, $id);
            self::addImportance($view, $entries, $reviews[$date] ?? null, $projectedSources, $lang, $export, $id);
            $year = substr($date, 0, 4);
            if (isset($yearIds[$year])) {
                $view['body'][] = [
                    'key' => 'calendar-year-link', 'kind' => 'list', 'heading' => $labels['browse'],
                    'items' => [['title' => (string)$year, 'target' => $yearIds[$year]]],
                ];
            }
            $views[$id] = $view;
        }

        return $views;
    }

    /** Whether this subject is itself a day or a year. */
    public static function subject(array $article): bool
    {
        return self::calendarSubject($article) !== null;
    }

    /** What the calendar reads of a subject, without its text. Null when nothing of it holds a date. */
    public static function dated(array $article, bool $sources): ?array
    {
        $facts = array_values(array_filter($article['facts'], static fn(array $fact): bool => self::factDate($fact['value'], $fact['presentation'] ?? null) !== null));
        if ($facts === [] && !$sources && !self::subject($article)) {
            return null;
        }
        $kinds = ['occurred_on'=>true, 'issued_on'=>true, 'includes'=>true];
        $cited = array_fill_keys(array_merge([], ...array_column($facts, 'refs')), true);
        return array_replace($article, [
            'lead'=>'', 'sections'=>[], 'facts'=>$facts, 'relations'=>array_values(array_filter($article['relations'], static fn(array $edge): bool => isset($kinds[$edge['kind']]))),
            'sources'=>$sources ? $article['sources'] : array_values(array_filter($article['sources'], static fn(array $source): bool => isset($cited[$source['id']]))),
        ]);
    }

    private static function calendarSubject(array $article): ?string
    {
        $slug = $article['slug'];
        $suffix = '--' . bin2hex($article['id']);
        if (str_ends_with($slug, $suffix)) {
            $slug = substr($slug, 0, -strlen($suffix));
        }
        $type = $article['type'];
        if (in_array($type, ['Année du calendrier', 'Calendar year'], true)
            && self::date($slug) && strlen($slug) === 4) {
            return $slug;
        }
        if (!in_array($type, ['Date du calendrier', 'Calendar date'], true)) {
            return null;
        }
        if (self::date($slug) && strlen($slug) === 10) {
            return $slug;
        }

        // Visitor still exposes the pilot's original French title-derived slug.
        if (preg_match('/\A([0-9]{1,2})-([\p{L}\p{M}]+)-([0-9]{4})\z/u', $slug, $parts) === 1) {
            $month = array_search(strtr(self::normalizeLabel($parts[2]), ['é' => 'e', 'û' => 'u']), self::FR_MONTHS, true);
            if ($month !== false && checkdate($month + 1, (int)$parts[1], (int)$parts[3])) {
                return sprintf('%s-%02d-%02d', $parts[3], $month + 1, (int)$parts[1]);
            }
        }

        return null;
    }

    private static function date(mixed $value): bool
    {
        if (!is_string($value)
            || preg_match('/\A([0-9]{4})(?:-([0-9]{2})(?:-([0-9]{2}))?)?\z/', $value, $parts) !== 1) {
            return false;
        }

        return checkdate((int)($parts[2] ?? 1), (int)($parts[3] ?? 1), (int)$parts[1]);
    }

    private static function factDate(mixed $value, ?string $presentation): ?string
    {
        if ($presentation === 'year' && is_int($value)) {
            $value = sprintf('%04d', $value);
        } elseif ($presentation === 'release' && is_int($value)) {
            $value = (string)$value;
        }
        if (!self::date($value) || (strlen($value) === 4 && !in_array($presentation, ['year', 'release'], true))) {
            return null;
        }

        return $value;
    }

    private static function normalizeLabel(string $label): string
    {
        $normalized = \Normalizer::normalize($label);
        $label = mb_strtolower($normalized === false ? $label : $normalized, 'UTF-8');
        return str_replace('’', "'", trim(preg_replace('/\s+/u', ' ', $label) ?? $label));
    }

    private static function publicationLabel(string $label): bool
    {
        // Legacy visitor facts omit presentation on explicitly labelled dates.
        // Match their date labels, never article titles, reason text or source dates.
        return preg_match(
            '/\A(?:(?:date|année) de (?:sortie|parution|publication)(?: (?:au|aux|en|de|du|selon|indiquée par) .+)?'
            . '|parution (?:britannique de|de) .+|date du numéro du journal officiel publiant la loi'
            . '|(?:release|publication) (?:date|year)(?: (?:in|of|according to) .+)?)\z/u',
            $label,
        ) === 1;
    }

    private static function articleSources(array $article): array
    {
        $sources = [];
        $prefix = $article['id'] . '@' . $article['revision'] . ':';
        foreach ($article['sources'] as $source) {
            $sources[$source['id']] = [
                'id' => $prefix . $source['id'],
                'title' => $source['title'],
                'url' => $source['url'],
                'locator' => $source['locator'],
                'attribution' => $source['attribution'],
            ];
        }

        return $sources;
    }

    private static function entries(array $article, array $datesById, array $sources): array
    {
        $roles = [];
        foreach ($article['relations'] as $relation) {
            $date = $datesById[$relation['target']] ?? null;
            $role = match ($relation['kind']) {
                'occurred_on' => 'occurrence',
                'issued_on' => 'release',
                default => null,
            };
            if ($role !== null && $date !== null) {
                $roles[$date][$role] = true;
            }
        }

        $entries = $roleDates = $untypedLabels = $releaseDates = [];
        foreach ($article['facts'] as $fact) {
            $label = self::normalizeLabel($fact['label']);
            $presentation = $fact['presentation'] ?? null;
            $date = self::factDate($fact['value'], $presentation);
            if ($date === null || in_array($label, ['date du relevé', 'source capture date'], true)
                || !in_array($fact['status'], ['documented', 'estimated', 'disputed'], true)
                || !self::hasRefs($fact['refs'], $sources)) {
                continue;
            }

            $release = $presentation === 'release' || self::publicationLabel($label);
            $entries[] = ['date' => $date, 'fact' => $fact, 'label' => $label, 'role' => $release ? 'release' : null];
            if ($release) {
                $releaseDates[$date] = true;
            } else {
                $untypedLabels[$date][$label] = true;
            }
        }

        foreach ($entries as &$entry) {
            $date = $entry['date'];
            // Assign a relation's role only when one remaining label can identify the claim.
            if ($entry['role'] === null && count($untypedLabels[$date]) === 1) {
                $matched = $roles[$date] ?? [];
                if (isset($releaseDates[$date])) {
                    unset($matched['release']);
                }
                if (count($matched) === 1) {
                    $entry['role'] = array_key_first($matched);
                }
            }
            // The release label can distinguish editions and markets for the same subject.
            $role = $entry['role'];
            if ($role !== null) {
                $scope = $role === 'occurrence' ? $role : 'release:' . $entry['label'];
                $entry['roleScope'] = $scope;
                $roleDates[$scope][$date] = $date;
            }
        }
        unset($entry);

        $language = $article['lang'];
        $labels = self::HEADINGS[$language];
        $result = [];
        foreach ($entries as $entry) {
            ['date' => $date, 'fact' => $fact, 'label' => $label, 'role' => $role] = $entry;
            $citations = array_intersect_key($sources, array_fill_keys($fact['refs'], true));
            $status = $fact['status'];
            $reason = trim($fact['reason']);
            $key = serialize([$role, $label, $date, $status, $reason]);
            if ($role !== null && self::hasCompetingDate($date, $roleDates[$entry['roleScope']])) {
                $status = 'disputed';
                $reason = $reason === '' ? $labels['conflict'] : $reason . ' ' . $labels['conflict'];
            }
            $context = $role === null ? $fact['label'] : $labels[$role] . ' · ' . $fact['label'];
            if (isset($result[$key])) {
                $citations += $result[$key]['sources'];
                $previous = $result[$key]['item']['context'];
                $context = strcmp($previous, $context) < 0 ? $previous : $context;
            }
            ksort($citations, SORT_STRING);
            $item = [
                'title' => $article['title'], 'target' => $article['id'],
                'lang' => $article['languages']['title']['lang'] ?? $language,
                'context' => $context, 'context_lang' => $language, 'reason_lang' => $language,
                'date' => $date, 'refs' => array_column($citations, 'id'),
                'status' => $status, 'reason' => $reason,
            ];
            if ($role !== null) {
                $item['role'] = $role;
            }
            $result[$key] = ['item' => $item, 'sources' => $citations, 'credits' => [$article['attribution']],
                'label' => $label, 'revision' => $article['revision']];
        }

        return array_values($result);
    }

    private static function mergeReviewedReleases(array &$bySubject, array $articles): void
    {
        foreach ($articles as $id => $article) {
            if ($bySubject[$id] === [] || !in_array('includes', array_column($article['relations'], 'kind'), true)) {
                continue;
            }
            foreach (ArticlePages::releases($article, $articles) as $release) {
                $target = $release['target'];
                if ($target === null || !isset($bySubject[$target])) {
                    continue;
                }

                $prefix = $article['id'] . '@' . $article['revision'] . ':';
                $refs = array_map(static fn(string $ref): string => $prefix . $ref, array_unique($release['refs']));
                sort($refs, SORT_STRING);
                $date = $release['release_date'];
                $matches = array_filter($bySubject[$id], static fn(array $entry): bool =>
                    self::isDocumentedRelease($entry['item'], $date) && $entry['item']['refs'] === $refs);
                if (count($matches) !== 1) {
                    continue;
                }

                $origin = array_key_first($matches);
                $source = $matches[$origin];
                $urls = array_unique(array_filter(array_column($source['sources'], 'url'), 'strlen'));
                if (count($urls) !== 1) {
                    continue;
                }
                $destinations = array_filter($bySubject[$target], static fn(array $entry): bool =>
                    self::isDocumentedRelease($entry['item'], $date)
                    && array_intersect($urls, array_column($entry['sources'], 'url')) !== []);
                if (count($destinations) !== 1) {
                    continue;
                }

                // Only ArticlePages' revision-bound mapping can identify a release across subjects.
                // Preserve both sides' citations and credits on the album entry.
                $destination = &$bySubject[$target][array_key_first($destinations)];
                $destination['sources'] += $source['sources'];
                ksort($destination['sources'], SORT_STRING);
                $destination['item']['refs'] = array_column($destination['sources'], 'id');
                array_push($destination['credits'], ...$source['credits']);
                unset($destination, $bySubject[$id][$origin]);
            }
        }
    }

    private static function isDocumentedRelease(array $item, string $date): bool
    {
        return ($item['role'] ?? null) === 'release' && $item['date'] === $date
            && $item['status'] === 'documented' && $item['reason'] === '';
    }

    private static function hasCompetingDate(string $date, array $dates): bool
    {
        foreach ($dates as $other) {
            // A year or month and a day inside it can describe the same occurrence.
            if (!str_starts_with($other, $date) && !str_starts_with($date, $other)) {
                return true;
            }
        }

        return false;
    }

    private static function view(string $title, string $slug, array $entries, string $lang, string|int $id): array
    {
        $labels = self::HEADINGS[$lang];
        $groups = $sources = $credits = $authors = [];
        usort($entries, static function (array $a, array $b): int {
            $a = $a['item'];
            $b = $b['item'];
            return strcmp($a['date'], $b['date']) ?: strcmp($a['target'], $b['target'])
                ?: strcmp($a['context'], $b['context']) ?: strcmp($a['status'], $b['status'])
                ?: strcmp($a['reason'], $b['reason']) ?: ($a['refs'] <=> $b['refs']);
        });
        foreach ($entries as ['item' => $item, 'sources' => $citations, 'credits' => $entryCredits]) {
            if ($item['target'] === (string)$id) {
                unset($item['target']);
            }
            $group = $item['status'] === 'documented'
                ? [4 => 'year', 7 => 'month', 10 => 'day'][strlen($item['date'])] : 'uncertain';
            $groups[$group][] = $item;
            foreach ($citations as $source) {
                $sources[$source['id']] = $source;
                if ($source['attribution'] !== '') {
                    $credits[$source['attribution']] = $source['attribution'];
                }
            }
            foreach ($entryCredits as $credit) {
                if ($credit !== '') {
                    $credits[$credit] = $credit;
                    $authors[$group][$credit] = $credit;
                }
            }
        }

        $body = [];
        foreach (['day', 'month', 'year', 'uncertain'] as $group) {
            if (isset($groups[$group])) {
                $body[] = [
                    'key' => 'calendar-' . $group, 'kind' => 'timeline',
                    'heading' => $labels[$group], 'lang' => $lang, 'items' => $groups[$group],
                    'author_credits' => array_values($authors[$group] ?? []),
                ];
            }
        }
        // The selection note is reader metadata, so searches match event content.
        $body[0]['calendar_method'] = $labels['method'] . ' ' . $labels['fallback'];
        ksort($sources, SORT_STRING);
        ksort($credits, SORT_STRING);

        return ['title' => $title, 'slug' => $slug, 'body' => $body,
            'sources' => array_values($sources), 'credits' => array_values($credits)];
    }

    private static function hasRefs(mixed $refs, array $sources): bool
    {
        if (!is_array($refs) || !array_is_list($refs) || $refs === []) {
            return false;
        }
        foreach ($refs as $ref) {
            if (!is_string($ref) || !isset($sources[$ref])) {
                return false;
            }
        }

        return true;
    }

    private static function eventIdentity(array $entry): array
    {
        $item = $entry['item'];
        $identity = [
            'subject' => $item['target'], 'revision' => $entry['revision'], 'label' => $entry['label'],
            'role' => $item['role'] ?? null, 'date' => $item['date'], 'status' => $item['status'],
            'reason' => $item['reason'], 'refs' => $item['refs'],
        ];
        ksort($identity, SORT_STRING);
        return $identity;
    }

    private static function addImportance(
        array &$view, array $entries, mixed $review, array $sources, string $lang, bool $export, string|int $pageId
    ): void {
        if (!is_array($review) || ($review['status'] ?? null) !== 'approved'
            || !self::nonempty($review['decision'] ?? null) || !self::nonempty($review['assessor'] ?? null)
            || !self::nonempty($review['reviewer'] ?? null) || $review['assessor'] === $review['reviewer']
            || !self::nonempty($review['approval'] ?? null) || !is_string($review['benchmark'] ?? null)
            || !is_array($review['assessments'] ?? null) || !is_array($review['comparisons'] ?? [])) {
            return;
        }
        $scope = $review['scope'][$lang] ?? null;
        $policy = $review['policy'] ?? null;
        if (!self::nonempty($scope) || !is_array($policy) || !ReusePolicy::credited($policy)
            || !ReusePolicy::allows($policy, 'visitor', 'read') || !ReusePolicy::allows($policy, 'visitor', 'reference')
            || ($export && !ReusePolicy::allows($policy, 'visitor', 'export'))) {
            return;
        }

        $candidates = [];
        foreach ($entries as $entry) {
            $candidates[serialize(self::eventIdentity($entry))][] = $entry['item'];
        }
        $bindings = [];
        foreach ($review['assessments'] as $id => $assessment) {
            $binding = $assessment['event'] ?? null;
            if (is_string($id) && is_array($binding)) {
                ksort($binding, SORT_STRING);
                $bindings[serialize($binding)][] = $id;
            }
        }
        $events = $items = $assessments = [];
        foreach ($bindings as $binding => $ids) {
            if (count($ids) !== 1 || count($candidates[$binding] ?? []) !== 1) {
                continue;
            }
            $id = $ids[0];
            $assessment = $review['assessments'][$id];
            if (!self::nonempty($assessment['reason'][$lang] ?? null)
                || !self::nonempty($assessment['uncertainty'][$lang] ?? null)
                || !self::completeAssessment($assessment, $sources)) {
                continue;
            }
            $items[$id] = $candidates[$binding][0];
            $events[$id] = $items[$id]['date'];
            $assessments[$id] = $assessment;
        }
        $benchmark = $review['benchmark'];
        if (!isset($events[$benchmark])) {
            return;
        }

        $comparisons = $comparisonNotes = [];
        foreach ($review['comparisons'] ?? [] as $comparison) {
            $left = $comparison['left'] ?? null;
            $right = $comparison['right'] ?? null;
            $reason = $comparison['reason'][$lang] ?? null;
            if (is_string($left) && is_string($right) && $left !== $right && isset($events[$left], $events[$right])
                && in_array($comparison['relation'] ?? null, ['above', 'tie'], true)
                && self::nonempty($reason) && self::hasRefs($comparison['refs'] ?? null, $sources)) {
                $comparisons[] = array_replace($comparison, ['reason' => $reason]);
                $comparisonNotes[$left][] = ['reason' => $reason, 'refs' => $comparison['refs']];
            }
        }
        $order = self::importance($events, compact('scope', 'benchmark', 'assessments', 'comparisons'), $sources);
        if ($order['highlights'] === []) {
            return;
        }

        $labels = self::HEADINGS[$lang];
        $citations = [];
        foreach ($items as $id => &$item) {
            $assessment = $assessments[$id];
            $role = $id === $benchmark ? 'benchmark'
                : (in_array($id, $order['highlights'], true) ? 'highlight' : 'assessed');
            $item['context'] = $labels[$role] . ' · ' . $assessment['reason'][$lang]
                . ' ' . $labels['assessment_uncertainty'] . ' · ' . $assessment['uncertainty'][$lang];
            $item['context_lang'] = $lang;
            foreach (self::AXES as $axis) {
                array_push($item['refs'], ...$assessment['axes'][$axis]['support'], ...$assessment['axes'][$axis]['against']);
            }
            foreach ($comparisonNotes[$id] ?? [] as $note) {
                $item['context'] .= ' ' . $note['reason'];
                array_push($item['refs'], ...$note['refs']);
            }
            $item['refs'] = array_values(array_unique($item['refs']));
            $citations += array_intersect_key($sources, array_fill_keys($item['refs'], true));
            if ($item['target'] === (string)$pageId) {
                unset($item['target']);
            }
        }
        unset($item);
        // Keep the explanation in date order. The evaluator supplies benchmark eligibility, not a total rank.
        uasort($items, static fn(array $a, array $b): int => strcmp($a['date'], $b['date']));
        $credits = array_values(array_unique([$policy['attribution'], ...array_filter(array_column($citations, 'attribution'), 'strlen')]));
        $view['sources'] = array_values(array_column($view['sources'], null, 'id') + $citations);
        $view['credits'] = array_values(array_unique([...$view['credits'], ...$credits]));
        unset($view['body'][0]['calendar_method']);
        $unassessed = count($entries) - count($items);
        $notes = $labels['criteria'];
        if ($unassessed > 0) {
            $notes .= ' ' . ($unassessed === 1 ? $labels['unassessed_one'] : sprintf($labels['unassessed_many'], $unassessed));
        }
        $view['body'][] = [
            'key' => 'calendar-importance', 'kind' => 'timeline', 'heading' => $labels['importance'], 'lang' => $lang,
            'text' => $scope . "\n\n" . $notes . "\n\n" . $labels['method'],
            'items' => array_values($items), 'author_credits' => $credits,
        ];
    }

    /**
     * Rebuild one reviewed scope from its current eligible events and public sources.
     * See calendar.md for the decision input and the meaning of each result.
     */
    public static function importance(array $events, array $review, array $sources): array
    {
        $ids = array_keys($events);
        usort($ids, static fn(string $a, string $b): int => ($events[$a] === '') <=> ($events[$b] === '')
            ?: strcmp($events[$a], $events[$b]) ?: strcmp($a, $b));
        $result = ['groups' => [], 'highlights' => [], 'unassessed' => $ids, 'conflicts' => []];
        if (!self::nonempty($review['scope'] ?? null)) {
            return $result;
        }

        $assessed = [];
        foreach ($ids as $id) {
            $assessment = $review['assessments'][$id] ?? [];
            if (self::completeAssessment($assessment, $sources)) {
                $assessed[$id] = $assessment['axes'];
            }
        }
        $result['unassessed'] = array_values(array_diff($ids, array_keys($assessed)));

        $parents = $edges = $compared = [];
        foreach (array_keys($assessed) as $id) {
            $parents[$id] = $id;
        }
        foreach ($review['comparisons'] ?? [] as $comparison) {
            $left = $comparison['left'] ?? null;
            $right = $comparison['right'] ?? null;
            $relation = $comparison['relation'] ?? null;
            if (!is_string($left) || !is_string($right) || $left === $right
                || !isset($assessed[$left], $assessed[$right])
                || !in_array($relation, ['above', 'tie'], true)
                || !self::nonempty($comparison['reason'] ?? null)
                || !self::hasRefs($comparison['refs'] ?? null, $sources)) {
                continue;
            }

            if ($relation === 'tie') {
                $parents[self::root($parents, $right)] = self::root($parents, $left);
            } else {
                $compared[$left][$right] = true;
            }
        }

        foreach ($assessed as $left => $axes) {
            foreach ($assessed as $right => $other) {
                if (self::dominates($axes, $other)) {
                    $compared[$left][$right] = true;
                }
            }
        }

        $roots = $members = $incoming = $above = [];
        foreach (array_keys($parents) as $id) {
            $root = self::root($parents, $id);
            $roots[$id] = $root;
            $members[$root][] = $id;
            $incoming[$root] = 0;
        }
        foreach ($compared as $left => $targets) {
            $from = $roots[$left];
            foreach (array_keys($targets) as $right) {
                $to = $roots[$right];
                if (!isset($edges[$from][$to])) {
                    $edges[$from][$to] = true;
                    $above[$to][$from] = true;
                    ++$incoming[$to];
                }
            }
        }

        // Peel off the undominated sets together. Self-edges after tie grouping are cycles too.
        $front = array_keys($incoming, 0, true);
        $position = array_flip($ids);
        $chronology = static fn($a, $b): int => $position[$a] <=> $position[$b];
        while ($front !== []) {
            usort($front, static fn($a, $b): int => $chronology($members[$a][0], $members[$b][0]));
            $layer = $next = [];
            foreach ($front as $root) {
                $layer[] = $members[$root];
                unset($incoming[$root]);
                foreach (array_keys($edges[$root] ?? []) as $lower) {
                    if (--$incoming[$lower] === 0) {
                        $next[] = $lower;
                    }
                }
            }
            $result['groups'][] = $layer;
            $front = $next;
        }

        if ($incoming !== []) {
            foreach (array_keys($incoming) as $root) {
                array_push($result['conflicts'], ...$members[$root]);
            }
            usort($result['conflicts'], $chronology);
            $result['groups'] = [];
            return $result;
        }

        $benchmark = $review['benchmark'] ?? null;
        if (is_string($benchmark) && isset($roots[$benchmark])) {
            $pending = [$roots[$benchmark]];
            $qualified = [];
            while ($pending !== []) {
                $root = array_pop($pending);
                if (isset($qualified[$root])) {
                    continue;
                }

                $qualified[$root] = true;
                array_push($pending, ...array_keys($above[$root] ?? []));
            }
            foreach ($result['groups'] as $layer) {
                foreach ($layer as $tie) {
                    if (isset($qualified[$tie[0]])) {
                        array_push($result['highlights'], ...$tie);
                    }
                }
            }
        }

        return $result;
    }

    private static function completeAssessment(array $assessment, array $sources): bool
    {
        if (($assessment['status'] ?? null) !== 'complete') {
            return false;
        }
        foreach (self::AXES as $name) {
            $axis = $assessment['axes'][$name] ?? [];
            $against = $axis['against'] ?? null;
            if (!is_int($axis['level'] ?? null) || !self::nonempty($axis['landmark'] ?? null)
                || !self::date($axis['assessed_on'] ?? null) || strlen($axis['assessed_on']) !== 10
                || !self::hasRefs($axis['support'] ?? null, $sources)
                || ($against !== [] && !self::hasRefs($against, $sources))) {
                return false;
            }
        }

        return true;
    }

    private static function nonempty(mixed $value): bool
    {
        return is_string($value) && trim($value) !== '';
    }

    private static function root(array $parents, string|int $id): string|int
    {
        while ($parents[$id] !== $id) {
            $id = $parents[$id];
        }

        return $id;
    }

    private static function dominates(array $left, array $right): bool
    {
        $stronger = false;
        foreach (self::AXES as $name) {
            // Different calibration cases give no automatic comparison on this axis.
            if ($left[$name]['landmark'] !== $right[$name]['landmark']
                || $left[$name]['level'] < $right[$name]['level']) {
                return false;
            }
            $stronger = $stronger || $left[$name]['level'] > $right[$name]['level'];
        }

        return $stronger;
    }
}

<?php

declare(strict_types=1);

namespace App\PrivateV1;

/**
 * Prepare every page of one language, for reading and for export, one group of subjects after the other.
 *
 * A group holds its subjects with their text and their history, and outlines of their direct neighbours. Memory follows the size of a group.
 * What depends on the whole catalogue comes last: the addresses, the calendar, the groups of homonyms. A page never holds its own address, which
 * is added when it is opened. So a page is taken again as it is when neither its subject nor what its neighbours show has changed.
 */
final class PagePreparation
{
    /** Subjects held whole at the same time. */
    private const GROUP = 40;
    private const USES = ['read', 'export', 'other'];
    private const UNPLACED = ['byId'=>[], 'bySlug'=>[], 'aliases'=>[], 'groups'=>[]];
    /** Pages whose words are read together by a search. */
    private const WORDS = 64;
    /** Kinds of parts that belong to one page. */
    private const PARTS = ['read', 'export', 'extracts', 'about', 'kept'];

    private readonly string $family;
    private readonly string $other;
    private PageShelfWriter $writer;
    private array $state;
    private array $applied;
    private \Closure $rights;
    /** File, digest, address and links of every installed subject. */
    private array $graph = [];
    private Neighbours $neighbours;
    private array $beside;
    /** What decides the addresses, for each use. */
    private array $named;
    /** The facts that hold a date, for each use. */
    private array $dated;
    /** The subjects that are a day or a year. They show the dates of all the others. */
    private array $days = [];
    private array $assets = [];
    private array $parents = [];
    private array $identity = [];
    private array $prior = [];

    /** @param PageShelf|null $former Pages prepared from the same rights, records and code. */
    public function __construct(public readonly string $lang, private readonly ?PageShelf $former = null)
    {
        $this->family = substr($lang, 0, 2);
        $this->other = $this->family === 'fr' ? 'en' : 'fr';
        $this->named = $this->dated = array_fill_keys(self::USES, []);
    }

    /**
     * @param array $state The private state, read once under its lock.
     * @param array $applied The current editorial decisions, without the installed catalogue.
     * @param \Closure(array): void $rights Applies the rights of this moment to a view, and notes until when they hold.
     * @return string The name of this edition.
     */
    public function write(PageShelfWriter $writer, array $state, array $applied, \Closure $rights): string
    {
        [$first, $installed] = $this->open($writer, $state, $applied, $rights);
        if (($applied['legacyOverlays'] ?? []) !== []) {
            // A correction made here is bound to the addresses that the installed subjects have without it.
            $this->applied['originPaths'] = $this->originPaths([$first, ...array_chunk($installed, self::GROUP)]);
            $writer->section('originPaths', $this->applied['originPaths']);
        }

        $seals = $this->seals(ReadingRecords::own($state, $applied));
        $again = array_values(array_filter($installed, fn(string $id): bool => !$this->reuse($id, $seals[$id])));
        $this->group($first, $seals, true);
        foreach (array_chunk($again, self::GROUP) as $group) {
            $this->group($group, $seals, false);
        }

        $registries = [];
        $rules = PagePaths::rules($state);
        foreach (['read'=>$this->family, 'export'=>$this->family, 'other'=>$this->other] as $use => $lang) {
            $prior = $this->prior[$lang] ?? [];
            $registries[$use] = $use === 'export' && ($state['portableVersion'] ?? null) === 1
                ? PagePaths::exported($this->named[$use], $lang, $prior, $registries['read'])
                : PagePaths::reader($state, $lang, $this->named[$use],
                    $use === 'other' ? ($this->named['otherExport'] ?? []) : $this->named['export'], $prior, $rules);
        }
        $registries = $this->rest($registries, $seals);
        unset($this->neighbours, $seals, $again);
        return $this->gather([...$first, ...$installed], $registries);
    }

    /** @return array{list<string>, list<string>} The subjects of this site with those that it corrects, then the other installed ones. */
    private function open(PageShelfWriter $writer, array $state, array $applied, \Closure $rights): array
    {
        [$this->writer, $this->state, $this->applied, $this->rights] = [$writer, $state, $applied, $rights];
        $this->install();
        $own = ReadingRecords::own($state, $applied);
        $this->neighbours = new Neighbours($own + $this->graph);
        $this->beside = ReadingRecords::beside($state, $applied);
        $first = array_map('strval', array_keys($own + array_intersect_key($this->graph, array_fill_keys($this->beside['whole'], true))));
        return [$first, array_map('strval', array_keys(array_diff_key($this->graph, array_flip($first))))];
    }

    /** Read the catalogue once: its places, its links and an outline of each subject. */
    private function install(): void
    {
        $lean = PageAdmission::restrictions($this->state) === [];
        $former = $this->former?->section('graph') ?? [];
        $known = [];
        foreach ($former as $id => $row) {
            $known[$row['file']] = [$row['digest'], $id];
        }
        $targets = static fn(array $row): array => array_values(array_unique(array_filter(array_column($row['relations'] ?? [], 'target'), 'is_string')));
        // An instance without the project record shows its own subjects only.
        foreach (isset($this->state['catalog']['omniscenda']) ? BundledKnowledge::each($known) : [] as $id => $entry) {
            if (!isset($entry['article'])) {
                if ($this->writer->carry($this->former, 'outline', (string)$id)) {
                    $this->graph[$id] = $former[$id];
                    continue;
                }
                $entry = BundledKnowledge::one($entry['file'], $entry['digest']) + $entry;
            }
            // The history of one subject finds its neighbours here too.
            $outline = BundledKnowledge::outline($entry, $lean);
            $this->writer->part('outline', (string)$id, $outline);
            $present = $targets($entry['article']);
            $this->graph[$id] = ['file'=>$entry['file'], 'digest'=>$entry['digest'], 'slug'=>$entry['article']['slug'] ?? null, 'targets'=>$present,
                'former'=>array_values(array_diff(array_unique(array_merge([], ...array_map($targets, $entry['versions']))), $present)),
                'seal'=>hash(PageEdition::SEAL, serialize(array_diff_key($outline, ['digest'=>true])))];
        }
        $this->writer->section('graph', $this->graph);
    }

    /** What decides the pages of each installed subject, beside the rights and the records of this site: its own bytes and what its neighbours show. */
    private function seals(array $own): array
    {
        $near = $twins = [];
        foreach ($this->graph + $own as $id => $row) {
            foreach (Neighbours::targets($row) as $target) {
                $near[$target][] = $id;
                $near[$id][] = $target;
            }
            foreach ($row['former'] ?? [] as $target) {
                $near[$id][] = $target;
            }
            $twins[$row['slug'] ?? ''][] = $id;
        }
        // A subject of this site changes the pages of its neighbours too. When its admission requires another subject, any change can close it.
        $all = hash(PageEdition::SEAL, serialize([$own, array_column($this->graph, 'digest', 'file')]));
        // One that this site took over and hides is claimed all the same.
        $held = array_map(static fn(mixed $row): string => isset($row['admission']) ? $all : hash(PageEdition::SEAL, serialize($row)), $own)
            + array_fill_keys(array_keys(BundledKnowledge::claimed($this->state, $this->applied)), 'claimed');
        $seals = [];
        foreach ($this->graph as $id => $row) {
            $twin = $twins[$row['slug'] ?? ''];
            $beside = array_unique([...$near[$id] ?? [], ...count($twin) > 1 ? $twin : []]);
            sort($beside, SORT_STRING);
            $shown = [$row['digest'], TextLinks::digest((string)$id), $held[$id] ?? ''];
            foreach ($beside as $one) {
                $shown[] = $one . ' ' . ($held[$one] ?? $this->graph[$one]['seal'] ?? '');
            }
            $seals[$id] = hash(PageEdition::SEAL, implode("\n", $shown));
        }
        return $seals;
    }

    /** Take the page of a subject as it was prepared before, when nothing that it shows has changed. */
    private function reuse(string $id, string $seal): bool
    {
        $row = $this->former?->part('kept', $id);
        // An illustration belongs to the files of the whole edition, so its few pages are always made again.
        $named = $row['named']['read'] ?? [];
        if ($row === null || $row['seal'] !== $seal || BundledKnowledge::illustrated($id)
            || (($named['_publicGroup'] ?? '') !== ReviewedNames::group($named))
            || (($named['_naming'] ?? null) !== ReviewedNames::acquired($named))) {
            return false;
        }
        foreach ([...self::USES, 'otherExport'] as $use) {
            if (isset($row['named'][$use])) {
                $this->named[$use][$id] = $row['named'][$use];
            }
            if (isset($row['dated'][$use])) {
                $this->dated[$use][$id] = $row['dated'][$use];
            }
        }
        if ($row['day']) {
            $this->days[$id] = true;
            return true;
        }
        foreach (self::PARTS as $kind) {
            $this->writer->carry($this->former, $kind, $id);
        }
        return true;
    }

    /** The pages of these subjects. Their addresses are not known yet. */
    private function group(array $ids, array $seals, bool $own): void
    {
        [$view, $bundle] = $this->view($ids);
        $this->prior = $view['pageRegistry'] ?? [];
        $frame = PageLibrary::frame($view, $this->lang);
        $keys = array_fill_keys($ids, true);
        $this->note('read', $frame[0], Subject::index($frame[1]), $keys, $own);
        $this->note('export', $frame[0], Subject::index($frame[2]), $keys, $own);
        // Another language changes nothing of these when the subject has no translation and no date.
        $translations = array_filter($ids, fn(string $id): bool => isset($this->dated['read'][$id]) || !empty($frame[0][$id]['variants']));
        if ($translations !== []) {
            $this->note('other', $frame[0], Subject::index(Visitor::project($frame[0], $this->other, false, true)), $keys, $own);
        } else {
            $this->named['other'] += array_intersect_key($this->named['read'], $keys);
        }
        if (($this->state['portableVersion'] ?? null) === 1) {
            $this->named['otherExport'] ??= [];
            if ($translations === []) {
                $this->named['otherExport'] += array_intersect_key($this->named['export'], $keys);
            } else {
                $export = Subject::index(Visitor::project($frame[0], $this->other, true, true));
                $this->named['otherExport'] += self::names($export, $keys, true);
            }
        }
        $only = ['ids'=>array_diff_key($keys, $this->days), 'rest'=>false, 'registry'=>self::UNPLACED, 'calendar'=>null];
        // Only the pages that this site composes can be missing in one language.
        $translated = $own ? PageLibrary::build($view, $this->other, false, $unused, $only)['pages'] : null;
        $this->pages($view, $bundle, $frame, $only, $translated, $seals, [self::UNPLACED, self::UNPLACED]);
    }

    /** What depends on all the subjects: the days and the years, the groups of homonyms and the reading guide. */
    private function rest(array $registries, array $seals): array
    {
        $ids = array_map('strval', array_keys($this->days));
        $members = [];
        foreach ($registries as $registry) {
            array_push($members, ...array_merge([], ...array_column($registry['groups'], 'members')));
        }
        [$view, $bundle] = $this->view($ids, $members);
        $only = ['ids'=>array_fill_keys($ids, true), 'rest'=>true];
        $translated = PageLibrary::build($view, $this->other, false, $unused, $only + ['registry'=>$registries['other'], 'calendar'=>[$this->dated['other'], $this->dated['other']]]);
        $built = $this->pages($view, $bundle, PageLibrary::frame($view, $this->lang), $only, $translated['pages'], $seals, [$registries['read'], $registries['export']]);
        return ['read'=>$built[0], 'export'=>$built[1], 'other'=>$translated['registry']];
    }

    /** Build and keep these pages. Returns the addresses with those of the calendar. */
    private function pages(array $view, array $bundle, array $frame, array $only, ?array $translated, array $seals, array $registries): array
    {
        $calendar = static fn(array $one, array $other): array => ['calendar'=>$only['rest'] ? [$one, $other] : null];
        $read = PageLibrary::build($view, $this->lang, false, $citations,
            $only + ['registry'=>$registries[0]] + $calendar($this->dated['read'], $this->dated['export']) + ['frame'=>$frame]);
        $export = PageLibrary::build($view, $this->lang, true, $citations,
            $only + ['registry'=>$registries[1]] + $calendar($this->dated['export'], $this->dated['read']) + ['frame'=>$frame, 'sources'=>$citations]);
        $grants = WikiMarkdown::grants($view, $read['pages'], $this->lang, $bundle, $this->graph);
        $dates = ReadingRecords::dates($view, $this->lang, array_intersect_key($read['pages'], $only['ids']));
        $seen = [array_column($frame[1], 'id', 'id'), array_column($frame[2], 'id', 'id')];
        foreach (array_keys($only['ids'] + $read['pages'] + $export['pages'] + $export['extracts'] + ($translated ?? [])) as $id) {
            $page = $read['pages'][$id] ?? null;
            $described = $translated === null ? ($page === null ? null : isset($page['technical'])) : (isset($translated[$id]) ? isset($translated[$id]['technical']) : null);
            $row = ['seal'=>$seals[$id] ?? null, 'day'=>isset($this->days[$id]), 'seen'=>[isset($seen[0][$id]), isset($seen[1][$id])],
                'has'=>[$page !== null, isset($export['pages'][$id]), $described !== null], 'digest'=>$read['digests'][$id] ?? null, 'grant'=>$grants[$id] ?? null, 'dates'=>$dates[$id] ?? null];
            foreach ([...self::USES, 'otherExport'] as $use) {
                $row['named'][$use] = $this->named[$use][$id] ?? null;
                $row['dated'][$use] = $this->dated[$use][$id] ?? null;
            }
            $about = $described === null ? [] : ['described'=>$described];
            if ($page !== null) {
                if (is_string($page['subject_id'] ?? null)) {
                    $page['names'] = TextLinks::names((string)$id);
                }
                $row['words'] = PageSearch::words($page, $read['pages']);
                $page['words'] = $page['edition'] = $page['url'] = null;
                $row['light'] = PageSearch::light((string)$id, $page);
                if (isset($page['technical'], $only['ids'][$id])) {
                    $row['edges'] = ReadingRecords::edges($view['catalog'][$id], $page['technical']);
                }
                $about['citations'] = ReadingSource::fromPages($frame[0], [$id=>$page], $this->lang);
                foreach ($about['citations'] as $key => $record) {
                    foreach ($record['references'] as $reference) {
                        $about['keys'][$reference['citationId']] = $key;
                    }
                }
                $this->writer->part('read', (string)$id, $page);
            }
            if (isset($export['pages'][$id])) {
                $this->writer->part('export', (string)$id, array_replace($export['pages'][$id], ['edition'=>null, 'url'=>null]));
            }
            if (isset($export['extracts'][$id])) {
                $this->writer->part('extracts', (string)$id, array_replace($export['extracts'][$id], ['edition'=>null]));
            }
            if (isset($export['pages'][$id]) || isset($export['extracts'][$id])) {
                $about['exports'] = self::parts($export['extracts'][$id] ?? $export['pages'][$id], isset($export['pages'][$id]));
            }
            $this->writer->part('about', (string)$id, $about);
            $this->writer->part('kept', (string)$id, $row);
        }
        foreach (['read'=>$read, 'export'=>$export] as $use => $library) {
            $this->assets[$use] = ($this->assets[$use] ?? []) + $library['assets'];
            $this->parents[$use] = array_merge_recursive($this->parents[$use] ?? [], $library['parents']);
        }
        $this->identity = PageLibrary::together($this->identity, $read['identity']);
        return [$read['registry'], $export['registry']];
    }

    /** The sections of the whole edition, from what was kept of each page. The order of the catalogue holds, whatever was made again. */
    private function gather(array $subjects, array $registries): string
    {
        $order = array_values(array_unique([...$subjects, ...$this->writer->keys('kept')]));
        $sections = ['read urls'=>[], 'export urls'=>[], 'other urls'=>[], 'light'=>[], 'words'=>[], 'edges'=>[], 'dates'=>[], 'read markdown'=>[]];
        $digests = $cited = [];
        $seen = ['read'=>[], 'export'=>[]];
        foreach ($order as $id) {
            $row = $this->writer->read('kept', $id);
            foreach (self::USES as $n => $use) {
                if ($row['has'][$n]) {
                    [$lang, $requested] = $use === 'other' ? [$this->other, $this->other] : [$this->family, $this->lang];
                    $sections["$use urls"][$id] = PageLibrary::url($registries[$use]['byId'][$id] ?? null, $lang, $requested);
                }
                if ($row['seen'][$n] ?? false) {
                    $seen[$use][$id] = $id;
                }
            }
            foreach (['light'=>'light', 'words'=>'words', 'edges'=>'edges', 'dates'=>'dates', 'grant'=>'read markdown'] as $name => $section) {
                if (isset($row[$name])) {
                    $sections[$section][$id] = $row[$name];
                }
            }
            if ($row['digest'] !== null) {
                $digests[$id] = $row['digest'];
            }
            foreach (array_keys($this->writer->read('about', $id)['citations'] ?? []) as $key) {
                $cited[substr((string)$key, 0, 2)][$key] = ($cited[substr((string)$key, 0, 2)][$key] ?? '') . ' ' . $id;
            }
        }
        foreach ($cited as $head => $rows) {
            $this->writer->part('cited', (string)$head, $rows);
        }
        unset($cited, $row);
        foreach ($this->parents['read'] as $id => $rows) {
            if (isset($sections['words'][$id])) {
                $sections['words'][$id] = PageSearch::words(['title'=>$sections['words'][$id], 'parents'=>$rows, 'body'=>[]], array_column($rows, null, 'id'));
            }
        }
        // The subjects of this site stand after the installed ones here, as in the index of the copies.
        $sections['read markdown'] = array_replace(array_intersect_key($this->graph, $sections['read markdown']), $sections['read markdown']);
        $sections['read domains'] = WikiMarkdown::domains($sections['read markdown']);
        // A public illustration is never copied here. Its bytes always come from the proved catalogue.
        $placed = array_any(array_keys($this->assets['read'] + $this->assets['export']), static fn(int|string $url): bool => str_starts_with((string)$url, '/media/composition/'));
        $issued = $placed ? PageComposition::issuedFiles(BundledKnowledge::pictured(), $this->family) : [];
        foreach (['read', 'export'] as $use) {
            $sections["$use assets"] = array_replace($this->assets[$use], array_map(static fn(array $file): array => array_diff_key($file, ['bytes'=>true]),
                array_intersect_key($this->assets[$use], $issued)));
            $sections["$use registry"] = $registries[$use];
            $sections["$use parents"] = $this->parents[$use];
            $sections["$use legacy"] = array_intersect($this->state['legacyPaths'] ?? [], $seen[$use]);
        }
        foreach (array_chunk($sections['words'], self::WORDS, true) as $n => $words) {
            $this->writer->part('words', (string)$n, $words, packed: false);
            $sections['worded'] = ($sections['worded'] ?? []) + array_fill_keys(array_keys($words), $n);
        }
        unset($sections['words'], $words);
        foreach ($sections as $name => $section) {
            $this->writer->section($name, $section);
        }
        foreach (self::PARTS as $kind) {
            $this->writer->order($kind, $order);
        }
        $this->identity['paths'] = array_intersect_key($this->prior[$this->family]['byId'] ?? [], $seen['read']);
        return PageLibrary::edition($this->identity, $digests);
    }

    /**
     * The state as these subjects need it: them with their text, their neighbours in outline, and what this site itself holds.
     *
     * @return array{array, array} The view under the present rights, then the installed subjects that it holds.
     */
    private function view(array $ids, array $more = [], bool $overlays = true): array
    {
        $entries = [];
        foreach (array_intersect_key($this->graph, array_fill_keys($ids, true) + array_fill_keys($this->beside['whole'], true)) as $id => $place) {
            $entries[$id] = BundledKnowledge::one($place['file'], $place['digest']);
        }
        $near = array_fill_keys([...$more, ...$this->beside['near']], true) + $entries;
        foreach ($entries as $id => $entry) {
            $near += $this->neighbours->keys((string)$id, ...[...$entry['versions'], $entry['article']]);
        }
        foreach (array_intersect_key(ReadingRecords::own($this->state, $this->applied), array_fill_keys($ids, true)) as $id => $_) {
            $near += $this->neighbours->keys((string)$id, ...ReadingRecords::revisions($this->state, $this->applied, (string)$id));
        }
        $bundle = [];
        foreach (array_intersect_key($this->graph, $near) as $id => $_) {
            $bundle[$id] = $entries[$id] ?? $this->writer->read('outline', (string)$id);
        }
        $view = Application::merge($this->state, array_diff_key($this->applied, $overlays ? [] : ['legacyOverlays'=>true]) + ['bundle'=>$bundle]);
        ($this->rights)($view);
        return [$view, $bundle];
    }

    /** What the whole catalogue needs of these subjects: what decides their address, and their facts that hold a date. */
    private function note(string $use, array $catalog, array $articles, array $ids, bool $own): void
    {
        $reviewed = ($this->state['calendarReviews'] ?? []) !== [];
        foreach (array_intersect_key($articles, $ids) as $id => $article) {
            // What this site itself holds can name the releases of other subjects, so it stays whole.
            $row = $own ? $article : PageCalendar::dated($article, $reviewed);
            if ($row !== null) {
                $this->dated[$use][$id] = $row;
                if (PageCalendar::subject($article)) {
                    $this->days[$id] = true;
                }
            }
        }
        if ($use !== 'other' && $this->lang !== $this->family) {
            // An address belongs to the language and never to one of its regions.
            $articles = Subject::index(Visitor::project($catalog, $this->family, $use === 'export', true));
        }
        $this->named[$use] += self::names($articles, $ids, ($this->state['portableVersion'] ?? null) === 1);
    }

    /** What decides an address, from the public form of these subjects. */
    private static function names(array $articles, array $ids, bool $portable = false): array
    {
        $kinds = ['created_by'=>true, 'located_in'=>true, 'part_of'=>true];
        $rows = [];
        foreach (array_intersect_key($articles, $ids) as $id => $article) {
            $rows[$id] = ['id'=>$article['id'], 'title'=>$article['title'], 'type'=>$article['type'],
                ...($portable && ($naming = ReviewedNames::acquired($article)) ? ['_naming'=>$naming] : []),
                ...($portable && ReviewedNames::broad($article['type']) ? ['_publicGroup'=>ReviewedNames::group($article)] : []),
                ...($portable && ($codes = ReviewedNames::municipalities($article)) ? ['_municipalities'=>$codes] : []),
                ...($portable && $article['type'] === 'Article' ? ['_leadRefs'=>$article['_leadRefs'] ?? [], 'lead'=>mb_substr($article['lead'] ?? '',0,320)] : []),
                'relations'=>array_values(array_filter($article['relations'], static fn(array $edge): bool => isset($kinds[$edge['kind']]))),
                'facts'=>$portable ? $article['facts'] : array_values(array_filter($article['facts'],
                    static fn(array $fact): bool => in_array($fact['presentation'] ?? null, ['year', 'release'], true)))];
        }
        return $rows;
    }

    private function originPaths(array $groups): array
    {
        $rows = $this->bothLanguages($groups, false);
        $prior = ArticleOverlay::reserved($this->state, $this->applied['legacyOverlays'])['pageRegistry'] ?? [];
        return ['fr'=>PagePaths::build($rows['fr'], 'fr', $prior['fr'] ?? [])['byId'], 'en'=>PagePaths::build($rows['en'], 'en', $prior['en'] ?? [])['byId']];
    }

    /** What decides the addresses of all these subjects, in both languages. */
    private function bothLanguages(array $groups, bool $overlays, ?array &$eligible = null): array
    {
        $rows = ['fr'=>[], 'en'=>[]];
        $rules = PagePaths::rules($this->state);
        foreach ($groups as $group) {
            [$view] = $this->view($group, overlays: $overlays);
            $this->prior = $view['pageRegistry'] ?? [];
            $catalog = PageAdmission::catalog($view);
            $ids = array_fill_keys($group, true);
            foreach (array_keys($rows) as $lang) {
                $named = self::names(Subject::index(Visitor::project($catalog, $lang, false, $eligible !== null)), $ids, $eligible !== null);
                $rows[$lang] += $named;
                if ($eligible === null || array_intersect_key($named, $eligible[$lang]) === []) {
                    continue;
                }
                // A title and type already identify a public reader-only page. No restricted fact may enter a path.
                $export = Subject::index(Visitor::project($catalog, $lang, true, true));
                foreach (array_intersect_key($named, $eligible[$lang]) as $id => $read) {
                    if (!PagePaths::agrees($read, $export[$id] ?? null, $lang, $rules)) {
                        unset($eligible[$lang][$id]);
                    }
                }
            }
        }
        return $rows;
    }

    /**
     * The addresses that these changes would take, before anyone sees them. Each expected subject must have its page in both languages.
     *
     * @param list<string> $expected
     * @param array|null $view The records of the expected subjects and of their neighbours, under these changes.
     * @param list<string> $portableIds Expected subjects explicitly selected for portable-v1 paths.
     */
    public static function reserve(array $state, array $applied, array $expected, ?array &$view = null, array $portableIds = []): array
    {
        if (array_diff($portableIds, $expected) !== []) {
            throw new \InvalidArgumentException('Portable paths can only be reserved for expected subjects.');
        }
        if (($state['portableVersion'] ?? null) === 1) {
            $known = ($state['pageRegistry']['fr']['byId'] ?? []) + ($state['pageRegistry']['en']['byId'] ?? []);
            $portableIds = array_unique([...$portableIds, ...array_diff($expected, array_keys($known))]);
        }
        [$preparation, $rows, $eligible] = self::naming($state, $applied, $portableIds ? null : []);
        [$view] = $preparation->view($expected);
        $registry = $preparation->prior;
        $rules = PagePaths::rules($state);
        foreach (['fr', 'en'] as $lang) {
            $pages = PageLibrary::build($view, $lang, false, $sources, ['ids'=>array_fill_keys($expected, true), 'rest'=>false, 'registry'=>self::UNPLACED, 'calendar'=>null])['pages'];
            if (array_diff($expected, array_map('strval', array_keys($pages))) !== []) {
                throw new \RuntimeException('Proposed article is unavailable.');
            }
            $selected = PagePaths::selection($rows[$lang], $lang, $registry[$lang] ?? [], $eligible[$lang] ?? [], $portableIds, $rules);
            foreach (PagePaths::build($rows[$lang], $lang, $registry[$lang] ?? [], $selected, $rules, $eligible[$lang] ?? null) as $field => $entries) {
                $registry[$lang][$field] = $entries + ($registry[$lang][$field] ?? []);
            }
        }
        return $registry;
    }

    /** Inspect admitted names in bounded groups, without rendering the entire catalogue in one view. */
    public static function inventory(array $state, array $applied): array
    {
        [$preparation, $rows, $eligible] = self::naming($state, $applied, null);
        return [$preparation->prior, $rows, $eligible];
    }

    private static function naming(array $state, array $applied, ?array $portableIds): array
    {
        // Existing prepared names carry only the facts used by the legacy scheme.
        $former = $portableIds === [] ? PageEdition::under($state, $applied) : null;
        $preparation = new self('fr', $former);
        [$first, $installed] = $preparation->open(new PageShelfWriter(tmpfile() ?: throw new \RuntimeException('Cannot prepare the addresses.')), $state, $applied, static function (): void {});
        $groups = [$first, ...array_chunk($installed, self::GROUP)];
        $portableIds ??= [...$first, ...$installed];
        $eligible = $portableIds === [] ? null : array_fill_keys(['fr', 'en'], array_fill_keys($portableIds, true));
        if (($applied['legacyOverlays'] ?? []) !== []) {
            $preparation->applied['originPaths'] = $preparation->originPaths($groups);
        }
        // A prepared page already tells what decides its address, as long as its subject and its neighbours are the same.
        $rows = ['fr'=>[], 'en'=>[]];
        $seals = $former === null ? [] : $preparation->seals(ReadingRecords::own($state, $applied));
        foreach ($former === null ? [] : $installed as $n => $id) {
            $kept = $former->part('kept', $id);
            if ($kept !== null && $kept['seal'] === $seals[$id]) {
                foreach (['fr'=>'read', 'en'=>'other'] as $lang => $use) {
                    $rows[$lang] += isset($kept['named'][$use]) ? [$id=>$kept['named'][$use]] : [];
                }
                unset($installed[$n]);
            }
        }
        foreach ($preparation->bothLanguages([$first, ...array_chunk($installed, self::GROUP)], true, $eligible) as $lang => $made) {
            $rows[$lang] = array_replace(array_intersect_key(array_fill_keys(array_merge(...$groups), []), $rows[$lang] + $made), $rows[$lang] + $made);
        }
        return [$preparation, $rows, $eligible];
    }

    /** Whether a page can be taken away whole, and its parts that can be. */
    private static function parts(array $selection, bool $whole): array
    {
        $nodes = array_filter($selection['body'], static fn(array $node): bool =>
            !empty($node['heading']) && ($node['key'] !== 'sections' || empty($selection['_incompleteSections'])));
        return ['whole'=>$whole, 'nodes'=>array_column($nodes, 'key')];
    }
}

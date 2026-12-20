<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DomainException;

/** Local worker protocol. Each assigned step returns through its own active role grant. */
final class ResearchWork
{
    public static function call(array &$s, string $op, array $input, array $actor): array
    {
        $now = time();
        if (!in_array($op, ['researchauthorize', 'researchreply'], true)) {
            Research::check($actor['role'] === 'worker', 'Worker grant required.');
        }
        if ($op === 'researchsetup') {
            $config = $input['config'] ?? [];
            Research::check(in_array($config['mode'] ?? null, ['fixture','live'], true)
                && preg_match('/^[0-9a-f]{64}$/D', $config['revision'] ?? '')
                && is_array($config['policies'] ?? null)
                && is_int($config['run']['max_topics'] ?? null)
                && is_int($config['run']['dispatch_seconds'] ?? null)
                && $config['run']['max_topics'] > 0 && $config['run']['max_topics'] <= 2
                && $config['run']['dispatch_seconds'] > 0 && $config['run']['dispatch_seconds'] <= 900,
                'Invalid or excessive worker configuration.');
            foreach (['author','reviewer','validator'] as $role) {
                Research::check(($config['roles'][$role]['provider'] ?? null) === 'codex',
                    'Unsupported research provider.');
            }
            foreach ($s['researchRuns'] as $record) {
                Research::check($record['mode'] === $config['mode'], 'Use separate instances for live and simulated work.');
            }
            if ($config !== ($s['researchConfig'] ?? null)) {
                $s['researchConfig'] = $config;
                ++$s['version'];
            }
            if (($input['restart'] ?? false) === true) {
                self::recover($s, $actor, $now, true);
            }
            return ['version'=>$s['version'], 'revision'=>$config['revision']];
        }
        if ($op === 'researchclaim') {
            return self::claim($s, $actor, $now);
        }
        $job = $s['jobs'][Research::text($input, 'job')] ?? throw new DomainException('Unknown job.');
        $digest = hash('sha256', serialize([$actor['id'], $actor['role'], $op, $input]));
        if (isset($job['receipt']) && hash_equals($job['receipt']['digest'], $digest)) {
            return $job['receipt']['response'];
        }
        $run = &$s['researchRuns'][$job['payload']['run']];
        $step = $run['step'];
        Research::check($run['job'] === $job['id'] && $run['status'] === 'running', 'Job superseded.');
        $lease = Research::text($input, 'lease');
        if ($op === 'researchauthorize') {
            Research::check($actor['role'] === Research::ROLES[$step] && $job['status'] === 'running'
                && hash_equals($job['lease'], $lease) && $now < min($job['expires'], $run['deadline'])
                && $run['mode'] === ($s['researchConfig']['mode'] ?? null)
                && ($step === 'discover' ? $s['researchConfig']['policies'] === $run['settings']['policies']
                    : self::permitted($s, $run)), 'Assignment, role or source permissions unavailable.');
            return ['authorized'=>true];
        }
        $details = ['attempt'=>$job['attempt'], 'elapsed'=>$now - $job['started_at']];
        if ($run['mode'] === 'live' && !in_array($step, ['discover','bind_source'], true)
            && is_array($input['usage'] ?? null)) {
            $details['usage'] = $input['usage'];
        }
        if ($op === 'researchfailure') {
            Research::check($job['status'] === 'running' && hash_equals($job['lease'], $lease),
                'Job no longer assigned.');
            $run['reason'] = Research::text($input, 'reason');
            ResearchQueue::stop($s, $job['id'], $run['reason'], $now);
            $run['status'] = 'deferred';
        } else {
            Research::check($actor['role'] === Research::ROLES[$step], 'Incorrect report role.');
            Research::check(is_array($input['report'] ?? null), 'Missing report.');
            $report = $input['report'];
            ResearchQueue::finish($s, $job['id'], $lease, ['digest'=>hash('sha256', serialize($report))], $now);
            $run['status'] = 'deferred';
            $run['reason'] = 'Review required.';
            if (isset($report['verdict'])) {
                $details['verdict'] = Research::text($report, 'verdict', 32);
            }
            if ($run['deadline'] <= $now) {
                $run['reason'] = 'Research window expired.';
            } else {
                self::advance($s, $run, $report, $actor);
            }
        }
        unset($run['pauseRequested']);
        Research::log($s, $run, $op, $actor, $details + ['step'=>$step, 'job'=>$job['id'],
            'assessment_id'=>$run['assessment_id'] ?? null,
            'reason'=>$run['reason'], 'revision'=>$run['revision'] ?? null]);
        $response = ['id'=>$run['id'],'version'=>$s['version'],'status'=>$run['status'],'step'=>$run['step']];
        $s['jobs'][$job['id']]['receipt'] = ['digest'=>$digest,'response'=>$response];
        return $response;
    }

    private static function recover(array &$s, array $actor, int $now, bool $restart): void
    {
        ResearchQueue::recover($s, $now, $restart);
        foreach ($s['researchRuns'] as &$case) {
            if (in_array($case['status'], ['paused','queued'], true) && $case['deadline'] <= $now) {
                $case['reason'] = 'Research window expired. Review the case before starting a new topic.';
                ResearchQueue::stop($s, $case['job'], $case['reason'], $now);
                $case['status'] = 'deferred';
                unset($case['pauseRequested']);
                Research::log($s, $case, 'expired', $actor, ['reason'=>$case['reason']]);
            }
            if ($case['status'] === 'running' && $s['jobs'][$case['job']]['status'] === 'blocked') {
                $case['status'] = 'blocked';
                $case['reason'] = ($restart ? 'Worker restarted.' : 'Lease expired.')
                    . ' Check usage and effects before retrying.';
                Research::log($s, $case, $restart ? 'interrupted' : 'expired', $actor, ['reason'=>$case['reason']]);
            }
        }
        unset($case);
    }

    private static function claim(array &$s, array $actor, int $now): array
    {
        self::recover($s, $actor, $now, false);
        foreach ($s['researchRuns'] as $case) {
            if ($case['status'] === 'running') {
                return ['status'=>'idle'];
            }
        }
        $job = ResearchQueue::claim($s, $actor['id'], $now, 150);
        if (!$job) {
            return ['status'=>'idle'];
        }
        $run = &$s['researchRuns'][$job['payload']['run']];
        $step = $run['step'];
        $role = Research::ROLES[$step];
        if ($run['deadline'] <= $now || $run['mode'] !== ($s['researchConfig']['mode'] ?? null)
            || ($step !== 'discover' && !self::permitted($s, $run))) {
            ResearchQueue::stop($s, $job['id'], 'Window or authority unavailable.', $now);
            $run['status'] = 'deferred';
            $run['reason'] = 'Window or authority unavailable.';
            Research::log($s, $run, 'deferred', $actor, ['reason'=>$run['reason']]);
            return ['status'=>'deferred'];
        }
        $run['status'] = 'running';
        $run['reason'] = 'Processing ' . $step;
        Research::log($s, $run, 'assigned', $actor, ['attempt'=>$job['attempt']]);
        $context = ['topic'=>$run['topic'], 'domain'=>$run['domain']];
        if ($step !== 'discover') {
            $context['passage'] = $run['passage'];
            $context['uses'] = $run['policy']['uses'];
            $context['basis'] = $run['policy']['basis'];
            $context['expires'] = $run['policy']['expires'];
            // The assignment clock belongs to the service, never to the model or source.
            $context['authorization'] = ['checked_at'=>gmdate('Y-m-d\TH:i:s\Z', $now),
                'expires_at'=>$context['expires'], 'within_window'=>strtotime($context['expires']) > $now];
            $s['jobs'][$job['id']]['authorization'] = $context['authorization'];
            if ($step === 'submit') {
                if (isset($run['priorReview'])) {
                    $context['requested_changes'] = $run['returned'];
                    $context['previous_description'] = $run['priorReview']['submitted']['description'];
                }
                $context['allow_new'] = isset($run['mission']) && ($run['policy']['allow_new'] ?? false) === true;
                $context['candidates'] = array_values(array_map(static fn($row) =>
                    array_intersect_key($row, array_flip(['id','title','type','lang'])),
                    Visitor::project(PageAdmission::catalog($s), 'fr', false)));
                if ($context['allow_new'] && ($run['policy']['linked'] ?? false) === true) {
                    $context['linked'] = true;
                    if (self::linkedBnf($run)) {
                        $passage = $run['passage'];
                        $type = ResearchIdentity::bnfWorkType($passage);
                        $candidates = self::bnfCandidates($s, $run, array_column($context['candidates'], null, 'id'));
                        // The generic contribution bridge rejects every title collision.
                        // Omit only distinct works that its title check would otherwise reject.
                        $context['localCandidates'] = array_values(array_filter($candidates,
                            static fn(array $row): bool => !(ResearchIdentity::sameCatalogueTitle($row['title'], $passage['title'])
                                && ResearchIdentity::bnfDistinctWork($row, $passage, $type))));
                        if ($context['localCandidates'] === []) {
                            // The worker falls back to public candidates for an empty local list.
                            $context['candidates'] = [];
                        }
                    } else {
                        $context['localCandidates'] = $context['candidates'];
                    }
                }
                if ($run['mode'] === 'live' && isset($run['policy']['adapter'])) {
                    // Send only public title/type matches, never the entire unrelated catalogue.
                    $text = mb_strtolower($run['topic'] . ' ' . $run['passage']['text']);
                    if ($run['domain'] === 'tower') {
                        $text .= ' monument';
                    }
                    $context['candidates'] = array_values(array_filter($context['candidates'],
                        static function ($row) use ($text): bool {
                            $tokens = preg_split('/[^\pL\pN]+/u', mb_strtolower($row['title']), -1, PREG_SPLIT_NO_EMPTY);
                            foreach ($tokens as $token) {
                                if (!str_contains($text, $token)) {
                                    return false;
                                }
                            }
                            return (bool)$tokens;
                        }));
                }
            }
            if ($step === 'assess_link') {
                $context['draft'] = $run['dependencies'][0]['draft'];
                $context['proposal'] = ['description'=>$run['dependencies'][0]['description']];
            }
            if (in_array($step, ['assess','content_decision'], true)) {
                $context['draft'] = $run['draft'];
                if (isset($run['submitted'])) {
                    $context['proposal'] = $run['submitted'];
                }
            }
            if ($step === 'content_decision' || $step === 'submit') {
                $context['source_decision'] = [
                    'verdict'=>$run['reports']['source_decision']['verdict'],
                    'edition'=>$run['reference']['edition'],
                    'evidence'=>$run['reference']['id'],
                    'permitted_uses'=>$run['reference']['uses'],
                    'expires'=>$run['reference']['expires'],
                ];
            }
            if ($step === 'content_decision') {
                $context['affected_subjects'] = self::subjects($run);
                if (!empty($run['dependencies'])) {
                    $context['dependency'] = $run['dependencies'][0];
                    $context['dependency_assessment'] = $run['reports']['assess_link'];
                }
                $context['subject_revision'] = $run['targetRevision'];
                $context['assessment_id'] = $run['assessment_id'];
                $context['assessment'] = $run['reports']['assess'];
                $context['difference'] = $run['difference'];
            }
        }
        return ['status'=>'running', 'id'=>$job['id'], 'lease'=>$job['lease'], 'step'=>$step,
            'role'=>$role, 'mode'=>$run['mode'], 'seconds'=>min(120, $run['deadline'] - $now),
            'settings'=>$run['settings']['roles'][$role] ?? null, 'context'=>$context];
    }

    private static function subjects(array $run): array
    {
        return array_merge([$run['draft']['subject']], array_column($run['dependencies'] ?? [], 'id'));
    }

    public static function permitted(array $s, array $run, bool $revision = false): bool
    {
        $url = $run['passage']['url'];
        $host = parse_url($url, PHP_URL_HOST);
        $policy = $s['researchConfig']['policies'][$host] ?? null;
        if (!is_array($policy) || $policy !== ($run['policy'] ?? null)) {
            return false;
        }
        try {
            ResearchEvidence::preflight($run['passage'], $policy);
        } catch (DomainException) {
            return false;
        }
        if (array_diff(['discover','store','model'], $policy['uses'])) {
            return false;
        }
        if (PageAdmission::heldUrl($s, $url)) {
            return false;
        }
        if (isset($run['priorReview']) && !isset($run['proposal'])) {
            $run['proposal'] = $run['priorReview']['proposal'];
            $revision = true;
        }
        if (isset($run['proposal'])) {
            $ids = self::subjects($run);
            foreach (array_merge([$run], $run['dependencies'] ?? []) as $index => $item) {
                $proposal = $s['queue'][$item['proposal']] ?? [];
                $id = $ids[$index];
                $expected = $revision && $index === 0 ? 'changes' : 'pending';
                if (($proposal['status'] ?? '') !== $expected || isset($proposal['successor'])
                    || ($proposal['research'] ?? '') !== $run['id']
                    || $proposal['record']['id'] !== $id || isset($s['catalog'][$id])
                    || Research::protectedReason($s, $id) !== null
                    || isset($s['sourceOwners'][Workflow::source($proposal['record'])])) {
                    return false;
                }
            }
            return ($s['missions'][$run['mission']]['status'] ?? '') === 'open';
        }
        if (isset($run['targetRevision'])) {
            $id = $run['draft']['subject'];
            if (!isset($run['previous']) && Research::protectedReason($s, $id) !== null) {
                return false;
            }
            $row = PageAdmission::catalog($s)[$id] ?? null;
            if (!$row || $row['revision'] !== $run['targetRevision'] || !$row['published'] || !$row['allowed']
                || Citations::project($row, false) === null) {
                return false;
            }
            if (isset($run['previous']) && ($s['researchRuns'][$run['previous']]['held'] ?? false)) {
                return false;
            }
        }
        return true;
    }

    private static function advance(array &$s, array &$run, array $report, array $actor): void
    {
        $step = $run['step'];
        if ($step === 'discover') {
            $passages = $report['passages'] ?? [];
            Research::check(is_array($passages) && array_is_list($passages) && count($passages) <= 3,
                'Invalid source selection.');
            $catalogue = array_filter($run['settings']['policies'], static fn($p) => isset($p['adapter']));
            if ($catalogue && $passages) {
                $pages = array_values(array_filter($report['diagnostics'] ?? [],
                    static fn($entry) => ($entry['code'] ?? null) === 'catalogue-page'));
                Research::check(count($pages) === 1 && count($passages) === 1 && ($pages[0]['returned'] ?? 0) >= 1
                    && $pages[0]['returned'] === ($pages[0]['total'] ?? null) && $pages[0]['returned'] <= 3,
                    'Catalogue selection requires a complete result page.');
                $expected = $run['domain'] === 'tower' ? 'heritage' : 'bnf';
                $selected = parse_url($passages[0]['url'] ?? '', PHP_URL_HOST);
                Research::check(($catalogue[$selected]['adapter'] ?? '') === $expected, 'Wrong catalogue for topic.');
            }
            $run['reason'] = 'No eligible passage found.';
            $run['diagnostics'] = [];
            foreach (array_slice($report['diagnostics'] ?? [], 0, 5) as $diagnostic) {
                $code = $diagnostic['code'] ?? $diagnostic['status'] ?? null;
                if (is_string($code) && preg_match('/^[a-zA-Z0-9_.-]{1,80}$/D', $code)) {
                    if ($code === 'catalogue-page') {
                        $total = $diagnostic['total'] ?? null;
                        $returned = $diagnostic['returned'] ?? null;
                        Research::check(is_int($total) && is_int($returned) && $returned >= 0
                            && $total >= $returned && $returned <= 3, 'Invalid catalogue counts.');
                        $run['diagnostics'][] = compact('code','total','returned');
                        if ($returned < $total) {
                            $passages = [];
                            $run['reason'] = 'Several records match. Refine the title or append an edition year (YYYY).';
                        }
                        continue;
                    }
                    $run['diagnostics'][] = ['code'=>$code];
                    if (in_array($code, ['ambiguous-catalogue-records','incomplete-catalogue-page'], true)) {
                        $passages = [];
                        $run['reason'] = 'Several records match. Refine the title or append an edition year (YYYY).';
                    }
                }
            }
            foreach ($passages as $passage) {
                foreach (['id','title','url','publisher','edition','retrieved','locator','text'] as $field) {
                    Research::text($passage, $field, $field === 'text' ? 10000 : 2048);
                }
                $host = parse_url($passage['url'], PHP_URL_HOST);
                $candidate = ['passage'=>$passage, 'policy'=>$run['settings']['policies'][$host] ?? null] + $run;
                if (self::permitted($s, $candidate)) {
                    $run = $candidate;
                    $run['reason'] = 'Passage selected for rights review.';
                    Research::queue($s, $run, 'source_decision');
                    break;
                }
            }
            return;
        }
        if (!self::permitted($s, $run)) {
            $run['reason'] = 'Target revision or source permissions changed.';
            return;
        }
        $passage = $run['passage'];
        if ($step === 'source_decision') {
            $ref = ResearchEvidence::qualify($passage, $run['policy'], $report);
            $run['reference'] = $ref;
            $run['reports'][$step] = $report;
            $run['reason'] = Research::text($report, 'rationale', 3000);
            $missing = array_diff(['read','reference','model','store'], $ref['uses']);
            if ($report['verdict'] === 'allow' && !$missing) {
                Research::queue($s, $run, 'submit');
            } else {
                if ($missing) {
                    $run['reason'] = 'Missing source permissions: ' . implode(', ', $missing) . '.';
                }
                if (!in_array('store', $ref['uses'], true)) {
                    unset($run['passage']);
                }
            }
            return;
        }
        $ref = $run['reference'];
        foreach (['read','reference','model','store'] as $use) {
            Research::check(ResearchEvidence::allows($ref, $use), 'Source use unavailable.');
        }
        if ($step === 'bind_source') {
            Research::check($report === ['evidence'=>$ref['id']], 'Wrong source binding.');
            $newChildren = isset($run['priorReview']) ? [] : ($run['dependencies'] ?? []);
            foreach (array_merge($newChildren, [$run]) as $item) {
                Workflow::run($s, 'allow', self::request($s) + ['id'=>$item['proposal'],
                    'reason'=>$run['reports']['source_decision']['rationale']], $actor);
            }
            Research::queue($s, $run, !$newChildren ? 'assess' : 'assess_link');
            return;
        }
        if ($step === 'submit') {
            $record = $report['record'] ?? null;
            $link = $report['link'] ?? null;
            unset($report['record'], $report['link']);
            $fields = ['subject','subject_title','subject_type','predicate','claim','evidence','locator','uncertainty'];
            Research::check(!array_diff(array_keys($report), $fields), 'Unexpected draft field.');
            foreach ($fields as $field) {
                Research::text($report, $field, 1024);
            }
            Research::check($report['evidence'] === $passage['id'] && $report['locator'] === $passage['locator'],
                'The cited passage differs from the supplied edition.');
            if (!ResearchEvidence::allows($ref, 'quote')) {
                $normalize = static fn(string $text): string => mb_strtolower(trim(preg_replace(
                    '/[^\pL\pN]+/u', ' ', \Normalizer::normalize($text, \Normalizer::FORM_KC))));
                $excerpt = $normalize($passage['text']);
                $wordings = [$report['claim'], $report['predicate']];
                if (isset($link['dependency'])) {
                    foreach (['title','description','predicate','claim'] as $name) {
                        $wordings[] = Research::text($link['dependency'], $name, 1024);
                    }
                }
                if ($record !== null) {
                    $wordings[] = Research::text($record, 'description', 3000);
                    $wordings[] = $report['subject_title'];
                }
                foreach ($wordings as $wording) {
                    $text = $normalize($wording);
                    Research::check($text !== '' && !str_contains(" $text ", " $excerpt "),
                        'The proposed public wording requires quotation permission.');
                    $words = explode(' ', $text);
                    for ($i = 0; $i + 11 <= count($words); ++$i) {
                        $phrase = implode(' ', array_slice($words, $i, 11));
                        Research::check(!str_contains(" $excerpt ", " $phrase "),
                            'The proposed public wording requires quotation permission.');
                    }
                }
            }
            $run['draft'] = $report;
            if (isset($run['priorReview']) && $report['subject'] !== 'new') {
                $run['reason'] = 'A revision cannot change the subject.';
                return;
            }
            $articles = Subject::index(Visitor::project(PageAdmission::catalog($s), 'fr', false));
            if ($report['subject'] === 'new') {
                if ($record === null) {
                    $run['reason'] = $report['uncertainty'];
                    return;
                }
                self::submitNew($s, $run, $record, $articles, $actor, $link);
                return;
            }
            $match = $run['identity'] = ResearchIdentity::match($articles, $report, $passage);
            $id = $report['subject'];
            $run['reason'] = $match['reason'];
            if ($match['status'] !== 'matched' || $match['id'] !== $id || !isset($articles[$id])) {
                return;
            }
            $run['targetRevision'] = $articles[$id]['revision'];
            $run['revision'] = $run['targetRevision'];
            if (count($articles[$id]['facts']) !== count($s['catalog'][$id]['facts'])) {
                $run['reason'] = 'A hidden fact prevents a complete comparison.';
                return;
            }
            $diff = $run['difference'] = ClaimComparison::compare($articles[$id], $report);
            $run['reason'] = $diff['reason'];
            if (in_array($diff['status'], ['add','duplicate','refinement'], true)) {
                Research::queue($s, $run, 'assess');
            }
            return;
        }
        $run['reason'] = Research::text($report, 'rationale', 3000);
        $run['reports'][$step] = $report;
        if ($step === 'assess_link') {
            $child = &$run['dependencies'][0];
            Workflow::run($s, 'assess', self::request($s) + ['id'=>$child['proposal'],
                'reason'=>$run['reason'], 'verdict'=>$report['verdict']], $actor);
            $child['status'] = $report['verdict'];
            if ($child['status'] === 'supported' && ($report['supporting_evidence'] ?? []) === [$passage['id']]
                && ($report['contrary_evidence'] ?? null) === []) {
                Research::queue($s, $run, 'assess');
            }
            return;
        }
        if ($step === 'assess') {
            if (isset($run['proposal'])) {
                Workflow::run($s, 'assess', self::request($s) + ['id'=>$run['proposal'],
                    'reason'=>$run['reason'], 'verdict'=>$report['verdict']], $actor);
            }
            $run['assessment_id'] = hash('sha256', serialize([$run['id'], $run['draft'], $run['submitted'] ?? null,
                $run['targetRevision'], $run['configRevision'], $ref['digest'], $report,
                $run['dependencies'] ?? [], $run['reports']['assess_link'] ?? null]));
            if (isset($run['previous'])) {
                $run['comparison'] = ResearchRecheck::compare($s['researchRuns'][$run['previous']], $run);
                $run['status'] = 'compared';
            } elseif (($report['verdict'] ?? '') === 'supported'
                && ($report['supporting_evidence'] ?? []) === [$passage['id']]
                && ($report['contrary_evidence'] ?? null) === []) {
                Research::queue($s, $run, 'content_decision');
            }
            return;
        }
        $draft = $run['draft'];
        $id = $draft['subject'];
        if (isset($run['proposal']) && ($report['verdict'] ?? '') === 'changes'
            && ($report['assessment_id'] ?? '') === $run['assessment_id']
            && ($report['affected_subjects'] ?? null) === self::subjects($run)) {
            Workflow::run($s, 'changes', self::request($s) + ['id'=>$run['proposal'],
                'reason'=>$run['reason']], $actor);
            $run['returned'] = $run['reason'];
            return;
        }
        if (($report['verdict'] ?? '') !== 'approve') {
            return;
        }
        if (($report['assessment_id'] ?? '') !== $run['assessment_id']
            || ($run['reports']['assess']['verdict'] ?? '') !== 'supported') {
            $run['reason'] = 'The decision does not bind the reviewed proposal.';
            return;
        }
        if (($report['affected_subjects'] ?? null) !== self::subjects($run)) {
            if (($report['affected_subjects'] ?? null) === [] && $run['difference']['status'] === 'duplicate') {
                $run['status'] = 'duplicate';
                $run['reason'] = 'The fact already exists. The decision authorized no change to its references.';
            } else {
                $run['reason'] = 'The decision does not identify the intended subject.';
            }
            return;
        }
        if (isset($run['proposal'])) {
            self::publishNew($s, $run, $actor);
            return;
        }
        $row = $s['catalog'][$id];
        if ($run['difference']['status'] === 'duplicate' && $run['difference']['index'] === null) {
            $run['status'] = 'duplicate';
            $run['reason'] = 'The assertion already appears in prose. No structured reference was changed.';
            return;
        }
        $visible = Subject::index(Visitor::project(PageAdmission::catalog($s), 'fr', false))[$id] ?? null;
        if (!$visible || count($visible['facts']) !== count($row['facts'])
            || ClaimComparison::compare($visible, $draft) !== $run['difference']) {
            $run['reason'] = 'Comparison changed. Review the current evidence.';
            return;
        }
        if (($reason = Research::protectedReason($s, $id)) !== null) {
            $run['reason'] = $reason;
            return;
        }
        $next = ResearchAmendment::candidate($row, $draft, $ref, $run['difference'], $run['id']);
        $run['revision'] = $row['revision'];
        if ($next === $row) {
            $run['status'] = 'duplicate';
            return;
        }
        Research::check($next['id'] === $id && $next['revision'] === $row['revision'] + 1
            && $next['slug'] === $row['slug'] && Citations::project($next, false) !== null,
            'Invalid proposed revision.');
        PageLibrary::reserve($s);
        $s['catalogVersions'][$id][] = $row;
        $s['catalog'][$id] = $next;
        PageLibrary::reserve($s);
        $run['revision'] = $next['revision'];
        $run['status'] = 'applied';
        $run['held'] = false;
    }

    private static function request(array $s): array
    {
        $hex = bin2hex(random_bytes(16));
        return ['version'=>$s['version'], 'requestId'=>implode('-', [substr($hex, 0, 8), substr($hex, 8, 4),
            substr($hex, 12, 4), substr($hex, 16, 4), substr($hex, 20)])];
    }

    private static function linkedBnf(array $run): bool
    {
        return ($run['policy']['linked'] ?? false) === true && ($run['policy']['adapter'] ?? '') === 'bnf';
    }

    private static function bnfCandidates(array $s, array $run, array $visible): array
    {
        $candidate = static function (array $row, array $source, bool $available): array {
            $record = ResearchIdentity::bnfRecord($source['url'] ?? '');
            $edition = strtolower($source['edition'] ?? '');
            return [
                'id'=>$row['id'], 'title'=>$row['title'], 'type'=>$row['type'], 'lang'=>$row['lang'],
                'authority'=>$row['authority'] ?? null, 'available'=>$available,
                'records'=>$record === '' ? [] : [$record],
                'editions'=>$record !== '' && preg_match('/\A[0-9a-f]{64}\z/', $edition) ? [$edition] : [],
            ];
        };
        $rows = [];
        $ownDependencies = array_column($run['dependencies'] ?? [], 'id');
        foreach ($s['catalog'] ?? [] as $id => $row) {
            if (($row['admission']['research'] ?? null) === $run['id']
                && in_array($id, $ownDependencies, true)) {
                continue;
            }
            $source = ['url'=>$row['source'] ?? '', 'edition'=>$row['edition'] ?? ''];
            $rows[] = $candidate($row, $row['sources'][0] ?? $source, isset($visible[$id]));
        }
        foreach ($s['queue'] ?? [] as $pid => $proposal) {
            $record = $proposal['record'];
            $id = $record['id'];
            if (($proposal['research'] ?? '') === $run['id']
                || ($s['catalog'][$id]['admission']['proposal'] ?? null) === $pid
                || ($proposal['status'] ?? '') === 'superseded'
                || (($proposal['status'] ?? '') === 'rejected' && !isset($s['protected'][$id])
                    && ($proposal['sourceStatus'] ?? '') !== 'excluded')) {
                continue;
            }
            $case = $s['researchRuns'][$proposal['research'] ?? ''] ?? [];
            $type = $case['draft']['subject_type'] ?? 'Subject';
            if (isset($proposal['authority'])) {
                $type = 'Personne';
            }
            $rows[] = $candidate([
                'id'=>'pending-' . $pid, 'title'=>$record['title'], 'type'=>$type, 'lang'=>'fr',
                'authority'=>$proposal['authority'] ?? null,
            ], ['url'=>$record['source'], 'edition'=>$record['edition']], false);
        }
        return $rows;
    }

    /** A single source edition may support one subject and one separately reviewed contributor. */
    private static function submitNew(array &$s, array &$run, array $record, array $articles, array $actor, ?array $link): void
    {
        $ref = $run['reference'];
        $draft = $run['draft'];
        $mission = $run['mission'] ?? '';
        $child = $link['dependency'] ?? null;
        $related = $child ?? ($articles[$record['relation'] ?? ''] ?? null);
        $linked = ($run['policy']['linked'] ?? false) === true;
        $metadata = $run['passage']['metadata'] ?? [];
        $heritage = ($run['policy']['adapter'] ?? '') === 'heritage';
        $bnf = self::linkedBnf($run);
        Research::check($linked === ($link !== null) && (!$linked ||
            (($bnf || $heritage) && ($link['status'] ?? '') === 'eligible' && ($link['relation'] ?? null) === $record['relation']
            && in_array($link['role'] ?? '', $heritage ? ['instance_of'] : ['written_by','composed_by'], true))),
            'Wrong relation for the selected catalogue.');
        $prior = $run['priorReview'] ?? null;
        Research::check($mission !== '' && (isset($s['missions'][$mission]) === ($prior !== null))
            && ($run['policy']['allow_new'] ?? false) === true && ($bnf || $related)
            && ($run['mode'] === 'fixture' || ($run['policy']['adapter'] ?? '') === 'bnf' || ($linked && $heritage))
            && $draft['uncertainty'] === 'none' && $record['id'] === ''
            && $record['title'] === $draft['subject_title'] && $record['title'] === $ref['title']
            && $record['claim'] === $draft['predicate'] . ': ' . $draft['claim']
            && $record['source'] === $ref['url'] && $record['edition'] === $ref['edition']
            && $record['locator'] === $ref['locator'] && $record['date'] === substr($ref['retrieved'], 0, 10)
            && $record['quote'] === (ResearchEvidence::allows($ref, 'quote')
                ? trim($run['passage']['text']) : 'Aucun extrait reproduit.'), 'Incomplete research binding.');
        $words = static fn($value) => preg_split('/[^\pL\pN]+/u', mb_strtolower(preg_replace(
            '/\p{Mn}+/u', '', \Normalizer::normalize($value, \Normalizer::FORM_KD))), -1, PREG_SPLIT_NO_EMPTY);
        if ($bnf) {
            $identity = ResearchIdentity::bnfLink($run['passage'], $draft, self::bnfCandidates($s, $run, $articles));
            if (isset($identity['reason'])) {
                $run['reason'] = $identity['reason'];
                return;
            }
            $expected = $identity['dependency'];
            Research::check($identity['relation'] === $record['relation'] && $identity['role'] === $link['role']
                && (($expected === null && $child === null)
                    || (is_array($child) && $expected !== null && count($child) === count($expected)
                        && array_replace($expected, $child) === $expected)),
                'The proposed relation does not match the verified BnF identity.');
            $child = $expected;
            $related = $child ?? $articles[$identity['relation']];
        }
        if ($heritage) {
            $event = match ($metadata['protection_type'] ?? '') {
                'classification'=>'Classement au titre des monuments historiques',
                'inscription'=>'Inscription au titre des monuments historiques',
                default=>null,
            };
            Research::check(!$child && $related['title'] === 'Monument'
                && $draft['predicate'] === $event && $draft['claim'] === ($metadata['protection_date'] ?? null),
                'Unverified heritage event or category.');
        } elseif (!$bnf) {
            $names = $words($related['title']);
            $matches = array_filter(explode("\n", $run['passage']['text']),
                static fn($line) => !array_diff($names, $words($line))
                    && ($run['mode'] === 'fixture' || preg_match('/^7[01][012]\[\d+\]: .* — .*\(\d{3}\)/u', $line)));
            Research::check($names && $matches, 'Contributor not identified in a credit.');
        }
        $parent = '';
        if ($prior) {
            $parent = $prior['proposal'];
            $record['id'] = $prior['draft']['subject'];
            $before = $s['queue'][$parent]['record'];
            if ($child) {
                $record['relation'] = $run['dependencies'][0]['id'] ?? '';
            }
            Research::check($before['title'] === $record['title'] && $before['relation'] === $record['relation']
                && $before['description'] !== $record['description']
                && ($prior['submitted']['role'] ?? '') === ($link['role'] ?? 'related_to')
                && ($child['authority'] ?? null) === ($run['dependencies'][0]['draft']['claim'] ?? null),
                'Revise the description without replacing the subject or contributor.');
        }
        if (!$bnf) {
            $pending = [];
            foreach ($s['queue'] ?? [] as $item) {
                if (!$prior || ($item['research'] ?? '') !== $run['id']) {
                    $pending[] = $item['record'];
                }
            }
            foreach (array_merge($s['catalog'] ?? [], $pending) as $existing) {
                if ($words($existing['title']) === $words($record['title'])
                    || ($existing['source'] ?? '') === $record['source']) {
                    $run['reason'] = 'Possible duplicate. Resolve the title or edition before creating a subject.';
                    return;
                }
            }
        }
        $s['missions'][$mission] ??= ['id'=>$mission, 'topic'=>$run['topic'], 'status'=>'open',
            'privateEvidence'=>true, 'research'=>$run['id']];
        if ($child && !$prior) {
            $person = ['title'=>$child['title'], 'description'=>'Personne créditée dans le Catalogue général de la BnF pour « '
                . $record['title'] . ' ».', 'relation'=>'', 'claim'=>'Identifiant d’autorité BnF : ' . $child['authority'],
                'locator'=>$child['locator']] + $record;
            $receipt = Workflow::run($s, 'submit', self::request($s) + ['record'=>$person, 'mission'=>$mission], $actor);
            $pid = $receipt['id'];
            $s['queue'][$pid]['research'] = $run['id'];
            $s['queue'][$pid]['authority'] = $child['authority'];
            $personId = $record['relation'] = $s['queue'][$pid]['record']['id'];
            $run['dependencies'][] = ['id'=>$personId,'title'=>$child['title'],'proposal'=>$pid,'status'=>'pending',
                'description'=>$person['description'], 'draft'=>['subject'=>$personId,'subject_title'=>$person['title'],
                    'subject_type'=>'Personne','predicate'=>'Identifiant d’autorité BnF','claim'=>$child['authority'],
                    'evidence'=>$ref['id'],'locator'=>$person['locator'],'uncertainty'=>'none']];
        }
        $receipt = Workflow::run($s, 'submit', self::request($s)
            + ['record'=>$record, 'mission'=>$mission, 'parent'=>$parent], $actor);
        $pid = $run['proposal'] = $receipt['id'];
        $s['queue'][$pid]['research'] = $run['id'];
        $id = $run['draft']['subject'] = $s['queue'][$pid]['record']['id'];
        $run['submitted'] = ['description'=>$record['description'], 'relation'=>$record['relation'],
            'relatedTitle'=>$related['title'], 'role'=>$link['role'] ?? 'related_to'];
        $run['identity'] = ['id'=>$id, 'status'=>'new', 'reason'=>'New subject distinguished from existing catalogue records.'];
        $run['difference'] = ['status'=>'new', 'reason'=>'Initial publication proposed.'];
        $run['targetRevision'] = 0;
        Research::queue($s, $run, 'bind_source');
    }

    /** All changes, including preview and approval, share the job reply transaction. */
    private static function publishNew(array &$s, array &$run, array $actor): void
    {
        if (self::linkedBnf($run)) {
            $identity = self::currentBnfProposalIdentity($s, $run);
            if (isset($identity['reason'])) {
                $run['reason'] = $identity['reason'];
                return;
            }
        }
        $run['held'] = false;
        foreach ($run['dependencies'] ?? [] as $index => $child) {
            self::release($s, $run, $child['proposal'], $actor);
            $run['dependencies'][$index]['status'] = 'applied';
        }
        $run['revision'] = self::release($s, $run, $run['proposal'], $actor);
        $run['status'] = 'applied';
        PageLibrary::reserve($s);
    }

    private static function currentBnfProposalIdentity(array $s, array $run): array
    {
        $visible = Subject::index(Visitor::project(PageAdmission::catalog($s), 'fr', false));
        $identity = ResearchIdentity::bnfLink($run['passage'], $run['draft'], self::bnfCandidates($s, $run, $visible));
        if (isset($identity['reason'])) {
            return $identity;
        }
        $dependency = $run['dependencies'][0] ?? null;
        $record = $s['queue'][$run['proposal']]['record'];
        $child = $s['queue'][$dependency['proposal'] ?? ''] ?? [];
        $expected = $identity['dependency'];
        $matches = $expected === null
            ? $dependency === null && $record['relation'] === $identity['relation']
            : $dependency !== null && $record['relation'] === $dependency['id']
                && ($child['authority'] ?? null) === $expected['authority']
                && ($child['record']['title'] ?? null) === $expected['title']
                && ($child['record']['locator'] ?? null) === $expected['locator'];
        return $matches && ($run['submitted']['role'] ?? '') === $identity['role'] ? $identity
            : ['reason'=>'The contributor identity changed. Review the current catalogue.'];
    }

    /** Recheck a linked BnF proposal at delegated preview and publication. */
    public static function bnfAdmissionIdentity(array $s, array $proposal): ?array
    {
        $case = $s['researchRuns'][$proposal['research'] ?? ''] ?? [];
        if (!self::linkedBnf($case)) {
            return null;
        }
        if (($case['step'] ?? '') !== 'content_decision' || ($case['status'] ?? '') !== 'deferred'
            || !isset($case['proposal'], $s['queue'][$case['proposal']])) {
            return ['reason'=>'No current linked BnF proposal.'];
        }
        $identity = self::currentBnfProposalIdentity($s, $case);
        if (isset($identity['reason'])) {
            return $identity;
        }
        if ($proposal['id'] === $case['proposal']) {
            return ['type'=>ResearchIdentity::bnfWorkType($case['passage'])];
        }
        return ($case['dependencies'][0]['proposal'] ?? null) === $proposal['id'] && $identity['dependency'] !== null
            ? ['type'=>'person', 'authority'=>ResearchIdentity::bnfAuthority($identity['dependency']['authority'])]
            : ['reason'=>'No current BnF contributor dependency.'];
    }

    /** The identity check has already ruled out shared work records and editions. */
    public static function distinctBnfTitle(array $s, ?array $identity, array $other): bool
    {
        $id = $other['id'];
        if ($identity === null || isset($s['protected'][$id]) || isset($s['researchProtected'][$id])) {
            return false;
        }
        $type = ResearchIdentity::bnfCandidateType($other['type']);
        if ($identity['type'] !== 'person') {
            return $type !== '' && $type !== 'person' && $type !== $identity['type'];
        }
        $authority = ResearchIdentity::bnfAuthority($other['authority'] ?? null);
        return $type === 'person' && $authority !== '' && $authority !== $identity['authority'];
    }

    private static function release(array &$s, array $run, string $pid, array $actor): int
    {
        $ref = $run['reference'];
        $decision = ['id'=>$pid, 'reason'=>$run['reason']];
        PageLibrary::reserve($s);
        Workflow::run($s, 'approve', self::request($s) + $decision, $actor);
        $rights = ['articleAttribution'=>'Universal Knowledge', 'sourceAttribution'=>$ref['publisher'],
            'evidence'=>$ref['basis'], 'read'=>true, 'reference'=>true, 'quote'=>false,
            'export'=>ResearchEvidence::allows($ref, 'export')];
        $preview = PageAdmission::run($s, 'preview', ['version'=>$s['version'], 'lang'=>'fr',
            'id'=>$pid, 'rights'=>$rights], $actor);
        Research::check(isset($preview['previewToken']), 'Human approval required for this publication.');
        $release = PageAdmission::run($s, 'publish', self::request($s) + $decision
            + ['previewToken'=>$preview['previewToken'], 'rightsReviewed'=>true], $actor);
        return $release['revision'];
    }

    /** A human may suppress an added use independently of an original-wide hold. */
    public static function hold(array &$s, array &$run, bool $hold): void
    {
        Research::check($run['status'] === 'applied' && $run['held'] !== $hold,
            'Choose an applied addition with a different hold state.');
        $id = $run['draft']['subject'];
        $found = ($s['catalog'][$id]['admission']['research'] ?? '') === $run['id'];
        foreach ($s['catalog'][$id]['sources'] as &$source) {
            if (($source['researchCase'] ?? '') === $run['id']) {
                $source['researchHeld'] = $hold;
                $found = true;
            }
        }
        unset($source);
        Research::check($found, 'Addition no longer available.');
        $run['held'] = $hold;
        foreach ($run['dependencies'] ?? [] as $child) {
            $s['researchProtected'][$child['id']] = $s['protected'][$child['id']] = true;
        }
        $s['researchProtected'][$id] = true;
        if (isset($s['catalog'][$id]['admission'])) {
            $s['protected'][$id] = true;
        }
    }
}

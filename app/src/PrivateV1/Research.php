<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DomainException;

/** Private research operations inside the same Store transaction as the catalogue. */
final class Research
{
    private const CONTROL = ['researchplan', 'researchdispatch', 'researchstart', 'researchstop', 'researchretry', 'researchrevise', 'reassess',
        'researchhold', 'researchrelease', 'researchpreview', 'researchhistory', 'researchpause', 'researchresume'];
    private const LOCAL = ['researchsetup', 'researchclaim', 'researchauthorize', 'researchreply', 'researchfailure'];
    public const ROLES = ['discover'=>'worker', 'source_decision'=>'validator', 'submit'=>'author',
        'bind_source'=>'validator', 'assess_link'=>'reviewer', 'assess'=>'reviewer', 'content_decision'=>'validator'];

    public static function handles(string $op): bool
    {
        return in_array($op, ['researchreceipt','researchreconcile'], true)
            || in_array($op, self::CONTROL, true) || in_array($op, self::LOCAL, true);
    }

    public static function check(bool $valid, string $message): void
    {
        if (!$valid) {
            throw new DomainException($message);
        }
    }

    public static function text(array $data, string $key, int $limit = 512): string
    {
        $value = $data[$key] ?? null;
        self::check(is_string($value) && strlen($value) <= $limit && trim($value) !== ''
            && !preg_match('/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/', $value), "Invalid research field $key.");
        return trim($value);
    }

    public static function protectedReason(array $s, string $id): ?string
    {
        if (isset($s['protected'][$id]) || isset($s['researchProtected'][$id])) {
            return 'Protected subject requires human review.';
        }
        $admission = $s['catalog'][$id]['admission'] ?? null;
        $delegated = false;
        if ($admission !== null) {
            $proposal = $s['queue'][$admission['proposal'] ?? ''] ?? [];
            $decisions = $admission['decisions'] ?? [];
            if (!Workflow::allowsSupplement($s, $proposal)
                || ($decisions['allow']['role'] ?? null) !== 'validator'
                || ($decisions['assess']['role'] ?? null) !== 'reviewer'
                || ($decisions['approve']['role'] ?? null) !== 'validator') {
                return 'The original admission requires human review.';
            }
        }
        foreach ($s['history'] ?? [] as $event) {
            if (($event['id'] ?? null) !== $id) {
                continue;
            }
            $role = $event['role'] ?? null;
            $op = $event['op'] ?? null;
            if ($admission !== null && $role === 'validator'
                && $op === 'publish' && ($event['proposal'] ?? null) === $admission['proposal']
                && ($event['rightsReviewed'] ?? false) === true) {
                $delegated = true;
            }
            if ($role === 'founder' && in_array($op, ['correct','reconsider','publish'], true)) {
                return 'A human decision controls this subject.';
            }
        }
        return $admission !== null && !$delegated ? 'No delegated publication receipt.' : null;
    }

    public static function view(array $s): array
    {
        $config = $s['researchConfig'] ?? null;
        if ($config) {
            unset($config['policies']);
            if ($config['mode'] === 'live') {
                $config['pilot'] = ['pending'=>self::needsReconciliation($s),
                    'queries'=>self::spent($s, false), 'rechecks'=>self::spent($s, true)];
            }
            foreach ($config['roles'] as &$role) {
                unset($role['instructions'], $role['reports']);
            }
            unset($role);
        }
        $runs = [];
        $catalog = null;
        $references = [];
        $queue = [];
        foreach ($s['jobs'] ?? [] as $job) {
            if ($job['status'] === 'queued') {
                $queue[$job['id']] = count($queue) + 1;
            }
        }
        foreach (array_reverse($s['researchRuns'] ?? []) as $run) {
            $row = array_intersect_key($run, array_flip(['id','topic','status','domain','mode','configRevision',
                'step','reason','draft','previous','reference','reports','comparison','revision','held','impact',
                'identity','difference','created','deadline','assessment_id','decisions','pauseRequested','targetRevision',
                'proposal','diagnostics','mission','submitted','dependencies','schedule']));
            if ($run['status'] === 'applied') {
                $catalog ??= PageAdmission::catalog($s);
                $id = $run['draft']['subject'];
                if (!isset($references[$id])) {
                    $article = $catalog[$id] ?? [];
                    $visible = !empty($article['published']) && !empty($article['allowed'])
                        ? Citations::project($article, false) : null;
                    $references[$id] = array_fill_keys(array_column($visible['sources'] ?? [], 'id'), true);
                }
                $row['activeReference'] = false;
                foreach ($catalog[$id]['sources'] ?? [] as $source) {
                    if (($source['researchCase'] ?? $source['publicationCase'] ?? '') === $run['id']
                        && isset($references[$id][$source['id']])) {
                        $row['activeReference'] = true;
                        break;
                    }
                }
            }
            if (isset($row['reference'])) {
                $row['reference'] = array_intersect_key($row['reference'],
                    array_flip(['id','url','title','edition','locator','expires','uses','publisher']));
            }
            if (isset($queue[$run['job']])) {
                $row['queueOrder'] = $queue[$run['job']];
            }
            $row['protected'] = isset($run['draft']['subject'])
                && self::protectedReason($s, $run['draft']['subject']) !== null;
            foreach ($run['settings']['roles'] as $name=>$settings) {
                $row['guideRevisions'][$name] = $settings['guide_revision'] ?? null;
            }
            if (isset($run['returned'])) {
                $row['returned'] = $run['returned'];
                $row['canRevise'] = self::canRevise($s, $run);
            }
            $runs[] = $row;
        }
        return ['config'=>$config, 'runs'=>$runs, 'events'=>$s['researchLog'] ?? [],
            'plans'=>ResearchPlan::view($s, time()), 'planHistory'=>$s['planHistory'] ?? []];
    }

    public static function call(array &$s, string $op, array $input, array $actor): array
    {
        $s += ['version'=>0, 'receipts'=>[], 'history'=>[], 'researchRuns'=>[], 'jobs'=>[]];
        if (in_array($op, self::LOCAL, true)) {
            self::check(PHP_SAPI === 'cli', 'Worker operations are local only.');
            return ResearchWork::call($s, $op, $input, $actor);
        }
        self::check($actor['role'] === 'founder', 'Founder access required.');
        if ($op === 'researchreconcile') {
            self::check(PHP_SAPI === 'cli', 'Reconcile from the local founder console.');
        }
        if ($op === 'researchreceipt') {
            self::check(PHP_SAPI === 'cli' && ($s['researchConfig']['mode'] ?? '') === 'fixture',
                'Receipt lookup requires the local fixture console.');
            $intent = $input['intent'] ?? null;
            self::check(is_array($intent) && !array_diff(array_keys($intent), ['topic','domain','configRevision']),
                'Expected a research start request.');
            $key = $actor['id'] . '/' . strtolower(self::text($input, 'requestId', 36));
            $stored = $s['receipts'][$key] ?? null;
            ksort($intent);
            self::check(!$stored || hash_equals($stored[0], hash('sha256', serialize(['researchstart', $intent]))),
                'The receipt belongs to a different request.');
            return ['receipt'=>$stored[1] ?? null];
        }
        if ($op === 'researchhistory') {
            try {
                return ['version'=>$s['version'], 'events'=>ResearchAudit::query($s, $input)];
            } catch (\InvalidArgumentException $error) {
                throw new DomainException($error->getMessage());
            }
        }
        if ($op === 'researchpreview') {
            $config = self::view($s)['config'];
            return ['version'=>$s['version'], 'config'=>$config, 'pending'=>self::pending($s),
                'impact'=>isset($input['url']) ? ResearchImpact::preview($s, self::text($input, 'url', 2048)) : null];
        }
        $request = strtolower(self::text($input, 'requestId', 36));
        self::check((bool)preg_match('/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/D', $request),
            'Invalid request identifier.');
        $key = $actor['id'] . '/' . $request;
        $intent = $input;
        unset($intent['version'], $intent['requestId']);
        ksort($intent);
        $digest = hash('sha256', serialize([$op, $intent]));
        if (isset($s['receipts'][$key])) {
            [$original, $response] = $s['receipts'][$key];
            self::check(hash_equals($original, $digest), 'Request identifier already used.');
            return $response;
        }
        self::check(($input['version'] ?? null) === $s['version'], 'Stale research request. Reload first.');
        if ($op === 'researchreconcile') {
            self::check(self::needsReconciliation($s) && ($s['researchConfig']['mode'] ?? null) === 'live'
                && !array_diff(array_keys($intent), ['queries','rechecks','reason']), 'No matching recovery.');
            $reason = self::text($intent, 'reason');
            $offsets = [];
            foreach (['queries'=>4, 'rechecks'=>1] as $field=>$limit) {
                $total = $intent[$field] ?? null;
                $recheck = $field === 'rechecks';
                self::check(is_int($total) && $total >= self::spent($s, $recheck) && $total <= $limit,
                    'Invalid cumulative pilot count.');
                $offsets[$field] = $total - self::recorded($s, $recheck);
            }
            $s['pilotOffsets'] = $offsets;
            $s['pilotConfirmed'] = true;
            $s['history'][] = ['op'=>$op, 'id'=>'pilot', 'role'=>'founder', 'actor'=>$actor['id'],
                'at'=>gmdate(DATE_ATOM), 'version'=>++$s['version'], 'status'=>'reconciled',
                'reason'=>$reason, 'queries'=>$intent['queries'], 'rechecks'=>$intent['rechecks']];
            $response = ['id'=>'pilot', 'status'=>'reconciled', 'version'=>$s['version']];
            $s['receipts'][$key] = [$digest, $response];
            return $response;
        }
        if ($op === 'researchplan') {
            $response = ResearchPlan::save($s, $intent, $actor, time());
            $s['receipts'][$key] = [$digest, $response];
            return $response;
        }
        $fields = match ($op) {
            'researchdispatch'=>['id','revision','slot','configRevision'],
            'researchstart'=>['topic','domain','configRevision'],
            'reassess'=>['id','reason','configRevision'],
            default=>['id','reason'],
        };
        self::check(!array_diff(array_keys($intent), $fields), 'Unexpected research field.');
        if ($op === 'researchdispatch') {
            $now = time();
            $plan = ResearchPlan::reserve($s, $intent, $now);
            $id = self::start($s, $plan, false);
            $s['researchRuns'][$id]['schedule'] = $intent;
            $s['researchRuns'][$id]['reason'] = 'Scheduled by ' . $plan['id'] . ' at ' . gmdate(DATE_ATOM, $plan['due']);
        } elseif ($op === 'researchstart' || $op === 'reassess') {
            $id = self::start($s, $input, $op === 'reassess');
        } else {
            $id = self::text($input, 'id');
            self::check(isset($s['researchRuns'][$id]), 'Unknown research case.');
            $run = &$s['researchRuns'][$id];
            $reason = self::text($input, 'reason');
            if ($op === 'researchstop') {
                ResearchQueue::stop($s, $run['job'], $reason, time());
                $run['status'] = 'cancelled';
                unset($run['pauseRequested']);
            } elseif ($op === 'researchpause') {
                self::check(in_array($run['status'], ['queued','running'], true) && empty($run['pauseRequested']),
                    'Select active work to pause.');
                if ($run['status'] === 'queued') {
                    $run['status'] = $s['jobs'][$run['job']]['status'] = 'paused';
                } else {
                    $run['pauseRequested'] = true;
                }
            } elseif ($op === 'researchresume') {
                self::check($run['status'] === 'paused' && $run['deadline'] > time()
                    && ($s['jobs'][$run['job']]['status'] ?? null) === 'paused'
                    && self::pending($s) < min($run['settings']['run']['max_topics'],
                        $s['researchConfig']['run']['max_topics'] ?? 0),
                    'Resume requires a paused case, the original time window and available capacity.');
                $run['status'] = $s['jobs'][$run['job']]['status'] = 'queued';
            } elseif ($op === 'researchrevise') {
                self::check(self::canRevise($s, $run), 'No authorized revision for this proposal.');
                $run['priorReview'] = ['proposal'=>$run['proposal'], 'draft'=>$run['draft'],
                    'submitted'=>$run['submitted'], 'reports'=>$run['reports'], 'assessment_id'=>$run['assessment_id']];
                unset($run['proposal'], $run['assessment_id'], $run['targetRevision'],
                    $run['reports']['assess'], $run['reports']['content_decision']);
                self::queue($s, $run, 'submit');
            } elseif ($op === 'researchretry') {
                self::check($run['deadline'] > time() && $run['status'] === 'blocked'
                    && self::pending($s) < $run['settings']['run']['max_topics'],
                    'Retry requires a blocked case in a current window and capacity.');
                ResearchQueue::retry($s, $run['job'], time());
                $run['status'] = $s['jobs'][$run['job']]['status'] =
                    !empty($run['pauseRequested']) ? 'paused' : 'queued';
                unset($run['pauseRequested']);
            } else {
                ResearchWork::hold($s, $run, $op === 'researchhold');
            }
            $run['reason'] = $reason;
            unset($run);
        }
        $s['researchRuns'][$id]['decisions'][] = ['at'=>gmdate(DATE_ATOM),'actor'=>$actor['id'],
            'op'=>$op,'reason'=>$s['researchRuns'][$id]['reason'],'version'=>$s['version'] + 1];
        $run = $s['researchRuns'][$id];
        self::log($s, $run, $op, $actor, ['reason'=>$run['reason']]);
        $response = ['id'=>$id, 'version'=>$s['version'], 'status'=>$run['status']];
        $s['receipts'][$key] = [$digest, $response];
        return $response;
    }

    private static function canRevise(array $s, array $run): bool
    {
        return $run['status'] === 'deferred' && isset($run['returned']) && !isset($run['priorReview'])
            && ($run['mode'] === 'fixture' || (!self::needsReconciliation($s)
                && ($run['policy']['allow_one_revision'] ?? false) === true))
            && ($s['researchConfig']['revision'] ?? null) === $run['configRevision']
            && $run['deadline'] > time() && self::pending($s) < $run['settings']['run']['max_topics']
            && ($s['queue'][$run['proposal']]['status'] ?? '') === 'changes'
            && ResearchWork::permitted($s, $run, true);
    }

    private static function pending(array $s): int
    {
        return count(array_filter($s['researchRuns'], static fn($run) =>
            in_array($run['status'], ['queued','running'], true)));
    }

    public static function needsReconciliation(array $s): bool
    {
        return isset($s['researchRestoreThrough']) && empty($s['pilotConfirmed']);
    }

    private static function recorded(array $s, bool $recheck): int
    {
        return count(array_filter($s['researchRuns'] ?? [], static fn($run) =>
            $run['mode'] === 'live' && isset($run['previous']) === $recheck));
    }

    public static function spent(array $s, bool $recheck): int
    {
        // Confirmed plan debits are a lower bound on the same missing queries.
        $missing = $recheck ? ($s['pilotOffsets']['rechecks'] ?? 0)
            : max($s['pilotOffsets']['queries'] ?? 0, $s['missingPlanQueries'] ?? 0);
        return self::recorded($s, $recheck) + $missing;
    }

    private static function start(array &$s, array $input, bool $recheck): string
    {
        $settings = $s['researchConfig'] ?? null;
        self::check($settings && $settings['revision'] === ($input['configRevision'] ?? null),
            'Review the current worker settings before starting.');
        self::check(self::pending($s) < $settings['run']['max_topics'], 'No free topic slot.');
        $id = 'Q' . ($s['version'] + 1);
        $now = time();
        if ($settings['mode'] === 'live') {
            self::check(!self::needsReconciliation($s), 'Reconcile pilot usage before starting.');
            $spent = self::spent($s, $recheck);
            self::check($spent < ($recheck ? 1 : 4), 'The private pilot budget is exhausted.');
        }
        if ($recheck) {
            $prior = $s['researchRuns'][self::text($input, 'id')] ?? throw new DomainException('Unknown prior case.');
            self::check($prior['mode'] === $settings['mode'], 'Cannot mix live and simulated assessments.');
            $data = ResearchRecheck::prepare($s, $prior, $settings, self::text($input, 'reason'));
            $data['topic'] = $prior['topic'];
            $data['domain'] = $prior['domain'];
            $data['passage'] = $prior['passage'];
            $data['policy'] = $prior['policy'];
            $data['targetRevision'] = $s['catalog'][$data['draft']['subject']]['revision'];
            $data['revision'] = $data['targetRevision'];
            self::check(hash_equals($data['reference']['digest'], hash('sha256', $data['passage']['text']))
                && ResearchWork::permitted($s, $data), 'The current edition or policy no longer permits reassessment.');
        } else {
            $domain = self::text($input, 'domain');
            self::check(in_array($domain, ['tower','music'], true), 'Unsupported domain.');
            self::check(mb_strlen(self::text($input, 'topic')) <= 256, 'Topic too long.');
            $data = ['topic'=>self::text($input, 'topic'), 'domain'=>$domain, 'reason'=>'Topic commissioned.'];
            if (!empty($settings['allowNewSubjects'])) {
                $data['mission'] = 'research-' . $id;
            }
        }
        foreach ($s['researchRuns'] as $other) {
            self::check(!in_array($other['status'], ['queued','running','blocked','paused'], true)
                || $other['topic'] !== $data['topic'] || ($other['previous'] ?? null) !== ($data['previous'] ?? null),
                'This topic already has an outstanding case.');
        }
        $s['researchRuns'][$id] = ['id'=>$id, 'created'=>$now,
            'deadline'=>$now + $settings['run']['dispatch_seconds'], 'settings'=>$settings,
            'configRevision'=>$settings['revision'], 'mode'=>$settings['mode'], 'reports'=>[]] + $data;
        self::queue($s, $s['researchRuns'][$id], $recheck ? 'assess' : 'discover');
        return $id;
    }

    public static function queue(array &$s, array &$run, string $step): void
    {
        $run['status'] = 'queued';
        $run['step'] = $step;
        $run['job'] = $run['id'] . (isset($run['priorReview']) ? '-revision-' : '-') . $step;
        ResearchQueue::enqueue($s, $run['job'], ['run'=>$run['id'], 'step'=>$step], time());
        if (!empty($run['pauseRequested'])) {
            $run['status'] = $s['jobs'][$run['job']]['status'] = 'paused';
        }
    }

    public static function log(array &$s, array $run, string $event, array $actor, array $details): void
    {
        ResearchAudit::record($s, $run, $event, $actor, $details + ['step'=>$run['step'], 'job'=>$run['job']]);
        ++$s['version'];
    }
}

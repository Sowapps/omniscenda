<?php

declare(strict_types=1);

namespace App\PrivateV1;

/** The plan, occurrence, queue entry and request receipt share the Store lock. */
final class ResearchPlan
{
    private const FIELDS = [
        'id','revision','topic','domain','start','expires','interval','priority','limit',
        'status','skip','timezone','configRevision','reason',
    ];

    public static function save(array &$s, array $input, array $actor, int $now): array
    {
        $confirming = array_key_exists('confirmedUsed', $input);
        $confirmed = $input['confirmedUsed'] ?? null;
        unset($input['confirmedUsed']);
        Research::check(!array_diff(array_keys($input), self::FIELDS)
            && !array_diff(self::FIELDS, array_keys($input)), 'Invalid plan fields.');
        $id = $input['id'];
        Research::check(is_string($id) && preg_match('/\A[a-z][a-z0-9-]{0,47}\z/', $id) === 1,
            'Invalid plan identifier.');
        $previous = $s['researchPlans'][$id] ?? null;
        Research::check(($previous['revision'] ?? 0) === $input['revision'], 'Stale plan revision.');
        Research::check(($previous['status'] ?? '') !== 'stopped', 'This plan was permanently stopped.');
        $input['topic'] = Research::text($input, 'topic');
        $reason = Research::text($input, 'reason');
        unset($input['reason']);
        Research::check(mb_strlen($input['topic']) <= 256 && in_array($input['domain'], ['tower','music'], true)
            && in_array($input['status'], ['active','paused','stopped'], true), 'Invalid topic or plan status.');
        Research::check(is_string($input['timezone'])
            && in_array($input['timezone'], \DateTimeZone::listIdentifiers(), true), 'Invalid plan time zone.');
        foreach (['start','expires','interval','priority','limit'] as $name) {
            Research::check(is_int($input[$name]), 'Expected integer plan field ' . $name . '.');
        }
        $period = $input['interval'];
        Research::check($input['start'] >= 0 && $input['expires'] > $input['start']
            && $input['expires'] <= 253402300799 && ($period === 0 || ($period >= 60 && $period <= 31536000))
            && $input['priority'] >= -100 && $input['priority'] <= 100
            && $input['limit'] >= max(1, $previous['used'] ?? 0) && $input['limit'] <= 100,
            'Invalid plan window, interval, priority or limit.');
        Research::check(is_array($input['skip']) && array_is_list($input['skip']), 'Expected a list of skipped slots.');
        foreach ($input['skip'] as $slot) {
            Research::check(is_int($slot) && $slot >= $input['start'] && $slot < $input['expires']
                && ($period ? ($slot - $input['start']) % $period === 0 : $slot === $input['start']),
                'Skipped time is not a plan slot.');
        }
        $config = $s['researchConfig'] ?? null;
        $current = $config && $input['configRevision'] === $config['revision'];
        $suspending = $previous && $input['status'] !== 'active'
            && $input['configRevision'] === $previous['configRevision'];
        Research::check($current || $suspending, 'Review the current worker settings before saving.');
        Research::check($input['status'] !== 'active' || $input['expires'] > $now, 'The schedule has expired.');
        $used = $previous['used'] ?? 0;
        $resuming = $input['status'] === 'active' && isset($s['researchReconcile'][$id]);
        if ($resuming) {
            Research::check(is_int($confirmed) && $confirmed >= $used && $confirmed <= $input['limit'],
                'Confirm the total submissions since plan creation before resuming.');
            if ($previous['mode'] === 'live') {
                $s['missingPlanQueries'] = ($s['missingPlanQueries'] ?? 0) + ($confirmed - $used);
            }
            $used = $confirmed;
            unset($s['researchReconcile'][$id]);
        } else {
            Research::check(!$confirming, 'Unexpected submission reconciliation.');
        }
        ++$input['revision'];
        $plan = $input + ['used'=>$used, 'last'=>$previous['last'] ?? null,
            'mode'=>$current ? $config['mode'] : $previous['mode']];
        $s['researchPlans'][$id] = $plan;
        $s['planHistory'][] = ['at'=>$now, 'actor'=>$actor['id'], 'plan'=>$plan, 'reason'=>$reason];
        return ['id'=>$id, 'status'=>$plan['status'], 'version'=>++$s['version']];
    }

    /** Fixed elapsed intervals, absolute UTC slots. Missed intervals never generate a backlog. */
    public static function view(array $s, int $now): array
    {
        $plans = array_values($s['researchPlans'] ?? []);
        if (!$plans) {
            return [];
        }
        usort($plans, static fn(array $a, array $b): int =>
            $b['priority'] <=> $a['priority'] ?: $a['id'] <=> $b['id']);
        $config = $s['researchConfig'] ?? null;
        $outstanding = [];
        $pending = 0;
        $spent = Research::spent($s, false);
        foreach ($s['researchRuns'] ?? [] as $run) {
            if (in_array($run['status'], ['queued','running','blocked','paused'], true) && !isset($run['previous'])) {
                $outstanding[$run['topic']] = true;
            }
            $pending += (int)in_array($run['status'], ['queued','running'], true);
        }
        $selected = false;
        foreach ($plans as &$plan) {
            $start = $plan['start'];
            $period = $plan['interval'];
            $slot = $period ? $start + intdiv(max(0, $now - $start), $period) * $period : $start;
            $cutoff = $s['researchRestoreThrough'] ?? -1;
            $last = max($plan['last'] ?? -1, $cutoff);
            $skipped = array_fill_keys($plan['skip'], true);
            $next = $now < $start ? $start : ($period ? $slot + $period : null);
            if ($period && $next <= $last) {
                $next += (intdiv($last - $next, $period) + 1) * $period;
            }
            while ($next !== null && isset($skipped[$next])) {
                $next = $period ? $next + $period : null;
            }
            $plan['next'] = $plan['status'] === 'active' && $plan['used'] < $plan['limit']
                && $next !== null && $next > $last && $next < $plan['expires'] ? $next : null;
            $plan['blocked'] = match (true) {
                $plan['status'] === 'paused' && isset($s['researchReconcile'][$plan['id']]) => 'reconcile',
                $plan['status'] !== 'active' => $plan['status'],
                $now >= $plan['expires'] => 'expired',
                $plan['used'] >= $plan['limit'] => 'limit',
                !$config || $config['revision'] !== $plan['configRevision']
                    || $config['mode'] !== $plan['mode'] => 'configuration',
                $slot <= $cutoff => 'restored',
                $slot > $now || $slot <= $last || isset($skipped[$slot]) => 'waiting',
                $config['mode'] === 'live' && $spent >= 4 => 'budget',
                $config['mode'] === 'live' && Research::needsReconciliation($s) => 'pilot_reconcile',
                $pending >= $config['run']['max_topics'] => 'capacity',
                isset($outstanding[$plan['topic']]) => 'outstanding',
                $selected => 'priority',
                default => null,
            };
            $plan['due'] = $plan['blocked'] === null ? $slot : null;
            $selected = $selected || $plan['due'] !== null;
        }
        return $plans;
    }

    public static function reserve(array &$s, array $intent, int $now): array
    {
        Research::check(!array_diff(array_keys($intent), ['id','revision','slot','configRevision']),
            'Unexpected dispatch field.');
        foreach (self::view($s, $now) as $plan) {
            if ($plan['due'] !== null && $plan['id'] === ($intent['id'] ?? null)
                && $plan['due'] === ($intent['slot'] ?? null) && $plan['revision'] === ($intent['revision'] ?? null)
                && $plan['configRevision'] === ($intent['configRevision'] ?? null)) {
                $s['researchPlans'][$plan['id']]['last'] = $plan['due'];
                ++$s['researchPlans'][$plan['id']]['used'];
                return $plan;
            }
        }
        throw new \DomainException('No matching eligible slot. Refresh the schedule.');
    }

    public static function restore(array &$s): void
    {
        // A snapshot cannot attest to submissions between backup and recovery.
        // Keep the boundary across edits, including plans recreated after restore.
        $s['researchRestoreThrough'] = max(time(), $s['researchRestoreThrough'] ?? 0);
        unset($s['pilotConfirmed']);
        // Earlier backups can retain a confirmed plan count without the corresponding
        // inquiry rows. Count only the deficit per plan, never the entire plan twice.
        $recorded = [];
        foreach ($s['researchRuns'] ?? [] as $run) {
            $id = $run['schedule']['id'] ?? null;
            if ($id !== null && $run['mode'] === 'live' && !isset($run['previous'])) {
                $recorded[$id] = ($recorded[$id] ?? 0) + 1;
            }
        }
        $missing = 0;
        foreach ($s['researchPlans'] ?? [] as $id=>$plan) {
            if ($plan['mode'] === 'live') {
                $missing += max(0, $plan['used'] - ($recorded[$id] ?? 0));
            }
            if ($plan['status'] !== 'stopped') {
                $s['researchReconcile'][$id] = true;
                $plan['status'] = 'paused';
                ++$plan['revision'];
                $s['researchPlans'][$id] = $plan;
                $s['planHistory'][] = ['at'=>time(), 'actor'=>'local-operator', 'plan'=>$plan,
                    'reason'=>'Restore. Reconcile later decisions and quota before resuming.'];
                ++$s['version'];
            }
        }
        if ($missing > 0) {
            $s['missingPlanQueries'] = max($missing, $s['missingPlanQueries'] ?? 0);
        }
    }
}

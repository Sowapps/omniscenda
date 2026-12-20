<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DomainException;
use Normalizer;

final class Workflow
{
    private const ROLES = ['founder', 'author', 'reviewer', 'validator'];
    private const DECISIONS = ['allow', 'exclude', 'approve', 'changes', 'reject', 'withdraw'];
    private const VERDICTS = ['supported', 'contradicted', 'ambiguous', 'insufficient'];
    private const MISSIONS = ['project', 'pause', 'resume', 'finish', 'protect'];
    private const FIELDS = ['id', 'title', 'description', 'claim', 'date', 'source', 'edition', 'locator', 'quote', 'relation'];

    public static function run(array &$s, string $op, array $input, array $actor): array
    {
        $id = self::field($actor, 'id');
        $role = self::field($actor, 'role');
        self::check(in_array($role, self::ROLES, true), 'Action outside grant.');
        $next = $s + [
            'version' => 0, 'queue' => [], 'history' => [], 'receipts' => [], 'heads' => [],
            'restricted' => [], 'protected' => [], 'sourceOwners' => [], 'generation' => [],
            'missions' => [],
        ];
        if ($op === 'list' || $op === 'export') {
            return self::read($next, $op, $input, ['id' => $id, 'role' => $role]);
        }

        $missionAction = in_array($op, self::MISSIONS, true);
        $permitted = match ($op) {
            'submit' => ['author'],
            'assess' => ['reviewer', 'founder'],
            default => match (true) {
                $missionAction => ['founder'],
                in_array($op, self::DECISIONS, true) => ['validator', 'founder'],
                default => [],
            },
        };
        self::check(in_array($role, $permitted, true), 'Action outside grant.');
        $fields = match ($op) {
            'submit' => ['record', 'parent', 'mission'],
            'project' => ['topic', 'privateEvidence'],
            'assess' => ['id', 'reason', 'verdict'],
            default => ['id', 'reason'],
        };
        self::check(!array_diff(array_keys($input), ['version', 'requestId', ...$fields]), 'Unexpected field.');
        $verdict = $input['verdict'] ?? null;
        self::check($op !== 'assess' || in_array($verdict, self::VERDICTS, true), 'Invalid or missing verdict.');
        $request = self::field($input, 'requestId');
        self::check(preg_match('/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/iD', $request) === 1,
            'Invalid request identifier.');
        self::check(is_int($input['version'] ?? null) && $input['version'] >= 0, 'Invalid version.');
        $receipt = $id . '/' . strtolower($request);
        $intent = $input;
        unset($intent['version']);
        $intent['requestId'] = strtolower($request);
        $digest = hash('sha256', serialize([$op, self::ordered($intent)]));
        if (isset($next['receipts'][$receipt])) {
            [$original, $response] = $next['receipts'][$receipt];
            self::check(hash_equals($original, $digest), 'Request identifier already used.');
            return $response;
        }
        self::check($input['version'] === $next['version'], 'Stale version. Reload and review the current state.');

        $reason = in_array($op, ['submit', 'project'], true) ? '' : self::field($input, 'reason');
        $details = [];
        if ($missionAction) {
            $subject = self::mission($next, $op, $input);
            $status = $next['missions'][$subject]['status'];
        } else {
            if ($op === 'submit') {
                $subject = self::submit($next, $input, $id);
                $next['queue'][$subject]['authorController'] = $actor['controller'] ?? $id;
            } else {
                $subject = self::field($input, 'id');
                self::check(isset($next['queue'][$subject]), 'Unknown proposal.');
                $controller = $actor['controller'] ?? $id;
                $prior = $next['queue'][$subject];
                if ($role !== 'founder' && ($controller === ($prior['authorController'] ?? $prior['author'])
                    || ($op === 'assess' && $controller === ($prior['sourceController'] ?? null))
                    || ($op === 'approve' && $controller === ($prior['assessmentController'] ?? $prior['assessor'])))) {
                    throw new DomainException('Independent controller required.', 403);
                }
                $details = self::decide($next, $subject, $op, $reason, $id, $role, $verdict);
                if ($op === 'allow' || $op === 'assess') {
                    $next['queue'][$subject][$op === 'allow' ? 'sourceController' : 'assessmentController'] = $controller;
                }
            }
            $proposal = $next['queue'][$subject];
            $status = $proposal['status'];
            $details['evidenceHash'] = $proposal['evidenceHash'] ?? self::evidence($proposal['record']);
        }
        $version = ++$next['version'];
        $next['history'][] = [
            'version' => $version, 'actor' => $id, 'role' => $role, 'op' => $op, 'id' => $subject,
            'reason' => $reason, 'status' => $status, 'at' => gmdate(DATE_ATOM),
        ] + array_intersect_key($actor, ['controller'=>true]) + $details;
        $response = ['id' => $subject, 'version' => $version, 'status' => $status];
        $next['receipts'][$receipt] = [$digest, $response];
        $s = $next;
        return $response;
    }

    private static function read(array $s, string $op, array $input, array $actor): array
    {
        $fields = $op === 'list' ? [] : ['id'];
        self::check(!array_diff(array_keys($input), $fields), 'Unexpected field.');
        $records = [];
        foreach ($s['heads'] as $key => $head) {
            $proposal = $s['queue'][$head];
            $record = $proposal['record'];
            // Evidence for a protected acquisition belongs only in the review queue.
            // Even an approved claim must pass a separate publication decision.
            if (($s['missions'][$proposal['mission'] ?? '']['privateEvidence'] ?? false) === true) {
                continue;
            }
            if (!isset($s['restricted'][self::source($record)])) {
                $records[$key] = $record;
            }
        }
        if ($op === 'export') {
            return $records[self::field($input, 'id')] ?? throw new DomainException('Record unavailable.');
        }

        $queue = [];
        foreach ($s['queue'] as $proposal) {
            $proposal['mission'] ??= '';
            $proposal['evidenceHash'] ??= self::evidence($proposal['record']);
            if ($proposal['sourceStatus'] === 'excluded'
                || isset($s['restricted'][self::source($proposal['record'])])) {
                $proposal['record']['quote'] = '';
            }
            $queue[] = array_intersect_key($proposal, array_flip([
                'id', 'author', 'record', 'status', 'sourceStatus', 'assessor', 'reason',
                'mission', 'decidedBy', 'evidenceHash', 'assessment',
            ]));
        }
        return [
            'actor' => $actor, 'version' => $s['version'], 'records' => array_values($records),
            'queue' => $queue, 'history' => $s['history'], 'missions' => array_values($s['missions']),
        ];
    }

    private static function mission(array &$s, string $op, array $input): string
    {
        if ($op === 'project') {
            $id = 'M' . ($s['version'] + 1);
            $s['missions'][$id] = ['id' => $id, 'topic' => self::field($input, 'topic'), 'status' => 'open'];
            if (array_key_exists('privateEvidence', $input)) {
                self::check(is_bool($input['privateEvidence']), 'Invalid evidence scope.');
                $s['missions'][$id]['privateEvidence'] = $input['privateEvidence'];
            }
            return $id;
        }

        $id = self::field($input, 'id');
        $current = $s['missions'][$id]['status'] ?? throw new DomainException('Unknown mission.');
        if ($op === 'protect') {
            $s['missions'][$id]['privateEvidence'] = true;
            return $id;
        }
        [$allowed, $status] = match ($op) {
            'pause' => [['open'], 'paused'],
            'resume' => [['paused', 'done'], 'open'],
            'finish' => [['open', 'paused'], 'done'],
        };
        self::check(in_array($current, $allowed, true), 'Mission transition unavailable.');
        $s['missions'][$id]['status'] = $status;
        return $id;
    }

    private static function submit(array &$s, array $input, string $author): string
    {
        $mission = self::field($input, 'mission');
        self::check(($s['missions'][$mission]['status'] ?? null) === 'open', 'Mission is not open.');
        $raw = $input['record'] ?? null;
        self::check(is_array($raw) && !array_diff(array_keys($raw), self::FIELDS), 'Invalid record fields.');
        $record = [];
        foreach (self::FIELDS as $field) {
            $record[$field] = self::field($raw, $field, in_array($field, ['id', 'relation'], true));
        }
        self::check(preg_match('/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/D', $record['date']) === 1
            && checkdate((int) substr($record['date'], 5, 2), (int) substr($record['date'], 8, 2),
                (int) substr($record['date'], 0, 4)), 'Invalid date.');

        $key = $record['id'];
        $parent = self::field($input + ['parent' => ''], 'parent', true);
        if ($parent !== '') {
            $old = $s['queue'][$parent] ?? throw new DomainException('Unknown parent.');
            self::check($old['author'] === $author && in_array($old['status'], ['changes', 'rejected'], true)
                && $old['record']['id'] === $key && !isset($old['successor'])
                && $old['base'] === ($s['generation'][$key] ?? 0), 'Invalid resubmission.');
            self::sameMission($old, $mission);
        } elseif ($key !== '') {
            self::check(isset($s['generation'][$key]), 'Unknown record.');
            foreach ($s['queue'] as $old) {
                if ($old['record']['id'] === $key) {
                    self::sameMission($old, $mission);
                }
            }
        } else {
            $key = $record['id'] = 'R' . ($s['version'] + 1);
        }
        self::check($record['relation'] === '' || ($record['relation'] !== $key
            && self::relationAvailable($s, $mission, $record['relation'])), 'Choose another current record.');
        self::check(!isset($s['restricted'][self::source($record)]), 'Source edition excluded.');

        $base = $s['generation'][$key] ?? 0;
        $record['revision'] = $base + 1;
        $pid = 'P' . ($s['version'] + 1);
        if ($parent !== '') {
            $s['queue'][$parent]['successor'] = $pid;
        }
        $s['queue'][$pid] = [
            'id' => $pid, 'author' => $author, 'record' => $record, 'status' => 'pending',
            'sourceStatus' => 'pending', 'assessor' => '', 'reason' => '', 'base' => $base,
            'parent' => $parent, 'mission' => $mission, 'evidenceHash' => self::evidence($record),
        ];
        return $pid;
    }

    private static function relationAvailable(array $s, string $mission, string $target): bool
    {
        if (!isset($s['missions'][$mission]['research'])) {
            return isset($s['heads'][$target]);
        }
        $run = $s['researchRuns'][$s['missions'][$mission]['research']] ?? [];
        foreach ($run['dependencies'] ?? [] as $child) {
            $peer = $s['queue'][$child['proposal']] ?? [];
            if ($child['id'] === $target && ($peer['mission'] ?? '') === $mission
                && ($peer['research'] ?? '') === $run['id'] && $peer['status'] === 'pending'
                && $peer['record']['id'] === $target && $run['step'] === 'submit') {
                return true;
            }
        }
        return isset(Subject::index(Visitor::project(PageAdmission::catalog($s), 'fr', false))[$target]);
    }

    private static function decide(
        array &$s, string $pid, string $op, string $reason, string $who, string $role, ?string $verdict
    ): array {
        $proposal = $s['queue'][$pid];
        $record = $proposal['record'];
        $key = $record['id'];
        $source = self::source($record);
        $human = $role === 'founder';
        // A release or reinstatement can be human even when the underlying approval was delegated.
        if (!$human && in_array($op, ['exclude', 'withdraw', 'approve'], true)) {
            foreach ($s['history'] as $event) {
                if (($event['role'] ?? '') === 'founder'
                    && in_array($event['op'], ['publish', 'reconsider'], true)
                    && isset($s['catalog'][$event['id']]['admission'])) {
                    $s['protected'][$event['id']] = true;
                }
            }
        }
        $pending = $proposal['status'] === 'pending';
        $current = ($s['heads'][$key] ?? null) === $pid;
        self::check($who !== $proposal['author'], 'Independent review required.');
        $evidence = self::evidence($record);
        self::check(hash_equals($proposal['evidenceHash'] ?? $evidence, $evidence), 'Proposal evidence has changed.');
        $proposal['evidenceHash'] = $evidence;

        if ($op === 'exclude') {
            return self::exclude($s, $source, $reason, $human);
        }
        if ($op === 'allow' && $human && isset($s['restricted'][$source])) {
            unset($s['restricted'][$source]);
            $s['sourceOwners'][$source] = true;
            if ($pending) {
                $proposal['sourceStatus'] = 'allowed';
                $proposal['assessor'] = '';
                unset($proposal['assessorRole'], $proposal['assessment']);
            }
        } else {
            self::check($pending || $current, 'Decision superseded or closed.');
            self::check(!isset($s['restricted'][$source]), 'Source edition excluded.');
            if ($pending) {
                self::check($proposal['base'] === ($s['generation'][$key] ?? 0), 'Revision superseded.');
            }
            if ($op === 'assess') {
                // A legacy opinion remains in history. A new review must record its own verdict.
                self::check($pending && $proposal['sourceStatus'] === 'allowed' && !isset($proposal['assessment']),
                    'Independent assessment requires an admitted source and an open proposal without a verdict.');
                $proposal['assessor'] = $who;
                $proposal['assessorRole'] = $role;
                $proposal['assessment'] = ['verdict' => $verdict] + self::assessmentBinding($proposal);
            } elseif ($op === 'allow') {
                self::check($pending && $proposal['sourceStatus'] === 'pending', 'Source decision already recorded.');
                $proposal['sourceStatus'] = 'allowed';
                if ($human) {
                    $s['sourceOwners'][$source] = true;
                }
            } else {
                self::check($human || !self::protected($s, $proposal), 'Human decision protected.');
                if ($op === 'approve') {
                    self::approve($s, $proposal, $who, $role, $current);
                } elseif ($op === 'withdraw') {
                    self::check($current, 'Only the current decision may be withdrawn.');
                    self::check($human || !self::supportsHumanDecision($s, $key), 'Related human decision protected.');
                    unset($s['heads'][$key]);
                    ++$s['generation'][$key];
                    self::supersedePending($s, $key);
                    $proposal['status'] = 'withdrawn';
                } else {
                    self::check($pending, 'Only open proposals may be returned.');
                    $proposal['status'] = $op === 'changes' ? 'changes' : 'rejected';
                }
                if ($human) {
                    $s['protected'][$key] = true;
                }
            }
        }
        $proposal['reason'] = $reason;
        $s['queue'][$pid] = $proposal;
        return $op === 'assess' ? ['assessment' => $proposal['assessment']] : [];
    }

    private static function approve(array &$s, array &$proposal, string $who, string $role, bool $current): void
    {
        $record = $proposal['record'];
        $key = $record['id'];
        $human = $role === 'founder';
        $mission = $proposal['mission'] ?? '';
        self::check(($s['missions'][$mission]['status'] ?? null) === 'open', 'Mission is not open.');
        $previousRole = $proposal['decidedBy'] ?? (isset($s['protected'][$key]) ? 'founder' : 'validator');
        self::check(!$current || ($human && $previousRole === 'validator'), 'Approval already applied.');
        self::check($proposal['sourceStatus'] === 'allowed' && $proposal['assessor'] !== ''
            && $proposal['assessor'] !== $who && ($proposal['assessorRole'] ?? '') !== $role,
            'Approval requires independent assessment.');
        self::check($human || self::supported($proposal),
            'Delegated approval requires a supported assessment of this proposal revision.');
        self::check($record['relation'] === '' || self::relationAvailable($s, $mission, $record['relation']),
            'Related record unavailable.');

        if (!$current && isset($s['heads'][$key])) {
            self::check($human || !self::supportsHumanDecision($s, $key), 'Related human decision protected.');
            // Only a continuous approval chain can retain the prior published edition.
            if (isset($s['catalog'][$key]['admission'])) {
                $released = PageAdmission::catalog($s)[$key]['admission']['proposal'] ?? null;
                if ($released !== null) {
                    $proposal['priorPublic'] = $released;
                }
            }
            $s['queue'][$s['heads'][$key]]['status'] = 'superseded';
        }
        $proposal['status'] = 'approved';
        $proposal['decidedBy'] = $role;
        $s['heads'][$key] = $proposal['id'];
        $s['generation'][$key] = $record['revision'];
        if (!$current) {
            self::supersedePending($s, $key, $proposal['id']);
        }
    }

    private static function exclude(array &$s, string $source, string $reason, bool $human): array
    {
        self::check(!isset($s['restricted'][$source]), 'Source already excluded.');
        self::check($human || !isset($s['sourceOwners'][$source]), 'Human source decision protected.');
        if (!$human && !empty($s['catalog'])) {
            PageAdmission::checkDelegatedExclusion($s, $source);
        }
        $affected = [];
        foreach ($s['queue'] as $pid => $proposal) {
            if (self::source($proposal['record']) !== $source) {
                continue;
            }
            $key = $proposal['record']['id'];
            $current = ($s['heads'][$key] ?? null) === $pid;
            self::check($human || (!self::protected($s, $proposal)
                && (!$current || !self::supportsHumanDecision($s, $key))), 'Human decision protected.');
            $affected[] = $pid;
        }

        $s['restricted'][$source] = true;
        $withdrawn = [];
        foreach ($affected as $pid) {
            $proposal = $s['queue'][$pid];
            $key = $proposal['record']['id'];
            $proposal['sourceStatus'] = 'excluded';
            if (($s['heads'][$key] ?? null) === $pid) {
                unset($s['heads'][$key]);
                ++$s['generation'][$key];
                $withdrawn[] = $key;
                $proposal['status'] = 'withdrawn';
            } elseif ($proposal['status'] === 'pending') {
                $proposal['status'] = 'rejected';
            }
            if ($human) {
                $s['protected'][$key] = true;
            }
            $proposal['reason'] = $reason;
            $s['queue'][$pid] = $proposal;
        }
        $reassessment = [];
        foreach ($withdrawn as $key) {
            // Independent alternatives still need a submission against the new base.
            array_push($reassessment, ...self::supersedePending($s, $key));
        }
        return ['affected' => $affected, 'reassessmentRequired' => $reassessment];
    }

    private static function supersedePending(array &$s, string $key, string $keep = ''): array
    {
        $superseded = [];
        foreach ($s['queue'] as $pid => $proposal) {
            if ($pid !== $keep && $proposal['status'] === 'pending' && $proposal['record']['id'] === $key
                && $proposal['base'] !== $s['generation'][$key]) {
                $s['queue'][$pid]['status'] = 'superseded';
                $superseded[] = $pid;
            }
        }
        return $superseded;
    }

    public static function allowsSupplement(array $s, array $proposal): bool
    {
        return ($proposal['decidedBy'] ?? null) === 'validator'
            && self::supported($proposal) && !self::protected($s, $proposal)
            && !isset($s['sourceOwners'][self::source($proposal['record'])]);
    }

    private static function protected(array $s, array $proposal): bool
    {
        $key = $proposal['record']['id'];
        $head = $s['heads'][$key] ?? '';
        if (isset($s['protected'][$key]) || ($s['queue'][$head]['decidedBy'] ?? null) === 'founder') {
            return true;
        }
        $seen = [];
        do {
            if (($proposal['decidedBy'] ?? null) === 'founder'
                || isset($s['protected'][$proposal['record']['id']])) {
                return true;
            }
            $parent = $proposal['parent'] ?? '';
            if ($parent === '' || isset($seen[$parent])) {
                return false;
            }
            $seen[$parent] = true;
            $proposal = $s['queue'][$parent] ?? null;
        } while ($proposal !== null);
        return false;
    }

    private static function supportsHumanDecision(array $s, string $key): bool
    {
        foreach ($s['heads'] as $head) {
            $proposal = $s['queue'][$head];
            if (($proposal['decidedBy'] ?? null) !== 'founder'
                && !isset($s['protected'][$proposal['record']['id']])) {
                continue;
            }
            $seen = [];
            $relation = $proposal['record']['relation'];
            while (isset($s['heads'][$relation]) && !isset($seen[$relation])) {
                if ($relation === $key) {
                    return true;
                }
                $seen[$relation] = true;
                $relation = $s['queue'][$s['heads'][$relation]]['record']['relation'];
            }
        }
        return false;
    }

    private static function sameMission(array $proposal, string $mission): void
    {
        $previous = $proposal['mission'] ?? '';
        self::check($previous === '' || $previous === $mission, 'Record belongs to another mission.');
    }

    public static function source(array $record): string
    {
        $normalize = static function (string $value): string {
            $value = Normalizer::normalize($value, Normalizer::FORM_KC);
            $value = trim(preg_replace('/[\p{Z}\s]+/u', ' ', $value));
            return mb_convert_case($value, MB_CASE_FOLD, 'UTF-8');
        };
        return hash('sha256', serialize([$normalize($record['source']), $normalize($record['edition'])]));
    }

    private static function evidence(array $record): string
    {
        return hash('sha256', serialize([$record['source'], $record['edition'], $record['locator'], $record['quote']]));
    }

    public static function supported(array $proposal): bool
    {
        return isset($proposal['assessment'], $proposal['evidenceHash'])
            && hash_equals($proposal['evidenceHash'], self::evidence($proposal['record']))
            && $proposal['assessment'] === ['verdict' => 'supported'] + self::assessmentBinding($proposal);
    }

    private static function assessmentBinding(array $proposal): array
    {
        $record = $proposal['record'];
        return [
            'proposalId' => $proposal['id'],
            'subjectId' => $record['id'],
            'revision' => $record['revision'],
            'author' => $proposal['author'],
            'assessor' => $proposal['assessor'],
            'assessorRole' => $proposal['assessorRole'] ?? '',
            'evidenceHash' => $proposal['evidenceHash'],
            // Bind the exact assertion and its context without copying protected excerpts into history.
            'recordHash' => hash('sha256', serialize(self::ordered($record))),
        ];
    }

    private static function ordered(array $input): array
    {
        if (!array_is_list($input)) {
            ksort($input, SORT_STRING);
        }
        foreach ($input as &$value) {
            if (is_array($value)) {
                $value = self::ordered($value);
            }
        }
        return $input;
    }

    private static function field(array $input, string $key, bool $optional = false): string
    {
        $value = $input[$key] ?? null;
        self::check(is_string($value) && strlen($value) <= ($key === 'description' ? 100000 : 5000)
            && preg_match('//u', $value) === 1
            && !preg_match('/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/', $value), 'Invalid field ' . $key . '.');
        $value = trim($value);
        self::check($optional || preg_match('/\S/u', $value) === 1, 'Required field ' . $key . '.');
        return $value;
    }

    private static function check(bool $ok, string $message): void
    {
        if (!$ok) {
            throw new DomainException($message);
        }
    }
}

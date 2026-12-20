<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DomainException;

/**
 * One model or search call per job. Mutate the state inside an open Store
 * transaction. Commit the claim before starting the call, and accept a result
 * with finish() before applying its local effects in the same transaction.
 *
 * The caller supplies authoritative timestamps and Store-compatible payloads
 * and results. Claim selects the first queued job in insertion order. Its
 * lease is valid until, but excluding, expires. Only running jobs retain a
 * live lease. Closed attempts retain their owner, interval and disposition.
 * finish() rejects expired replies without changing state. recover() records
 * the block because consumption is unknown, and claim() runs recovery before
 * selecting any job. Commit recovery even when claim() returns null. The caller
 * must reconcile consumption and any effects before requesting retry.
 */
final class ResearchQueue
{
    public static function enqueue(array &$s, string $id, array $payload, int $now): array
    {
        if (trim($id) === '') {
            throw new DomainException('A job ID is required.');
        }

        $existing = $s['jobs'][$id] ?? null;
        if ($existing !== null) {
            if (!self::sameValue($existing['payload'], $payload)) {
                throw new DomainException('The job ID already has a different payload.');
            }

            return $existing;
        }

        return $s['jobs'][$id] = [
            'id' => $id,
            'status' => 'queued',
            'payload' => $payload,
            'attempt' => 0,
            'lease' => null,
            'expires' => null,
            'result' => null,
            'owner' => null,
            'started_at' => null,
            'reason' => null,
            'created_at' => $now,
            'updated_at' => $now,
            'attempts' => [],
        ];
    }

    public static function claim(array &$s, string $owner, int $now, int $ttl): ?array
    {
        if (trim($owner) === '' || $ttl <= 0 || $now > PHP_INT_MAX - $ttl) {
            throw new DomainException('A worker identity and a valid lease duration are required.');
        }

        self::recover($s, $now);
        foreach ($s['jobs'] ?? [] as $id => $job) {
            if ($job['status'] !== 'queued') {
                continue;
            }

            $job['status'] = 'running';
            ++$job['attempt'];
            $job['lease'] = bin2hex(random_bytes(16));
            $job['expires'] = $now + $ttl;
            $job['owner'] = $owner;
            $job['started_at'] = $now;
            $job['updated_at'] = $now;

            return $s['jobs'][$id] = $job;
        }

        return null;
    }

    public static function finish(array &$s, string $id, string $lease, array $result, int $now): array
    {
        $job = self::job($s, $id);
        if ($job['status'] !== 'running' || $now >= $job['expires'] || !hash_equals($job['lease'], $lease)) {
            throw new DomainException('The job has no matching unexpired lease.');
        }

        self::closeAttempt($job, 'done', null, $now);
        $job['result'] = $result;

        return $s['jobs'][$id] = $job;
    }

    public static function stop(array &$s, string $id, string $reason, int $now): array
    {
        $job = self::job($s, $id);
        if (!in_array($job['status'], ['queued', 'running', 'blocked', 'paused'], true) || trim($reason) === '') {
            throw new DomainException('Only an outstanding job can be cancelled with a reason.');
        }

        if ($job['status'] === 'running') {
            if ($now >= $job['expires']) {
                self::closeAttempt($job, 'blocked', 'lease_expired', $now);
            } else {
                self::closeAttempt($job, 'cancelled', $reason, $now);
            }
        }

        $job['status'] = 'cancelled';
        $job['reason'] = $reason;
        $job['updated_at'] = $now;

        return $s['jobs'][$id] = $job;
    }

    public static function retry(array &$s, string $id, int $now): array
    {
        $job = self::job($s, $id);
        if ($job['status'] !== 'blocked') {
            throw new DomainException('Only a blocked job can be retried after consumption is reconciled.');
        }

        $job['status'] = 'queued';
        $job['reason'] = null;
        $job['updated_at'] = $now;

        return $s['jobs'][$id] = $job;
    }

    public static function recover(array &$s, int $now, bool $restart = false): void
    {
        foreach ($s['jobs'] ?? [] as $id => $job) {
            if ($job['status'] === 'running' && ($restart || $now >= $job['expires'])) {
                self::closeAttempt($job, 'blocked', $restart ? 'worker_restarted' : 'lease_expired', $now);
                $s['jobs'][$id] = $job;
            }
        }
    }

    private static function job(array $s, string $id): array
    {
        return $s['jobs'][$id] ?? throw new DomainException('Unknown job ID.');
    }

    private static function closeAttempt(array &$job, string $status, ?string $reason, int $now): void
    {
        $job['attempts'][] = [
            'attempt' => $job['attempt'],
            'owner' => $job['owner'],
            'started_at' => $job['started_at'],
            'expires' => $job['expires'],
            'ended_at' => $now,
            'status' => $status,
            'reason' => $reason,
        ];
        $job['status'] = $status;
        $job['reason'] = $reason;
        $job['updated_at'] = $now;
        $job['lease'] = null;
        $job['expires'] = null;
        $job['owner'] = null;
        $job['started_at'] = null;
    }

    /** Compare maps by key, lists by position, and scalars by type and value. */
    private static function sameValue(mixed $left, mixed $right): bool
    {
        if (!is_array($left) || !is_array($right)) {
            return $left === $right;
        }
        if (count($left) !== count($right) || array_is_list($left) !== array_is_list($right)) {
            return false;
        }

        foreach ($left as $key => $value) {
            if (!array_key_exists($key, $right) || !self::sameValue($value, $right[$key])) {
                return false;
            }
        }

        return true;
    }
}

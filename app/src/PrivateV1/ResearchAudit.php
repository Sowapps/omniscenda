<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DateTimeImmutable;
use DateTimeZone;
use InvalidArgumentException;
use UnexpectedValueException;

final class ResearchAudit
{
    private const ROLE_BY_STEP = [
        'author' => 'author', 'search' => 'author', 'draft' => 'author', 'submit' => 'author',
        'reviewer' => 'reviewer', 'review' => 'reviewer', 'assess' => 'reviewer',
        'validator' => 'validator', 'validate' => 'validator',
        'source-decision' => 'validator', 'content-decision' => 'validator',
        'bind-source' => 'validator', 'assess-link' => 'reviewer',
    ];

    /**
     * Append inside the caller's Store transaction, after authority and replay
     * checks. String identifiers and reason codes come from the application.
     * Keep free-form reports and justifications behind their receipt IDs.
     * Settings are the frozen, resolved run snapshot. Evidence digests are
     * SHA-256, and locators are numeric references or explicit anchor IDs.
     */
    public static function record(array &$s, array $run, string $event, array $actor, array $details = []): void
    {
        $settings = $run['settings'] ?? [];
        $draft = $run['draft'] ?? [];
        $reference = $run['reference'] ?? [];
        $runSettings = $settings['run'] ?? [];
        $step = self::identifier($details['step'] ?? $run['step'] ?? null);
        $actorRole = self::identifier($actor['role'] ?? null);
        $stage = is_string($step) ? str_replace('_', '-', $step) : '';
        $effectiveRole = in_array($actorRole, ['founder', 'operator'], true) ? null : self::ROLE_BY_STEP[$stage] ?? match ($actorRole) {
            'author', 'reviewer', 'validator' => $actorRole,
            default => null,
        };
        $roleSettings = $effectiveRole === null ? [] : ($settings['roles'][$effectiveRole] ?? []);
        $decision = $details['decision'] ?? null;
        $decisionId = self::identifier(is_array($decision) ? ($decision['id'] ?? null) : $decision);
        $verdict = self::identifier($details['verdict'] ?? null);
        $status = self::identifier($run['status'] ?? null);
        $usage = [];
        foreach (['input_tokens', 'output_tokens', 'cached_input_tokens', 'total_tokens', 'requests'] as $counter) {
            $usage[$counter] = self::count($details['usage'][$counter] ?? null);
        }

        $eventId = self::identifier($event);
        if ($eventId === null) {
            throw new InvalidArgumentException('Invalid audit event.');
        }
        if (array_key_exists('researchLog', $s) && !is_array($s['researchLog'])) {
            throw new UnexpectedValueException('Invalid research audit log.');
        }

        $s['researchLog'][] = [
            'at' => (new DateTimeImmutable('now', new DateTimeZone('UTC')))->format('Y-m-d\TH:i:s.u\Z'),
            'event' => $eventId,
            'run' => self::identifier($run['id'] ?? null),
            'previous' => self::identifier($run['previous'] ?? null),
            'topic' => self::identifier($run['topic_id'] ?? $run['topic']['id'] ?? null),
            'status' => $status,
            'domain' => self::identifier($run['domain'] ?? null),
            'mode' => self::identifier($run['mode'] ?? null),
            'subject' => self::identifier($draft['subject'] ?? $run['subject'] ?? null),
            'subject_type' => self::identifier($draft['subject_type'] ?? null),
            'predicate' => self::identifier($draft['predicate'] ?? null),
            'actor' => ['id' => self::identifier($actor['id'] ?? null), 'role' => $actorRole],
            'role' => $effectiveRole ?? $actorRole,
            'revision' => self::identifier($settings['revision'] ?? null),
            'provider' => self::identifier($roleSettings['provider'] ?? null),
            'model' => self::identifier($roleSettings['model'] ?? null),
            'effort' => self::identifier($roleSettings['effort'] ?? null),
            'guide' => self::identifier($roleSettings['guide'] ?? $roleSettings['instructions'] ?? null),
            'guide_revision' => self::identifier($roleSettings['guide_revision'] ?? null),
            'schema_revision' => self::identifier($roleSettings['schema_revision'] ?? null),
            'policy_revision' => self::identifier($roleSettings['policy_revision'] ?? null),
            'run_settings' => [
                'max_topics' => self::count($runSettings['max_topics'] ?? null),
                'dispatch_seconds' => self::count($runSettings['dispatch_seconds'] ?? null),
            ],
            'source' => [
                'id' => self::identifier($reference['id'] ?? null),
                'url_digest' => self::urlDigest($reference['url'] ?? null),
                'edition' => self::identifier($reference['edition'] ?? null),
                'digest' => self::evidenceDigest($reference['digest'] ?? null),
                'locator' => self::locator($reference['locator'] ?? null),
            ],
            'locator' => self::locator($draft['locator'] ?? null),
            'outcome' => self::identifier($details['outcome'] ?? $decision['outcome'] ?? null)
                ?? $verdict ?? (is_string($decision) ? $decisionId : null) ?? $status,
            'details' => [
                'job' => self::identifier($details['job'] ?? null),
                'attempt' => self::identifier($details['attempt'] ?? null),
                'step' => $step,
                'reason' => self::reasonCode($details['reason'] ?? null),
                'verdict' => $verdict,
                'usage' => $usage,
                'revision' => self::identifier($details['revision'] ?? null),
                'elapsed' => self::duration($details['elapsed'] ?? null),
                'assessment_id' => self::identifier($details['assessment_id'] ?? null),
                'decision' => $decisionId,
            ],
        ];
    }

    /**
     * Caller authenticates the founder. Filters combine with AND and compare
     * identifiers exactly. The source filter accepts a source ID or HTTP(S)
     * URL. Bounds are inclusive, and bare dates denote whole UTC days.
     * A limit selects the latest matches, still returned oldest first.
     */
    public static function query(array $s, array $filters): array
    {
        if (array_diff(array_keys($filters), ['run', 'subject', 'role', 'model', 'revision', 'source',
            'from', 'to', 'outcome', 'limit']) !== []) {
            throw new InvalidArgumentException('Unknown research audit filter.');
        }
        $fields = [];
        foreach (['run', 'subject', 'role', 'model', 'revision', 'outcome'] as $field) {
            if (isset($filters[$field])) {
                $fields[$field] = self::identifier($filters[$field])
                    ?? throw new InvalidArgumentException('Invalid research audit identifier filter.');
            }
        }
        $source = $filters['source'] ?? null;
        $sourceDigest = self::urlDigest($source);
        $sourceId = $sourceDigest === null ? self::identifier($source) : null;
        if ($source !== null && $sourceDigest === null && $sourceId === null) {
            throw new InvalidArgumentException('Invalid research audit source filter.');
        }
        $from = isset($filters['from']) ? self::dateBound($filters['from'], false) : null;
        $to = isset($filters['to']) ? self::dateBound($filters['to'], true) : null;
        if ($from !== null && $to !== null && $from > $to) {
            throw new InvalidArgumentException('Reversed research audit time range.');
        }
        $limit = isset($filters['limit']) ? self::limit($filters['limit']) : null;
        if ($limit === 0) {
            return [];
        }

        $log = $s['researchLog'] ?? [];
        if (!is_array($log)) {
            throw new UnexpectedValueException('Invalid research audit log.');
        }
        $matches = [];
        foreach ($log as $entry) {
            $at = $entry['at'] ?? null;
            if (!is_string($at) || ($from !== null && $at < $from) || ($to !== null && $at > $to)) {
                continue;
            }
            if (($sourceId !== null && !self::sameId($entry['source']['id'] ?? null, $sourceId))
                || ($sourceDigest !== null && ($entry['source']['url_digest'] ?? null) !== $sourceDigest)) {
                continue;
            }
            foreach ($fields as $field => $expected) {
                if (!self::sameId($entry[$field] ?? null, $expected)) {
                    continue 2;
                }
            }
            $matches[] = $entry;
        }
        // All timestamps are canonical UTC. Stable sorting preserves append
        // order for ties, including after a store round trip.
        usort($matches, static fn(array $a, array $b): int => strcmp($a['at'], $b['at']));
        return $limit === null ? $matches : array_slice($matches, -$limit);
    }

    private static function identifier(mixed $value): string|int|null
    {
        if (is_int($value)) {
            return self::count($value);
        }
        return is_string($value) && strlen($value) <= 128
            && preg_match('~\A[A-Za-z0-9][A-Za-z0-9_.+\-]*(?:[:/][A-Za-z0-9][A-Za-z0-9_.+\-]*)*\z~', $value) === 1
            ? $value : null;
    }

    private static function sameId(mixed $actual, string|int $expected): bool
    {
        return (is_string($actual) || is_int($actual)) && (string) $actual === (string) $expected;
    }

    private static function reasonCode(mixed $value): ?string
    {
        return is_string($value) && strlen($value) <= 64
            && preg_match('/\A[a-z][a-z0-9]*(?:[-_][a-z0-9]+)*\z/', $value) === 1 ? $value : null;
    }

    private static function locator(mixed $value): string|int|null
    {
        if (is_string($value) && strlen($value) <= 96
            && preg_match('/\A(?:#[A-Za-z0-9][A-Za-z0-9_.:-]*|(?:(?:p\.|page|lines?|§)[ :])?[0-9]+'
                . '(?:[-–][0-9]+)?)\z/u', $value) === 1) {
            return $value;
        }
        return self::count($value);
    }

    private static function urlDigest(mixed $value): ?string
    {
        if (!is_string($value) || strlen($value) > 4096
            || preg_match('~\Ahttps?://[^\x00-\x20\x7f]+\z~i', $value) !== 1) {
            return null;
        }
        $parts = parse_url($value);
        if (!is_array($parts) || !isset($parts['host']) || isset($parts['user']) || isset($parts['pass'])) {
            return null;
        }
        // An exact lookup needs no URL bytes in the log, including any query
        // string or fragment. The source ID remains the preferred lookup key.
        return hash('sha256', $value);
    }

    private static function evidenceDigest(mixed $value): ?string
    {
        return is_string($value) && preg_match('/\A(?:sha256:)?[a-f0-9]{64}\z/i', $value) === 1
            ? $value : null;
    }

    private static function count(mixed $value): ?int
    {
        return is_int($value) && $value >= 0 ? $value : null;
    }

    private static function duration(mixed $value): int|float|null
    {
        return (is_int($value) || is_float($value)) && is_finite($value) && $value >= 0 ? $value : null;
    }

    private static function limit(mixed $value): int
    {
        if (is_string($value) && ctype_digit($value)) {
            $value = filter_var($value, FILTER_VALIDATE_INT, ['options' => ['min_range' => 0]]);
        }
        return self::count($value) ?? throw new InvalidArgumentException('Invalid research audit limit.');
    }

    private static function dateBound(mixed $value, bool $end): string
    {
        if (!is_string($value)) {
            throw new InvalidArgumentException('Invalid research audit time filter.');
        }
        if (preg_match('/\A[0-9]{4}-[0-9]{2}-[0-9]{2}\z/', $value) === 1) {
            $value .= $end ? 'T23:59:59.999999Z' : 'T00:00:00Z';
        }
        if (preg_match('/\A[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}'
            . '(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])\z/', $value) !== 1) {
            throw new InvalidArgumentException('Invalid research audit time filter.');
        }
        $date = new DateTimeImmutable($value);
        if (DateTimeImmutable::getLastErrors() !== false) {
            throw new InvalidArgumentException('Invalid research audit time filter.');
        }
        return $date->setTimezone(new DateTimeZone('UTC'))->format('Y-m-d\TH:i:s.u\Z');
    }
}

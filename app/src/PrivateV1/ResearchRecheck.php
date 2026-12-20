<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DateTimeImmutable;
use DomainException;

final class ResearchRecheck
{
    private const STATUSES = ['applied', 'duplicate', 'deferred', 'compared'];
    private const ROLES = ['author', 'reviewer', 'validator'];
    private const VERDICTS = ['supported', 'contradicted', 'insufficient', 'ambiguous'];
    private const DRAFT = ['subject', 'subject_title', 'subject_type', 'predicate', 'claim', 'evidence', 'locator', 'uncertainty'];
    private const EVIDENCE = ['id', 'url', 'edition', 'digest', 'locator'];
    private const REFERENCE = [...self::EVIDENCE, 'title', 'publisher', 'retrieved', 'upstream', 'basis', 'expires', 'uses'];

    /** Under the Store lock, pass the current prior record and save its selected revision with the resolved settings. */
    public static function prepare(array $state, array $prior, array $settings, string $reason): array
    {
        $previous = self::previous($prior);
        $reason = trim($reason);
        self::check(strlen($reason) <= 5000 && self::knownText($reason) !== null
            && !preg_match('/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/', $reason), 'A valid reassessment reason is required.');
        self::check(self::knownText($settings['revision'] ?? null) !== null, 'Current settings revision is required.');
        foreach (self::ROLES as $role) {
            self::check(!empty($settings['roles'][$role]) && is_array($settings['roles'][$role]),
                'Resolved settings are required for every role.');
        }

        [$draft, $evidence] = self::scope($prior);
        $article = $state['catalog'][$draft['subject']] ?? null;
        $revision = self::revision($prior);
        self::check(is_array($article) && ($article['revision'] ?? null) === $revision,
            'The selected subject revision is unavailable or stale.');
        self::check(($article['published'] ?? null) === true && ($article['allowed'] ?? null) === true
            && !self::held($article) && isset(PageAdmission::catalog($state)[$draft['subject']]), 'The subject is held.');

        $reference = $prior['reference'];
        self::check(!self::held($reference) && !PageAdmission::heldUrl($state, $evidence['url']), 'The reference is held.');
        $uses = $reference['uses'] ?? null;
        self::check(is_array($uses) && array_is_list($uses) && in_array('store', $uses, true)
            && in_array('model', $uses, true) && self::unexpired($reference['expires'] ?? null),
            'The reference requires current store and model permissions.');

        return [
            'previous' => $previous,
            'draft' => $draft,
            'submitted' => $prior['submitted'] ?? null,
            'reference' => array_intersect_key($reference, array_flip(self::REFERENCE)),
            'reason' => $reason,
            'changes' => self::settingsChanges($prior['settings'] ?? null, $settings),
        ];
    }

    /** Build the private comparison after the independent assessment has been recorded. */
    public static function compare(array $prior, array $run): array
    {
        $previous = self::previous($prior);
        $id = self::knownText($run['id'] ?? null);
        self::check(($run['previous'] ?? null) === $previous && $id !== null && $id !== $previous,
            'The reassessment must link to the prior run.');
        [$draft, $evidence] = self::scope($prior);
        self::check(self::scope($run) === [$draft, $evidence] && self::revision($prior) === self::revision($run),
            'The reassessment scope or subject revision changed.');

        $old = $prior['reports']['assess'] ?? [];
        $new = $run['reports']['assess'] ?? [];
        $oldVerdict = in_array($old['verdict'] ?? null, self::VERDICTS, true) ? $old['verdict'] : null;
        $newVerdict = $new['verdict'] ?? null;
        $newRationale = self::knownText($new['rationale'] ?? null);
        self::check(in_array($newVerdict, self::VERDICTS, true) && $newRationale !== null,
            'A completed independent assessment is required.');

        $oldSettings = $prior['settings'] ?? null;
        $newSettings = $run['settings'] ?? null;
        return [
            'previous' => $previous,
            'oldVerdict' => $oldVerdict,
            'newVerdict' => $newVerdict,
            'changed' => $oldVerdict !== null && $oldVerdict !== $newVerdict,
            'comparable' => $oldVerdict !== null,
            'changes' => self::settingsChanges($oldSettings, $newSettings),
            'reason' => self::knownText($run['reason'] ?? null),
            'oldRationale' => self::knownText($old['rationale'] ?? null),
            'newRationale' => $newRationale,
            'subject' => $draft['subject'],
            'revision' => self::revision($run),
            'oldSettingsRevision' => self::knownText($oldSettings['revision'] ?? null),
            'newSettingsRevision' => self::knownText($newSettings['revision'] ?? null),
            'evidence' => $evidence,
        ];
    }

    private static function previous(array $prior): string
    {
        $id = self::knownText($prior['id'] ?? null);
        self::check($id !== null && in_array($prior['status'] ?? null, self::STATUSES, true) && !self::held($prior),
            'The prior run cannot be reassessed.');
        return $id;
    }

    private static function revision(array $run): int
    {
        $revision = $run['revision'] ?? null;
        self::check(is_int($revision) && $revision > 0, 'A selected subject revision is required.');
        return $revision;
    }

    private static function scope(array $run): array
    {
        $draft = self::fields($run['draft'] ?? null, self::DRAFT);
        $evidence = self::fields($run['reference'] ?? null, self::EVIDENCE);
        $url = parse_url($evidence['url']);
        self::check(($url['scheme'] ?? null) === 'https' && isset($url['host'])
            && !isset($url['user']) && !isset($url['pass']) && filter_var($evidence['url'], FILTER_VALIDATE_URL) !== false
            && preg_match('/\A[0-9a-f]{64}\z/', $evidence['edition']) === 1
            && preg_match('/\A[0-9a-f]{64}\z/', $evidence['digest']) === 1
            && $draft['evidence'] === $evidence['id'] && $draft['locator'] === $evidence['locator'],
            'The draft must identify the exact qualified evidence and locator.');
        return [$draft, $evidence];
    }

    private static function fields(mixed $row, array $keys): array
    {
        self::check(is_array($row), 'The draft and evidence must be available.');
        $result = [];
        foreach ($keys as $key) {
            $value = self::knownText($row[$key] ?? null);
            self::check($value !== null, "Missing reassessment field $key.");
            $result[$key] = $value;
        }
        return $result;
    }

    private static function knownText(mixed $value): ?string
    {
        return is_string($value) && preg_match('/\S/u', $value) === 1 ? $value : null;
    }

    private static function held(array $row): bool
    {
        return ($row['held'] ?? false) === true || ($row['revoked'] ?? false) === true
            || ($row['policy']['revoked'] ?? false) === true;
    }

    private static function unexpired(mixed $value): bool
    {
        if (!is_string($value) || !preg_match('/\A\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(Z|\+00:00)\z/', $value)) {
            return false;
        }
        $end = DateTimeImmutable::createFromFormat(DATE_ATOM, $value);
        return $end !== false && DateTimeImmutable::getLastErrors() === false && $end->getTimestamp() > time();
    }

    private static function settingsChanges(mixed $old, mixed $new): array
    {
        $changes = [];
        foreach (self::ROLES as $role) {
            $before = self::roleSettings($old['roles'][$role] ?? []);
            $after = self::roleSettings($new['roles'][$role] ?? []);
            foreach (array_intersect_key($before, $after) as $key => $value) {
                if ($value !== $after[$key]) {
                    $changes["$role.$key"] = ['old' => $value, 'new' => $after[$key]];
                }
            }
        }
        return $changes;
    }

    private static function roleSettings(mixed $role): array
    {
        if (!is_array($role)) {
            return [];
        }
        $result = [];
        foreach (['provider', 'model', 'effort', 'report_language'] as $key) {
            $value = self::knownText($role[$key] ?? null);
            if ($value !== null) {
                $result[$key] = $value;
            }
        }
        $guide = self::knownText($role['instructions'] ?? null);
        if ($guide !== null) {
            $result['guideDigest'] = hash('sha256', $guide);
        }
        if (is_array($role['reports'] ?? null)) {
            $reports = $role['reports'];
            ksort($reports, SORT_STRING);
            foreach ($reports as $step => $fields) {
                if (!is_array($fields) || !array_is_list($fields)
                    || array_filter($fields, 'is_string') !== $fields) {
                    return $result;
                }
                sort($fields, SORT_STRING);
                $reports[$step] = $fields;
            }
            $result['reportRules'] = $reports;
        }
        return $result;
    }

    private static function check(bool $ok, string $message): void
    {
        if (!$ok) {
            throw new DomainException($message);
        }
    }
}

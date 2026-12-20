<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DomainException;

final class SourceReplacement
{
    /** The trusted local operator authenticates the receipts and retained editions. */
    public static function review(array $old, array $row, array $plan, array $reviews): array
    {
        $effect = $plan['sourceReplacement'];
        self::check(!array_key_exists('admission', $old) && $old['published'] === true && $old['allowed'] === true,
            'Source replacement requires an eligible imported article.');
        self::check(is_array($effect) && count($effect) === 3 && isset($effect['from'], $effect['to'], $effect['claims']),
            'Expected the original edition, substitute edition and reviewed claims.');
        $from = self::edition($effect['from'], true);
        $to = self::edition($effect['to'], false);
        self::check($from['id'] !== $to['id']
            && PageAdmission::urlKey($from['url']) !== PageAdmission::urlKey($to['url']),
            'The substitute requires a distinct reference identifier and URL.');

        $sources = $old['sources'];
        $index = array_search($from['id'], array_column($sources, 'id'), true);
        $original = $index === false ? [] : $sources[$index];
        $substitute = $index === false ? [] : ($row['sources'][$index] ?? []);
        self::check($original !== [] && empty($original['researchCase'])
            && empty($original['publicationCase'])
            && self::matches($original, $from, true) && self::matches($substitute, $to, false)
            && array_diff(array_keys($substitute), ['id','title','url','locator','edition','digest','policy']) === []
            && !in_array($to['id'], array_column($sources, 'id'), true),
            'The edition bindings do not match one original and one substitute.');
        $sources[$index] = $substitute;
        self::check($row['sources'] === $sources, 'Other references and their terms must be preserved.');

        $intent = hash('sha256', serialize([$row['id'], $plan['version'], $plan['previous'],
            $row['evidenceDigest'], $effect]));
        self::check(count($reviews) === 3 && array_is_list($reviews)
            && self::digest($plan['assessment'] ?? null) && self::digest($plan['decisions'] ?? null)
            && self::digest($plan['sources'] ?? null) && $plan['assessment'] !== $plan['decisions'],
            'Separate review receipts are required.');
        [$assessment, $validation, $authorization] = $reviews;
        foreach ([$assessment, $validation] as $review) {
            self::check(($review['decision'] ?? null) === 'accept' && ($review['sha256'] ?? null) === $row['evidenceDigest']
                && ($review['replacement'] ?? null) === $intent
                && is_string($review['reason'] ?? null) && trim($review['reason']) !== '',
                'Both reviews must accept the exact replacement and revised article.');
        }
        self::check(($authorization['decision'] ?? null) === 'accept'
            && ($authorization['scope'] ?? null) === 'local_sample_reference'
            && in_array($row['id'], $authorization['appliesTo'] ?? [], true)
            && ($authorization['replacement'] ?? null) === $intent
            && ($authorization['policy'] ?? null) === $substitute['policy']
            && ($substitute['policy']['quote'] ?? null) === false
            && ReusePolicy::credited($substitute['policy']),
            'The substitute needs a source decision on the exact edition, claims and terms.');

        $claims = $effect['claims'];
        self::check(is_array($claims) && !array_diff(array_keys($claims), ['lead','facts','sections','relations'])
            && is_bool($claims['lead'] ?? null)
            && is_array($claims['facts'] ?? null) && is_array($claims['sections'] ?? null)
            && is_array($claims['relations'] ?? []) && ($claims['lead'] || $claims['facts'] !== []
                || $claims['sections'] !== [] || !empty($claims['relations'])),
            'Select the original passages supported by the substitute.');
        self::check((!$claims['lead'] || trim($old['lead']) !== '')
            && $row['lead'] === ($claims['lead'] ? $old['lead'] : '')
            && $row['variants'] === [],
            'The introduction must be removed or explicitly supported. Use original-language text.');
        $leadRefs = $claims['lead'] ? array_map(
            static fn(string $id): string => $id === $from['id'] ? $to['id'] : $id,
            $old['leadRefs'] ?? [$from['id']]
        ) : [];
        self::check(($row['leadRefs'] ?? []) === $leadRefs, 'The introduction must retain its exact references.');
        $previousClaims = ['lead' => trim($old['lead']) !== ''];
        foreach (['facts', 'sections', 'relations'] as $group) {
            [$affected, $expected] = self::rebind($old[$group], $claims[$group] ?? [], $from['id'], $to['id']);
            if ($group !== 'relations' || $affected !== []) {
                $previousClaims[$group] = $affected;
            }
            self::check($row[$group] === $expected, 'Keep unaffected passages and only retain reviewed source-dependent passages.');
        }

        return [
            'from'=>$from, 'to'=>$to, 'previousClaims'=>$previousClaims, 'claims'=>$claims,
            'article'=>$row['evidenceDigest'], 'reviewDigest'=>$intent,
            'assessment'=>$plan['assessment'], 'decisions'=>$plan['decisions'], 'sources'=>$plan['sources'],
            'retiredHeld'=>($original['held'] ?? false) === true,
            'retiredRevoked'=>($original['policy']['revoked'] ?? false) === true,
        ];
    }

    private static function edition(mixed $edition, bool $original): array
    {
        self::check(is_array($edition) && count($edition) === 5 && self::digest($edition['sha256'] ?? null),
            'An exact retained edition digest is required.');
        foreach (['id', 'url', 'locator', 'edition'] as $field) {
            $value = $edition[$field] ?? null;
            self::check(is_string($value) && strlen($value) <= 1024
                && (($original && $field === 'locator') || trim($value) !== '')
                && !preg_match('/[\x00-\x1f\x7f]/', $value), 'Incomplete edition reference.');
        }
        self::check(str_starts_with($edition['url'], 'https://') && PageAdmission::urlKey($edition['url']) !== '',
            'Expected a reviewed HTTPS edition.');
        return $edition;
    }

    private static function matches(array $source, array $edition, bool $legacy): bool
    {
        foreach (['id', 'url', 'locator'] as $field) {
            if (($source[$field] ?? null) !== $edition[$field]) {
                return false;
            }
        }
        // Independent receipts must establish the exact binding if the old import did not record it.
        return ($source['edition'] ?? ($legacy ? $edition['edition'] : null)) === $edition['edition']
            && ($source['digest'] ?? ($legacy ? $edition['sha256'] : null)) === $edition['sha256'];
    }

    private static function rebind(array $rows, array $selected, string $from, string $to): array
    {
        self::check(array_is_list($selected), 'Expected a list of original passage indexes.');
        $affected = [];
        $retained = [];
        $rebound = [];
        foreach ($rows as $index => $item) {
            $refs = $item['refs'] ?? [];
            if (!in_array($from, $refs, true)) {
                $retained[] = $item;
                continue;
            }
            $affected[] = $index;
            if (($selected[count($rebound)] ?? null) !== $index) {
                continue;
            }
            self::check(($item['allowed'] ?? true) === true && empty($item['held']) && empty($item['researchHeld']),
                'A passage under a separate hold cannot be rebound.');
            $rebound[] = $index;
            $item['refs'] = array_map(static fn(string $ref): string => $ref === $from ? $to : $ref, $refs);
            $retained[] = $item;
        }
        self::check($rebound === $selected, 'Select distinct affected passages in their original order.');
        return [$affected, $retained];
    }

    private static function digest(mixed $value): bool
    {
        return is_string($value) && preg_match('/\A[a-f0-9]{64}\z/', $value) === 1;
    }

    private static function check(bool $ok, string $message): void
    {
        if (!$ok) {
            throw new DomainException($message);
        }
    }
}

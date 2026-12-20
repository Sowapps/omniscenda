<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DateTimeImmutable;
use DomainException;
use Normalizer;

final class ResearchEvidence
{
    private const HOSTS = ['www.toureiffel.paris', 'www.thebeatles.com', 'www.paulmccartney.com', 'example.org',
        'catalogue.bnf.fr', 'pop.culture.gouv.fr'];
    private const USES = ['discover', 'store', 'model', 'read', 'reference', 'quote', 'export'];

    public static function preflight(array $passage, array $policy): void
    {
        self::requireStrings($passage, ['id', 'url', 'title', 'publisher', 'edition', 'retrieved', 'locator', 'text']);
        self::requireStrings($policy, ['host', 'expires', 'basis', 'upstream']);

        $host = self::sourceHost($passage['url']);
        $metadata = $passage['metadata'] ?? [];
        if ($metadata !== []) {
            Research::check(is_array($metadata) && count($metadata) <= 100, 'Invalid metadata.');
            foreach ($metadata as $key => $value) {
                Research::check(is_string($key) && is_string($value) && strlen($value) <= 2048,
                    'Expected flat catalogue metadata.');
            }
        }
        if ($host === 'catalogue.bnf.fr' || $host === 'pop.culture.gouv.fr') {
            $music = $host === 'catalogue.bnf.fr';
            $prefix = $music ? 'https://catalogue.bnf.fr/' : 'https://pop.culture.gouv.fr/notice/merimee/';
            Research::check(($policy['adapter'] ?? '') === ($music ? 'bnf' : 'heritage')
                && ($metadata[$music ? 'ark' : 'reference'] ?? '') === $passage['id']
                && preg_match($music ? '~^ark:/12148/cb[0-9a-z]+$~D' : '~^PA[0-9A-Z]+$~D', $passage['id'])
                && $passage['url'] === $prefix . $passage['id'], 'Unbound catalogue entry.');
        }
        if ($host === null || $host !== strtolower($policy['host'])) {
            throw new DomainException('The source URL must use the exact approved HTTPS host.');
        }
        if (!self::isDigest($passage['edition'])) {
            throw new DomainException('The source edition must be a SHA-256 digest.');
        }

        $now = new DateTimeImmutable();
        $retrieved = self::instant($passage['retrieved']);
        $expires = self::instant($policy['expires'], utcOnly: true);
        if ($retrieved === null || $retrieved > $now) {
            throw new DomainException('The retrieval time must be a valid ISO timestamp at or before now.');
        }
        if ($expires === null || $expires <= $now) {
            throw new DomainException('The policy must have a valid future UTC expiry.');
        }

        if (!self::isUseList($policy['uses'] ?? null)) {
            throw new DomainException('Invalid source policy uses.');
        }
    }

    public static function qualify(array $passage, array $policy, array $decision): array
    {
        self::preflight($passage, $policy);
        self::requireStrings($decision, ['verdict', 'rationale']);
        $policyUses = $policy['uses'];
        $permittedUses = $decision['permitted_uses'] ?? null;
        $restrictions = $decision['restrictions'] ?? null;
        if (!self::isUseList($policyUses) || !self::isUseList($permittedUses)) {
            throw new DomainException('Source uses must be lists of recognized use names.');
        }
        if (!is_array($restrictions) || !array_is_list($restrictions)) {
            throw new DomainException('Decision restrictions must be a list of strings.');
        }
        foreach ($restrictions as $restriction) {
            if (!self::isNonBlank($restriction)) {
                throw new DomainException('Decision restrictions must be non-empty strings.');
            }
        }
        $uses = match ($decision['verdict']) {
            // A use name excludes that use. An uninterpreted restriction withholds all uses.
            'allow' => self::isUseList($restrictions)
                ? array_values(array_diff(array_intersect(self::USES, $policyUses, $permittedUses), $restrictions))
                : [],
            'hold' => [],
            default => throw new DomainException('Unrecognized source decision verdict.'),
        };

        return [
            'id' => $passage['id'],
            'url' => $passage['url'],
            'title' => $passage['title'],
            'publisher' => $passage['publisher'],
            'edition' => strtolower($passage['edition']),
            'retrieved' => $passage['retrieved'],
            'locator' => $passage['locator'],
            'upstream' => $policy['upstream'],
            'uses' => $uses,
            'basis' => $policy['basis'],
            'expires' => $policy['expires'],
            'digest' => hash('sha256', $passage['text']),
        ];
    }

    public static function allows(array $reference, string $use): bool
    {
        $uses = $reference['uses'] ?? null;
        $expires = self::instant($reference['expires'] ?? null, utcOnly: true);

        return self::isUseList($uses) && in_array($use, $uses, true)
            && $expires !== null && $expires > new DateTimeImmutable();
    }

    /**
     * Compare the recorded source identities. Operators supply canonical upstream IDs.
     * A positive result describes the supplied provenance and says nothing about a specific claim.
     */
    public static function independent(array $a, array $b): bool
    {
        $first = self::sourceIdentity($a);
        $second = self::sourceIdentity($b);
        if ($first === null || $second === null) {
            return false;
        }

        return $first['id'] !== $second['id']
            && $first['host'] !== $second['host']
            && $first['edition'] !== $second['edition']
            && $first['digest'] !== $second['digest']
            && array_intersect($first['origins'], $second['origins']) === [];
    }

    private static function sourceIdentity(array $reference): ?array
    {
        $host = self::sourceHost($reference['url'] ?? null);
        if ($host === null || !self::isDigest($reference['edition'] ?? null)
            || !self::isDigest($reference['digest'] ?? null)) {
            return null;
        }
        $identity = [];
        foreach (['id', 'publisher', 'upstream'] as $field) {
            $value = $reference[$field] ?? null;
            if (!self::isNonBlank($value)) {
                return null;
            }
            $label = Normalizer::normalize(trim(preg_replace('/\s+/u', ' ', $value)));
            if ($label === false || preg_match('/\p{C}/u', $label) !== 0) {
                return null;
            }
            $label = mb_convert_case($label, MB_CASE_FOLD, 'UTF-8');
            if (in_array($label, ['unknown', 'unverified', 'unspecified', 'none', 'n/a', '-', '?'], true)) {
                return null;
            }
            $identity[$field] = $label;
        }

        $origins = [$identity['publisher'], $identity['upstream'], $host];
        $upstreamHost = self::sourceHost($identity['upstream']);
        if ($upstreamHost !== null) {
            $origins[] = $upstreamHost;
        }

        return [
            'id' => $identity['id'],
            'host' => $host,
            'edition' => strtolower($reference['edition']),
            'digest' => strtolower($reference['digest']),
            'origins' => $origins,
        ];
    }

    private static function sourceHost(mixed $url): ?string
    {
        if (!is_string($url) || filter_var($url, FILTER_VALIDATE_URL) === false
            || str_contains($url, '\\')) {
            return null;
        }
        $parts = parse_url($url);
        $host = strtolower($parts['host'] ?? '');
        if (strtolower($parts['scheme'] ?? '') !== 'https'
            || isset($parts['user']) || isset($parts['pass'])
            || ($parts['port'] ?? 443) !== 443
            || !in_array($host, self::HOSTS, true)) {
            return null;
        }

        return $host;
    }

    private static function instant(mixed $value, bool $utcOnly = false): ?DateTimeImmutable
    {
        if (!is_string($value) || preg_match(
            '/\A\d{4}-\d{2}-\d{2}T(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d{1,6})?(Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)\z/',
            $value,
            $matches
        ) !== 1 || ($utcOnly && !in_array($matches[1], ['Z', '+00:00'], true))) {
            return null;
        }
        $format = str_contains($value, '.') ? '!Y-m-d\TH:i:s.uP' : '!Y-m-d\TH:i:sP';
        $instant = DateTimeImmutable::createFromFormat($format, $value);

        return $instant !== false && DateTimeImmutable::getLastErrors() === false ? $instant : null;
    }

    private static function isUseList(mixed $uses): bool
    {
        if (!is_array($uses) || !array_is_list($uses)) {
            return false;
        }
        foreach ($uses as $use) {
            if (!in_array($use, self::USES, true)) {
                return false;
            }
        }

        return true;
    }

    private static function requireStrings(array $record, array $fields): void
    {
        foreach ($fields as $field) {
            if (!self::isNonBlank($record[$field] ?? null)) {
                throw new DomainException("Missing or invalid evidence field: $field.");
            }
        }
    }

    private static function isNonBlank(mixed $value): bool
    {
        return is_string($value) && preg_match('/[^\s\p{C}]/u', $value) === 1;
    }

    private static function isDigest(mixed $value): bool
    {
        return is_string($value) && preg_match('/\A[0-9a-f]{64}\z/i', $value) === 1;
    }
}

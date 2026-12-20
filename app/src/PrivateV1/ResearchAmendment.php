<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DateTimeImmutable;
use DateTimeZone;
use DomainException;

/** Prepare a catalogue row for a caller that owns approval, rights and the write transaction. */
final class ResearchAmendment
{
    public static function candidate(array $row, array $draft, array $reference, array $comparison, string $caseId): array
    {
        self::validateTarget($row, $draft);
        $status = $comparison['status'] ?? null;
        $index = $comparison['index'] ?? null;
        if (!self::text($caseId) || !self::text($comparison['reason'] ?? null)
            || !array_key_exists('index', $comparison) || !in_array($status, ['add', 'duplicate', 'refinement'], true)
            || ($status === 'add' ? $index !== null : !is_int($index) || !isset($row['facts'][$index]))) {
            throw new DomainException('Invalid research comparison.');
        }

        $source = self::source($reference, $draft, $caseId);
        $value = $draft['claim'] ?? null;
        if (!self::text($value) && !is_int($value) && !is_bool($value) && !(is_float($value) && is_finite($value))) {
            throw new DomainException('Expected a nonempty claim or a finite scalar.');
        }
        if (is_string($value) && preg_match('/\A(\d{4})-(\d{2})-(\d{2})\z/', $value, $date)
            && !checkdate((int)$date[2], (int)$date[3], (int)$date[1])) {
            throw new DomainException('Invalid claim date.');
        }
        $label = trim($draft['predicate']);
        $text = (string)$value;
        if (is_bool($value)) {
            $words = $row['lang'] === 'fr' ? ['faux', 'vrai'] : ['false', 'true'];
            $text = $words[(int)$value];
        }
        $publicText = [$label, $text, $source['title'], $source['locator'], $source['url'], $source['policy']['attribution']];
        foreach ($publicText as $field) {
            if (str_contains($field, trim($draft['evidence']))) {
                throw new DomainException('A proposed public field contains the private evidence passage.');
            }
        }
        if (preg_match('/\[[^\]\r\n]+\]\([^)\r\n]+\)/u', $text)) {
            throw new DomainException('The claim must use plain text without inline links.');
        }

        if ($status === 'duplicate') {
            return self::addSupport($row, $index, $source);
        }

        $uncertainty = $draft['uncertainty'] ?? '';
        $estimated = !in_array(strtolower(trim($uncertainty)), ['', 'none'], true);
        $reason = $estimated ? ($row['lang'] === 'fr' ? 'Précision incertaine.' : 'Uncertainty remains.') : '';
        foreach ($row['facts'] as $fact) {
            if ($fact['label'] !== $label || $fact['value'] !== $value) {
                continue;
            }
            if (array_key_exists('researchRefines', $fact) && $fact['researchRefines'] === $index
                && self::hasPassage($row['sources'], $fact['refs'], $source)) {
                return $row;
            }
            throw new DomainException('An existing claim requires a duplicate comparison.');
        }
        if ($row['revision'] === PHP_INT_MAX) {
            throw new DomainException('Catalogue revision cannot be incremented.');
        }

        $ref = self::cite($row['sources'], $source);
        $sectionIds = array_fill_keys(array_filter(array_column($row['sections'], 'id'), 'is_string'), true);
        $attempt = 0;
        do {
            $sectionId = 'r-' . substr(hash('sha256', serialize([$caseId, $attempt++])), 0, 62);
        } while (isset($sectionIds[$sectionId]));
        $row['sections'][] = [
            'id' => $sectionId,
            'heading' => $label, 'text' => $text, 'refs' => [$ref], 'researchFact' => count($row['facts']),
        ];
        $row['facts'][] = [
            'label' => $label, 'value' => $value, 'status' => $estimated ? 'estimated' : 'documented',
            'reason' => $reason, 'refs' => [$ref], 'researchRefines' => $index,
        ];
        self::advanceRevision($row);
        return self::seal($row);
    }

    private static function validateTarget(array $row, array $draft): void
    {
        if (($row['published'] ?? null) !== true || ($row['allowed'] ?? null) !== true
            || ($row['kind'] ?? null) !== 'subject' || !is_int($row['revision'] ?? null) || $row['revision'] < 1
            || !self::text($row['id'] ?? null) || ($draft['subject'] ?? null) !== $row['id']
            || !self::text($row['title'] ?? null) || !self::text($row['type'] ?? null)
            || !self::text($row['slug'] ?? null) || !in_array($row['lang'] ?? null, ['fr', 'en'], true)
            || !is_array($row['policy'] ?? null) || !ReusePolicy::allows($row['policy'], 'visitor', 'read')
            || !ReusePolicy::allows($row['policy'], 'visitor', 'reference')) {
            throw new DomainException('Expected the authorized catalogue subject.');
        }
        foreach (['facts', 'sections', 'sources', 'relations'] as $key) {
            if (!is_array($row[$key] ?? null) || !array_is_list($row[$key])) {
                throw new DomainException('Invalid catalogue lists.');
            }
        }
        foreach ($row['facts'] as $fact) {
            if (!is_array($fact) || !self::text($fact['label'] ?? null) || !array_key_exists('value', $fact)
                || !is_array($fact['refs'] ?? null) || !array_is_list($fact['refs'])) {
                throw new DomainException('Invalid catalogue fact.');
            }
        }
        $sourceIds = [];
        foreach ($row['sources'] as $source) {
            if (!is_array($source) || !self::text($source['id'] ?? null) || isset($sourceIds[$source['id']])
                || !is_string($source['url'] ?? null) || !is_string($source['locator'] ?? null)
                || !is_array($source['policy'] ?? null)) {
                throw new DomainException('Invalid catalogue citation.');
            }
            $sourceIds[$source['id']] = true;
        }
        if (array_key_exists('variants', $row) && !is_array($row['variants'])) {
            throw new DomainException('Invalid catalogue variants.');
        }
        foreach (['subject_title', 'subject_type', 'predicate', 'locator', 'evidence'] as $key) {
            if (!self::text($draft[$key] ?? null)) {
                throw new DomainException('Incomplete research draft.');
            }
        }
        // The resolved subject ID is authoritative. Draft titles and types may use another locale.
        if (!array_key_exists('uncertainty', $draft)
            || ($draft['uncertainty'] !== null && $draft['uncertainty'] !== '' && !self::text($draft['uncertainty']))) {
            throw new DomainException('Invalid draft uncertainty.');
        }
    }

    private static function source(array $reference, array $draft, string $caseId): array
    {
        foreach (['id', 'title', 'publisher', 'edition', 'retrieved', 'locator', 'upstream', 'basis', 'digest'] as $key) {
            if (!self::text($reference[$key] ?? null)) {
                throw new DomainException('Incomplete research reference.');
            }
        }
        $uses = $reference['uses'] ?? null;
        $url = $reference['url'] ?? null;
        if (!is_array($uses) || !array_is_list($uses) || !in_array('read', $uses, true) || !in_array('reference', $uses, true)
            || !is_string($url) || ($url !== '' && !self::publicUrl($url))
            || trim($draft['locator']) !== trim($reference['locator'])
            || !preg_match('/\A(?:sha256:)?([a-f0-9]{64})\z/i', $reference['digest'], $digest)) {
            throw new DomainException('Invalid citation, locator, digest or permitted uses.');
        }
        foreach ($uses as $use) {
            if (!self::text($use)) {
                throw new DomainException('Invalid permitted use.');
            }
        }
        if (!array_key_exists('expires', $reference)) {
            throw new DomainException('Missing reference expiry.');
        }
        $policy = [
            'revoked' => false, 'read' => true, 'reference' => true, 'quote' => false,
            'export' => in_array('export', $uses, true), 'attribution' => trim($reference['publisher']),
            'expires_at' => $reference['expires'] === null ? null : self::isoDate($reference['expires']),
        ];
        if (!ReusePolicy::credited($policy)) {
            throw new DomainException('A credited reference is required.');
        }
        return [
            'id' => 'ref-' . substr(hash('sha256', serialize([$url, $reference['edition'], $reference['locator']])), 0, 16),
            'title' => trim($reference['title']), 'url' => $url,
            'locator' => trim($reference['locator']), 'policy' => $policy, 'researchCase' => $caseId,
            'referenceId' => trim($reference['id']), 'edition' => trim($reference['edition']),
            'digest' => strtolower($digest[1]), 'retrieved' => self::isoDate($reference['retrieved']),
            'upstream' => trim($reference['upstream']),
        ];
    }

    private static function addSupport(array $row, int $index, array $source): array
    {
        $fact = $row['facts'][$index];
        if (($fact['allowed'] ?? true) !== true || $fact['value'] === null || $fact['refs'] === []) {
            throw new DomainException('Additional evidence requires a visible, supported fact.');
        }
        if (self::hasPassage($row['sources'], $fact['refs'], $source)) {
            return $row;
        }
        $id = self::cite($row['sources'], $source);
        $row['facts'][$index]['refs'][] = $id;
        foreach ($row['sections'] as &$section) {
            // Legacy prose can support several assertions. Only link a section created for this fact.
            if (($section['researchFact'] ?? null) === $index) {
                $section['refs'][] = $id;
            }
        }
        unset($section);
        self::advanceRevision($row);
        return self::seal($row);
    }

    private static function hasPassage(array $sources, array $refs, array $source): bool
    {
        foreach ($sources as $existing) {
            if (in_array($existing['id'], $refs, true) && self::samePassage($existing, $source)) {
                return true;
            }
        }
        return false;
    }

    private static function samePassage(array $left, array $right): bool
    {
        if ($left['locator'] !== $right['locator']) {
            return false;
        }
        if (isset($left['digest'], $left['upstream'])) {
            return $left['digest'] === $right['digest'] && $left['upstream'] === $right['upstream'];
        }
        return $left['url'] !== '' && $left['url'] === $right['url'];
    }

    private static function cite(array &$sources, array $source): string
    {
        $ids = [];
        foreach ($sources as $existing) {
            $ids[$existing['id']] = true;
            if (($existing['researchCase'] ?? null) === $source['researchCase'] && self::samePassage($existing, $source)
                && $existing['policy'] === $source['policy'] && ($existing['allowed'] ?? true) === true
                && ($existing['held'] ?? false) === false) {
                return $existing['id'];
            }
        }
        $id = $source['id'];
        for ($suffix = 2; isset($ids[$id]); ++$suffix) {
            $id = $source['id'] . '-' . $suffix;
        }
        $sources[] = array_replace($source, ['id' => $id]);
        return $id;
    }

    private static function advanceRevision(array &$row): void
    {
        $previous = $row['revision']++;
        if (isset($row['admission'])) {
            $row['admission']['recordRevision'] ??= $previous;
            $row['admission']['publishedRevision'] ??= $previous;
        }
        if (!isset($row['variants'])) {
            return;
        }
        foreach ($row['variants'] as &$variants) {
            if (!is_array($variants) || !array_is_list($variants)) {
                continue;
            }
            foreach ($variants as &$variant) {
                if (!is_array($variant)) {
                    continue;
                }
                // The existing title, lead and section text are byte-for-byte unchanged.
                if (($variant['revision'] ?? null) === $row['revision']) {
                    // This variant was ineligible on the base, even if it named the next revision.
                    $variant['reviewed'] = false;
                } elseif (is_string($variant['lang'] ?? null)
                    && Languages::resolve([$variant], $variant['lang'], $previous) !== null) {
                    $variant['revision'] = $row['revision'];
                }
            }
            unset($variant);
        }
        unset($variants);
    }

    private static function seal(array $row): array
    {
        unset($row['evidenceDigest']);
        $row['evidenceDigest'] = hash('sha256', serialize($row));
        return $row;
    }

    private static function text(mixed $value): bool
    {
        return is_string($value) && preg_match('/\A[^\x00-\x08\x0B\x0C\x0E-\x1F\x7F]*\z/u', $value) === 1
            && preg_match('/\S/u', $value) === 1;
    }

    private static function publicUrl(string $url): bool
    {
        $parts = parse_url($url);
        return filter_var($url, FILTER_VALIDATE_URL) !== false
            && in_array(strtolower($parts['scheme'] ?? ''), ['http', 'https'], true)
            && isset($parts['host']) && !isset($parts['user']) && !isset($parts['pass']);
    }

    private static function isoDate(mixed $value): string
    {
        if (is_string($value) && preg_match('/\A\d{4}-\d{2}-\d{2}\z/', $value)) {
            $value .= 'T00:00:00Z';
        }
        if (!is_string($value)
            || !preg_match('/\A\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)\z/', $value)) {
            throw new DomainException('Invalid ISO reference date.');
        }
        $date = DateTimeImmutable::createFromFormat(DATE_ATOM, $value);
        if ($date === false || DateTimeImmutable::getLastErrors() !== false) {
            throw new DomainException('Invalid ISO reference date.');
        }
        return $date->setTimezone(new DateTimeZone('UTC'))->format(DATE_ATOM);
    }
}

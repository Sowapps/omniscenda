<?php

declare(strict_types=1);

namespace App\PrivateV1;

/** What a reader sees of a source title. The stored title, its key and its digest never change. */
final class SourceName
{
    /** A machine-readable deposit is a consulted copy, not a publisher. */
    public static function readableCopy(string $url): ?string
    {
        if (preg_match('~\Ahttps://pmc-oa-opendata\.s3\.amazonaws\.com/(PMC[1-9][0-9]{0,10})\.([1-9][0-9]{0,2})/\1\.\2\.xml\z~D', $url, $found)
            || preg_match('~\Ahttps://www\.ebi\.ac\.uk/europepmc/webservices/rest/(PMC[1-9][0-9]{0,10})/fullTextXML\z~D', $url, $found)) {
            return 'https://pmc.ncbi.nlm.nih.gov/articles/' . $found[1] . '/';
        }
        return null;
    }

    // Names of icons and buttons that earlier readings stored instead of the title of the page.
    private const NOISE = '/\A(?:(?:lock(?:ed)?(?: padlock)?(?: icon)?|search|menu|close|more|home|crest|ticket|download pdf|expand sidebar'
        . '|today logo|follow-youtube[0-9]*|chevron (?:down|up|left|right))|[^\p{L}]{0,3})\z/iu';

    /** @return array{name: string, key: string, date: string, digest: string} */
    public static function split(string $title, string $address = ''): array
    {
        $parts = ['name' => $title, 'key' => '', 'date' => '', 'digest' => ''];
        if (preg_match('/\A(.*?)(?: · |\A)(web-[0-9a-f]{16}|PMC[0-9]+) · ([0-9]{4}-[0-9]{2}-[0-9]{2}) · ([0-9a-f]{64})\z/su', $title, $found) === 1) {
            $parts = ['name' => $found[1], 'key' => $found[2], 'date' => $found[3], 'digest' => $found[4]];
        }
        if (preg_match(self::NOISE, trim($parts['name'])) === 1) {
            $host = preg_match('~\Ahttps?://([a-z0-9.-]+)~i', $address, $found) === 1 ? strtolower($found[1]) : '';
            $parts['name'] = preg_replace('/\Awww\./', '', $host) ?: ($parts['key'] ?: $title);
        }
        return $parts;
    }
}

<?php

declare(strict_types=1);

namespace App\PrivateV1;

final class Languages
{
    private const LOCALE_PATTERN = '/\A([a-z]{2,8}(?:-[a-z]{4})?)((?:-[a-z]{2}|-[0-9]{3})?)(?:-(?:[a-z0-9]{5,8}|[0-9][a-z0-9]{3}))*\z/';

    /**
     * Resolve one field from reviewed variants of the requested revision.
     * Compare tags case-insensitively and preserve the original tags and text.
     * For repeated eligible tags, the first supplied variant wins.
     *
     * @param list<array{lang: string, text: string, revision: int, reviewed: bool}> $variants
     * @return array{text: string, lang: string, requested: string, fallback: bool}|null
     */
    public static function resolve(array $variants, string $requested, int $revision): ?array
    {
        $requestedTag = strtolower($requested);
        if (preg_match(self::LOCALE_PATTERN, $requestedTag, $parts) !== 1 || !array_is_list($variants)) {
            return null;
        }

        // Prefer the same region without variants before dropping the region.
        // Keep any explicit script on both candidates.
        $candidates = array_unique([$requestedTag, $parts[1] . $parts[2], $parts[1], 'en']);
        $eligible = [];
        foreach ($variants as $variant) {
            if (!is_array($variant)
                || ($variant['revision'] ?? null) !== $revision
                || ($variant['reviewed'] ?? null) !== true
                || !is_string($variant['lang'] ?? null)
                || !is_string($variant['text'] ?? null)
                || preg_match('/\S/u', $variant['text']) !== 1) {
                continue;
            }

            $eligible[strtolower($variant['lang'])] ??= $variant;
        }

        foreach ($candidates as $candidate) {
            if (isset($eligible[$candidate])) {
                return [
                    'text' => $eligible[$candidate]['text'],
                    'lang' => $eligible[$candidate]['lang'],
                    'requested' => $requested,
                    'fallback' => $candidate !== $requestedTag,
                ];
            }
        }

        return null;
    }
}

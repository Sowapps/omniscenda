<?php

declare(strict_types=1);

namespace App\PrivateV1;

/**
 * Published subjects that remain to be completed. A mark names one exact revision, so the next edition clears it.
 * It says nothing about the accuracy of the text, starts no work and never hides a page.
 */
final class KnowledgeStatus
{
    public const TO_COMPLETE = 'to-complete';
    private const FILE = '/to-complete.json';
    private const REASONS = ['short'];

    /** @return array<string, string> The reason of each given page whose current revision is marked, by identifier. */
    public static function toComplete(array|PageRows $pages, ?string $file = null): array
    {
        $file ??= InstalledCatalogue::path() . self::FILE;
        $marks = is_file($file) ? json_decode((string)file_get_contents($file), true, 4) : null;
        $reasons = [];
        $lights = $pages instanceof PageRows ? $pages->light() : null;
        foreach (is_array($marks) ? $marks : [] as $id => $mark) {
            $revision = $lights === null ? $pages[$id]['technical']['revision'] ?? null : $lights[$id]['revision'] ?? null;
            if (is_array($mark) && $revision !== null && ($mark['revision'] ?? null) === $revision
                && in_array($mark['reason'] ?? null, self::REASONS, true)) {
                $reasons[$id] = $mark['reason'];
            }
        }
        return $reasons;
    }
}

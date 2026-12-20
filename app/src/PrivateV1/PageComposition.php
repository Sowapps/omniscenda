<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DomainException;

/** Convert a live, reviewed attachment into a document and placement-scoped media. */
final class PageComposition
{
    private const DIMENSIONS = [
        'image/png' => ['width', 'height'],
        'image/jpeg' => ['width', 'height'],
        'application/pdf' => ['pages'],
        'audio/wav' => ['duration_ms'],
        'audio/mpeg' => ['duration_ms'],
        'video/mp4' => ['width', 'height', 'duration_ms'],
    ];
    private const MEDIA_FIELDS = ['mime', 'sha256', 'size', 'dimensions', 'bytes', 'credit', 'license', 'export'];

    public static function present(array $catalog): bool
    {
        foreach ($catalog as $row) {
            if (is_array($row) && array_key_exists('_composition', $row)) {
                return true;
            }
        }
        return false;
    }

    /** The caller passes only admitted rows and their current read-visible subjects. */
    public static function prepare(array $catalog, array $articles, array $holds, string $lang): array
    {
        $compositions = [];
        foreach (array_keys($articles) as $id) {
            $row = $catalog[$id];
            if (!array_key_exists('_composition', $row)) {
                continue;
            }
            $attachment = is_array($row['_composition']) ? $row['_composition'] : [];
            $document = $attachment['document'] ?? null;
            $media = $attachment['media'] ?? null;
            $omissions = $attachment['omissions'] ?? null;
            $entry = ['document' => [], 'figures' => []];
            if (is_array($document) && is_array($media) && is_array($omissions) && array_is_list($omissions)
                && ($document['page_id'] ?? null) === (string) $id && ($document['purpose'] ?? null) === 'article'
                && ($document['subject']['provider'] ?? null) === 'knowledge.record'
                && ($document['subject']['id'] ?? null) === (string) $id) {
                try {
                    PageSchema::validate($document, reviewedMedia: true);
                    $entry['document'] = $document;
                    $denied = array_fill_keys(array_filter(array_column($omissions, 'key'), 'is_string'), true);
                    $entry['figures'] = self::figures($document, $document['body'], $media, $denied, $holds, $lang);
                } catch (DomainException) {
                    // An unavailable reviewed document must not fall through to a generated page.
                    $entry['document'] = [];
                }
            }
            $compositions[$id] = $entry;
        }
        return $compositions;
    }

    private static function figures(
        array $document, array $nodes, array $media, array $denied, array $holds, string $lang
    ): array {
        $figures = [];
        foreach ($nodes as $node) {
            if (isset($node['children'])) {
                $figures += self::figures($document, $node['children'], $media, $denied, $holds, $lang);
            }
            if ($node['kind'] !== 'figure') {
                continue;
            }
            $key = $node['key'];
            $asset = $node['source']['asset_id'];
            $file = $media[$key] ?? null;
            if (isset($denied[$key]) || !empty($holds[$asset]) || !self::validMedia($file)) {
                continue;
            }

            // Whole-rendition pins are implicit in the trusted attachment. Bind the
            // public revision to the exact placement and selected output supplied here.
            $identity = hash('sha256', serialize([
                $document['page_id'], $document['revision'], $node, $file['mime'], $file['sha256'],
                $file['dimensions'], $file['credit'], $file['license'],
            ]));
            $figures[$key] = [
                'url' => "/media/composition/$lang/$identity",
                'asset_id' => $asset,
                'revision' => $identity,
            ] + $file;
        }
        return $figures;
    }

    private static function validMedia(mixed $file): bool
    {
        if (!is_array($file) || count($file) !== count(self::MEDIA_FIELDS)
            || array_diff(self::MEDIA_FIELDS, array_keys($file)) !== []
            || !is_string($file['mime']) || !isset(self::DIMENSIONS[$file['mime']])
            || !is_int($file['size']) || $file['size'] < 1
            || !is_string($file['sha256']) || preg_match('/\A[0-9a-f]{64}\z/', $file['sha256']) !== 1
            || !is_string($file['bytes']) || !is_bool($file['export'])
            || !self::plainText($file['license'], 1024) || preg_match('/\A.{1,256}\z/us', $file['license']) !== 1
            || !is_array($file['credit']) || $file['credit'] === []
            || array_diff_key($file['credit'], ['fr' => true, 'en' => true]) !== []
            || !is_array($file['dimensions'])) {
            return false;
        }
        foreach ($file['credit'] as $text) {
            if (!self::plainText($text, 2048)) {
                return false;
            }
        }
        $dimensions = self::DIMENSIONS[$file['mime']];
        if (count($file['dimensions']) !== count($dimensions)) {
            return false;
        }
        foreach ($dimensions as $dimension) {
            if (!is_int($file['dimensions'][$dimension] ?? null) || $file['dimensions'][$dimension] < 1) {
                return false;
            }
        }

        $bytes = self::bytes($file);
        if ($bytes === null || !class_exists(\finfo::class)) {
            return false;
        }
        $mime = (new \finfo(FILEINFO_MIME_TYPE))->buffer($bytes);
        if ($file['mime'] === 'audio/wav') {
            return in_array($mime, ['audio/wav', 'audio/x-wav', 'audio/vnd.wave'], true);
        }
        if ($mime !== $file['mime']) {
            return false;
        }
        if (str_starts_with($mime, 'image/')) {
            $image = @getimagesizefromstring($bytes);
            return $image !== false && $image[0] === $file['dimensions']['width']
                && $image[1] === $file['dimensions']['height'];
        }
        return true;
    }

    public static function bytes(array $file): ?string
    {
        $bytes = base64_decode($file['bytes'], true);
        return $bytes !== false && strlen($bytes) === $file['size'] && base64_encode($bytes) === $file['bytes']
            && hash_equals($file['sha256'], hash('sha256', $bytes)) ? $bytes : null;
    }

    private static function plainText(mixed $value, int $maximum): bool
    {
        return is_string($value) && strlen($value) <= $maximum
            && preg_match('/[^\p{Z}\s\p{Cf}]/u', $value) === 1
            && preg_match('/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]|<\/?[a-z][^>]*>|<![^>]*>|<\?/i', $value) === 0;
    }
}

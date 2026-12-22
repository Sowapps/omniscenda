<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DomainException;

/** Project reviewed attachments as placement-scoped media. */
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

    public static function validBundledIllustration(array $attachment): bool
    {
        if (!is_string($attachment['asset'] ?? null)
            || preg_match('/\Aos-[a-z0-9]+(?:-[a-z0-9]+)*\z/', $attachment['asset']) !== 1
            || strlen($attachment['asset']) > 64
            || ($attachment['file']['mime'] ?? null) !== 'image/png') {
            return false;
        }
        foreach (['alt', 'caption'] as $field) {
            $values = $attachment[$field] ?? null;
            if (!is_array($values) || count($values) !== 2
                || !self::plainText($values['fr'] ?? null, 2048) || !self::plainText($values['en'] ?? null, 2048)) {
                return false;
            }
        }
        $file = $attachment['file'];
        return is_int($file['size'] ?? null) && $file['size'] <= 16 * 1024 * 1024
            && ($file['dimensions']['width'] ?? PHP_INT_MAX) <= 4096
            && ($file['dimensions']['height'] ?? PHP_INT_MAX) <= 4096
            && self::validMedia($file, bundledPng: true);
    }

    public static function bundled(array $attachments, array $articles, array $holds, string $lang): array
    {
        $figures = [];
        foreach (array_intersect_key($attachments, $articles) as $id => $attachment) {
            $asset = $attachment['asset'];
            if ($articles[$id]['revision'] !== $attachment['revision'] || !empty($holds[$asset])) {
                continue;
            }
            $node = [
                'key' => 'bundled-illustration', 'kind' => 'figure', 'required' => false,
                'source' => ['provider' => 'media.asset', 'asset_id' => $asset],
                'select' => ['rendition' => 'responsive_image'],
                'display' => ['alt' => $attachment['alt'], 'caption' => $attachment['caption']],
            ];
            $figures[$id] = [
                'node' => $node,
                'file' => self::placement($id, $attachment['revision'], $node, $attachment['file'], $lang,
                    $attachment['issuedDigest']),
            ];
        }
        return $figures;
    }

    /** Existing edition grants select the URLs. Never grant a placement from this map alone. */
    public static function issuedFiles(array $bundle, string $lang): array
    {
        $items = $articles = [];
        foreach ($bundle as $id => $entry) {
            if (isset($entry['illustration'])) {
                $items[$id] = $entry['illustration'];
                $articles[$id] = $entry['article'];
            }
        }
        $files = [];
        foreach (self::bundled($items, $articles, [], $lang) as $figure) {
            $files[$figure['file']['url']] = $figure['file'];
        }
        return $files;
    }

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

            $figures[$key] = self::placement($document['page_id'], $document['revision'], $node, $file, $lang);
        }
        return $figures;
    }

    private static function placement(
        string $id, int $revision, array $node, array $file, string $lang, ?string $issuedDigest = null,
    ): array {
        $binding = [$id, $revision, $node, $file['mime'], $file['sha256'],
            $file['dimensions'], $file['credit'], $file['license']];
        if ($issuedDigest !== null) {
            $binding[] = $issuedDigest;
        }
        $identity = hash('sha256', serialize($binding));
        return [
            'url' => "/media/composition/$lang/$identity",
            'asset_id' => $node['source']['asset_id'],
            'revision' => $identity,
        ] + $file;
    }

    /** Static, non-interlaced, 8-bit PNGs with no metadata or palette. */
    private static function completePng(string $bytes): bool
    {
        $end = strlen($bytes);
        if ($end < 45 || substr($bytes, 0, 8) !== "\x89PNG\r\n\x1a\n") {
            return false;
        }
        $offset = 8;
        $data = '';
        $stride = $height = 0;
        while ($offset <= $end - 12) {
            $length = unpack('N', $bytes, $offset)[1];
            if ($length > $end - $offset - 12) {
                return false;
            }
            $type = substr($bytes, $offset + 4, 4);
            $payload = substr($bytes, $offset + 4, $length + 4);
            if (hash('crc32b', $payload, true) !== substr($bytes, $offset + $length + 8, 4)) {
                return false;
            }
            $offset += $length + 12;
            if ($stride === 0) {
                if ($type !== 'IHDR' || $length !== 13 || substr($payload, 14) !== "\0\0\0"
                    || ord($payload[12]) !== 8) {
                    return false;
                }
                $channels = [0=>1, 2=>3, 4=>2, 6=>4][ord($payload[13])] ?? 0;
                ['width'=>$width, 'height'=>$height] = unpack('Nwidth/Nheight', $payload, 4);
                $stride = 1 + $width * $channels;
                if (!$channels || !$width || !$height || $width > 4096 || $height > 4096
                    || $stride * $height > 16 * 1024 * 1024) {
                    return false;
                }
            } elseif ($type === 'IDAT') {
                $data .= substr($payload, 4);
            } elseif ($type === 'IEND' && !$length && $offset === $end && $data !== '') {
                $rows = @gzuncompress($data, $stride * $height);
                if ($rows === false || strlen($rows) !== $stride * $height) {
                    return false;
                }
                for ($i = 0; $i < strlen($rows); $i += $stride) {
                    if (ord($rows[$i]) > 4) {
                        return false;
                    }
                }
                return true;
            } else {
                return false;
            }
        }
        return false;
    }

    private static function validMedia(mixed $file, bool $bundledPng = false): bool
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
                && $image[1] === $file['dimensions']['height'] && (!$bundledPng || self::completePng($bytes));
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

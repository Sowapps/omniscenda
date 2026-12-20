<?php

declare(strict_types=1);

namespace App\PrivateV1;

use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;

/**
 * Visitor and package access to built-in fixtures and reviewed placements.
 *
 * A guide can place guide-citation directly through media.asset. An article can use
 * the same asset or resolve its explicit illustrated_by edge from media-demo-article
 * through knowledge.related_media. Placement alternatives and captions are separate
 * from the asset credit and evidence.
 *
 * Supply only trusted catalogue data and bind _media_subject_id and any
 * _media_placement_rights after authoring validation. Packages resolve for export
 * before reading bytes with the current catalogue. Route /media through response()
 * after the visitor-wide access check.
 */
final class PageMedia
{
    private const RIGHTS = ['withdrawn' => false, 'expires_at' => null, 'display' => true,
        'download' => true, 'transform' => false, 'redistribute' => true];
    private const DISPLAY_ONLY = ['download' => false, 'redistribute' => false] + self::RIGHTS;

    public static function assets(string $lang): array
    {
        $credit = ['fr' => 'Universal Knowledge — illustration originale',
            'en' => 'Universal Knowledge — original illustration'];
        $common = [
            'revision' => PageMediaSource::REVISION,
            'lang' => $lang,
            'rights_evidence' => 'P05-MEDIA #244, original fixtures for the private prototype',
            'credit_rights' => self::RIGHTS,
        ];

        return [
            'guide-citation' => $common + [
                'origin' => 'Original diagram for the reading guide',
                'rights' => self::RIGHTS,
                'credit' => $credit,
                'alt' => [
                    'fr' => 'Une flèche relie le renvoi 1 de l’article à la source 1.',
                    'en' => 'An arrow connects reference 1 in the article to source 1.',
                ],
                'caption' => ['fr' => 'Exemple de renvoi', 'en' => 'Example reference'],
                'relations' => [[
                    'subject_id' => 'media-demo-article',
                    'kind' => 'illustrated_by',
                    'asset_id' => 'guide-citation',
                    'revision' => PageMediaSource::REVISION,
                    'evidence' => 'Original demonstration of the reference-to-source process',
                ]],
                'renditions' => ['responsive_image' => [
                    'mime' => 'image/png',
                    'size' => 48295,
                    'sha256' => '8b6c83fcd9ecf83257ff2612577c23ff78b8580f0586f3fadec581ddafc8ad39',
                    'width' => 480,
                    'height' => 200,
                    'derived_from' => null,
                    'rights' => self::RIGHTS,
                ]],
            ],
            'guide-tones' => $common + [
                'origin' => 'Original PCM triangle waves for the reading guide',
                'rights' => self::DISPLAY_ONLY,
                'credit' => [
                    'fr' => 'Universal Knowledge — son de synthèse original',
                    'en' => 'Universal Knowledge — original synthetic audio',
                ],
                'alt' => ['fr' => 'Deux sons de hauteur différente', 'en' => 'Two tones of different pitches'],
                'caption' => ['fr' => 'Exemple sonore synthétique', 'en' => 'Synthetic audio example'],
                'transcript' => [
                    'fr' => '0,00–0,25 s : son grave. 0,25–0,45 s : silence. 0,45–0,70 s : son plus aigu.',
                    'en' => '0.00–0.25 s: lower tone. 0.25–0.45 s: silence. 0.45–0.70 s: higher tone.',
                ],
                'transcript_rights' => self::RIGHTS,
                'renditions' => ['audio' => [
                    'mime' => 'audio/wav',
                    'size' => 22444,
                    'sha256' => 'e18ae74d95334e38b650b30c8965420348ae85a01a3c2c72189758c927e8baeb',
                    'duration_ms' => 700,
                    'derived_from' => null,
                    'rights' => self::DISPLAY_ONLY,
                ]],
            ],
        ];
    }

    public static function resolve(array $assets, array $node, string $lang, bool $export): ?array
    {
        $source = $node['source'] ?? null;
        $select = $node['select'] ?? [];
        $display = $node['display'] ?? [];
        if (($node['kind'] ?? null) !== 'figure' || !is_array($source) || !is_array($select)
            || !is_array($display) || array_diff_key($select, ['rendition' => true]) !== []
            || array_key_exists('fragment', $source) || array_key_exists('fragment', $node)) {
            return null;
        }

        $id = $source['asset_id'] ?? null;
        $type = $select['rendition'] ?? null;
        if (!is_string($id) || !is_string($type)) {
            return null;
        }

        $asset = $assets[$id] ?? null;
        $revision = $asset['revision'] ?? null;
        if (!is_int($revision) || ($source['revision'] ?? $revision) !== $revision) {
            return null;
        }
        $provider = $source['provider'] ?? null;
        if ($provider !== 'media.asset' && ($provider !== 'knowledge.related_media'
            || !self::hasRelation($asset, $source, $node['_media_subject_id'] ?? null, $id, $revision))) {
            return null;
        }
        if (array_key_exists('_media_placement_rights', $node)
            && !self::allows($node['_media_placement_rights'], $export, time())) {
            return null;
        }

        $url = "/media/$id/$revision/$type";
        $media = self::load($assets, $url, $export, $lang);
        if ($media === null) {
            return null;
        }

        $baseAlt = self::localized($asset['alt'] ?? null, $lang);
        $baseCaption = self::localized($asset['caption'] ?? null, $lang);
        $alt = self::localized($display['alt'] ?? null, $lang) ?? $baseAlt;
        $caption = self::localized($display['caption'] ?? null, $lang) ?? $baseCaption;
        $role = $display['role'] ?? null;
        if ($role !== null && $role !== 'informative' && $role !== 'decorative') {
            return null;
        }
        $isDecorative = $role === 'decorative';
        if ($isDecorative && $media['rendition']['mime'] !== 'image/png') {
            return null;
        }
        if (!$isDecorative && $alt === null) {
            return null;
        }

        $result = [
            'asset_id' => $id,
            'revision' => $revision,
            'url' => $url,
            'mime' => $media['rendition']['mime'],
            'alt' => $isDecorative ? '' : $alt['text'],
            'caption' => $caption['text'] ?? '',
            'credit' => $media['credit']['text'],
            'languages' => ['alt' => $isDecorative ? null : $alt['lang'],
                'caption' => $caption['lang'] ?? null, 'credit' => $media['credit']['lang']],
        ];
        if ($media['transcript'] !== null) {
            $result['transcript'] = $media['transcript']['text'];
            $result['languages']['transcript'] = $media['transcript']['lang'];
        }

        return $result + array_intersect_key($media['rendition'], array_flip(['width', 'height', 'duration_ms']));
    }

    public static function reviewedPlacement(array $file, array $display, string $lang): ?array
    {
        $alt = self::localized($display['alt'] ?? null, $lang, reviewed: true);
        $caption = self::localized($display['caption'] ?? null, $lang, reviewed: true);
        $credit = self::localized($file['credit'], $lang, reviewed: true);
        $decorative = ($display['role'] ?? 'informative') === 'decorative';
        if ($credit === null || ($decorative ? !str_starts_with($file['mime'], 'image/') : $alt === null)) {
            return null;
        }
        return array_intersect_key($file, array_flip(['asset_id', 'revision', 'url', 'mime', 'sha256', 'size',
            'dimensions', 'license'])) + [
            'alt' => $decorative ? '' : $alt['text'],
            'caption' => $caption['text'] ?? '',
            'credit' => $credit['text'],
            'languages' => ['alt' => $decorative ? null : $alt['lang'],
                'caption' => $caption['lang'] ?? null, 'credit' => $credit['lang']],
        ];
    }

    public static function response(array $assets, string $path, Request $r): Response
    {
        $method = $r->getRealMethod();
        if ($method !== 'GET' && $method !== 'HEAD') {
            return self::http('', 405, ['Allow' => 'GET, HEAD']);
        }

        $media = self::load($assets, $path, false);
        if ($media === null) {
            return self::http('', 404);
        }

        $bytes = $media['bytes'];
        $size = strlen($bytes);
        $headers = ['Content-Type' => $media['rendition']['mime'], 'Accept-Ranges' => 'bytes',
            'Content-Length' => (string) $size];

        if ($media['rendition']['mime'] === 'application/pdf') {
            $headers['Content-Disposition'] = 'inline; filename="figure.pdf"';
        }

        if ($method === 'HEAD') {
            return self::http('', 200, $headers);
        }

        // Without a validator, an If-Range request must get the complete rendition.
        $ranges = $r->headers->all('range');
        if ($ranges === [] || $r->headers->has('if-range')) {
            return self::http($bytes, 200, $headers);
        }
        $range = implode(',', $ranges);
        if (preg_match('/\A[a-z0-9!#$%&\x27*+.^_`|~-]+=/i', $range) === 1
            && strncasecmp($range, 'bytes=', 6) !== 0) {
            return self::http($bytes, 200, $headers);
        }

        $slice = self::byteRange($range, $size);
        if ($slice === null) {
            return self::http('', 416, ['Content-Range' => "bytes */$size", 'Content-Length' => '0',
                'Accept-Ranges' => 'bytes']);
        }
        [$first, $last] = $slice;
        $length = $last - $first + 1;
        $headers['Content-Range'] = "bytes $first-$last/$size";
        $headers['Content-Length'] = (string) $length;
        return self::http(substr($bytes, $first, $length), 206, $headers);
    }

    public static function bytes(array $assets, string $url): ?string
    {
        return self::load($assets, $url, true)['bytes'] ?? null;
    }

    private static function hasRelation(array $asset, array $source, mixed $subject, string $id, int $revision): bool
    {
        $relations = $asset['relations'] ?? null;
        if (!is_string($subject) || $subject === '' || !is_string($source['relation'] ?? null)
            || !is_array($relations)) {
            return false;
        }
        $matches = 0;
        foreach ($relations as $edge) {
            if (is_array($edge) && ($edge['subject_id'] ?? null) === $subject
                && ($edge['direction'] ?? 'outgoing') === ($source['direction'] ?? 'outgoing')
                && ($edge['kind'] ?? null) === $source['relation'] && ($edge['asset_id'] ?? null) === $id
                && ($edge['revision'] ?? null) === $revision && self::hasText($edge['evidence'] ?? null)) {
                $matches++;
            }
        }
        return $matches === 1;
    }

    private static function load(array $assets, string $url, bool $export, ?string $lang = null): ?array
    {
        if (str_starts_with($url, '/media/composition/')) {
            $file = $assets[$url] ?? null;
            if ($file === null || ($export && !$file['export'])) {
                return null;
            }
            $bytes = PageComposition::bytes($file);
            return $bytes === null ? null : ['rendition' => $file, 'bytes' => $bytes];
        }

        $pattern = '~\A/media/([a-z0-9][a-z0-9-]{0,63})/([1-9][0-9]{0,18})/([a-z0-9][a-z0-9_-]{0,63})\z~';
        if (preg_match($pattern, $url, $parts) !== 1) {
            return null;
        }
        [, $id, $revision, $type] = $parts;
        $asset = $assets[$id] ?? null;
        $rendition = $asset['renditions'][$type] ?? null;
        if (!is_array($asset) || !is_int($asset['revision'] ?? null) || (string) $asset['revision'] !== $revision
            || !is_array($rendition) || !self::hasText($asset['rights_evidence'] ?? null)) {
            return null;
        }
        $lang ??= $asset['lang'] ?? 'en';
        if (!is_string($lang)) {
            return null;
        }

        $now = time();
        $credit = self::localized($asset['credit'] ?? null, $lang);
        if ($credit === null || !self::allows($asset['rights'] ?? null, $export, $now)
            || !self::allows($rendition['rights'] ?? null, $export, $now)
            || !self::allows($asset['credit_rights'] ?? null, $export, $now, true)) {
            return null;
        }

        $transcript = null;
        if (($rendition['mime'] ?? null) === 'audio/wav') {
            $transcript = self::localized($asset['transcript'] ?? null, $lang);
            if ($transcript === null || !self::allows($asset['transcript_rights'] ?? null, $export, $now, true)) {
                return null;
            }
        }

        $generated = PageMediaSource::render($id, $asset['revision'], $type);
        if ($generated === null || $generated['mime'] !== ($rendition['mime'] ?? null)
            || $generated['size'] !== ($rendition['size'] ?? null)
            || $generated['sha256'] !== ($rendition['sha256'] ?? null)) {
            return null;
        }

        return ['rendition' => $rendition, 'bytes' => $generated['bytes'], 'credit' => $credit, 'transcript' => $transcript];
    }

    private static function allows(mixed $rights, bool $export, int $now, bool $text = false): bool
    {
        if (!is_array($rights) || ($rights['withdrawn'] ?? null) !== false || ($rights['display'] ?? null) !== true
            || !array_key_exists('expires_at', $rights)) {
            return false;
        }
        $expires = $rights['expires_at'];
        if ($expires !== null && (!is_int($expires) || $expires <= $now)) {
            return false;
        }
        return !$export || (($rights['redistribute'] ?? null) === true
            && ($text || ($rights['download'] ?? null) === true));
    }

    private static function localized(mixed $map, string $lang, bool $reviewed = false): ?array
    {
        if (!is_array($map) || !in_array($lang, ['fr', 'en'], true)) {
            return null;
        }
        foreach (array_unique($reviewed ? [$lang, 'en', 'fr'] : [$lang, 'en']) as $candidate) {
            $text = $map[$candidate] ?? null;
            if ($reviewed ? is_string($text) : self::hasText($text)) {
                return ['text' => $text, 'lang' => $candidate];
            }
        }
        return null;
    }

    private static function hasText(mixed $value): bool
    {
        return is_string($value) && preg_match('/[\p{L}\p{N}]/u', $value) === 1;
    }

    private static function byteRange(string $header, int $size): ?array
    {
        if (strlen($header) > 1024 || preg_match('/\Abytes=([0-9]*)-([0-9]*)\z/i', $header, $match) !== 1) {
            return null;
        }
        [, $start, $end] = $match;
        // PHP saturates unsigned decimal strings at PHP_INT_MAX, above any generated length.
        if ($start === '') {
            $suffix = (int) $end;
            return $suffix > 0 ? [max(0, $size - $suffix), $size - 1] : null;
        }
        $first = (int) $start;
        $last = $end === '' ? $size - 1 : min((int) $end, $size - 1);
        return $first <= $last ? [$first, $last] : null;
    }

    private static function http(string $body, int $status, array $headers = []): Response
    {
        return new Response($body, $status, $headers + [
            'Cache-Control' => 'no-store',
            'X-Content-Type-Options' => 'nosniff',
        ]);
    }
}

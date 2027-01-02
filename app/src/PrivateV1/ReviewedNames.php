<?php

declare(strict_types=1);

namespace App\PrivateV1;

/** Portable naming evidence, using only the fields allowed in this projection. */
final class ReviewedNames
{
    private static function data(): array
    {
        static $data;
        return $data ??= json_decode(file_get_contents(__DIR__.'/reviewed-names.json'), true, 12, JSON_THROW_ON_ERROR);
    }

    public static function broad(string $type): bool
    {
        return in_array($type, ['Mathématiques', 'Optique', 'Culture et arts'], true);
    }

    public static function group(array $row): string
    {
        if (!self::broad($row['type'] ?? '') || !isset($row['id']) || !class_exists(SubjectNavigation::class)) {
            return '';
        }
        $item = SubjectNavigation::row((string)$row['id']);
        return ($item['title'] ?? null) === $row['title'] ? ($item['group'] ?? '') : '';
    }

    /** Do not depend on installation IDs, source IDs, import order or unrelated edits. */
    public static function key(array $row): ?string
    {
        $type = $row['type'] ?? '';
        if (!is_string($type) || !is_string($row['title'] ?? null)) {
            return null;
        }
        if (self::broad($type)) {
            $proof = $row['_publicGroup'] ?? self::group($row);
            if (!is_string($proof) || $proof === '') {
                return null;
            }
        } elseif ($type === 'Article') {
            if (empty($row['_leadRefs']) || !is_array($row['_leadRefs']) || !is_string($row['lead'] ?? null)) {
                return null;
            }
            $proof = mb_substr($row['lead'], 0, 320);
            if (trim($proof) === '') {
                return null;
            }
        } else {
            $proof = null;
            foreach ($row['facts'] ?? [] as $fact) {
                if (($fact['id'] ?? null) !== 'measure') {
                    continue;
                }
                if ($proof !== null || isset($fact['target']) || ($fact['status'] ?? '') !== 'documented'
                    || empty($fact['refs']) || !is_array($fact['refs'])) {
                    return null;
                }
                $proof = [$fact['label'] ?? '', $fact['value'] ?? ''];
            }
            if ($proof === null) {
                return null;
            }
        }
        return hash('sha256', json_encode([$row['title'], $type, $proof], JSON_THROW_ON_ERROR));
    }

    public static function binding(array $row): ?string
    {
        $key = self::key($row);
        return $key === null ? null : (self::data()['bindings'][$key] ?? null);
    }

    /** Specific public types need no measured fact, which a reader may not export. */
    public static function titleKey(array $row): ?string
    {
        $type = $row['type'] ?? null;
        if (!is_string($type) || !is_string($row['title'] ?? null) || trim($type) === '') {
            return null;
        }
        return $type === 'Article' || self::broad($type) ? self::key($row)
            : hash('sha256', json_encode([$row['title'], $type], JSON_THROW_ON_ERROR));
    }

    public static function validTitle(mixed $value): bool
    {
        return is_string($value) && trim($value) === $value && mb_strlen($value) <= 160
            && preg_match('/[\p{L}\p{N}]/u', $value) === 1 && !str_contains($value, '\\')
            && preg_match('~[\p{C}\p{Zl}\p{Zp}/<>]|(?:article|subject)-[a-f0-9]{24}~iu', $value) === 0;
    }

    public static function englishTitle(array $row): ?string
    {
        $key = self::titleKey($row);
        $value = $key === null ? null : (self::data()['titles'][$key] ?? null);
        return self::validTitle($value) ? $value : null;
    }

    /** A public navigation label never supplies or translates editorial prose. */
    public static function acquired(array $row): ?array
    {
        if (($row['type'] ?? null) !== 'Article' || empty($row['_leadRefs']) || !is_array($row['_leadRefs'])
            || !is_string($row['title'] ?? null) || !is_string($row['lead'] ?? null) || trim($row['lead']) === ''
            || !isset($row['id']) || !class_exists(SubjectNavigation::class)) {
            return null;
        }
        $item = SubjectNavigation::row((string)$row['id']);
        $labels = $item['naming'] ?? null;
        if (!is_array($labels) || ($item['title'] ?? null) !== $row['title']
            || ($labels['proof'] ?? null) !== hash('sha256', $row['title']."\n".mb_substr($row['lead'], 0, 320))) {
            return null;
        }
        foreach (['title','fr','en'] as $name) {
            $value = $labels[$name] ?? null;
            if (!self::validTitle($value) || ($name !== 'title' && (mb_strlen($value)>63
                || !preg_match('/\p{L}/u', $value) || $value !== mb_strtolower($value)
                || in_array($value, ['article','subject','sujet','unknown','inconnu'], true)))) {
                return null;
            }
        }
        return $labels;
    }

    /** Return both labels when the English spelling has a unique French meaning. */
    public static function pair(string $type, string $language): ?array
    {
        $key = mb_strtolower($type);
        $english = self::english($key);
        if ($english !== null) {
            return [$key, $english];
        }
        static $reverse;
        if ($reverse === null) {
            $reverse = [];
            foreach (self::data()['types'] as $fr=>$en) {
                $reverse[$en][] = $fr;
            }
        }
        $choices = $reverse[$key] ?? [];
        if (count($choices) === 1) {
            return [$choices[0], $key];
        }
        return $choices && $language === 'en' ? [$key, $key] : null;
    }

    public static function english(string $type): ?string
    {
        return self::data()['types'][mb_strtolower($type)] ?? null;
    }

    /** Return a complete short name only when documented for the same subject and type. */
    public static function compact(array $row, string $type, string $lang, bool $oversized = false): ?string
    {
        $title = $row['title'] ?? '';
        if (!is_string($title)) {
            return null;
        }
        $pair = self::pair($type, $lang);
        $long = $oversized || mb_strlen($title) + mb_strlen($pair[$lang === 'fr' ? 0 : 1] ?? $type) >= 64;
        $names = [];
        foreach ($long ? ($row['facts'] ?? []) : [] as $fact) {
            if (($fact['id'] ?? '') !== 'identity.short-name') {
                continue;
            }
            if (array_key_exists('target', $fact) || ($fact['status'] ?? '') !== 'documented'
                || !is_array($fact['refs'] ?? null) || !$fact['refs'] || !is_string($fact['value'] ?? null)
                || !preg_match('/\A[\p{L}\p{N}][\p{M}\p{L}\p{N} +#\x27’-]{0,62}\z/u', $fact['value'])) {
                return null;
            }
            $names[$fact['value']] = true;
        }
        $type = mb_strtolower($type);
        if (in_array($type, ['norme internet', 'spécification internet', 'internet standard', 'internet specification'], true)
            && preg_match('/\ARFC ([1-9][0-9]{0,7}) (?:— (?=\p{L})|(?=\p{Lu}))(.*)\z/u', $title, $number)
            && !preg_match('~RFC|\p{N}~iu', preg_replace('~\bHTTP/(?:1\.[01]|2|3)\b~u', '', $number[2]))) {
            return 'RFC '.$number[1];
        }
        if ($names) {
            return count($names) === 1 ? (string)array_key_first($names) : null;
        }
        static $reviewed;
        $reviewed ??= json_decode(file_get_contents(__DIR__.'/reviewed-short.json'), true, 6, JSON_THROW_ON_ERROR);
        $item = $reviewed[$title] ?? null;
        return $item && $item[0] === $type ? $item[$lang === 'fr' ? 1 : 2] : null;
    }

    public static function municipalities(array $row): array
    {
        $codes = [];
        foreach ($row['sources'] ?? [] as $source) {
            foreach (['url', 'locator'] as $field) {
                $url = $source[$field] ?? '';
                if (!is_string($url) || !preg_match('~\Ahttps://www\.banatic\.interieur\.gouv\.fr/commune/([0-9]{5}|2[AB][0-9]{3})-([^/?#]+)/*\z~', $url, $found)) {
                    continue;
                }
                $title = $row['title'] ?? '';
                if (!is_string($title) || mb_strtolower(rawurldecode($found[2])) !== mb_strtolower(str_replace(' ', '-', $title))) {
                    continue;
                }
                $codes[] = $found[1];
            }
        }
        sort($codes);
        return array_values(array_unique($codes));
    }
}

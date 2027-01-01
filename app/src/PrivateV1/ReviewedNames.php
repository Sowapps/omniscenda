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

    /** Preserve only public, same-name official identifiers through the lightweight preparation pass. */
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

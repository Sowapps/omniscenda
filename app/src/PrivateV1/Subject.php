<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DomainException;
use Normalizer;

final class Subject
{
    private const ID_PATTERN = '/\A[A-Za-z0-9-]{1,64}\z/';

    public static function slug(string $title, string $id): string
    {
        if (preg_match(self::ID_PATTERN, $id) !== 1) {
            throw new DomainException('Invalid subject ID.');
        }

        $normalized = Normalizer::normalize($title);
        if ($normalized === false) {
            throw new DomainException('Invalid UTF-8 subject title.');
        }
        $words = preg_replace('/[^\p{L}\p{M}\p{N}]+/u', '-', mb_strtolower($normalized, 'UTF-8'));
        if ($words === null) {
            throw new DomainException('Cannot generate the subject slug.');
        }
        $prefix = trim($words, '-');

        // The delimiter cannot occur in the prefix. Hex preserves each case-sensitive ID byte.
        return ($prefix === '' ? 'subject' : $prefix) . '--' . bin2hex($id);
    }

    /** @return array<array-key, array> Articles keyed by their opaque IDs. */
    public static function index(array $articles): array
    {
        $index = [];
        $slugs = [];
        foreach ($articles as $article) {
            if (!is_array($article)) {
                throw new DomainException('Invalid subject article.');
            }
            $id = $article['id'] ?? null;
            $slug = $article['slug'] ?? null;
            if (!is_string($id) || preg_match(self::ID_PATTERN, $id) !== 1) {
                throw new DomainException('Invalid subject ID.');
            }
            if (!is_string($slug) || $slug === '') {
                throw new DomainException('Invalid subject slug.');
            }
            if (isset($index[$id])) {
                throw new DomainException('Duplicate subject ID.');
            }
            if (isset($slugs[$slug])) {
                throw new DomainException('Duplicate subject slug.');
            }

            $index[$id] = $article;
            $slugs[$slug] = true;
        }

        return $index;
    }

    /** A supplied slug must match the current article for the requested ID. */
    public static function resolve(array $index, string $id, ?string $slug = null): ?array
    {
        $article = $index[$id] ?? null;
        if (!is_array($article) || ($article['id'] ?? null) !== $id) {
            return null;
        }
        if ($slug !== null && ($article['slug'] ?? null) !== $slug) {
            return null;
        }

        return $article;
    }
}

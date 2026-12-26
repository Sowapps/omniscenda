<?php

declare(strict_types=1);

namespace App\PrivateV1;

/**
 * The records that can change how one revision reads: the subjects it links to, those that link to it, any that share
 * an address with one of them, and those whose admission they require. Projecting the whole catalogue for each revision
 * made a reading grow with the square of the catalogue.
 */
final class Neighbours
{
    private array $slugs = [];
    private array $incoming = [];

    public function __construct(private readonly array $catalog)
    {
        foreach ($catalog as $key => $row) {
            if (is_string($row['slug'] ?? null)) {
                $this->slugs[$row['slug']][] = $key;
            }
            foreach (self::targets($row) as $target) {
                $this->incoming[$target][] = $key;
            }
        }
    }

    /** The catalogue in its order, limited to what the given revisions of one subject need. The last revision is its head. */
    public function of(string $id, array ...$revisions): array
    {
        $near = $this->incoming[$id] ?? [];
        $addresses = [];
        foreach ($revisions as $row) {
            array_push($near, ...self::targets($row));
            $addresses[] = $row['slug'] ?? null;
        }
        foreach ($near as $key) {
            $addresses[] = $this->catalog[$key]['slug'] ?? null;
        }
        foreach (array_filter($addresses, 'is_string') as $slug) {
            array_push($near, ...($this->slugs[$slug] ?? []));
        }
        $keys = [$id => true];
        for (; $near !== []; $near = $required) {
            $required = [];
            foreach ($near as $key) {
                if (!isset($keys[$key])) {
                    $keys[$key] = true;
                    $needs = $this->catalog[$key]['admission']['requires'] ?? null;
                    if (is_string($needs)) {
                        $required[] = $needs;
                    }
                }
            }
        }
        foreach ($revisions as $row) {
            $needs = $row['admission']['requires'] ?? null;
            while (is_string($needs) && !isset($keys[$needs])) {
                $keys[$needs] = true;
                $needs = $this->catalog[$needs]['admission']['requires'] ?? null;
            }
        }
        return array_replace(array_intersect_key($this->catalog, $keys), [$id => $revisions[array_key_last($revisions)]]);
    }

    private static function targets(mixed $row): array
    {
        $relations = is_array($row) && is_array($row['relations'] ?? null) ? $row['relations'] : [];
        return array_values(array_filter(array_column($relations, 'target'), 'is_string'));
    }
}

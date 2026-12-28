<?php

declare(strict_types=1);

namespace App\PrivateV1;

use RuntimeException;

/**
 * The prepared pages of one language in one private file. A visit opens the parts it needs and never the whole catalogue:
 * a page, or a section such as the addresses. Reading and export share the parts that are the same.
 *
 * Seen as an array, it gives the library of a page: `pages`, `urls`, `registry` and so on.
 *
 * @implements \ArrayAccess<string, mixed>
 */
final class PageShelf implements \ArrayAccess
{
    public const MAGIC = "omniscenda pages 1\n";
    private const FOOTER = 73;
    /** Sections that name subjects by their identifier. A subject that left the catalogue leaves them at once. */
    private const BY_SUBJECT = ['urls', 'markdown'];

    private array $sections = [];
    private array $kept = [];
    private array $gone = [];
    /** The editorial decisions of this visit. They are part of what the pages were prepared from. */
    public array $applied = [];
    /** Where this shelf stands, when it is kept. */
    public ?string $path = null;

    /** @param resource $stream */
    private function __construct(private $stream, private readonly array $index, private readonly string $view)
    {
    }

    /** @param resource $stream An open private file. Null when it is not a complete shelf. */
    public static function open($stream, bool $export): ?self
    {
        $size = fstat($stream)['size'] ?? 0;
        if ($size < strlen(self::MAGIC) + self::FOOTER || self::bytes($stream, 0, strlen(self::MAGIC)) !== self::MAGIC) {
            return null;
        }
        $footer = self::bytes($stream, $size - self::FOOTER, self::FOOTER);
        if (preg_match('/\A([0-9]{20}) ([0-9]{18}) ([0-9a-f]{32})\n\z/', $footer, $found) !== 1
            || (int)$found[1] + (int)$found[2] !== $size - self::FOOTER) {
            return null;
        }
        $index = self::value($stream, (int)$found[1] . ',' . (int)$found[2] . ',' . $found[3]);
        return is_array($index) && is_array($index['meta'] ?? null) && is_array($index['sections'] ?? null)
            ? new self($stream, $index, $export ? 'export' : 'read') : null;
    }

    public static function footer(int $at, int $length, string $digest): string
    {
        return sprintf("%020d %018d %s\n", $at, $length, $digest);
    }

    /** The other use of the same pages. */
    public function for(bool $export): self
    {
        $other = new self($this->stream, $this->index, $export ? 'export' : 'read');
        $other->gone = $this->gone;
        $other->applied = $this->applied;
        $other->path = $this->path;
        return $other;
    }

    public function meta(string $name): mixed
    {
        return $this->index['meta'][$name] ?? null;
    }

    /** Subjects that the present catalogue no longer holds. They are closed before the next preparation. */
    public function without(array $ids): self
    {
        $this->gone = array_fill_keys($ids, true);
        $this->sections = $this->kept = [];
        return $this;
    }

    /** @return list<string> */
    public function withdrawn(): array
    {
        return array_map('strval', array_keys($this->gone));
    }

    public function removed(string $id): bool
    {
        return isset($this->gone[$id]);
    }

    /** One part kept for one key, such as a page. Null when there is none. */
    public function part(string $kind, string $key): mixed
    {
        $place = $this->section("$kind places")[$key] ?? null;
        return $place === null || isset($this->gone[$key]) ? null : self::value($this->stream, $place) ?? throw $this->damaged();
    }

    /** The next visit prepares the pages again. */
    private function damaged(): RuntimeException
    {
        if ($this->path !== null) {
            @unlink($this->path);
        }
        return new RuntimeException('The prepared pages are damaged.');
    }

    /** The bytes of a part as they were written, proved again. */
    public function packed(string $kind, string $key): ?string
    {
        $place = $this->section("$kind places")[$key] ?? null;
        if ($place === null) {
            return null;
        }
        [$at, $length, $digest] = explode(',', $place);
        $packed = self::bytes($this->stream, (int)$at, (int)$length);
        return hash_equals($digest, hash(PageEdition::SEAL, $packed)) ? $packed : throw $this->damaged();
    }

    /** One source with the subjects that cite it. A subject that left the catalogue is no longer among them. */
    public function source(string $key): ?array
    {
        $source = null;
        foreach (explode(' ', trim($this->part('cited', substr($key, 0, 2))[$key] ?? '')) as $id) {
            $record = $this->part('about', $id)['citations'][$key] ?? null;
            if ($record !== null) {
                $source = $source === null ? $record : ReadingSource::join($source, $record);
            }
        }
        return $source;
    }

    /** @return list<string> Every source that these pages cite. */
    public function sources(): array
    {
        $keys = [];
        foreach ($this->keys('cited') as $head) {
            array_push($keys, ...array_map('strval', array_keys($this->part('cited', $head) ?? [])));
        }
        sort($keys, SORT_STRING);
        return $keys;
    }

    /** What the page of a subject opens outside itself: its address in the other language, its exports and its sources. */
    public function about(string $id): array
    {
        $about = $this->part('about', $id) ?? [];
        return isset($about['described']) ? $about + ['translation'=>[$this->section('other urls')[$id], $about['described']]] : $about;
    }

    /** The source that a citation names. The subject stands at its head. */
    public function sourceKey(string $citation): ?string
    {
        return $this->about(rawurldecode(explode(':', $citation, 2)[0]))['keys'][$citation] ?? null;
    }

    /** @return list<string> */
    public function keys(string $kind): array
    {
        $keys = array_map('strval', array_keys($this->section("$kind places")));
        return $this->gone === [] ? $keys : array_values(array_filter($keys, fn(string $key): bool => !isset($this->gone[$key])));
    }

    public function section(string $name): array
    {
        if (!isset($this->sections[$name])) {
            $place = $this->index['sections'][$name] ?? null;
            $value = $place === null ? [] : self::value($this->stream, $place) ?? throw $this->damaged();
            $this->sections[$name] = $this->gone !== [] && in_array(explode(' ', $name)[1] ?? '', self::BY_SUBJECT, true)
                ? array_diff_key($value, $this->gone) : $value;
        }
        return $this->sections[$name];
    }

    public function offsetExists(mixed $offset): bool
    {
        return isset($this->kept[$offset]) || in_array($offset, ['pages', 'extracts', 'edition'], true)
            || isset($this->index['sections'][$this->view . ' ' . $offset]);
    }

    public function offsetGet(mixed $offset): mixed
    {
        return $this->kept[$offset] ??= match ($offset) {
            'pages' => new PageRows($this, $this->view),
            'extracts' => $this->view === 'export' ? new PageRows($this, 'extracts') : [],
            'edition' => $this->meta('edition'),
            'assets' => $this->assets(),
            'domains' => $this->domains(),
            default => $this->section($this->view . ' ' . $offset),
        };
    }

    private function domains(): array
    {
        $domains = $this->section($this->view . ' domains');
        if ($this->gone === []) {
            return $domains;
        }
        $domains = array_map(fn(array $domain): array => ['ids'=>array_values(array_filter($domain['ids'], fn(string $id): bool => !isset($this->gone[$id])))] + $domain, $domains);
        return array_filter($domains, static fn(array $domain): bool => $domain['ids'] !== []);
    }

    /** The media of these pages. The bytes of a public illustration come from the catalogue, when it still issues this very file. */
    private function assets(): array
    {
        $assets = $this->section($this->view . ' assets');
        $issued = null;
        foreach ($assets as $url => $file) {
            if (str_starts_with((string)$url, '/media/composition/') && !isset($file['bytes'])) {
                $issued ??= PageComposition::issuedFiles(BundledKnowledge::pictured(), substr((string)$this->meta('lang'), 0, 2));
                if (isset($issued[$url]) && array_diff_key($issued[$url], ['bytes'=>true]) === $file) {
                    $assets[$url] = $issued[$url];
                } else {
                    unset($assets[$url]);
                }
            }
        }
        return $assets;
    }

    public function offsetSet(mixed $offset, mixed $value): void
    {
        throw new RuntimeException('Prepared pages are read only.');
    }

    public function offsetUnset(mixed $offset): void
    {
        throw new RuntimeException('Prepared pages are read only.');
    }

    /** @param resource $stream */
    private static function bytes($stream, int $at, int $length): string
    {
        return $length > 0 && fseek($stream, $at) === 0 ? (string)stream_get_contents($stream, $length) : '';
    }

    /** @param resource $stream The value at a place, or null when its bytes are not those that were written. */
    public static function value($stream, string $place): ?array
    {
        [$at, $length, $digest] = explode(',', $place);
        $packed = self::bytes($stream, (int)$at, (int)$length);
        if (!hash_equals($digest, hash(PageEdition::SEAL, $packed))) {
            return null;
        }
        $plain = @gzinflate($packed);
        // No class of the application is ever instantiated from an entry.
        $value = $plain === false ? null : @unserialize($plain, ['allowed_classes' => false]);
        return is_array($value) ? $value : null;
    }
}

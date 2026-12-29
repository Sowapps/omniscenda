<?php

declare(strict_types=1);

namespace App\PrivateV1;

use RuntimeException;

/** Write the parts of a shelf one after the other, so that no more than one group of pages stays in memory. */
final class PageShelfWriter
{
    private int $at;
    private array $sections = [];
    private array $places = [];
    /** Reading and export hold mostly the same pages. The same bytes are written once. */
    private array $written = [];

    /** @param resource $stream An empty private file. */
    public function __construct(private $stream)
    {
        $this->at = 0;
        $this->write(PageShelf::MAGIC);
    }

    /** A part that every search reads is not `packed`: it takes more room and opens at once. */
    public function part(string $kind, string $key, array $value, bool $packed = true): void
    {
        $this->places[$kind][$key] = $this->put($value, true, $packed ? 3 : 0);
    }

    /** Take a part of a former shelf as it is. False when it has none. */
    public function carry(PageShelf $former, string $kind, string $key): bool
    {
        $packed = $former->packed($kind, $key);
        if ($packed === null) {
            return false;
        }
        $this->places[$kind][$key] = $this->keep($packed, true);
        return true;
    }

    /** @return list<string> */
    public function keys(string $kind): array
    {
        return array_map('strval', array_keys($this->places[$kind] ?? []));
    }

    /** The parts of a kind follow this order, whatever the order in which they were written. */
    public function order(string $kind, array $keys): void
    {
        $this->places[$kind] = array_replace(array_intersect_key(array_fill_keys($keys, ''), $this->places[$kind] ?? []), $this->places[$kind] ?? []);
    }

    /** A part written before, such as the outline of a neighbour. */
    public function read(string $kind, string $key): array
    {
        $place = $this->places[$kind][$key] ?? throw new RuntimeException('Missing prepared part.');
        $value = PageShelf::value($this->stream, $place) ?? throw new RuntimeException('A prepared part is damaged.');
        if (fseek($this->stream, $this->at) !== 0) {
            throw new RuntimeException('Cannot keep the prepared pages.');
        }
        return $value;
    }

    public function section(string $name, array $value): void
    {
        $this->sections[$name] = $this->put($value, true);
    }

    /**
     * A section that holds something of every page, written row by row. It opens as any other one.
     *
     * @param iterable<string, mixed> $rows Exactly `$count` rows, each one under its own key.
     */
    public function rows(string $name, int $count, iterable $rows): void
    {
        $deflate = deflate_init(ZLIB_ENCODING_RAW, ['level'=>3]);
        $packed = deflate_add($deflate, "a:$count:{", ZLIB_NO_FLUSH);
        foreach ($rows as $key => $value) {
            $packed .= deflate_add($deflate, substr(serialize([$key=>$value]), strlen('a:1:{'), -1), ZLIB_NO_FLUSH);
            $count--;
        }
        if ($count !== 0) {
            throw new RuntimeException('A prepared section misses rows.');
        }
        $this->sections[$name] = $this->keep($packed . deflate_add($deflate, '}', ZLIB_FINISH), true);
    }

    public function finish(array $meta): void
    {
        foreach ($this->places as $kind => $places) {
            $this->section("$kind places", $places);
        }
        [$at, $length, $digest] = explode(',', $this->put(['meta'=>$meta, 'sections'=>$this->sections], false));
        $this->write(PageShelf::footer((int)$at, (int)$length, $digest));
        if (!fflush($this->stream)) {
            throw new RuntimeException('Cannot keep the prepared pages.');
        }
    }

    private function put(array $value, bool $shared, int $level = 3): string
    {
        return $this->keep(gzdeflate(serialize($value), $level), $shared);
    }

    private function keep(string $packed, bool $shared): string
    {
        $digest = hash(PageEdition::SEAL, $packed);
        if ($shared && isset($this->written[$digest])) {
            return $this->written[$digest];
        }
        $place = $this->at . ',' . strlen($packed) . ',' . $digest;
        $this->write($packed);
        return $this->written[$digest] = $place;
    }

    private function write(string $bytes): void
    {
        if (@fwrite($this->stream, $bytes) !== strlen($bytes)) {
            throw new RuntimeException('Cannot keep the prepared pages.');
        }
        $this->at += strlen($bytes);
    }
}

<?php

declare(strict_types=1);

namespace App\PrivateV1;

/**
 * The pages of a shelf, opened one by one. A walk gives each page in turn and keeps none.
 * `light` tells what a list, a search or a link needs of every page: its title, its type and its first sentence.
 *
 * @implements \ArrayAccess<string, array>
 * @implements \IteratorAggregate<string, array>
 */
final class PageRows implements \ArrayAccess, \Countable, \IteratorAggregate
{
    private array $changed = [];
    private ?string $last = null;
    private ?array $page = null;
    private ?array $light = null;
    private array $worded = [];

    public function __construct(private readonly PageShelf $shelf, private readonly string $kind)
    {
    }

    /** @return array<string, array> */
    public function light(): array
    {
        return $this->light ??= $this->shelf->section('light');
    }

    /** The words of one page, with those of its neighbours in the file. A walk meets them in order. */
    private function wordsOf(string $id): string
    {
        $part = (string)$this->shelf->section('worded')[$id];
        if (($this->worded[0] ?? null) !== $part) {
            $this->worded = [$part, $this->shelf->part('words', $part)];
        }
        return $this->worded[1][$id];
    }

    /** @return \Generator<string, string> Each different word of each page, some pages at a time. Only a search reads them. */
    public function words(): \Generator
    {
        foreach ($this->shelf->keys('words') as $part) {
            yield from $this->shelf->part('words', $part);
        }
    }

    /** The sentences that state the values of a page. */
    public function proofs(string $id): array
    {
        return $this->shelf->part('about', $id)['proofs'] ?? [];
    }

    public function offsetExists(mixed $offset): bool
    {
        return isset($this->changed[$offset]) || isset($this->shelf->section($this->kind . ' places')[$offset]);
    }

    public function offsetGet(mixed $offset): ?array
    {
        $offset = (string)$offset;
        if (isset($this->changed[$offset])) {
            return $this->changed[$offset];
        }
        if ($this->last !== $offset) {
            [$this->last, $this->page] = [$offset, $this->open($offset)];
        }
        return $this->page;
    }

    public function offsetSet(mixed $offset, mixed $value): void
    {
        $this->changed[$offset] = $value;
    }

    public function offsetUnset(mixed $offset): void
    {
        throw new \RuntimeException('Prepared pages are read only.');
    }

    public function count(): int
    {
        return count($this->shelf->keys($this->kind));
    }

    public function getIterator(): \Generator
    {
        foreach ($this->shelf->keys($this->kind) as $id) {
            yield $id => $this->changed[$id] ?? $this->open($id);
        }
    }

    /** What depends on the whole edition is kept once and added here: its name, the address of the page, its words and the pages that include it. */
    private function open(string $id): ?array
    {
        $page = $this->shelf->part($this->kind, $id);
        if ($page === null) {
            return null;
        }
        $page['edition'] = $this->shelf->meta('edition');
        if ($this->kind === 'read') {
            $page['words'] = FactSearch::unmarked($this->wordsOf($id));
        }
        if ($this->kind !== 'extracts') {
            $page['url'] = $this->shelf->section($this->kind . ' urls')[$id];
            $page['parents'] = $this->shelf->section($this->kind . ' parents')[$id] ?? $page['parents'];
        }
        return $page;
    }
}

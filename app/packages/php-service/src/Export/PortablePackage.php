<?php

declare(strict_types=1);

namespace Omniscenda\Export;

use FilesystemIterator;
use Throwable;
use Omniscenda\Json\JsonCodec;
use Omniscenda\Json\JsonObject;

final readonly class PortableContents
{
    /** @param array<JsonObject> $records @param array<string> $passages */
    public function __construct(public JsonObject $manifest, public array $records, public array $passages)
    {
    }
}

final readonly class PortablePackage
{
    public function __construct(private JsonCodec $codec)
    {
    }

    /** Read a stable local directory using a trusted manifest digest from outside the package. */
    public function read(string $root, string $pin): PortableContents
    {
        try {
            return $this->readVerified($root, $pin);
        } catch (InvalidPackage $error) {
            throw $error;
        } catch (Throwable $error) {
            throw new InvalidPackage('Portable package validation failed.', previous: $error);
        }
    }

    private function readVerified(string $root, string $pin): PortableContents
    {
        $root = rtrim($root, '/');
        Wire::check(is_dir($root) && !is_link($root) && Wire::digest($pin));
        $tree = $this->tree($root);
        Wire::check(isset($tree[Wire::INDEX]) && $tree[Wire::INDEX] === 'file');
        $raw = $this->readFile($root, Wire::INDEX, Wire::MAX_MANIFEST_BYTES);
        Wire::check(hash_equals($pin, hash('sha256', $raw)));
        $manifest = $this->codec->decode($raw);
        $index = Wire::fields($manifest, 'profile format snapshot targets policy omissions records files');
        Wire::check($index['profile'] === Wire::PROFILE && in_array($index['format'], ['json', 'jsonl'], true));
        Wire::check(Wire::id($index['snapshot']) && in_array($index['omissions'], [[], [Wire::OMISSION]], true));
        Wire::policy($index['policy']);
        $targets = Wire::ids($index['targets'], Wire::MAX_TARGETS);
        $sorted = $targets;
        sort($sorted, SORT_STRING);
        Wire::check($sorted === $targets);
        $rows = $index['records'];
        Wire::check(is_array($rows) && count($rows) >= count($targets) && count($rows) <= Wire::MAX_RECORDS);
        $inventory = $index['files'];
        Wire::check($inventory instanceof JsonObject);

        $expected = [Wire::INDEX => 'file'];
        $stream = null;
        if ($index['format'] === 'jsonl') {
            $raw = $this->payload($root, $tree, $inventory, Wire::STREAM, Wire::MAX_RECORDS * Wire::MAX_BYTES, $expected);
            Wire::check(str_ends_with($raw, "\n") && substr_count($raw, "\n") === count($rows));
            $stream = explode("\n", substr($raw, 0, -1));
        }

        $records = $decoded = $passages = [];
        $previous = '';
        foreach ($rows as $offset => $entry) {
            $row = Wire::fields($entry, 'id revision sha256');
            ['id' => $id, 'revision' => $revision, 'sha256' => $digest] = $row;
            Wire::check(Wire::id($id) && strcmp($previous, $id) < 0 && Wire::text($revision) && Wire::digest($digest));
            $previous = $id;
            $bytes = $stream === null
                ? $this->payload($root, $tree, $inventory, Wire::recordPath($id), Wire::MAX_BYTES, $expected)
                : $stream[$offset] . "\n";
            Wire::check(strlen($bytes) <= Wire::MAX_BYTES && hash_equals($digest, hash('sha256', $bytes)));
            $record = $this->codec->decode($bytes);
            $fields = Wire::fields($record, 'id revision kind label language data');
            Wire::check($fields['id'] === $id && $fields['revision'] === $revision);
            Wire::check(Wire::text($fields['label']) && Wire::text($fields['language']));
            Wire::check(Wire::recordBytes($this->codec, $record) === $bytes);
            $records[$id] = $record;
            $decoded[$id] = $fields;
            if ($fields['kind'] === 'constituent') {
                $passages[$id] = $this->payload($root, $tree, $inventory, Wire::passagePath($id), Wire::MAX_BYTES, $expected);
            }
        }
        ksort($tree, SORT_STRING);
        ksort($expected, SORT_STRING);
        $fileCount = count(array_keys($expected, 'file', true)) - 1;
        Wire::check($tree === $expected && count($inventory->members) === $fileCount);
        $this->closure($targets, $decoded, $passages);
        return new PortableContents($manifest, $records, $passages);
    }

    private function tree(string $root): array
    {
        $found = [];
        // Enumerate only the profile's two known subdirectories.
        $scan = static function (string $directory, string $prefix) use (&$found): void {
            $entries = new FilesystemIterator($directory, FilesystemIterator::SKIP_DOTS);
            foreach ($entries as $entry) {
                $name = $entry->getFilename();
                $path = $prefix . $name;
                Wire::check(!$entry->isLink());
                if ($entry->isDir()) {
                    Wire::check($prefix === '' && in_array($name, ['records', 'evidence'], true));
                    $found[$path] = 'dir';
                } else {
                    Wire::check($entry->isFile());
                    $found[$path] = 'file';
                }
                Wire::check(count($found) <= 2 * Wire::MAX_RECORDS + 3);
            }
        };
        $scan($root, '');
        foreach (['records', 'evidence'] as $directory) {
            if (($found[$directory] ?? null) === 'dir') {
                $scan($root . '/' . $directory, $directory . '/');
            }
        }
        return $found;
    }

    private function readFile(string $root, string $path, int $limit): string
    {
        $raw = @file_get_contents($root . '/' . $path, false, null, 0, $limit + 1);
        Wire::check(is_string($raw) && strlen($raw) <= $limit);
        return $raw;
    }

    private function payload(string $root, array $tree, JsonObject $inventory, string $path, int $limit, array &$expected): string
    {
        Wire::check(($tree[$path] ?? null) === 'file' && $inventory->has($path));
        $entry = Wire::fields($inventory->get($path), 'bytes sha256');
        $raw = $this->readFile($root, $path, $limit);
        Wire::check(Wire::integer($entry['bytes'], 0, $limit) === strlen($raw) &&
            Wire::digest($entry['sha256']) && hash_equals($entry['sha256'], hash('sha256', $raw)));
        $expected[$path] = 'file';
        if (str_contains($path, '/')) {
            $expected[dirname($path)] = 'dir';
        }
        return $raw;
    }

    private function reference(array $records, mixed $id, string $kind): JsonObject
    {
        Wire::check(Wire::id($id) && ($records[$id]['kind'] ?? null) === $kind && $records[$id]['data'] instanceof JsonObject);
        return $records[$id]['data'];
    }

    private function closure(array $targets, array $records, array $passages): void
    {
        $edges = [];
        foreach ($records as $id => $record) {
            $data = $record['data'];
            $edges[$id] = match ($record['kind']) {
                'claim' => $this->claimEdges($records, $data),
                'constituent' => $this->constituentEdges($records, $data, $passages[$id]),
                'edition' => $this->editionEdges($data),
                'scope', 'part', 'software' => $this->contextEdges($records, $record['kind'], $data),
                default => throw new InvalidPackage('Portable package validation failed.'),
            };
        }
        foreach ($targets as $id) {
            Wire::check(in_array($records[$id]['kind'] ?? null, Wire::ROOT_KINDS, true));
        }
        $seen = [];
        while ($targets !== []) {
            $id = array_pop($targets);
            if (!isset($seen[$id])) {
                $seen[$id] = true;
                array_push($targets, ...$edges[$id]);
            }
        }
        Wire::check(count($seen) === count($records));
    }

    private function claimEdges(array $records, mixed $data): array
    {
        $claim = Wire::fields($data, 'scope answer answerability observed_at recorded_at effective_at groups');
        $scope = $claim['scope'];
        $this->reference($records, $scope, 'scope');
        Wire::check(Wire::text($claim['answer']) || ($claim['answer'] instanceof JsonObject && $claim['answer']->members !== []));
        foreach (['observed_at', 'recorded_at', 'effective_at'] as $field) {
            Wire::time($claim[$field]);
        }
        Wire::check(is_array($claim['groups']) && $claim['groups'] !== []);
        $edges = [$scope];
        $lineages = [];
        foreach ($claim['groups'] as $value) {
            $group = Wire::fields($value, 'role inputs');
            $role = $group['role'];
            Wire::check(in_array($role, ['support', 'independent_support', 'challenge'], true));
            $aliases = [];
            foreach (Wire::ids($group['inputs'], Wire::MAX_RECORDS) as $id) {
                $passage = $this->reference($records, $id, 'constituent');
                Wire::check($passage->has('scope') && $passage->get('scope') === $scope && $passage->has('edition'));
                $edition = $this->reference($records, $passage->get('edition'), 'edition');
                Wire::check($edition->has('lineage'));
                $lineage = $edition->get('lineage');
                $aliases[] = $lineage === null ? null : Wire::integer($lineage, 1, Wire::MAX_RECORDS);
                $edges[] = $id;
            }
            $lineages[$role][] = $aliases;
        }
        Wire::check($claim['answerability'] === self::answerability($lineages));
        return $edges;
    }

    public static function answerability(array $lineages): string
    {
        $primary = $lineages['support'] ?? [];
        Wire::check($primary !== []);
        $challenges = $lineages['challenge'] ?? [];
        foreach ($challenges as $challenge) {
            if (in_array(null, $challenge, true)) {
                continue;
            }
            foreach ($primary as $support) {
                if (in_array(null, $support, true) || array_intersect($challenge, $support) !== []) {
                    continue 2;
                }
            }
            return 'disputed';
        }
        return $challenges === [] ? 'supported' : 'qualified';
    }

    private function contextEdges(array $records, string $kind, mixed $data): array
    {
        $context = Wire::fields($data, 'value links');
        Wire::check($context['value'] instanceof JsonObject && is_array($context['links']));
        $roles = $kind === 'scope' ? ['subject' => 'part', 'used_software' => 'software'] : [];
        $edges = $seen = [];
        foreach ($context['links'] as $value) {
            $link = Wire::fields($value, 'role target');
            ['role' => $role, 'target' => $id] = $link;
            Wire::check(is_string($role) && isset($roles[$role]));
            $this->reference($records, $id, $roles[$role]);
            Wire::check(!isset($seen[$role][$id]));
            $seen[$role][$id] = true;
            $edges[] = $id;
        }
        return $edges;
    }

    private function editionEdges(mixed $data): array
    {
        $edition = Wire::fields($data, 'work edition issued_at lineage');
        Wire::check(Wire::text($edition['work']) && Wire::text($edition['edition']));
        Wire::time($edition['issued_at']);
        if ($edition['lineage'] !== null) {
            Wire::integer($edition['lineage'], 1, Wire::MAX_RECORDS);
        }
        return [];
    }

    private function constituentEdges(array $records, mixed $data, string $bytes): array
    {
        $passage = Wire::fields($data, 'edition scope locator expected_line resolved_line source_status sha256');
        $this->reference($records, $passage['edition'], 'edition');
        $this->reference($records, $passage['scope'], 'scope');
        Wire::check(Wire::text($passage['locator']) && Wire::digest($passage['sha256']));
        Wire::check(hash_equals($passage['sha256'], hash('sha256', $bytes)) && preg_match(Wire::LINE_BREAK, $bytes) === 0);
        $expected = Wire::integer($passage['expected_line'], 1);
        $resolved = Wire::integer($passage['resolved_line'], 1);
        Wire::check($passage['source_status'] === ($expected === $resolved ? 'exact' : 'relocated'));
        return [$passage['edition'], $passage['scope']];
    }
}

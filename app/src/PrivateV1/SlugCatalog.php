<?php

declare(strict_types=1);

namespace App\PrivateV1;

use InvalidArgumentException;
use RuntimeException;

/** Immutable proposals. Saving a revision does not change any public route. */
final class SlugCatalog
{
    public static function revision(array $state, int $number): array
    {
        if ($number === 0) {
            return ['revision'=>0, 'types'=>[]];
        }
        return $state['slugRules'][$number-1] ?? throw new InvalidArgumentException('Unknown type revision.');
    }

    public static function reason(mixed $value): string
    {
        if (!SlugRules::isText($value) || mb_strlen($value) > 400
            || preg_match('/[\p{C}\p{Zl}\p{Zp}]/u', $value)) {
            throw new InvalidArgumentException('Give a brief single-line reason.');
        }
        return trim($value);
    }

    /** Reads and writes share the same validation, including a retry after an uncertain save. */
    public static function handle(array &$state, string $home, string $action, ?array $input, ?string $argument): array
    {
        $versions = $state['slugRules'] ?? [];
        $latest = count($versions);
        $active = $state['slugRevision'] ?? 0;
        if ($action === 'list') {
            return ['active'=>$active, 'latest'=>$latest, 'versions'=>array_map(
                static fn(array $v): array => ['revision'=>$v['revision'], 'reason'=>$v['reason'],
                    'types'=>array_column($v['types'], 'id')], $versions)];
        }
        if ($action === 'show') {
            if ($argument !== null && !preg_match('/\A(?:0|[1-9][0-9]*)\z/', $argument)) {
                throw new InvalidArgumentException('Use a numeric revision.');
            }
            return self::revision($state, $argument === null ? $latest : (int)$argument);
        }
        if (!in_array($action, ['check','save'], true) || !is_int($input['base'] ?? null)
            || $input['base'] < 0 || !is_array($input['types'] ?? null)
            || !array_is_list($input['types']) || count($input) !== 3) {
            throw new InvalidArgumentException('Supply base, reason and a complete list of types.');
        }
        $reason = self::reason($input['reason'] ?? null);
        $types = $input['types'];
        SlugRules::compile($types);
        foreach ($types as $type) {
            if (!$type['examples']) {
                throw new InvalidArgumentException('Each registered type needs a bilingual example.');
            }
        }
        $base = $input['base'];
        $before = self::revision($state, $base)['types'];
        $receipt = hash('sha256', serialize(['slug-types-v1', $home, $base, $before, $reason, $types]));
        if ($action === 'save' && !hash_equals($receipt, $argument ?? '')) {
            throw new RuntimeException('Check this exact proposal on this instance first.');
        }

        $changed = $before !== $types;
        $version = $base + (int)$changed;
        $entry = ['revision'=>$version, 'reason'=>$reason, 'types'=>$types];
        $already = $changed && $latest === $version && end($versions) === $entry;
        if ($base !== $latest && !$already) {
            throw new RuntimeException('A newer revision exists. Review the current types.');
        }
        $old = array_column($before, null, 'id');
        $new = array_column($types, null, 'id');
        $modified = array_filter(array_intersect_key($new, $old), static fn(array $type): bool =>
            $old[$type['id']] !== $type);
        if ($action === 'save' && $changed && !$already) {
            $state['slugRules'][] = $entry;
        }
        return ['revision'=>$version, 'active'=>$active, 'receipt'=>$receipt,
            'saved'=>$action === 'save' || !$changed || $already,
            'added'=>array_keys(array_diff_key($new, $old)), 'removed'=>array_keys(array_diff_key($old, $new)),
            'modified'=>array_keys($modified)];
    }

    public static function home(string $home): string
    {
        $home = StoragePath::instance($home);
        $data = StoragePath::check($home . '/data');
        $owner = posix_geteuid();
        if (!is_dir($data) || fileowner($data) !== $owner || (fileperms($data) & 0022) !== 0) {
            throw new RuntimeException('Run as owner of the private, non-shared data directory.');
        }
        return $home;
    }

    public static function run(string $home, array $args): array
    {
        $home = self::home($home);
        $action = $args[0] ?? '';
        if (!in_array(count($args), match ($action) {
            'list', 'check' => [1], 'show' => [1,2], 'save' => [2], default => [],
        }, true)) {
            throw new InvalidArgumentException('Use types list, show [N], check or save RECEIPT.');
        }
        $input = in_array($action, ['check','save'], true) ? self::input() : null;
        $result = (new Store($home . '/data'))->transaction(static function (array &$state) use ($home, $action, $input, $args) {
            return self::handle($state, $home, $action, $input, $args[1] ?? null);
        });
        if ($action === 'show') {
            // PHP associative decoding maps both {} and [] to an empty array.
            foreach ($result['types'] as &$type) {
                foreach ($type['examples'] as &$example) {
                    $example['facts'] = (object)$example['facts'];
                }
                unset($example);
            }
            unset($type);
        }
        return $result;
    }

    public static function input(): array
    {
        $json = stream_get_contents(STDIN, 1048577);
        return self::decode($json === false ? '' : $json);
    }

    /** The native decoder keeps only the last value of a repeated key. */
    public static function decode(string $json): array
    {
        if (strlen($json) > 1048576 || !str_starts_with(ltrim($json), '{')) {
            throw new InvalidArgumentException('Provide a JSON object up to 1 MiB on standard input.');
        }
        $object = json_decode($json, false, 32, JSON_THROW_ON_ERROR);
        // In valid JSON each colon outside a string introduces exactly one object member.
        $members = 0;
        $quoted = false;
        for ($i = 0, $n = strlen($json); $i < $n; ++$i) {
            if ($quoted && $json[$i] === '\\') {
                ++$i;
            } elseif ($json[$i] === '"') {
                $quoted = !$quoted;
            } elseif (!$quoted && $json[$i] === ':') {
                ++$members;
            }
        }
        if ($members !== self::members($object)) {
            throw new InvalidArgumentException('Duplicate JSON key.');
        }
        if (property_exists($object, 'types')) {
            SlugRules::compile(is_array($object->types) ? $object->types
                : throw new InvalidArgumentException('Use an array for types.'));
        }
        return json_decode($json, true, 32, JSON_THROW_ON_ERROR);
    }
    private static function members(mixed $value): int
    {
        if (!is_object($value) && !is_array($value)) {
            return 0;
        }
        $count = is_object($value) ? count((array)$value) : 0;
        foreach ($value as $item) {
            $count += self::members($item);
        }
        return $count;
    }
}

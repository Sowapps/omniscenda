<?php

declare(strict_types=1);

namespace App\PrivateV1;

use InvalidArgumentException;
use Normalizer;
use stdClass;

final class SlugRules
{
    private const LANGUAGES = ['fr', 'en'];
    private const TYPE_ID = '/\A[a-z][a-z0-9]*(?:[-_][a-z0-9]+)*\z/';
    private const FACT_ID = '/\A(?![0-9]+\z)[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\z/';

    /**
     * Compile decoded JSON definitions. The returned index is opaque to callers.
     *
     * @throws InvalidArgumentException for an invalid catalogue
     */
    public static function compile(array $types): array
    {
        if (!array_is_list($types)) {
            throw new InvalidArgumentException('Types must be a list.');
        }

        $index = ['types' => [], 'names' => []];
        $examples = [];
        foreach ($types as $position => $definition) {
            $definition = self::object($definition, ['id', 'labels', 'synonyms', 'parent', 'requires', 'format', 'examples'],
                "Type at position $position");
            $id = $definition['id'];
            self::typeId($id, "Type at position $position");
            if (isset($index['types'][$id])) {
                throw new InvalidArgumentException("Duplicate type: $id.");
            }

            $labels = self::localizedText($definition['labels'], "$id labels");
            $names = array_fill_keys(array_map(self::nameKey(...), [$id, ...array_values($labels)]), true);
            foreach (self::list($definition['synonyms'], "$id synonyms") as $synonym) {
                if (!self::isText($synonym)) {
                    throw new InvalidArgumentException("$id has an invalid synonym.");
                }
                $key = self::nameKey($synonym);
                if (isset($names[$key])) {
                    throw new InvalidArgumentException("$id has a duplicate synonym: $synonym.");
                }
                $names[$key] = true;
            }
            foreach ($names as $name => $_) {
                if (isset($index['names'][$name])) {
                    throw new InvalidArgumentException("Type name collision between $id and {$index['names'][$name]}: $name.");
                }
                $index['names'][$name] = $id;
            }

            $parent = $definition['parent'];
            if ($parent !== null) {
                self::typeId($parent, "$id parent");
            }
            $requires = [];
            foreach (self::list($definition['requires'], "$id requires") as $fact) {
                if (!is_string($fact) || preg_match(self::FACT_ID, $fact) !== 1
                    || in_array($fact, ['title', 'type'], true) || isset($requires[$fact])) {
                    throw new InvalidArgumentException("$id has an invalid or duplicate required fact.");
                }
                $requires[$fact] = true;
            }

            $formats = self::localizedText($definition['format'], "$id format");
            $requiredTokens = ['{title}' => true, '{type}' => true];
            foreach ($requires as $fact => $_) {
                $requiredTokens['{' . $fact . '}'] = true;
            }
            foreach ($formats as $language => $format) {
                preg_match_all('/\{[^{}]+\}/', $format, $matches);
                $tokens = array_fill_keys($matches[0], true);
                $literal = str_replace($matches[0], '', $format);
                if (count($tokens) !== count($matches[0])
                    || array_diff_key($requiredTokens, $tokens) || array_diff_key($tokens, $requiredTokens)
                    || strpbrk($literal, '{}') !== false) {
                    throw new InvalidArgumentException("$id format.$language has missing, unknown or malformed placeholders.");
                }
            }

            $index['types'][$id] = ['labels' => $labels, 'parent' => $parent, 'requires' => $requires, 'format' => $formats];
            $examples[$id] = self::list($definition['examples'], "$id examples");
        }

        self::validateParents($index['types']);
        foreach ($examples as $id => $rows) {
            self::validateExamples($index, $id, $rows);
        }

        return $index;
    }

    /**
     * Resolve a flattened public article using the index returned by compile().
     *
     * @return array{type: string, candidate: ?string, reason: 'matched'|'missing'|'conflict'}|null
     */
    public static function resolve(array $index, array $article, string $lang): ?array
    {
        $type = $article['type'] ?? null;
        if (!in_array($lang, self::LANGUAGES, true) || !self::isText($type)) {
            return null;
        }
        $id = $index['names'][self::nameKey($type)] ?? null;
        if ($id === null) {
            return null;
        }

        $rule = $index['types'][$id];
        $title = $article['title'] ?? null;
        $result = ['type' => $id, 'candidate' => null, 'reason' => 'missing'];
        $values = [];
        $facts = $article['facts'] ?? [];
        foreach (is_array($facts) && array_is_list($facts) ? $facts : [] as $fact) {
            if (!is_array($fact) || !is_string($fact['id'] ?? null)
                || !isset($rule['requires'][$fact['id']])
                || ($fact['status'] ?? null) !== 'documented' || array_key_exists('target', $fact)
                || !self::hasReferences($fact['refs'] ?? null)) {
                continue;
            }
            $value = self::valueText($fact['value'] ?? null);
            if ($value === null) {
                continue;
            }
            $factId = $fact['id'];
            if (isset($values[$factId]) && $values[$factId] !== $value) {
                $result['reason'] = 'conflict';
                return $result;
            }
            $values[$factId] = $value;
        }

        if (self::isText($title) && array_diff_key($rule['requires'], $values) === []) {
            $tokens = ['{title}' => $title, '{type}' => $rule['labels'][$lang]];
            foreach ($values as $fact => $value) {
                $tokens['{' . $fact . '}'] = $value;
            }
            $result['candidate'] = strtr($rule['format'][$lang], $tokens);
            $result['reason'] = 'matched';
        }

        return $result;
    }

    private static function validateParents(array $types): void
    {
        foreach ($types as $id => $rule) {
            $parent = $rule['parent'];
            if ($parent !== null && !isset($types[$parent])) {
                throw new InvalidArgumentException("$id has an unknown parent: $parent.");
            }
        }

        $checked = [];
        foreach ($types as $id => $rule) {
            $path = [];
            for ($current = $id; $current !== null && !isset($checked[$current]); $current = $types[$current]['parent']) {
                if (isset($path[$current])) {
                    throw new InvalidArgumentException("Type parent cycle at $current.");
                }
                $path[$current] = true;
            }
            $checked += $path;

            $parent = $rule['parent'];
            if ($parent !== null && array_diff_key($types[$parent]['requires'], $rule['requires'])) {
                throw new InvalidArgumentException("$id drops a required fact from $parent.");
            }
        }
    }

    private static function validateExamples(array $index, string $id, array $examples): void
    {
        $seen = [];
        foreach ($examples as $position => $example) {
            $context = "$id example $position";
            $example = self::object($example, ['title', 'type', 'facts', 'expected'], $context);
            $expected = self::localizedText($example['expected'], "$context expected");
            if (!self::isText($example['title']) || !self::isText($example['type'])
                || ($index['names'][self::nameKey($example['type'])] ?? null) !== $id) {
                throw new InvalidArgumentException("$context must have a title and name its own type.");
            }

            $facts = [];
            $values = [];
            foreach (self::object($example['facts'], null, "$context facts") as $fact => $value) {
                $text = self::valueText($value);
                if (preg_match(self::FACT_ID, (string) $fact) !== 1 || $text === null) {
                    throw new InvalidArgumentException("$context has an invalid fact identifier or value.");
                }
                $values[$fact] = $text;
                $facts[] = ['id' => (string) $fact, 'value' => $value, 'status' => 'documented', 'refs' => ['example']];
            }
            ksort($values, SORT_STRING);
            $key = serialize([$example['title'], $values]);
            if (isset($seen[$key])) {
                throw new InvalidArgumentException("$context duplicates an example.");
            }
            $seen[$key] = true;

            $article = ['title' => $example['title'], 'type' => $example['type'], 'facts' => $facts];
            foreach ($expected as $lang => $candidate) {
                if (self::resolve($index, $article, $lang)['candidate'] !== $candidate) {
                    throw new InvalidArgumentException("$context does not match expected.$lang.");
                }
            }
        }
    }

    private static function object(mixed $value, ?array $keys, string $context): array
    {
        if ($value instanceof stdClass) {
            $value = get_object_vars($value);
        } elseif (!is_array($value) || ($value !== [] && array_is_list($value))) {
            throw new InvalidArgumentException("$context must be an object.");
        }
        if ($keys !== null) {
            $fields = array_fill_keys($keys, true);
            if (array_diff_key($fields, $value) || array_diff_key($value, $fields)) {
                throw new InvalidArgumentException("$context has missing or unknown keys.");
            }
        }

        return $value;
    }

    private static function list(mixed $value, string $context): array
    {
        if (!is_array($value) || !array_is_list($value)) {
            throw new InvalidArgumentException("$context must be a list.");
        }

        return $value;
    }

    private static function typeId(mixed $value, string $context): void
    {
        if (!is_string($value) || strlen($value) > 64 || preg_match(self::TYPE_ID, $value) !== 1) {
            throw new InvalidArgumentException("$context has an invalid type identifier.");
        }
    }

    private static function localizedText(mixed $value, string $context): array
    {
        $texts = self::object($value, self::LANGUAGES, $context);
        foreach ($texts as $lang => $text) {
            if (!self::isText($text)) {
                throw new InvalidArgumentException("$context.$lang must be plain text.");
            }
        }

        return $texts;
    }

    public static function recognizes(array $index, string $label): bool
    {
        return isset($index['names'][self::nameKey($label)]);
    }

    private static function nameKey(string $text): string
    {
        $folded = mb_convert_case($text, MB_CASE_FOLD, 'UTF-8');
        return trim(preg_replace('/\p{Z}+/u', ' ', Normalizer::normalize($folded)));
    }

    public static function isText(mixed $value): bool
    {
        if (!is_string($value) || !preg_match('/[\p{L}\p{N}]/u', $value)
            || preg_match('/[<>\p{Cc}\p{Cf}\p{Zl}\p{Zp}]/u', $value)) {
            return false;
        }
        foreach (mb_str_split($value) as $character) {
            if (\IntlChar::hasBinaryProperty($character, \IntlChar::PROPERTY_DEFAULT_IGNORABLE_CODE_POINT)) {
                return false;
            }
        }
        return true;
    }

    private static function valueText(mixed $value): ?string
    {
        if (is_float($value) && is_finite($value)) {
            $text = json_encode($value, JSON_PRESERVE_ZERO_FRACTION | JSON_THROW_ON_ERROR);
            return (float) $text === $value ? $text : null;
        }

        return match (true) {
            self::isText($value) => $value,
            is_int($value) => (string) $value,
            is_bool($value) => $value ? 'true' : 'false',
            default => null,
        };
    }

    private static function hasReferences(mixed $refs): bool
    {
        if (!is_array($refs) || !array_is_list($refs) || $refs === []) {
            return false;
        }
        foreach ($refs as $ref) {
            if (!self::isText($ref)) {
                return false;
            }
        }

        return true;
    }
}

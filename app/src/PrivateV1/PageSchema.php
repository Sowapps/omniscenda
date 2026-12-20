<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DomainException;

final class PageSchema
{
    public const MAX_BYTES = 262144;
    private const MAX_DEPTH = 12;
    private const MAX_NODES = 512;
    private const MAX_SIBLINGS = 64;
    private const MAX_VALUES = 16384;
    private const MAX_TEXT_BYTES = 16384;

    private const SOURCES = [
        'knowledge.record' => ['id'],
        'knowledge.field' => ['field'],
        'text.localized' => ['values'],
        'knowledge.related_page' => ['relation', 'target_id', 'page_role'],
        'pages.by_id' => ['page_id'],
        'pages.fragment' => ['page_id', 'node_key'],
        'knowledge.passage' => ['text_id'],
        'knowledge.related_collection' => ['relation', 'target_id', 'collection'],
        'pages.title_group' => ['group_id'],
        'media.asset' => ['asset_id'],
        'knowledge.related_media' => ['relation', 'direction', 'asset_id'],
        'knowledge.sections' => [],
        'knowledge.facts' => [],
        'knowledge.timeline' => [],
    ];

    private const NODE_SOURCES = [
        'paragraph' => ['text.localized', 'knowledge.field', 'knowledge.passage', 'pages.fragment'],
        'include_page' => ['knowledge.related_page', 'pages.by_id', 'pages.fragment'],
        'list' => ['knowledge.related_collection', 'pages.title_group'],
        'figure' => ['media.asset', 'knowledge.related_media'],
        'sections' => ['knowledge.sections'],
        'facts' => ['knowledge.facts'],
        'timeline' => ['knowledge.timeline'],
    ];

    public static function validate(array $document, bool $reviewedMedia = false): void
    {
        $values = 0;
        $bytes = 0;
        self::budget($document, '$', 0, $values, $bytes);
        self::object($document, '$', ['schema_version', 'page_id', 'revision', 'purpose', 'title', 'body'],
            ['subject', 'template', 'extensions', 'required_features']);
        self::expect($document['schema_version'] === 1, '$.schema_version', 'Use schema version 1.');
        self::id($document['page_id'], '$.page_id');
        self::positiveInteger($document['revision'], '$.revision');
        self::oneOf($document['purpose'], ['article', 'guide', 'disambiguation', 'date', 'year'], '$.purpose');
        $hasSubject = array_key_exists('subject', $document);
        self::expect($document['purpose'] !== 'article' || $hasSubject, '$.subject', 'An article needs a subject.');
        self::expect(!$hasSubject || !in_array($document['purpose'], ['guide', 'disambiguation'], true),
            '$.subject', 'Omit the subject binding for navigation and guide pages.');
        if ($hasSubject) {
            self::source($document['subject'], ['knowledge.record'], '$.subject', true);
        }
        if (array_key_exists('template', $document)) {
            $template = self::object($document['template'], '$.template', ['id', 'version']);
            self::id($template['id'], '$.template.id');
            self::positiveInteger($template['version'], '$.template.version');
        }
        self::extensions($document, '$');
        self::source($document['title'], ['text.localized', 'knowledge.field'], '$.title', $hasSubject, ['title']);
        $keys = [];
        self::nodes($document['body'], '$.body', $hasSubject, 1, $keys, $reviewedMedia);
    }

    private static function nodes(mixed $value, string $path, bool $hasSubject, int $depth, array &$keys, bool $reviewedMedia): void
    {
        self::expect($depth <= self::MAX_DEPTH, $path, 'Use at most 12 levels of nodes.');
        foreach (self::list($value, $path, self::MAX_SIBLINGS) as $index => $node) {
            $nodePath = "{$path}[$index]";
            self::expect(is_array($node) && isset($node['kind']), "$nodePath.kind", 'Supply a node kind.');
            $kind = $node['kind'];
            self::oneOf($kind, [...array_keys(self::NODE_SOURCES), 'section', 'layout', 'separator'], "$nodePath.kind");
            $base = ['key', 'kind'];
            $metadata = ['extensions', 'required_features'];
            match ($kind) {
                'section' => self::object($node, $nodePath, [...$base, 'heading', 'children'], $metadata),
                'layout' => self::object($node, $nodePath, [...$base, 'display', 'children'], $metadata),
                'separator' => self::object($node, $nodePath, $base, $metadata),
                default => self::object($node, $nodePath, [...$base, 'source'], [...$metadata, 'select', 'display', 'required']),
            };
            self::id($node['key'], "$nodePath.key");
            self::expect(!isset($keys[$node['key']]), "$nodePath.key", 'Assign a key unique across the page.');
            self::expect(count($keys) < self::MAX_NODES, $nodePath, 'Use at most 512 nodes per page.');
            $keys[$node['key']] = true;
            self::extensions($node, $nodePath);

            if ($kind === 'section') {
                self::localized($node['heading'], "$nodePath.heading", 512);
            }
            if ($kind === 'layout') {
                self::layout($node['display'], "$nodePath.display");
            }
            if (array_key_exists('children', $node)) {
                self::nodes($node['children'], "$nodePath.children", $hasSubject, $depth + 1, $keys, $reviewedMedia);
            }
            if (isset(self::NODE_SOURCES[$kind])) {
                $provider = self::source($node['source'], self::NODE_SOURCES[$kind], "$nodePath.source", $hasSubject, ['title', 'lead']);
                self::leafOptions($node, $provider, $nodePath, $reviewedMedia);
            }
        }
    }

    private static function source(mixed $value, array $providers, string $path, bool $hasSubject, array $fields = []): string
    {
        self::expect(is_array($value) && isset($value['provider']), "$path.provider", 'Supply one registered provider.');
        $provider = $value['provider'];
        self::oneOf($provider, $providers, "$path.provider");
        self::expect($hasSubject || !str_starts_with($provider, 'knowledge.'), "$path.provider", 'Choose a subject-independent provider or bind a subject.');
        $source = self::object($value, $path, ['provider', ...self::SOURCES[$provider]]);
        foreach (self::SOURCES[$provider] as $field) {
            match ($field) {
                'field' => self::oneOf($source[$field], $fields, "$path.$field"),
                'values' => self::localized($source[$field], "$path.$field", $path === '$.title' ? 512 : self::MAX_TEXT_BYTES),
                'direction' => self::oneOf($source[$field], ['outgoing', 'incoming'], "$path.$field"),
                'page_role' => self::oneOf($source[$field], ['article'], "$path.$field"),
                'collection' => self::oneOf($source[$field], ['releases'], "$path.$field"),
                default => self::id($source[$field], "$path.$field"),
            };
        }
        return $provider;
    }

    private static function leafOptions(array $node, string $provider, string $path, bool $reviewedMedia): void
    {
        if (array_key_exists('required', $node)) {
            self::expect(is_bool($node['required']), "$path.required", 'Use true or false.');
        }
        $kind = $node['kind'];
        if (array_key_exists('select', $node)) {
            self::selection($node['select'], $kind, $provider, "$path.select", $reviewedMedia);
        }
        if ($kind === 'figure') {
            self::expect(array_key_exists('select', $node), "$path.select", 'Choose an approved rendition.');
            self::expect(array_key_exists('display', $node), "$path.display", 'Supply localized alt text or a decorative role.');
        }
        if (!array_key_exists('display', $node)) {
            return;
        }
        $allowed = match ($kind) {
            'include_page' => ['heading', 'original_link'],
            'list' => $provider === 'pages.title_group' ? ['heading', 'link_each'] : ['heading', 'scope_note', 'original_link', 'link_each'],
            'figure' => ['role', 'alt', 'caption'],
            'sections', 'facts', 'timeline' => ['heading'],
            default => [],
        };
        $display = self::object($node['display'], "$path.display", [], $allowed);
        foreach ($display as $field => $value) {
            match ($field) {
                'heading' => $value === 'source_title' && in_array($kind, ['include_page', 'list'], true)
                    ? null : self::localized($value, "$path.display.heading", 512),
                'role' => self::oneOf($value, ['informative', 'decorative'], "$path.display.role"),
                'alt', 'caption' => self::localized($value, "$path.display.$field", 2048),
                default => self::expect(is_bool($value), "$path.display.$field", 'Use true or false.'),
            };
        }
        if ($kind === 'figure') {
            $decorative = ($display['role'] ?? 'informative') === 'decorative';
            self::expect($decorative !== isset($display['alt']), "$path.display.alt", $decorative
                ? 'Omit alt text for a decorative figure.' : 'Supply localized alt text for an informative figure.');
        }
    }

    private static function selection(mixed $value, string $kind, string $provider, string $path, bool $reviewedMedia): void
    {
        if ($kind === 'include_page' && $provider !== 'pages.fragment') {
            $select = self::object($value, $path, ['parts']);
            self::choices($select['parts'], ['title', 'body'], "$path.parts");
            return;
        }
        if ($kind === 'list') {
            $select = self::object($value, $path, ['fields'], ['order']);
            $fields = $provider === 'pages.title_group' ? ['title', 'qualifier', 'context'] : ['release_date', 'title', 'record_type'];
            $selected = self::choices($select['fields'], $fields, "$path.fields");
            if (array_key_exists('order', $select)) {
                $seen = [];
                foreach (self::list($select['order'], "$path.order", count($fields)) as $index => $entry) {
                    $entryPath = "$path.order[$index]";
                    $entry = self::object($entry, $entryPath, ['field', 'direction']);
                    self::oneOf($entry['field'], $selected, "$entryPath.field");
                    self::expect(!isset($seen[$entry['field']]), "$entryPath.field", 'Use each sort field once.');
                    $seen[$entry['field']] = true;
                    self::oneOf($entry['direction'], ['ascending', 'descending'], "$entryPath.direction");
                }
            }
            return;
        }
        if ($kind === 'figure') {
            $select = self::object($value, $path, ['rendition'], ['fragment']);
            self::id($select['rendition'], "$path.rendition");
            if (array_key_exists('fragment', $select)) {
                self::fragment($select['fragment'], "$path.fragment");
                self::expect($reviewedMedia, "$path.fragment", 'This installation serves complete renditions only. Select an approved derivative.');
            }
            return;
        }
        self::expect(false, $path, 'Omit selection options for this provider.');
    }

    private static function layout(mixed $value, string $path): void
    {
        $display = self::object($value, $path, ['flow'], ['count', 'min_width_em', 'gap']);
        self::oneOf($display['flow'], ['stack', 'columns', 'gallery'], "$path.flow");
        foreach (['count', 'min_width_em'] as $field) {
            if (!array_key_exists($field, $display)) {
                continue;
            }
            self::expect($display['flow'] !== 'stack', "$path.$field", 'Omit column sizing in a stack.');
            $number = $display[$field];
            if ($field === 'count') {
                self::expect($number === 'auto' || (is_int($number) && $number >= 1 && $number <= 12),
                    "$path.count", 'Use auto or an integer from 1 to 12.');
            } else {
                self::expect((is_int($number) || is_float($number)) && $number >= 8 && $number <= 80,
                    "$path.min_width_em", 'Use a number from 8 to 80.');
            }
        }
        if (array_key_exists('gap', $display)) {
            self::oneOf($display['gap'], ['none', 'small', 'normal', 'large'], "$path.gap");
        }
    }

    private static function fragment(mixed $value, string $path): void
    {
        self::expect(is_array($value) && isset($value['kind']), "$path.kind", 'Supply a media fragment kind.');
        self::oneOf($value['kind'], ['region', 'page', 'time'], "$path.kind");
        $coordinates = match ($value['kind']) {
            'region' => ['x', 'y', 'width', 'height'],
            'page' => ['number'],
            'time' => ['start_ms', 'end_ms'],
        };
        $fragment = self::object($value, $path, ['kind', 'revision', ...$coordinates]);
        self::positiveInteger($fragment['revision'], "$path.revision");
        foreach ($coordinates as $field) {
            $minimum = in_array($field, ['x', 'y', 'start_ms'], true) ? 0 : 1;
            self::expect(is_int($fragment[$field]) && $fragment[$field] >= $minimum, "$path.$field", "Use an integer of at least $minimum.");
        }
        if ($fragment['kind'] === 'time') {
            self::expect($fragment['end_ms'] > $fragment['start_ms'], "$path.end_ms", 'Choose an end after the start.');
        }
    }

    private static function extensions(array $value, string $path): void
    {
        if (array_key_exists('required_features', $value)) {
            self::expect($value['required_features'] === [], "$path.required_features", 'V1 has no registered extension features.');
        }
        if (array_key_exists('extensions', $value)) {
            $extensions = $value['extensions'];
            self::expect(is_array($extensions) && !array_is_list($extensions), "$path.extensions", 'Use an object with namespaced keys.');
            foreach (array_keys($extensions) as $key) {
                self::expect(is_string($key) && strlen($key) <= 64 && preg_match('/\A[a-z][a-z0-9_-]*(?:\.[a-z][a-z0-9_-]*)+\z/', $key) === 1,
                    "$path.extensions", 'Use a namespaced key such as author.note.');
            }
        }
    }

    private static function budget(mixed $value, string $path, int $depth, int &$values, int &$bytes): void
    {
        self::expect(++$values <= self::MAX_VALUES && $depth <= 40, $path, 'Reduce the document size or nesting.');
        if (is_string($value)) {
            $bytes += strlen($value);
            self::expect($bytes <= self::MAX_BYTES && preg_match('//u', $value) === 1, $path, 'Use bounded UTF-8 text.');
        } elseif (is_array($value) || (is_object($value) && get_class($value) === \stdClass::class)) {
            foreach ((array)$value as $key => $child) {
                if (is_string($key)) {
                    $bytes += strlen($key);
                    self::expect(strlen($key) <= 128 && $bytes <= self::MAX_BYTES && preg_match('//u', $key) === 1,
                        $path, 'Use bounded UTF-8 member names.');
                }
                $childPath = is_array($value) && is_int($key) ? "{$path}[$key]" : self::memberPath($path, $key);
                self::budget($child, $childPath, $depth + 1, $values, $bytes);
            }
        } else {
            self::expect($value === null || is_bool($value) || is_int($value) || (is_float($value) && is_finite($value)),
                $path, 'Use JSON values.');
        }
    }

    private static function localized(mixed $value, string $path, int $maxBytes): void
    {
        $values = self::object($value, $path, [], ['fr', 'en']);
        foreach ($values as $lang => $text) {
            self::expect(is_string($text) && strlen($text) <= $maxBytes
                && preg_match('/[^\p{Z}\s\p{Cf}]/u', $text) === 1
                && preg_match('/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]|<\/?[a-z][^>]*>|<![^>]*>|<\?/i', $text) === 0,
                "$path.$lang", "Supply plain non-blank text of at most $maxBytes UTF-8 bytes.");
        }
    }

    private static function object(mixed $value, string $path, array $required, array $optional = []): array
    {
        self::expect(is_array($value) && !array_is_list($value), $path, 'Use a nonempty object.');
        foreach ($required as $field) {
            self::expect(array_key_exists($field, $value), "$path.$field", 'Supply this member.');
        }
        foreach (array_keys($value) as $field) {
            self::expect(in_array($field, $required, true) || in_array($field, $optional, true),
                self::memberPath($path, $field), 'Remove this unknown member.');
        }
        return $value;
    }

    private static function list(mixed $value, string $path, int $maximum): array
    {
        self::expect(is_array($value) && array_is_list($value) && $value !== [] && count($value) <= $maximum,
            $path, "Use an ordered list of 1 to $maximum items.");
        return $value;
    }

    private static function choices(mixed $value, array $allowed, string $path): array
    {
        $choices = self::list($value, $path, count($allowed));
        $seen = [];
        foreach ($choices as $index => $choice) {
            $choicePath = "{$path}[$index]";
            self::oneOf($choice, $allowed, $choicePath);
            self::expect(!isset($seen[$choice]), $choicePath, 'Choose each item once.');
            $seen[$choice] = true;
        }
        return $choices;
    }

    private static function id(mixed $value, string $path): void
    {
        self::expect(is_string($value) && preg_match('/\A[A-Za-z0-9][A-Za-z0-9_-]{0,63}\z/', $value) === 1,
            $path, 'Use a stable ASCII identifier of 1 to 64 characters.');
    }

    private static function positiveInteger(mixed $value, string $path): void
    {
        self::expect(is_int($value) && $value > 0, $path, 'Use a positive integer.');
    }

    private static function oneOf(mixed $value, array $allowed, string $path): void
    {
        self::expect(in_array($value, $allowed, true), $path, 'Choose one of: ' . implode(', ', $allowed) . '.');
    }

    private static function memberPath(string $path, int|string $member): string
    {
        return preg_match('/\A[A-Za-z_][A-Za-z0-9_]*\z/', (string)$member) === 1
            ? "$path.$member" : $path . '[' . json_encode((string)$member, JSON_INVALID_UTF8_SUBSTITUTE) . ']';
    }

    private static function expect(bool $condition, string $path, string $message): void
    {
        if (!$condition) {
            throw new DomainException("$path: $message");
        }
    }
}

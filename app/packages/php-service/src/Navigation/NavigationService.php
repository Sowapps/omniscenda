<?php
declare(strict_types=1);

namespace Omniscenda\Knowledge\Navigation;

use Normalizer;
use RuntimeException;
use Throwable;
use Omniscenda\Knowledge\{Failure, JsonCodec, ReadRequest, Refusal};

final readonly class NavigationService
{
    public function __construct(private JsonCodec $codec, private ?string $cursorKey) {}

    public function handle(mixed $value, ?ProjectionHost $host): array
    {
        try {
            $request = NavigationRequest::from($value);
            if ($host === null) {
                throw new Refusal(Failure::Policy);
            }
            $view = $host->open($request->snapshot);
            if ($view === null || $view->snapshot !== $request->snapshot) {
                throw new Refusal(Failure::Unknown);
            }
            $projection = $request->operation === 'search'
                ? $this->search($request, $view)
                : $this->traverse($request, $view);
            return [
                'contract' => ReadRequest::CONTRACT,
                'status' => 'ok',
                'result' => [
                    'operation' => $request->operation,
                    'snapshot' => $view->snapshot,
                    'answerability' => 'abstain',
                    ...$projection,
                ],
                'error' => null,
            ];
        } catch (Refusal $error) {
            return $error->failure->response();
        } catch (Throwable) {
            return Failure::Internal->response();
        }
    }

    private static function fold(string $text): string
    {
        $normalized = Normalizer::normalize($text, Normalizer::FORM_C);
        if ($normalized === false) {
            throw new RuntimeException('Invalid UTF-8 in projected text.');
        }
        $folded = Normalizer::normalize(mb_convert_case($normalized, MB_CASE_FOLD, 'UTF-8'), Normalizer::FORM_C);
        if ($folded === false) {
            throw new RuntimeException('Unicode normalization failed.');
        }
        return $folded;
    }

    private function search(NavigationRequest $request, AuthorizedView $view): array
    {
        if ($this->cursorKey === null || strlen($this->cursorKey) < 32) {
            throw new Refusal(Failure::Policy);
        }
        $needle = $request->text === null ? null : self::fold($request->text);
        $language = $request->language === null ? null : self::fold($request->language);
        $records = $view->recordsById;
        if ($request->identifier !== null) {
            $record = $records[':' . $request->identifier] ?? null;
            $records = $record === null ? [] : [$record];
        }
        $candidates = [];
        foreach ($records as $record) {
            if (($needle !== null && !str_contains(self::fold($record->label), $needle)) ||
                ($language !== null && self::fold($record->language) !== $language)) {
                continue;
            }
            $candidates[] = [...$record->fields(), 'status' => 'candidate'];
        }

        $offset = 0;
        $next = null;
        $count = count($candidates);
        if ($request->cursor !== null || $count > $request->limit) {
            $body = $this->codec->encode([
                'os-service/1/php-navigation/search/1',
                $view->snapshot, $view->audience, $view->scope, $view->purpose,
                [$request->identifier, $needle, $language, $request->limit],
                $candidates,
            ]);
            $sign = fn (int $position): string => $position . '.' .
                hash_hmac('sha256', $body . "\x00" . $position, $this->cursorKey);
            if ($request->cursor !== null) {
                $offset = (int) strstr($request->cursor, '.', true);
                if ($offset >= $count || !hash_equals($sign($offset), $request->cursor)) {
                    throw new Refusal(Failure::Invalid);
                }
            }
            if ($offset + $request->limit < $count) {
                $next = $sign($offset + $request->limit);
            }
        }
        return [
            'candidates' => array_slice($candidates, $offset, $request->limit),
            'next_cursor' => $next,
        ];
    }

    private function traverse(NavigationRequest $request, AuthorizedView $view): array
    {
        $root = ':' . $request->target;
        if (!isset($view->recordsById[$root])) {
            throw new Refusal(Failure::Unknown);
        }
        $adjacent = $request->depth === 0 ? [] : $this->adjacency($request, $view);
        $depths = [$root => 0];
        $queue = [$root];
        $records = $relations = [];
        for ($index = 0; $index < count($queue); $index++) {
            $node = $queue[$index];
            $depth = $depths[$node];
            $records[] = [...$view->recordsById[$node]->fields(), 'depth' => $depth];
            if ($depth === $request->depth) {
                continue;
            }
            $neighbors = $adjacent[$node] ?? [];
            ksort($neighbors, SORT_STRING);
            foreach ($neighbors as $neighbor => $edges) {
                if (!isset($depths[$neighbor]) && count($queue) < $request->limit) {
                    $depths[$neighbor] = $depth + 1;
                    $queue[] = $neighbor;
                }
                if (isset($depths[$neighbor])) {
                    $relations += $edges;
                }
            }
        }
        // Every returned edge has the selected role. Sort by stored source and target.
        ksort($relations, SORT_STRING);
        return ['records' => $records, 'relations' => array_values($relations)];
    }

    private function adjacency(NavigationRequest $request, AuthorizedView $view): array
    {
        $adjacent = [];
        foreach ($view->relations as $relation) {
            $source = ':' . $relation->source;
            $target = ':' . $relation->target;
            if ($relation->role !== $request->role || !isset($view->recordsById[$source], $view->recordsById[$target])) {
                continue;
            }
            $key = $source . "\x00" . $target;
            $fields = $relation->fields();
            if ($request->direction !== 'incoming') {
                $adjacent[$source][$target][$key] = $fields;
            }
            if ($request->direction !== 'outgoing') {
                $adjacent[$target][$source][$key] = $fields;
            }
        }
        return $adjacent;
    }
}

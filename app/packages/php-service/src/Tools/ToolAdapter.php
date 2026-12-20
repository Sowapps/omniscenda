<?php
declare(strict_types=1);

namespace Omniscenda\Tools;

use Closure;
use InvalidArgumentException;
use JsonException;
use stdClass;
use Throwable;
use Omniscenda\Knowledge\Failure;
use Omniscenda\Knowledge\HostContext;
use Omniscenda\Knowledge\ReadRequest;
use Omniscenda\Knowledge\Refusal;

final class UnknownTool extends InvalidArgumentException {}

final readonly class ToolAdapter
{
    private const TOOLS = [
        'get_knowledge' => 'Read an authorized extract by exact target and snapshot, with bounded depth.',
        'get_citation' => 'Read an authorized citation by exact target and snapshot.',
    ];

    private Closure $handle;
    private Closure $encode;

    /**
     * @param callable(stdClass, HostContext): array $handle
     * @param callable(array): string $encode Exact UTF-8 service response encoder.
     */
    public function __construct(callable $handle, private ?HostContext $context, callable $encode)
    {
        $this->handle = Closure::fromCallable($handle);
        $this->encode = Closure::fromCallable($encode);
    }

    public static function capabilities(): array
    {
        return ['tools' => ['listChanged' => false]];
    }

    public static function listTools(): array
    {
        $tools = [];
        foreach (self::TOOLS as $name => $description) {
            $properties = ['target' => ['type' => 'string'], 'snapshot' => ['type' => 'string']];
            if ($name === 'get_knowledge') {
                $properties['max_depth'] = ['type' => 'integer', 'minimum' => 0, 'maximum' => 5, 'default' => 2];
            }
            $tools[] = [
                'name' => $name,
                'description' => $description,
                'inputSchema' => [
                    'type' => 'object',
                    'properties' => $properties,
                    'required' => ['target', 'snapshot'],
                    'additionalProperties' => false,
                ],
                'outputSchema' => self::outputSchema(),
                'annotations' => ['readOnlyHint' => true, 'openWorldHint' => false],
            ];
        }
        return $tools;
    }

    /** Accept the parsed MCP arguments object and return the fields of CallToolResult. */
    public function callTool(string $name, mixed $arguments): array
    {
        if (!isset(self::TOOLS[$name])) {
            throw new UnknownTool('Unknown tool.');
        }
        if (!$arguments instanceof stdClass ||
            property_exists($arguments, 'contract') || property_exists($arguments, 'operation')) {
            return self::error(Failure::Invalid);
        }
        $request = (object) [
            'contract' => ReadRequest::CONTRACT,
            'operation' => $name,
            ...get_object_vars($arguments),
        ];
        try {
            // Use the same input validation as the PHP read service.
            $read = ReadRequest::from($request);
            $compact = json_encode($request, JSON_THROW_ON_ERROR | JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
            if (strlen($compact) > ReadRequest::MAX_BYTES) {
                return self::error(Failure::Invalid);
            }
        } catch (Refusal | JsonException) {
            return self::error(Failure::Invalid);
        }
        if ($this->context === null) {
            return self::error(Failure::Policy);
        }
        try {
            return $this->mapResponse(($this->handle)($request, $this->context), $read);
        } catch (Throwable) {
            return self::error(Failure::Internal);
        }
    }

    private function mapResponse(array $response, ReadRequest $read): array
    {
        if (count($response) !== 4 || ($response['contract'] ?? null) !== ReadRequest::CONTRACT ||
            !isset($response['status']) || !array_key_exists('result', $response) ||
            !array_key_exists('error', $response)) {
            return self::error(Failure::Internal);
        }
        $result = $response['result'];
        $error = $response['error'];
        if ($response['status'] === 'error' && $result === null && is_array($error) && count($error) === 2 &&
            is_string($error['code'] ?? null) && is_string($error['message'] ?? null)) {
            return self::error(Failure::tryFrom($error['code']) ?? Failure::Internal);
        }
        $identity = $result instanceof stdClass ? get_object_vars($result) : $result;
        if ($response['status'] !== 'ok' || $error !== null || !is_array($identity) ||
            ($identity['target'] ?? null) !== $read->target || ($identity['snapshot'] ?? null) !== $read->snapshot) {
            return self::error(Failure::Internal);
        }
        $text = ($this->encode)($response);
        if (!is_string($text) || !str_starts_with(ltrim($text), '{') || !json_validate($text)) {
            return self::error(Failure::Internal);
        }
        return self::toolResult($response, $text, false);
    }

    private static function error(Failure $failure): array
    {
        $response = $failure->response();
        $text = json_encode($response, JSON_THROW_ON_ERROR | JSON_UNESCAPED_SLASHES);
        return self::toolResult($response, $text, true);
    }

    private static function toolResult(array $response, string $text, bool $isError): array
    {
        return [
            'structuredContent' => $response,
            'content' => [['type' => 'text', 'text' => $text]],
            'isError' => $isError,
        ];
    }

    private static function outputSchema(): array
    {
        return [
            'type' => 'object',
            'properties' => [
                'contract' => ['const' => ReadRequest::CONTRACT],
                'status' => ['enum' => ['ok', 'error']],
                'result' => (object) [],
                'error' => (object) [],
            ],
            'required' => ['contract', 'status', 'result', 'error'],
            'additionalProperties' => false,
            'oneOf' => [
                ['properties' => [
                    'status' => ['const' => 'ok'],
                    'result' => [
                        'type' => 'object',
                        'properties' => ['target' => ['type' => 'string'], 'snapshot' => ['type' => 'string']],
                        'required' => ['snapshot', 'target'],
                    ],
                    'error' => ['type' => 'null'],
                ]],
                ['properties' => [
                    'status' => ['const' => 'error'],
                    'result' => ['type' => 'null'],
                    'error' => [
                        'type' => 'object',
                        'properties' => [
                            'code' => ['enum' => array_column(Failure::cases(), 'value')],
                            'message' => ['type' => 'string', 'maxLength' => 64],
                        ],
                        'required' => ['code', 'message'],
                        'additionalProperties' => false,
                    ],
                ]],
            ],
        ];
    }
}

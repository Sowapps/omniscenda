<?php
declare(strict_types=1);

namespace Omniscenda\Service;

use JsonException;
use stdClass;
use Throwable;
use Omniscenda\Knowledge\{ExactJson, Failure, KnowledgeService, ReadRequest};
use Omniscenda\Knowledge\Navigation\NavigationService;
use Omniscenda\Json\{JsonCodecException, JsonNumber, JsonObject, LosslessJsonCodec};
use Omniscenda\Proposal\{FileReceiptStore, ProposalService};
use Omniscenda\Export\{ExportService, LinuxDirectoryRename};
use Omniscenda\Tools\ToolAdapter;

final readonly class Application
{
    public ExactJson $json;
    public Host $host;
    private LosslessJsonCodec $wire;
    private KnowledgeService $read;
    private NavigationService $navigation;
    private ProposalService $proposals;
    private ExportService $export;

    public function __construct(string $state, bool $extensions = false, string $profile = 'optics')
    {
        $this->wire = new LosslessJsonCodec();
        $this->json = new ExactJson($this->wire);
        $this->host = new Host($this->json, $this->wire, $state, $extensions, $profile);
        $this->read = new KnowledgeService($this->json);
        $this->navigation = new NavigationService($this->json, str_repeat("\x42", 32));
        $this->proposals = new ProposalService($this->wire, new FileReceiptStore($state . '/receipts'));
        $this->export = new ExportService($this->wire, new LinuxDirectoryRename());
    }

    public static function local(): self
    {
        $label = getenv('OS_OPTICS_STATE');
        $label = $label === false ? 'demo' : $label;
        if (preg_match('/\A[a-z0-9][a-z0-9-]{0,40}\z/', $label) !== 1) {
            throw new \InvalidArgumentException('Invalid local state label.');
        }
        $state = dirname(__DIR__) . '/scratch/' . $label;
        if (is_dir($state) && realpath($state) !== $state) {
            throw new \InvalidArgumentException('Invalid local state directory.');
        }
        return new self($state, getenv('OS_OPTICS_EXTENSIONS') === '1', getenv('OS_OPTICS_PROFILE') ?: 'optics');
    }

    public function request(string $bytes, ?string $expectedOperation = null): array
    {
        try {
            if (strlen($bytes) > ReadRequest::MAX_BYTES) {
                return Failure::Invalid->response();
            }
            $request = $this->wire->decode($bytes);
            if (!$request instanceof JsonObject || !$request->has('operation') || self::containsNegativeIntegerZero($request)) {
                return Failure::Invalid->response();
            }
            $operation = $request->get('operation');
            if ($expectedOperation !== null && $operation !== $expectedOperation) {
                return Failure::Invalid->response();
            }
            if ($operation === 'get_knowledge' || $operation === 'get_citation') {
                return $this->read->handle($this->json->toServiceValue($request), $this->host->read);
            }
            if (!in_array($operation, ['search', 'traverse', 'submit_proposal', 'get_proposal_status', 'export_package'], true)) {
                return Failure::Invalid->response();
            }
            if (!$this->host->extensions) {
                return Failure::Unknown->response();
            }
            return match ($operation) {
                'search', 'traverse' => $this->navigation->handle($this->json->toServiceValue($request), $this->host),
                'submit_proposal', 'get_proposal_status' => $this->proposals->handle($request, $this->host->proposal()),
                'export_package' => $this->export($request),
            };
        } catch (JsonException | JsonCodecException) {
            return Failure::Invalid->response();
        } catch (Throwable) {
            return Failure::Internal->response();
        }
    }

    private function export(JsonObject $request): array
    {
        $response = $this->json->toServiceValue(
            $this->export->handle($request, $this->host, $this->host->state . '/package'),
        );
        if ($response->error !== null) {
            $response->error = get_object_vars($response->error);
        }
        return get_object_vars($response);
    }

    public function mcp(): ToolAdapter
    {
        return new ToolAdapter(
            fn (stdClass $request): array => $this->request($this->json->encode($request)),
            $this->host->read,
            $this->json->encode(...),
        );
    }

    private static function containsNegativeIntegerZero(mixed $value): bool
    {
        if ($value instanceof JsonNumber) {
            return $value->lexeme === '-0';
        }
        if ($value instanceof JsonObject) {
            foreach ($value->members as [, $member]) {
                if (self::containsNegativeIntegerZero($member)) {
                    return true;
                }
            }
        } elseif (is_array($value)) {
            foreach ($value as $member) {
                if (self::containsNegativeIntegerZero($member)) {
                    return true;
                }
            }
        }
        return false;
    }
}

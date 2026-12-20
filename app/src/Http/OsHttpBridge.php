<?php

declare(strict_types=1);

namespace App\Http;

use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\HttpFoundation\ResponseHeaderBag;
use Omniscenda\Knowledge\ReadRequest;
use Omniscenda\Service\Http;

final readonly class OsHttpBridge
{
    public function __construct(private Http $http)
    {
    }

    /** A null operation asks the HTTP service for its rejection of an unmatched request. */
    public function handle(?string $operation, Request $request): Response
    {
        $server = $request->server;
        $body = stream_get_contents($request->getContent(true), ReadRequest::MAX_BYTES + 1);
        $result = $this->http->dispatchRouted(
            $operation,
            $server->getString('REQUEST_METHOD'),
            $server->getString('REQUEST_URI'),
            $body === false ? '' : $body,
            [
                'content_length' => $server->getString('CONTENT_LENGTH'),
                'content_type' => $server->getString('CONTENT_TYPE'),
                'transfer_encoding' => $server->getString('HTTP_TRANSFER_ENCODING'),
            ],
        );

        $response = new Response($result['body'], $result['status']);
        $response->headers = new class($result['headers']) extends ResponseHeaderBag {
            protected function computeCacheControlValue(): string
            {
                // the HTTP service already sets the complete cache policy.
                return $this->getCacheControlHeader();
            }
        };
        return $response;
    }
}

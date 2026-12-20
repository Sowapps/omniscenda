<?php

declare(strict_types=1);

namespace App\Controller;

use App\Http\OsHttpBridge;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\Routing\Attribute\Route;

final readonly class OsApiController
{
    public function __construct(private OsHttpBridge $bridge)
    {
    }

    #[Route('/v1/knowledge/{id}', name: 'os_get_knowledge', methods: ['GET'], defaults: ['_os_operation' => 'get_knowledge'])]
    #[Route('/v1/citations/{id}', name: 'os_get_citation', methods: ['GET'], defaults: ['_os_operation' => 'get_citation'])]
    #[Route('/v1/search', name: 'os_search', methods: ['POST'], defaults: ['_os_operation' => 'search'])]
    #[Route('/v1/traverse', name: 'os_traverse', methods: ['POST'], defaults: ['_os_operation' => 'traverse'])]
    #[Route('/v1/proposals', name: 'os_submit_proposal', methods: ['POST'], defaults: ['_os_operation' => 'submit_proposal'])]
    #[Route('/v1/proposals/{proposal_id}', name: 'os_get_proposal_status', methods: ['GET'], defaults: ['_os_operation' => 'get_proposal_status'])]
    #[Route('/v1/exports', name: 'os_export_package', methods: ['POST'], defaults: ['_os_operation' => 'export_package'])]
    public function __invoke(Request $request, string $_os_operation): Response
    {
        return $this->bridge->handle($_os_operation, $request);
    }
}

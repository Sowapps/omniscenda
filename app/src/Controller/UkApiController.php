<?php

declare(strict_types=1);

namespace App\Controller;

use App\Http\UkHttpBridge;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\Routing\Attribute\Route;

final readonly class UkApiController
{
    public function __construct(private UkHttpBridge $bridge)
    {
    }

    #[Route('/v1/knowledge/{id}', name: 'uk_get_knowledge', methods: ['GET'], defaults: ['_uk_operation' => 'get_knowledge'])]
    #[Route('/v1/citations/{id}', name: 'uk_get_citation', methods: ['GET'], defaults: ['_uk_operation' => 'get_citation'])]
    #[Route('/v1/search', name: 'uk_search', methods: ['POST'], defaults: ['_uk_operation' => 'search'])]
    #[Route('/v1/traverse', name: 'uk_traverse', methods: ['POST'], defaults: ['_uk_operation' => 'traverse'])]
    #[Route('/v1/proposals', name: 'uk_submit_proposal', methods: ['POST'], defaults: ['_uk_operation' => 'submit_proposal'])]
    #[Route('/v1/proposals/{proposal_id}', name: 'uk_get_proposal_status', methods: ['GET'], defaults: ['_uk_operation' => 'get_proposal_status'])]
    #[Route('/v1/exports', name: 'uk_export_package', methods: ['POST'], defaults: ['_uk_operation' => 'export_package'])]
    public function __invoke(Request $request, string $_uk_operation): Response
    {
        return $this->bridge->handle($_uk_operation, $request);
    }
}

<?php

declare(strict_types=1);

namespace App\PrivateV1;

use Symfony\Component\HttpFoundation\{JsonResponse, Request, Response};

final class Hosted
{
    /** The web server establishes HTTPS. Never infer proxy trust from a request header. */
    public static function check(Request $request, string $home): ?Response
    {
        $origin = (string)getenv('OS_PUBLIC_ORIGIN');
        $host = substr($origin, 8);
        $unavailable = new JsonResponse(['error'=>'Service unavailable.'], 503);
        if (!str_starts_with($origin, 'https://') || !str_contains($host, '.')
            || !filter_var($host, FILTER_VALIDATE_DOMAIN, FILTER_FLAG_HOSTNAME)
            || !in_array(getenv('OS_READER_MODE'), [false, '', 'public', 'restricted'], true)
            || !in_array(getenv('OS_PAGE_MODE'), [false, '', 'pages'], true)) {
            return $unavailable;
        }
        $read = in_array($request->getRealMethod(), ['GET','HEAD'], true);
        $probe = $read && $request->getRequestUri() === '/readyz';
        if ($request->headers->get('host') !== $host
            || $request->headers->get('origin', $origin) !== $origin
            || (!$probe && !$request->isSecure())) {
            return new JsonResponse(['error'=>'Invalid request origin.'], 403);
        }
        if ($home === '' || $home === '/' || realpath($home) !== $home
            || str_starts_with($home . '/', dirname(__DIR__, 2) . '/')
            || fileowner($home) !== posix_geteuid() || (fileperms($home) & 0777) !== 0700
            || !is_writable($home)) {
            return $unavailable;
        }
        foreach (['/application.sqlite','/requests/requests.sqlite3','/data/state.json'] as $name) {
            $path = $home . $name;
            if (realpath($path) !== $path || !is_file($path) || !is_readable($path)) {
                return $unavailable;
            }
        }
        if ($probe) {
            try {
                WikiMarkdown::checkInstallation();
            } catch (\Throwable) {
                return $unavailable;
            }
            return new Response('OK', 200, ['Content-Type'=>'text/plain']);
        }
        if ($read && explode('?', $request->getRequestUri(), 2)[0] === '/') {
            $language = $request->getPreferredLanguage(['en','fr']);
            return new Response('', 302, ['Location'=>"/$language/wiki/", 'Vary'=>'Accept-Language']);
        }
        return null;
    }
}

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
        // Private records stay out of the code. Only a working copy names an instance of its own there, away from the web root.
        if (str_starts_with($home . '/', dirname(__DIR__, 2) . '/') && $home !== StoragePath::working()
            || fileowner($home) !== posix_geteuid() || (fileperms($home) & 0777) !== 0700
            || !is_writable($home)) {
            return $unavailable;
        }
        if (!is_dir(StoragePath::check($home . '/keys'))) {
            return $unavailable;
        }
        foreach (['/application.sqlite','/requests/requests.sqlite3','/data/state.json'] as $name) {
            $path = StoragePath::check($home . $name);
            if (!is_file($path) || !is_readable($path)) {
                return $unavailable;
            }
        }
        if (!Application::submissionsOpen() && $request->getRealMethod() === 'POST'
            && $request->getRequestUri() === '/api/submit') {
            return self::legacySubmission($request, $home);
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

    public static function legacySubmission(Request $request, string $home): ?Response
    {
        // A named legacy author submits only to the mission in the current grant.
        // The shared role credential carries no such assignment.
        if (preg_match('/^Bearer (d1\.[!-~]{1,253})$/D', (string)$request->headers->get('authorization'), $auth)) {
            try {
                $actor = (new Access($home . '/keys'))->authenticate($auth[1]);
                if ($actor['role'] === 'author' && in_array('submit', $actor['operations'], true)) {
                    return null;
                }
            } catch (\DomainException) {
                return new JsonResponse(['error'=>'Access denied.'], 401);
            }
        }
        return new JsonResponse(['error'=>'Submissions are closed.'], 403);
    }
}

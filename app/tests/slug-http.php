<?php

declare(strict_types=1);

use App\PrivateV1\{PageHttp, Store};
use Symfony\Component\HttpFoundation\Request;

require dirname(__DIR__).'/vendor/autoload.php';
$home = sys_get_temp_dir().'/os-slug-http-'.bin2hex(random_bytes(10));
mkdir($home, 0700);
mkdir($home.'/data', 0700);
putenv("OS_KNOWLEDGE_HOME=$home/knowledge");
putenv("OS_PRIVATE_HOME=$home");
try {
    require __DIR__.'/slug-changes.php';
    (new Store($home.'/data'))->transaction(static function (array &$value) use ($beforeCorrection): array {
        $value = $beforeCorrection;
        return [];
    });
    foreach (['ath%C3%A9na', 'athena-divinite-hellas'] as $name) {
        $url = '/fr/wiki/'.$name;
        $redirect = PageHttp::serve(Request::create($url), $url, $home);
        slugExpect($redirect->getStatusCode() === 302
            && $redirect->headers->get('Location') === '/fr/wiki/athena', 'Public redirect even before correction');
    }
    $url = '/fr/wiki/athena';
    $page = PageHttp::serve(Request::create($url), $url, $home);
    slugExpect($page->getStatusCode() === 200 && str_contains($page->getContent(), 'Athéna'), 'Immediate public destination');
    (new Store($home.'/data'))->transaction(static function (array &$value) use ($restricted): array {
        $value = $restricted;
        return [];
    });
    foreach (['athena', 'athena-divinite-hellas'] as $name) {
        $url = '/fr/wiki/'.$name;
        $redirect = PageHttp::serve(Request::create($url), $url, $home);
        slugExpect($redirect->getStatusCode() === 302
            && $redirect->headers->get('Location') === '/fr/wiki/athena-deesse', 'Fact-free direct redirect for '.$url);
    }
    $url = '/fr/wiki/athena-deesse';
    $page = PageHttp::serve(Request::create($url), $url, $home);
    slugExpect($page->getStatusCode() === 200 && str_contains($page->getContent(), 'Athéna'), 'Destination is readable');
    echo "Verified direct HTTP redirects to the public primary after export rights change.\n";
} finally {
    if (is_file($home.'/data/state.json')) {
        unlink($home.'/data/state.json');
    }
    rmdir($home.'/data');
    rmdir($home);
}

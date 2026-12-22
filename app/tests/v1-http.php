<?php

declare(strict_types=1);

use App\PrivateV1\Application;
use Symfony\Component\HttpFoundation\Request;

require dirname(__DIR__) . '/vendor/autoload.php';

function exchange(string $home, string $method, string $path, array $data, ?string $cookie = null, ?string $key = null,
    string $requestId = 'demo-request'): array
{
    $server = ['CONTENT_TYPE'=>'application/json','HTTP_ORIGIN'=>'http://127.0.0.1:18090',
               'HTTP_IDEMPOTENCY_KEY'=>str_starts_with($path, '/v1/actors') || $path === '/v1/grants'
                   ? bin2hex(random_bytes(16)) : $requestId];
    if ($key !== null) {
        $server['HTTP_AUTHORIZATION'] = 'Bearer ' . $key;
    }
    $request = Request::create($server['HTTP_ORIGIN'].$path, $method, [],
        $cookie ? ['os_session'=>$cookie] : [], [], $server, json_encode((object)$data, JSON_THROW_ON_ERROR));
    $result = Application::route($request, $path, $home);
    $session = $result->headers->getCookies()[0] ?? null;
    return [$result->getStatusCode(), json_decode($result->getContent(), true, 32, JSON_THROW_ON_ERROR), $session];
}

function verify(bool $condition, string $label): void
{
    if (!$condition) {
        throw new RuntimeException($label);
    }
}

$home = $argv[1];
$key = file_get_contents($home . '/keys/founder.key');
$path = '/v1/knowledge-requests';
verify(exchange($home, 'GET', $path, [])[0] === 401, 'Anonymous actor');
[$code, $actor, $session] = exchange($home, 'POST', '/v1/session', [], null, $key);
verify($code === 200 && $session?->isHttpOnly() && $session->getSameSite() === 'strict'
    && !isset($actor['session']), 'Private session');
$token = $session->getValue();
[$code, $item] = exchange($home, 'POST', $path, ['text'=>'Émile Beaumont', 'locale'=>'fr'], $token);
verify($code === 200 && $item['state'] === 'satisfied', 'Session creation of knowledge request');
[$code, $detail] = exchange($home, 'GET', $path . '/' . $item['id'], [], null, $key);
verify($code === 200 && $detail === $item, 'Bearer detail');
putenv('OS_READER_MODE=restricted');
$wiki = '/fr/wiki/';
$signed = Request::create($wiki, 'GET', [], ['os_session'=>$token]);
verify(App\PrivateV1\Visitor::serve($signed, $wiki, $home)->isSuccessful(), 'Session wiki');
verify(App\PrivateV1\Visitor::serve(Request::create($wiki), $wiki, $home)->isRedirect(), 'Visitor sign in');
putenv('OS_READER_MODE=public');
verify(exchange($home, 'POST', $path, ['text'=>'Other'], $token)[0] === 409, 'Duplicate key conflict');

[$code, $partial] = exchange($home, 'POST', $path,
    ['text'=>'Emile Beaumont: birth date and birthplace', 'locale'=>'en'], $token, requestId:'partial');
verify($code === 200 && $partial['state'] === 'partially-satisfied', 'Partial answer on submission');
$reviewPath = $path . '/' . $partial['id'] . '/assessments';
$assessment = end($partial['history'])['assessment'];
$review = ['revision'=>1, 'previousAssessmentId'=>$assessment['id'], 'action'=>'resolve',
    'assessment'=>['reason'=>'Check the published register', 'guideRevision'=>'coverage-1',
        'parts'=>[['id'=>'need', 'disposition'=>'answered']]]];
[$code, $checked] = exchange($home, 'POST', $reviewPath, $review, $token, requestId:'recheck');
verify($code === 200 && $checked['state'] === 'partially-satisfied', 'Recheck returns partial coverage');
$assessment = end($checked['history'])['assessment'];
$review['previousAssessmentId'] = $assessment['id'];
$review['action'] = 'review';
$review['assessment']['parts'] = [['id'=>'need', 'disposition'=>'gap', 'target'=>[
    'identity'=>'person-1', 'predicate'=>'birth_place', 'qualifiers'=>(object)['region'=>'synthetic'],
    'period'=>null, 'language'=>'en', 'intendedUse'=>null]]];
[$code, $linked] = exchange($home, 'POST', $reviewPath, $review, $token, requestId:'link-gap');
$parts = end($linked['history'])['assessment']['parts'];
verify($code === 200 && $linked['state'] === 'partially-satisfied'
    && $parts[0]['answer']['value'] === '1905-04-03'
    && $parts[0]['answer']['references'][1]['locator'] === 'Folio 8'
    && isset($parts[1]['targetId']), 'Review preserves the active answer and citation');
verify(exchange($home, 'POST', $reviewPath, $review, $token, requestId:'link-gap')[1] === $linked, 'Review replay');
verify(exchange($home, 'POST', $reviewPath, $review, $token, requestId:'stale-review')[0] === 409, 'Stale review');
$review['previousAssessmentId'] = end($linked['history'])['assessment']['id'];
$review['action'] = 'resolve';
$review['assessment']['parts'] = [];
[$code, $checked] = exchange($home, 'POST', $reviewPath, $review, $token, requestId:'recheck-after-link');
verify($code === 200 && end($checked['history'])['assessment']['parts'][1]['targetId'] === $parts[1]['targetId'],
    'Coverage recheck preserves the reviewed target while the gap remains');

[$code, $multi] = exchange($home, 'POST', $path,
    ['text'=>'Emile Beaumont: birth date and birthplace and height', 'locale'=>'en'], $token, requestId:'multiple-gaps');
$assessment = end($multi['history'])['assessment'];
verify($code === 200 && count($assessment['parts']) === 3, 'Two independent gaps');
$review = ['revision'=>1, 'previousAssessmentId'=>$assessment['id'], 'action'=>'review',
    'assessment'=>['reason'=>'Keep the other lead active', 'guideRevision'=>'coverage-1',
        'parts'=>[['id'=>$assessment['parts'][1]['id'], 'disposition'=>'clarification']]]];
[$code, $amended] = exchange($home, 'POST', $path . '/' . $multi['id'] . '/assessments', $review, $token,
    requestId:'one-of-two-gaps');
$after = end($amended['history'])['assessment']['parts'];
verify($code === 200 && $amended['state'] === 'partially-satisfied'
    && $after[0] === $assessment['parts'][0] && $after[1]['disposition'] === 'clarification'
    && $after[2] === $assessment['parts'][2], 'A review changes only the selected gap');

verify(exchange($home, 'POST', '/v1/session/logout', [], $token)[0] === 200, 'Sign out');
verify(exchange($home, 'GET', $path, [], $token)[0] === 401, 'Session invalidation');
echo "Session, bearer, replay conflict and sign-out passed.\n";

$personal = bin2hex(random_bytes(32));
[$code,$registered] = exchange($home, 'POST', '/v1/actors',
    ['identityRef'=>'directory:tester','kind'=>'human','fingerprint'=>hash('sha256', $personal)], null, $key);
verify($code === 200, 'Registration');
[$code,, $session] = exchange($home,'POST','/v1/session',[],null,$personal);
verify($code === 200 && $session, 'Sign in');
$token = $session->getValue();
verify(exchange($home,'GET',$path,[],$token)[0] === 403, 'Registration grants no private access');
[$code] = exchange($home, 'POST', '/v1/grants', ['principal'=>$registered['id'],
    'actions'=>['A20','A21'], 'ceiling'=>1, 'expires'=>time()+600], null, $key);
verify($code === 200, 'Read grant');
verify(exchange($home, 'GET', $path, [], $token)[1]['requests'] === [], 'Separate private queues');
verify(exchange($home, 'GET', $path.'/'.$item['id'], [], $token)[0] === 404, 'Private request');

putenv('OS_READER_MODE=restricted');
$all = array_keys(array_filter(Application::operations(),
    static fn(array $op, string $id): bool => str_starts_with($id, 'R') && $op['access'] === 'public',
    ARRAY_FILTER_USE_BOTH
));
$visit = static function (string $url, string $accept = '') use ($home, $token): Symfony\Component\HttpFoundation\Response {
    $request = Request::create($url, 'GET', [], ['os_session'=>$token], [], ['HTTP_ACCEPT'=>$accept]);
    return App\PrivateV1\Visitor::serve($request, $url, $home);
};
$package = '/api/reader/package';
$currentType = 'application/vnd.os.pages+json';
$oldType = 'application/vnd.uk.pages+json';
foreach ([array_values(array_diff($all, ['R13'])), ['R13']] as $step=>$grant) {
    [$code] = exchange($home, 'POST', '/v1/grants', ['principal'=>$registered['id'],
        'actions'=>$grant, 'ceiling'=>1, 'expires'=>time()+600], null, $key);
    verify($code === 200, 'Read grant registration');
    verify($visit($wiki)->getStatusCode() === ($step ? 200 : 403), 'Reader decision');
    if (!$step) {
        foreach ([$package, '/media/missing', '/api/reader'] as $url) {
            verify($visit($url, $oldType)->getStatusCode() === 403, 'Partial grants refused');
        }
    }
}
foreach ([$currentType, $oldType] as $type) {
    $response = $visit($package, $type);
    verify($response->getStatusCode() === 200 && $response->headers->get('Content-Type') === $type,
        'Composed package negotiation');
    $content = json_decode($response->getContent(), true, 96, JSON_THROW_ON_ERROR);
    verify(isset($content['pages']) && $content === ($previous ?? $content), 'Same authorized pages');
    $previous = $content;
}
verify($visit($package, 'application/vnd.uk.unknown')->getStatusCode() === 406, 'No silent fallback');
putenv('OS_PAGE_MODE=legacy');
verify($visit($package, $oldType)->getStatusCode() === 406, 'Legacy mode isolation');
putenv('OS_PAGE_MODE');
putenv('OS_READER_MODE=public');
$actorPath = '/v1/actors/'.$registered['id'];
[$code,$hold] = exchange($home,'POST',$actorPath.'/suspensions',
    ['revision'=>1,'scope'=>'*','reason'=>'Pause'],null,$key);
verify($code === 200, 'Global suspension');
putenv('OS_READER_MODE=restricted');
verify($visit($wiki)->getStatusCode() === 403, 'Suspended reader refused');
putenv('OS_READER_MODE=public');
[$code] = exchange($home,'POST',$actorPath.'/restorations',
    ['revision'=>2,'scope'=>'*','suspensionId'=>$hold['suspensionId'],'reviewRef'=>'audit-1','reason'=>'Reviewed'],null,$key);
verify($code === 200, 'Restoration');
verify(exchange($home,'GET',$path,[],$token)[0] === 401, 'Revoked session stays closed');
echo "Scoped personal credentials and global session invalidation passed.\n";

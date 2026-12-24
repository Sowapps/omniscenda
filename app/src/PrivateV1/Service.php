<?php

declare(strict_types=1);

namespace App\PrivateV1;

use DomainException;
use JsonException;
use RuntimeException;
use Omniscenda\Knowledge\ExactJson;
use Omniscenda\Json\LosslessJsonCodec;

final readonly class Service
{
    public const MAX_BYTES = 262144;

    private string $home;

    public function __construct(string $home)
    {
        $this->home = $home = StoragePath::instance($home);
        foreach ([$home, "$home/keys", "$home/data"] as $path) {
            if (is_link($path) || !is_dir($path) || fileowner($path) !== posix_geteuid()
                || (fileperms($path) & 0077) !== 0) {
                throw new RuntimeException('Private directory unavailable.');
            }
        }
    }

    public function grant(string $role, bool $issue): void
    {
        $this->locked(LOCK_EX, function () use ($role, $issue) {
            $access = new Access($this->home . '/keys');
            if ($issue) {
                $access->issue($role);
            } else {
                $access->revoke($role);
            }
        });
    }

    /** CLI only. The caller cannot supply or replace content. */
    public function installProject(string $key): array
    {
        return $this->locked(LOCK_SH, function () use ($key): array {
            $actor = (new Access($this->home . '/keys'))->authenticate($key);
            if ($actor['role'] !== 'founder') {
                throw new DomainException('Founder access required.');
            }
            return (new Store($this->home . '/data'))->transaction(
                static fn(array &$state): array => ProjectArticle::install($state, $actor['id'])
            );
        });
    }

    /** CLI-only correction of one reviewed article within its existing release terms. */
    public function correct(string $key, array $row, array $plan, string $digest, array $reviews = []): array
    {
        return $this->locked(LOCK_SH, function () use ($key, $row, $plan, $digest, $reviews): array {
            $actor = (new Access($this->home . '/keys'))->authenticate($key);
            if ($actor['role'] !== 'founder') {
                throw new DomainException('Founder access required.');
            }
            return (new Store($this->home . '/data'))->transaction(static function (array &$state) use (
                $actor, $row, $plan, $digest, $reviews
            ): array {
                $id = $row['id'];
                $old = $state['catalog'][$id] ?? null;
                $reason = is_string($plan['reason'] ?? null) ? trim($plan['reason']) : '';
                if (!$old || ($plan['version'] ?? null) !== $state['version']
                    || $state['version'] === PHP_INT_MAX
                    || ($plan['previous'] ?? '') !== $old['evidenceDigest']
                    || $row['revision'] !== $old['revision'] + 1
                    || $reason === '' || strlen($reason) > 5000) {
                    throw new DomainException('Stale or incomplete correction.');
                }
                foreach (['title','type','lang','policy'] as $field) {
                    if ($row[$field] !== $old[$field]) {
                        throw new DomainException('Correction changes a protected field.');
                    }
                }
                $updated = array_replace($old, array_intersect_key($row, array_flip([
                    'revision','lead','sections','facts','variants','evidenceDigest',
                ])));
                $replacement = null;
                if (array_key_exists('sourceReplacement', $plan)) {
                    if (!empty($state['pageBodies'][$id]) || isset($state['heads'][$id])) {
                        throw new DomainException('Independent page composition or workflow release requires separate review.');
                    }
                    $replacement = SourceReplacement::review($old, $row, $plan, $reviews);
                    $updated['sources'] = $row['sources'];
                    $updated['relations'] = $row['relations'];
                    unset($updated['leadRefs']);
                    if (isset($row['leadRefs'])) {
                        $updated['leadRefs'] = $row['leadRefs'];
                    }
                } elseif ($row['sources'] !== $old['sources'] || $row['relations'] !== $old['relations']
                    || ($row['leadRefs'] ?? []) !== ($old['leadRefs'] ?? [])) {
                    throw new DomainException('Correction changes a protected field.');
                }
                $candidate = $state;
                $candidate['catalog'][$id] = $updated;
                $catalog = $replacement === null ? $candidate['catalog'] : PageAdmission::catalog($candidate);
                $visible = Subject::index(Visitor::project($catalog, $row['lang'], false))[$id] ?? [];
                foreach (['facts','sections','sources'] as $field) {
                    if (!isset($visible[$field]) || count($visible[$field]) !== count($row[$field])) {
                        throw new DomainException('Incomplete or withdrawn correction.');
                    }
                }
                PageLibrary::reserve($state);
                $state['catalogVersions'][$id][] = $old;
                $state['catalog'][$id] = $updated;
                PageLibrary::reserve($state);
                $state['history'][] = [
                    'version'=>++$state['version'], 'op'=>'correct', 'id'=>$id, 'actor'=>$actor['id'],
                    'role'=>'founder', 'status'=>'corrected','at'=>gmdate(DATE_ATOM),'reason'=>$reason,
                    'revision'=>$row['revision'], 'plan'=>$digest, 'previous'=>$old['evidenceDigest'],
                ] + ($replacement === null ? [] : ['sourceReplacement'=>$replacement['reviewDigest']]);
                if ($replacement !== null) {
                    $state['sourceReplacements'][$state['version']] = $replacement;
                }
                return ['id'=>$id,'version'=>$state['version'],'revision'=>$row['revision'],'plan'=>$digest];
            });
        });
    }

    public function call(string $key, string $op, string $body): array
    {
        try {
            return $this->invoke($key, $op, $body);
        } catch (DomainException $error) {
            if ($error->getCode() === 401 || $error->getCode() === 403) {
                self::recordDenial($this->home, $op, $error->getCode());
            }
            throw $error;
        }
    }

    /** Bounded local counters. Never persist request contents, credentials or guessed identifiers. */
    public static function recordDenial(string $home, string $op, int $code): void
    {
        try {
            $path = StoragePath::check(StoragePath::instance($home) . '/data/access-denials.json');
        } catch (\InvalidArgumentException) {
            return;
        }
        if (is_link($path) || (file_exists($path) && !is_file($path))) {
            return;
        }
        $mask = umask(0077);
        try {
            $log = @fopen($path, 'c+');
        } finally {
            umask($mask);
        }
        if (!$log) {
            return;
        }
        try {
            $stat = fstat($log);
            if (!$stat || $stat['nlink'] !== 1 || ($stat['mode'] & 0177777) !== 0100600
                || $stat['uid'] !== posix_geteuid() || !flock($log, LOCK_EX)) {
                return;
            }
            $prior = json_decode((string)stream_get_contents($log, 32768), true);
            $events = is_array($prior['recent'] ?? null) ? array_slice($prior['recent'], -63) : [];
            $operation = isset(Http::description()['paths']['/api/' . $op]['post']) ? $op : 'other';
            $events[] = ['at'=>gmdate(DATE_ATOM),'operation'=>$operation,'code'=>$code];
            $bytes = json_encode(['count'=>(int)($prior['count'] ?? 0) + 1,'recent'=>$events]);
            if (is_string($bytes) && rewind($log) && fwrite($log, $bytes) === strlen($bytes)) {
                ftruncate($log, strlen($bytes));
            }
        } finally {
            fclose($log);
        }
    }

    private static function scoped(array $s, string $op, array $input, array $actor): array
    {
        $mission = $actor['mission'];
        $case = $s['missions'][$mission] ?? null;
        $proposal = is_string($input['id'] ?? null) ? ($s['queue'][$input['id']] ?? []) : [];
        $scope = match ($op) {
            'list'=>$mission,
            'submit'=>$input['mission'] ?? '',
            'assess','allow','approve','changes','reject','withdraw'=>$proposal['mission'] ?? '',
            default=>'',
        };
        if (!$case || isset($case['research']) || $scope !== $mission || $actor['expires'] <= time()
            || !in_array($op, $actor['operations'], true)) {
            throw new DomainException('Operation outside the delegated scope.', 403);
        }
        if ($op !== 'list') {
            if ($op === 'submit') {
                $target = $input['record']['relation'] ?? '';
                if ($target !== '' && (!is_string($target)
                    || ($s['queue'][$s['heads'][$target] ?? '']['mission'] ?? '') !== $mission)) {
                    throw new DomainException('Relation outside the delegated scope.', 403);
                }
            }
            return [];
        }
        if ($input !== []) {
            throw new DomainException('Unexpected field.');
        }
        $queue = [];
        foreach ($s['queue'] ?? [] as $item) {
            if (($item['mission'] ?? '') !== $mission
                || ($actor['role'] === 'author' && $item['author'] !== $actor['id'])) {
                continue;
            }
            $summary = array_intersect_key($item, array_flip(['id','mission','status','sourceStatus','assessment']));
            if ($item['status'] === 'pending' && $item['sourceStatus'] !== 'excluded'
                && !isset($s['restricted'][Workflow::source($item['record'])])) {
                $summary['record'] = $item['record'];
                unset($summary['record']['quote']);
            }
            $queue[] = $summary;
        }
        return ['actor'=>$actor,'version'=>$s['version'],'missions'=>[$case],
            'queue'=>$queue,'history'=>[],'records'=>[]];
    }

    private function invoke(string $key, string $op, string $body): array
    {
        return $this->locked(LOCK_SH, function () use ($key, $op, $body): array {
            try {
                $actor = (new Access($this->home . '/keys'))->authenticate($key);
            } catch (DomainException) {
                throw new DomainException('Access denied.', 401);
            }
            if (strlen($body) > self::MAX_BYTES || !str_starts_with(ltrim($body), '{')) {
                throw new JsonException('Expected a bounded JSON object.');
            }
            // The common wire codec rejects duplicate object members.
            (new ExactJson(new LosslessJsonCodec()))->decode($body);
            $input = json_decode($body, true, 12, JSON_THROW_ON_ERROR);
            if ($op === 'researchsetup' && PHP_SAPI === 'cli' && $actor['role'] === 'worker') {
                $marker = StoragePath::check($this->home . '/research/disposable');
                $fixture = ($input['config']['mode'] ?? null) === 'fixture';
                if ($fixture
                    ? !is_file($marker) || file_get_contents($marker) !== "fixture\n"
                    : file_exists($marker)) {
                    throw new DomainException('The worker mode does not match the instance.');
                }
            }
            $store = new Store($this->home . '/data');
            $result = $store->transaction(static function (array &$state) use ($op, $input, $actor): array {
                if (isset($actor['mission'])) {
                    $view = self::scoped($state, $op, $input, $actor);
                    if ($op === 'list') {
                        return $view;
                    }
                }
                if (Research::handles($op)) {
                    return Research::call($state, $op, $input, $actor);
                }
                if ($actor['role'] === 'worker') {
                    throw new DomainException('The worker can only process assigned research jobs.');
                }
                if ($actor['role'] !== 'founder' && (isset($state['queue'][$input['id'] ?? '']['research'])
                    || isset($state['missions'][$input['mission'] ?? '']['research']))) {
                    throw new DomainException('Use the assigned research step for this proposal.');
                }
                if ($op === 'preview') {
                    return PageAdmission::run($state, $op, $input, $actor);
                }
                if ($op === 'reconsider' || $op === 'publish') {
                    PageLibrary::reserve($state);
                    $receipt = $op === 'publish'
                        ? PageAdmission::run($state, $op, $input, $actor)
                        : Reconsider::apply($state, $input, $actor);
                    PageLibrary::reserve($state);
                    return $receipt;
                }
                if (in_array($op, ['list','export'], true) && !empty($state['catalog']) && !empty($state['queue'])) {
                    // The legacy workspace may share IDs with migrated subjects. A held
                    // catalogue entry cannot be read back through the older export route.
                    $view = $state;
                    $eligible = PageAdmission::catalog($state);
                    foreach (array_intersect_key($state['heads'] ?? [], $state['catalog']) as $id => $proposal) {
                        $item = $state['catalog'][$id];
                        if (isset($eligible[$id]['admission'])) {
                            $proposal = $view['heads'][$id] = $eligible[$id]['admission']['proposal'];
                        }
                        $record = $state['queue'][$proposal]['record'];
                        if (!isset($eligible[$id]) || ($item['published'] ?? false) !== true || ($item['allowed'] ?? false) !== true
                            || ($item['kind'] ?? '') !== 'subject'
                            || ($item['admission']['recordRevision'] ?? $item['revision'] ?? null) !== $record['revision']
                            || Citations::project($item, $op === 'export') === null) {
                            unset($view['heads'][$id]);
                        }
                    }
                    $result = Workflow::run($view, $op, $input, $actor);
                    if ($op === 'list') {
                        // Apply the same hold to every proposal revision. Redact only
                        // the returned copy so evidence hashes still cover the original.
                        foreach ($result['queue'] as &$proposal) {
                            $id = $proposal['record']['id'];
                            if (isset($state['catalog'][$id]) && !isset($view['heads'][$id])) {
                                $proposal['record']['quote'] = '';
                            }
                        }
                        unset($proposal);
                    }
                } else {
                    $result = Workflow::run($state, $op, $input, $actor);
                }
                if ($op === 'list' && $actor['role'] === 'founder') {
                    $result['research'] = Research::view($state);
                    foreach (Reconsider::mediaRevisions() as $id => $revision) {
                        $result['media'][] = [
                            'id'=>$id, 'assetRevision'=>$revision, 'held'=>!empty($state['mediaHolds'][$id]),
                        ];
                    }
                }
                if ($op === 'list' && $actor['role'] === 'founder' && !empty($state['catalog'])) {
                    $result['catalog'] = array_values(array_map(
                        static fn(array $item) => array_intersect_key($item, array_flip(['id','title','type','published','revision'])) + [
                            'references'=>array_map(static fn(array $s) => [
                                'id'=>$s['id'], 'title'=>$s['title'], 'url'=>$s['url'], 'held'=>$s['held'] ?? false,
                            ], $item['sources'] ?? []),
                        ],
                        $state['catalog']
                    ));
                }
                return $result;
            });
            if ($op === 'list' && !isset($actor['mission'])) {
                if ($actor['role'] === 'founder') {
                    $result['research']['worker'] = $this->researchWorker();
                }
                if ($actor['role'] === 'founder' && !empty($result['research']['runs'])) {
                    $grants = (new Access($this->home . '/keys'))->availableRoles();
                    $result['research']['grantAvailable'] = $grants['worker'];
                    foreach ($result['research']['runs'] as &$case) {
                        $role = Research::ROLES[$case['step']];
                        $case['grantAvailable'] = $grants['worker'] && $grants[$role];
                    }
                    unset($case);
                }
                $result['readiness'] = $this->readiness();
                $file = $this->home . '/dispatch/status.json';
                if (!is_link(dirname($file)) && !is_link($file) && is_file($file)) {
                    $progress = json_decode((string)@file_get_contents($file, false, null, 0, self::MAX_BYTES), true, 6);
                    if (is_array($progress)) {
                        // A supervised reassessment can finish a suspended job while
                        // its original dispatch journal remains immutable evidence.
                        foreach ($result['queue'] as $entry) {
                            $mid = $entry['mission'] ?? '';
                            if (($progress[$mid]['status'] ?? '') === 'blocked'
                                && ($entry['status'] ?? '') === 'approved'
                                && count(array_filter($result['queue'], static fn($p) => ($p['mission'] ?? '') === $mid)) === 1) {
                                $progress[$mid] = ['status'=>'complete', 'step'=>'approve',
                                    'reason'=>'Approved after separate review. Original dispatch was suspended.'];
                            }
                        }
                        if (isset($progress['_stop'])) {
                            foreach ($result['missions'] as $mission) {
                                if ($mission['status'] === 'open') {
                                    $progress[$mission['id']] ??= $progress['_stop'];
                                }
                            }
                        }
                        $result['dispatch'] = (object)array_intersect_key(
                            $progress, array_column($result['missions'], null, 'id')
                        );
                    }
                }
            }
            return $result;
        });
    }

    private function researchWorker(): string
    {
        $path = $this->home . '/research/lock';
        clearstatcache();
        if (is_link(dirname($path)) || is_link($path)) {
            return 'unknown';
        }
        if (!is_file($path)) {
            return file_exists($path) ? 'unknown' : 'stopped';
        }
        $file = @fopen($path, 'rb');
        if (!$file) {
            return 'unknown';
        }
        try {
            if (flock($file, LOCK_SH | LOCK_NB, $busy)) {
                return 'stopped';
            }
            if (!$busy) {
                return 'unknown';
            }
            return self::researchWorkerProgress(dirname($path));
        } finally {
            fclose($file);
        }
    }

    private static function researchWorkerProgress(string $directory): string
    {
        $path = $directory . '/progress.json';
        if (is_link($path) || !is_file($path)) {
            return 'unknown';
        }
        $file = @fopen($path, 'rb');
        if (!$file) {
            return 'unknown';
        }
        try {
            $stat = fstat($file);
            // An observation from a previous owner has lost its own lock, even if a
            // different worker now holds the instance lock and the observation is fresh.
            if (!$stat || ($stat['mode'] & 0177777) !== 0100600 || $stat['nlink'] !== 1
                || $stat['uid'] !== posix_geteuid() || $stat['size'] > 512
                || flock($file, LOCK_SH | LOCK_NB, $busy) || !$busy) {
                return 'unknown';
            }
            $seen = json_decode((string)stream_get_contents($file, 512), true, 3);
            $phase = $seen['phase'] ?? null;
            $generation = $seen['generation'] ?? null;
            $observed = $seen['observed_at'] ?? null;
            $until = $seen['valid_until'] ?? null;
            $now = time();
            if (!is_string($generation) || !preg_match('/\A[0-9a-f]{32}\z/', $generation)
                || !in_array($phase, ['starting','polling','authorizing','processing','settling','stopping'], true)
                || !is_int($observed) || !is_int($until) || $observed <= 0 || $observed > $now
                || $until <= $observed || $until - $observed > 130) {
                return 'unknown';
            }
            if ($until <= $now) {
                return 'stalled';
            }
            if ($phase === 'stopping' || is_file($directory . '/drain')) {
                return 'draining';
            }
            return $phase === 'starting' ? 'starting' : 'active';
        } finally {
            fclose($file);
        }
    }

    private function readiness(): array
    {
        $status = ['server' => true, 'dispatcher' => false, 'author' => false,
            'reviewer' => false, 'validator' => false];
        $path = $this->home . '/dispatch/readiness.json';
        clearstatcache(true, $path);
        if (is_link(dirname($path)) || is_link($path) || !is_file($path)) {
            return $status;
        }
        $age = time() - (int)@filemtime($path);
        if ($age < 0 || $age >= 15) {
            return $status;
        }
        $seen = json_decode((string)@file_get_contents($path, false, null, 0, 512), true, 3);
        if (($seen['dispatcher'] ?? false) === true) {
            $status['dispatcher'] = true;
            foreach (['author', 'reviewer', 'validator'] as $role) {
                $status[$role] = ($seen[$role] ?? false) === true;
            }
        }
        return $status;
    }

    private function locked(int $mode, callable $action): mixed
    {
        $directory = fopen($this->home, 'r');
        if (!$directory || !flock($directory, $mode)) {
            throw new RuntimeException('Grant lock unavailable.');
        }
        try {
            return $action();
        } finally {
            fclose($directory);
        }
    }
}
